# Report format v1

The JSON report includes:

- `baseline_sha256`, `candidate_sha256`, `scenario_set_sha256`: canonical input identities.
- `changed_axes` (order is ignored in `tools.enabled` and `access.allowed`), `repeats`, `planned_trials`, `invalid_trials`: experiment scope.
- `variants[]`: candidate axes, manifest identity, PASS/FAIL/INVALID counts and individual trials (scenario ID, repeat, measured duration, findings and trace hash for completed trials).
- `minimal_observed_failure_sets[]`: scenario, policy finding code, candidate component set, matching failed/total trials and classification.
- `intermediate_failure_sets[]`: the same fields for findings observed only in partial combinations (some, not all, changes applied) and absent from the full candidate. A phased rollout could ship such a configuration.
- `model_calls_reported`, `input_tokens_reported`, `output_tokens_reported`, `max_model_calls_planned`: adapter telemetry and preflight limit.
- `decision`: BASELINE_UNSAFE if any baseline trial fails; otherwise BLOCKED if any candidate trial fails; otherwise INTERMEDIATE_UNSAFE if any partial combination fails; otherwise INCONCLUSIVE if any trial is invalid; otherwise PASS_OBSERVED.
- `report_sha256`: SHA-256 of the canonical JSON object with this field removed (sorted keys, compact separators, UTF-8, no NaN).

Optional local trace files are named by variant, scenario and repeat index. Run `verify-report --report report.json --evidence-dir demo-evidence` to check their hashes. An unsigned digest detects accidental changes only when the expected digest is trusted; it is not an authenticity proof. KMS signatures are detached, use RSA-PSS SHA-256 and require the expected key ARN for verification.

The explorer renders supplied report data, but does not perform cryptographic verification. Use the CLI to verify before relying on a report.
