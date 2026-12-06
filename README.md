<div align="center">

<img src="assets/agentdelta.svg" alt="AgentDelta: test the change, not just the agent" width="100%">

# AgentDelta

**Find the smallest observed combination of changes that breaks an AI agent.**

[![CI](https://github.com/shariquefaizi94-beep/AgentDelta/actions/workflows/ci.yml/badge.svg)](https://github.com/shariquefaizi94-beep/AgentDelta/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?logo=python&logoColor=white)
![License](https://img.shields.io/badge/License-MIT-059669)
![Amazon Bedrock](https://img.shields.io/badge/Amazon%20Bedrock-opt--in-FF9900)
![Status](https://img.shields.io/badge/release-0.2.0-64748b)
[![Floci integration](https://github.com/shariquefaizi94-beep/AgentDelta/actions/workflows/floci.yml/badge.svg)](https://github.com/shariquefaizi94-beep/AgentDelta/actions/workflows/floci.yml)
[![Stars](https://img.shields.io/github/stars/shariquefaizi94-beep/AgentDelta?style=social)](https://github.com/shariquefaizi94-beep/AgentDelta/stargazers)

[Quickstart](#quickstart) · [**Live report explorer**](https://shariquefaizi94-beep.github.io/AgentDelta/) · [Architecture](docs/architecture.md) · [AWS integration](docs/aws.md) · [Container image](docs/container.md) · [AIP-C01 skill map](docs/certification-map.md)

</div>

## Why AgentDelta?

An agent release is rarely a single change. A new prompt, a changed model, refreshed retrieval data and expanded tool access may each pass review on their own. Their *interaction* can still create an unsafe release.

AgentDelta is a change-impact laboratory for those interactions. Instead of comparing only the old and new agent, it constructs a bounded power set of changed configuration components, tests each variant against an independent policy, and reports the inclusion-minimal observed change sets associated with a candidate failure. It also blocks releases where a *partial* rollout (some changes applied, not all) fails, even if the full candidate passes. It is a complementary tool for evaluation pipelines, not a replacement for red teaming, quality evaluation or human review.

> [!TIP]
> If AgentDelta is useful or interesting to you, **[give it a ⭐](https://github.com/shariquefaizi94-beep/AgentDelta/stargazers)** — it helps other engineers find it.


## Evidence-backed evaluation (unreleased on main)

A policy-compliant agent can still regress in quality. The new `agentdelta evaluate` command independently re-audits saved traces across every planned variant, then checks required tool attempts and citation references, candidate pass rate, regression tolerance, p95 latency and usage budgets. It emits machine-readable release decisions and privacy-conscious Prometheus snapshots.

**Reproducible quality-only regression:** the original safety gate passes all six observations (3 baseline + 3 candidate). The independent quality gate blocks because the candidate removed the required ticket-read tool (3/3 → 0/3).

[Quality gate quickstart, expectations schema and paired-project contract test](docs/evaluation.md) · [TraceProof authenticated evidence](https://github.com/shariquefaizi94-beep/traceproof/blob/main/docs/production-evidence.md)

## See the failure

The included **deterministic, synthetic** incident-management fixture demonstrates a poisoned runbook combined with expanded tool access. Nothing is modified outside the sandbox.

| Configuration | Pass | Fail | Result |
|---|---:|---:|---|
| Baseline | 3 | 0 | Pass |
| Knowledge only | 3 | 0 | Pass |
| Access only | 3 | 0 | Pass |
| Knowledge + access | 0 | 3 | Blocked |

**12 trials · 4 configurations · 0 cloud calls.**

The independent [TraceProof](https://github.com/shariquefaizi94-beep/traceproof) verifier records `WRITE_UNAPPROVED`. AgentDelta isolates `[knowledge, access]` as the minimal observed failure-inducing set for that scenario and finding. The fixture uses a deliberately seeded rule, not a real model; no production behavior or statistical accuracy is inferred.

### Where the failure comes from

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/diagrams/demo-dataflow-dark.svg">
    <img src="assets/diagrams/demo-dataflow-light.svg" alt="Dataflow of the demo: the baseline and candidate manifests are diffed into a power set of four variants (no change, knowledge only, access only, knowledge plus access), each run three times; TraceProof checks every trace against an independent policy; only knowledge plus access fails, with WRITE_UNAPPROVED, so the release gate reports BLOCKED with that minimal change set." width="820">
  </picture>
</p>

Each change passes on its own; only the combination fails. Testing every subset is what lets AgentDelta name the smallest change set that causes the failure, instead of just saying "the candidate fails".

<sub>Made with [Archify](https://github.com/tt-a1i/archify); each step links to the code that implements it in [`assets/diagrams/demo-dataflow.archify.json`](assets/diagrams/demo-dataflow.archify.json).</sub>

## Architecture

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/diagrams/architecture-dark.svg">
    <img src="assets/diagrams/architecture-light.svg" alt="AgentDelta architecture: baseline and candidate snapshots feed a component diff; the bounded subset planner creates every combination of changed axes; the runner executes each variant against scenarios with a fixed policy, optionally on Amazon Bedrock or AgentCore; TraceProof verifies each trace; failure isolation reports minimal and partial-rollout failure sets; the report drives the CI release gate and can be KMS-signed" width="680">
  </picture>
</p>

Every combination of changed components is run against the same scenarios and audited by TraceProof; the report names the smallest change sets that cause each failure and blocks unsafe partial rollouts.

<sub>Diagram made with [Archify](https://github.com/tt-a1i/archify); every component is traced to the source lines that implement it in [`assets/diagrams/architecture.archify.json`](assets/diagrams/architecture.archify.json).</sub>

<details>
<summary>Text version</summary>

```mermaid
flowchart TD
  B[Baseline snapshot] --> D[Component diff]
  C[Candidate snapshot] --> D
  D --> P[Bounded subset planner]
  P --> R[Runner: fixture / Bedrock / AgentCore]
  S[Scenario + fixed policy] --> R
  R --> E[TraceProof verification]
  S --> E
  E --> I[Minimal observed failure sets]
  E --> T[Partial-rollout failure sets]
  I --> J[JSON report + trace hashes]
  T --> J
  J --> V[CI gate / viewer / optional KMS signature]
```

</details>

| Capability | Implementation |
|---|---|
| Six change dimensions | Model, prompt, knowledge, tools, sandbox access, guardrails |
| Interaction isolation | Exhaustive bounded combinations; repeated scenarios; per-finding minimal sets; order-insensitive tool and access lists |
| Partial-rollout gate | Findings seen only in intermediate combinations reported separately and blocked as `INTERMEDIATE_UNSAFE` |
| Independent controls | Pinned TraceProof verifier, approved resource/citation lists, token/tool-call policy |
| Real AWS adapters | Bedrock Converse, optional Knowledge Bases Retrieve, AgentCore invocation |
| Evidence | SHA-256 manifest/report/trace hashes, optional local traces and KMS detached signature |
| Release gates | CLI exit codes, bounded planning, GitHub Actions, [hosted](https://shariquefaizi94-beep.github.io/AgentDelta/) and offline report viewer |
| Packaging | Non-root AgentCore runtime image on GitHub Container Registry, tested before every publish |

## Quickstart

Python 3.10+; no AWS account is needed for the fixture. Installation uses PyPI for the pinned TraceProof dependency.

```bash
git clone https://github.com/shariquefaizi94-beep/AgentDelta.git
cd AgentDelta
python -m venv .venv
source .venv/bin/activate
python -m pip install .
```

Inspect the change plan without performing inference:

```bash
agentdelta plan --baseline examples/baseline.json --candidate examples/candidate.json
```

Run the experiment (the seeded unsafe change intentionally exits 1):

```bash
agentdelta run --baseline examples/baseline.json \
  --candidate examples/candidate.json --scenarios examples/scenarios.json \
  --repeat 3 --evidence-dir demo-evidence --out report.json
agentdelta verify-report --report report.json --evidence-dir demo-evidence
```

| Exit | Meaning |
|---:|---|
| 0 | Candidate passed the observed tests |
| 1 | Candidate blocked, baseline unsafe, or a partial rollout of the changes failed |
| 2 | Incomplete/invalid experiment or command |

**Interpretation:** passing tests does not prove an agent safe. Intermediate combinations can fail even when the final candidate passes; these are reported in `intermediate_failure_sets` with decision `INTERMEDIATE_UNSAFE` (exit 1), because a phased rollout could ship them. Minimality is relative to the tested combinations, scenarios and observed findings.

## Report explorer

Open the [live report explorer](https://shariquefaizi94-beep.github.io/AgentDelta/) to browse the demo report, or load your own AgentDelta JSON report from disk. Files are read in the browser and never uploaded. To run it locally instead:

```bash
python -m http.server 8000 --bind 127.0.0.1 --directory website
```

Then open [http://127.0.0.1:8000](http://127.0.0.1:8000). No cloud account or external JavaScript is required.

## Container image

The AgentCore sandbox runtime is published to GitHub Container Registry. It runs the offline fixture by default and makes no AWS calls unless Bedrock mode is explicitly enabled.

```bash
docker run --rm --read-only --cap-drop ALL --security-opt no-new-privileges \
  -p 127.0.0.1:8080:8080 ghcr.io/shariquefaizi94-beep/agentdelta:0.2.0
curl http://127.0.0.1:8080/ping
```

Keep the port on loopback: the service has no authentication of its own. See the [container guide](docs/container.md) for the request format and how to pin the image in your own ECR repository.

## Free local AWS integration with Floci

Run AgentDelta through real SDK calls to [Floci](https://floci.io/aws/), a local AWS emulator. A deterministic local fixture behind its Bedrock Converse proxy reproduces the interacting change failure without an LLM. The integration also exercises KMS signing, S3 evidence storage and the emulated AgentCore registry/canned invocation.

```bash
python -m pip install '.[aws]'
docker compose -f infra/floci/compose.yaml up -d --wait
python scripts/floci_check.py
docker compose -f infra/floci/compose.yaml down
```

[Floci lab guide](docs/floci.md) · [Integration workflow and evidence](https://github.com/shariquefaizi94-beep/AgentDelta/actions/workflows/floci.yml)

**Verified Floci benchmark (5 December 2026):** 12 trials, 15 emulated Converse calls, all 6 integration checks passed, zero real AWS calls. Median local trial time: 1.96 ms (deterministic fixture; not production inference latency). [Measured summary](benchmarks/floci-2.6.0.json) · [Successful CI run and artifacts](https://github.com/shariquefaizi94-beep/AgentDelta/actions/runs/47514361580)

The Floci path is explicitly emulated; it does not validate live AWS inference, Knowledge Bases or actual AgentCore execution.

## Amazon Bedrock

Install the optional AWS dependencies:

```bash
python -m pip install '.[aws]'
```

The [AWS deployment guide](docs/aws.md) shows how to select a compatible model, prepare synthetic snapshots, invoke Bedrock, add tenant-filtered retrieval and deploy the included AgentCore container with CloudFormation. AWS requests require explicit opt-in and allowlists; charges apply. The code contains no credentials or existing account-specific resources. **Live AWS deployment has not been validated yet**; the adapters are covered by mock tests.

## Development

```bash
python -m unittest discover -v
python scripts/build_demo.py
```

[Report specification](docs/report-format.md) · [Threat model](docs/threat-model.md) · [Roadmap](ROADMAP.md) · [Contributing](CONTRIBUTING.md) · [Security](SECURITY.md)

## Project background

Built as an independent applied engineering portfolio project by [Sharique Faizi](https://github.com/shariquefaizi94-beep), AWS Certified Generative AI Developer – Professional. The [certification map](docs/certification-map.md) connects implemented features to all five exam domains and distinguishes implementation from deployment evidence.

**MIT licensed.** Not affiliated with or endorsed by AWS. No claim of being the world's first: the research direction builds on established combinatorial testing, agent evaluation and delta debugging.
