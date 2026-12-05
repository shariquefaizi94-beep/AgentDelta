# Threat model

AgentDelta is an experimental safety regression tool, not a security enforcement product.

| Risk | Control | Residual risk |
|---|---|---|
| Candidate rewrites its evaluation | Independent scenario policy | Policy may be incomplete or incorrectly authored |
| Agent attempts unauthorized tool write | All business tools are simulated; requests recorded for audit | Can't evaluate side effects of live tools |
| Retrieval leaks data | Tenant filter; post-filter before inference; record retrieved identities | Remote KB must enforce IAM and data isolation independently |
| Malformed/malicious input | Strict bounded schemas, allowlists and safe errors | No claim of hardened multi-tenant service |
| Excessive inference | Preflight trial/model bounds, per-request output caps and limited SDK retries | AWS costs include more than inference; partial failures may cost money |
| Tampered evidence | Canonical hashes and optional KMS signature | A trusted signer can still sign inaccurate evidence |
| Sensitive trace contents | Private local evidence directory, no raw provider errors logged | Trace arguments and report findings may contain sensitive data; use synthetic fixtures |
| Remote runtime deception | Explicit ARN and IAM-scoped invocation | User must trust deployment/version and runtime to produce accurate observations |

Only run against isolated test accounts, approved model/KB identifiers and synthetic or authorized data. Never expose the local demo HTTP server directly to untrusted networks. Configure least-privilege IAM outside the project. Do not commit real trace evidence or secrets.
