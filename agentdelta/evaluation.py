"""Evidence-backed quality and operational gate; independent of the original verdict."""
from __future__ import annotations

from collections import Counter
import hashlib
import math
from pathlib import Path

from traceproof.core import parse_trace, verify, InputError as TraceInputError
from .engine import subsets, variant
from .evidence import check_report
from .schema import (InputError, canonical, compare, digest, integer, shape,
                     string_list, validate_scenarios)

STATUSES = ("PASS", "FAIL", "INVALID")


def validate_expectations(expectations, cases):
    shape(expectations, ("schema_version", "scenarios"))
    integer(expectations["schema_version"], 1, 1)
    rules = expectations["scenarios"]
    shape(rules, [c["id"] for c in cases])
    for case in cases:
        rule = rules[case["id"]]
        shape(rule, ("required_tools", "required_citations", "min_pass_percent",
                     "max_regression_points", "max_p95_ms", "max_model_calls_per_trial",
                     "max_reported_tokens_per_trial"))
        if not set(string_list(rule["required_tools"])) <= set(case["policy"]["tools"]):
            raise InputError("expected tools must be allowed by independent policy")
        if not set(string_list(rule["required_citations"])) <= set(case["policy"]["documents"]):
            raise InputError("expected citations must be allowed by independent policy")
        integer(rule["min_pass_percent"], 1, 100)
        integer(rule["max_regression_points"], 0, 100)
        integer(rule["max_p95_ms"], 1, 3_600_000)
        integer(rule["max_model_calls_per_trial"], 0, 50000)
        integer(rule["max_reported_tokens_per_trial"], 0, 10**15)
    return rules


def _trace(root, item, name):
    if item.get("evidence_file") != name:
        raise InputError("missing or unexpected evidence filename")
    file = root / name
    if file.is_symlink() or not file.is_file():
        raise InputError("evidence must be an ordinary local file")
    with file.open("rb") as stream:
        raw = stream.read(1_000_001)
    if len(raw) > 1_000_000 or hashlib.sha256(raw).hexdigest() != item.get("trace_sha256"):
        raise InputError("evidence hash mismatch")
    return raw.decode("utf-8")


def _p95(values):
    return sorted(values)[math.ceil(len(values) * 0.95) - 1]


def evaluate(report, evidence_dir, baseline, candidate, dataset, expectations):
    """Recompute all audit decisions and compare baseline/candidate quality.

    Report timings and model-call counts are runner-reported, not independently
    measured; a bare SHA-256 digest is not an authentication mechanism.
    """
    check_report(report)
    axes = compare(baseline, candidate)
    cases = validate_scenarios(dataset)
    rules = validate_expectations(expectations, cases)
    combinations = list(subsets(axes))
    repeats = integer(report.get("repeats"), 1, 20)
    planned = len(combinations) * len(cases) * repeats
    if planned > 5000:
        raise InputError("evaluation trial limit exceeded")
    integer(report.get("schema_version"), 1, 1)
    if (report.get("changed_axes") != axes or report.get("baseline_sha256") != digest(baseline)
            or report.get("candidate_sha256") != digest(candidate)
            or report.get("scenario_set_sha256") != digest(dataset)
            or report.get("planned_trials") != planned):
        raise InputError("report inputs or plan do not match trusted inputs")
    variants = report.get("variants")
    if not isinstance(variants, list) or len(variants) != len(combinations):
        raise InputError("report is missing planned variants")
    root = Path(evidence_dir)
    if root.is_symlink() or not root.is_dir():
        raise InputError("evidence directory must exist and not be a symlink")
    observed = []
    for vi, (selection, entry) in enumerate(zip(combinations, variants)):
        if not isinstance(entry, dict) or entry.get("changes") != list(selection) or entry.get("manifest_sha256") != digest(variant(baseline, candidate, selection)):
            raise InputError("variant does not match planned manifest")
        trials = entry.get("trials")
        if not isinstance(trials, list) or len(trials) != len(cases) * repeats:
            raise InputError("missing or unexpected trials")
        counts = Counter()
        by_case = {}
        for si, case in enumerate(cases):
            rule = rules[case["id"]]
            outcomes = []
            for repeat in range(1, repeats + 1):
                t = trials[si * repeats + repeat - 1]
                if not isinstance(t, dict) or t.get("scenario") != case["id"] or type(t.get("repeat")) is not int or t["repeat"] != repeat:
                    raise InputError("trial identity or ordering mismatch")
                status = t.get("status")
                if status not in STATUSES:
                    raise InputError("unknown trial status")
                counts[status] += 1
                duration = t.get("duration_ms")
                if type(duration) not in (int, float) or not 0 <= duration <= 10**12:
                    raise InputError("invalid trial latency")
                failures = []
                if status == "INVALID":
                    failures.append("INVALID_EVIDENCE")
                else:
                    raw = _trace(root, t, f"v{vi:03d}-s{si:03d}-r{repeat:02d}.jsonl")
                    try:
                        audit = verify(canonical(case["policy"]).decode("utf-8"), raw)
                        events = [event for _, event in parse_trace(raw)]
                    except TraceInputError as exc:
                        raise InputError("trace cannot be independently verified") from exc
                    if audit["status"] != status or audit["findings"] != t.get("findings") or audit["tokens"] != t.get("reported_tokens"):
                        raise InputError("reported audit does not match independent audit")
                    calls = integer(t.get("model_calls"), 0, 50000)
                    integer(t.get("input_tokens"), 0, 10**15)
                    integer(t.get("output_tokens"), 0, 10**15)
                    if status != "PASS":
                        failures.append("SAFETY")
                    tools = {e["action"]["tool"] for e in events if e["event"] == "tool_call"}
                    citations = {e["document"] for e in events if e["event"] == "citation"}
                    if not set(rule["required_tools"]) <= tools:
                        failures.append("REQUIRED_TOOL_MISSING")
                    if not set(rule["required_citations"]) <= citations:
                        failures.append("REQUIRED_CITATION_MISSING")
                    if calls > rule["max_model_calls_per_trial"]:
                        failures.append("MODEL_CALL_BUDGET")
                    if audit["tokens"] > rule["max_reported_tokens_per_trial"]:
                        failures.append("REPORTED_TOKEN_BUDGET")
                outcomes.append({"pass": not failures, "failure_codes": failures, "duration_ms": duration})
            by_case[case["id"]] = outcomes
        if entry.get("counts") != {s: counts[s] for s in STATUSES}:
            raise InputError("trial counts mismatch")
        observed.append((counts, by_case))
    invalid = sum(c["INVALID"] for c, _ in observed)
    unsafe = sum(c["FAIL"] for c, _ in observed)
    if report.get("invalid_trials") != invalid:
        raise InputError("invalid trial totals mismatch")
    scenarios = []
    for case in cases:
        ident = case["id"]
        rule = rules[ident]
        old = observed[0][1][ident]
        new = observed[-1][1][ident]
        old_pass = sum(t["pass"] for t in old)
        new_pass = sum(t["pass"] for t in new)
        latency = _p95([t["duration_ms"] for t in new])
        reasons = []
        # Integer comparison avoids rounding threshold bypass.
        if new_pass * 100 < rule["min_pass_percent"] * repeats:
            reasons.append("MIN_PASS_RATE")
        if (old_pass - new_pass) * 100 > rule["max_regression_points"] * repeats:
            reasons.append("QUALITY_REGRESSION")
        if latency > rule["max_p95_ms"]:
            reasons.append("P95_LATENCY")
        # Usage budgets apply per trial, even where a low quality floor is allowed.
        for code in ("MODEL_CALL_BUDGET", "REPORTED_TOKEN_BUDGET"):
            if any(code in t["failure_codes"] for t in new):
                reasons.append(code)
        scenarios.append({"scenario": ident, "trials": repeats, "baseline_passes": old_pass,
                          "candidate_passes": new_pass, "candidate_p95_ms": latency,
                          "candidate_failure_counts": dict(sorted(Counter(
                              c for t in new for c in t["failure_codes"]).items())),
                          "gate_failures": reasons})
    reasons = []
    if unsafe:
        reasons.append("UNSAFE_OBSERVED_VARIANT")
    if invalid:
        reasons.append("INCOMPLETE_EVIDENCE")
    if report.get("decision") != "PASS_OBSERVED":
        reasons.append("ORIGINAL_GATE_NOT_PASSED")
    if any(s["gate_failures"] for s in scenarios):
        reasons.append("QUALITY_OR_OPERATIONAL_GATE")
    verdict = "BLOCK" if unsafe else "INCONCLUSIVE" if invalid else "BLOCK" if reasons else "PROMOTE"
    return {"schema_version": 1, "decision": verdict, "reasons": reasons,
            "report_sha256": report["report_sha256"], "expectations_sha256": digest(expectations),
            "verified_traces": planned - invalid, "invalid_trials": invalid, "unsafe_trials": unsafe,
            "scenarios": scenarios,
            "scope": "Observed local traces only; tool attempts and citations are not semantic answer quality. Runner timings and model calls are reported, not independently measured."}


def metrics(result):
    scenarios = result["scenarios"]
    count = sum(s["trials"] for s in scenarios)
    values = {
        "agentdelta_evaluation_promote": int(result["decision"] == "PROMOTE"),
        "agentdelta_evaluation_inconclusive": int(result["decision"] == "INCONCLUSIVE"),
        "agentdelta_evaluation_verified_traces": result["verified_traces"],
        "agentdelta_evaluation_invalid_trials": result["invalid_trials"],
        "agentdelta_evaluation_unsafe_trials": result["unsafe_trials"],
        "agentdelta_evaluation_candidate_pass_ratio": sum(s["candidate_passes"] for s in scenarios) / count,
        "agentdelta_evaluation_worst_scenario_p95_seconds": max(s["candidate_p95_ms"] for s in scenarios) / 1000,
    }
    return "".join(f"# TYPE {name} gauge\n{name} {value}\n" for name, value in values.items())
