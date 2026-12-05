import contextlib
import io
import json
import pathlib
import tempfile
import unittest
from agentdelta.cli import main
from tests.test_engine import ROOT

ARGS = ["--baseline", str(ROOT/"baseline.json"), "--candidate", str(ROOT/"candidate.json"),
        "--scenarios", str(ROOT/"scenarios.json")]


class CLITests(unittest.TestCase):
    def test_run_blocks(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(main(["run", *ARGS]), 1)
        self.assertEqual(json.loads(out.getvalue())["decision"], "BLOCKED")

    def test_aws_opt_in(self):
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.assertEqual(main(["run", *ARGS, "--runner", "bedrock"]), 2)
        self.assertIn("--allow-aws", err.getvalue())

    def test_report_verification(self):
        with tempfile.TemporaryDirectory() as d:
            report = pathlib.Path(d)/"report.json"
            self.assertEqual(main(["run", *ARGS, "--out", str(report)]), 1)
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(main(["verify-report", "--report", str(report)]), 0)

    def test_sign_requires_opt_in(self):
        with contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["sign-report", "--report", "missing.json", "--key-id", "key", "--out", "/tmp/not-created"]), 2)
