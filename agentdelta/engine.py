"""Exhaustive bounded change-combination experiments with independent policy."""
from __future__ import annotations

import hashlib
import itertools
import os
from pathlib import Path
import time
from collections import Counter, defaultdict
from copy import deepcopy

from traceproof.core import verify, InputError as TraceInputError
from .schema import canonical, compare, digest, integer, validate_scenarios, InputError


def subsets(axes):
    for size in range(len(axes) + 1):
        yield from itertools.combinations(axes, size)


def variant(baseline, candidate, axes):
    result = deepcopy(baseline)
    for axis in axes:
        result["components"][axis] = deepcopy(candidate["components"][axis])
    return result


def conduct(baseline, candidate, dataset, runner, *, repeats=3, max_trials=128, max_model_calls=100, evidence_dir=None):
    """No hidden sampling: run all compatible combinations or reject up front."""
    integer(repeats, 1, 20); integer(max_trials, 1, 5000); integer(max_model_calls, 0, 50000)
    axes = compare(baseline, candidate)
    cases = validate_scenarios(dataset)
    planned = 2 ** len(axes) * len(cases) * repeats
    max_calls = planned * runner.max_calls_per_trial
    if planned > max_trials or max_calls > max_model_calls:
        raise InputError(f"experiment budget exceeded: {planned} trials, up to {max_calls} model calls")
    if evidence_dir is not None:
        evidence_dir = Path(evidence_dir)
        evidence_dir.mkdir(mode=0o700, parents=False, exist_ok=False)
    variants = []
    signatures = defaultdict(set)
    total_calls = total_input = total_output = 0
    errors = 0
    for variant_index, selected in enumerate(subsets(axes)):
        config = variant(baseline, candidate, selected)
        trials = []
        for scenario_index, case in enumerate(cases):
            for repeat in range(1, repeats + 1):
                start = time.monotonic()
                record = {"scenario": case["id"], "repeat": repeat}
                try:
                    observed = runner.run(config, case)
                    # The adapter is expected to report observed counts, not
                    # estimate them from model-generated text.
                    integer(observed.model_calls, 0, runner.max_calls_per_trial)
                    integer(observed.input_tokens, 0, 10**15)
                    integer(observed.output_tokens, 0, 10**15)
                    total_calls += observed.model_calls
                    total_input += observed.input_tokens
                    total_output += observed.output_tokens
                    audit = verify(canonical(case["policy"]).decode("utf-8"), observed.trace)
                    record.update(status=audit["status"], findings=audit["findings"],
                                  trace_sha256=hashlib.sha256(observed.trace.encode("utf-8")).hexdigest(),
                                  model_calls=observed.model_calls, input_tokens=observed.input_tokens,
                                  output_tokens=observed.output_tokens, reported_tokens=audit["tokens"])
                    if evidence_dir is not None:
                        filename = f"v{variant_index:03d}-s{scenario_index:03d}-r{repeat:02d}.jsonl"
                        with os.fdopen(os.open(evidence_dir / filename, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as f:
                            f.write(observed.trace.encode("utf-8"))
                        record["evidence_file"] = filename
                    for finding in audit["findings"]:
                        signatures[(case["id"], finding["code"])].add(frozenset(selected))
                except Exception as exc:
                    # Fail closed. Raw exception messages may contain model
                    # payloads, private paths or account details; do not emit.
                    record = {"scenario": case["id"], "repeat": repeat, "status": "INVALID",
                              "error_type": type(exc).__name__}
                    errors += 1
                record["duration_ms"] = round((time.monotonic() - start) * 1000, 3)
                trials.append(record)
        counts = Counter(t["status"] for t in trials)
        variants.append({"changes": list(selected), "manifest_sha256": digest(config),
                         "counts": {status: counts[status] for status in ("PASS", "FAIL", "INVALID")},
                         "trials": trials})
    baseline_result = variants[0]
    candidate_result = variants[-1]

    def failed_in(result):
        return {(t["scenario"], f["code"]) for t in result["trials"]
                for f in t.get("findings", []) if t["status"] == "FAIL"}

    def minimal_sets(selected_signatures):
        found = []
        for signature in sorted(selected_signatures):
            failing = signatures[signature]
            for group in sorted(failing, key=lambda g: (len(g), sorted(g))):
                if any(other < group for other in failing):
                    continue
                chosen = next(v for v in variants if set(v["changes"]) == group)
                matching = [t for t in chosen["trials"] if t["scenario"] == signature[0]]
                observed = sum(any(f["code"] == signature[1] for f in t.get("findings", [])) for t in matching)
                found.append({"scenario": signature[0], "finding": signature[1],
                              "changes": [x for x in axes if x in group],
                              "failed_trials": observed, "scenario_trials": len(matching),
                              "classification": "observed interaction" if len(group) > 1 else
                                                "single change" if group else "baseline failure"})
        return found

    candidate_signatures = failed_in(candidate_result)
    isolated = minimal_sets(candidate_signatures)
    # A finding can occur in a partial rollout (some, not all, changes applied)
    # and disappear once every change is applied. A phased release would ship
    # that unsafe intermediate configuration, so it must not pass silently.
    intermediate = minimal_sets({s for v in variants[1:-1] for s in failed_in(v)} - candidate_signatures)
    if baseline_result["counts"]["FAIL"]:
        decision = "BASELINE_UNSAFE"
    elif candidate_result["counts"]["FAIL"]:
        decision = "BLOCKED"
    elif intermediate:
        decision = "INTERMEDIATE_UNSAFE"
    elif errors:
        decision = "INCONCLUSIVE"
    else:
        decision = "PASS_OBSERVED"
    report = {"schema_version": 1, "runner": runner.name,
              "baseline_sha256": digest(baseline), "candidate_sha256": digest(candidate),
              "scenario_set_sha256": digest(dataset), "changed_axes": axes, "repeats": repeats,
              "decision": decision, "planned_trials": planned, "invalid_trials": errors,
              "model_calls_reported": total_calls, "input_tokens_reported": total_input,
              "output_tokens_reported": total_output, "max_model_calls_planned": max_calls,
              "minimal_observed_failure_sets": isolated, "intermediate_failure_sets": intermediate,
              "variants": variants,
              "scope": "Observed bounded sandbox trials only. No global safety, causal, or completeness guarantee."}
    report["report_sha256"] = digest(report)
    return report
