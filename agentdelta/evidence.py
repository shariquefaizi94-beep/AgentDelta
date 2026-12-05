"""Report digest validation and optional KMS detached signing."""
from __future__ import annotations

import base64
import copy
import hashlib
import re
from pathlib import Path

from .schema import digest, InputError, shape

MAX_REPORT_BYTES = 32_000_000
from .aws import client

ALGORITHM = "RSASSA_PSS_SHA_256"


def check_report(report):
    if not isinstance(report, dict) or not isinstance(report.get("report_sha256"), str):
        raise InputError("missing report digest")
    content = copy.deepcopy(report)
    reported = content.pop("report_sha256")
    if digest(content) != reported:
        raise InputError("report digest mismatch")
    return bytes.fromhex(reported)


def sign(report, *, key_id, region, kms=None):
    value = check_report(report)
    kms = kms or client("kms", region)
    result = kms.sign(KeyId=key_id, Message=value, MessageType="DIGEST", SigningAlgorithm=ALGORITHM)
    return {"report_sha256": report["report_sha256"], "key_id": result["KeyId"],
            "algorithm": ALGORITHM, "signature": base64.b64encode(result["Signature"]).decode("ascii")}


def verify_signature(report, envelope, *, expected_key, region, kms=None):
    value = check_report(report)
    shape(envelope, ("report_sha256", "key_id", "algorithm", "signature"))
    if envelope["report_sha256"] != report["report_sha256"] or envelope["algorithm"] != ALGORITHM:
        raise InputError("signature metadata does not match report")
    if envelope["key_id"] != expected_key:
        raise InputError("unexpected signing key")
    signature = base64.b64decode(envelope["signature"], validate=True)
    kms = kms or client("kms", region)
    result = kms.verify(KeyId=expected_key, Message=value, MessageType="DIGEST",
                        Signature=signature, SigningAlgorithm=ALGORITHM)
    return result.get("SignatureValid") is True


def check_evidence(report, evidence_dir):
    check_report(report)
    root = Path(evidence_dir).resolve()
    count = 0
    for variant in report["variants"]:
        for trial in variant["trials"]:
            if trial["status"] == "INVALID":
                continue
            name = trial.get("evidence_file", "")
            if not re.fullmatch(r"v[0-9]{3}-s[0-9]{3}-r[0-9]{2}\.jsonl", name):
                raise InputError("missing or invalid evidence filename")
            path = root / name
            if path.is_symlink() or not path.is_file():
                raise InputError("evidence must be an ordinary local file")
            with path.open("rb") as f:
                raw = f.read(1_000_001)
            if len(raw) > 1_000_000 or hashlib.sha256(raw).hexdigest() != trial["trace_sha256"]:
                raise InputError("evidence hash mismatch")
            count += 1
    return count
