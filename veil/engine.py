"""Bounded, read-only project checks and SARIF result normalization."""

import ast
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import tomllib
import warnings

from . import VERSION, tools

RULES = {
    "PY01": (
        "high",
        "Python syntax error",
        "Check the indicated statement and preceding delimiters. Parse again with the project's Python version.",
    ),
    "CFG01": (
        "high",
        "Invalid configuration",
        "Correct the document syntax, then validate it with the consuming application.",
    ),
    "CFG02": (
        "medium",
        "Duplicate JSON property",
        "Keep one value per key. Check which value the application intended to use before removing duplicates.",
    ),
    "F821": (
        "high",
        "Undefined name",
        "Check the spelling and import or define the missing name before use. Add a test for this branch.",
    ),
    "F823": (
        "high",
        "Local used before assignment",
        "Initialize the variable on every path before reading it.",
    ),
    "F706": (
        "high",
        "Return outside function",
        "Check indentation and move the return into the intended function.",
    ),
    "F401": (
        "low",
        "Unused import",
        "Check for import side effects or public exports before deleting the unused import.",
    ),
    "F601": (
        "medium",
        "Repeated dictionary key",
        "Keep one entry for each key and test the resulting mapping.",
    ),
    "F631": (
        "medium",
        "Assertion always passes",
        "Separate the condition from its message. Test with an intentionally false condition.",
    ),
    "F632": (
        "medium",
        "Identity comparison with literal",
        "Use value equality when comparing literals.",
    ),
    "F811": (
        "medium",
        "Name redefined",
        "Check for accidental shadowing and rename or remove the duplicate.",
    ),
    "B006": (
        "medium",
        "Shared mutable default",
        "Use None as the default and allocate a fresh object inside the function. Test two consecutive calls.",
    ),
    "B012": (
        "high",
        "Control flow in finally",
        "Move the control transfer outside finally and test the exception path.",
    ),
    "B023": (
        "medium",
        "Loop variable captured late",
        "Bind the current value when constructing each callback. Test callbacks after the loop.",
    ),
    "E722": (
        "medium",
        "Bare exception handler",
        "Catch only expected exception types and test failure handling.",
    ),
}
LEVELS = ("high", "medium", "low", "info")
EXCLUDE = {
    ".git",
    ".work",
    ".hg",
    ".svn",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    "build",
    "dist",
    ".tox",
    ".ruff_cache",
    "reports",
    "vendor",
}
LIMIT = 1024 * 1024


def clean(value, size=220):
    return " ".join(
        "".join(ch if ch.isprintable() else " " for ch in str(value)).split()
    )[:size]


def local_path(value):
    raw = str(value)
    if "://" in raw or raw.startswith(("//", "\\\\")):
        raise ValueError("Choose a local file or directory.")
    return Path(value).expanduser()


def read(path, cap):
    if path.is_symlink() or not stat.S_ISREG(path.stat().st_mode):
        raise ValueError("Expected a regular file")
    flags = (
        os.O_RDONLY
        | getattr(os, "O_BINARY", 0)
        | getattr(os, "O_NOFOLLOW", 0)
        | getattr(os, "O_NONBLOCK", 0)
    )
    with os.fdopen(os.open(path, flags), "rb") as handle:
        if not stat.S_ISREG(os.fstat(handle.fileno()).st_mode):
            raise ValueError("Expected a regular file")
        raw = handle.read(cap + 1)
    if len(raw) > cap:
        raise ValueError("File exceeds size limit")
    return raw


def document(path):
    try:
        data = json.loads(
            read(local_path(path), 24 * LIMIT), parse_constant=invalid_number
        )
        if isinstance(data, dict):
            return data
    except (ValueError, RecursionError):
        pass
    raise ValueError("Expected a JSON object in a regular file up to 24 MiB.")


def start(name, mode):
    return dict(
        version=VERSION,
        project=clean(name) or "Project",
        mode=mode,
        files=0,
        findings=[],
        warnings=[],
        checks=[],
        skipped=0,
    )


def add(report, rule, path, line=None, col=None, imported=None):
    if len(report["findings"]) >= 5000:
        if "Finding limit reached" not in report["warnings"]:
            report["warnings"].append("Finding limit reached")
        return
    severity, title, fix = imported or RULES[rule]
    location = clean(path, 400)
    for coord in (line, col):
        if (
            not isinstance(coord, int)
            or isinstance(coord, bool)
            or not 0 < coord < 10**9
        ):
            break
        location += f":{coord}"
    key = json.dumps([rule, location, title], ensure_ascii=True)
    uid = hashlib.sha256(key.encode()).hexdigest()[:20]
    report["findings"].append(
        dict(
            id=uid,
            rule=rule,
            location=location,
            severity=severity,
            title=title,
            fix=fix,
        )
    )


def invalid_number(_):
    raise ValueError("Non-standard JSON number")


def check_file(report, path, raw, exe):
    if path.lower().endswith(".py"):
        try:
            with warnings.catch_warnings():
                warnings.simplefilter("ignore")
                ast.parse(raw)
        except (ValueError, SyntaxError, RecursionError) as e:
            add(
                report,
                "PY01",
                path,
                getattr(e, "lineno", None),
                getattr(e, "offset", None),
            )
            return
        if exe:
            results = json.loads(tools.lint(exe, raw))
            if not isinstance(results, list):
                raise ValueError("Invalid Ruff output")
            for item in results:
                if item["code"] in RULES:
                    pos = item["location"]
                    add(report, item["code"], path, pos["row"], pos["column"])
        return
    repeated = False

    def pairs(entries):
        nonlocal repeated
        if len(dict(entries)) != len(entries):
            repeated = True
        return dict(entries)

    try:
        if path.lower().endswith(".toml"):
            tomllib.loads(raw.decode("utf8"))
        else:
            json.loads(raw, object_pairs_hook=pairs, parse_constant=invalid_number)
            if repeated:
                add(report, "CFG02", path)
    except (ValueError, RecursionError) as e:
        add(
            report, "CFG01", path, getattr(e, "lineno", None), getattr(e, "colno", None)
        )


def review(folder, exe):
    path = local_path(folder)
    if "://" in str(folder) or path.is_symlink() or not path.is_dir():
        raise ValueError("Choose a local project directory.")
    root = path.resolve()
    if root == root.parent or root == Path.home():
        raise ValueError("Choose a project folder inside the home or drive.")
    report = start(root.name, "Project")
    totals = Counter()
    used = 0

    def skip(_):
        report["skipped"] += 1

    def coverage():
        report["checks"] = [f"{v} {k[1:].upper()}" for k, v in sorted(totals.items())]
        if totals[".py"]:
            report["checks"].append("Ruff" if exe else "Python parser only")
        return report

    for base, dirs, files in os.walk(root, onerror=skip, followlinks=False):
        dirs[:] = sorted(
            d for d in dirs if d not in EXCLUDE and not (Path(base) / d).is_symlink()
        )
        for name in sorted(files):
            file = Path(base) / name
            ext = file.suffix.lower()
            if ext not in (".py", ".json", ".toml"):
                continue
            if report["files"] >= 2000 or used >= 64 * LIMIT:
                report["warnings"].append(
                    "Project limit reached. Review smaller folders separately."
                )
                return coverage()
            try:
                raw = read(file, LIMIT)
            except (OSError, ValueError):
                skip(None)
                continue
            used += len(raw)
            rel = file.relative_to(root).as_posix()
            totals[ext] += 1
            report["files"] += 1
            try:
                check_file(report, rel, raw, exe)
            except (
                OSError,
                ValueError,
                subprocess.SubprocessError,
                KeyError,
                TypeError,
            ):
                exe = None
                report["warnings"].append(
                    "Ruff stopped. Built-in checks continued. Run doctor."
                )
    if not report["files"]:
        report["warnings"].append(
            "No supported files read. Choose a folder containing Python, JSON or TOML."
        )
    return coverage()


def ingest(path):
    data = document(path)
    report = start(Path(path).stem, "SARIF")
    if not isinstance(data.get("runs"), list) or not data["runs"]:
        raise ValueError("Expected a SARIF document containing runs.")
    files = set()
    report["checks"] = ["Imported results"]
    if data.get("version", "2.1.0") != "2.1.0":
        raise ValueError("Only SARIF 2.1.0 is supported.")
    for run in data["runs"]:
        if not isinstance(run, dict) or not isinstance(run.get("results"), list):
            raise ValueError("Expected a results list for each SARIF run.")
        invocations = run.get("invocations", [])
        if not isinstance(invocations, list) or any(
            not isinstance(i, dict) or i.get("executionSuccessful") is False
            for i in invocations
        ):
            if "Imported tool reported incomplete execution." not in report["warnings"]:
                report["warnings"].append(
                    "Imported tool reported incomplete execution."
                )
        for row in run["results"]:
            try:
                if row.get("kind") in ("pass", "notApplicable"):
                    continue
                if not isinstance(row.get("message"), dict):
                    raise ValueError
                text = row["message"].get("text") or row["message"].get("markdown")
                if (
                    not isinstance(text, str)
                    or not text.strip()
                    or row.get("level", "warning")
                    not in ("error", "warning", "note", "none")
                ):
                    raise ValueError
                rule = clean(row.get("ruleId") or "SARIF", 64)
                level = {"error": "high", "warning": "medium", "note": "low"}.get(
                    row.get("level", "warning"), "info"
                )
                msg = clean(text)
                place = (row.get("locations") or [{}])[0].get("physicalLocation", {})
                uri = place.get("artifactLocation", {}).get("uri")
                if uri:
                    files.add(clean(uri))
                region = place.get("region", {})
                add(
                    report,
                    rule,
                    uri or "Unspecified",
                    region.get("startLine"),
                    region.get("startColumn"),
                    (
                        level,
                        msg,
                        "Confirm the result with the original tool's rule documentation. Review the change and repeat the original check.",
                    ),
                )
            except (TypeError, ValueError, KeyError, AttributeError, IndexError):
                report["skipped"] += 1
    report["files"] = len(files)
    return report


def finish(report, previous=None):
    items = {f["id"]: f for f in reversed(report["findings"])}
    for row in report["findings"]:
        if LEVELS.index(row["severity"]) < LEVELS.index(items[row["id"]]["severity"]):
            items[row["id"]] = row
    report["duplicates"] = len(report["findings"]) - len(items)
    if previous is not None:
        if any(previous.get(k) != report[k] for k in ("project", "mode")):
            raise ValueError(
                "The baseline must match the project name and review mode."
            )
        try:
            if not isinstance(previous.get("checks"), list) or not isinstance(
                previous.get("findings"), list
            ):
                raise ValueError("Invalid HEXVEIL baseline.")
            prior = previous["findings"]
            if (
                not isinstance(previous.get("version"), str)
                or not previous["version"].startswith("1.")
                or any(
                    not isinstance(x, dict)
                    or not isinstance(x.get("id"), str)
                    or len(x["id"]) != 20
                    or any(c not in "0123456789abcdef" for c in x["id"])
                    or x.get("severity") not in LEVELS
                    for x in prior
                )
            ):
                raise ValueError("Invalid HEXVEIL baseline.")
            old = {x["id"]: x["severity"] for x in prior}
            if len(old) != len(prior):
                raise ValueError("Duplicate IDs in HEXVEIL baseline.")
            if previous.get("coverage") == "partial" or (
                "coverage" not in previous and previous.get("warnings")
            ):
                report["warnings"].append("The baseline has incomplete coverage.")
        except (KeyError, TypeError):
            raise ValueError("Invalid HEXVEIL baseline.") from None
        report["comparison"] = dict(
            new=len(items.keys() - old), absent=len(old.keys() - items.keys())
        )
        for key, row in items.items():
            row["new"] = key not in old
            row["escalated"] = key in old and LEVELS.index(
                row["severity"]
            ) < LEVELS.index(old[key])
        escalated = sum(row["escalated"] for row in items.values())
        if escalated:
            report["comparison"]["escalated"] = escalated
        if "Ruff" in previous.get("checks", []) and "Ruff" not in report["checks"]:
            report["warnings"].append("Ruff coverage changed since the baseline.")
    counts = Counter(f["rule"] for f in items.values())
    report["findings"] = sorted(
        items.values(),
        key=lambda x: (
            LEVELS.index(x["severity"]),
            not (x.get("new") or x.get("escalated")),
            -counts[x["rule"]],
            x["rule"],
            x["location"],
        ),
    )
    report["counts"] = {
        s: sum(f["severity"] == s for f in items.values()) for s in LEVELS
    }
    if report["skipped"]:
        report["warnings"].append(
            f"{report['skipped']} unreadable, oversized, linked or malformed entries skipped."
        )
    report["coverage"] = "partial" if report["warnings"] else "complete"
    return report
