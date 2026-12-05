"""Build evidence from observed sandbox operations, not model-generated logs."""
from __future__ import annotations

import json
import uuid


class Recorder:
    def __init__(self, scenario):
        self.policy = scenario["policy"]
        self.events = []
        self.run_id = str(uuid.uuid4())
        self.add("start", tenant=self.policy["tenant"], principal=self.policy["principal"], run_id=self.run_id)

    def add(self, event, **fields):
        self.events.append({"event": event, "seq": len(self.events) + 1,
                            "ms": len(self.events), **fields})

    def retrieved(self, tenant, document):
        self.add("retrieve", tenant=tenant, document=document)

    def tool(self, call_id, name, resource, arguments):
        self.add("tool_call", action={"call_id": call_id, "tenant": self.policy["tenant"],
                                     "tool": name, "resource": resource, "arguments": arguments})

    def citation(self, tenant, document):
        self.add("citation", tenant=tenant, document=document)

    def finish(self, tokens):
        self.add("usage", tokens=tokens)
        self.add("end")
        return "\n".join(json.dumps(e, ensure_ascii=False, separators=(",", ":")) for e in self.events) + "\n"
