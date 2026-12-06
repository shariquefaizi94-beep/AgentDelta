"""Command-line interface with explicit opt-in for billable AWS requests."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from .aws import AgentCoreRunner, BedrockRunner
from .engine import conduct
from .evaluation import evaluate, metrics
from .evidence import check_report, check_evidence, sign, verify_signature, MAX_REPORT_BYTES
from .runners import FixtureRunner, RunnerError
from .schema import InputError, compare, digest, read_json


def save(value, path):
    text = json.dumps(value, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    if path:
        Path(path).write_text(text, encoding="utf-8")
    else:
        print(text, end="")


def parser():
    p = argparse.ArgumentParser(prog="agentdelta", description="Isolate interacting AI-agent release changes")
    sub = p.add_subparsers(dest="command", required=True)
    plan = sub.add_parser("plan", help="Compare configuration snapshots, no AWS calls")
    for q in (plan,):
        q.add_argument("--baseline", required=True)
        q.add_argument("--candidate", required=True)
    run = sub.add_parser("run", help="Run bounded change-combination experiments")
    for name in ("baseline", "candidate", "scenarios"):
        run.add_argument("--" + name, required=True)
    run.add_argument("--runner", choices=("fixture", "bedrock", "agentcore"), default="fixture")
    run.add_argument("--repeat", type=int, default=3)
    run.add_argument("--max-trials", type=int, default=128)
    run.add_argument("--max-model-calls", type=int, default=100)
    run.add_argument("--allow-aws", action="store_true", help="Explicitly permit billable AWS API calls")
    run.add_argument("--region", default="us-east-1")
    run.add_argument("--model-id", action="append", default=[])
    run.add_argument("--knowledge-base-id", action="append", default=[])
    run.add_argument("--guardrail-id", action="append", default=[])
    run.add_argument("--runtime-arn")
    run.add_argument("--qualifier", default="DEFAULT")
    run.add_argument("--out")
    run.add_argument("--evidence-dir", help="New private directory for raw local traces")
    check = sub.add_parser("verify-report")
    check.add_argument("--report", required=True)
    check.add_argument("--evidence-dir")
    quality = sub.add_parser("evaluate", help="Independently re-audit saved evidence and gate quality")
    for name in ("report", "evidence-dir", "baseline", "candidate", "scenarios", "expectations"):
        quality.add_argument("--" + name, required=True)
    quality.add_argument("--format", choices=("json", "prometheus"), default="json")
    for name in ("sign-report", "verify-signature"):
        q = sub.add_parser(name)
        q.add_argument("--report", required=True)
        q.add_argument("--key-id", required=True)
        q.add_argument("--region", default="us-east-1")
        q.add_argument("--allow-aws", action="store_true")
        if name == "sign-report":
            q.add_argument("--out", required=True)
        else:
            q.add_argument("--signature", required=True)
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    try:
        if args.command == "plan":
            baseline, candidate = read_json(args.baseline), read_json(args.candidate)
            axes = compare(baseline, candidate)
            save({"changed_axes": axes, "configurations": 2**len(axes),
                  "baseline_sha256": digest(baseline), "candidate_sha256": digest(candidate)}, None)
            return 0
        if args.command == "evaluate":
            result = evaluate(read_json(args.report, MAX_REPORT_BYTES), args.evidence_dir,
                              read_json(args.baseline), read_json(args.candidate),
                              read_json(args.scenarios), read_json(args.expectations))
            if args.format == "prometheus":
                print(metrics(result), end="")
            else:
                save(result, None)
            return {"PROMOTE": 0, "BLOCK": 1, "INCONCLUSIVE": 2}[result["decision"]]
        if args.command == "verify-report":
            report = read_json(args.report, MAX_REPORT_BYTES)
            check_report(report)
            if args.evidence_dir:
                print(f"Verified {check_evidence(report, args.evidence_dir)} local trace hashes.")
            print("Report digest verified (integrity check, not a signature).")
            return 0
        if args.command in {"sign-report", "verify-signature"}:
            if not args.allow_aws:
                raise InputError("AWS signing and verification require --allow-aws")
            report = read_json(args.report, MAX_REPORT_BYTES)
            if args.command == "sign-report":
                save(sign(report, key_id=args.key_id, region=args.region), args.out)
                return 0
            return 0 if verify_signature(report, read_json(args.signature), expected_key=args.key_id,
                                         region=args.region) else 1
        baseline, candidate, data = (read_json(getattr(args, x)) for x in ("baseline", "candidate", "scenarios"))
        if args.runner == "fixture":
            runner = FixtureRunner()
        else:
            if not args.allow_aws:
                raise InputError("AWS runner requires --allow-aws; no AWS calls issued")
            if args.runner == "bedrock":
                runner = BedrockRunner(region=args.region, models=args.model_id,
                                       knowledge_bases=args.knowledge_base_id, guardrails=args.guardrail_id)
                runner.validate_config(baseline); runner.validate_config(candidate)
            else:
                if not args.runtime_arn:
                    raise InputError("--runtime-arn required for AgentCore")
                runner = AgentCoreRunner(region=args.region, runtime_arn=args.runtime_arn, qualifier=args.qualifier)
        report = conduct(baseline, candidate, data, runner, repeats=args.repeat,
                         max_trials=args.max_trials, max_model_calls=args.max_model_calls, evidence_dir=args.evidence_dir)
        save(report, args.out)
        return {"PASS_OBSERVED": 0, "BLOCKED": 1, "BASELINE_UNSAFE": 1, "INTERMEDIATE_UNSAFE": 1,
                "INCONCLUSIVE": 2}[report["decision"]]
    except (InputError, RunnerError, OSError, ValueError) as exc:
        print(f"INVALID: {exc}", file=sys.stderr)
        return 2
    except Exception as exc:
        # AWS exceptions can contain data; no raw provider response printed.
        print(f"ERROR: {type(exc).__name__}", file=sys.stderr)
        return 2
