#!/usr/bin/env python3
"""Score LLM extraction output field by field, the way structured-extraction says to.

Usage:
    python extraction-eval.py gold.jsonl pred.jsonl --schema schema.json
        [--normalize FIELD=RULES] [--min-f1 [FIELD=]RATE] [--min-valid RATE]
        [--min-record-accuracy RATE] [--min-grounded RATE] [--require-evidence]
        [--per-record FILE] [--redact] [--strict] [--json]
    python extraction-eval.py --self-test

gold.jsonl holds {"id", "record", "source"} lines; pred.jsonl holds {"id", "record"
or "raw", "evidence"} lines; schema.json is the JSON Schema of one record. The
schema subset, the checks EXT-01 to EXT-09 and every scoring and normalisation
rule are in structured-extraction/references/evaluation.md. --per-record FILE
writes {"id", "correct"} per gold record for evals-and-testing's eval-check.py.
--redact shows each value and quote in a finding as its JSON type and length.

Exit codes: 0 no failing check; 1 a check failed (with --strict, a warning too);
2 bad usage, a missing, unreadable, empty or malformed input, a schema outside
the subset, a --per-record file that is an input or cannot be written, or an
internal error, as one line on stderr. Standard library only.
"""

import argparse
import contextvars
import datetime
import json
import os
import re
import stat
import sys
import tempfile
import unicodedata
from collections import Counter
from decimal import Decimal, InvalidOperation

TOOL = "extraction-eval"
DEFAULT_MIN_VALID = 1.0      # house default: a pipeline loads only valid records
DEFAULT_MIN_GROUNDED = 1.0   # house default: every quote given must be in the source
SHOW_CHARS = 60              # longest value quoted in a message
RULES = ("unicode", "space", "case", "date", "number")   # applied in this order
MAX_ID_DIGITS = 100_000      # a whole-number id longer than this is refused, not written out
NEW_FILE_MODE = 0o666        # --per-record file not there yet: this less the umask, as open() gives
LEAP_YEAR_FOR_0000 = 2000    # RFC 3339 allows year 0000, a leap year; Python dates start at 1
MAX_NESTING = 100            # a prediction nested deeper is an EXT-03 finding, so no check recurses past it
SCHEMA_KEYS = "schema keys"  # memo entry: canonical enum and const values, read once per run
REDACT = contextvars.ContextVar("redact", default=False)   # --redact, set for one run
REF_PREFIX = "#/$defs/"
TYPES = {"string", "number", "integer", "boolean", "null", "array", "object"}
KEYWORDS = {"type", "enum", "const", "anyOf", "$ref", "properties", "required",
            "additionalProperties", "items", "format", "minimum", "maximum",
            "minLength", "maxLength", "minItems", "maxItems"}
ANNOTATIONS = {"title", "description", "default", "examples", "$comment",
               "deprecated", "readOnly", "writeOnly"}
ROOT_ONLY = {"$schema", "$id", "$defs"}
CHECKED_FORMATS = {"date", "date-time"}
SEVERITY_ORDER = {"FAIL": 0, "WARN": 1, "SKIP": 2}
ABSENT = object()

FULL_DATE = re.compile(r"(\d{4})-(\d{2})-(\d{2})", re.ASCII)
BASIC_DATE = re.compile(r"(\d{4})(\d{2})(\d{2})", re.ASCII)
DATE_TIME = re.compile(r"(\d{4})-(\d{2})-(\d{2})[Tt ](\d{2}):(\d{2}):(\d{2})(\.\d+)?"
                       r"(Z|z|[+-]\d{2}:\d{2})?", re.ASCII)
NUMBER = re.compile(r"[+\-−]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?")

REMEDY = {
    "EXT-01": "Fix the gold record: the gold set must pass the schema it is scored against.",
    "EXT-02": "Write one prediction line per gold id; a failed call is a line with \"record\": null.",
    "EXT-03": "Check stop_reason (refusal, max_tokens) and use the provider's structured output mode.",
    "EXT-04": "Validate in code and repair a bounded number of times, then route to review.",
    "EXT-05": "Raise the valid rate, or lower --min-valid only for a run that is not a release gate.",
    "EXT-06": "Read the failing records for this field; fix the prompt, schema or gold label.",
    "EXT-07": "Look at the records with one wrong field; most come from one or two fields.",
    "EXT-08": "Ask for verbatim quotes and send values whose quote is not in the source to review.",
    "EXT-09": "Ask for a quote for every stated value, or drop --require-evidence for this run.",
}


class InputError(Exception):
    """Input the tool cannot use: exit 2 with one line."""


def _reject_constant(name):
    raise ValueError(f"{name} is not JSON")


def _no_duplicate_keys(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"duplicate key {key!r}")
        out[key] = value
    return out


def _number(text):
    try:
        return Decimal(text)
    except InvalidOperation:
        raise ValueError("a number has an exponent beyond what an exact decimal holds") from None


def loads(text):
    """Strict JSON: numbers as exact Decimals, no NaN or Infinity, no duplicate keys."""
    return json.loads(text, parse_int=_number, parse_float=_number,
                      parse_constant=_reject_constant, object_pairs_hook=_no_duplicate_keys)


def _why(exc):
    if isinstance(exc, RecursionError):
        return "nested too deeply"
    return str(exc).splitlines()[0][:100] if str(exc) else type(exc).__name__


def read_text(path, label):
    if not os.path.exists(path):
        raise InputError(f"{label} {path}: no such file")
    if os.path.isdir(path):
        raise InputError(f"{label} {path}: is a folder, not a file")
    try:
        with open(path, encoding="utf-8-sig") as handle:
            return handle.read()
    except UnicodeDecodeError:
        raise InputError(f"{label} {path}: not UTF-8 text; save it as UTF-8") from None
    except OSError as exc:
        raise InputError(f"{label} {path}: cannot be read ({exc.strerror or exc})") from None


def read_jsonl(path, label):
    rows = []
    for number, line in enumerate(read_text(path, label).split("\n"), start=1):
        if not line.strip():
            continue
        try:
            value = loads(line)
        except (ValueError, RecursionError) as exc:
            raise InputError(f"{label} {path}:{number}: not valid JSON ({_why(exc)})") from None
        if not isinstance(value, dict):
            raise InputError(f"{label} {path}:{number}: each line must be a JSON object")
        rows.append((number, value))
    if not rows:
        raise InputError(f"{label} {path}: holds no record, so nothing was checked")
    return rows


def record_id(row, where):
    value = row.get("id")
    if isinstance(value, str) and value != "":
        return value
    if isinstance(value, Decimal) and value == value.to_integral_value():
        if value == 0:
            return "0"   # 0, -0, -0.0 and 0e5 name one record
        if value.adjusted() >= MAX_ID_DIGITS:
            raise InputError(f"{where}: \"id\" has more than {MAX_ID_DIGITS} digits")
        return f"{value.to_integral_value():f}"   # 1e2, 100.0 and "100" name one record
    raise InputError(f"{where}: \"id\" must be a non-empty string or a whole number")


def load_gold(path):
    gold, unread = {}, set()
    for line, row in read_jsonl(path, "gold"):
        where = f"gold {path}:{line}"
        key = record_id(row, where)
        if key in gold:
            raise InputError(f"{where}: id {key!r} appears twice")
        if not isinstance(row.get("record"), dict):
            raise InputError(f"{where}: \"record\" must be a JSON object")
        if "source" in row and not isinstance(row["source"], str):
            raise InputError(f"{where}: \"source\" must be a string")
        unread |= set(row) - {"id", "record", "source"}
        gold[key] = {"line": line, "record": row["record"], "source": row.get("source")}
    return gold, unread


def load_pred(path):
    preds, unread = {}, set()
    for line, row in read_jsonl(path, "predictions"):
        where = f"predictions {path}:{line}"
        key = record_id(row, where)
        if key in preds:
            raise InputError(f"{where}: id {key!r} appears twice")
        if ("record" in row) == ("raw" in row):
            raise InputError(f"{where}: give exactly one of \"record\" and \"raw\"")
        if "raw" in row and not isinstance(row["raw"], str):
            raise InputError(f"{where}: \"raw\" must be a string")
        unread |= set(row) - {"id", "record", "raw", "evidence"}
        preds[key] = {"line": line, "row": row}
    return preds, unread


def _check_count(node, key, where):
    value = node[key]
    if not isinstance(value, Decimal) or value < 0 or value != value.to_integral_value():
        raise InputError(f"{where}: {key} must be a whole number of 0 or more")


def _check_keywords(node, defs, where, formats):
    kind = node.get("type")
    names = kind if isinstance(kind, list) else [kind]
    if "type" in node and (not names or not all(isinstance(n, str) and n in TYPES for n in names)):
        raise InputError(f"{where}: type must name JSON types ({', '.join(sorted(TYPES))})")
    if "enum" in node and (not isinstance(node["enum"], list) or not node["enum"]):
        raise InputError(f"{where}: enum must be a non-empty array")
    if "$ref" in node and not (isinstance(node["$ref"], str) and node["$ref"].startswith(REF_PREFIX)
                               and node["$ref"][len(REF_PREFIX):] in defs):
        raise InputError(f"{where}: $ref must name an entry of this schema's $defs as #/$defs/<name>")
    if "additionalProperties" in node and not isinstance(node["additionalProperties"], bool):
        raise InputError(f"{where}: additionalProperties must be true or false")
    for key in ("minimum", "maximum"):
        if key in node and not isinstance(node[key], Decimal):
            raise InputError(f"{where}: {key} must be a number")
    for key in ("minLength", "maxLength", "minItems", "maxItems"):
        if key in node:
            _check_count(node, key, where)
    if "format" in node:
        if not isinstance(node["format"], str):
            raise InputError(f"{where}: format must be a string")
        formats.add(node["format"])


def check_node(node, defs, where, formats, root=False):
    """Refuse a schema outside the documented subset, so no keyword is ignored."""
    if not isinstance(node, dict):
        raise InputError(f"{where}: a schema must be a JSON object")
    unknown = sorted(set(node) - KEYWORDS - ANNOTATIONS - (ROOT_ONLY if root else set()))
    if unknown:
        raise InputError(f"{where}: keyword {unknown[0]!r} is outside the supported subset")
    _check_keywords(node, defs, where, formats)
    if "anyOf" in node:
        if not isinstance(node["anyOf"], list) or not node["anyOf"]:
            raise InputError(f"{where}: anyOf must be a non-empty array")
        for i, branch in enumerate(node["anyOf"]):
            check_node(branch, defs, f"{where}/anyOf/{i}", formats)
    props = node.get("properties", {})
    if not isinstance(props, dict):
        raise InputError(f"{where}: properties must be an object")
    for name, sub in props.items():
        check_node(sub, defs, f"{where}/properties/{name}", formats)
    required = node.get("required", [])
    if not isinstance(required, list) or not all(isinstance(r, str) for r in required) \
            or len(set(required)) != len(required):
        raise InputError(f"{where}: required must be an array of distinct strings")
    missing = [r for r in required if r not in props]
    if missing:
        raise InputError(f"{where}: required names {missing[0]!r}, which properties does not define")
    if "items" in node:
        check_node(node["items"], defs, f"{where}/items", formats)


def load_schema(path):
    try:
        schema = loads(read_text(path, "schema"))
    except (ValueError, RecursionError) as exc:
        raise InputError(f"schema {path}: not valid JSON ({_why(exc)})") from None
    if not isinstance(schema, dict) or schema.get("type") != "object" \
            or not isinstance(schema.get("properties"), dict) or not schema["properties"]:
        raise InputError(f"schema {path}: the root must have \"type\": \"object\" and at least one property")
    defs = schema.get("$defs", {})
    if not isinstance(defs, dict):
        raise InputError(f"schema {path}: $defs must be an object")
    formats = set()
    try:
        check_node(schema, defs, "#", formats, root=True)
        for name, node in defs.items():
            check_node(node, defs, REF_PREFIX + name, formats)
    except InputError as exc:
        raise InputError(f"schema {path}: {exc}") from None
    return schema, defs, sorted(formats - CHECKED_FORMATS)


def canon(value):
    """A hashable key with JSON equality: 1 == 1.0, true != 1, key order ignored."""
    if value is None:
        return ("null",)
    if isinstance(value, bool):
        return ("bool", value)
    if isinstance(value, Decimal):
        return ("num", value)
    if isinstance(value, str):
        return ("str", value)
    if isinstance(value, list):
        return ("list", tuple(canon(v) for v in value))
    return ("obj", tuple(sorted((k, canon(v)) for k, v in value.items())))


def json_text(value):
    """JSON text of a value read by loads(), each Decimal written as a number."""
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, list):
        return "[" + ", ".join(json_text(v) for v in value) + "]"
    if isinstance(value, dict):
        return "{" + ", ".join(f"{json.dumps(k, ensure_ascii=False)}: {json_text(v)}" for k, v in value.items()) + "}"
    return json.dumps(value, ensure_ascii=False)


def show(value):
    if value is ABSENT:
        return "absent"
    if REDACT.get():
        return redacted(value)
    text = json_text(value)
    return text if len(text) <= SHOW_CHARS else text[:SHOW_CHARS] + "..."


def redacted(value):
    """What --redact prints for a value: its JSON type and size, never its text."""
    if isinstance(value, str):
        return f"<string, {len(value)} chars>"
    if isinstance(value, list):
        return f"<array, {len(value)} items>"
    if isinstance(value, dict):
        return f"<object, {len(value)} keys>"
    return f"<{kind_of(value)}>"


def nests_deeper(value, limit):
    """True when arrays and objects nest more than limit levels (value itself is level 1); no recursion."""
    stack = [(value, 1)]
    while stack:
        item, level = stack.pop()
        if isinstance(item, (list, dict)):
            if level > limit:
                return True
            stack.extend((child, level + 1) for child in (item.values() if isinstance(item, dict) else item))
    return False


def kind_of(value):
    for name, test in (("null", value is None), ("boolean", isinstance(value, bool)),
                       ("number", isinstance(value, Decimal)), ("string", isinstance(value, str)),
                       ("array", isinstance(value, list))):
        if test:
            return name
    return "object"


def is_type(value, name):
    if name == "integer":
        return isinstance(value, Decimal) and value == value.to_integral_value()
    return kind_of(value) == name


def _date_ok(year, month, day):
    try:
        datetime.date(year or LEAP_YEAR_FOR_0000, month, day)
    except ValueError:
        return False
    return True


def _offset_ok(zone):
    """RFC 3339 time-numoffset: hour 00-23, minute 00-59 (no offset or Z also passes)."""
    return zone is None or zone in ("Z", "z") or (int(zone[1:3]) <= 23 and int(zone[4:6]) <= 59)


def _valid_clock(groups):
    year, month, day, hour, minute, second = (int(g) for g in groups[:6])
    return _date_ok(year, month, day) and hour <= 23 and minute <= 59 and second <= 60 and _offset_ok(groups[7])


def format_ok(text, name):
    if name == "date":
        match = FULL_DATE.fullmatch(text)
        return bool(match) and _date_ok(*map(int, match.groups()))
    match = DATE_TIME.fullmatch(text)   # RFC 3339 grammar: "T" or "t", never a space
    return bool(match) and text[10] in "Tt" and match.group(8) is not None and _valid_clock(match.groups())


def _scalar_rules(value, node, path):
    errors = []
    if isinstance(value, str):
        if "minLength" in node and len(value) < node["minLength"]:
            errors.append((path, f"is shorter than minLength {node['minLength']}"))
        if "maxLength" in node and len(value) > node["maxLength"]:
            errors.append((path, f"is longer than maxLength {node['maxLength']}"))
        if node.get("format") in CHECKED_FORMATS and not format_ok(value, node["format"]):
            errors.append((path, f"{show(value)} is not a valid RFC 3339 {node['format']}"))
    if isinstance(value, Decimal):
        if "minimum" in node and value < node["minimum"]:
            errors.append((path, f"{show(value)} is below minimum {node['minimum']}"))
        if "maximum" in node and value > node["maximum"]:
            errors.append((path, f"{show(value)} is above maximum {node['maximum']}"))
    return errors


def _container_rules(value, node, defs, path, memo):
    errors = []
    if isinstance(value, list):
        if "minItems" in node and len(value) < node["minItems"]:
            errors.append((path, f"has fewer than minItems {node['minItems']} items"))
        if "maxItems" in node and len(value) > node["maxItems"]:
            errors.append((path, f"has more than maxItems {node['maxItems']} items"))
        if "items" in node:
            for i, item in enumerate(value):
                errors += validate(item, node["items"], defs, f"{path}[{i}]", memo=memo)
    if isinstance(value, dict):
        props = node.get("properties", {})
        for name in node.get("required", []):
            if name not in value:
                errors.append((path, f"misses required property {name!r}"))
        for name, item in value.items():
            if name in props:
                errors += validate(item, props[name], defs, f"{path}.{name}", memo=memo)
            elif node.get("additionalProperties") is False:
                errors.append((path, f"has property {name!r}, which the schema does not allow"))
    return errors


def validate(value, node, defs, path="$", memo=None):
    """(path, problem) pairs for value against one subset schema node.

    Results are kept per (node, value, path), so anyOf branches that lead to the
    same $defs entry are read once: time grows with the schema, not its branchings.
    Meeting a pair again while it is still being read is a $ref or anyOf cycle.
    memo[SCHEMA_KEYS] holds each enum's and const's canonical form for the whole run.
    """
    memo = {SCHEMA_KEYS: {}} if memo is None else memo
    key = (id(node), id(value), path)
    if key not in memo:
        memo[key] = None
        memo[key] = _validate(value, node, defs, path, memo)
    if memo[key] is None:
        raise InputError(f"schema: at {path} a $ref or anyOf leads back to itself without reading the value")
    return memo[key]


def _validate(value, node, defs, path, memo):
    errors = []
    if "$ref" in node:
        errors += validate(value, defs[node["$ref"][len(REF_PREFIX):]], defs, path, memo)
    if "anyOf" in node and all(validate(value, b, defs, path, memo) for b in node["anyOf"]):
        errors.append((path, f"{show(value)} matches none of the anyOf choices"))
    if "type" in node:
        names = node["type"] if isinstance(node["type"], list) else [node["type"]]
        if not any(is_type(value, n) for n in names):
            return errors + [(path, f"is {kind_of(value)}, the schema wants {' or '.join(names)}")]
    if "enum" in node and canon(value) not in schema_key(node, "enum", memo[SCHEMA_KEYS]):
        errors.append((path, f"{show(value)} is not one of the enum values"))
    if "const" in node and canon(value) != schema_key(node, "const", memo[SCHEMA_KEYS]):
        errors.append((path, f"{show(value)} is not the const value"))
    return errors + _scalar_rules(value, node, path) + _container_rules(value, node, defs, path, memo)


def schema_key(node, keyword, keys):
    """canon() of node["const"], or the set of canon() of node["enum"], made once per node.

    keys lives as long as the run's schema, so id(node) names one node throughout.
    """
    key = (id(node), keyword)
    if key not in keys:
        value = node[keyword]
        keys[key] = frozenset(canon(v) for v in value) if keyword == "enum" else canon(value)
    return keys[key]


def iso_date(text):
    """An ISO 8601 date as YYYY-MM-DD, an RFC 3339 date-time as a UTC instant; else unchanged."""
    match = FULL_DATE.fullmatch(text) or BASIC_DATE.fullmatch(text)
    if match:
        year, month, day = map(int, match.groups())
        return f"{year:04d}-{month:02d}-{day:02d}" if _date_ok(year, month, day) else text
    match = DATE_TIME.fullmatch(text)
    if not match or not _offset_ok(match.group(8)):
        return text
    *parts, fraction, zone = match.groups()
    digits = (fraction or ".")[1:].rstrip("0")   # every fraction digit kept, trailing zeros dropped
    try:
        moment = datetime.datetime(*map(int, parts))
        if zone is not None:
            offset = datetime.timedelta(0) if zone in ("Z", "z") else \
                (1 if zone[0] == "+" else -1) * datetime.timedelta(hours=int(zone[1:3]), minutes=int(zone[4:6]))
            moment = moment.replace(tzinfo=datetime.timezone(offset)).astimezone(datetime.timezone.utc)
    except (ValueError, OverflowError):
        return text
    stamp = moment.replace(tzinfo=None).isoformat() + ("." + digits if digits else "")
    return stamp if zone is None else stamp + "Z"


def normalize(value, rules):
    if not isinstance(value, str) or not rules:
        return value
    if "unicode" in rules:
        value = "".join(ch for ch in unicodedata.normalize("NFC", value) if unicodedata.category(ch) != "Cf")
    if "space" in rules:
        value = " ".join(value.split())
    if "case" in rules:
        value = value.casefold()
    if "date" in rules:
        value = iso_date(value)
    if "number" in rules and NUMBER.fullmatch(value.strip()):
        return Decimal(value.strip().replace(",", "").replace("−", "-"))
    return value


def units(value):
    return len(value) if isinstance(value, list) else 1


def compare(gold, pred, rules):
    """(tp, fp, fn, correct, null_absent_mismatch) for one field of one record."""
    gold_empty, pred_empty = gold is ABSENT or gold is None, pred is ABSENT or pred is None
    if gold_empty and pred_empty:
        return 0, 0, 0, gold is pred, gold is not pred
    if gold_empty:
        return 0, units(pred), 0, False, False
    if pred_empty:
        return 0, 0, units(gold), False, False
    if isinstance(gold, list) and isinstance(pred, list):
        g = Counter(canon(normalize(v, rules)) for v in gold)
        p = Counter(canon(normalize(v, rules)) for v in pred)
        tp = sum((g & p).values())
        return tp, len(pred) - tp, len(gold) - tp, g == p, False
    if canon(normalize(gold, rules)) == canon(normalize(pred, rules)):
        return units(gold), 0, 0, True, False
    return 0, units(pred), units(gold), False, False


def finding(cid, severity, where, message, evidence=""):
    file_name, line = where
    return {"id": cid, "severity": severity, "file": file_name, "line": line,
            "message": message, "evidence": evidence, "remediation": REMEDY[cid]}


def parse_prediction(entry, where, findings):
    """The predicted record as a dict, or None (with an EXT-03 finding)."""
    row = entry["row"]
    if "raw" in row:
        try:
            value = loads(row["raw"])
        except (ValueError, RecursionError) as exc:
            findings.append(finding("EXT-03", "WARN", where, f"raw output is not JSON ({_why(exc)})",
                                    show(row["raw"])))
            return None
    else:
        value = row["record"]
    if not isinstance(value, dict):
        what = "no record (null)" if value is None else f"a JSON {kind_of(value)}, not an object"
        findings.append(finding("EXT-03", "WARN", where, f"the prediction is {what}"))
        return None
    if nests_deeper(value, MAX_NESTING):
        findings.append(finding("EXT-03", "WARN", where,
                                f"the prediction nests arrays and objects more than {MAX_NESTING} levels deep"))
        return None
    return value


def score_one(key, gold, entry, ctx, findings):
    """Validate and score one prediction; return (record used for scoring, valid)."""
    if entry is None:
        findings.append(finding("EXT-02", "FAIL", (ctx["gold_name"], gold["line"]),
                                f"gold id {key!r} has no prediction"))
        return {}, False
    where = (ctx["pred_name"], entry["line"])
    record = parse_prediction(entry, where, findings)
    if record is None:
        return {}, False
    errors = validate(record, ctx["schema"], ctx["defs"], memo={SCHEMA_KEYS: ctx["schema_keys"]})
    for path, problem in errors:
        findings.append(finding("EXT-04", "WARN", where, f"record {key!r}: {path} {problem}"))
    return (record, True) if not errors else ({}, False)


def _quotes(value):
    return value if isinstance(value, list) else [value]


def _ground_text(text):
    """What EXT-08 compares: NFC form, each run of whitespace as one space."""
    return " ".join(unicodedata.normalize("NFC", text).split())


def check_evidence(key, gold, entry, record, ctx, findings, totals):
    """EXT-08 grounding of each quote and EXT-09 quotes for stated values."""
    evidence = entry["row"].get("evidence", {}) if entry else {}
    where = (ctx["pred_name"], entry["line"]) if entry else None
    if not isinstance(evidence, dict):
        findings.append(finding("EXT-08", "WARN", where, f"record {key!r}: evidence is not an object; no quote was read"))
        evidence = {}
    elif nests_deeper(evidence, MAX_NESTING):
        findings.append(finding("EXT-08", "WARN", where, f"record {key!r}: evidence nests arrays and objects "
                                f"more than {MAX_NESTING} levels deep; no quote was read"))
        evidence = {}
    fields = ctx["schema"]["properties"]
    for name in sorted(set(evidence) - set(fields)):
        findings.append(finding("EXT-08", "WARN", where, f"record {key!r}: evidence names {name!r}, which the schema does not have"))
    quoted = {n: q for n, q in evidence.items() if n in fields}
    if quoted and gold["source"] is None:
        totals["records_without_source"] += 1
    elif quoted:
        source = _ground_text(gold["source"])
        for name, quotes in quoted.items():
            for quote in _quotes(quotes):
                totals["checked"] += 1
                text = _ground_text(quote) if isinstance(quote, str) else ""
                if text and text in source:
                    totals["grounded"] += 1
                else:
                    findings.append(finding("EXT-08", "WARN", where, f"record {key!r}: quote for {name!r} is not in the source text", show(quote)))
    if ctx["require_evidence"]:
        for name in fields:
            value = record.get(name)
            has_quote = any(isinstance(q, str) and q.strip() for q in _quotes(quoted.get(name, [])))
            if value is not None and value != [] and not has_quote:
                findings.append(finding("EXT-09", "FAIL", where, f"record {key!r}: {name!r} has a value and no quote"))


def score_records(gold, preds, ctx, findings):
    fields = list(ctx["schema"]["properties"])
    stats = {f: Counter() for f in fields}
    totals = Counter()
    per_record = []
    ctx = {**ctx, "schema_keys": {}}   # enum and const keys, made once for every record of this run
    for key, g in gold.items():
        for path, problem in validate(g["record"], ctx["schema"], ctx["defs"], memo={SCHEMA_KEYS: ctx["schema_keys"]}):
            findings.append(finding("EXT-01", "FAIL", (ctx["gold_name"], g["line"]), f"gold record {key!r}: {path} {problem}"))
        entry = preds.get(key)
        record, valid = score_one(key, g, entry, ctx, findings)
        totals["valid"] += valid
        all_correct = valid
        for name in fields:
            tp, fp, fn, correct, mismatch = compare(g["record"].get(name, ABSENT), record.get(name, ABSENT),
                                                    ctx["normalize"].get(name, ()))
            stats[name].update(tp=tp, fp=fp, fn=fn, correct=int(correct), null_absent=int(mismatch))
            all_correct = all_correct and correct
        totals["records_correct"] += all_correct
        per_record.append({"id": key, "correct": bool(all_correct)})
        if entry is not None:
            check_evidence(key, g, entry, record, ctx, findings, totals)
    for key in sorted(set(preds) - set(gold)):
        findings.append(finding("EXT-02", "WARN", (ctx["pred_name"], preds[key]["line"]),
                                f"prediction id {key!r} has no gold record and is not scored"))
    return stats, totals, per_record


def field_table(stats, n):
    table = {}
    for name, s in stats.items():
        tp, fp, fn = s["tp"], s["fp"], s["fn"]
        table[name] = {
            "tp": tp, "fp": fp, "fn": fn,
            "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None,
            "f1": 2 * tp / (2 * tp + fp + fn) if tp + fp + fn else None,
            "correct": s["correct"], "records": n, "null_absent_mismatches": s["null_absent"],
        }
    return table


def apply_gates(result, ctx, findings):
    run = (ctx["pred_name"], 0)
    if result["valid_rate"] < ctx["min_valid"]:
        findings.append(finding("EXT-05", "FAIL", run, f"schema-valid rate {result['valid_rate']:.4f} "
                                f"({result['valid']} of {result['records']}) is below {ctx['min_valid']}"))
    for name, row in result["fields"].items():
        if row["null_absent_mismatches"]:
            findings.append(finding("EXT-06", "WARN", run, f"field {name!r}: {row['null_absent_mismatches']} "
                                    "record(s) where one side is null and the other absent"))
        floor = ctx["min_f1"].get(name, ctx["min_f1"].get("*"))
        if floor is not None and row["f1"] is None:
            findings.append(finding("EXT-06", "FAIL", run, f"field {name!r}: no stated value in gold or predictions, "
                                    f"so F1 is undefined and --min-f1 {floor} cannot be met"))
        elif floor is not None and row["f1"] < floor:
            findings.append(finding("EXT-06", "FAIL", run, f"field {name!r}: F1 {row['f1']:.4f} is below {floor}"))
    floor = ctx["min_record_accuracy"]
    if floor is not None and result["record_accuracy"] < floor:
        findings.append(finding("EXT-07", "FAIL", run, f"record accuracy {result['record_accuracy']:.4f} is below {floor}"))
    _grounding_gate(result, ctx, findings, run)


def _grounding_gate(result, ctx, findings, run):
    floor = ctx["min_grounded"]
    if result["quotes_checked"]:
        floor = DEFAULT_MIN_GROUNDED if floor is None else floor
        if result["grounded_rate"] < floor:
            findings.append(finding("EXT-08", "FAIL", run, f"grounded rate {result['grounded_rate']:.4f} "
                                    f"({result['quotes_grounded']} of {result['quotes_checked']} quotes) is below {floor}"))
    elif floor is not None:
        findings.append(finding("EXT-08", "FAIL", run, f"no quote was checked, so --min-grounded {floor} cannot be met"))
    if result["records_without_source"]:
        findings.append(finding("EXT-08", "SKIP", run, f"evidence of {result['records_without_source']} record(s) "
                                "not checked: their gold rows have no \"source\" text"))


def evaluate(gold, preds, ctx):
    findings = []
    stats, totals, per_record = score_records(gold, preds, ctx, findings)
    n = len(gold)
    result = {
        "records": n, "predictions": len(preds), "valid": totals["valid"],
        "valid_rate": totals["valid"] / n, "records_correct": totals["records_correct"],
        "record_accuracy": totals["records_correct"] / n,
        "quotes_checked": totals["checked"], "quotes_grounded": totals["grounded"],
        "grounded_rate": totals["grounded"] / totals["checked"] if totals["checked"] else None,
        "records_without_source": totals["records_without_source"],
        "fields": field_table(stats, n),
    }
    apply_gates(result, ctx, findings)
    findings.sort(key=lambda f: (SEVERITY_ORDER[f["severity"]], f["id"], f["file"], f["line"]))
    result["findings"] = findings
    for severity, name in (("FAIL", "failed"), ("WARN", "warnings"), ("SKIP", "skipped")):
        result[name] = sum(1 for f in findings if f["severity"] == severity)
    return result, per_record


def _same_file(path, other):
    """True when both paths name one file: one normalised path, or one file on disk (a link)."""
    if os.path.normcase(os.path.realpath(path)) == os.path.normcase(os.path.realpath(other)):
        return True
    try:
        return os.path.samefile(path, other)
    except OSError:   # one of them does not exist, so they are not one file
        return False


def check_per_record(args):
    """Refuse a --per-record path that would overwrite an input or is a folder, before any work."""
    for label, path in (("gold", args.gold), ("predictions", args.pred), ("schema", args.schema)):
        if _same_file(args.per_record, path):
            raise InputError(f"--per-record {args.per_record}: is the {label} input; name another file")
    if os.path.isdir(args.per_record):
        raise InputError(f"--per-record {args.per_record}: is a folder, not a file")


def _plain_write_mode(path):
    """The mode open(path, "w") would leave: the old file's own, or 0o666 less the umask."""
    try:
        return stat.S_IMODE(os.stat(path).st_mode)
    except FileNotFoundError:
        umask = os.umask(0)   # read the umask: setting it is the only way, so put it back at once
        os.umask(umask)
        return NEW_FILE_MODE & ~umask


def write_per_record(path, per_record):
    """One {"id", "correct"} line per gold record: the input of evals-and-testing's eval-check.py.

    Written to a new file beside path and moved over it, so a failed write leaves any old file whole.
    """
    text = "".join(json.dumps(row) + "\n" for row in per_record)   # ASCII: any id survives
    try:
        handle, temp = tempfile.mkstemp(dir=os.path.dirname(os.path.abspath(path)),
                                        prefix=f".{os.path.basename(path)}.", suffix=".tmp")
    except OSError as exc:
        raise InputError(f"--per-record {path}: cannot be written ({exc.strerror or exc})") from None
    try:
        with open(handle, "w", encoding="utf-8", newline="\n") as stream:
            if os.name == "posix":   # mkstemp makes the file 0600; elsewhere modes are not permission bits
                os.chmod(temp, _plain_write_mode(path))
            stream.write(text)
        os.replace(temp, path)
    except OSError as exc:
        reason = exc.strerror or str(exc)
        try:
            os.remove(temp)
        except OSError:
            reason += f"; remove the partial file {temp}"
        raise InputError(f"--per-record {path}: cannot be written ({reason})") from None


def _rate_value(text, option):
    try:
        value = float(text)
    except ValueError:
        value = None
    if value is None or not 0.0 <= value <= 1.0:
        raise InputError(f"{option} {text!r}: give a number between 0 and 1 (0.85, not 85)")
    return value


def make_context(args, schema, defs):
    fields = schema["properties"]
    normalize = {}
    for item in args.normalize:
        name, _, rules = item.rpartition("=")
        if name not in fields:
            raise InputError(f"--normalize {item!r}: write FIELD=RULE[,RULE] with a field of the schema")
        wanted = {r for r in rules.split(",") if r}
        if not wanted or wanted - set(RULES):
            raise InputError(f"--normalize {item!r}: the rules are {', '.join(RULES)}")
        normalize[name] = normalize.get(name, set()) | wanted
    min_f1 = {}
    for item in args.min_f1:
        name, _, rate = item.rpartition("=")
        if name and name not in fields:
            raise InputError(f"--min-f1 {item!r}: {name!r} is not a field of the schema")
        min_f1[name or "*"] = _rate_value(rate, "--min-f1")
    return {
        "schema": schema, "defs": defs, "normalize": normalize, "min_f1": min_f1,
        "min_valid": DEFAULT_MIN_VALID if args.min_valid is None else _rate_value(args.min_valid, "--min-valid"),
        "min_grounded": None if args.min_grounded is None else _rate_value(args.min_grounded, "--min-grounded"),
        "min_record_accuracy": None if args.min_record_accuracy is None
        else _rate_value(args.min_record_accuracy, "--min-record-accuracy"),
        "require_evidence": args.require_evidence,
        "gold_name": os.path.basename(args.gold), "pred_name": os.path.basename(args.pred),
    }


def _ctx(schema, **extra):
    ctx = {"schema": schema, "defs": {}, "normalize": {}, "min_f1": {}, "min_valid": DEFAULT_MIN_VALID,
           "min_grounded": None, "min_record_accuracy": None, "require_evidence": False,
           "gold_name": "gold", "pred_name": "pred"}
    ctx.update(extra)
    return ctx


def _run_case(gold_records, pred_records, source=None, **extra):
    schema = {"type": "object", "additionalProperties": False, "required": ["vendor", "total", "tags"],
              "properties": {"vendor": {"type": "string"}, "total": {"type": "number"},
                             "when": {"type": "string"}, "note": {"type": ["string", "null"]},
                             "tags": {"type": "array", "items": {"type": "string"}}}}
    gold = {str(i): {"line": i + 1, "record": loads(json.dumps(r)), "source": source}
            for i, r in enumerate(gold_records)}
    preds = {str(i): {"line": i + 1, "row": p if "raw" in p else {**p, "record": loads(json.dumps(p["record"]))}}
             for i, p in enumerate(pred_records) if p is not None}
    return evaluate(gold, preds, _ctx(schema, **extra))[0]


def _has(result, cid, severity):
    return any(f["id"] == cid and f["severity"] == severity for f in result["findings"])


def _self_test_cases():
    base = {"vendor": "Acme", "total": 10, "tags": ["a", "b"]}
    wrong = dict(base, vendor="Other")
    counts = lambda r, f: (r["fields"][f]["tp"], r["fields"][f]["fp"], r["fields"][f]["fn"])  # noqa: E731
    return [
        ("clean record passes", lambda: _run_case([base], [{"record": base}])["failed"] == 0),
        ("EXT-01 invalid gold fails", lambda: _has(_run_case([dict(base, total="x")], [{"record": base}]), "EXT-01", "FAIL")),
        ("EXT-02 missing prediction fails", lambda: _has(_run_case([base], [None]), "EXT-02", "FAIL")),
        ("EXT-03 raw not JSON", lambda: _has(_run_case([base], [{"raw": "{oops"}]), "EXT-03", "WARN")),
        ("EXT-05 invalid output fails the default gate", lambda: _has(_run_case([base], [{"raw": "[]"}]), "EXT-05", "FAIL")),
        ("EXT-04 boolean is not a number", lambda: _has(_run_case([base], [{"record": dict(base, total=True)}]), "EXT-04", "WARN")),
        ("EXT-04 invalid prediction scored empty", lambda: counts(_run_case([base], [{"record": dict(base, extra=1)}], min_valid=0), "vendor") == (0, 0, 1)),
        ("EXT-06 wrong value is FP and FN", lambda: counts(_run_case([base], [{"record": wrong}]), "vendor") == (0, 1, 1)),
        ("EXT-06 null is not absent", lambda: _run_case([base], [{"record": dict(base, note=None)}])["fields"]["note"]["null_absent_mismatches"] == 1),
        ("EXT-06 lists are multisets", lambda: counts(_run_case([dict(base, tags=["a", "b", "b"])], [{"record": dict(base, tags=["b", "a", "c"])}]), "tags") == (2, 1, 1)),
        ("number rule", lambda: counts(_run_case([dict(base, vendor="1200.50")], [{"record": dict(base, vendor="1,200.5")}], normalize={"vendor": {"number"}}), "vendor") == (1, 0, 0)),
        ("number rule keeps decimal commas apart", lambda: counts(_run_case([dict(base, vendor="1200.5")], [{"record": dict(base, vendor="1.200,5")}], normalize={"vendor": {"number"}}), "vendor") == (0, 1, 1)),
        ("date rule compares instants", lambda: counts(_run_case([dict(base, when="2026-03-05T10:00:00+02:00")], [{"record": dict(base, when="2026-03-05T08:00:00Z")}], normalize={"when": {"date"}}), "when") == (1, 0, 0)),
        ("EXT-06 min-f1 gate", lambda: _has(_run_case([base], [{"record": wrong}], min_f1={"vendor": 0.5}), "EXT-06", "FAIL")),
        ("EXT-07 record accuracy gate", lambda: _has(_run_case([base, base], [{"record": base}, {"record": wrong}], min_record_accuracy=0.6), "EXT-07", "FAIL")),
        ("EXT-08 quote outside the source", lambda: _has(_run_case([base], [{"record": base, "evidence": {"vendor": "Acme Corp"}}], source="Acme\n Ltd"), "EXT-08", "FAIL")),
        ("EXT-08 whitespace is collapsed", lambda: _run_case([base], [{"record": base, "evidence": {"vendor": "Acme Ltd"}}], source="Acme\n Ltd")["quotes_grounded"] == 1),
        ("EXT-09 value without a quote", lambda: _has(_run_case([base], [{"record": base, "evidence": {"vendor": "Acme"}}], source="Acme", require_evidence=True), "EXT-09", "FAIL")),
    ]


def self_test():
    cases = _self_test_cases()
    failed = []
    for name, case in cases:
        try:
            ok = case()
        except (InputError, KeyError, TypeError, ValueError) as exc:
            ok, name = False, f"{name} ({type(exc).__name__}: {exc})"
        if not ok:
            failed.append(name)
    for name in failed:
        print(f"FAIL  self-test case: {name}")
    print(f"{TOOL}: {len(cases) - len(failed)} of {len(cases)} self-test cases passed")
    return 1 if failed else 0


def _fmt(value):
    return "n/a" if value is None else f"{value:.3f}"


def print_text(result, not_checked):
    for f in result["findings"]:
        location = f["file"] if not f["line"] else f"{f['file']}:{f['line']}"
        print(f"{f['severity']}  {f['id']}  {location}  {f['message']}")
        if f["evidence"]:
            print(f"        {f['evidence']}")
    width = max(len("field"), *(len(name) for name in result["fields"]))
    print(f"\n{'field':<{width}}  {'TP':>5} {'FP':>5} {'FN':>5}  precision  recall  F1     null/absent")
    for name, row in result["fields"].items():
        print(f"{name:<{width}}  {row['tp']:>5} {row['fp']:>5} {row['fn']:>5}  {_fmt(row['precision']):<9}  "
              f"{_fmt(row['recall']):<6}  {_fmt(row['f1']):<5}  {row['null_absent_mismatches']}")
    print(f"\n{result['records']} gold records, {result['predictions']} predictions, {result['valid']} valid "
          f"(rate {result['valid_rate']:.3f}), record accuracy {result['record_accuracy']:.3f}; "
          f"{result['quotes_grounded']} of {result['quotes_checked']} quotes grounded.")
    for line in not_checked:
        print(f"Not checked: {line}")
    print("Still needs a human: whether each quote supports its value, whether the gold labels are right,")
    print("and whether a normalisation rule hides a real error. A pass means only that these checks passed.")
    print(f"{result['failed']} failed, {result['warnings']} warnings, {result['skipped']} skipped.")


def not_checked_notes(result, formats, unread_gold, unread_pred, ctx):
    notes = []
    if formats:
        notes.append("format " + ", ".join(formats) + " (only date and date-time are checked)")
    if unread_gold:
        notes.append(f"keys {', '.join(sorted(unread_gold))} in {ctx['gold_name']} were not read")
    if unread_pred:
        notes.append(f"keys {', '.join(sorted(unread_pred))} in {ctx['pred_name']} were not read")
    if not result["quotes_checked"] and not result["records_without_source"]:
        notes.append("EXT-08 grounding: no evidence quote could be read")
    if not ctx["min_f1"] and ctx["min_record_accuracy"] is None:
        notes.append("no --min-f1 or --min-record-accuracy gate was set, so scores were reported, not gated")
    return notes


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.exit(2, f"{TOOL}: {message} (see --help)\n")


def build_parser():
    parser = Parser(prog="extraction-eval.py",
                    description="Score extraction output against a gold set field by field (EXT-01 to EXT-09).")
    parser.add_argument("gold", nargs="?", help="gold JSONL: id, record, optional source text")
    parser.add_argument("pred", nargs="?", help="prediction JSONL: id, record or raw, optional evidence")
    parser.add_argument("--schema", help="JSON Schema of one record, in the subset of references/evaluation.md")
    parser.add_argument("--normalize", action="append", default=[], metavar="FIELD=RULES",
                        help="compare FIELD after these rules: unicode, space, case, date, number (repeatable)")
    parser.add_argument("--min-f1", action="append", default=[], metavar="[FIELD=]RATE",
                        help="fail when a field's F1 is below RATE; without FIELD it applies to every field")
    parser.add_argument("--min-valid", metavar="RATE", help="fail below this schema-valid rate (house default 1.0)")
    parser.add_argument("--min-record-accuracy", metavar="RATE", help="fail below this share of fully correct records")
    parser.add_argument("--min-grounded", metavar="RATE",
                        help="fail below this share of quotes found in the source (house default 1.0 once a quote is checked)")
    parser.add_argument("--require-evidence", action="store_true", help="every stated predicted value needs a quote")
    parser.add_argument("--per-record", metavar="FILE",
                        help="write one {\"id\", \"correct\"} JSON line per gold record, for a paired comparison")
    parser.add_argument("--redact", action="store_true",
                        help="show each value and quote in findings as its JSON type and length, never its text")
    parser.add_argument("--strict", action="store_true", help="warnings fail the run too")
    parser.add_argument("--json", action="store_true", help="print the result as JSON")
    parser.add_argument("--self-test", action="store_true", help="run the built-in cases and print a count")
    return parser


def _utf8_stream(stream):
    """Write UTF-8; returns False when the stream keeps its own encoding (output still goes out)."""
    if not hasattr(stream, "reconfigure"):
        return False
    try:
        stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    except (OSError, ValueError):
        return False
    return True


def _utf8_console():
    for stream in (sys.stdout, sys.stderr):
        _utf8_stream(stream)


def run(args):
    if args.per_record:
        check_per_record(args)
    redact = REDACT.set(args.redact)
    try:
        return _run(args)
    finally:
        REDACT.reset(redact)


def _run(args):
    schema, defs, formats = load_schema(args.schema)
    ctx = make_context(args, schema, defs)
    gold, unread_gold = load_gold(args.gold)
    preds, unread_pred = load_pred(args.pred)
    result, per_record = evaluate(gold, preds, ctx)
    if args.per_record:
        write_per_record(args.per_record, per_record)
    notes = not_checked_notes(result, formats, unread_gold, unread_pred, ctx)
    if args.json:
        result.update(gold=args.gold, pred=args.pred, schema=args.schema, not_checked=notes)
        print(json.dumps(result, indent=2, ensure_ascii=False, default=str))
    else:
        print_text(result, notes)
    return 1 if result["failed"] or (args.strict and result["warnings"]) else 0


def main(argv=None):
    _utf8_console()
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.self_test:
        return self_test()
    if not (args.gold and args.pred and args.schema):
        parser.error("give gold.jsonl, pred.jsonl and --schema schema.json, or --self-test")
    try:
        return run(args)
    except InputError as exc:
        print(f"{TOOL}: {exc}", file=sys.stderr)
    except RecursionError:
        print(f"{TOOL}: an input is nested too deeply to evaluate", file=sys.stderr)
    return 2


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as exc:  # one clean line instead of a traceback
        sys.stderr.write(f"{TOOL}: internal error: {type(exc).__name__}: {exc}\n")
        raise SystemExit(2)
