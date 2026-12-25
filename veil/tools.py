"""Optional, isolated Ruff adapter. All tool invocations use fixed arguments."""

import os
import shutil
import subprocess
import sys
from pathlib import Path

HOME = Path.home()
ENV = HOME / ".local" / "share" / "netrinix" / "ruff-env"
BIN = ENV / ("Scripts" if os.name == "nt" else "bin")
EXE = ".exe" if os.name == "nt" else ""
HELP = "https://docs.astral.sh/ruff/installation/"
PACKAGE = "ruff==0.11.8"


def run(args, timeout=15, **kwargs):
    env = {
        k: v
        for k, v in os.environ.items()
        if k.upper()
        in {
            "PATH",
            "HOME",
            "USERPROFILE",
            "SYSTEMROOT",
            "TEMP",
            "TMP",
            "LANG",
            "LOCALAPPDATA",
            "APPDATA",
            "PATHEXT",
            "LD_LIBRARY_PATH",
            "SSL_CERT_FILE",
            "HTTPS_PROXY",
            "NO_PROXY",
        }
    }
    return subprocess.run(
        [str(x) for x in args],
        cwd=HOME,
        capture_output=True,
        timeout=timeout,
        env=env,
        **kwargs,
    )


def find_ruff():
    for exe in (
        BIN / ("ruff" + EXE),
        shutil.which("ruff"),
        HOME / ".local" / "bin" / ("ruff" + EXE),
    ):
        if not exe or not Path(exe).is_absolute() or not Path(exe).is_file():
            continue
        try:
            probe = run([exe, "--version"], timeout=5)
            if probe.returncode == 0 and probe.stdout.startswith(b"ruff "):
                return str(exe)
        except (OSError, subprocess.SubprocessError):
            continue
    return None


def install():
    if existing := find_ruff():
        return existing
    if hasattr(os, "geteuid") and os.geteuid() == 0:
        print("Run setup as a regular user. Manual setup available at " + HELP)
        return None
    print("Installing " + PACKAGE + " into a private Python environment…", flush=True)
    try:
        run([sys.executable, "-I", "-m", "venv", ENV], timeout=90, check=True)
        run(
            [
                BIN / ("python" + EXE),
                "-I",
                "-m",
                "pip",
                "--isolated",
                "install",
                "--only-binary=:all:",
                PACKAGE,
            ],
            timeout=120,
            check=True,
        )
        if found := find_ruff():
            return found
    except (OSError, subprocess.SubprocessError):
        pass
    print("Private installation failed. Trying pipx…", flush=True)
    if pipx := shutil.which("pipx"):
        try:
            run([pipx, "install", PACKAGE], timeout=150, check=True)
            if found := find_ruff():
                return found
        except (OSError, subprocess.SubprocessError):
            pass
    print("Install Ruff manually and run doctor again. " + HELP)
    return None


def lint(exe, source):
    args = [
        exe,
        "check",
        "--isolated",
        "--no-cache",
        "--no-fix",
        "--output-format=json",
        "--target-version=py311",
        "--select=F401,F601,F631,F632,F706,F811,F821,F823,B006,B012,B023,E722",
        "-",
    ]
    result = run(args, input=source)
    if result.returncode not in (0, 1):
        raise ValueError("Ruff check failed")
    return result.stdout
