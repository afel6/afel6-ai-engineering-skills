#!/usr/bin/env python3
"""Executable standard for the terse-agent-chat skill.

Validates a terse-agent-chat session record (JSON) against rules TAC-01..TAC-06:

    TAC-01  Working-mode turns use short structured bullets, contain no
            banned filler/greetings, and avoid verbose prose paragraphs.
            Verbatim blocks are not judged as bullets, filler or prose:
            the lines inside a fenced code block (``` or ~~~, for a diff,
            a command or an error) and a Python traceback (from
            "Traceback (most recent call last):" to its first unindented
            line). A stack trace in any other format is recognised only
            inside a fence. A fence that is never closed is a finding.
            The filler list is closed: filler that is not on it passes.
    TAC-02  Preservation: every required decision, blocker, and approval
            number declared in required_items survives verbatim in the
            working-mode turns.
    TAC-03  Exact numbers: every verified number appears with its exact
            value (no silent rounding into a different claim, no invented
            totals).
    TAC-04  Record immutability: working-turn IDs are strictly monotonic
            and every recorded working turn is preserved (and referenced
            when mode == "end").
    TAC-05  Opt-in end-mode explainer artifact: in every mode, a record
            that carries an explainer (end_artifact_text or
            end_artifact_path) must have deliverable_requested true. When
            mode == "end", deliverable_requested must be true (ordinary
            tasks end with result + blocker only), and the artifact must
            include a fenced
            diagram (mermaid/ascii/text), a plain-language walkthrough, and
            specialist detail (architecture, models/tools, data, exact
            numbers).
    TAC-06  Measured before/after accounting: when before_after is present,
            reported line and word counts match recomputation from the raw
            before_text and after_text.

Usage:
    python3 terse-chat-check.py <record.json> [--json] [--strict]
    python3 terse-chat-check.py --measure <before.txt> <after.txt> [--json]
    python3 terse-chat-check.py --self-test

Exit codes:
    0  All checks passed.
    1  At least one check failed.
    2  Invalid usage, unreadable path, a file that is not UTF-8 (a UTF-8
       byte-order mark on the record is accepted), malformed JSON, or an
       unexpected internal error (fail closed, one clean line on stderr,
       never a traceback).

Standard library only. Windows-safe: resolves paths relative to the record
file (never os.getcwd()) and reports all paths with forward slashes (/).
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

EXIT_OK = 0
EXIT_FAIL = 1
EXIT_ERROR = 2

# The three fillers that end in "!" have no \b after them: a word
# boundary there needs a letter or digit to follow, so "Sure!" at the
# end of a line or before a space never matched.
BANNED_FILLER_RE = re.compile(
    r"\b(?:"
    r"(?:sure|certainly|of course)!|"
    r"(?:hello|hi there|hey there|"
    r"happy to help|glad to help|great question|let me know if|"
    r"in summary|to summarize|to summarise|as requested|"
    r"i have completed|i'll now|i will now"
    r")\b)",
    re.IGNORECASE,
)

FENCE_OPEN_RE = re.compile(r"(`{3,}|~{3,})")
PY_TRACEBACK_HEAD = "Traceback (most recent call last):"
PY_TRACEBACK_LINKS = (
    "During handling of the above exception, another exception occurred:",
    "The above exception was the direct cause of the following exception:",
)

DIAGRAM_FENCE_RE = re.compile(r"```(?:mermaid|ascii|text)\s*\n[\s\S]+?```", re.IGNORECASE)
SENTENCE_SPLIT_RE = re.compile(r"[.!?]+(?:\s+|$)")


def to_posix(p: str | os.PathLike[str]) -> str:
    return str(p).replace("\\", "/")


def count_lines_and_words(text: str) -> dict[str, int]:
    """Count non-empty lines, total lines, words, and UTF-8 bytes."""
    if not text:
        return {"lines": 0, "non_empty_lines": 0, "words": 0, "bytes": 0}
    raw_lines = text.splitlines()
    non_empty = sum(1 for ln in raw_lines if ln.strip())
    words = len(re.findall(r"\S+", text))
    return {
        "lines": len(raw_lines),
        "non_empty_lines": non_empty,
        "words": words,
        "bytes": len(text.encode("utf-8")),
    }


def prose_lines(text: str) -> tuple[list[str], bool]:
    """Return (lines to judge as chat, unclosed_fence) for one working turn.

    Verbatim blocks are left out, because the skill requires diffs,
    commands, exact error text and stack traces to be kept as they are:
    - a fenced code block: from a line that starts with ``` or ~~~ to
      the next line that holds only a fence of the same character, at
      least as long. A line that starts with backticks and holds more
      backticks after them is an inline code span, not a fence;
    - a Python traceback outside a fence: the lines after a line that
      ends with "Traceback (most recent call last):" — the indented
      frame lines and the first unindented line (the exception) — and
      the two lines Python prints between chained tracebacks. A bullet
      that ends with the header is still judged as a bullet. With no
      indented frame line, the next line is judged as chat.
    A stack trace in any other format, and an exception message that
    runs over several unindented lines, must be put in a fence.
    unclosed_fence is True when a fence is opened and never closed; the
    lines after it are still left out.
    """
    judged: list[str] = []
    fence = ""  # the opening fence run while inside a fenced block
    in_traceback = False
    frames_seen = False
    for ln in text.splitlines():
        stripped = ln.strip()
        if not stripped:
            continue
        if fence:
            if stripped[0] == fence[0] and len(stripped) >= len(fence) and set(stripped) == {fence[0]}:
                fence = ""
            continue
        if in_traceback:
            if ln[:1] in (" ", "\t"):
                frames_seen = True
                continue
            in_traceback = False
            if frames_seen:
                continue  # the exception line that ends the traceback
        opened = FENCE_OPEN_RE.match(stripped)
        if opened and not (opened.group(1)[0] == "`" and "`" in stripped[opened.end():]):
            fence = opened.group(1)
            continue
        if stripped.endswith(PY_TRACEBACK_HEAD):
            in_traceback, frames_seen = True, False
            if stripped != PY_TRACEBACK_HEAD and not ln[:1] in (" ", "\t"):
                judged.append(ln)
            continue
        if stripped in PY_TRACEBACK_LINKS:
            continue
        judged.append(ln)
    return judged, bool(fence)


def _fail_item(cid: str, path_label: str, line: int, message: str, severity: str = "FAIL") -> dict[str, Any]:
    return {
        "id": cid,
        "severity": severity,
        "file": to_posix(path_label),
        "line": line,
        "message": message,
    }


def _load_artifact_text(record: dict[str, Any], base_dir: Path) -> tuple[str | None, str]:
    """Return (artifact_text, label_path). Resolves relative paths against base_dir."""
    if isinstance(record.get("end_artifact_text"), str):
        return record["end_artifact_text"], "end_artifact_text"
    art_path = record.get("end_artifact_path")
    if isinstance(art_path, str) and art_path.strip():
        norm = art_path.replace("\\", "/")
        candidate = Path(norm)
        if not candidate.is_absolute():
            candidate = (base_dir / candidate).resolve()
        if not candidate.is_file():
            return None, to_posix(art_path)
        return candidate.read_text(encoding="utf-8", errors="replace"), to_posix(art_path)
    return None, "end_artifact"


def check_record(record: dict[str, Any], record_path: str, base_dir: Path) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    rel_file = to_posix(record_path)

    working_turns = record.get("working_turns")
    if not isinstance(working_turns, list) or len(working_turns) == 0:
        findings.append(_fail_item("TAC-01", rel_file, 1, "working_turns must be a non-empty list"))
        return findings

    all_working_text_parts: list[str] = []
    seen_ids: list[str] = []

    # TAC-01 & TAC-04: working-mode format, no filler, monotonic turn IDs
    prev_num = 0
    for idx, turn in enumerate(working_turns, start=1):
        if not isinstance(turn, dict):
            findings.append(_fail_item("TAC-01", rel_file, idx, f"working_turns[{idx - 1}] must be an object"))
            continue
        tid = turn.get("id")
        text = turn.get("text")
        if not isinstance(tid, str) or not tid.strip():
            findings.append(_fail_item("TAC-04", rel_file, idx, f"working_turns[{idx - 1}] missing non-empty id"))
        else:
            seen_ids.append(tid.strip())
            m = re.fullmatch(r"T(\d+)", tid.strip())
            if m:
                n = int(m.group(1))
                if n <= prev_num:
                    findings.append(
                        _fail_item("TAC-04", rel_file, idx, f"working turn id {tid!r} is not strictly increasing")
                    )
                prev_num = n
        if not isinstance(text, str) or not text.strip():
            findings.append(_fail_item("TAC-01", rel_file, idx, f"working turn {tid!r} has empty text"))
            continue

        all_working_text_parts.append(text)
        lines, unclosed_fence = prose_lines(text)
        if unclosed_fence:
            findings.append(
                _fail_item("TAC-01", rel_file, idx, f"working turn {tid!r} opens a code fence that is never closed")
            )
        for ln in lines:
            stripped = ln.strip()
            if not stripped.startswith("- "):
                findings.append(
                    _fail_item(
                        "TAC-01",
                        rel_file,
                        idx,
                        f"working turn {tid!r} contains non-bullet line: {stripped[:60]!r}",
                    )
                )
            filler = BANNED_FILLER_RE.search(stripped)
            if filler:
                findings.append(
                    _fail_item(
                        "TAC-01",
                        rel_file,
                        idx,
                        f"working turn {tid!r} contains conversational filler {filler.group(0)!r}",
                    )
                )
            sentences = [s for s in SENTENCE_SPLIT_RE.split(stripped) if s.strip()]
            if len(sentences) > 3:
                findings.append(
                    _fail_item(
                        "TAC-01",
                        rel_file,
                        idx,
                        f"working turn {tid!r} has a prose paragraph ({len(sentences)} sentences on one line)",
                    )
                )

    combined_working = "\n".join(all_working_text_parts)

    # TAC-02: preservation of required decisions, blockers, and numbers
    required = record.get("required_items")
    if not isinstance(required, dict):
        findings.append(_fail_item("TAC-02", rel_file, 1, "required_items object is required"))
    else:
        for bucket in ("decisions", "blockers", "numbers"):
            items = required.get(bucket)
            if not isinstance(items, list):
                findings.append(_fail_item("TAC-02", rel_file, 1, f"required_items.{bucket} must be a list"))
                continue
            for item in items:
                s = str(item)
                if s not in combined_working:
                    findings.append(
                        _fail_item(
                            "TAC-02",
                            rel_file,
                            1,
                            f"dropped required {bucket[:-1]} from working log: {s!r}",
                        )
                    )

    # TAC-03: exact verified numbers (no silent rounding)
    verified_numbers = record.get("verified_numbers", [])
    if not isinstance(verified_numbers, list):
        findings.append(_fail_item("TAC-03", rel_file, 1, "verified_numbers must be a list"))
    else:
        for i, entry in enumerate(verified_numbers, start=1):
            if not isinstance(entry, dict) or "exact" not in entry:
                findings.append(_fail_item("TAC-03", rel_file, i, "verified_numbers entry must declare 'exact'"))
                continue
            exact = str(entry["exact"])
            if exact not in combined_working:
                findings.append(
                    _fail_item(
                        "TAC-03",
                        rel_file,
                        i,
                        f"exact verified number {exact!r} missing from working turns (possible rounding or omission)",
                    )
                )
            forbidden = entry.get("forbidden_rounded", [])
            if isinstance(forbidden, list):
                for bad in forbidden:
                    bad_s = str(bad)
                    if bad_s and re.search(r"(?<![\d.])" + re.escape(bad_s) + r"(?![\d.])", combined_working):
                        findings.append(
                            _fail_item(
                                "TAC-03",
                                rel_file,
                                i,
                                f"rounded value {bad_s!r} found instead of exact {exact!r}",
                            )
                        )

    # TAC-04: record immutability (expected_turn_ids if provided)
    expected_ids = record.get("expected_turn_ids")
    if expected_ids is not None:
        if not isinstance(expected_ids, list):
            findings.append(_fail_item("TAC-04", rel_file, 1, "expected_turn_ids must be a list"))
        else:
            bad_ids = [t for t in expected_ids if not isinstance(t, str)]
            if bad_ids:
                findings.append(
                    _fail_item(
                        "TAC-04",
                        rel_file,
                        1,
                        f"expected_turn_ids must hold turn id strings; found {json.dumps(bad_ids[0])[:40]}",
                    )
                )
            missing_turns = [t for t in expected_ids if isinstance(t, str) and t not in seen_ids]
            if missing_turns:
                findings.append(
                    _fail_item(
                        "TAC-04",
                        rel_file,
                        1,
                        f"working-mode record was truncated; missing turn(s): {', '.join(missing_turns)}",
                    )
                )

    # TAC-05: end-mode explainer artifact
    mode = str(record.get("mode", "working")).lower()
    has_explainer = any(record.get(key) not in (None, "") for key in ("end_artifact_text", "end_artifact_path"))
    if mode not in ("working", "end"):
        findings.append(_fail_item("TAC-05", rel_file, 1, f"unknown mode {mode!r} (expected 'working' or 'end')"))
    # The opt-in rule holds in every mode: an explainer in a record whose
    # mode is "working", missing or unknown is still an explainer.
    if (mode == "end" or has_explainer) and record.get("deliverable_requested") is not True:
        if mode == "end":
            opt_in_message = "end-mode explainer is opt-in and requires deliverable_requested: true (ordinary tasks end with result + blocker only)"
        else:
            opt_in_message = f"record carries an explainer artifact in mode {mode!r}; the explainer is opt-in and requires deliverable_requested: true (ordinary tasks end with result + blocker only)"
        findings.append(_fail_item("TAC-05", rel_file, 1, opt_in_message))
    if mode == "end":
        art_text, art_label = _load_artifact_text(record, base_dir)
        if not art_text:
            findings.append(_fail_item("TAC-05", art_label, 0, "end mode requires a readable end-mode explainer artifact"))
        else:
            if not DIAGRAM_FENCE_RE.search(art_text):
                findings.append(
                    _fail_item("TAC-05", art_label, 1, "end-mode artifact lacks a fenced diagram (```mermaid/ascii/text)")
                )
            lower = art_text.lower()
            required_topics = [
                ("walkthrough", ("walkthrough", "plain-language", "plain language")),
                ("architecture", ("architecture",)),
                ("models/tools", ("model", "tool")),
                ("data", ("data",)),
                ("numbers", ("number", "verified")),
            ]
            for label, keywords in required_topics:
                if not any(kw in lower for kw in keywords):
                    findings.append(
                        _fail_item("TAC-05", art_label, 1, f"end-mode artifact missing required section/topic: {label}")
                    )
            for entry in (verified_numbers if isinstance(verified_numbers, list) else []):
                if isinstance(entry, dict) and "exact" in entry:
                    exact = str(entry["exact"])
                    if exact not in art_text:
                        findings.append(
                            _fail_item(
                                "TAC-03",
                                art_label,
                                1,
                                f"exact verified number {exact!r} missing from end-mode artifact",
                            )
                        )
            for tid in seen_ids:
                if tid not in art_text:
                    findings.append(
                        _fail_item(
                            "TAC-04",
                            art_label,
                            1,
                            f"end-mode artifact does not preserve reference to working turn {tid!r}",
                        )
                    )

    # TAC-06: measured before/after accounting
    ba = record.get("before_after")
    if ba is not None:
        if not isinstance(ba, dict):
            findings.append(_fail_item("TAC-06", rel_file, 1, "before_after must be an object"))
        else:
            b_text = ba.get("before_text")
            a_text = ba.get("after_text")
            if not isinstance(b_text, str) or not isinstance(a_text, str):
                findings.append(_fail_item("TAC-06", rel_file, 1, "before_after requires before_text and after_text strings"))
            else:
                b_actual = count_lines_and_words(b_text)
                a_actual = count_lines_and_words(a_text)
                for prefix, actual in (("before", b_actual), ("after", a_actual)):
                    rep_lines = ba.get(f"{prefix}_lines")
                    rep_words = ba.get(f"{prefix}_words")
                    if rep_lines is not None and rep_lines != actual["lines"]:
                        findings.append(
                            _fail_item(
                                "TAC-06",
                                rel_file,
                                1,
                                f"reported {prefix}_lines ({rep_lines}) != measured ({actual['lines']})",
                            )
                        )
                    if rep_words is not None and rep_words != actual["words"]:
                        findings.append(
                            _fail_item(
                                "TAC-06",
                                rel_file,
                                1,
                                f"reported {prefix}_words ({rep_words}) != measured ({actual['words']})",
                            )
                        )

    return findings


def run_self_test() -> int:
    good = {
        "mode": "end",
        "deliverable_requested": True,
        "expected_turn_ids": ["T1", "T2"],
        "working_turns": [
            {
                "id": "T1",
                "text": "- decision: use stdlib-only validator\n- number: 40/40 rows passed (0.142 s)\n- path: scripts/validate.py",
            },
            {
                "id": "T2",
                "text": "- blocker: Windows backslash broke key; normalised to /\n- next: emit end-mode explainer",
            },
        ],
        "required_items": {
            "decisions": ["use stdlib-only validator"],
            "blockers": ["Windows backslash broke key"],
            "numbers": ["40/40", "0.142 s"],
        },
        "verified_numbers": [{"exact": "0.142 s", "forbidden_rounded": ["0.1 s", "0.14 s"]}],
        "end_artifact_text": (
            "# Demo\n\n```mermaid\nflowchart LR\nA --> B\n```\n\n"
            "## Plain-Language Walkthrough\nValidates data.\n\n"
            "## Specialist Detail\nArchitecture: stdlib tool, no ML model, 40 rows data, exact verified number 0.142 s.\n"
            "Compiled from T1 and T2.\n"
        ),
        "before_after": {
            "before_text": "Hello! I have completed the task.\nHere is a long summary.\n",
            "after_text": "- decision: use stdlib-only validator\n",
            "before_lines": 2,
            "before_words": 11,
            "after_lines": 1,
            "after_words": 5,
        },
    }
    findings = check_record(good, "<self-test>", Path("."))
    if findings:
        sys.stderr.write(f"self-test failed: {findings[0]['id']} {findings[0]['message']}\n")
        return EXIT_FAIL
    print("terse-chat-check self-test OK (TAC-01..TAC-06 verified)")
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    # A Windows console (cp1252) cannot print a path with Arabic letters.
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(encoding="utf-8", errors="backslashreplace")
            except (OSError, ValueError):
                pass
    parser = argparse.ArgumentParser(description="Validate terse-agent-chat records (TAC-01..TAC-06).")
    parser.add_argument("record", nargs="?", help="Path to JSON session record.")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON output.")
    parser.add_argument("--strict", action="store_true", help="Treat warnings as failures.")
    parser.add_argument("--self-test", action="store_true", help="Run built-in self-test.")
    parser.add_argument("--measure", nargs=2, metavar=("BEFORE", "AFTER"), help="Measure lines and words of two transcript files.")

    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return EXIT_OK if exc.code == 0 else EXIT_ERROR

    if args.self_test:
        return run_self_test()

    if args.measure:
        b_path = Path(args.measure[0]).resolve()
        a_path = Path(args.measure[1]).resolve()
        for p in (b_path, a_path):
            if not p.is_file():
                sys.stderr.write(f"error: file not found: {to_posix(p)}\n")
                return EXIT_ERROR
        try:
            b_counts = count_lines_and_words(b_path.read_text(encoding="utf-8"))
            a_counts = count_lines_and_words(a_path.read_text(encoding="utf-8"))
        except OSError as exc:
            sys.stderr.write(f"error: cannot read transcript: {exc}\n")
            return EXIT_ERROR
        except UnicodeDecodeError as exc:
            sys.stderr.write(f"error: transcript is not UTF-8 text (save it as UTF-8): {exc}\n")
            return EXIT_ERROR
        payload = {
            "before": {"file": to_posix(b_path), **b_counts},
            "after": {"file": to_posix(a_path), **a_counts},
            "delta": {
                "lines": a_counts["lines"] - b_counts["lines"],
                "words": a_counts["words"] - b_counts["words"],
                "bytes": a_counts["bytes"] - b_counts["bytes"],
            },
        }
        if args.json:
            print(json.dumps(payload, indent=2))
        else:
            print(
                f"before: {b_counts['lines']} lines, {b_counts['words']} words | "
                f"after: {a_counts['lines']} lines, {a_counts['words']} words"
            )
        return EXIT_OK

    if not args.record:
        sys.stderr.write("error: provide a record JSON path, --measure <before> <after>, or --self-test\n")
        return EXIT_ERROR

    rec_path = Path(args.record).resolve()
    if not rec_path.is_file():
        sys.stderr.write(f"error: record file not found: {to_posix(rec_path)}\n")
        return EXIT_ERROR

    try:
        raw = rec_path.read_text(encoding="utf-8-sig")
        data = json.loads(raw)
    except UnicodeDecodeError as exc:
        sys.stderr.write(f"error: record is not UTF-8 text, save it as UTF-8 ({to_posix(rec_path)}): {exc}\n")
        return EXIT_ERROR
    except RecursionError:
        sys.stderr.write(f"error: invalid record JSON ({to_posix(rec_path)}): nested too deeply to read\n")
        return EXIT_ERROR
    except (OSError, json.JSONDecodeError) as exc:
        sys.stderr.write(f"error: invalid record JSON ({to_posix(rec_path)}): {exc}\n")
        return EXIT_ERROR

    if not isinstance(data, dict):
        sys.stderr.write(f"error: record root must be a JSON object: {to_posix(rec_path)}\n")
        return EXIT_ERROR

    findings = check_record(data, to_posix(rec_path), rec_path.parent)
    failed = [f for f in findings if f["severity"] == "FAIL" or args.strict]

    if args.json:
        print(
            json.dumps(
                {
                    "record": to_posix(rec_path),
                    "failed": len(failed),
                    "findings": findings,
                },
                indent=2,
            )
        )
        return EXIT_FAIL if failed else EXIT_OK

    if not failed:
        print(f"terse-chat-check OK — {to_posix(rec_path)} (TAC-01..TAC-06 passed)")
        return EXIT_OK

    for f in findings:
        print(f"{f['severity']}  {f['id']}  {f['file']}:{f['line']}  {f['message']}")
    return EXIT_FAIL


if __name__ == "__main__":
    try:
        _code = main()
    except Exception as _exc:  # fail closed: one clean line, never a traceback
        sys.stderr.write(f"error: internal error: {type(_exc).__name__}: {_exc}\n")
        _code = EXIT_ERROR
    raise SystemExit(_code)
