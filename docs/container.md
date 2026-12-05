# AgentCore runtime container

The GitHub Container Registry (GHCR) image packages the AgentDelta sandbox runtime (`python -m agentdelta.runtime`): the HTTP contract that AgentCore invokes. It runs the offline fixture by default and makes no AWS calls unless Bedrock mode is explicitly enabled.

```bash
docker pull ghcr.io/shariquefaizi94-beep/agentdelta:0.2.0
docker run --rm --read-only --cap-drop ALL --security-opt no-new-privileges \
  -p 127.0.0.1:8080:8080 ghcr.io/shariquefaizi94-beep/agentdelta:0.2.0
curl http://127.0.0.1:8080/ping
```

`POST /invocations` takes `{"manifest": ..., "scenario": ...}` (one sandbox trial) and returns the recorded trace with reported usage. Keep the port bound to loopback: the service has no authentication of its own and relies on AgentCore for perimeter authorization.

For AgentCore, copy the image into your own private ECR repository and pin it by digest, as [the AWS guide](aws.md) describes.

## How images are published

[Publish AgentCore runtime container](../.github/workflows/container.yml) runs when a release is published, or by hand on `main`. It builds a non-root Linux/amd64 image, checks `/ping`, a fixture trial and a rejected malformed request, then pushes the `pyproject.toml` version as an immutable tag and verifies the registry pull. Existing version tags are never overwritten.
