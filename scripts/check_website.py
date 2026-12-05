"""Validate the published report identities and measured benchmark snapshot."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "website"


def verify(name):
    report = json.loads((SITE / name).read_text())
    expected = report.pop("report_sha256")
    actual = hashlib.sha256(json.dumps(report, sort_keys=True, ensure_ascii=False,
                                      separators=(",", ":"), allow_nan=False).encode()).hexdigest()
    if expected != actual:
        raise ValueError(f"Report digest mismatch: {name}")
    return report, actual


def main():
    fixture, _ = verify("report.json")
    floci, digest = verify("floci-report.json")
    summary = json.loads((SITE / "floci-summary.json").read_text())
    published = json.loads((ROOT / "benchmarks" / "floci-2.6.0.json").read_text())
    assert summary == published
    assert fixture["runner"] == "fixture"
    assert floci["runner"] == "floci-bedrock-proxy-fixture"
    assert digest == summary["report_sha256"]
    assert floci["decision"] == "BLOCKED"
    assert floci["planned_trials"] == summary["trial_count"] == 12
    assert len(floci["variants"]) == summary["configurations"] == 4
    assert floci["model_calls_reported"] == summary["reported_model_calls"] == 15
    assert summary["cloud_calls"] == 0 and len(summary["checks"]) == 6
    assert all(value == "PASS" for value in summary["checks"].values())
    assert floci["minimal_observed_failure_sets"][0]["changes"] == ["knowledge", "access"]
    print("Verified website fixture, Floci report and benchmark consistency.")


if __name__ == "__main__":
    main()
