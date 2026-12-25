import os
from pathlib import Path
import subprocess
import unittest
from unittest.mock import patch

from veil import cli, codex, engine, advisor


class CodexTest(unittest.TestCase):
    @patch("veil.codex.environment", return_value={})
    @patch("veil.codex.install", return_value="/bin/codex")
    @patch("veil.codex.subprocess.run")
    def test_browser_login(self, run, *_):
        for device in (False, True):
            run.reset_mock()
            run.side_effect = [
                subprocess.CompletedProcess([], 1),
                subprocess.CompletedProcess([], 0),
                subprocess.CompletedProcess([], 0),
            ]
            self.assertTrue(codex.login(device))
            self.assertEqual(
                run.call_args_list[1].args[0],
                ["/bin/codex", "login"] + (["--device-auth"] if device else []),
            )
            self.assertNotIn("capture_output", run.call_args_list[1].kwargs)
            self.assertEqual(
                run.call_args_list[2].args[0], ["/bin/codex", "login", "status"]
            )

    @patch("veil.codex.environment", return_value={})
    @patch("veil.codex.find", return_value="/bin/codex")
    @patch("veil.codex.signed_in", return_value=True)
    @patch("veil.codex.subprocess.run")
    def test_summary(self, run, *_):
        result = engine.finish(cli.demo(None))
        run.return_value = subprocess.CompletedProcess(
            [], 0, b"Check the configuration."
        )
        advisor.advise(result, "codex", None)
        self.assertEqual(result["provider"], "Codex")
        args = run.call_args.args[0]
        self.assertIn("--ephemeral", args)
        self.assertIn("read-only", args)
        self.assertIn("shell_tool", args)
        self.assertNotIn("--model", args)
        self.assertNotIn(b"nightshift", run.call_args.kwargs["input"])
        self.assertNotIn(b"settings.json", run.call_args.kwargs["input"])
        self.assertFalse(Path(run.call_args.kwargs["cwd"]).exists())

    @patch("veil.codex.find", return_value=None)
    def test_no_login(self, _):
        report = engine.finish(cli.demo(None))
        advisor.advise(report, "codex", None)
        self.assertEqual(report["provider"], "Rules")
        self.assertIn("login", report["warnings"][0])

    def test_profile(self):
        import tempfile

        with (
            tempfile.TemporaryDirectory() as temp,
            patch.object(codex, "PROFILE", Path(temp)),
            patch.dict(os.environ, HEXVEIL_API_KEY="unrelated", OPENAI_API_KEY="other"),
        ):
            env = codex.environment()
            self.assertEqual(env["CODEX_HOME"], temp)
            self.assertNotIn("OPENAI_API_KEY", env)
            self.assertNotIn("HEXVEIL_API_KEY", env)
