"""Build and smoke-test the portable ZIP from an explicit file list."""

import hashlib
import json
import build_guide
from pathlib import Path
import subprocess
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

from veil import VERSION

ROOT = Path(__file__).resolve().parent
NAME = f"NETRINIX-HEXVEIL-{VERSION}"
FILES = (
    "hexveil",
    "README.md",
    "Demo.html",
    "report.png",
    "release.py",
    "examples/sample.sarif",
    "tests/test_app.py",
    "tests/test_codex.py",
    "tests/test_release.py",
    "GUIDE.md",
    "Guide.html",
    "CHANGELOG.md",
    "build_guide.py",
    "veil/__init__.py",
    "veil/advisor.py",
    "veil/codex.py",
    "veil/cli.py",
    "veil/engine.py",
    "veil/output.py",
    "veil/tools.py",
    "veil/report.html",
    "veil/hexveil.png",
)


def validate(root):
    subprocess.run(
        [sys.executable, "-m", "unittest", "discover", "-s", "tests"],
        cwd=root,
        check=True,
    )
    for command, expected in (
        (["demo"], {"high": 2, "medium": 1, "low": 0, "info": 0}),
        (
            ["import", "examples/sample.sarif"],
            {"high": 1, "medium": 1, "low": 1, "info": 0},
        ),
    ):
        result = subprocess.run(
            [sys.executable, "-I", "hexveil", *command, "--offline", "--json"],
            cwd=root,
            stdout=subprocess.PIPE,
            check=True,
        )
        summary = json.loads(result.stdout)
        report = Path(summary["directory"])
        if (
            summary["version"] != VERSION
            or summary["counts"] != expected
            or summary["coverage"] != "complete"
        ):
            raise RuntimeError("Offline smoke test failed")
        if not all(
            (report / name).is_file()
            for name in ("report.json", "report.html", "summary.json")
        ):
            raise RuntimeError("Incomplete report")


def build():
    if build_guide.render() != (ROOT / "Guide.html").read_text(encoding="utf8"):
        raise ValueError("Rebuild Guide.html using python3 build_guide.py")
    if "HEXVEIL v" + VERSION not in (ROOT / "Demo.html").read_text(encoding="utf8"):
        raise ValueError("Regenerate the demo before packaging.")
    target = ROOT / (NAME + ".zip")
    with tempfile.TemporaryDirectory(dir=ROOT, prefix=".release-") as staging:
        candidate = Path(staging) / target.name
        with ZipFile(candidate, "w") as archive:
            for filename in FILES:
                source = ROOT / filename
                if (
                    not source.is_file()
                    or source.is_symlink()
                    or ROOT not in source.resolve().parents
                ):
                    raise ValueError("Invalid package input " + filename)
                info = ZipInfo(NAME + "/" + filename)
                info.create_system = 3
                info.external_attr = (
                    0o100755 if filename == "hexveil" else 0o100644
                ) << 16
                archive.writestr(
                    info,
                    source.read_bytes(),
                    compress_type=ZIP_DEFLATED,
                    compresslevel=9,
                )
        with tempfile.TemporaryDirectory() as folder, ZipFile(candidate) as archive:
            if archive.testzip():
                raise ValueError("Archive failed validation")
            archive.extractall(folder)
            validate(Path(folder) / NAME)
        checksum = hashlib.sha256(candidate.read_bytes()).hexdigest()
        manifest = Path(staging) / (target.name + ".sha256")
        manifest.write_text(
            checksum + "  " + target.name + "\n", encoding="ascii", newline="\n"
        )
        candidate.replace(target)
        manifest.replace(ROOT / manifest.name)
    print(target.name, checksum)


if __name__ == "__main__":
    build()
