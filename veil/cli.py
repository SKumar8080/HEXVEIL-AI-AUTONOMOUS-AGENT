"""Interactive console and scriptable commands for HEXVEIL."""

import argparse
from contextlib import contextmanager, redirect_stdout, nullcontext
import json
from itertools import cycle
import os
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import time

from . import VERSION, advisor, engine, output, tools, codex

COLOR = (
    sys.stdout.isatty()
    and "NO_COLOR" not in os.environ
    and os.environ.get("TERM") != "dumb"
)
MOTION = COLOR and "HEXVEIL_NO_MOTION" not in os.environ
COLORS = {"high": 203, "medium": 215, "low": 111, "info": 248}


def ink(text, hue=203):
    return f"\033[1;38;5;{hue}m{text}\033[0m" if COLOR else text


def banner():
    if shutil.get_terminal_size().columns >= 65 and COLOR:
        letters = [
            "██  ██ ██████ ██  ██   ██  ██ ██████ ██ ██",
            "██  ██ ██      ████    ██  ██ ██     ██ ██",
            "██████ █████    ██     ██  ██ █████  ██ ██",
            "██  ██ ██      ████     ████  ██     ██ ██",
            "██  ██ ██████ ██  ██     ██   ██████ ██ ██████",
        ]
        for row in letters:
            print("    " + ink(row[:20], 255) + ink(row[20:]))
            if MOTION:
                time.sleep(0.055)
    else:
        print(ink("  HEXVEIL"))
    print("    " + ink("NETRINIX", 255) + "  /  LOCAL REVIEW    v" + VERSION + "\n")


@contextmanager
def stage(label):
    stop = threading.Event()

    def animate():
        for piece in cycle(("▰▱▱▱", "▱▰▱▱", "▱▱▰▱", "▱▱▱▰", "▱▱▰▱", "▱▰▱▱")):
            print("\r  " + ink(piece) + "  " + label, end="", flush=True)
            if stop.wait(0.1):
                break

    t = threading.Thread(target=animate, daemon=True)
    if MOTION:
        t.start()
    else:
        print("  ... " + label, flush=True)
    try:
        yield
    finally:
        stop.set()
        if MOTION:
            t.join()
            print("\r\033[K", end="")
    if MOTION:
        print("  " + ink(" OK ", 121) + "  " + label)


def menu():
    print("    [1] Run the demo       [2] Review a local folder")
    print("    [3] Import SARIF       [4] Check tools")
    print("    [5] Install Ruff       [6] Sign in with ChatGPT / Codex")
    print("    [7] Codex device code  [0] Quit\n")
    choice = input("  Select [1] > ").strip() or "1"
    if choice == "0":
        return []
    if choice in ("6", "7"):
        return ["login"] + (["--device"] if choice == "7" else [])
    cmd = {"1": "demo", "2": "review", "3": "import", "4": "doctor", "5": "setup"}.get(
        choice
    )
    if not cmd:
        raise ValueError("Choose an option from 0 to 7.")
    args = [cmd]
    if cmd in ("doctor", "setup"):
        return args
    if cmd != "demo":
        path = input("  Folder > " if cmd == "review" else "  SARIF file > ").strip()
        if not path:
            raise ValueError("A local path is required.")
        args += ["--input", path]
        baseline = input("  Previous report.json [skip] > ").strip()
        if baseline:
            args += ["--baseline", baseline]
    print("  Optional AI receives aggregate counts and built-in categories only.")
    provider = (
        input("  Advisor [off / codex / ollama / api] > ").strip().lower() or "off"
    )
    if provider == "codex":
        if not codex.login():
            print("  Continuing with local rules.")
        else:
            args += ["--ai", "codex"]
            if model := input("  GPT model [Codex default] > ").strip():
                args += ["--model", model]
    elif provider != "off":
        args += ["--ai", provider, "--model", input("  Model name > ").strip()]
    return args


def parser():
    p = argparse.ArgumentParser(
        prog="hexveil",
        description="NETRINIX HEXVEIL · local code review and SARIF triage",
    )
    p.add_argument("--version", action="version", version=VERSION)
    commands = p.add_subparsers(dest="command", required=True)
    commands.add_parser("logout", help="Sign out of the separate HEXVEIL Codex profile")
    commands.add_parser("doctor", help="Check local dependencies")
    commands.add_parser("setup", help="Install missing Ruff in an isolated environment")
    login = commands.add_parser(
        "login", help="Sign in with ChatGPT using the official Codex CLI"
    )
    login.add_argument(
        "--device", action="store_true", help="Use a browser on another device"
    )
    for command, helptext in (
        ("demo", "Review bundled synthetic examples"),
        ("review", "Check local Python, JSON and TOML"),
        ("import", "Prioritize existing SARIF results"),
    ):
        sub = commands.add_parser(command, help=helptext)
        if command != "demo":
            sub.add_argument("path", nargs="?")
            sub.add_argument("--input", help=argparse.SUPPRESS)
        sub.add_argument(
            "--json",
            action="store_true",
            help="Write one summary object to stdout and progress to stderr",
        )
        sub.add_argument(
            "--offline",
            action="store_true",
            help="Built-in checks only. No AI, installations or external tools",
        )
        sub.add_argument(
            "--require-ai",
            action="store_true",
            help="Exit 2 if findings need AI and the provider fails",
        )
        sub.add_argument(
            "--new-only",
            action="store_true",
            help="Gate only new or raised findings. Requires --baseline and --fail-on",
        )
        sub.add_argument("--out", default="reports", help="Report parent directory")
        sub.add_argument("--baseline", help="Earlier HEXVEIL report.json")
        sub.add_argument(
            "--ai", choices=("off", "codex", "ollama", "api"), default="off"
        )
        sub.add_argument(
            "--model", help="Provider model ID. Codex uses its own default if omitted."
        )
        sub.add_argument(
            "--fail-on", choices=engine.LEVELS, help="Exit 1 at or above this priority"
        )
        if command != "import":
            group = sub.add_mutually_exclusive_group()
            group.add_argument("--install-missing", action="store_true")
            group.add_argument("--builtin-only", action="store_true")
    return p


def demo(exe):
    with tempfile.TemporaryDirectory() as folder:
        root = Path(folder) / "nightshift"
        root.mkdir()
        for filename, data in {
            "queue.py": "def push(item, jobs=[]):\n    jobs.append(item)\n    return jobs\n",
            "sync.py": "def flush(batch):\n    return send_batch(batch)\n",
            "settings.json": '{"attempts": 4, "attempts": 2}',
            "project.toml": "[settings]\ntimeout = \n",
            "metrics.py": "import math\n\ndef average(values):\n    return sum(values) / len(values)\n",
            "workers.py": "def pause(:\n    pass\n",
            "labels.json": '{"label": "nightshift"}',
            "events.py": "def events(log=[]):\n    return log\n",
        }.items():
            (root / filename).write_text(data, encoding="utf8")
        report = engine.review(root, exe)
        report["mode"] = "Demo"
        return report


def show(report, destination):
    print(
        "\n  "
        + ink(report["project"], 255)
        + "  /  "
        + str(report["files"])
        + " files  /  "
        + " · ".join(report["checks"])
    )
    print(
        "  "
        + "   ".join(
            ink(f"{n} {s.upper()}", COLORS[s]) for s, n in report["counts"].items()
        )
        + "\n"
    )
    for row in report["findings"][:8]:
        print(
            "  "
            + ink(f"{row['rule'][:12]:8}", COLORS[row["severity"]])
            + " "
            + row["title"][:48]
            + "  "
            + row["location"][:72]
        )
    if report["findings"]:
        print("\n  " + ink("FIRST STEP", 255) + "  " + report["findings"][0]["fix"])
    if "comparison" in report:
        delta = report["comparison"]
        print(f"  {delta['new']} new · {delta['absent']} no longer seen")
    if "advice" in report:
        print("  AI suggestion · verify before use\n  " + report["advice"])
    for message in report["warnings"]:
        print(ink("  ! " + message, 215))
    print(
        "\n  HTML  "
        + str(destination / "report.html")
        + "\n  JSON  "
        + str(destination / "report.json")
        + "\n  SUMMARY  "
        + str(destination / "summary.json")
        + "\n"
    )


def decision(report, opt):
    if opt.require_ai and report["ai_status"] == "fallback":
        return 2, "ai_unavailable"
    if opt.fail_on:
        if report["coverage"] == "partial":
            return 2, "incomplete"
        for finding in report["findings"]:
            if opt.new_only and not (finding["new"] or finding["escalated"]):
                continue
            if engine.LEVELS.index(finding["severity"]) <= engine.LEVELS.index(
                opt.fail_on
            ):
                return 1, "threshold_met"
        return 0, "passed"
    return 0, "reported"


def review(opt, interactive):
    if opt.offline:
        if opt.ai != "off" or getattr(opt, "install_missing", False):
            raise ValueError("--offline conflicts with AI and automatic installation.")
        opt.builtin_only = True
    if opt.require_ai and opt.ai == "off":
        raise ValueError("--require-ai needs an AI provider.")
    if opt.new_only and not (opt.baseline and opt.fail_on):
        raise ValueError("--new-only requires --baseline and --fail-on.")
    if opt.ai == "off" and opt.model is not None:
        raise ValueError("--model requires --ai codex, --ai api or --ai ollama.")
    if opt.ai in ("ollama", "api"):
        opt.model = opt.model or os.environ.get("HEXVEIL_MODEL")
        if not opt.model:
            raise ValueError("Provide --model or set HEXVEIL_MODEL.")
    if opt.model and (
        opt.model.startswith("-") or not opt.model.isprintable() or len(opt.model) > 200
    ):
        raise ValueError("Invalid model name.")
    if opt.command != "demo":
        path = opt.input or opt.path
        if not path:
            raise ValueError("Provide a local path.")
    previous = engine.document(opt.baseline) if opt.baseline else None
    if opt.command == "import":
        with stage("Reading SARIF results"):
            report = engine.ingest(path)
    else:
        exe = None if opt.builtin_only else tools.find_ruff()
        if not exe and not opt.builtin_only:
            if opt.install_missing or (
                interactive
                and input(
                    "  Install missing Ruff in a private environment? [Y/n] "
                ).lower()
                in ("", "y", "yes")
            ):
                exe = tools.install()
        with stage("Checking project files"):
            report = demo(exe) if opt.command == "demo" else engine.review(path, exe)
        if (
            not exe
            and not opt.builtin_only
            and "Python parser only" in report["checks"]
        ):
            report["warnings"].append(
                "Ruff unavailable. Run python3 -I hexveil setup or request --builtin-only."
            )
    with stage("Merging and ranking findings"):
        engine.finish(report, previous)
    label = "local rules" if opt.ai == "off" else opt.ai + " (Ctrl+C skips AI)"
    with stage("Preparing repair guidance · " + label):
        advisor.advise(report, opt.ai, opt.model)
    report["exit_code"], report["decision"] = decision(report, opt)
    with stage("Writing standalone reports"):
        destination = output.save(report, opt.out)
    if not opt.json:
        show(report, destination)
        print(
            "  Coverage · "
            + report["coverage"]
            + "    Advisor · "
            + report["provider"]
            + "    Result · "
            + report["decision"]
        )
    return report, destination


def main(argv=None):
    try:
        args = sys.argv[1:] if argv is None else argv
        interactive = not args and sys.stdin.isatty()
        if interactive:
            banner()
            args = menu()
            if not args:
                return 0
        if not args:
            parser().print_help()
            return 0
        opt = parser().parse_args(args)
        if opt.command in ("review", "demo", "import"):
            with redirect_stdout(sys.stderr) if opt.json else nullcontext():
                if not interactive and not opt.json:
                    banner()
                report, destination = review(opt, interactive)
            if opt.json:
                print(
                    json.dumps(dict(output.summary(report), directory=str(destination)))
                )
            return report["exit_code"]
        if not interactive:
            banner()
        if opt.command == "logout":
            return 0 if codex.logout() else 2
        if opt.command == "login":
            return 0 if codex.login(opt.device) else 2
        if opt.command in ("doctor", "setup"):
            ruff = tools.install() if opt.command == "setup" else tools.find_ruff()
            print("  Python " + sys.version.split()[0] + " · built-in checks ready")
            print("  Ruff   " + (ruff or "Optional · run python3 -I hexveil setup"))
            if opt.command == "doctor":
                exe = codex.find()
                print(
                    "  Codex  "
                    + (
                        "Signed in"
                        if exe and codex.signed_in(exe)
                        else "Optional · run python3 -I hexveil login"
                    )
                )
            print(
                "  Ollama "
                + (
                    shutil.which("ollama")
                    or "Optional · https://ollama.com/download/linux"
                )
            )
            print(
                "  API    "
                + (
                    "Environment present"
                    if all(os.getenv(k) for k in ("HEXVEIL_API_KEY", "HEXVEIL_API_URL"))
                    else "Optional · configure HEXVEIL_API_URL and HEXVEIL_API_KEY"
                )
            )
            return 2 if opt.command == "setup" and not ruff else 0
    except (ValueError, OSError, RuntimeError) as exc:
        print(ink("  ! " + engine.clean(exc)), file=sys.stderr)
        return 2
    except (EOFError, KeyboardInterrupt):
        print("\n  Cancelled.", file=sys.stderr)
        return 130
