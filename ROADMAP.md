# Roadmap

## v0.2.0 — release gates for partial rollouts

- [x] Report findings seen only in partial combinations (`intermediate_failure_sets`) and block them with `INTERMEDIATE_UNSAFE` (exit 1)
- [x] Compare tool and access lists as sets, so reordering is not a change
- [x] Report explorer on GitHub Pages; AgentCore runtime image on GitHub Container Registry

## v0.1.0 — bounded change experiments

- [x] Six-axis snapshots and exhaustive subset planner
- [x] Deterministic interaction fixture and TraceProof integration
- [x] Bedrock, retrieval and AgentCore adapters with mocked tests
- [x] Report hashing, optional local evidence and KMS signing
- [x] CLI, local report explorer, CI definitions, AgentCore deployment template

## Next

- [x] Floci emulator integration lab (Bedrock proxy, KMS, S3, AgentCore registry/stub)
- [ ] Live isolated AWS smoke test and redacted benchmark evidence
- [x] Evidence-backed deterministic quality and operational gate with Prometheus snapshots (main, unreleased)
- [ ] Versioned corpus snapshots, broader scenario packs and semantic quality evaluation
- [ ] Parallel execution with explicit per-account throttling
- [ ] Cost estimates from current region/model prices and actual billing reconciliation
- [ ] Comparative study of combinatorial testing methods vs full enumeration
