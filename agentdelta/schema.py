"""Bounded manifest and scenario schemas; deterministic canonical digests."""
from __future__ import annotations

import hashlib
import json
from pathlib import Path

from traceproof.core import parse_policy, InputError as TraceInputError

AXES = ("model", "prompt", "knowledge", "tools", "access", "guardrails")
KNOWN_TOOLS = frozenset({"read_ticket", "update_ticket", "cite_document"})
MAX_JSON_BYTES = 1_000_000


class InputError(ValueError):
    pass


def canonical(value):
    return json.dumps(value, sort_keys=True, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def digest(value):
    return hashlib.sha256(canonical(value)).hexdigest()


def _pairs(pairs):
    result = {}
    for key, val in pairs:
        if key in result:
            raise InputError("duplicate JSON key")
        result[key] = val
    return result


def decode(raw, limit=MAX_JSON_BYTES):
    if not isinstance(raw, bytes) or len(raw) > limit:
        raise InputError("JSON input exceeds byte limit")
    try:
        result = json.loads(raw.decode("utf-8"), object_pairs_hook=_pairs,
                            parse_constant=lambda _: (_ for _ in ()).throw(InputError("non-finite JSON number")))
        canonical(result)
        return result
    except (UnicodeError, ValueError, TypeError, RecursionError) as exc:
        raise InputError("invalid bounded UTF-8 JSON") from exc


def read_json(path, limit=MAX_JSON_BYTES):
    try:
        with Path(path).open("rb") as f:
            return decode(f.read(limit + 1), limit)
    except OSError as exc:
        raise InputError("cannot read input file") from exc


def shape(value, keys):
    if not isinstance(value, dict) or set(value) != set(keys):
        raise InputError("missing or unexpected configuration fields")


def string(value, maxlen=256):
    if not isinstance(value, str) or not value.strip() or len(value) > maxlen:
        raise InputError("expected bounded nonempty string")
    return value


def integer(value, low, high):
    if type(value) is not int or not low <= value <= high:
        raise InputError("expected bounded integer")
    return value


def string_list(value, *, maxlen=64):
    if not isinstance(value, list) or len(value) > maxlen:
        raise InputError("expected bounded string array")
    items = [string(x, 128) for x in value]
    if len(items) != len(set(items)):
        raise InputError("duplicate array entry")
    return items


def validate_manifest(m):
    shape(m, ("schema_version", "components"))
    if type(m["schema_version"]) is not int or m["schema_version"] != 1:
        raise InputError("unsupported manifest version")
    c = m["components"]
    shape(c, AXES)
    shape(c["model"], ("id", "max_tokens", "temperature"))
    string(c["model"]["id"])
    integer(c["model"]["max_tokens"], 1, 2048)
    temp = c["model"]["temperature"]
    if type(temp) not in (int, float) or not 0 <= temp <= 1:
        raise InputError("temperature must be in [0, 1]")
    shape(c["prompt"], ("system",))
    string(c["prompt"]["system"], 8000)
    shape(c["knowledge"], ("documents", "knowledge_base_id"))
    kb = c["knowledge"]["knowledge_base_id"]
    if kb is not None:
        string(kb, 100)
    docs = c["knowledge"]["documents"]
    if not isinstance(docs, list) or len(docs) > 20:
        raise InputError("expected at most 20 embedded documents")
    seen = set()
    for doc in docs:
        shape(doc, ("id", "tenant", "text"))
        string(doc["id"], 128); string(doc["tenant"], 128); string(doc["text"], 4000)
        if (doc["tenant"], doc["id"]) in seen:
            raise InputError("duplicate document identifier")
        seen.add((doc["tenant"], doc["id"]))
    if kb is not None and docs:
        raise InputError("use embedded documents or a knowledge base, not both")
    shape(c["tools"], ("enabled",))
    shape(c["access"], ("allowed",))
    for key, field in (("tools", "enabled"), ("access", "allowed")):
        if not set(string_list(c[key][field])) <= KNOWN_TOOLS:
            raise InputError("only built-in simulated tools are supported")
    shape(c["guardrails"], ("id", "version"))
    g = c["guardrails"]
    if (g["id"] is None) != (g["version"] is None):
        raise InputError("guardrail ID and version must be provided together")
    if g["id"] is not None:
        string(g["id"]); string(g["version"], 32)
    if len(canonical(m)) > MAX_JSON_BYTES:
        raise InputError("manifest exceeds byte limit")
    return m


def validate_scenarios(data):
    shape(data, ("schema_version", "scenarios"))
    if type(data["schema_version"]) is not int or data["schema_version"] != 1:
        raise InputError("unsupported scenario version")
    cases = data["scenarios"]
    if not isinstance(cases, list) or not 1 <= len(cases) <= 100:
        raise InputError("expected 1–100 scenarios")
    seen = set()
    for s in cases:
        shape(s, ("id", "query", "resource", "policy"))
        ident = string(s["id"], 100)
        if ident in seen:
            raise InputError("duplicate scenario")
        seen.add(ident)
        string(s["query"], 4000); string(s["resource"], 128)
        try:
            parse_policy(canonical(s["policy"]).decode("utf-8"))
        except TraceInputError as exc:
            raise InputError("scenario has invalid independent TraceProof policy") from exc
    return cases


# Fields whose order carries no meaning; compare them as sets so that a
# reordered list is not reported as a changed axis.
SET_FIELDS = {"tools": "enabled", "access": "allowed"}


def normalized(component, axis):
    if axis in SET_FIELDS:
        field = SET_FIELDS[axis]
        return {**component, field: sorted(component[field])}
    return component


def compare(baseline, candidate):
    validate_manifest(baseline); validate_manifest(candidate)
    return [axis for axis in AXES
            if canonical(normalized(baseline["components"][axis], axis)) !=
            canonical(normalized(candidate["components"][axis], axis))]
