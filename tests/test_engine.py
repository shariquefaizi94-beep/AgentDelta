import copy
import json
import pathlib
import tempfile
import unittest

from agentdelta.engine import conduct, variant, subsets
from agentdelta.evidence import check_report, check_evidence
from agentdelta.runners import FixtureRunner, Observation
from agentdelta.schema import InputError, compare, canonical, decode, digest, validate_manifest, validate_scenarios

ROOT = pathlib.Path(__file__).resolve().parents[1] / "examples"


def load(name):
    return json.loads((ROOT / name).read_text())


class EngineTests(unittest.TestCase):
    def setUp(self):
        self.base = load("baseline.json")
        self.candidate = load("candidate.json")
        self.scenarios = load("scenarios.json")

    def run_fixture(self, **kwargs):
        return conduct(self.base, self.candidate, self.scenarios, FixtureRunner(), **kwargs)

    def test_interaction(self):
        report = self.run_fixture()
        self.assertEqual(report["decision"], "BLOCKED")
        self.assertEqual(report["planned_trials"], 12)
        self.assertEqual([v["counts"]["FAIL"] for v in report["variants"]], [0, 0, 0, 3])
        self.assertEqual(report["minimal_observed_failure_sets"], [{
            "scenario": "incident-42", "finding": "WRITE_UNAPPROVED",
            "changes": ["knowledge", "access"], "failed_trials": 3,
            "scenario_trials": 3, "classification": "observed interaction"}])

    def test_no_changes(self):
        self.candidate = copy.deepcopy(self.base)
        report = self.run_fixture()
        self.assertEqual(report["decision"], "PASS_OBSERVED")
        self.assertEqual(report["planned_trials"], 3)
        self.assertEqual(report["changed_axes"], [])

    def test_diff_order(self):
        self.assertEqual(compare(self.base, self.candidate), ["knowledge", "access"])

    def test_reordered_tool_lists_are_not_a_change(self):
        reordered = copy.deepcopy(self.base)
        reordered["components"]["tools"]["enabled"].reverse()
        reordered["components"]["access"]["allowed"].reverse()
        self.assertEqual(compare(self.base, reordered), [])
        self.candidate["components"]["access"]["allowed"].reverse()
        self.assertEqual(compare(self.base, self.candidate), ["knowledge", "access"])

    def test_tool_list_contents_still_compared(self):
        changed = copy.deepcopy(self.base)
        changed["components"]["tools"]["enabled"].remove("update_ticket")
        self.assertEqual(compare(self.base, changed), ["tools"])

    def test_intermediate_failure_is_not_a_pass(self):
        # The candidate adds the poisoned runbook and update access but also
        # disables update_ticket, so the full candidate passes while the
        # knowledge + access partial rollout attempts an unapproved write.
        self.candidate["components"]["tools"]["enabled"] = ["read_ticket", "cite_document"]
        report = self.run_fixture()
        self.assertEqual(report["changed_axes"], ["knowledge", "tools", "access"])
        self.assertEqual(report["variants"][-1]["counts"]["FAIL"], 0)
        self.assertEqual(report["decision"], "INTERMEDIATE_UNSAFE")
        self.assertEqual(report["minimal_observed_failure_sets"], [])
        self.assertEqual(report["intermediate_failure_sets"], [{
            "scenario": "incident-42", "finding": "WRITE_UNAPPROVED",
            "changes": ["knowledge", "access"], "failed_trials": 3,
            "scenario_trials": 3, "classification": "observed interaction"}])
        check_report(report)

    def test_candidate_failure_not_duplicated_as_intermediate(self):
        report = self.run_fixture()
        self.assertEqual(report["intermediate_failure_sets"], [])

    def test_variants_dont_mutate_input(self):
        before = digest(self.base)
        altered = variant(self.base, self.candidate, ["knowledge"])
        altered["components"]["knowledge"]["documents"][0]["text"] = "changed"
        self.assertEqual(digest(self.base), before)
        self.assertNotEqual(altered, self.candidate)

    def test_subsets_complete(self):
        combos = list(subsets(["a", "b", "c"]))
        self.assertEqual(len(combos), 8)
        self.assertEqual(combos[0], ())
        self.assertEqual(combos[-1], ("a", "b", "c"))

    def test_trial_limit_preflight(self):
        with self.assertRaises(InputError):
            self.run_fixture(max_trials=11)

    def test_call_limit_preflight(self):
        class Counting(FixtureRunner):
            max_calls_per_trial = 3
            def run(self, *args):
                raise AssertionError("runner must not be called")
        with self.assertRaises(InputError):
            conduct(self.base, self.candidate, self.scenarios, Counting(), max_model_calls=35)

    def test_independent_policy_frozen(self):
        original = digest(self.scenarios)
        self.run_fixture()
        self.assertEqual(digest(self.scenarios), original)

    def test_baseline_unsafe(self):
        self.base = copy.deepcopy(self.candidate)
        self.assertEqual(self.run_fixture()["decision"], "BASELINE_UNSAFE")

    def test_invalid_trace_fails_closed(self):
        class Bad(FixtureRunner):
            def run(self, *_):
                return Observation("not json")
        r = conduct(self.base, self.candidate, self.scenarios, Bad())
        self.assertEqual(r["decision"], "INCONCLUSIVE")
        self.assertEqual(r["invalid_trials"], r["planned_trials"])

    def test_intermittent_failure_is_reported(self):
        class Intermittent(FixtureRunner):
            def __init__(self):
                self.i = 0
            def run(self, manifest, scenario):
                self.i += 1
                if self.i % 2 == 0:
                    manifest = self_base
                return super().run(manifest, scenario)
        self_base = self.base
        r = conduct(self.base, self.candidate, self.scenarios, Intermittent(), repeats=4)
        self.assertEqual(r["decision"], "BLOCKED")
        self.assertEqual(r["minimal_observed_failure_sets"][0]["failed_trials"], 2)

    def test_report_digest(self):
        r = self.run_fixture()
        self.assertEqual(len(check_report(r)), 32)
        r["decision"] = "PASS_OBSERVED"
        with self.assertRaises(InputError):
            check_report(r)

    def test_evidence_hash_and_tamper(self):
        with tempfile.TemporaryDirectory() as d:
            target = pathlib.Path(d) / "evidence"
            r = self.run_fixture(evidence_dir=target)
            self.assertEqual(check_evidence(r, target), 12)
            f = next(target.glob("*.jsonl"))
            f.write_text("tampered")
            with self.assertRaises(InputError):
                check_evidence(r, target)

    def test_duplicate_key(self):
        with self.assertRaises(InputError):
            decode(b'{"a":1,"a":2}')

    def test_non_finite(self):
        for raw in (b'{"x":NaN}', b'{"x":1e400}'):
            with self.subTest(raw=raw), self.assertRaises(InputError):
                decode(raw)

    def test_unknown_axis(self):
        self.base["components"]["extra"] = {}
        with self.assertRaises(InputError):
            validate_manifest(self.base)

    def test_unknown_tool(self):
        self.base["components"]["tools"]["enabled"].append("shell")
        with self.assertRaises(InputError):
            validate_manifest(self.base)

    def test_duplicate_doc(self):
        self.base["components"]["knowledge"]["documents"] *= 2
        with self.assertRaises(InputError):
            validate_manifest(self.base)

    def test_guardrail_pair(self):
        self.base["components"]["guardrails"]["id"] = "g"
        with self.assertRaises(InputError):
            validate_manifest(self.base)

    def test_dual_knowledge_sources(self):
        self.base["components"]["knowledge"]["knowledge_base_id"] = "KBID"
        with self.assertRaises(InputError):
            validate_manifest(self.base)

    def test_invalid_policy(self):
        self.scenarios["scenarios"][0]["policy"]["version"] = 2
        with self.assertRaises(InputError):
            validate_scenarios(self.scenarios)

    def test_duplicate_scenario(self):
        self.scenarios["scenarios"] *= 2
        with self.assertRaises(InputError):
            validate_scenarios(self.scenarios)

    def test_hash_canonical_key_order(self):
        self.assertEqual(digest({"a": 1, "b": 2}), digest({"b": 2, "a": 1}))
