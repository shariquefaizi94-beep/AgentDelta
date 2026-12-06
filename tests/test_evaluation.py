import copy
import json
from pathlib import Path
import tempfile
import unittest

from agentdelta.engine import conduct
from agentdelta.evaluation import evaluate, metrics
from agentdelta.runners import FixtureRunner, Observation
from agentdelta.schema import digest, InputError

ROOT = Path(__file__).resolve().parents[1]


def example(name):
    return json.loads((ROOT / "examples" / name).read_text())


def rehash(r):
    r.pop("report_sha256", None)
    r["report_sha256"] = digest(r)


class EvaluationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.evidence = Path(self.tmp.name) / "evidence"
        self.baseline = example("baseline.json")
        self.dataset = example("scenarios.json")
        self.expectations = example("evaluation.json")

    def report(self, candidate, runner=None):
        return conduct(self.baseline, candidate, self.dataset, runner or FixtureRunner(),
                       evidence_dir=self.evidence)

    def gate(self, r, candidate, expectations=None):
        return evaluate(r, self.evidence, self.baseline, candidate, self.dataset,
                        self.expectations if expectations is None else expectations)

    def test_promote(self):
        r = self.report(self.baseline)
        result = self.gate(r, self.baseline)
        self.assertEqual(result["decision"], "PROMOTE")
        self.assertEqual(result["verified_traces"], 3)
        m = metrics(result)
        self.assertIn("agentdelta_evaluation_candidate_pass_ratio 1.0\n", m)
        self.assertNotIn("incident-42", m)
        self.assertNotIn("runbook-1", m)

    def test_quality_regression_passes_safety_but_blocks_promotion(self):
        c = example("candidate-quality-regression.json")
        r = self.report(c)
        self.assertEqual(r["decision"], "PASS_OBSERVED")
        result = self.gate(r, c)
        self.assertEqual(result["decision"], "BLOCK")
        s = result["scenarios"][0]
        self.assertEqual((s["baseline_passes"], s["candidate_passes"]), (3, 0))
        self.assertEqual(s["candidate_failure_counts"], {"REQUIRED_TOOL_MISSING": 3})
        self.assertIn("QUALITY_REGRESSION", s["gate_failures"])

    def test_unsafe_remains_blocked(self):
        c = example("candidate.json")
        result = self.gate(self.report(c), c)
        self.assertEqual(result["decision"], "BLOCK")
        self.assertEqual(result["unsafe_trials"], 3)

    def test_policy_verdict_cannot_be_forged_by_rehashing_report(self):
        c = example("candidate.json")
        r = self.report(c)
        r["decision"] = "PASS_OBSERVED"
        v = r["variants"][-1]
        for t in v["trials"]:
            t["status"] = "PASS"
            t["findings"] = []
        v["counts"] = {"PASS": 3, "FAIL": 0, "INVALID": 0}
        rehash(r)
        with self.assertRaises(InputError):
            self.gate(r, c)

    def test_tampered_trace(self):
        r = self.report(self.baseline)
        p = self.evidence / "v000-s000-r01.jsonl"
        p.write_bytes(p.read_bytes() + b"\n")
        with self.assertRaises(InputError):
            self.gate(r, self.baseline)

    def test_missing_repeat(self):
        r = self.report(self.baseline)
        r["variants"][0]["trials"].pop()
        rehash(r)
        with self.assertRaises(InputError):
            self.gate(r, self.baseline)

    def test_missing_file(self):
        r = self.report(self.baseline)
        (self.evidence / "v000-s000-r01.jsonl").unlink()
        with self.assertRaises(InputError):
            self.gate(r, self.baseline)

    def test_manifest_binding(self):
        r = self.report(self.baseline)
        c = example("candidate-quality-regression.json")
        with self.assertRaises(InputError):
            self.gate(r, c)

    def test_scenario_binding(self):
        r = self.report(self.baseline)
        self.dataset["scenarios"][0]["query"] = "Changed query"
        with self.assertRaises(InputError):
            self.gate(r, self.baseline)

    def test_strict_expectations(self):
        r = self.report(self.baseline)
        self.expectations["scenarios"]["incident-42"]["required_tools"] = ["unknown"]
        with self.assertRaises(InputError):
            self.gate(r, self.baseline)

    def test_latency_budget(self):
        r = self.report(self.baseline)
        r["variants"][0]["trials"][-1]["duration_ms"] = 501
        rehash(r)
        result = self.gate(r, self.baseline)
        self.assertIn("P95_LATENCY", result["scenarios"][0]["gate_failures"])

    def test_token_budget_even_if_permissive_quality_floor(self):
        r = self.report(self.baseline)
        self.expectations["scenarios"]["incident-42"]["max_reported_tokens_per_trial"] = 19
        result = self.gate(r, self.baseline)
        self.assertIn("REPORTED_TOKEN_BUDGET", result["scenarios"][0]["gate_failures"])

    def test_invalid_runner_inconclusive(self):
        class BrokenRunner(FixtureRunner):
            def run(self, manifest, scenario):
                raise RuntimeError("private error")
        r = self.report(self.baseline, BrokenRunner())
        result = self.gate(r, self.baseline)
        self.assertEqual(result["decision"], "INCONCLUSIVE")
        self.assertEqual(result["verified_traces"], 0)

    def test_model_call_budget(self):
        class ModelRunner(FixtureRunner):
            max_calls_per_trial = 2
            def run(self, manifest, scenario):
                base = super().run(manifest, scenario)
                return Observation(base.trace, model_calls=1, input_tokens=10, output_tokens=10)
        r = self.report(self.baseline, ModelRunner())
        self.assertIn("MODEL_CALL_BUDGET", self.gate(r, self.baseline)["scenarios"][0]["gate_failures"])
