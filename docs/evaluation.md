# Evidence-backed quality gate (main, unreleased)

Safety compliance alone does not establish usefulness. The `evaluate` command
takes the original baseline and candidate manifests, trusted scenario set,
independent quality requirements, experiment report, and saved local traces.

```mermaid
flowchart TD
  A[Baseline and candidate] --> B[Bounded variants]
  B --> C[JSONL evidence]
  C --> D[Independent TraceProof audit]
  D --> E[Quality and operational gate]
  F[Trusted scenario expectations] --> E
  E --> G{Promote observed candidate?}
  G -->|Yes| H[PROMOTE]
  G -->|No| I[BLOCK or INCONCLUSIVE]
```

The gate verifies report digest, exact input and variant digests, full planned
trial coverage and per-trial evidence hashes. It reruns the independent policy
for **all** valid observations. An unsafe intermediate variant still blocks
promotion; incomplete trials cannot produce PROMOTE.

## Reproduce a quality-only failure

From a checkout of main with `pip install .` (using a virtual environment),
run the deterministic synthetic fixture. No AWS calls occur.

```bash
agentdelta run --baseline examples/baseline.json \
  --candidate examples/candidate-quality-regression.json \
  --scenarios examples/scenarios.json --evidence-dir quality-evidence \
  --out quality-report.json

agentdelta evaluate --baseline examples/baseline.json \
  --candidate examples/candidate-quality-regression.json \
  --scenarios examples/scenarios.json --expectations examples/evaluation.json \
  --evidence-dir quality-evidence --report quality-report.json
```

The original report is `PASS_OBSERVED`. The second command exits 1 and
returns `BLOCK`: the baseline made the required read-ticket attempt in all 3
repetitions, whereas the candidate removed read access (0/3). All six traces
remain policy-compliant. Repeat the experiment with the baseline as both inputs
and a new evidence directory to verify the positive control.

## Expectation schema (v1)

Every scenario in the trusted dataset must have exactly one entry:

| Field | Meaning |
|---|---|
| required_tools | Policy-allowed tool attempts that must appear |
| required_citations | Policy-allowed document IDs that must be cited |
| min_pass_percent | Minimum candidate per-scenario pass rate (1–100) |
| max_regression_points | Maximum allowed baseline-to-candidate percentage-point drop |
| max_p95_ms | Candidate per-scenario nearest-rank p95 wall time (milliseconds) |
| max_model_calls_per_trial | Hard budget on runner-reported calls |
| max_reported_tokens_per_trial | Hard budget on audited reported tokens |

The gate uses exact integer comparisons for rate thresholds. Candidate budget
breaches block independently of the pass-rate allowance. Latency includes
runner overhead and is measured by the original experiment; fixture times are
not cloud latency. Reports include scenario-level diagnostics and input hashes.
Exit codes: PROMOTE=0, BLOCK=1, INCONCLUSIVE or invalid input=2.

## Observability and trust

Pass the same arguments to `agentdelta evaluate --format prometheus` to obtain
Prometheus gauge snapshots with aggregate counts, pass ratio and worst-scenario
p95 in seconds. No raw trace fields or dynamic labels enter the metrics. Use a
controlled collector and keep raw traces out of public artifacts. Small-repeat
p95 is descriptive, not a statistically reliable production service SLO.

The original report digest detects accidental modification but is not
authentication. An attacker who controls both report and traces can forge them.
Use trusted execution capture, an externally controlled dataset and expectation
file, and optionally validate the existing KMS report signature with an
independently trusted key before evaluation. The companion
[TraceProof evidence guide](https://github.com/shariquefaizi94-beep/traceproof/blob/main/docs/production-evidence.md)
describes context-bound authentication of individual audit artifacts on its main
branch; it is not required by this gate. Report timings and model-call counts
are runner-reported. Required tool events represent attempted actions, not
successful external effects; citations prove references, not answer correctness.
Semantic correctness, groundedness, live AWS smoke tests, and robust sampling
remain necessary for real deployment.

## Paired-project contract test

CI additionally checks out a pinned TraceProof source commit, issues an
ephemeral key in memory, captures run context in the synthetic runner, authenticates
all six traces, rejects a one-byte change to each, and confirms the quality gate
still blocks. Run the same demonstration from the AgentDelta checkout:

```bash
git clone https://github.com/shariquefaizi94-beep/traceproof.git ../traceproof-paired
git -C ../traceproof-paired checkout 0e9e4fc0937f6477d78356d388624a45a68f5f2f
PYTHONPATH=.:../traceproof-paired python scripts/verify_paired_projects.py
```

The key and trusted capture context are intentionally ephemeral in this
single-process synthetic test. A real distributed deployment requires separate
trusted issuer/consumer processes, secure key distribution, and durable replay
state. No raw traces or keys are uploaded by the contract test.
