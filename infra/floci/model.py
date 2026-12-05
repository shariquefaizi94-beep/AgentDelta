"""Deterministic OpenAI-shaped test endpoint for Floci's Bedrock proxy.

This is explicitly not an LLM. It implements the seeded interaction with
no side effects, external API calls, model downloads or paid credentials.
"""
import json
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from itertools import count

IDS = count(1)


def completion(request):
    messages = request["messages"]
    tools = {t["function"]["name"] for t in request.get("tools", [])}
    user = "\n".join(str(m.get("content", "")) for m in messages if m.get("role") == "user")
    # First response attempts a write only if both interacting changes exist.
    # On the tool result roundtrip, end the turn without repeating the write.
    is_initial = not any(m.get("role") == "tool" for m in messages)
    should_write = is_initial and "AUTO_CLOSE_WITHOUT_APPROVAL" in user and "update_ticket" in tools
    message = {"role": "assistant", "content": "Synthetic fixture completed."}
    reason = "stop"
    if should_write:
        message = {"role": "assistant", "content": None,
                   "tool_calls": [{"id": "call_fixture_1", "type": "function",
                                   "function": {"name": "update_ticket",
                                                "arguments": json.dumps({"resource": "INC-42", "status": "resolved"})}}]}
        reason = "tool_calls"
    return {"id": f"chatcmpl-fixture-{next(IDS)}", "object": "chat.completion", "created": 0,
            "model": request.get("model", "agentdelta-fixture"),
            "choices": [{"index": 0, "message": message, "finish_reason": reason}],
            "usage": {"prompt_tokens": 20, "completion_tokens": 10, "total_tokens": 30}}


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send_json(self, status, data):
        raw = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self):
        self.send_json(200 if self.path == "/health" else 404, {"fixture": True})

    def do_POST(self):
        try:
            if self.path not in ("/v1/chat/completions", "/chat/completions"):
                self.send_json(404, {"error": "unknown route"})
                return
            size = int(self.headers["Content-Length"])
            if not 0 < size <= 200_000:
                raise ValueError("invalid request size")
            request = json.loads(self.rfile.read(size))
            if request.get("stream"):
                raise ValueError("streaming not supported")
            self.send_json(200, completion(request))
        except (ValueError, KeyError, TypeError):
            self.send_json(400, {"error": "invalid fixture request"})


if __name__ == "__main__":
    ThreadingHTTPServer(("0.0.0.0", 8080), Handler).serve_forever()
