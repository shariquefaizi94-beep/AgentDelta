# AWS certification skill map

This portfolio maps to the [official AIP-C01 exam guide](https://docs.aws.amazon.com/aws-certification/latest/ai-professional-01.html). It is not an official exam project or a claim of full domain coverage.

| Exam domain (weight) | Evidence in AgentDelta |
|---|---|
| 1 · Foundation models, data and compliance (31%) | Bedrock model selection and inference controls, tenant-filtered retrieval, independent data policy |
| 2 · Integration and implementation (26%) | Converse tool-use protocol, AgentCore invocation, container runtime, CloudFormation deployment template |
| 3 · Safety, security and governance (20%) | Guardrail configuration, simulated write attempts, independent TraceProof policy, least-privilege AWS guidance, KMS signing |
| 4 · Operational efficiency (12%) | Trial/call preflight, bounded responses, usage and timing telemetry, explicit cloud opt-in |
| 5 · Validation and troubleshooting (11%) | Repeated change experiments, minimal observed failure isolation, fail-closed handling, unit tests and CI |

**Current evidence:** local synthetic experiment; automated tests; mock API integrations. **Next evidence:** deploy an isolated AWS environment, run a small authorized comparison, capture real token/latency metrics and publish an appropriately redacted report. Do not represent mock tests as live AWS results.

The [Floci integration lab](floci.md) adds account-free SDK protocol validation for the Bedrock proxy, KMS evidence signing, S3 evidence archival and AgentCore metadata/stub handling. Emulator latency and synthetic token usage are not production AWS measurements.
