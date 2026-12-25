import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from veil import advisor, cli, engine, output, tools


class ReviewTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)

    def sarif(self):
        f = self.path / "secret-client.sarif"
        item = {
            "ruleId": "<tag>",
            "level": "note",
            "message": {"text": "private text </script><img>\x1b[31m"},
            "locations": [
                {
                    "physicalLocation": {
                        "artifactLocation": {"uri": "client.py"},
                        "region": {"startLine": 7},
                    }
                }
            ],
        }
        f.write_text(
            json.dumps(
                {"runs": [{"results": [item, {**item, "level": "error"}, None]}]}
            )
        )
        return engine.finish(engine.ingest(f))

    def test_import_and_escape(self):
        r = self.sarif()
        self.assertEqual(r["duplicates"], 1)
        self.assertEqual(r["skipped"], 1)
        self.assertEqual(r["counts"]["high"], 1)
        self.assertEqual(r["findings"][0]["location"], "client.py:7")
        advisor.advise(r, "off", None)
        path = output.save(r, self.path)
        html = (path / "report.html").read_text(encoding="utf8")
        self.assertNotIn("<tag>", html)
        self.assertNotIn("\x1b", html)
        self.assertIn("&lt;/script&gt;", html)
        self.assertNotIn("@@", html)
        self.assertEqual(r, json.loads((path / "report.json").read_text()))

    def test_invalid(self):
        with self.assertRaises(ValueError):
            engine.review("https://invalid.example", None)
        test = self.path / "invalid.sarif"
        for text in ("bad", "{}", '{"runs":[{}]}'):
            test.write_text(text)
            with self.assertRaises(ValueError):
                engine.ingest(test)

    def test_coverage_and_no_execution(self):
        marker = self.path / "side-effect"
        (self.path / "script.py").write_text(f"open({str(marker)!r}, 'w')\n")
        (self.path / "empty.json").write_text('{"x":NaN}')
        (self.path / "huge.py").write_bytes(b" " * (engine.LIMIT + 1))
        (self.path / ".git").mkdir()
        (self.path / ".git" / "broken.py").write_text("def")
        r = engine.finish(engine.review(self.path, None))
        self.assertEqual(r["skipped"], 1)
        self.assertEqual(r["files"], 2)
        self.assertEqual(r["counts"]["high"], 1)
        self.assertFalse(marker.exists())

    def test_baseline(self):
        before = engine.finish(cli.demo(None))
        self.assertEqual(len(before["findings"]), 3)
        updated = engine.finish(cli.demo(None), before)
        self.assertEqual(updated["comparison"], {"new": 0, "absent": 0})
        before["findings"].pop()
        self.assertEqual(engine.finish(cli.demo(None), before)["comparison"]["new"], 1)
        with self.assertRaises(ValueError):
            engine.finish(cli.demo(None), {"project": "other"})

    @patch("veil.tools.lint", side_effect=subprocess.TimeoutExpired("ruff", 5))
    def test_tool_timeout(self, mock):
        report = engine.finish(cli.demo("ruff"))
        self.assertTrue(report["warnings"])
        self.assertEqual(len(report["findings"]), 3)
        mock.assert_called_once()

    def test_real_ruff(self):
        exe = tools.find_ruff()
        if not exe:
            self.skipTest("Ruff is optional")
        self.assertEqual(
            engine.finish(cli.demo(exe))["counts"],
            {"high": 3, "medium": 3, "low": 1, "info": 0},
        )

    @patch("veil.advisor.http.client.HTTPSConnection")
    def test_api(self, https):
        r = self.sarif()
        res = https.return_value.getresponse.return_value
        res.status = 200
        res.read.return_value = (
            b'{"choices":[{"message":{"content":"Check changes."}}]}'
        )
        with patch.dict(
            os.environ,
            HEXVEIL_API_URL="https://api.example.invalid/v1/chat/completions",
            HEXVEIL_API_KEY="testtoken",
        ):
            advisor.advise(r, "api", "example-model")
        req = https.return_value.request.call_args.args
        self.assertEqual(req[1], "/v1/chat/completions")
        for v in ("private", "secret-client", "client.py", "<tag>", "testtoken"):
            self.assertNotIn(v, req[2])
        self.assertNotIn("testtoken", str(r))
        self.assertEqual(r["advice"], "Check changes.")

    @patch("veil.advisor.http.client.HTTPSConnection")
    def test_http_rejected(self, https):
        r = self.sarif()
        with patch.dict(
            os.environ,
            HEXVEIL_API_URL="http://example.invalid",
            HEXVEIL_API_KEY="testtoken",
        ):
            advisor.advise(r, "api", "x")
        https.assert_not_called()
        self.assertEqual(r["provider"], "Rules")

    @patch("veil.advisor.http.client.HTTPConnection")
    def test_model_unavailable(self, http):
        r = engine.finish(cli.demo(None))
        http.return_value.getresponse.return_value.status = 404
        advisor.advise(r, "ollama", "missing")
        self.assertEqual(r["provider"], "Rules")
        self.assertIn("404", r["warnings"][0])

    @patch("veil.advisor.http.client.HTTPConnection")
    def test_ollama(self, http):
        r = engine.finish(cli.demo(None))
        res = http.return_value.getresponse.return_value
        res.status = 200
        res.read.return_value = b'{"message":{"content":"Retest the parser."}}'
        advisor.advise(r, "ollama", "local")
        self.assertEqual(r["provider"], "Ollama")
        self.assertEqual(http.return_value.request.call_args.args[1], "/api/chat")
        http.return_value.request.side_effect = TimeoutError()
        second = engine.finish(cli.demo(None))
        advisor.advise(second, "ollama", "local")
        self.assertEqual(second["provider"], "Rules")
        self.assertIn("unavailable", second["warnings"][0])

    @patch("veil.tools.os.geteuid", create=True, return_value=1000)
    @patch("veil.tools.find_ruff", side_effect=[None, "/tool"])
    @patch("veil.tools.shutil.which", return_value="/pipx")
    @patch("veil.tools.run", side_effect=[OSError(), None])
    def test_installer_retry(self, run, *mocks):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(tools.install(), "/tool")
        self.assertEqual(run.call_args.args[0], ["/pipx", "install", tools.PACKAGE])

    def test_gate(self):
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(
                cli.main(
                    [
                        "demo",
                        "--builtin-only",
                        "--out",
                        str(self.path),
                        "--fail-on",
                        "high",
                    ]
                ),
                1,
            )
        self.assertEqual(len(list(self.path.glob("*/report.html"))), 1)
