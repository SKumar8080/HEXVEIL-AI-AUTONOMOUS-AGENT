"""Self-contained, escaped offline HTML and machine-readable JSON."""

import base64
from datetime import datetime, timezone
from html import escape
import json
import os
import secrets
import time
from tempfile import TemporaryDirectory
from pathlib import Path
import re
from .engine import local_path

ASSETS = Path(__file__).parent
# Keep the template paired with the loaded code for the lifetime of this run.
TEMPLATE = (ASSETS / "report.html").read_text(encoding="utf8")


def render(report):
    findings = report["findings"]
    rows = []
    for index, f in enumerate(findings, 1):
        level = f["severity"]
        badge = "<em>NEW</em>" if f.get("new") else ""
        if f.get("escalated"):
            badge = "<em>RAISED</em>"
        rows.append(f'''<details data-level="{level}" {"open" if index == 1 else ""}>
<summary><span class="tag {level}">{level}</span><div class="desc"><b>{escape(f["title"])}</b>{badge}
<code>{escape(f["location"])}</code></div><span class="rule">{escape(f["rule"])}</span>
<span class="chev" aria-hidden="true"></span></summary>
<div class="remedy"><strong>Next step</strong> {escape(f["fix"])}</div></details>''')
    counts = report["counts"]
    diff = report.get("comparison")
    changes = f" · {diff['new']} new · {diff['absent']} no longer seen" if diff else ""
    if diff and diff.get("escalated"):
        changes += f" · {diff['escalated']} raised"
    notes = "".join(
        f'<p class="warning">{escape(msg)}</p>' for msg in report["warnings"]
    )
    bands = "".join(
        f'<i class="{key}" style="flex:{n}"></i>' for key, n in counts.items() if n
    )
    filters = "".join(
        f'<button data-priority="{k}" class="{k}" aria-pressed="false"><i></i>{k.title()} <b>{n}</b></button>'
        for k, n in counts.items()
    )
    advice = report.get("advice")
    if advice:
        notes += f'<div class="advice"><strong>AI suggestion · Verify before use</strong><p>{escape(advice)}</p></div>'
    if findings:
        f = findings[0]
        focus = escape(f["title"])
        fix = escape(f["fix"])
    elif report["warnings"]:
        focus = "Review coverage"
        fix = "Resolve the notices below before drawing conclusions."
    else:
        focus = "No findings reported"
        fix = "These checks cover only a subset of potential issues."
    values = dict(
        logo=base64.b64encode((ASSETS / "hexveil.png").read_bytes()).decode(),
        project=escape(report["project"]),
        mode=report["mode"],
        version=report["version"],
        date=report["created"],
        total=len(findings),
        files=report["files"],
        checks=escape(" · ".join(report["checks"]) or "No files"),
        merged=report["duplicates"],
        provider=escape(
            report["provider"]
            + (" · fallback" if report.get("ai_status") == "fallback" else "")
        ),
        nonce=secrets.token_urlsafe(20),
        changes=changes,
        filters=filters,
        rows="".join(rows),
        bands=bands,
        notes=notes,
        focus=focus,
        fix=fix,
    )
    values["health"] = "Partial" if report.get("coverage") == "partial" else "Complete"
    return re.sub(
        r"@@(\w+)@@",
        lambda m: str(values[m[1]]),
        TEMPLATE,
    )


def save(report, folder):
    now = datetime.now(timezone.utc)
    report["created"] = now.strftime("%d %b %Y · %H:%M UTC")
    folder = local_path(folder)
    if folder.is_symlink():
        raise ValueError("Use a report directory that is not a symbolic link.")
    folder = folder.resolve()
    folder.mkdir(parents=True, exist_ok=True, mode=0o700)
    output = folder / (now.strftime("HV-%Y%m%d-%H%M%S-") + secrets.token_hex(6))
    with TemporaryDirectory(dir=folder, prefix=".hv-") as staging:
        bundle = Path(staging) / "report"
        bundle.mkdir(mode=0o700)
        for name, data in (
            ("report.json", json.dumps(report, indent=2)),
            ("summary.json", json.dumps(summary(report), indent=2)),
            ("report.html", render(report)),
        ):
            fd = os.open(bundle / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
            with os.fdopen(fd, "w", encoding="utf8", newline="\n") as f:
                f.write(data)
                f.flush()
                os.fsync(f.fileno())
        # On Windows file indexers can briefly hold a new file open.
        for attempt in range(6):
            try:
                bundle.rename(output)
                break
            except PermissionError:
                if os.name != "nt" or attempt == 5:
                    raise
                time.sleep(0.05 * 2**attempt)
    return output


def summary(report):
    """An allowlist prevents filenames, messages and model text entering shared summaries."""
    return {
        k: report[k]
        for k in (
            "version",
            "mode",
            "files",
            "counts",
            "coverage",
            "skipped",
            "duplicates",
            "comparison",
            "provider",
            "ai_status",
            "decision",
            "exit_code",
        )
        if k in report
    }
