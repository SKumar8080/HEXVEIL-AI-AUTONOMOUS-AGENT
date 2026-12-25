import contextlib
import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from veil import advisor, cli, codex, engine, output


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.store = self.root / "results"
        self.src = self.root / "private-project"
        self.src.mkdir()
        (self.src / "private.py").write_text("def invalid(:\n")
        self.baseline = self.root / "review.json"

    def execute(self, *args):
        stdout = io.StringIO()
        with (
            contextlib.redirect_stdout(stdout),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            status = cli.main([*args, "--out", str(self.store), "--json"])
        if not stdout.getvalue():
            return status, None
        summary = json.loads(stdout.getvalue())
        self.assertEqual(summary["exit_code"], status)
        return status, Path(summary["directory"])

    def test_offline(self):
        with (
            patch("veil.tools.find_ruff", side_effect=AssertionError),
            patch("veil.advisor._request", side_effect=AssertionError),
            patch("subprocess.run", side_effect=AssertionError),
        ):
            status, d = self.execute("review", str(self.src), "--offline")
        self.assertEqual(status, 0)
        self.assertTrue((d / "report.html").exists())
        summary = (d / "summary.json").read_text()
        self.assertNotIn("private", summary)
        self.assertEqual(json.loads(summary)["coverage"], "complete")
        if os.name == "posix":
            self.assertEqual(d.stat().st_mode & 0o077, 0)
            for p in d.iterdir():
                self.assertEqual(p.stat().st_mode & 0o077, 0)

    def test_no_partial_reports(self):
        r = engine.finish(cli.demo(None))
        advisor.advise(r, "off", None)
        with (
            patch("veil.output.os.fsync", side_effect=OSError("disk error")),
            self.assertRaises(OSError),
        ):
            output.save(r, self.store)
        self.assertEqual(list(self.store.iterdir()), [])

    def test_baseline_gate(self):
        args = ["review", str(self.src), "--offline", "--fail-on", "high"]
        first, d = self.execute(*args)
        self.assertEqual(first, 1)
        gate = args + ["--new-only", "--baseline", str(d / "report.json")]
        self.assertEqual(self.execute(*gate)[0], 0)
        (self.src / "bad.toml").write_text("x=")
        self.assertEqual(self.execute(*gate)[0], 1)

    def test_escalation(self):
        sarif = self.root / "notes.sarif"

        def make(level):
            row = {"message": {"text": "Review me"}, "ruleId": "TEST", "level": level}
            sarif.write_text(json.dumps({"runs": [{"results": [row]}]}))

        make("note")
        _, d = self.execute("import", str(sarif))
        make("error")
        status, d = self.execute(
            "import",
            str(sarif),
            "--new-only",
            "--fail-on",
            "medium",
            "--baseline",
            str(d / "report.json"),
        )
        self.assertEqual(status, 1)
        self.assertIn("RAISED", (d / "report.html").read_text(encoding="utf8"))

    def test_bad_baseline(self):
        report = engine.finish(cli.demo(None))
        report["findings"] = [{"id": None}]
        with self.assertRaises(ValueError):
            engine.finish(cli.demo(None), report)

    def test_conflicts(self):
        for flags in (
            ["--offline", "--ai", "codex"],
            ["--offline", "--install-missing"],
            ["--require-ai"],
            ["--new-only"],
        ):
            self.assertEqual(self.execute("demo", *flags), (2, None))

    def test_missing_ruff(self):
        with patch("veil.tools.find_ruff", return_value=None):
            code, d = self.execute("demo", "--fail-on", "high")
        self.assertEqual(code, 2)
        self.assertEqual(
            json.loads((d / "summary.json").read_text())["coverage"], "partial"
        )

    def test_incomplete_import(self):
        path = self.root / "sample.sarif"
        path.write_text(
            json.dumps(
                {
                    "runs": [
                        {
                            "invocations": [{"executionSuccessful": False}],
                            "results": [{"message": {}}],
                        }
                    ]
                }
            )
        )
        self.assertEqual(self.execute("import", str(path), "--fail-on", "high")[0], 2)

    def test_advisor_fallback(self):
        flags = ["demo", "--ai", "codex", "--builtin-only", "--fail-on", "high"]
        with patch("veil.codex.find", return_value=None):
            self.assertEqual(self.execute(*flags)[0], 1)
            status, d = self.execute(*flags, "--require-ai")
        self.assertEqual(status, 2)
        self.assertEqual(
            json.loads((d / "summary.json").read_text())["ai_status"], "fallback"
        )

    def test_cancel_preserves_rules(self):
        with patch("veil.advisor._request", side_effect=KeyboardInterrupt):
            code, d = self.execute("demo", "--ai", "codex", "--builtin-only")
        self.assertEqual(code, 0)
        self.assertIn("AI cancelled", (d / "report.html").read_text(encoding="utf8"))

    def test_no_findings_no_ai_request(self):
        (self.src / "private.py").write_text("x=1\n")
        with patch("veil.advisor._request", side_effect=AssertionError):
            code, d = self.execute(
                "review",
                str(self.src),
                "--ai",
                "codex",
                "--require-ai",
                "--builtin-only",
            )
        self.assertEqual(code, 0)
        self.assertEqual(
            json.loads((d / "summary.json").read_text())["ai_status"], "no_findings"
        )

    def test_invalid_output(self):
        with (
            patch("veil.advisor.http.client.HTTPSConnection") as conn,
            patch.dict(
                os.environ,
                HEXVEIL_API_URL="https://api.example.invalid/v1/chat/completions",
                HEXVEIL_API_KEY="secret-123",
            ),
        ):
            res = conn.return_value.getresponse.return_value
            res.status = 200
            for value in ("secret-123", "x" * 131073):
                res.read.return_value = json.dumps(
                    {"choices": [{"message": {"content": value}}]}
                ).encode()
                r = engine.finish(cli.demo(None))
                advisor.advise(r, "api", "model")
                self.assertNotIn("advice", r)
                self.assertNotIn("secret-123", str(r))

    def test_invalid_timeout(self):
        with patch.dict(os.environ, HEXVEIL_OLLAMA_TIMEOUT="slow"):
            r = engine.finish(cli.demo(None))
            advisor.advise(r, "ollama", "local")
        self.assertEqual(r["ai_status"], "fallback")
        self.assertIn("TIMEOUT", r["warnings"][0])

    def test_logout(self):
        with (
            patch("veil.codex.find", return_value="/bin/codex"),
            patch("veil.codex.PROFILE", self.root / "profile"),
            patch("veil.codex.subprocess.run") as run,
            contextlib.redirect_stdout(io.StringIO()),
        ):
            run.return_value.returncode = 0
            self.assertTrue(codex.logout())
            self.assertEqual(run.call_args.args[0], ["/bin/codex", "logout"])
            self.assertEqual(
                run.call_args.kwargs["env"]["CODEX_HOME"], str(self.root / "profile")
            )

    def test_csp(self):
        r = engine.finish(cli.demo(None))
        advisor.advise(r, "off", None)
        pages = [
            (output.save(r, self.store) / "report.html").read_text(encoding="utf8")
            for _ in range(2)
        ]
        self.assertNotEqual(*pages)
        for html in pages:
            nonce = html.split('<script nonce="')[1].split('"')[0]
            self.assertIn("'nonce-" + nonce + "'", html)
