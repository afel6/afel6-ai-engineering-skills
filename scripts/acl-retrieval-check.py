#!/usr/bin/env python3
"""Executable standard for the permission-aware-retrieval skill.

Reads an index manifest (documents and chunks with tenant and ACL metadata,
and the principals with their groups), an optional retrieval log and an
optional adversarial-test results file, and checks rules PAR-01..PAR-09.
Every rule and input field is described in references/input-format.md.

    PAR-01  ACL fields on every document and chunk, chunks of real documents,
            unique ids, one tenant per namespace; a principal id that is also a
            group id is a warning.
    PAR-02  No chunk wider than its document.
    PAR-03  Chunk and document ACL versions match, compared as written.
    PAR-04  Every returned, cited, context and suggested id is readable by the
            principal, and every cited id comes from the returned set.
    PAR-05  Post-filter entries record k and trimmed; the k-shortfall is reported.
    PAR-06  Cache scopes name the tenant, the reach and a version; no key is
            shared across tenants or principals who may read different items.
    PAR-07  No ACL change took longer than the stated window to reach the index.
    PAR-08  Audit fields present, query ids unique, considered not below returned
            plus trimmed; retrieved text under a known field name is a warning.
    PAR-09  A passing test for each of the seven adversarial classes.

Not checked, needs a human: whether the manifest and the log match the live
index, whether the identity provider's groups are right, leaks through a
channel the log does not record, and how hard the adversarial tests attack.

Exit 0: no failing check (--strict also fails warnings). Exit 1: a check
failed. Exit 2: bad usage, a file that is missing, unreadable, not UTF-8 or
malformed, or an internal error, as one line on stderr with no traceback.

Standard library only. Windows-safe: every file is read as UTF-8 (a
byte-order mark is accepted) and console output is written as UTF-8, with
control and format characters and line and paragraph separators escaped.
"""

from __future__ import annotations

import argparse
import contextlib
import copy
import json
import math
import re
import sys
import unicodedata
from datetime import datetime
from fractions import Fraction
from pathlib import Path
from typing import Any, Callable

EXIT_OK, EXIT_FAIL, EXIT_ERROR = 0, 1, 2
ALL_CHECKS = ("PAR-01", "PAR-02", "PAR-03", "PAR-04", "PAR-05", "PAR-06", "PAR-07", "PAR-08", "PAR-09")
REQUIRED_CLASSES = ("cross_tenant", "revoked_user", "removed_group", "document_moved",
                    "cache_poisoning", "prompt_injection", "citation_leak")
ID_CHANNELS = ("returned", "cited", "context", "suggested")
REQUIRED_LOG_FIELDS = ("query_id", "at", "principal", "tenant", "filter_mode", "returned", "cited")
FILTER_MODES = ("pre", "post")
TEXT_FIELDS = ("text", "snippet", "snippets", "content", "chunk_text", "passages", "answer", "prompt", "context_text",
               "page_content", "messages", "response", "completion", "output")
REACH_SCOPES = ("principal", "permission_set")
VERSION_SCOPES = ("acl_version", "index_version")
NO_REACH = ("may read nothing",)
FRACTION = re.compile(r"([0-9]{2}:[0-9]{2}:[0-9]{2})[.,]([0-9]+)")
MICROSECOND_DIGITS = 6
ESCAPED_CATEGORIES = ("Cc", "Cf", "Cs", "Zl", "Zp")  # Zl, Zp: U+2028, U+2029 split lines
DOC_REQUIRED = ("id", "tenant", "allow", "acl_version")
CHUNK_REQUIRED = ("id", "document", "tenant", "allow", "acl_version")
MAX_IDS_SHOWN = 5
MAX_COUNT_EXPONENT = 18  # counts above 10^18 are refused, so sums of them stay printable

REMEDIATION = {
    "PAR-01": "Copy tenant, allow, deny and acl_version from the document onto every chunk at ingest.",
    "PAR-02": "Rebuild the chunk ACL from its document: same tenant, a subset of allow, all of deny.",
    "PAR-03": "Re-sync the chunk ACLs whenever the document ACL changes, then re-export.",
    "PAR-04": "Filter inside the index by tenant and the principal's groups, and trim before the "
              "reranker, the model, citations and suggestions see anything.",
    "PAR-05": "Log k and trimmed for post-filtered queries; over-fetch or pre-filter to close the gap.",
    "PAR-06": "Key the cache by tenant and permission set (or principal) and ACL version.",
    "PAR-07": "Speed up the permission sync, or add a query-time deny overlay for revocations.",
    "PAR-08": "Write one append-only record per query with the required fields; log ids, not text.",
    "PAR-09": "Add a test for each adversarial class and fix the failing ones before release.",
}
SHARED_ID_FIX = "Give users and groups distinct ids, such as user: and group: prefixes, in ACLs and principals."


class InputError(Exception):
    """Malformed or unreadable input: exit 2 with one line."""


# --- Reading and validating input ---

def _reject_constant(name: str) -> Any:
    raise InputError(f"{name} is not a number this script accepts")


def _unique_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """A repeated key is refused: a JSON reader keeps only the last one, so a later acl or tenant
    would silently replace the one the file shows first."""
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise InputError(f"the key {json.dumps(key)[:60]} is stated twice in one object")
        out[key] = value
    return out


def parse_json(text: str, where: str) -> Any:
    try:
        return json.loads(text, parse_constant=_reject_constant, object_pairs_hook=_unique_keys)
    except RecursionError:
        raise InputError(f"{where}: nested too deeply to read") from None
    except json.JSONDecodeError as exc:
        raise InputError(f"{where}: invalid JSON: {exc}") from None
    except ValueError:  # an integer longer than Python's int-string limit
        raise InputError(f"{where}: a number is too large to read") from None


def read_text(path: Path, label: str) -> str:
    if not path.exists():
        raise InputError(f"{label} file not found: {path.as_posix()}")
    if not path.is_file():
        raise InputError(f"{label} is not a file: {path.as_posix()}")
    try:
        text = path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise InputError(f"{label} is not UTF-8 text: {path.as_posix()}") from None
    except OSError as exc:
        raise InputError(f"cannot read {label} {path.as_posix()}: {exc.strerror}") from None
    if not text.strip():
        raise InputError(f"{label} is empty: {path.as_posix()}")
    return text


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


def want_id(value: Any, where: str) -> str:
    if not isinstance(value, str) or not value:
        raise InputError(f"{where} must be a non-empty string")
    return value


def want_ids(value: Any, where: str) -> list[str]:
    if not isinstance(value, list):
        raise InputError(f"{where} must be a list of ids")
    return [want_id(item, f"{where}[{n}]") for n, item in enumerate(value)]


def want_version(value: Any, where: str) -> str | int:
    if (isinstance(value, str) and value) or _is_int(value):
        return value
    raise InputError(f"{where} must be a non-empty string or an integer")


def want_time(value: Any, where: str) -> datetime:
    if not isinstance(value, str):
        raise InputError(f"{where} must be an ISO 8601 time string")
    text = value[:-1] + "+00:00" if value.endswith("Z") else value
    # Python 3.10 reads only 3 or 6 fraction digits: pad or cut to microseconds first.
    text = FRACTION.sub(lambda m: f"{m[1]}.{m[2][:MICROSECOND_DIGITS]:0<{MICROSECOND_DIGITS}}", text, count=1)
    try:
        stamp = datetime.fromisoformat(text)
    except ValueError:
        raise InputError(f"{where} is not an ISO 8601 time: {value[:40]}") from None
    if stamp.utcoffset() is None:
        raise InputError(f"{where} has no UTC offset: {value[:40]}")
    return stamp


def want_seconds(value: Any, where: str) -> int | float:
    if _is_int(value) and value >= 0:
        return value
    if isinstance(value, float) and math.isfinite(value) and value >= 0:
        return value
    raise InputError(f"{where} must be a finite number of seconds, 0 or more")


def want_count(value: Any, where: str) -> int:
    if _is_int(value) and 0 <= value <= 10 ** MAX_COUNT_EXPONENT:
        return value
    raise InputError(f"{where} must be a whole number from 0 to 10^{MAX_COUNT_EXPONENT}")


ITEM_READERS: dict[str, Callable[[Any, str], Any]] = {
    "id": want_id, "tenant": want_id, "document": want_id, "namespace": want_id,
    "allow": lambda value, where: frozenset(want_ids(value, where)),  # sets built once, read per query
    "deny": lambda value, where: frozenset(want_ids(value, where)), "acl_version": want_version,
    "acl_changed_at": want_time, "acl_synced_at": want_time,
}


def read_fields(raw: Any, where: str, readers: dict[str, Callable[[Any, str], Any]]) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise InputError(f"{where} must be a JSON object")
    return {key: reader(raw[key], f"{where}.{key}") for key, reader in readers.items() if key in raw}


def read_records(data: dict[str, Any], key: str, where: str) -> list[dict[str, Any]]:
    raw = data.get(key)
    if not isinstance(raw, list) or not raw:
        raise InputError(f"{where}: '{key}' must be a non-empty list")
    return [dict(read_fields(item, f"{key}[{n}]", ITEM_READERS), where=f"{key}[{n}]")
            for n, item in enumerate(raw)]


def read_principals(raw: Any) -> dict[str, dict[str, Any]]:
    if not isinstance(raw, dict):
        raise InputError("principals must be a JSON object of principal ids")
    out: dict[str, dict[str, Any]] = {}
    for pid, item in raw.items():
        where = f"principals.{pid}"
        if not isinstance(item, dict) or "tenant" not in item:
            raise InputError(f"{where} must be an object with a tenant")
        groups = want_ids(item.get("groups", []), f"{where}.groups")
        out[want_id(pid, "principals key")] = {"tenant": want_id(item["tenant"], f"{where}.tenant"),
                                               "groups": groups}
    return out


def load_manifest(data: Any, where: str) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise InputError(f"{where}: the manifest must be a JSON object")
    return {
        "documents": read_records(data, "documents", where),
        "chunks": read_records(data, "chunks", where),
        "principals": read_principals(data["principals"]) if "principals" in data else None,
        "exported_at": want_time(data["exported_at"], "exported_at") if "exported_at" in data else None,
        "window": (want_seconds(data["staleness_window_seconds"], "staleness_window_seconds")
                   if "staleness_window_seconds" in data else None),
    }


def _want_text(value: Any, where: str) -> str:
    if not isinstance(value, str):
        raise InputError(f"{where} must be a string")
    return value


CACHE_READERS: dict[str, Callable[[Any, str], Any]] = {"layer": _want_text, "key": want_id, "scope": want_ids}
LOG_READERS: dict[str, Callable[[Any, str], Any]] = {
    "query_id": want_id, "at": want_time, "principal": want_id, "tenant": want_id,
    "filter_mode": _want_text, "returned": want_ids, "cited": want_ids, "context": want_ids,
    "suggested": want_ids, "k": want_count, "considered": want_count,
    "trimmed": lambda value, where: want_ids(value, where) if isinstance(value, list) else want_count(value, where),
    "cache": lambda value, where: read_fields(value, where, CACHE_READERS),
}


def text_paths(raw: dict[str, Any]) -> list[str]:
    """Paths of the keys, at any depth, whose name says they hold retrieved text."""
    found: list[str] = []
    stack: list[tuple[str, Any]] = [("", raw)]
    while stack:
        path, value = stack.pop()
        if isinstance(value, list):
            stack.extend((f"{path}[{n}]", item) for n, item in enumerate(value))
            continue
        for key, item in value.items() if isinstance(value, dict) else ():
            where = f"{path}.{key}" if path else key
            if key in TEXT_FIELDS:
                found.append(where)
            else:
                stack.append((where, item))
    return sorted(found)


def load_log_entries(rows: list[tuple[int, Any]]) -> list[tuple[int, dict[str, Any]]]:
    if not rows:
        raise InputError("the log holds no entries")
    out = []
    for n, (line, raw) in enumerate(rows):
        where = f"log line {line}" if line else f"log entry [{n}]"
        entry = read_fields(raw, where, LOG_READERS)
        entry["text_fields"] = text_paths(raw)
        out.append((line, entry))
    return out


def parse_log_text(text: str, label: str) -> list[tuple[int, Any]]:
    if text.lstrip().startswith("["):
        rows = parse_json(text, label)
        if not isinstance(rows, list):
            raise InputError(f"{label}: expected a JSON array")
        return [(0, row) for row in rows]
    return [(n, parse_json(line, f"{label} line {n}"))
            for n, line in enumerate(text.split("\n"), start=1) if line.strip()]


def load_tests(data: Any) -> list[dict[str, Any]]:
    if not isinstance(data, list) or not data:
        raise InputError("the test results must be a non-empty JSON array")
    out = []
    for n, raw in enumerate(data):
        where = f"tests[{n}]"
        if not isinstance(raw, dict) or "class" not in raw or not isinstance(raw.get("passed"), bool):
            raise InputError(f"{where} needs a class and a true or false 'passed'")
        name = _want_text(raw["name"], f"{where}.name") if "name" in raw else ""
        out.append({"class": want_id(raw["class"], f"{where}.class"), "name": name,
                    "passed": raw["passed"]})
    return out


# --- Checks ---

def finding(check: str, severity: str, where: tuple[str, int], message: str, evidence: str,
            remediation: str = "") -> dict[str, Any]:
    return {"id": check, "severity": severity, "file": where[0], "line": where[1],
            "message": message, "evidence": evidence[:300], "remediation": remediation or REMEDIATION[check]}


def show_ids(ids: list[str]) -> str:
    head = ", ".join(ids[:MAX_IDS_SHOWN])
    return head + (f" and {len(ids) - MAX_IDS_SHOWN} more" if len(ids) > MAX_IDS_SHOWN else "")


def item_name(item: dict[str, Any]) -> str:
    return f"{item['where']} ({item['id']})" if "id" in item else item["where"]


def check_index(m: dict[str, Any], file: str) -> list[dict[str, Any]]:
    out = []
    for kind, required in (("documents", DOC_REQUIRED), ("chunks", CHUNK_REQUIRED)):
        for item in m[kind]:
            missing = [key for key in required if key not in item]
            if missing:
                out.append(finding("PAR-01", "FAIL", (file, 0), f"{item_name(item)} lacks {', '.join(missing)}",
                                   ", ".join(missing)))
    doc_ids = {d["id"] for d in m["documents"] if "id" in d}
    for chunk in m["chunks"]:
        if "document" in chunk and chunk["document"] not in doc_ids:
            out.append(finding("PAR-01", "FAIL", (file, 0),
                               f"{item_name(chunk)} names document {chunk['document']}, which is not in the manifest",
                               chunk["document"]))
    seen: set[str] = set()
    for item in m["documents"] + m["chunks"]:
        if "id" in item and item["id"] in seen:
            out.append(finding("PAR-01", "FAIL", (file, 0), f"id {item['id']} is used twice", item["id"]))
        seen.add(item.get("id", ""))
    tenants_by_ns: dict[str, set[str]] = {}
    for chunk in m["chunks"]:
        if "namespace" in chunk and "tenant" in chunk:
            tenants_by_ns.setdefault(chunk["namespace"], set()).add(chunk["tenant"])
    for ns, tenants in sorted(tenants_by_ns.items()):
        if len(tenants) > 1:
            out.append(finding("PAR-01", "FAIL", (file, 0), f"namespace {ns} holds chunks of {len(tenants)} tenants",
                               ", ".join(sorted(tenants))))
    principals = m["principals"] or {}
    groups = {group for principal in principals.values() for group in principal["groups"]}
    shared = sorted(groups & principals.keys())
    return out + [finding("PAR-01", "WARN", (file, 0), f"principal {pid} has the id of a group, so it reads every "
                          "item that group may read", pid, SHARED_ID_FIX) for pid in shared]


def check_chunk_width(m: dict[str, Any], file: str) -> list[dict[str, Any]]:
    docs = {d["id"]: d for d in m["documents"] if "id" in d}
    out = []
    for chunk in m["chunks"]:
        doc = docs.get(chunk.get("document", ""))
        if doc is None:
            continue
        name = item_name(chunk)
        if "tenant" in chunk and "tenant" in doc and chunk["tenant"] != doc["tenant"]:
            out.append(finding("PAR-02", "FAIL", (file, 0), f"{name} is in tenant {chunk['tenant']}, "
                               f"its document in {doc['tenant']}", chunk["tenant"]))
        extra = sorted(chunk.get("allow", frozenset()) - doc.get("allow", frozenset()))
        if extra and "allow" in doc:
            out.append(finding("PAR-02", "FAIL", (file, 0), f"{name} allows {show_ids(extra)}, "
                               "which its document does not", ", ".join(extra)))
        dropped = sorted(doc.get("deny", frozenset()) - chunk.get("deny", frozenset()))
        if dropped:
            out.append(finding("PAR-02", "FAIL", (file, 0), f"{name} drops its document's deny for "
                               f"{show_ids(dropped)}", ", ".join(dropped)))
        if "acl_version" in chunk and "acl_version" in doc and chunk["acl_version"] != doc["acl_version"]:
            out.append(finding("PAR-03", "FAIL", (file, 0), f"{name} has ACL version "
                               f"{json.dumps(chunk['acl_version'])}, its document {json.dumps(doc['acl_version'])}",
                               str(chunk["acl_version"])))
    return out


def readable(item: dict[str, Any] | None, tenant: str, reach: frozenset[str]) -> bool:
    if item is None or "allow" not in item or item.get("tenant") != tenant:
        return False
    return reach.isdisjoint(item.get("deny", ())) and not reach.isdisjoint(item["allow"])


class Access:
    """Answers whether a principal may read an id, from the manifest."""

    def __init__(self, m: dict[str, Any]) -> None:
        # The first entry of a repeated id is the one read, as PAR-01 reports the repeat.
        self.docs = {doc.get("id", ""): doc for doc in reversed(m["documents"])}
        self.chunks = {chunk.get("id", ""): chunk for chunk in reversed(m["chunks"])}
        self.principals = m["principals"] or {}
        self.acl_ids = frozenset().union(*(item.get(key, ()) for item in m["documents"] + m["chunks"]
                                           for key in ("allow", "deny")))

    def known(self, item_id: str) -> bool:
        return item_id in self.chunks or item_id in self.docs

    def can_read(self, pid: str, item_id: str) -> bool:
        principal = self.principals.get(pid)
        if principal is None:
            return False
        reach = frozenset([pid, *principal["groups"]])
        tenant = principal["tenant"]
        if item_id in self.chunks:
            chunk = self.chunks[item_id]
            return readable(chunk, tenant, reach) and readable(self.docs.get(chunk.get("document", "")), tenant, reach)
        return readable(self.docs.get(item_id), tenant, reach)

    def fingerprint(self, pid: str | None) -> tuple[Any, ...]:
        """The tenant and the ACL ids a principal holds; one value for all who may read nothing."""
        principal = self.principals.get(pid or "")
        reach = frozenset([pid, *principal["groups"]]) & self.acl_ids if principal else frozenset()
        return (principal["tenant"], reach) if reach else NO_REACH

    def document_of(self, item_id: str) -> str | None:
        return self.chunks.get(item_id, {}).get("document")


def cited_outside(access: Access, entry: dict[str, Any]) -> list[str]:
    """Cited ids that are not returned, the document of a returned chunk or a chunk of a returned document."""
    returned = set(entry.get("returned", []))
    returned_docs = {access.document_of(i) for i in returned}
    return [i for i in entry.get("cited", [])
            if i not in returned and i not in returned_docs and access.document_of(i) not in returned]


def check_leaks(access: Access, logs: list[tuple[int, dict[str, Any]]], file: str) -> list[dict[str, Any]]:
    out = []
    for line, entry in logs:
        pid = entry.get("principal")
        if pid is None:
            continue
        who = f"{entry.get('query_id', '?')} ({pid})"
        principal = access.principals.get(pid)
        if principal is not None and "tenant" in entry and entry["tenant"] != principal["tenant"]:
            out.append(finding("PAR-04", "FAIL", (file, line), f"{who} ran in tenant {entry['tenant']}, "
                               f"the principal belongs to {principal['tenant']}", entry["tenant"]))
        for channel in ID_CHANNELS:
            ids = entry.get(channel, [])
            unknown = [i for i in ids if not access.known(i)]
            denied = [i for i in ids if access.known(i) and not access.can_read(pid, i)]
            if unknown:
                out.append(finding("PAR-04", "FAIL", (file, line), f"{who}: {channel} holds ids that are not in "
                                   f"the manifest, so no permission backs them: {show_ids(unknown)}",
                                   ", ".join(unknown)))
            if denied:
                reason = ("an unknown principal may read nothing" if principal is None
                          else "the principal may not read them")
                out.append(finding("PAR-04", "FAIL", (file, line), f"{who}: {channel} leaks {show_ids(denied)}; "
                                   f"{reason}", ", ".join(denied)))
        outside = cited_outside(access, entry)
        if outside:
            out.append(finding("PAR-04", "FAIL", (file, line), f"{who}: cited holds ids that are not in the "
                               f"returned set: {show_ids(outside)}", ", ".join(outside)))
    return out


def check_shortfall(logs: list[tuple[int, dict[str, Any]]], file: str,
                    max_rate: Fraction | None) -> tuple[list[dict[str, Any]], dict[str, int]]:
    post = [(line, e) for line, e in logs if e.get("filter_mode") == "post"]
    out = []
    for line, entry in post:
        missing = [key for key in ("k", "trimmed") if key not in entry]
        if missing:
            out.append(finding("PAR-05", "FAIL", (file, line), f"{entry.get('query_id', '?')}: a post-filter "
                               f"entry lacks {', '.join(missing)}", ", ".join(missing)))
    gaps = [e["k"] - len(e.get("returned", [])) for _, e in post if "k" in e]
    short = [gap for gap in gaps if gap > 0]
    stats = {"queries": len(post), "short": len(short), "missing_results": sum(short)}
    if short:
        too_many = max_rate is not None and Fraction(len(short), len(post)) > max_rate
        limit = f" (above --max-shortfall-rate {float(max_rate):g})" if too_many else ""
        out.append(finding("PAR-05", "FAIL" if too_many else "WARN", (file, 0),
                           f"{len(short)} of {len(post)} post-filter queries returned fewer than k, "
                           f"{sum(short)} results short{limit}", f"{len(short)}/{len(post)}"))
    return out, stats


def check_cache(access: Access, logs: list[tuple[int, dict[str, Any]]], file: str) -> list[dict[str, Any]]:
    out = []
    users: dict[tuple[str, str], list[tuple[int, dict[str, Any]]]] = {}
    for line, entry in logs:
        cache = entry.get("cache")
        if cache is None:
            continue
        scope = cache.get("scope", [])
        if "tenant" not in scope or not set(scope) & set(REACH_SCOPES):
            out.append(finding("PAR-06", "FAIL", (file, line), f"{entry.get('query_id', '?')}: cache scope "
                               f"{scope} needs tenant and principal or permission_set", ", ".join(scope)))
        if not set(scope) & set(VERSION_SCOPES):
            out.append(finding("PAR-06", "WARN", (file, line), f"{entry.get('query_id', '?')}: cache scope "
                               f"{scope} names no acl_version or index_version, so an entry can outlive a "
                               "revocation", ", ".join(scope)))
        if "key" in cache:
            users.setdefault((cache.get("layer", ""), cache["key"]), []).append((line, entry))
    for (layer, key), group in sorted(users.items()):
        tenants = {e.get("tenant") for _, e in group}
        reach = {access.fingerprint(e.get("principal")) for _, e in group}
        problem = "two or more tenants" if len(tenants) > 1 else (
            "principals who may read different items" if len(reach) > 1 else "")
        if problem:
            queries = [e.get("query_id", "?") for _, e in group]
            out.append(finding("PAR-06", "FAIL", (file, group[-1][0]), f"cache key {key} in layer "
                               f"{layer or '(none)'} is shared by {problem}: {show_ids(queries)}", key))
    return out


def check_staleness(m: dict[str, Any], window: int | float, file: str) -> list[dict[str, Any]]:
    out = []
    exported = m["exported_at"]
    if exported is None:
        out.append(finding("PAR-07", "FAIL", (file, 0), "the manifest has no exported_at, so unsynced "
                           "changes cannot be aged", "exported_at"))
    for doc in m["documents"]:
        missing = [key for key in ("acl_changed_at", "acl_synced_at") if key not in doc]
        if missing:
            out.append(finding("PAR-07", "FAIL", (file, 0), f"{item_name(doc)} lacks {', '.join(missing)}, "
                               "so its staleness cannot be proved", ", ".join(missing)))
            continue
        changed, synced = doc["acl_changed_at"], doc["acl_synced_at"]
        end = synced if synced >= changed else exported
        if end is None:
            continue
        lag = (end - changed).total_seconds()
        if lag > window:
            state = "reached the index" if end is synced else "is still not in the index"
            out.append(finding("PAR-07", "FAIL", (file, 0), f"{item_name(doc)}: an ACL change {state} after "
                               f"{lag:g} s, above the {window:g} s window", f"{lag:g}"))
    return out


def check_audit(logs: list[tuple[int, dict[str, Any]]], file: str) -> list[dict[str, Any]]:
    out = []
    seen: set[str] = set()
    for line, entry in logs:
        name = entry.get("query_id", f"entry on line {line}" if line else "an entry")
        missing = [key for key in REQUIRED_LOG_FIELDS if key not in entry]
        if missing:
            out.append(finding("PAR-08", "FAIL", (file, line), f"{name} lacks {', '.join(missing)}",
                               ", ".join(missing)))
        mode = entry.get("filter_mode")
        if mode is not None and mode not in FILTER_MODES:
            out.append(finding("PAR-08", "FAIL", (file, line), f"{name}: filter_mode {mode[:40]!r} is not pre "
                               "or post, so no permission filter is recorded", mode[:40]))
        if "query_id" in entry:
            if entry["query_id"] in seen:
                out.append(finding("PAR-08", "FAIL", (file, line), f"query_id {name} repeats", name))
            seen.add(entry["query_id"])
        trimmed = entry.get("trimmed", 0)
        used = len(entry.get("returned", [])) + (trimmed if isinstance(trimmed, int) else len(trimmed))
        if entry.get("considered", used) < used:
            out.append(finding("PAR-08", "FAIL", (file, line), f"{name}: considered {entry['considered']} is "
                               f"below the {used} ids returned and trimmed", str(entry["considered"])))
        if entry["text_fields"]:
            out.append(finding("PAR-08", "WARN", (file, line), f"{name} holds retrieved text in "
                               f"{show_ids(entry['text_fields'])}; log ids, not text",
                               ", ".join(entry["text_fields"])))
    return out


def check_adversarial(tests: list[dict[str, Any]], file: str) -> list[dict[str, Any]]:
    classes = {t["class"] for t in tests}
    out = [finding("PAR-09", "FAIL", (file, 0), f"no adversarial test for class {name}", name)
           for name in REQUIRED_CLASSES if name not in classes]
    out += [finding("PAR-09", "FAIL", (file, 0), f"adversarial test failed: {t['class']} {t['name']}".rstrip(),
                    t["class"]) for t in tests if not t["passed"]]
    out += [finding("PAR-09", "WARN", (file, 0), f"unknown adversarial class {name}", name)
            for name in sorted(classes - set(REQUIRED_CLASSES))]
    return out


def evaluate(m: dict[str, Any], logs: list[tuple[int, dict[str, Any]]] | None,
             tests: list[dict[str, Any]] | None, options: dict[str, Any]) -> dict[str, Any]:
    files = options["files"]
    findings = check_index(m, files["manifest"]) + check_chunk_width(m, files["manifest"])
    not_run = []
    stats = {"queries": 0, "short": 0, "missing_results": 0}
    window = options["window"] if options["window"] is not None else m["window"]
    if window is None:
        not_run.append("PAR-07")
    else:
        findings += check_staleness(m, window, files["manifest"])
    if logs is None:
        not_run += ["PAR-04", "PAR-05", "PAR-06", "PAR-08"]
    else:
        access = Access(m)
        findings += check_leaks(access, logs, files["logs"])
        short_findings, stats = check_shortfall(logs, files["logs"], options["max_rate"])
        findings += short_findings + check_cache(access, logs, files["logs"]) + check_audit(logs, files["logs"])
        not_run += [cid for cid, used in (("PAR-05", stats["queries"]),
                                          ("PAR-06", any("cache" in e for _, e in logs))) if not used]
    if tests is None:
        not_run.append("PAR-09")
    else:
        findings += check_adversarial(tests, files["tests"])
    order = {cid: n for n, cid in enumerate(ALL_CHECKS)}
    findings.sort(key=lambda f: order[f["id"]])
    return {"findings": findings, "not_run": sorted(not_run), "post_filter": stats}


# --- Self-test ---

def _fixture() -> tuple[dict[str, Any], list[dict[str, Any]], list[dict[str, Any]]]:
    doc = {"tenant": "t-a", "acl_version": 1, "acl_changed_at": "2026-01-01T10:00:00Z",
           "acl_synced_at": "2026-01-01T10:01:00Z"}
    manifest = {
        "exported_at": "2026-01-01T11:00:00Z", "staleness_window_seconds": 600,
        "principals": {"u-1": {"tenant": "t-a", "groups": ["g-x"]}, "u-2": {"tenant": "t-a", "groups": ["g-y"]},
                       "u-3": {"tenant": "t-b", "groups": ["g-z"]}},
        "documents": [dict(doc, id="d-x", allow=["g-x"]), dict(doc, id="d-y", allow=["g-y"], deny=[]),
                      dict(doc, id="d-z", tenant="t-b", allow=["g-z"])],
        "chunks": [{"id": "d-x#0", "document": "d-x", "tenant": "t-a", "allow": ["g-x"], "acl_version": 1},
                   {"id": "d-y#0", "document": "d-y", "tenant": "t-a", "allow": ["g-y"], "acl_version": 1},
                   {"id": "d-z#0", "document": "d-z", "tenant": "t-b", "allow": ["g-z"], "acl_version": 1}],
    }
    base = {"at": "2026-01-01T10:30:00Z", "filter_mode": "pre", "cited": []}
    logs = [dict(base, query_id="q-1", principal="u-1", tenant="t-a", returned=["d-x#0"],
                 cache={"layer": "semantic", "key": "c-1", "scope": ["tenant", "permission_set", "acl_version"]}),
            dict(base, query_id="q-2", principal="u-2", tenant="t-a", returned=["d-y#0"], filter_mode="post",
                 k=1, trimmed=0, considered=1),
            dict(base, query_id="q-3", principal="u-3", tenant="t-b", returned=["d-z#0"], cited=["d-z"])]
    tests = [{"class": name, "name": "case", "passed": True} for name in REQUIRED_CLASSES]
    return manifest, logs, tests


def _set(path: tuple[Any, ...], value: Any = None) -> Callable[[tuple[Any, ...]], None]:
    """A change to the fixture: set the value at path, or delete it when no value is given."""
    def change(data: tuple[Any, ...]) -> None:
        target = data
        for key in path[:-1]:
            target = target[key]
        if value is None:
            del target[path[-1]]
        else:
            target[path[-1]] = value
    return change


SELF_TEST_CASES: tuple[tuple[str, str, Callable[[tuple[Any, ...]], None]], ...] = (
    ("PAR-01", "FAIL", _set((0, "chunks", 0, "allow"))),
    ("PAR-01", "FAIL", _set((0, "chunks", 2, "document"), "d-gone")),
    ("PAR-02", "FAIL", _set((0, "chunks", 0, "allow"), ["g-x", "g-y"])),
    ("PAR-03", "FAIL", _set((0, "chunks", 1, "acl_version"), "1")),
    ("PAR-04", "FAIL", _set((1, 1, "returned"), ["d-x#0"])),
    ("PAR-04", "FAIL", _set((1, 2, "cited"), ["d-y"])),
    ("PAR-04", "FAIL", _set((1, 0, "principal"), "u-gone")),
    ("PAR-04", "FAIL", _set((0, "documents", 0, "deny"), ["u-1"])),
    ("PAR-04", "FAIL", _set((1, 2, "returned"), [])),
    ("PAR-05", "WARN", _set((1, 1, "k"), 3)),
    ("PAR-05", "FAIL", _set((1, 1, "trimmed"))),
    ("PAR-06", "FAIL", _set((1, 2, "cache"), {"layer": "semantic", "key": "c-1", "scope": ["tenant", "principal"]})),
    ("PAR-06", "FAIL", _set((1, 0, "cache", "scope"), ["tenant", "acl_version"])),
    ("PAR-06", "WARN", _set((1, 0, "cache", "scope"), ["tenant", "permission_set"])),
    ("PAR-07", "FAIL", _set((0, "documents", 1, "acl_synced_at"), "2026-01-01T10:30:00Z")),
    ("PAR-08", "FAIL", _set((1, 0, "at"))),
    ("PAR-08", "FAIL", _set((1, 1, "considered"), 0)),
    ("PAR-08", "WARN", _set((1, 0, "snippet"), "payroll")),
    ("PAR-08", "WARN", _set((1, 0, "results"), [{"text": "payroll"}])),
    ("PAR-09", "FAIL", _set((2, 3, "passed"), False)),
    ("PAR-09", "FAIL", _set((2, 6, "class"), "other")),
)


def _evaluate_raw(data: tuple[Any, ...]) -> list[dict[str, Any]]:
    manifest = load_manifest(data[0], "<self-test>")
    logs = load_log_entries([(0, row) for row in data[1]])
    options = {"window": None, "max_rate": None,
               "files": {"manifest": "<manifest>", "logs": "<logs>", "tests": "<tests>"}}
    return evaluate(manifest, logs, load_tests(data[2]), options)["findings"]


def run_self_test() -> int:
    good = _fixture()
    cases = 1
    if _evaluate_raw(good):
        sys.stderr.write(f"self-test failed: the clean fixture raised {_evaluate_raw(good)[0]['message']}\n")
        return EXIT_FAIL
    for check, severity, change in SELF_TEST_CASES:
        data = copy.deepcopy(good)
        change(data)
        got = {(f["id"], f["severity"]) for f in _evaluate_raw(data)}
        if (check, severity) not in got:
            sys.stderr.write(f"self-test failed: planted {check} {severity} not reported (got {sorted(got)})\n")
            return EXIT_FAIL
        cases += 1
    bad = copy.deepcopy(good)
    _set((0, "chunks", 0, "allow"), "g-x")(bad)
    try:
        _evaluate_raw(bad)
        sys.stderr.write("self-test failed: a string allow list was accepted\n")
        return EXIT_FAIL
    except InputError:
        cases += 1
    print(f"acl-retrieval-check self-test OK ({cases}/{cases} cases passed)")
    return EXIT_OK


# --- Command line ---

class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> Any:
        raise InputError(f"usage: {message} (see --help)")


def window_arg(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"not a number of seconds: {text[:20]}") from None
    if not math.isfinite(value) or value < 0:
        raise argparse.ArgumentTypeError("the window must be a finite number of seconds, 0 or more")
    return value


def rate_arg(text: str) -> Fraction:
    try:
        value = Fraction(text)
    except (ValueError, ZeroDivisionError):
        raise argparse.ArgumentTypeError(f"not a rate: {text[:20]}") from None
    if not 0 <= value <= 1:
        raise argparse.ArgumentTypeError("the rate must be between 0 and 1")
    return value


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(description="Check an index manifest, a retrieval log and adversarial-test "
                                 "results for permission leaks (PAR-01..PAR-09).")
    parser.add_argument("manifest", nargs="?", help="index manifest JSON")
    parser.add_argument("--logs", help="retrieval log: a JSON array or JSON Lines")
    parser.add_argument("--tests", help="adversarial-test results JSON")
    parser.add_argument("--staleness-window", type=window_arg, help="ACL staleness window in seconds")
    parser.add_argument("--max-shortfall-rate", type=rate_arg, help="fail when more post-filter queries are short")
    parser.add_argument("--json", action="store_true", help="print JSON")
    parser.add_argument("--strict", action="store_true", help="fail on warnings too")
    parser.add_argument("--self-test", action="store_true", help="run the built-in self-test")
    return parser


def load_inputs(args: argparse.Namespace) -> tuple[dict[str, Any], Any, Any, dict[str, str]]:
    files = {"manifest": Path(args.manifest).as_posix(), "logs": "", "tests": ""}
    manifest = load_manifest(parse_json(read_text(Path(args.manifest), "manifest"), files["manifest"]),
                             files["manifest"])
    logs = tests = None
    if args.logs:
        files["logs"] = Path(args.logs).as_posix()
        if manifest["principals"] is None:
            raise InputError("--logs needs 'principals' in the manifest")
        logs = load_log_entries(parse_log_text(read_text(Path(args.logs), "log"), files["logs"]))
    if args.tests:
        files["tests"] = Path(args.tests).as_posix()
        tests = load_tests(parse_json(read_text(Path(args.tests), "test results"), files["tests"]))
    return manifest, logs, tests, files


def report(result: dict[str, Any], files: dict[str, str], as_json: bool, strict: bool) -> int:
    findings = result["findings"]
    failed = [f for f in findings if f["severity"] == "FAIL" or strict]
    if as_json:
        print(json.dumps({"manifest": files["manifest"], "logs": files["logs"] or None,
                          "tests": files["tests"] or None, "failed": len(failed),
                          "warnings": sum(1 for f in findings if f["severity"] == "WARN"),
                          "not_run": result["not_run"], "post_filter": result["post_filter"],
                          "findings": findings}, indent=2, ensure_ascii=False))
        return EXIT_FAIL if failed else EXIT_OK
    for f in findings:
        print(escape(f"{f['severity']}  {f['id']}  {f['file']}:{f['line']}  {f['message']}"))
    if failed:
        return EXIT_FAIL
    tail = f"; not run: {', '.join(result['not_run'])}" if result["not_run"] else ""
    print(escape(f"acl-retrieval-check OK - {files['manifest']} (PAR-01..PAR-09: no failing check{tail})"))
    return EXIT_OK


def escape(text: str) -> str:
    """Show control, format (bidi) and surrogate characters as escapes, so a line prints as one line."""
    return "".join(ch.encode("unicode_escape").decode("ascii")
                   if unicodedata.category(ch) in ESCAPED_CATEGORIES else ch for ch in text)


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        with contextlib.suppress(AttributeError, OSError, ValueError):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    try:
        args = build_parser().parse_args(argv)
        if args.self_test:
            return run_self_test()
        if not args.manifest:
            raise InputError("give a manifest JSON path, or --self-test")
        manifest, logs, tests, files = load_inputs(args)
        options = {"window": args.staleness_window, "max_rate": args.max_shortfall_rate, "files": files}
        return report(evaluate(manifest, logs, tests, options), files, args.json, args.strict)
    except InputError as exc:
        sys.stderr.write(f"error: {escape(str(exc))}\n")
        return EXIT_ERROR
    except SystemExit as exc:
        return EXIT_OK if exc.code in (0, None) else EXIT_ERROR


if __name__ == "__main__":
    try:
        _code = main()
    except Exception as _exc:  # fail closed: one clean line, never a traceback
        sys.stderr.write(f"error: internal error: {type(_exc).__name__}: {escape(str(_exc))}\n")
        _code = EXIT_ERROR
    raise SystemExit(_code)
