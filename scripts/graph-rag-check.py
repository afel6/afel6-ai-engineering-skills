#!/usr/bin/env python3
"""Executable standard for the graphrag-knowledge-graph skill.

Checks a GraphRAG graph export (JSON or JSON Lines) and, with --eval, an
eval file. The format, field by field, is in the skill's
references/export-format.md. Checks:

    GRG-01  structure: objects, required fields of the right types, unique
            ids, a known JSON Lines kind (unknown top-level key: warning)
    GRG-02  every entity and relation cites a chunk that exists, not deleted
    GRG-03  every relation's source and target is an existing entity
    GRG-04  warning: two entities share a type and a normalised name and
            neither lists the other in distinct_from
    GRG-05  members are entities, no community is empty or lists a member
            twice, at most one community per entity per level (an entity in no
            level-0 community: warning)
    GRG-06  level 0 has no parent; any other level has a parent one level up
            whose members include its own
    GRG-07  a summary's community exists, it names only members and cites
            live chunks of the community's evidence (no summary: warning)
    GRG-08  no summary older than its community or a member entity, no
            version above graph_version (no built_at: warning)
    GRG-09  eval: unique ids, question text, scope local or global, both
            scopes present
    GRG-10  eval: every answer has text and cites a live chunk or an
            existing summary
    GRG-11  eval: every system answers every question (one system: warning)

Not checked, needs a person: whether an extraction is true to its chunk, a
citation supports its sentence, a merge was right, or the questions are a
fair sample. A section the export leaves out is named as not checked.

Usage:
    python graph-rag-check.py <export.json|export.jsonl> [--eval <eval>] [--json] [--strict]
    python graph-rag-check.py --self-test

A .jsonl or .ndjson file is read as JSON Lines, any other as one JSON
document; a UTF-8 byte-order mark is accepted. Standard library only.

Exit codes:
    0  no failing check (warnings print; --strict makes them fail)
    1  at least one check failed
    2  bad usage; a missing, unreadable or non-UTF-8 file; malformed JSON or
       JSON Lines; a key stated twice; a number too long to read; a section
       that is not a list; no entity or no question; for --self-test, no
       graph_rag_selftest.py beside this script; an internal error.
       One line on stderr, never a traceback.
"""

from __future__ import annotations

import argparse
import json
import re
import reprlib
import sys
import unicodedata
from collections import Counter
from pathlib import Path
from typing import Any

sys.dont_write_bytecode = True  # no __pycache__ beside an installed copy

EXIT_OK = 0
EXIT_FAIL = 1
EXIT_ERROR = 2

# House default, not a measured value: a duplicate group larger than this is
# reported once, without the pairwise distinct_from test.
MAX_PAIR_GROUP = 50
MAX_LISTED = 5  # ids listed in one message before "and N more"
JSONL_SUFFIXES = (".jsonl", ".ndjson")
SECTIONS = ("chunks", "entities", "relations", "communities", "summaries")
KINDS = {"chunk": "chunks", "entity": "entities", "relation": "relations",
         "community": "communities", "summary": "summaries"}
SCOPES = ("local", "global")
CHECK_IDS = tuple(f"GRG-{n:02d}" for n in range(1, 12))
TATWEEL = "ـ"
# Combining marks are dropped after a letter of these scripts (accents, vowel points) and kept
# after any other, where they carry the word (a Devanagari or Thai vowel sign).
DROP_MARKS_AFTER = ("LATIN", "GREEK", "CYRILLIC", "ARABIC", "HEBREW")
MAX_MESSAGE = 1000  # characters; a longer message keeps its start and its end
# Text output escapes these: controls, format characters (bidi, zero-width, tags) and line and paragraph
# separators, which can break a line, reorder it or hide text in it.
HIDDEN_CATEGORIES = frozenset({"Cc", "Cf", "Zl", "Zp"})
# Default_Ignorable_Code_Point, Unicode 18.0 DerivedCoreProperties.txt (4,174 code points): also shown as
# nothing, such as the combining grapheme joiner, variation selectors and the unassigned tag characters.
IGNORABLE_RE = re.compile("[\u00ad\u034f\u061c\u115f\u1160\u17b4\u17b5\u180b-\u180f\u200b-\u200f"
                          "\u202a-\u202e\u2060-\u206f\u3164\ufe00-\ufe0f\ufeff\uffa0\ufff0-\ufff8"
                          "\U0001bca0-\U0001bca3\U0001d173-\U0001d17a\U000e0000-\U000e0fff]")
SHORT = reprlib.Repr()  # evidence stays short and shallow, whatever the input holds
SHORT.maxstring = SHORT.maxother = 80

# (field, kind, required) per section; other fields are ignored.
FIELDS = {
    "chunks": (("id", "id", True), ("deleted", "bool", False), ("updated_at", "count", False)),
    "entities": (("id", "id", True), ("name", "text", True), ("type", "text", True),
                 ("source_chunks", "ids", True), ("distinct_from", "ids", False), ("updated_at", "count", False)),
    "relations": (("id", "id", True), ("source", "id", True), ("target", "id", True),
                  ("source_chunks", "ids", True), ("type", "text", False), ("updated_at", "count", False)),
    "communities": (("id", "id", True), ("level", "count", True), ("members", "ids", True),
                    ("parent", "parent", False), ("updated_at", "count", False)),
    "summaries": (("id", "id", True), ("community", "id", True), ("entities", "ids", True),
                  ("source_chunks", "ids", True), ("built_at", "count", False)),
}
KIND_WORDS = {"id": "an id (non-empty string or whole number)", "ids": "a list of ids",
              "text": "non-empty text", "bool": "true or false", "count": "a whole number of 0 or more",
              "parent": "an id or null"}

REMEDIATION = {
    "GRG-01": "Write the record in the format of references/export-format.md: an object, required fields, unique ids.",
    "GRG-02": "Keep the chunk ids each record came from; on a delete, remove the chunk id and drop records left with none.",
    "GRG-03": "Repoint the relation to the surviving entity after a merge, or drop it with the entity it named.",
    "GRG-04": "Resolve the pair: merge it and log the merge, or mark each with distinct_from and say why.",
    "GRG-05": "Rebuild community membership from the current entities; at most one community per entity per level.",
    "GRG-06": "Rebuild the hierarchy: a parent one level up whose members include every member of its child.",
    "GRG-07": "Regenerate the summary from the community's own members and cite their live chunk ids.",
    "GRG-08": "Re-summarise the community after the update and stamp the summary with the version it was built from.",
    "GRG-09": "Write both local and global questions, each with a unique id, question text and scope.",
    "GRG-10": "Cite the live chunk ids or summary ids each answer rests on.",
    "GRG-11": "Run every system, plain vector RAG included, on every question so the comparison is paired.",
}


class InputError(Exception):
    """Input the checker cannot use: exit 2 with this one line."""


# ---------------------------------------------------------------- reading

def _no_repeated_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise InputError(f"key {key!r} is stated twice in one object")
        result[key] = value
    return result


def parse_json(text: str, where: str) -> Any:
    try:
        return json.loads(text, object_pairs_hook=_no_repeated_keys)
    except InputError as exc:
        raise InputError(f"{where}: {exc}") from None
    except RecursionError:
        raise InputError(f"{where}: nested too deeply to read") from None
    except json.JSONDecodeError as exc:
        raise InputError(f"{where}: not valid JSON ({exc.msg} at line {exc.lineno} column {exc.colno})") from None
    except ValueError:
        raise InputError(f"{where}: a number has too many digits to read") from None


def read_text(path: Path, label: str) -> str:
    if not path.is_file():
        raise InputError(f"{label} file not found: {path.as_posix()}")
    try:
        return path.read_bytes().decode("utf-8-sig")
    except OSError as exc:
        raise InputError(f"cannot read {label} file {path.as_posix()}: {exc.strerror or exc}") from None
    except UnicodeDecodeError:
        raise InputError(f"{label} file is not UTF-8 text: {path.as_posix()}") from None


def json_lines(text: str, label: str) -> list[tuple[int, Any]]:
    # split on "\n" only: str.splitlines() also breaks on U+2028, which JSON allows inside a string
    rows = []
    for number, line in enumerate(text.split("\n"), 1):
        if line.strip():
            rows.append((number, parse_json(line, f"{label} line {number}")))
    return rows


def shortened(message: str) -> str:
    """A value from the input can be any length: a long message keeps its start and its end."""
    if len(message) <= MAX_MESSAGE:
        return message
    return f"{message[:MAX_MESSAGE // 2]} ... {message[-MAX_MESSAGE // 2:]}"


def shown(text: str) -> str:
    """Text output: each hidden character is printed as its escape, such as \\u202e, so a line stays one line."""
    if text.isascii() and text.isprintable():
        return text
    return "".join(ascii(ch)[1:-1] if unicodedata.category(ch) in HIDDEN_CATEGORIES or IGNORABLE_RE.match(ch)
                   else ch for ch in text)


def finding(cid: str, severity: str, file: str, line: int, message: str, evidence: str = "") -> dict[str, Any]:
    return {"id": cid, "severity": severity, "file": file, "line": line, "message": shortened(message),
            "evidence": evidence, "remediation": REMEDIATION[cid]}


def export_from_object(data: Any, file: str) -> dict[str, Any]:
    if not isinstance(data, dict):
        raise InputError("export root must be a JSON object with chunks and entities lists")
    raw: dict[str, list[tuple[str, int, Any]]] = {s: [] for s in SECTIONS}
    notes = []
    for key, value in data.items():
        if key == "graph_version":
            continue
        if key not in SECTIONS:
            notes.append(finding("GRG-01", "WARN", file, 0,
                                 f"top-level key {key!r} is not part of the export format; its records are not checked"))
            continue
        if not isinstance(value, list):
            raise InputError(f"export section {key!r} must be a list, not {type(value).__name__}")
        raw[key] = [(f"{key}[{i}]", 0, item) for i, item in enumerate(value)]
    version = ("graph_version", 0, data["graph_version"]) if "graph_version" in data else None
    present = {s for s in SECTIONS if s in data}
    return {"file": file, "raw": raw, "version": version, "present": present, "notes": notes}


def export_from_lines(rows: list[tuple[int, Any]], file: str) -> dict[str, Any]:
    raw: dict[str, list[tuple[str, int, Any]]] = {s: [] for s in SECTIONS}
    notes, version = [], None
    for number, obj in rows:
        kind = obj.get("kind") if isinstance(obj, dict) else None
        if not isinstance(obj, dict):
            notes.append(finding("GRG-01", "FAIL", file, number, f"line {number} is not a JSON object"))
        elif kind == "meta" and version is not None:
            notes.append(finding("GRG-01", "FAIL", file, number, f"line {number} is a second meta line"))
        elif kind == "meta":
            version = (f"line {number}", number, obj.get("graph_version"))
        elif isinstance(kind, str) and kind in KINDS:
            raw[KINDS[kind]].append((f"line {number}", number, obj))
        else:
            notes.append(finding("GRG-01", "FAIL", file, number,
                                 f"line {number} has kind {kind!r}; expected one of meta, {', '.join(KINDS)}"))
    present = {s for s in SECTIONS if raw[s]}
    return {"file": file, "raw": raw, "version": version, "present": present, "notes": notes}


def load_export(path: Path) -> dict[str, Any]:
    text = read_text(path, "export")
    file = path.as_posix()
    if path.suffix.lower() in JSONL_SUFFIXES:
        export = export_from_lines(json_lines(text, "export"), file)
    else:
        if not text.strip():
            raise InputError(f"export file is empty, nothing to check: {file}")
        export = export_from_object(parse_json(text, "export"), file)
    if not export["raw"]["entities"]:
        raise InputError(f"export has no entity, nothing to check: {file}")
    return export


def questions_from(data: Any, file: str, lines: list[int] | None = None) -> list[tuple[str, int, Any]]:
    if lines is None:
        if isinstance(data, dict) and isinstance(data.get("questions"), list):
            data = data["questions"]
        if not isinstance(data, list):
            raise InputError("eval file must be a JSON array of questions or an object with a questions list")
        items = [(f"questions[{i}]", 0, q) for i, q in enumerate(data)]
    else:
        items = [(f"line {n}", n, q) for n, q in zip(lines, data)]
    if not items:
        raise InputError(f"eval file holds no question, nothing to check: {file}")
    return items


def load_eval(path: Path) -> tuple[str, list[tuple[str, int, Any]]]:
    text = read_text(path, "eval")
    file = path.as_posix()
    if path.suffix.lower() in JSONL_SUFFIXES:
        rows = json_lines(text, "eval")
        return file, questions_from([q for _, q in rows], file, [n for n, _ in rows])
    if not text.strip():
        raise InputError(f"eval file is empty, nothing to check: {file}")
    return file, questions_from(parse_json(text, "eval"), file)


# ---------------------------------------------------------------- values

def as_id(value: Any) -> str | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, int):
        return str(value)
    return value if isinstance(value, str) and value else None


def as_ids(value: Any) -> list[str] | None:
    if not isinstance(value, list):
        return None
    ids = [as_id(v) for v in value]
    return None if any(i is None for i in ids) else ids


def as_count(value: Any) -> int | None:
    ok = isinstance(value, int) and not isinstance(value, bool) and value >= 0
    return value if ok else None


CONVERTERS = {"id": as_id, "ids": as_ids, "count": as_count,
              "text": lambda v: v if isinstance(v, str) and v.strip() else None,
              "bool": lambda v: v if isinstance(v, bool) else None}


def convert(kind: str, value: Any) -> tuple[bool, Any]:
    """(valid, value) for one field; a parent may be null."""
    if kind == "parent":
        return (True, None) if value is None else (as_id(value) is not None, as_id(value))
    result = CONVERTERS[kind](value)
    return result is not None, result


def clean_record(section: str, where: str, line: int, raw: Any, file: str) -> tuple[dict | None, list]:
    if not isinstance(raw, dict):
        return None, [finding("GRG-01", "FAIL", file, line, f"{where} is not a JSON object", SHORT.repr(raw))]
    rec: dict[str, Any] = {"_where": where, "_line": line, "_bad": set()}
    found = []
    for name, kind, required in FIELDS[section]:
        if name not in raw:
            if required:
                rec["_bad"].add(name)
                found.append(finding("GRG-01", "FAIL", file, line, f"{where} has no {name!r}"))
            continue
        ok, value = convert(kind, raw[name])
        if ok:
            rec[name] = value
        else:
            rec["_bad"].add(name)
            found.append(finding("GRG-01", "FAIL", file, line, f"{where} {name!r} must be {KIND_WORDS[kind]}",
                                 SHORT.repr(raw[name])))
    return rec, found


def build_graph(export: dict[str, Any]) -> tuple[dict[str, Any], list]:
    """Validate every record (GRG-01) and index the clean ones by id."""
    file = export["file"]
    found = list(export["notes"])
    lists: dict[str, list[dict]] = {}
    by_id: dict[str, dict[str, dict]] = {}
    for section in SECTIONS:
        lists[section], by_id[section] = [], {}
        for where, line, raw in export["raw"][section]:
            rec, problems = clean_record(section, where, line, raw, file)
            found += problems
            if rec is None:
                continue
            lists[section].append(rec)
            rid = rec.get("id")
            if rid is not None and rid in by_id[section]:
                found.append(finding("GRG-01", "FAIL", file, line, f"{where} reuses id {rid!r} of another {section} record"))
            elif rid is not None:
                by_id[section][rid] = rec
    version = None
    if export["version"] is not None:
        where, line, value = export["version"]
        version = as_count(value)
        if version is None:
            found.append(finding("GRG-01", "FAIL", file, line, f"{where} graph_version must be a whole number of 0 or more",
                                 SHORT.repr(value)))
    graph = {"file": file, "lists": lists, "by_id": by_id, "present": export["present"], "version": version}
    return graph, found


# ---------------------------------------------------------------- graph checks

def label(rec: dict) -> str:
    return f"{rec['_where']} {rec['id']}" if "id" in rec else rec["_where"]


def listed(ids: list[str]) -> str:
    more = f" and {len(ids) - MAX_LISTED} more" if len(ids) > MAX_LISTED else ""
    return ", ".join(ids[:MAX_LISTED]) + more


def chunk_problem(graph: dict, chunk_id: str) -> str | None:
    chunk = graph["by_id"]["chunks"].get(chunk_id)
    if chunk is None:
        return "is not in chunks"
    return "is deleted" if chunk.get("deleted") is True else None


def fail(cid: str, graph: dict, rec: dict, message: str, severity: str = "FAIL") -> dict[str, Any]:
    return finding(cid, severity, graph["file"], rec["_line"], message)


def check_provenance(graph: dict) -> list:
    found = []
    for section in ("entities", "relations"):
        for rec in graph["lists"][section]:
            chunks = rec.get("source_chunks")
            if chunks is not None and not chunks:
                found.append(fail("GRG-02", graph, rec, f"{label(rec)} cites no source chunk"))
            for chunk_id in chunks or ():
                problem = chunk_problem(graph, chunk_id)
                if problem:
                    found.append(fail("GRG-02", graph, rec, f"{label(rec)} cites chunk {chunk_id}, which {problem}"))
    return found


def check_dangling(graph: dict) -> list:
    entities = graph["by_id"]["entities"]
    found = []
    for rec in graph["lists"]["relations"]:
        for end in ("source", "target"):
            if end in rec and rec[end] not in entities:
                found.append(fail("GRG-03", graph, rec, f"{label(rec)} {end} {rec[end]} is not an entity"))
    return found


def is_mark(ch: str) -> bool:
    return unicodedata.category(ch).startswith("M")


def normalise(text: str) -> str:
    kept, script = [], ""
    for ch in unicodedata.normalize("NFKD", text):
        if not is_mark(ch):
            script = unicodedata.name(ch, "").split(" ")[0]
        elif script in DROP_MARKS_AFTER:
            continue
        if ch != TATWEEL:
            kept.append(ch)
    folded = unicodedata.normalize("NFKC", "".join(kept)).casefold()
    return " ".join("".join(ch if ch.isalnum() or is_mark(ch) else " " for ch in folded).split())


def undecided(group: list[dict]) -> list[str]:
    """Ids of the group that sit in at least one pair not marked distinct_from."""
    ids = set()
    for i, first in enumerate(group):
        for second in group[i + 1:]:
            marked = second["id"] in first.get("distinct_from", ()) or first["id"] in second.get("distinct_from", ())
            if not marked:
                ids.update((first["id"], second["id"]))
    return [rec["id"] for rec in group if rec["id"] in ids]


def check_duplicates(graph: dict) -> list:
    groups: dict[tuple[str, str], list[dict]] = {}
    for rec in graph["by_id"]["entities"].values():
        if "name" in rec and "type" in rec:
            key = (normalise(rec["type"]), normalise(rec["name"]))
            if key[1]:
                groups.setdefault(key, []).append(rec)
    found = []
    for (kind, name), group in groups.items():
        if len(group) < 2:
            continue
        # ponytail: pairwise test is O(n^2); groups above MAX_PAIR_GROUP are reported whole instead
        ids = [r["id"] for r in group] if len(group) > MAX_PAIR_GROUP else undecided(group)
        if ids:
            names = sorted({r["name"] for r in group if r["id"] in ids})
            message = (f"entities {listed(ids)} share type {kind!r} and normalised name {name!r} "
                       f"({listed([SHORT.repr(n) for n in names])}): likely duplicates")
            found.append(fail("GRG-04", graph, graph["by_id"]["entities"][ids[0]], message, "WARN"))
    return found


def check_membership(graph: dict) -> list:
    entities = graph["by_id"]["entities"]
    seen: dict[tuple[int, str], str] = {}
    found = []
    for com in graph["lists"]["communities"]:
        members = com.get("members")
        if members is not None and not members:
            found.append(fail("GRG-05", graph, com, f"{label(com)} has no member"))
        repeated = [m for m, n in Counter(members or ()).items() if n > 1]
        if repeated:
            found.append(fail("GRG-05", graph, com, f"{label(com)} lists {listed(repeated)} more than once"))
        for member in members or ():
            if member not in entities:
                found.append(fail("GRG-05", graph, com, f"{label(com)} member {member} is not an entity"))
            if "level" not in com or "id" not in com:
                continue
            other = seen.setdefault((com["level"], member), com["id"])
            if other != com["id"]:
                found.append(fail("GRG-05", graph, com,
                                  f"entity {member} is a member of {other} and {com['id']} on level {com['level']}"))
    return found + unclustered(graph)


def unclustered(graph: dict) -> list:
    """Warn once on the entities in no level-0 community: no community summary covers them."""
    roots = [com for com in graph["lists"]["communities"] if com.get("level") == 0]
    clustered = {member for com in roots for member in com.get("members") or ()}
    loose = [eid for eid in graph["by_id"]["entities"] if eid not in clustered]
    if not loose:
        return []
    message = f"{len(loose)} entities are in no level-0 community ({listed(loose)}), so global search cannot see them"
    return [fail("GRG-05", graph, graph["by_id"]["entities"][loose[0]], message, "WARN")]


def parent_problem(graph: dict, com: dict) -> str | None:
    level, parent_id = com["level"], com.get("parent")
    if level == 0:
        return f"is on level 0 but names parent {parent_id}" if parent_id is not None else None
    if parent_id is None:
        return f"is on level {level} but has no parent"
    parent = graph["by_id"]["communities"].get(parent_id)
    if parent is None:
        return f"parent {parent_id} is not a community"
    if "level" in parent and parent["level"] != level - 1:
        return f"is on level {level} but its parent {parent_id} is on level {parent['level']}"
    parent_members = set(parent.get("members") or ())
    outside = [m for m in com.get("members") or () if m not in parent_members]
    if outside and "members" in parent:
        return f"members {listed(outside)} are not members of its parent {parent_id}"
    return None


def check_hierarchy(graph: dict) -> list:
    found = []
    for com in graph["lists"]["communities"]:
        if "level" not in com or "parent" in com["_bad"]:
            continue
        problem = parent_problem(graph, com)
        if problem:
            found.append(fail("GRG-06", graph, com, f"{label(com)} {problem}"))
    return found


def evidence(graph: dict, members: set[str], links: dict[str, list[dict]]) -> set[str]:
    """Chunks cited by member entities and by relations whose two ends are members."""
    chunks: set[str] = set()
    for member in members:
        entity = graph["by_id"]["entities"].get(member)
        chunks.update(entity.get("source_chunks") or () if entity else ())
        for rel in links.get(member, ()):
            if rel.get("source") in members and rel.get("target") in members:
                chunks.update(rel.get("source_chunks") or ())
    return chunks


def summary_problems(graph: dict, summary: dict, com: dict, links: dict) -> list[str]:
    members = set(com.get("members") or ())
    problems = []
    if summary.get("entities") == []:
        problems.append("names no entity")
    outside = [e for e in summary.get("entities") or () if e not in members]
    if outside:
        problems.append(f"names {listed(outside)}, not members of community {com['id']}")
    if summary.get("source_chunks") == []:
        problems.append("cites no source chunk")
    proof = evidence(graph, members, links)
    for chunk_id in summary.get("source_chunks") or ():
        problem = chunk_problem(graph, chunk_id)
        if problem is None and chunk_id not in proof:
            problem = f"is not evidence of community {com['id']}"
        if problem:
            problems.append(f"cites chunk {chunk_id}, which {problem}")
    return problems


def check_summaries(graph: dict) -> list:
    links: dict[str, list[dict]] = {}
    for rel in graph["lists"]["relations"]:
        for end in {rel.get("source"), rel.get("target")} - {None}:
            links.setdefault(end, []).append(rel)
    found, summarised = [], set()
    for summary in graph["lists"]["summaries"]:
        if "community" not in summary:
            continue
        com = graph["by_id"]["communities"].get(summary["community"])
        if com is None:
            found.append(fail("GRG-07", graph, summary,
                              f"{label(summary)} is for community {summary['community']}, which is not a community"))
            continue
        summarised.add(com["id"])
        for problem in summary_problems(graph, summary, com, links):
            found.append(fail("GRG-07", graph, summary, f"{label(summary)} {problem}"))
    for cid, com in graph["by_id"]["communities"].items():
        if cid not in summarised:
            found.append(fail("GRG-07", graph, com, f"{label(com)} has no summary, so global search cannot use it", "WARN"))
    return found


def is_versioned(graph: dict) -> bool:
    if graph["version"] is not None:
        return True
    return any("updated_at" in r or "built_at" in r for s in SECTIONS for r in graph["lists"][s])


def newer_than(graph: dict, summary: dict, com: dict) -> list[str]:
    built = summary["built_at"]
    newer = [f"community {com['id']} (updated_at {com['updated_at']})"] if com.get("updated_at", -1) > built else []
    for member in com.get("members") or ():
        entity = graph["by_id"]["entities"].get(member)
        if entity is not None and entity.get("updated_at", -1) > built:
            newer.append(f"entity {member} (updated_at {entity['updated_at']})")
    return newer


def check_staleness(graph: dict) -> list:
    version, found = graph["version"], []
    for section in SECTIONS[:4]:
        for rec in graph["lists"][section]:
            if version is not None and rec.get("updated_at", -1) > version:
                found.append(fail("GRG-08", graph, rec,
                                  f"{label(rec)} updated_at {rec['updated_at']} is above graph_version {version}"))
    for summary in graph["lists"]["summaries"]:
        if "built_at" not in summary:
            if "built_at" not in summary["_bad"]:
                found.append(fail("GRG-08", graph, summary, f"{label(summary)} has no built_at, so its age is unknown", "WARN"))
            continue
        if version is not None and summary["built_at"] > version:
            found.append(fail("GRG-08", graph, summary,
                              f"{label(summary)} built_at {summary['built_at']} is above graph_version {version}"))
        com = graph["by_id"]["communities"].get(summary.get("community"))
        newer = newer_than(graph, summary, com) if com is not None else []
        if newer:
            found.append(fail("GRG-08", graph, summary,
                              f"{label(summary)} built at version {summary['built_at']} is stale: older than {listed(newer)}"))
    return found


# ---------------------------------------------------------------- eval checks

def question_problems(where: str, raw: Any, seen: set[str]) -> tuple[str | None, list[str]]:
    """Return the question's id (or None) and its GRG-09 problems."""
    if not isinstance(raw, dict):
        return None, [f"{where} is not a JSON object"]
    problems = []
    qid = as_id(raw.get("id"))
    if qid is None:
        problems.append(f"{where} has no valid id")
    elif qid in seen:
        problems.append(f"{where} reuses question id {qid}")
    text = raw.get("question")
    if not (isinstance(text, str) and text.strip()):
        problems.append(f"{where} has no question text")
    if raw.get("scope") not in SCOPES:
        problems.append(f"{where} scope {raw.get('scope')!r} is not 'local' or 'global'")
    if "answers" in raw and not isinstance(raw["answers"], dict):
        problems.append(f"{where} answers must be an object from system name to answer")
    return qid, problems


def answer_problems(graph: dict, answer: Any) -> list[str]:
    if not isinstance(answer, dict):
        return ["is not a JSON object"]
    problems = [] if isinstance(answer.get("text"), str) and answer["text"].strip() else ["has no text"]
    cited = {}
    for field in ("cited_chunks", "cited_summaries"):
        cited[field] = as_ids(answer.get(field, []))
        if cited[field] is None:
            problems.append(f"{field} must be a list of ids")
    if not (cited["cited_chunks"] or cited["cited_summaries"]):
        problems.append("cites no chunk or summary")
    for chunk_id in cited["cited_chunks"] or ():
        problem = chunk_problem(graph, chunk_id)
        if problem:
            problems.append(f"cites chunk {chunk_id}, which {problem}")
    for summary_id in cited["cited_summaries"] or ():
        if summary_id not in graph["by_id"]["summaries"]:
            problems.append(f"cites summary {summary_id}, which is not in summaries")
    return problems


def check_eval(graph: dict, eval_file: str, questions: list) -> tuple[list, list[str]]:
    found, seen, scopes, answered = [], set(), set(), []
    for where, line, raw in questions:
        qid, problems = question_problems(where, raw, seen)
        found += [finding("GRG-09", "FAIL", eval_file, line, p) for p in problems]
        if qid is None:
            continue
        seen.add(qid)
        if raw.get("scope") in SCOPES:
            scopes.add(raw["scope"])
        answers = raw.get("answers") if isinstance(raw.get("answers"), dict) else {}
        answered.append((qid, line, answers))
        for system, answer in answers.items():
            found += [finding("GRG-10", "FAIL", eval_file, line, f"question {qid} answer from {system} {p}")
                      for p in answer_problems(graph, answer)]
    for scope in SCOPES:
        if scope not in scopes:
            found.append(finding("GRG-09", "FAIL", eval_file, 0, f"the eval set has no {scope} question"))
    systems = sorted({s for _, _, answers in answered for s in answers})
    if not systems:
        return found, ["GRG-10", "GRG-11"]
    if len(systems) < 2:
        found.append(finding("GRG-11", "WARN", eval_file, 0,
                             f"only {systems[0]} answers: no plain vector RAG arm on the same questions"))
    for qid, line, answers in answered:
        missing = [s for s in systems if s not in answers]
        if missing:
            found.append(finding("GRG-11", "FAIL", eval_file, line, f"question {qid} has no answer from {listed(missing)}"))
    return found, []


# ---------------------------------------------------------------- run

def run_checks(export: dict, evaluation: tuple[str, list] | None) -> tuple[list, list[str]]:
    graph, found = build_graph(export)
    present = graph["present"]
    skipped = []
    steps = (("GRG-02", check_provenance, True), ("GRG-03", check_dangling, "relations" in present),
             ("GRG-04", check_duplicates, True), ("GRG-05", check_membership, "communities" in present),
             ("GRG-06", check_hierarchy, "communities" in present), ("GRG-07", check_summaries, "summaries" in present),
             ("GRG-08", check_staleness, is_versioned(graph)))
    for cid, check, runs in steps:
        if runs:
            found += check(graph)
        else:
            skipped.append(cid)
    if evaluation is None:
        skipped += ["GRG-09", "GRG-10", "GRG-11"]
    else:
        eval_found, eval_skipped = check_eval(graph, *evaluation)
        found += eval_found
        skipped += eval_skipped
    return found, skipped


def print_report(found: list, skipped: list[str], export: dict, eval_file: str | None, args: argparse.Namespace) -> int:
    warnings = sum(1 for f in found if f["severity"] == "WARN")
    failed = sum(1 for f in found if f["severity"] == "FAIL") + (warnings if args.strict else 0)
    if args.json:
        counts = {s: len(export["raw"][s]) for s in SECTIONS}
        print(json.dumps({"export": export["file"], "eval": eval_file, "counts": counts, "failed": failed,
                          "warnings": warnings, "not_checked": skipped, "findings": found},
                         indent=2, ensure_ascii=False))
        return EXIT_FAIL if failed else EXIT_OK
    for f in found:
        where = f"{f['file']}:{f['line']}" if f["line"] else f["file"]
        print(shown(f"{f['severity']}  {f['id']}  {where}  {f['message']}"))
    if failed:
        return EXIT_FAIL
    tail = f"; not checked: {', '.join(skipped)}" if skipped else ""
    print(shown(f"graph-rag-check OK - {export['file']} (GRG-01..GRG-11: no failing check, {warnings} warnings{tail})"))
    return EXIT_OK


# ---------------------------------------------------------------- self-test

def self_test_case(cases: Any, change: Any) -> set[str]:
    graph, questions = cases.good_export(), cases.good_eval()
    if change is not None:
        change(graph, questions)
    export = export_from_object(graph, "<self-test>")
    found, _ = run_checks(export, ("<self-test eval>", questions_from(questions, "<self-test eval>")))
    return {f["id"] for f in found}


def run_self_test() -> int:
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    try:
        import graph_rag_selftest as cases
    except ModuleNotFoundError as exc:
        if exc.name != "graph_rag_selftest":
            raise
        sys.stderr.write("error: graph_rag_selftest.py is missing; it must sit beside this script\n")
        return EXIT_ERROR
    clean = self_test_case(cases, None)
    if clean:
        sys.stderr.write(f"self-test failed: the clean export was reported under {sorted(clean)}\n")
        return EXIT_FAIL
    for cid, change in cases.FAULTS:
        reported = self_test_case(cases, change)
        if cid not in reported:
            sys.stderr.write(f"self-test failed: the planted {cid} fault was not reported (got {sorted(reported)})\n")
            return EXIT_FAIL
    total = len(cases.FAULTS) + 1
    print(f"graph-rag-check self-test OK ({total}/{total} cases: the clean export passed and "
          f"{len(cases.FAULTS)} planted faults were caught)")
    return EXIT_OK


# ---------------------------------------------------------------- command line

class OneLineParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:  # one line instead of usage plus error
        sys.stderr.write(f"error: {shown(shortened(message))} (see --help)\n")
        raise SystemExit(EXIT_ERROR)


def build_parser() -> argparse.ArgumentParser:
    parser = OneLineParser(prog="graph-rag-check.py",
                           description="Check a GraphRAG graph export and its eval file (GRG-01..GRG-11). "
                                       "Format: the skill's references/export-format.md.")
    parser.add_argument("export", nargs="?", help="graph export, .json or .jsonl")
    parser.add_argument("--eval", metavar="FILE", help="eval questions and answers, .json or .jsonl")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    parser.add_argument("--strict", action="store_true", help="treat warnings as failures")
    parser.add_argument("--self-test", action="store_true", help="run the built-in planted-fault test")
    return parser


def utf8_console() -> None:
    """A cp1252 Windows console cannot print Arabic or CJK names."""
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="backslashreplace")


def main(argv: list[str] | None = None) -> int:
    utf8_console()
    try:
        args = build_parser().parse_args(argv)
    except SystemExit as exc:
        return EXIT_OK if exc.code == 0 else EXIT_ERROR
    if args.self_test:
        return run_self_test()
    if not args.export:
        sys.stderr.write("error: give a graph export file, or --self-test (see --help)\n")
        return EXIT_ERROR
    try:
        export = load_export(Path(args.export))
        evaluation = load_eval(Path(args.eval)) if args.eval else None
    except InputError as exc:
        sys.stderr.write(f"error: {shown(shortened(str(exc)))}\n")
        return EXIT_ERROR
    found, skipped = run_checks(export, evaluation)
    return print_report(found, skipped, export, evaluation[0] if evaluation else None, args)


if __name__ == "__main__":
    try:
        _code = main()
    except Exception as _exc:  # fail closed: one clean line, never a traceback
        sys.stderr.write(f"error: internal error: {type(_exc).__name__}: {_exc}\n")
        _code = EXIT_ERROR
    raise SystemExit(_code)
