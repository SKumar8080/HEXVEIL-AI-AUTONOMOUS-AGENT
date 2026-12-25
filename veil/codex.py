"""Delegate authentication and read-only summaries to the official Codex CLI."""

import os
from pathlib import Path
import shutil
import subprocess
import tempfile

BASE = Path.home() / ".local" / "share" / "netrinix"
INSTALL = BASE / "codex-cli"
PROFILE = BASE / "codex-profile"
GUIDE = "https://developers.openai.com/codex/cli/"
AUTH = "https://developers.openai.com/codex/auth/"


def find():
    for candidate in (
        INSTALL / "node_modules" / ".bin" / "codex",
        shutil.which("codex"),
    ):
        if not candidate:
            continue
        path = Path(candidate)
        if not path.is_absolute() or not path.is_file():
            continue
        try:
            r = subprocess.run(
                [str(path), "--version"],
                env=environment(),
                capture_output=True,
                timeout=45,
                cwd=Path.home(),
            )
            if r.returncode == 0 and b"codex" in r.stdout.lower():
                return str(path)
        except (OSError, subprocess.SubprocessError):
            continue
    return None


def install():
    if existing := find():
        return existing
    npm = shutil.which("npm")
    if npm and not (hasattr(os, "geteuid") and os.geteuid() == 0):
        INSTALL.mkdir(mode=0o700, parents=True, exist_ok=True)
        for retry in ([], ["--prefer-offline", "--include=optional"]):
            print(
                "  Installing the official Codex CLI…"
                if not retry
                else "  Retrying with cached packages and platform dependencies…",
                flush=True,
            )
            try:
                subprocess.run(
                    [
                        npm,
                        "install",
                        "--prefix",
                        str(INSTALL),
                        "--no-audit",
                        "--no-fund",
                        "--ignore-scripts",
                        *retry,
                        "@openai/codex@0.180.0",
                    ],
                    env=environment(),
                    timeout=240,
                    cwd=INSTALL,
                    check=True,
                )
                if ready := find():
                    return ready
            except (OSError, subprocess.SubprocessError):
                continue
    print("  Install the native Codex CLI as a regular user. " + GUIDE)
    return None


def environment():
    if PROFILE.is_symlink():
        raise OSError("Codex profile must be a private directory")
    PROFILE.mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name == "posix" and (
        PROFILE.stat().st_uid != os.geteuid() or PROFILE.stat().st_mode & 0o077
    ):
        raise OSError("Codex profile must be owned by the current user with mode 700")
    allowed = {
        "HOME",
        "PATH",
        "USER",
        "LANG",
        "LC_ALL",
        "TERM",
        "TMPDIR",
        "SYSTEMROOT",
        "TEMP",
        "TMP",
        "USERPROFILE",
        "APPDATA",
        "LOCALAPPDATA",
        "PATHEXT",
        "DISPLAY",
        "WAYLAND_DISPLAY",
        "XDG_RUNTIME_DIR",
        "DBUS_SESSION_BUS_ADDRESS",
        "WSL_DISTRO_NAME",
        "WSL_INTEROP",
        "BROWSER",
        "XAUTHORITY",
        "HTTPS_PROXY",
        "HTTP_PROXY",
        "NO_PROXY",
        "SSL_CERT_FILE",
        "SSL_CERT_DIR",
    }
    env = {k: v for k, v in os.environ.items() if k.upper() in allowed}
    env["CODEX_HOME"] = str(PROFILE)
    return env


def signed_in(exe):
    try:
        result = subprocess.run(
            [exe, "login", "status"],
            env=environment(),
            cwd=PROFILE,
            capture_output=True,
            timeout=45,
        )
        return result.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def login(device=False):
    exe = install()
    if not exe:
        return False
    if signed_in(exe):
        print("  Codex is already signed in for HEXVEIL.")
        return True
    print(
        "  Complete sign-in with ChatGPT in your browser. If it does not open, use the URL printed by Codex.",
        flush=True,
    )
    args = [exe, "login"] + (["--device-auth"] if device else [])
    try:
        result = subprocess.run(args, env=environment(), cwd=PROFILE, timeout=600)
        if result.returncode == 0 and signed_in(exe):
            print("  Codex connected. Choose codex as your advisor.")
            return True
    except (OSError, subprocess.SubprocessError):
        pass
    print(
        "  Sign-in did not finish. Try python3 -I hexveil login --device or see " + AUTH
    )
    return False


def logout():
    exe = find()
    if not exe:
        print("  Codex CLI unavailable. " + GUIDE)
        return False
    try:
        proc = subprocess.run(
            [exe, "logout"],
            env=environment(),
            cwd=PROFILE,
            timeout=45,
            capture_output=True,
        )
        if proc.returncode == 0:
            print("  Signed out of the HEXVEIL Codex profile.")
            return True
    except (OSError, subprocess.SubprocessError):
        pass
    print("  Could not sign out. " + AUTH)
    return False


def suggest(prompt, model):
    exe = find()
    if not exe or not signed_in(exe):
        raise ValueError("Run python3 -I hexveil login to connect Codex.")
    with tempfile.TemporaryDirectory(prefix="hexveil-") as folder:
        args = [
            exe,
            "exec",
            "--ignore-user-config",
            "--ephemeral",
            "--skip-git-repo-check",
            "--sandbox",
            "read-only",
            "--color",
            "never",
            "-c",
            'web_search="disabled"',
            "--disable",
            "shell_tool",
        ]
        if model:
            args += ["--model", model]
        args += ["-"]
        try:
            proc = subprocess.run(
                args,
                input=prompt.encode("utf8"),
                capture_output=True,
                env=environment(),
                cwd=folder,
                timeout=180,
            )
            if proc.returncode == 0 and proc.stdout.strip():
                return proc.stdout.decode("utf8", errors="replace")
        except (OSError, subprocess.SubprocessError):
            pass
    raise ValueError(
        "Codex could not complete the summary. Check your login, model access and CLI version. "
        + GUIDE
    )
