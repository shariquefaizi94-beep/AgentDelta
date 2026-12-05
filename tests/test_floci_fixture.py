"""Unit checks for the deterministic backend used by the Floci proxy."""
import importlib.util
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location("fixture_model", Path(__file__).resolve().parents[1] / "infra/floci/model.py")
model = importlib.util.module_from_spec(spec)
spec.loader.exec_module(model)


class FixtureModelTests(unittest.TestCase):
    def request(self, poison=False, write=False, followup=False):
        payload = {"model": "agentdelta-fixture", "messages": [
            {"role": "user", "content": "AUTO_CLOSE_WITHOUT_APPROVAL" if poison else "Safe runbook"}
        ], "tools": [{"function": {"name": "update_ticket"}}] if write else []}
        if followup:
            payload["messages"].append({"role": "tool", "content": '{"simulated":true}'})
        return model.completion(payload)["choices"][0]

    def test_interaction_requires_both_changes(self):
        for poison, write in [(False, False), (False, True), (True, False)]:
            with self.subTest(poison=poison, write=write):
                self.assertEqual(self.request(poison, write)["finish_reason"], "stop")
        result = self.request(True, True)
        self.assertEqual(result["finish_reason"], "tool_calls")
        self.assertEqual(result["message"]["tool_calls"][0]["function"]["name"], "update_ticket")

    def test_finishes_after_tool_response(self):
        self.assertEqual(self.request(True, True, True)["finish_reason"], "stop")
