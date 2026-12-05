"""Run the disposable Floci integration benchmark. Never call real AWS."""
from __future__ import annotations

import argparse
import json
import statistics
import time
import uuid
from pathlib import Path
from urllib.request import build_opener, ProxyHandler, HTTPRedirectHandler

from agentdelta.aws import BedrockRunner, AgentCoreRunner
from agentdelta.engine import conduct
from agentdelta.evidence import check_report, sign, verify_signature
from agentdelta.schema import InputError, canonical, read_json
from agentdelta.runners import RunnerError

ROOT = Path(__file__).resolve().parents[1]
ENDPOINT = "http://127.0.0.1:4566"
REGION = "us-east-1"
EXPECTED_VERSION = "2.6.0"


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, *args, **kwargs):
        raise RuntimeError("Local health endpoint redirected")


def health():
    # No environment proxies, redirects, remote endpoints or AWS credentials.
    opener = build_opener(ProxyHandler({}), NoRedirect())
    with opener.open(ENDPOINT + "/_floci/health", timeout=5) as response:
        info = json.loads(response.read(100_000))
    assert info["cloud"] == "aws" and info["status"] == "UP", info
    assert info["version"] == EXPECTED_VERSION, info["version"]
    return info


def local_clients():
    import boto3
    from botocore.config import Config
    session = boto3.Session(aws_access_key_id="test", aws_secret_access_key="test",
                            region_name=REGION)
    def get(service):
        return session.client(service, endpoint_url=ENDPOINT,
                              config=Config(connect_timeout=5, read_timeout=30,
                                            retries={"total_max_attempts": 1},
                                            proxies={}, s3={"addressing_style": "path"}))
    return get


class FlociRunner(BedrockRunner):
    name = "floci-bedrock-proxy-fixture"


def run(out):
    info = health()
    get = local_clients()
    baseline, candidate, scenarios = [read_json(ROOT / "examples" / f"{name}.json")
                                      for name in ("baseline", "candidate", "scenarios")]
    # Explicit local client injection: the runner never creates a cloud client.
    runner = FlociRunner(region=REGION, models=["fixture-v1"], converse=get("bedrock-runtime"))
    report = conduct(baseline, candidate, scenarios, runner,
                     repeats=3, max_trials=12, max_model_calls=36)
    assert report["decision"] == "BLOCKED", json.dumps(report)
    assert report["invalid_trials"] == 0, json.dumps(report)
    assert report["model_calls_reported"] == 15, report["model_calls_reported"]
    assert [v["counts"]["FAIL"] for v in report["variants"]] == [0, 0, 0, 3]
    isolated = report["minimal_observed_failure_sets"]
    assert len(isolated) == 1 and isolated[0]["finding"] == "WRITE_UNAPPROVED"
    assert isolated[0]["changes"] == ["knowledge", "access"]
    print("PASS: 12 trials via actual boto3 -> Floci -> local deterministic fixture")

    kms = get("kms")
    key = kms.create_key(KeySpec="RSA_2048", KeyUsage="SIGN_VERIFY",
                         Description="Disposable AgentDelta Floci test")["KeyMetadata"]["Arn"]
    envelope = sign(report, key_id=key, region=REGION, kms=kms)
    assert verify_signature(report, envelope, expected_key=key, region=REGION, kms=kms)
    tampered = dict(report, decision="PASS_OBSERVED")
    try:
        verify_signature(tampered, envelope, expected_key=key, region=REGION, kms=kms)
    except InputError:
        pass
    else:
        raise AssertionError("Tampered report accepted")
    print("PASS: emulator KMS RSA-PSS sign, verify, tamper rejection")

    # Store and retrieve exact evidence bytes, then re-verify the report digest.
    s3 = get("s3")
    bucket = "agentdelta-lab-" + uuid.uuid4().hex[:16]
    s3.create_bucket(Bucket=bucket)
    raw = canonical(report)
    s3.put_object(Bucket=bucket, Key="report.json", Body=raw, ContentType="application/json")
    s3.put_object(Bucket=bucket, Key="signature.json", Body=canonical(envelope), ContentType="application/json")
    body = s3.get_object(Bucket=bucket, Key="report.json")["Body"]
    try:
        downloaded = body.read()
    finally:
        body.close()
    assert downloaded == raw
    check_report(json.loads(downloaded))
    print("PASS: emulated S3 evidence archive and byte-for-byte readback")

    # AgentCore emulates the registry and a canned invocation, NOT execution.
    control = get("bedrock-agentcore-control")
    created = control.create_agent_runtime(
        agentRuntimeName="AgentDeltaLab" + uuid.uuid4().hex[:10],
        agentRuntimeArtifact={"containerConfiguration": {"containerUri": "public.ecr.aws/x/agent:latest"}},
        networkConfiguration={"networkMode": "PUBLIC"},
        roleArn="arn:aws:iam::000000000000:role/agent-runtime")
    runtime_id, runtime_arn = created["agentRuntimeId"], created["agentRuntimeArn"]
    state = control.get_agent_runtime(agentRuntimeId=runtime_id)
    assert state["status"] == "READY", state
    data = get("bedrock-agentcore")
    response = data.invoke_agent_runtime(agentRuntimeArn=runtime_arn, qualifier="DEFAULT",
                                        runtimeSessionId=str(uuid.uuid4()), contentType="application/json",
                                        accept="application/json", payload=b'{"fixture":true}')
    try:
        assert json.loads(response["response"].read()) == {"output": "yes"}
    finally:
        response["response"].close()
    remote = AgentCoreRunner(region=REGION, runtime_arn=runtime_arn, runtime=data)
    try:
        remote.run(baseline, scenarios["scenarios"][0])
    except (InputError, RunnerError):
        pass
    else:
        raise AssertionError("Canned AgentCore reply accepted as actual trial evidence")
    print("PASS: AgentCore registry and canned invocation; canned evidence rejected")

    durations = [t["duration_ms"] for v in report["variants"] for t in v["trials"]]
    summary = {"schema_version": 1, "environment": "Floci local AWS emulator",
               "floci_version": info["version"], "model": "deterministic synthetic fixture (not an LLM)",
               "cloud_calls": 0, "trial_count": report["planned_trials"],
               "configurations": len(report["variants"]), "reported_model_calls": report["model_calls_reported"],
               "observed_local_trial_ms": {"min": min(durations), "median": statistics.median(durations),
                                           "max": max(durations)},
               "checks": {"bedrock_proxy_interaction": "PASS", "kms_sign_verify": "PASS",
                          "tampered_report_rejected": "PASS", "s3_roundtrip": "PASS",
                          "agentcore_registry_and_canned_invocation": "PASS",
                          "agentcore_canned_trace_rejected": "PASS"},
               "report_sha256": report["report_sha256"],
               "limitations": "Measured CI-local emulator latency, not production AWS latency. Token usage is synthetic. AgentCore is a stub; Bedrock Knowledge Bases Retrieve was not exercised."}
    out.mkdir(parents=True, exist_ok=True)
    for name, value in (("report", report), ("summary", summary), ("signature", envelope)):
        (out / (name + ".json")).write_text(json.dumps(value, indent=2) + "\n")
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("reports/floci"))
    args = parser.parse_args()
    run(args.out)
