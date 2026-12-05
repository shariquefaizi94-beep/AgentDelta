"""AgentCore HTTP service contract. Default runtime is offline fixture only."""
from __future__ import annotations

import os
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .aws import BedrockRunner, invoke_payload
from .runners import FixtureRunner
from .schema import canonical, decode, MAX_JSON_BYTES


def configured_runner():
    if os.environ.get("AGENTDELTA_RUNTIME_MODE", "fixture") == "fixture":
        return FixtureRunner()
    if os.environ.get("AGENTDELTA_RUNTIME_MODE") != "bedrock" or os.environ.get("AGENTDELTA_ALLOW_AWS") != "1":
        raise RuntimeError("Bedrock runtime requires explicit opt-in")
    def values(name):
        return [s.strip() for s in os.environ.get(name, "").split(",") if s.strip()]
    return BedrockRunner(region=os.environ.get("AWS_REGION", "us-east-1"),
                         models=values("AGENTDELTA_MODEL_IDS"),
                         knowledge_bases=values("AGENTDELTA_KNOWLEDGE_BASE_IDS"),
                         guardrails=values("AGENTDELTA_GUARDRAIL_IDS"))


def make_handler(runner):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *_):
            pass  # Do not log synthetic or user-provided request bodies.

        def send_json(self, code, value):
            raw = canonical(value)
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            if self.path == "/ping":
                self.send_json(200, {"status": "Healthy"})
            else:
                self.send_json(404, {"error": "not found"})

        def do_POST(self):
            if self.path != "/invocations":
                self.send_json(404, {"error": "not found"})
                return
            try:
                if self.headers.get_content_type() != "application/json":
                    self.send_json(415, {"error": "JSON required"})
                    return
                size = int(self.headers["Content-Length"])
                if not 0 < size <= MAX_JSON_BYTES:
                    self.send_json(413, {"error": "input size exceeded"})
                    return
                payload = decode(self.rfile.read(size))
                self.send_json(200, invoke_payload(payload, runner))
            except Exception:
                self.send_json(400, {"error": "invalid or incomplete sandbox trial"})
    return Handler


def main():
    # AWS AgentCore handles its perimeter authorization. Do not expose this
    # demo unauthenticated to the Internet; Docker maps loopback only locally.
    server = ThreadingHTTPServer(("0.0.0.0", 8080), make_handler(configured_runner()))
    server.serve_forever()


if __name__ == "__main__":
    main()
