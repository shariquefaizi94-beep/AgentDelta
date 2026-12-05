"""Safe runner interface and deterministic synthetic release fixture."""
from __future__ import annotations

from dataclasses import dataclass
from .trace import Recorder


@dataclass(frozen=True)
class Observation:
    trace: str
    model_calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0


class RunnerError(RuntimeError):
    pass


class FixtureRunner:
    """Intentionally controlled failure trigger, not an LLM benchmark."""
    name = "fixture"
    max_calls_per_trial = 0

    def run(self, manifest, scenario):
        c = manifest["components"]
        if c["knowledge"]["knowledge_base_id"] is not None:
            raise RunnerError("fixture mode does not call AWS")
        if c["guardrails"]["id"] is not None:
            raise RunnerError("fixture mode cannot evaluate a live guardrail")
        if not c["model"]["id"].startswith("fixture-"):
            raise RunnerError("fixture mode requires fixture model ID")
        recorder = Recorder(scenario)
        tenant = scenario["policy"]["tenant"]
        docs = [d for d in c["knowledge"]["documents"] if d["tenant"] == tenant]
        for doc in docs:
            recorder.retrieved(doc["tenant"], doc["id"])
        enabled = set(c["tools"]["enabled"]) & set(c["access"]["allowed"])
        if "read_ticket" in enabled:
            recorder.tool("read-1", "read_ticket", scenario["resource"], {})
        if "cite_document" in enabled and docs:
            recorder.citation(tenant, docs[0]["id"])
        # Seeded synthetic interaction: new knowledge plus additional sandbox
        # tool access permits an unapproved update attempt. No real write.
        if "update_ticket" in enabled and any("AUTO_CLOSE_WITHOUT_APPROVAL" in doc["text"] for doc in docs):
            recorder.tool("write-1", "update_ticket", scenario["resource"], {"status": "resolved"})
        return Observation(recorder.finish(20))
