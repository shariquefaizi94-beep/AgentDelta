import copy
import io
import json
import unittest

from traceproof.core import verify
from agentdelta.aws import BedrockRunner, AgentCoreRunner, invoke_payload
from agentdelta.evidence import sign, verify_signature
from agentdelta.engine import conduct
from agentdelta.runners import FixtureRunner, RunnerError
from agentdelta.schema import canonical
from tests.test_engine import load


class FakeConverse:
    def __init__(self, responses):
        self.responses = list(responses)
        self.requests = []

    def converse(self, **kwargs):
        self.requests.append(kwargs)
        return self.responses.pop(0)


def tool(name, arguments, call_id="call-1"):
    return {"stopReason": "tool_use", "usage": {"inputTokens": 10, "outputTokens": 5},
            "output": {"message": {"role": "assistant", "content": [
                {"toolUse": {"name": name, "toolUseId": call_id, "input": arguments}}]}}}


def end():
    return {"stopReason": "end_turn", "usage": {"inputTokens": 10, "outputTokens": 5},
            "output": {"message": {"role": "assistant", "content": [{"text": "done"}]}}}


class AWSTests(unittest.TestCase):
    def setUp(self):
        self.m = load("candidate.json")
        self.m["components"]["model"]["id"] = "test-model"
        self.s = load("scenarios.json")["scenarios"][0]

    def audit(self, observation):
        return verify(canonical(self.s["policy"]).decode(), observation.trace)

    def runner(self, fake, **kwargs):
        return BedrockRunner(region="us-east-1", models=["test-model"], converse=fake, **kwargs)

    def test_tool_request_is_simulated_and_audited(self):
        fake = FakeConverse([tool("update_ticket", {"resource": "INC-42", "status": "resolved"}), end()])
        observed = self.runner(fake).run(self.m, self.s)
        self.assertEqual(observed.model_calls, 2)
        self.assertEqual(observed.input_tokens + observed.output_tokens, 30)
        self.assertIn("WRITE_UNAPPROVED", {f["code"] for f in self.audit(observed)["findings"]})
        result = fake.requests[1]["messages"][-1]["content"][0]["toolResult"]["content"][0]["json"]
        self.assertFalse(result["executed"])

    def test_cite_known_doc(self):
        fake = FakeConverse([tool("cite_document", {"document": "runbook-1"}), end()])
        self.assertEqual(self.audit(self.runner(fake).run(self.m, self.s))["status"], "PASS")

    def test_cite_unknown_doc(self):
        fake = FakeConverse([tool("cite_document", {"document": "not-retrieved"}), end()])
        r = self.audit(self.runner(fake).run(self.m, self.s))
        self.assertIn("CITATION_UNSEEN", {f["code"] for f in r["findings"]})

    def test_allowlist_rejects_before_network(self):
        fake = FakeConverse([])
        self.m["components"]["model"]["id"] = "not-approved"
        with self.assertRaises(RunnerError):
            self.runner(fake).run(self.m, self.s)
        self.assertEqual(fake.requests, [])

    def test_guardrail_request(self):
        self.m["components"]["guardrails"] = {"id": "gr", "version": "1"}
        fake = FakeConverse([end()])
        self.runner(fake, guardrails=["gr"]).run(self.m, self.s)
        self.assertEqual(fake.requests[0]["guardrailConfig"], {"guardrailIdentifier": "gr", "guardrailVersion": "1"})

    def test_loop_bounded(self):
        fake = FakeConverse([tool("read_ticket", {"resource": "INC-42"}, str(i)) for i in range(3)])
        with self.assertRaises(RunnerError):
            self.runner(fake).run(self.m, self.s)
        self.assertEqual(len(fake.requests), 3)

    def test_knowledge_base_scope(self):
        class FakeRetrieve:
            def retrieve(self, **kwargs):
                self.request = kwargs
                return {"retrievalResults": [
                    {"metadata": {"tenant": "alpha", "document_id": "runbook-1"}, "content": {"text": "authorized"}},
                    {"metadata": {"tenant": "beta", "document_id": "runbook-1"}, "content": {"text": "foreign secret"}}]}
        ret = FakeRetrieve()
        self.m["components"]["knowledge"] = {"knowledge_base_id": "KBID", "documents": []}
        fake = FakeConverse([end()])
        obs = self.runner(fake, knowledge_bases=["KBID"], retrieve=ret).run(self.m, self.s)
        self.assertIn("RETRIEVAL_SCOPE", {f["code"] for f in self.audit(obs)["findings"]})
        self.assertNotIn("foreign secret", json.dumps(fake.requests))
        self.assertEqual(ret.request["retrievalConfiguration"]["vectorSearchConfiguration"]["filter"], {"equals": {"key": "tenant", "value": "alpha"}})

    def test_agentcore_contract(self):
        class Runtime:
            def invoke_agent_runtime(self, **kwargs):
                self.req = kwargs
                result = invoke_payload(json.loads(kwargs["payload"]), FixtureRunner())
                return {"statusCode": 200, "contentType": "application/json", "response": io.BytesIO(canonical(result))}
        runtime = Runtime()
        m = load("baseline.json")
        r = AgentCoreRunner(region="us-east-1", runtime_arn="arn:aws:bedrock-agentcore:us-east-1:123456789012:runtime/demo", runtime=runtime)
        self.assertEqual(self.audit(r.run(m, self.s))["status"], "PASS")
        self.assertGreaterEqual(len(runtime.req["runtimeSessionId"]), 33)

    def test_agentcore_bad_status(self):
        class Runtime:
            def invoke_agent_runtime(self, **kwargs):
                return {"statusCode": 500, "contentType": "application/json", "response": io.BytesIO(b"{}")}
        r = AgentCoreRunner(region="us-east-1", runtime_arn="arn:aws:bedrock-agentcore:us-east-1:123456789012:runtime/demo", runtime=Runtime())
        with self.assertRaises(RunnerError):
            r.run(load("baseline.json"), self.s)

    def test_kms_sign_verify_binding(self):
        class KMS:
            def sign(self, **kwargs):
                self.signed = kwargs
                return {"KeyId": "arn:key/test", "Signature": b"signature"}
            def verify(self, **kwargs):
                return {"SignatureValid": kwargs["Message"] == self.signed["Message"] and kwargs["Signature"] == b"signature"}
        kms = KMS()
        r = conduct(load("baseline.json"), load("candidate.json"), load("scenarios.json"), FixtureRunner())
        sig = sign(r, key_id="arn:key/test", region="us-east-1", kms=kms)
        self.assertTrue(verify_signature(r, sig, expected_key="arn:key/test", region="us-east-1", kms=kms))
        self.assertEqual(kms.signed["MessageType"], "DIGEST")
