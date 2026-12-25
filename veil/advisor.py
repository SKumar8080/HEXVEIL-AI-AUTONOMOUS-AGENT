"""Advisory AI with a fixed, aggregate-only input schema."""

from collections import Counter
import http.client
import json
import os
from urllib.parse import urlsplit
from .engine import RULES, clean
from . import codex

SYSTEM = (
    "You are a software maintenance lead. Write a concrete, concise repair and "
    "verification plan under 90 words using only the provided counts and categories. "
    "Recommend regression tests. Do not invent context, paths or evidence. Plain text only. "
    "Do not give commands, links or offensive instructions."
)


def summary(report):
    categories = (
        Counter(RULES[row["rule"]][1] for row in report["findings"])
        if report["mode"] != "SARIF"
        else {}
    )
    return {
        "priority_totals": report["counts"],
        "builtin_categories": dict(categories),
        "imported": report["mode"] == "SARIF",
        "incomplete": bool(report["warnings"]),
    }


def advise(report, provider, model):
    """Keep advisory failures separate from local coverage and CI decisions."""
    report.pop("advice", None)
    report["provider"] = "Rules"
    report["ai_requested"] = provider
    report["ai_status"] = "off" if provider == "off" else "no_findings"
    if provider == "off" or not report["findings"]:
        return
    start = len(report["warnings"])
    try:
        _request(report, provider, model)
    except KeyboardInterrupt:
        report["warnings"].append("AI cancelled. Saved local guidance.")
    report["ai_status"] = "used" if report.get("advice") else "fallback"
    report["advisor_warnings"] = report["warnings"][start:]


def _request(report, provider, model):
    report["provider"] = "Rules"
    if provider == "off" or not report["findings"]:
        return
    if provider == "codex":
        prompt = (
            SYSTEM
            + " Use only the data below. Do not use tools, inspect files or access external sources.\n"
            + json.dumps(summary(report))
        )
        try:
            advice = clean(codex.suggest(prompt, model), 1400)
            if not advice:
                raise ValueError("Codex returned an empty summary.")
            report["advice"] = advice
            report["provider"] = "Codex"
        except (OSError, ValueError) as exc:
            report["warnings"].append(
                "Using local rules. "
                + (
                    clean(exc)
                    if isinstance(exc, ValueError)
                    else "Check your Codex installation."
                )
            )
        return
    conn = None
    try:
        headers = {"Content-Type": "application/json"}
        body = {
            "model": model,
            "stream": False,
            "messages": [
                {"role": "system", "content": SYSTEM},
                {"role": "user", "content": json.dumps(summary(report))},
            ],
        }
        if provider == "ollama":
            try:
                timeout = int(os.getenv("HEXVEIL_OLLAMA_TIMEOUT", "90"))
                if not 5 <= timeout <= 900:
                    raise ValueError
            except ValueError:
                report["warnings"].append(
                    "Set HEXVEIL_OLLAMA_TIMEOUT to 5–900 seconds. Using local rules."
                )
                return
            conn = http.client.HTTPConnection("127.0.0.1", 11434, timeout=timeout)
            path = "/api/chat"
            body["think"] = False
            body["options"] = {
                "num_ctx": 1024,
                "num_predict": 160,
                "num_thread": 2,
                "num_batch": 64,
                "temperature": 0.15,
            }
        elif provider == "api":
            url = urlsplit(os.environ.get("HEXVEIL_API_URL", ""))
            key = os.environ.get("HEXVEIL_API_KEY", "")
            if (
                url.scheme != "https"
                or not url.hostname
                or url.username is not None
                or url.query
                or url.fragment
                or not key.strip()
                or any(ord(c) < 32 or ord(c) > 126 for c in key)
            ):
                report["warnings"].append(
                    "Set HEXVEIL_API_URL to a full HTTPS chat completions URL and HEXVEIL_API_KEY. Using rules."
                )
                return
            conn = http.client.HTTPSConnection(url.hostname, url.port, timeout=45)
            path = url.path or "/"
            headers["Authorization"] = "Bearer " + key
        else:
            raise ValueError("Unknown provider")
        conn.request("POST", path, json.dumps(body), headers)
        response = conn.getresponse()
        if response.status != 200:
            hint = (
                "Check the model name with ollama list and confirm it fits in memory."
                if provider == "ollama"
                else "Check your endpoint, key, quota and model."
            )
            report["warnings"].append(
                f"AI unavailable (HTTP {response.status}). Using local rules. {hint}"
            )
            return
        raw = response.read(128 * 1024 + 1)
        if len(raw) > 128 * 1024:
            raise ValueError
        result = json.loads(raw)
        msg = (result if provider == "ollama" else result["choices"][0])["message"][
            "content"
        ]
        if not isinstance(msg, str) or not clean(msg):
            raise ValueError
        if provider == "api" and key in msg:
            raise ValueError
        report["advice"] = clean(msg, 1400)
        report["provider"] = "Ollama" if provider == "ollama" else "API"
    except TimeoutError:
        hint = (
            "Try a smaller installed model or allow the model to finish loading."
            if provider == "ollama"
            else "Check provider availability."
        )
        report["warnings"].append(
            "AI unavailable (timeout). Using local rules. " + hint
        )
    except (
        OSError,
        http.client.HTTPException,
        ValueError,
        TypeError,
        KeyError,
        IndexError,
        RecursionError,
        OverflowError,
    ):
        hint = (
            "Check your running Ollama service and model. https://ollama.com/download/linux"
            if provider == "ollama"
            else "Check the HTTPS endpoint, key and model."
        )
        report["warnings"].append("AI unavailable. Using local rules. " + hint)
    finally:
        if conn:
            conn.close()
