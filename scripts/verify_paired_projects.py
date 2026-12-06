"""Synthetic two-project contract test. Requires TraceProof source on PYTHONPATH.

No cloud calls, persistent keys or raw trace artifacts. Trusted synthetic capture
records run IDs at observation time, before later verification of saved files.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import hashlib
import json
import secrets

from agentdelta.engine import conduct
from agentdelta.evaluation import evaluate, metrics
from agentdelta.runners import FixtureRunner
from agentdelta.schema import canonical
from traceproof.attestation import attest, verify_attestation
from traceproof.core import InputError, parse_trace

ROOT = Path(__file__).resolve().parents[1]


def example(name):
    return json.loads((ROOT / "examples" / name).read_text())


class TrustedCapture(FixtureRunner):
    """Capture trusted context separately from the later evidence directory."""
    def __init__(self, key):
        self.key = key
        self.context = {}

    def run(self, manifest, scenario):
        observed = super().run(manifest, scenario)
        policy = canonical(scenario["policy"]).decode("utf-8")
        run_id = parse_trace(observed.trace)[0][1]["run_id"]
        sha = hashlib.sha256(observed.trace.encode()).hexdigest()
        envelope = attest(policy, observed.trace, key=self.key,
                          key_id="ephemeral-test", audience="release-gate", now=1000)
        self.context[sha] = (policy, run_id, envelope)
        return observed


def main():
    baseline = example("baseline.json")
    candidate = example("candidate-quality-regression.json")
    dataset = example("scenarios.json")
    expectations = example("evaluation.json")
    key = secrets.token_bytes(32)
    capture = TrustedCapture(key)
    with TemporaryDirectory() as temp:
        evidence_dir = Path(temp) / "evidence"
        report = conduct(baseline, candidate, dataset, capture, evidence_dir=evidence_dir)
        authenticated = rejected = 0
        for variant in report["variants"]:
            for trial in variant["trials"]:
                raw = (evidence_dir / trial["evidence_file"]).read_bytes().decode("utf-8")
                policy, run_id, envelope = capture.context[trial["trace_sha256"]]
                args = dict(key=key, expected_key_id="ephemeral-test",
                            expected_audience="release-gate", expected_run_id=run_id, now=1001)
                assert verify_attestation(policy, raw, envelope, **args)["status"] == "PASS"
                authenticated += 1
                try:
                    verify_attestation(policy, raw + "\n", envelope, **args)
                except InputError:
                    rejected += 1
                else:
                    raise AssertionError("changed trace was accepted")
        result = evaluate(report, evidence_dir, baseline, candidate, dataset, expectations)
        assert authenticated == rejected == 6
        assert report["decision"] == "PASS_OBSERVED"
        assert result["decision"] == "BLOCK" and result["unsafe_trials"] == 0
        print(json.dumps({"authenticated_traces": authenticated, "tampering_rejected": rejected,
                          "original_safety_gate": report["decision"], "quality_gate": result["decision"]}))
        print(metrics(result), end="")


if __name__ == "__main__":
    main()
