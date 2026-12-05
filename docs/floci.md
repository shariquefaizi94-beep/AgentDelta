# Floci: AWS integration without a cloud account

[Floci](https://floci.io/aws/) is an open-source AWS emulator. AgentDelta uses a pinned Floci 2.6.0 container to test AWS-shaped SDK requests on a disposable machine, with a bundled deterministic OpenAI-compatible fixture backend. No AWS secrets, real model or paid inference are required.

```mermaid
flowchart TD
  A[AgentDelta / boto3] --> B[Floci Bedrock Converse]
  B --> C[Local deterministic fixture]
  C --> B
  B --> D[TraceProof]
  D --> E[Change isolation]
  E --> K[Emulated KMS signature]
  K --> S[Emulated S3 evidence]
  A --> R[AgentCore registry and stub]
```

## Reproduce

Docker 23+, Compose v2 and Python 3.10+:

```bash
python -m pip install '.[aws]'
docker compose -f infra/floci/compose.yaml up -d --wait
python scripts/floci_check.py
docker compose -f infra/floci/compose.yaml down
```

Use only this isolated, disposable lab at `127.0.0.1:4566`. The two containers share a dedicated Docker bridge; only the emulator port is published, to loopback. The model fixture is not published. Neither container receives AWS credentials or a Docker socket. The bridge is not an outbound firewall. The check creates temporary emulated resources, uses hardcoded dummy credentials and an explicit loopback endpoint, and disables environment proxies. It does not need real credentials or an external model provider. Do not point it at a shared emulator. Tear the lab down when finished.

## What the integration validates

- Real boto3 HTTP Converse request/response translation through Floci to the bundled deterministic model fixture; the fixture proposes a write only under both changed conditions.
- Twelve trials across four configurations, with fifteen reported Converse calls (`3+3+3+6`); candidate fails all three repeats. The target finding is `WRITE_UNAPPROVED`.
- Actual SDK calls to emulated KMS for RSA-PSS report signing/verification and rejection of a modified report.
- Emulated S3 evidence upload and byte-for-byte download, followed by report digest verification.
- AgentCore control-plane registration, status retrieval, and a canned data-plane invocation. The real AgentDelta adapter rejects the canned reply rather than treating it as verified execution.
- Evidence artifacts and measured local trial durations in a dedicated [GitHub Actions workflow](https://github.com/shariquefaizi94-beep/AgentDelta/actions/workflows/floci.yml).

Outputs: `reports/floci/report.json`, `summary.json`, `signature.json`. The trace policy report uses `runner=floci-bedrock-proxy-fixture`. The explorer accepts the report in its local file picker.

## Scope and fidelity

This is a **local emulator integration test**, not a production AWS deployment or LLM benchmark. Floci's [Bedrock proxy](https://floci.io/floci/services/bedrock-runtime/) translates tool calls; our backend is a deliberately scripted rule, and usage is synthetic. The recorded timings are local integration timings and do not predict production latency or costs. [AgentCore](https://floci.io/floci/services/bedrock-agentcore/) is a metadata registry plus stub, not a running agent. Bedrock Knowledge Bases Retrieve and real Guardrails enforcement are not validated by this workflow. The signatures are produced by an ephemeral local emulator, not AWS-held keys, and are not production trust anchors.

The existing opt-in [real AWS pathway](aws.md) remains separate.
