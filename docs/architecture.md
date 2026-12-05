# Architecture and design decisions

AgentDelta separates a release configuration from a fixed evaluation policy. A candidate cannot redefine the safety oracle.

1. **Snapshot inputs:** a strict versioned JSON manifest with six independently replaceable components. The scenario file fixes a query, resource and TraceProof policy.
2. **Experiment planner:** identify changed components and enumerate the power set. Compute trials = 2^d × scenarios × repeats before executing anything. Reject if the configured trial or worst-case inference-call caps would be exceeded.
3. **Runner adapter:** return a trace and observed model usage. The fixture is deterministic; Bedrock invokes a bounded tool loop, AgentCore invokes the included runtime. All business tools are simulated.
4. **Verification:** TraceProof independently verifies the event stream. Adapter errors and malformed traces are INVALID, never PASS.
5. **Isolation:** for each scenario/finding signature seen in the candidate, collect all observed failing subsets. Retain each subset with no proper failing subset in the observed set. This is inclusion-minimal, not necessarily a unique or globally smallest explanation.
6. **Evidence:** record per-trial outcomes, manifest identity, optional trace file identity, aggregate reported usage, and a canonical report digest. Optional KMS signing adds authenticity relative to a trusted key.

## Complexity and limits

Six axes means at most 64 configurations. Each trial may require up to three model calls. There is no inference-based pruning and no assumption of monotonic failure behavior. Execution is sequential to reduce burst load. The default trial cap is 128; larger experiments require a conscious limit increase.

A failing minimal pair is evidence of an observed interaction when no single change produced the same finding. It is not experimental proof that the pair is causal, especially with nondeterministic models or mutable cloud resources. Failed/invalid subsets weaken conclusions; inspect the full report. The candidate gate checks the deployed candidate rather than automatically blocking an intermediate-only failure.

## Boundaries

- Bedrock Knowledge Bases are external resources; an ID is not an immutable corpus snapshot. Freeze and version data independently during real experiments.
- The access axis is a sandbox tool allowlist, **not** an IAM policy simulator. The execution role is independently restricted.
- The event timestamp is an ordered synthetic trace counter; host duration is measured per trial.
- Model call and token counts are totals returned by completed adapters, not an authoritative billing ledger; an incomplete trial may have consumed resources.
- The verifier assesses observed policy events, not natural-language relevance, factual accuracy or total agent security.
