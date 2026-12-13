#!/usr/bin/env python3
"""Executable standard for the terse-agent-chat skill.

Validates a terse-agent-chat session record (JSON) against rules
TAC-01..TAC-09. The record format, field by field, is in the skill's
references/record-format.md; the short form:

    TAC-01  Working-turn chat form. Every judged line is a bullet ("- "
            or "* "). A bullet that is not nested under another starts
            with one of the labels (decision, number, path, blocker, next,
            result, error, and the handoff fields Files Modified,
            Decisions, Next Step, Blockers). No preamble, recap, narration
            or pleasantry from the closed lists below. At most
            MAX_BULLET_WORDS words and three sentences per bullet. A code
            fence that is never closed is a finding.
            Verbatim text is not judged: a fenced block (``` or ~~~), an
            unfenced unified diff (read by its hunk headers), a Python
            traceback, a stack trace whose frames start with "at " (the
            line above the first frame and "Caused by:" lines with it),
            and, inside a bullet, inline code, quoted text and tokens that
            hold a slash. Any other stack-trace format must be fenced.
            The filler lists are closed: filler that is not on them passes.
    TAC-02  Preservation: every item in required_items (decisions,
            blockers, numbers, and the optional errors, paths, tests)
            appears verbatim in the working turns.
    TAC-03  Exact numbers: every verified number appears with its exact
            value; no value from forbidden_rounded appears; an exact value
            with a unit does not also appear rounded to fewer decimals
            with the same unit (its whole number with the unit, or fewer
            decimals of a value with no unit, is a WARN); no number follows an approximation word
            (~, about, approx, roughly, around, nearly, almost, close to,
            just under/over) or a hedge after it (or so, -ish, give or
            take); a
            percentage on a line that claims a saving or a gain names its
            source type (independent, self-eval, vendor, provider) or how
            it was measured (measured, local run, test run, inline code or
            a path on the same line).
    TAC-04  Append-only record: turn ids are T<number>, strictly
            increasing with no gap; every id in expected_turn_ids is
            present; every turn in previous_turns is still present with
            the same text; an explainer names every working turn.
    TAC-05  Opt-in explainer: a record that carries an explainer
            (end_artifact_text or end_artifact_path), or whose mode is
            "end", needs deliverable_requested true. Only one explainer.
            The explainer holds a fenced diagram (mermaid, ascii or text),
            a walkthrough section, and sections for architecture, models
            and tools (with a pinned version), data and exact numbers.
    TAC-06  Measured before/after: when before_after is present, the four
            reported counts are whole numbers and match recomputation from
            before_text and after_text. An "after" that is not shorter is
            a warning.
    TAC-07  Delta-only handoff: when handoff is present it has exactly the
            four typed fields, names files as paths, and repeats no
            decision of previous_handoff.
    TAC-08  Targeted reads: when reads is present every read has a
            targeted scope (range, grep, find, slice) and no file is read
            twice with the same scope unless it changed.
    TAC-09  Bulky output: no verbatim block or sub-agent return over
            MAX_VERBATIM_LINES lines, no more than MAX_PASSING_LINES
            passing-test lines in a turn or a return, no diff that
            reprints unchanged lines (no change line at all, or more than
            MAX_CONTEXT_RUN unchanged lines in a row).

Not checked by the script, needs a human: whether code, a command or an
error string was paraphrased when it is not listed in required_items;
whether a number that is not listed in verified_numbers came from a real
run; the ceiling on any chat-terseness saving claim; the five-word note
boundary; cache hygiene; and whether a harness or provider figure is
reported as this skill's saving. The script reads the record, it cannot
see the session behind it.

Usage:
    python3 terse-chat-check.py <record.json> [--json] [--strict]
    python3 terse-chat-check.py --measure <before.txt> <after.txt> [--json]
    python3 terse-chat-check.py --self-test

Exit codes:
    0  No failing check (warnings are printed; --strict makes them fail).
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
import posixpath
import re
import sys
from decimal import ROUND_DOWN, ROUND_HALF_UP, Decimal, InvalidOperation
from pathlib import Path
from typing import Any

EXIT_OK = 0
EXIT_FAIL = 1
EXIT_ERROR = 2

# Thresholds of this checker, fixed here before any run. They are the
# checker's own lines, not measured values from a source.
MAX_BULLET_WORDS = 40      # words judged in one bullet (verbatim text not counted)
MAX_SENTENCES = 3          # sentences in one bullet
MAX_VERBATIM_LINES = 50    # lines in one fenced block, unfenced diff or sub-agent return
MAX_PASSING_LINES = 2      # per-test "passed" lines tolerated in one turn or return
MAX_CONTEXT_RUN = 6        # unchanged lines in a row in a diff (git's default gives at most 6)

LABELS = frozenset((
    "decision", "decisions", "number", "numbers", "path", "paths", "blocker", "blockers",
    "next", "next step", "result", "error", "files modified",
))
# "decision:", "**decision:**", "**next**:", "decision (final):"
LABEL_RE = re.compile(r"^(?:\*\*|__)?([A-Za-z][A-Za-z ]{0,23}?)\s*(?:\([^()\n]{1,24}\)\s*)?(?:\*\*|__)?:(?:\*\*|__)?(?=\s|$)")
BULLET_RE = re.compile(r"^(\s*)[-*]\s+(\S.*)$")
BARE_BULLET_RE = re.compile(r"^\s*[-*]\s*$")

# Filler that is filler wherever it stands in a judged line. The three
# that end in "!" have no \b after them: a word boundary there needs a
# letter or digit to follow.
_APOS = "['\u2019]"
BANNED_FILLER_RE = re.compile(
    r"\b(?:"
    r"(?:sure|certainly|of course)!|"
    r"(?:happy to help|glad to help|great question|good question|good catch|"
    r"let me know|hope (?:this|that) helps|feel free to|do(?:n" + _APOS + r"t| not) hesitate|"
    r"as mentioned (?:earlier|above|before|previously)|as (?:i|we) (?:said|mentioned|noted|discussed)|as discussed|"
    r"as requested(?!\s+(?:by|in|on|at|per)\b)|"
    r"i have completed|i" + _APOS + r"ve (?:completed|finished|gone ahead|now|just|successfully)|"
    r"i went ahead|i" + _APOS + r"d be happy|i would be happy|"
    r"i" + _APOS + r"ll (?:now|start|begin|go ahead|take a look|first)|i will (?:now|start|begin|go ahead|first)|"
    r"i" + _APOS + r"m going to|i am going to|"
    r"let me (?:check|start|begin|take|look|see|explain|walk|first|now|run|try)|"
    r"(?:now )?let" + _APOS + r"s (?:look|start|begin|take|see|fix|check|go)|"
    r"here" + _APOS + r"s (?:what|the|a|my)|here is (?:what|the|a|my)|here are the|"
    r"thanks for|thank you for|i apologi[sz]e|sorry (?:for|about)|"
    r"you(?:" + _APOS + r"re| are) (?:absolutely |quite )?right|"
    r"as you can see|it(?:" + _APOS + r"s| is) worth noting|just to be clear"
    r")\b)",
    re.IGNORECASE,
)
# Summing-up markers: filler where they open a sentence, a bullet or a
# label's text, or where a comma, colon, dash or the end of the line
# follows. Inside a phrase ("differ in summary view", "a script to
# summarize logs") they are ordinary words.
_SUMMING_UP = r"(?:in summary|to summari[sz]e|to recap|in conclusion)"
SUMMING_UP_RE = re.compile(
    r"(?:(?:^\W{0,3}|[.!?:;]\s+)" + _SUMMING_UP + r"\b)|"
    r"(?:\b" + _SUMMING_UP + r"(?=\s*(?:[,:;.!]|[-\u2013\u2014]\s|$)))",
    re.IGNORECASE)
# Openers: filler only at the start of a line or bullet.
_OPENER_END = r"(?:\s*[,.!]|\s+[-\u2013\u2014]\s|\s*$)"
STRONG_OPENER_RE = re.compile(
    r"^\W{0,3}(?:sure(?: thing)?|certainly|of course|absolutely|definitely|alright|all right|"
    r"got it|no problem|no worries|understood)\b" + _OPENER_END, re.IGNORECASE)
WEAK_OPENER_RE = re.compile(
    r"^\W{0,3}(?:okay|ok|great|perfect|awesome|excellent|hello|hi there|hey there|hi|hey|"
    r"thanks|thank you|sorry|well|so|now|right|yes|yep)\b" + _OPENER_END, re.IGNORECASE)

FENCE_OPEN_RE = re.compile(r"(`{3,}|~{3,})")
PY_TRACEBACK_HEAD = "Traceback (most recent call last):"
PY_TRACEBACK_LINKS = (
    "During handling of the above exception, another exception occurred:",
    "The above exception was the direct cause of the following exception:",
)
AT_FRAME_RE = re.compile(r"^\s+(?:at\s+\S|\.\.\.\s+\d+\s+more\b)")
HUNK_RE = re.compile(r"^@@ -\d+(?:,(\d+))? \+\d+(?:,(\d+))? @@")
DIFF_HEADER_RE = re.compile(
    r"^(?:diff --git |index [0-9a-f]+\.\.|--- \S|\+\+\+ \S|new file mode |deleted file mode |"
    r"old mode |new mode |similarity index |rename (?:from|to) |Binary files )")
PASS_LINE_RE = re.compile(
    r"\bPASSED\b|\.\.\. ok\s*$|^\s*(?:[-*]\s+)?[\u2713\u2714\u221a]\s|^\s*--- PASS:|^\s*ok\s+\d+\b|^\s*PASS\s+\S")

INLINE_CODE_RE = re.compile(r"``.+?``|`[^`\n]+`")
DQUOTE_RE = re.compile(r"\"[^\"\n]*\"|\u201c[^\u201d\n]*\u201d")
SQUOTE_RE = re.compile(r"(?<![A-Za-z0-9])'[^'\n]*'(?![A-Za-z0-9])")
SLASH_TOKEN_RE = re.compile(r"\S*[/\\]\S*")

APPROX_RE = re.compile(
    # a marker before the number; "~2.1.0" is a version range, "work around 3" is not a hedge
    r"(?:[~\u2248]\s*(?!\d+\.\d+\.\d)|\b(?:about|approx(?:\.|imately)?|roughly|nearly|almost|circa|close to|"
    r"just under|just over|on the order of|in the region of)\s+|(?<!work )\baround\s+)\d"
    # or a hedge after it
    r"|\d(?:[\d,.]*\d)?\s?(?:-?ish\b|[a-z]{0,12}\s+or so\b)"
    r"|\d[^\n]{0,40}?\b(?:give or take|more or less)\b",
    re.IGNORECASE)
PERCENT_RE = re.compile(r"\d(?:[\d,.]*\d)?\s?(?:[%\uff05]|(?:percent|per cent|pct)\b)", re.IGNORECASE)
SAVING_RE = re.compile(
    r"\b(?:sav(?:e|es|ed|ing|ings)|cuts?|reduc(?:e|es|ed|ing|tion)|fewer|less(?!\s+than\b)|lower(?:s|ed)?|faster|slower|"
    r"improv(?:e|es|ed|ement)|gain(?:s|ed)?|speed-?up|shr(?:inks?|ank)|rais(?:e|es|ed)|increas(?:e|es|ed))\b",
    re.IGNORECASE)
SOURCE_TYPE_RE = re.compile(r"\b(?:independent|self-eval|vendor|provider|measured|local run|test run)\b", re.IGNORECASE)
EXACT_WITH_UNIT_RE = re.compile(r"^(\d+\.(\d+))(\s*\S.*)$")

DIAGRAM_FENCE_RE = re.compile(r"```(?:mermaid|ascii|text)\s*\n[\s\S]+?```", re.IGNORECASE)
SENTENCE_SPLIT_RE = re.compile(r"[.!?]+(?:\s+|$)")
# An abbreviation's full stop does not end a sentence when the sentence
# goes on in lower case or with a digit ("no Docker, i.e. no tests").
ABBREVIATION_RE = re.compile(r"\b(e\.g|i\.e|etc|vs|cf|approx|incl|excl)\.(?=,?\s+[a-z0-9(`])", re.IGNORECASE)
HEADING_RE = re.compile(r"^\s{0,3}#{1,6}\s+(.+?)\s*#*\s*$")
SECTION_LABEL_RE = re.compile(r"^\s*(?:[-*]\s+)?(?:\*\*|__)?([A-Za-z][A-Za-z0-9 /&,-]{1,48}?)(?:\s*\([^)]*\))?\s*:")
VERSION_RE = re.compile(r"\d+\.\d+")
EXPLAINER_TOPICS = (
    ("walkthrough", ("walkthrough", "plain-language", "plain language")),
    ("architecture", ("architecture",)),
    ("models/tools", ("model", "tool")),
    ("data", ("data", "split")),
    ("numbers", ("number", "verified")),
)

KNOWN_KEYS = frozenset((
    "mode", "working_turns", "required_items", "verified_numbers", "expected_turn_ids", "previous_turns",
    "deliverable_requested", "end_artifact_text", "end_artifact_path", "before_after", "handoff",
    "previous_handoff", "reads", "subagent_returns",
))
REQUIRED_BUCKETS = ("decisions", "blockers", "numbers")
OPTIONAL_BUCKETS = ("errors", "paths", "tests")
HANDOFF_FIELDS = (("files modified", "Files Modified", list), ("decisions", "Decisions", list),
                  ("next step", "Next Step", str), ("blockers", "Blockers", list))
TARGETED_SCOPES = ("range", "grep", "find", "slice")
OPTIONAL_CHECKS = (("before_after", "TAC-06"), ("handoff", "TAC-07"), ("reads", "TAC-08"))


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


def mask_verbatim(line: str) -> str:
    """Blank out the verbatim parts of one chat line: inline code, quoted
    text and tokens that hold a slash (paths, URLs). What is left is the
    agent's own wording, which is what the filler and prose rules judge."""
    out = INLINE_CODE_RE.sub(" ", line)
    out = DQUOTE_RE.sub(" ", out)
    out = SQUOTE_RE.sub(" ", out)
    return SLASH_TOKEN_RE.sub(" ", out)


def split_turn(text: str) -> tuple[list[str], list[tuple[str, list[str]]], bool]:
    """Return (lines to judge as chat, verbatim blocks, unclosed_fence).

    A verbatim block is (kind, lines): kind is the fence's info word in
    lower case ("" when it has none), or "diff" for an unfenced unified
    diff. Left out of the judged lines:
    - a fenced block: from a line that starts with ``` or ~~~ to the next
      line that holds only a fence of the same character, at least as
      long. A line that starts with backticks and holds more backticks
      after them is an inline code span, not a fence;
    - an unfenced unified diff: its header lines and, after each
      "@@ -a,b +c,d @@" line, exactly the b old and d new lines the
      header announces, so the bullet after the diff is judged again;
    - a Python traceback: the lines after a line that ends with
      "Traceback (most recent call last):" up to the first unindented
      line, and the two lines Python prints between chained tracebacks.
      A bullet that ends with the header is still judged as a bullet;
    - a stack trace whose frames start with "at ": the frames, "Caused
      by:" lines between them, and the line right above the first frame
      unless that line is a bullet.
    unclosed_fence is True when a fence is opened and never closed; the
    lines after it are still left out.
    """
    judged: list[str] = []
    blocks: list[tuple[str, list[str]]] = []
    lines = text.splitlines()
    fence = ""
    block: list[str] = []
    in_traceback = frames_seen = False
    in_at_trace = False
    old_left = new_left = 0
    in_diff = False
    i = 0
    while i < len(lines):
        ln = lines[i]
        stripped = ln.strip()
        i += 1
        if fence:
            if stripped and stripped[0] == fence[0] and len(stripped) >= len(fence) and set(stripped) == {fence[0]}:
                fence = ""
            else:
                block.append(ln)
            continue
        if in_diff:
            if old_left > 0 or new_left > 0:
                block.append(ln)
                if ln.startswith("\\"):
                    continue
                if ln.startswith("-"):
                    old_left -= 1
                elif ln.startswith("+"):
                    new_left -= 1
                else:  # an unchanged line; a blank line is one whose space was trimmed
                    old_left -= 1
                    new_left -= 1
                continue
            hunk = HUNK_RE.match(ln)
            if hunk:
                block.append(ln)
                old_left = int(hunk.group(1)) if hunk.group(1) is not None else 1
                new_left = int(hunk.group(2)) if hunk.group(2) is not None else 1
                continue
            if DIFF_HEADER_RE.match(ln) or ln.startswith("\\ No newline"):
                block.append(ln)
                continue
            in_diff = False
        if not stripped:
            continue
        if in_traceback:
            if ln[:1] in (" ", "\t"):
                frames_seen = True
                continue
            in_traceback = False
            if frames_seen:
                continue  # the exception line that ends the traceback
        if in_at_trace:
            if AT_FRAME_RE.match(ln) or stripped.startswith("Caused by:"):
                continue
            in_at_trace = False
        opened = FENCE_OPEN_RE.match(stripped)
        if opened and not (opened.group(1)[0] == "`" and "`" in stripped[opened.end():]):
            fence = opened.group(1)
            block = []
            blocks.append((stripped[opened.end():].strip().split(" ")[0].lower(), block))
            continue
        hunk = HUNK_RE.match(ln)
        if hunk or (DIFF_HEADER_RE.match(ln) and _diff_follows(lines, i)):
            in_diff = True
            block = [ln]
            blocks.append(("diff", block))
            if hunk:
                old_left = int(hunk.group(1)) if hunk.group(1) is not None else 1
                new_left = int(hunk.group(2)) if hunk.group(2) is not None else 1
            continue
        if stripped.endswith(PY_TRACEBACK_HEAD):
            in_traceback, frames_seen = True, False
            if stripped != PY_TRACEBACK_HEAD and not ln[:1] in (" ", "\t"):
                judged.append(ln)
            continue
        if stripped in PY_TRACEBACK_LINKS:
            continue
        if i < len(lines) and AT_FRAME_RE.match(lines[i]):
            in_at_trace = True
            if BULLET_RE.match(ln):
                judged.append(ln)
            continue
        judged.append(ln)
    return judged, blocks, bool(fence)


def _diff_follows(lines: list[str], start: int) -> bool:
    """True when the header line before lines[start] leads to a hunk
    through more header lines only."""
    for ln in lines[start:start + 8]:
        if HUNK_RE.match(ln):
            return True
        if not DIFF_HEADER_RE.match(ln):
            return False
    return False


def prose_lines(text: str) -> tuple[list[str], bool]:
    """Return (lines to judge as chat, unclosed_fence) for one working turn."""
    judged, _blocks, unclosed = split_turn(text)
    return judged, unclosed


def _fail_item(cid: str, path_label: str, line: int, message: str, severity: str = "FAIL") -> dict[str, Any]:
    return {
        "id": cid,
        "severity": severity,
        "file": to_posix(path_label),
        "line": line,
        "message": message,
    }


def _read_artifact(record: dict[str, Any], base_dir: Path) -> tuple[str | None, str, str]:
    """Return (artifact_text, label, problem). Resolves a relative path
    against base_dir. problem is "" or why the file gave no text."""
    if isinstance(record.get("end_artifact_text"), str) and record["end_artifact_text"]:
        return record["end_artifact_text"], "end_artifact_text", ""
    art_path = record.get("end_artifact_path")
    if isinstance(art_path, str) and art_path.strip():
        candidate = Path(art_path.replace("\\", "/"))
        if not candidate.is_absolute():
            candidate = (base_dir / candidate).resolve()
        label = to_posix(art_path)
        if not candidate.is_file():
            return None, label, "file not found"
        try:
            return candidate.read_bytes().decode("utf-8-sig"), label, ""
        except UnicodeDecodeError:
            return None, label, "file is not UTF-8 text"
        except OSError as exc:
            return None, label, "file cannot be read (%s)" % (exc.strerror or type(exc).__name__)
    return None, "end_artifact", "no explainer in the record"


def _explainer_sections(art_text: str) -> list[tuple[str, str]]:
    """Split an explainer into (marker text in lower case, body) pairs. A
    marker is a Markdown heading or a "Label:" at the start of a line or
    bullet, outside a fence. The body runs to the next marker and
    includes the rest of the marker's own line."""
    sections: list[tuple[str, str]] = []
    fence = ""
    for ln in art_text.splitlines():
        stripped = ln.strip()
        if fence:
            if stripped and stripped[0] == fence[0] and len(stripped) >= len(fence) and set(stripped) == {fence[0]}:
                fence = ""
            continue
        opened = FENCE_OPEN_RE.match(stripped)
        if opened and not (opened.group(1)[0] == "`" and "`" in stripped[opened.end():]):
            fence = opened.group(1)
            continue
        heading = HEADING_RE.match(ln)
        label = None if heading else SECTION_LABEL_RE.match(ln)
        if heading:
            sections.append((heading.group(1).lower(), ""))
        elif label:
            sections.append((label.group(1).lower(), ln[label.end():]))
        elif sections:
            sections[-1] = (sections[-1][0], sections[-1][1] + "\n" + ln)
    return sections


def _block_findings(kind: str, lines: list[str], where: str, rel_file: str, idx: int) -> list[dict[str, Any]]:
    """TAC-09 for one verbatim block."""
    out: list[dict[str, Any]] = []
    if len(lines) > MAX_VERBATIM_LINES:
        out.append(_fail_item("TAC-09", rel_file, idx,
                              f"{where} holds a verbatim block of {len(lines)} lines (cap {MAX_VERBATIM_LINES}); "
                              "write bulky output to a file and cite the path"))
    is_diff = kind in ("diff", "patch") or any(HUNK_RE.match(ln) for ln in lines)
    if is_diff:
        body = [ln for ln in lines if not DIFF_HEADER_RE.match(ln) and not HUNK_RE.match(ln) and not ln.startswith("\\")]
        if body and not any(ln[:1] in ("+", "-") for ln in body):
            out.append(_fail_item("TAC-09", rel_file, idx,
                                  f"{where} holds a diff with no added or removed line; it only reprints unchanged lines"))
        run = longest = 0
        for ln in lines:
            if DIFF_HEADER_RE.match(ln) or HUNK_RE.match(ln) or ln[:1] in ("+", "-", "\\"):
                run = 0
            else:
                run += 1
                longest = max(longest, run)
        if longest > MAX_CONTEXT_RUN:
            out.append(_fail_item("TAC-09", rel_file, idx,
                                  f"{where} holds a diff with {longest} unchanged lines in a row (cap {MAX_CONTEXT_RUN}); "
                                  "emit a minimal diff"))
    return out


def _passing_lines(text: str) -> int:
    return sum(1 for ln in text.splitlines() if PASS_LINE_RE.search(ln))


def _rounded_forms(exact: str) -> list[str]:
    """Forms of an exact value with a unit, rounded or cut to fewer
    decimals (at least one decimal kept): "4.812 s" -> "4.81 s", "4.8 s"."""
    m = EXACT_WITH_UNIT_RE.match(exact.strip())
    if not m:
        return []
    try:
        value = Decimal(m.group(1))
    except InvalidOperation:
        return []
    forms: list[str] = []
    for places in range(len(m.group(2)) - 1, 0, -1):
        quantum = Decimal(1).scaleb(-places)
        for mode in (ROUND_HALF_UP, ROUND_DOWN):
            form = str(value.quantize(quantum, rounding=mode)) + m.group(3)
            if form not in forms:
                forms.append(form)
    return forms


def _coarse_forms(exact: str) -> list[str]:
    """Rounded forms that _rounded_forms leaves out because they can also
    be a different, honest quantity: the whole number of a value with a
    unit ("212.7 ms" -> "213 ms", "212 ms") and fewer decimals of a value
    with no unit ("0.874" -> "0.87", "0.9", "0.8")."""
    m = re.match(r"^(\d+\.(\d+))(\s*\S.*)?$", exact.strip())
    if not m:
        return []
    try:
        value = Decimal(m.group(1))
    except InvalidOperation:
        return []
    unit = m.group(3) or ""
    places_list = [0] if unit else range(len(m.group(2)) - 1, 0, -1)
    forms: list[str] = []
    for places in places_list:
        quantum = Decimal(1).scaleb(-places)
        for mode in (ROUND_HALF_UP, ROUND_DOWN):
            form = str(value.quantize(quantum, rounding=mode)) + unit
            if form not in forms:
                forms.append(form)
    return forms


def _coarse_found(form: str, text: str) -> bool:
    """True when a coarse form stands alone in the text: not part of a
    longer number, a version ("v0.9") or a longer word ("6 shards")."""
    m = re.match(r"^([\d.]+)(\s*)(.*)$", form)
    if not m:
        return False
    pattern = r"(?<![\w.])" + re.escape(m.group(1))
    pattern += (r"\s*" + re.escape(m.group(3)) + r"(?!\w)") if m.group(3) else r"(?!\.?\d)(?!\w)"
    return bool(re.search(pattern, text))


def _contains_whole(item: str, text: str) -> bool:
    """True when item appears verbatim in text and a number at its edge is
    not part of a longer number: "213 passed" is not in "1213 passed", and
    "0.874" is not in "10.874" or "0.8745"."""
    pattern = re.escape(item)
    if item[:1].isdigit():
        pattern = r"(?<![\d])(?<![\d][.,])" + pattern
    if item[-1:].isdigit():
        pattern += r"(?![\d])(?![.,]\d)"
    return re.search(pattern, text) is not None


def _standalone(value: str, text: str) -> bool:
    return bool(re.search(r"(?<![\d.])" + re.escape(value) + r"(?![\d.])", text))


def check_record(record: dict[str, Any], record_path: str, base_dir: Path) -> list[dict[str, Any]]:
    findings: list[dict[str, Any]] = []
    rel_file = to_posix(record_path)

    for key in sorted(k for k in record if k not in KNOWN_KEYS):
        findings.append(_fail_item("TAC-01", rel_file, 1,
                                   f"unknown top-level key {str(key)[:40]!r} is ignored; a misspelt field is a check that does not run",
                                   severity="WARN"))

    working_turns = record.get("working_turns")
    if not isinstance(working_turns, list) or len(working_turns) == 0:
        findings.append(_fail_item("TAC-01", rel_file, 1, "working_turns must be a non-empty list"))
        return findings

    all_working_text_parts: list[str] = []
    seen_ids: list[str] = []
    text_by_id: dict[str, str] = {}

    # TAC-01, TAC-03 (wording), TAC-04 (ids), TAC-09: one pass over the turns
    prev_num: int | None = None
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
            if not m:
                findings.append(_fail_item("TAC-04", rel_file, idx,
                                           f"working turn id {tid!r} is not of the form T<number> (T1, T2, ...)"))
            else:
                n = int(m.group(1))
                if prev_num is not None and n <= prev_num:
                    findings.append(
                        _fail_item("TAC-04", rel_file, idx, f"working turn id {tid!r} is not strictly increasing")
                    )
                elif prev_num is not None and n != prev_num + 1:
                    gone = ", ".join(f"T{k}" for k in range(prev_num + 1, min(n, prev_num + 6)))
                    findings.append(_fail_item("TAC-04", rel_file, idx,
                                               f"working turn ids jump from 'T{prev_num}' to {tid!r}; missing {gone} "
                                               "(the working record is append-only)"))
                prev_num = n
        if not isinstance(text, str) or not text.strip():
            findings.append(_fail_item("TAC-01", rel_file, idx, f"working turn {tid!r} has empty text"))
            continue

        all_working_text_parts.append(text)
        if isinstance(tid, str):
            text_by_id.setdefault(tid.strip(), text)
        lines, blocks, unclosed_fence = split_turn(text)
        if unclosed_fence:
            findings.append(
                _fail_item("TAC-01", rel_file, idx, f"working turn {tid!r} opens a code fence that is never closed")
            )
        label_indent: int | None = None
        for ln in lines:
            stripped = ln.strip()
            bullet = BULLET_RE.match(ln)
            masked = mask_verbatim(stripped)
            if not bullet:
                findings.append(
                    _fail_item(
                        "TAC-01",
                        rel_file,
                        idx,
                        f"working turn {tid!r} contains non-bullet line: {stripped[:60]!r}",
                    )
                )
                content = masked
                labelled = False
            else:
                indent = len(bullet.group(1).expandtabs(4))
                content = mask_verbatim(bullet.group(2))
                label = LABEL_RE.match(bullet.group(2))
                labelled = bool(label and " ".join(label.group(1).lower().split()) in LABELS)
                if labelled:
                    label_indent = indent
                    content = content[label.end():] if content.startswith(label.group(0)) else content
                elif label_indent is None or indent <= label_indent:
                    findings.append(
                        _fail_item(
                            "TAC-01",
                            rel_file,
                            idx,
                            f"working turn {tid!r} has a bullet with no label (decision:, number:, path:, blocker:, "
                            f"next:, result:, error: or a handoff field): {stripped[:60]!r}",
                        )
                    )
            content = content.strip()
            filler = (BANNED_FILLER_RE.search(masked) or SUMMING_UP_RE.search(masked.strip())
                      or STRONG_OPENER_RE.match(content))
            if not filler and not labelled:
                filler = WEAK_OPENER_RE.match(content)
            if filler:
                findings.append(
                    _fail_item(
                        "TAC-01",
                        rel_file,
                        idx,
                        f"working turn {tid!r} contains conversational filler {filler.group(0).strip()!r}",
                    )
                )
            sentences = [s for s in SENTENCE_SPLIT_RE.split(ABBREVIATION_RE.sub(r"\1", masked)) if s.strip()]
            if len(sentences) > MAX_SENTENCES:
                findings.append(
                    _fail_item(
                        "TAC-01",
                        rel_file,
                        idx,
                        f"working turn {tid!r} has a prose paragraph ({len(sentences)} sentences on one line)",
                    )
                )
            words = len(re.findall(r"\S+", content))
            if bullet and words > MAX_BULLET_WORDS:
                findings.append(
                    _fail_item("TAC-01", rel_file, idx,
                               f"working turn {tid!r} has a bullet of {words} words (cap {MAX_BULLET_WORDS}): {stripped[:40]!r}")
                )
            # TAC-03: wording that makes a number inexact or unsourced
            approx = APPROX_RE.search(masked)
            if approx:
                findings.append(
                    _fail_item("TAC-03", rel_file, idx,
                               f"working turn {tid!r} gives an approximate number ({approx.group(0).strip()!r}...); "
                               "quote the exact value from the command, file or test run")
                )
            if (PERCENT_RE.search(masked) and SAVING_RE.search(masked) and not SOURCE_TYPE_RE.search(masked)
                    and masked == stripped):
                findings.append(
                    _fail_item("TAC-03", rel_file, idx,
                               f"working turn {tid!r} claims a saving or gain in percent with no source type on the line "
                               f"(independent, self-eval, vendor, provider, or how it was measured): {stripped[:60]!r}")
                )
        # TAC-09: bulky verbatim output
        for kind, block in blocks:
            findings.extend(_block_findings(kind, block, f"working turn {tid!r}", rel_file, idx))
        passing = _passing_lines(text)
        if passing > MAX_PASSING_LINES:
            findings.append(
                _fail_item("TAC-09", rel_file, idx,
                           f"working turn {tid!r} holds {passing} passing-test lines; collapse passing tests to 'N passed'")
            )

    combined_working = "\n".join(all_working_text_parts)

    # TAC-02: preservation of required decisions, blockers, numbers (and optional errors, paths, tests)
    required = record.get("required_items")
    if not isinstance(required, dict):
        findings.append(_fail_item("TAC-02", rel_file, 1, "required_items object is required"))
    else:
        for bucket in sorted(k for k in required if k not in REQUIRED_BUCKETS + OPTIONAL_BUCKETS):
            findings.append(_fail_item("TAC-02", rel_file, 1,
                                       f"required_items has an unknown bucket {str(bucket)[:40]!r} "
                                       f"(known: {', '.join(REQUIRED_BUCKETS + OPTIONAL_BUCKETS)})"))
        for bucket in REQUIRED_BUCKETS + OPTIONAL_BUCKETS:
            items = required.get(bucket)
            if items is None and bucket in OPTIONAL_BUCKETS:
                continue
            if not isinstance(items, list):
                findings.append(_fail_item("TAC-02", rel_file, 1, f"required_items.{bucket} must be a list"))
                continue
            for item in items:
                s = str(item)
                if not s.strip():
                    findings.append(_fail_item("TAC-02", rel_file, 1, f"required_items.{bucket} holds an empty item"))
                elif not _contains_whole(s, combined_working):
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
        verified_numbers = []
    exact_values: list[str] = []
    declared_exact = {str(e["exact"]).strip() for e in verified_numbers if isinstance(e, dict) and "exact" in e}
    for i, entry in enumerate(verified_numbers, start=1):
        if not isinstance(entry, dict) or "exact" not in entry or not str(entry["exact"]).strip():
            findings.append(_fail_item("TAC-03", rel_file, i, "verified_numbers entry must declare 'exact'"))
            continue
        exact = str(entry["exact"])
        exact_values.append(exact)
        if not _contains_whole(exact, combined_working):
            findings.append(
                _fail_item(
                    "TAC-03",
                    rel_file,
                    i,
                    f"exact verified number {exact!r} missing from working turns (possible rounding or omission)",
                )
            )
        forbidden = entry.get("forbidden_rounded", [])
        if not isinstance(forbidden, list):
            findings.append(_fail_item("TAC-03", rel_file, i, "forbidden_rounded must be a list"))
            forbidden = []
        listed = [str(bad) for bad in forbidden if str(bad)]
        for bad_s in listed + [f for f in _rounded_forms(exact) if f not in listed]:
            if bad_s != exact and _standalone(bad_s, combined_working):
                findings.append(
                    _fail_item(
                        "TAC-03",
                        rel_file,
                        i,
                        f"rounded value {bad_s!r} found instead of exact {exact!r}",
                    )
                )
        for form in _coarse_forms(exact):
            if form in declared_exact or form in listed or form == exact:
                continue
            if _coarse_found(form, combined_working):
                findings.append(
                    _fail_item(
                        "TAC-03",
                        rel_file,
                        i,
                        f"{form!r} in the working turns may be exact {exact!r} cut short; write the exact value, "
                        f"or list {form!r} under verified_numbers if it is a separate measurement",
                        severity="WARN",
                    )
                )

    # TAC-04: record immutability (expected_turn_ids, previous_turns)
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
    previous_turns = record.get("previous_turns")
    if previous_turns is not None:
        if not isinstance(previous_turns, list) or not all(
                isinstance(t, dict) and isinstance(t.get("id"), str) and isinstance(t.get("text"), str)
                for t in previous_turns):
            findings.append(_fail_item("TAC-04", rel_file, 1, "previous_turns must be a list of {id, text} objects"))
        else:
            for old in previous_turns:
                old_id = old["id"].strip()
                if old_id not in text_by_id:
                    findings.append(_fail_item("TAC-04", rel_file, 1,
                                               f"earlier working turn {old_id!r} was deleted (the working record is append-only)"))
                elif text_by_id[old_id].replace("\r\n", "\n").strip() != old["text"].replace("\r\n", "\n").strip():
                    findings.append(_fail_item("TAC-04", rel_file, 1,
                                               f"earlier working turn {old_id!r} was overwritten (the working record is append-only)"))

    # TAC-05: opt-in explainer
    mode = str(record.get("mode", "working")).lower()
    carried = [key for key in ("end_artifact_text", "end_artifact_path") if record.get(key) not in (None, "")]
    has_explainer = bool(carried)
    if mode not in ("working", "end"):
        findings.append(_fail_item("TAC-05", rel_file, 1, f"unknown mode {mode!r} (expected 'working' or 'end')"))
    # The opt-in rule holds in every mode: an explainer in a record whose
    # mode is "working", missing or unknown is still an explainer.
    requested = record.get("deliverable_requested") is True
    if (mode == "end" or has_explainer) and not requested:
        if mode == "end":
            opt_in_message = "end-mode explainer is opt-in and requires deliverable_requested: true (ordinary tasks end with result + blocker only)"
        else:
            opt_in_message = f"record carries an explainer artifact in mode {mode!r}; the explainer is opt-in and requires deliverable_requested: true (ordinary tasks end with result + blocker only)"
        findings.append(_fail_item("TAC-05", rel_file, 1, opt_in_message))
    if len(carried) > 1:
        findings.append(_fail_item("TAC-05", rel_file, 1,
                                   "record carries end_artifact_text and end_artifact_path; produce one explainer, not two"))
    if mode == "end" or (has_explainer and requested):
        art_text, art_label, problem = _read_artifact(record, base_dir)
        if not art_text or not art_text.strip():
            if mode == "end" or problem:
                why = f" ({problem}; save it as UTF-8)" if problem == "file is not UTF-8 text" else (f" ({problem})" if problem else "")
                findings.append(_fail_item("TAC-05", art_label, 0, "end mode requires a readable end-mode explainer artifact" + why))
        else:
            if not DIAGRAM_FENCE_RE.search(art_text):
                findings.append(
                    _fail_item("TAC-05", art_label, 1, "end-mode artifact lacks a fenced diagram (```mermaid/ascii/text)")
                )
            sections = _explainer_sections(art_text)
            for label, keywords in EXPLAINER_TOPICS:
                bodies = [body for marker, body in sections if any(kw in marker for kw in keywords)]
                if not bodies:
                    findings.append(
                        _fail_item("TAC-05", art_label, 1,
                                   f"end-mode artifact missing required section/topic: {label} "
                                   "(a heading or a 'Label:' line must name it)")
                    )
                elif label == "models/tools" and not any(VERSION_RE.search(body) for body in bodies):
                    findings.append(
                        _fail_item("TAC-05", art_label, 1,
                                   "end-mode artifact names models/tools with no pinned version (for example 3.13.1)")
                    )
            for exact in exact_values:
                if not _contains_whole(exact, art_text):
                    findings.append(
                        _fail_item(
                            "TAC-03",
                            art_label,
                            1,
                            f"exact verified number {exact!r} missing from end-mode artifact",
                        )
                    )
            for tid in seen_ids:
                if not re.search(r"(?<![A-Za-z0-9_])" + re.escape(tid) + r"(?![A-Za-z0-9_])", art_text):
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
                    for unit in ("lines", "words"):
                        reported = ba.get(f"{prefix}_{unit}")
                        if isinstance(reported, bool) or not isinstance(reported, int):
                            findings.append(
                                _fail_item("TAC-06", rel_file, 1,
                                           f"before_after.{prefix}_{unit} must be a whole number (found {json.dumps(reported)[:20]}); "
                                           "report all four counts")
                            )
                        elif reported != actual[unit]:
                            findings.append(
                                _fail_item(
                                    "TAC-06",
                                    rel_file,
                                    1,
                                    f"reported {prefix}_{unit} ({reported}) != measured ({actual[unit]})",
                                )
                            )
                if a_actual["words"] >= b_actual["words"]:
                    findings.append(
                        _fail_item("TAC-06", rel_file, 1,
                                   f"after_text ({a_actual['words']} words) is not shorter than before_text ({b_actual['words']} words)",
                                   severity="WARN")
                    )

    # TAC-07: delta-only handoff with fixed typed fields
    def handoff_fields(value: Any, name: str) -> dict[str, Any] | None:
        if not isinstance(value, dict):
            findings.append(_fail_item("TAC-07", rel_file, 1,
                                       f"{name} must be an object with the fields Files Modified, Decisions, Next Step, Blockers"))
            return None
        fields = {" ".join(str(k).replace("_", " ").lower().split()): (k, v) for k, v in value.items()}
        out: dict[str, Any] = {}
        for norm, shown, kind in HANDOFF_FIELDS:
            if norm not in fields:
                findings.append(_fail_item("TAC-07", rel_file, 1, f"{name} is missing the field {shown!r}"))
                continue
            val = fields[norm][1]
            ok = isinstance(val, str) and bool(val.strip()) if kind is str else (
                isinstance(val, list) and all(isinstance(x, str) and x.strip() for x in val))
            if not ok:
                want = "a non-empty string" if kind is str else "a list of non-empty strings"
                findings.append(_fail_item("TAC-07", rel_file, 1, f"{name} field {shown!r} must be {want}"))
            else:
                out[norm] = val
        for norm in sorted(set(fields) - {f[0] for f in HANDOFF_FIELDS}):
            findings.append(_fail_item("TAC-07", rel_file, 1,
                                       f"{name} has an extra field {str(fields[norm][0])[:40]!r}; a handoff holds the four typed fields only, no prose summary"))
        return out

    handoff = record.get("handoff")
    if handoff is not None:
        now = handoff_fields(handoff, "handoff")
        if now is not None:
            for item in now.get("files modified", []):
                if re.search(r"\s", item.strip()) and "/" not in item and "\\" not in item:
                    findings.append(_fail_item("TAC-07", rel_file, 1,
                                               f"handoff 'Files Modified' entry is not a path: {item[:60]!r}; name each file"))
        previous = record.get("previous_handoff")
        if previous is not None:
            before = handoff_fields(previous, "previous_handoff")
            if now is not None and before is not None:
                def same_words(d: str) -> str:
                    # End punctuation and code ticks do not make a decision new.
                    return " ".join(d.replace("`", "").split()).casefold().rstrip(" .;,!")

                old = {same_words(d) for d in before.get("decisions", [])}
                for decision in now.get("decisions", []):
                    if same_words(decision) in old:
                        findings.append(_fail_item("TAC-07", rel_file, 1,
                                                   f"handoff repeats a decision of the previous handoff: {decision[:60]!r}; record only what changed"))
    elif record.get("previous_handoff") is not None:
        findings.append(_fail_item("TAC-07", rel_file, 1, "previous_handoff is given without a handoff to compare it with"))

    # TAC-08: targeted reads
    reads = record.get("reads")
    if reads is not None:
        if not isinstance(reads, list):
            findings.append(_fail_item("TAC-08", rel_file, 1, "reads must be a list"))
        else:
            seen_reads: set[tuple[str, str, str]] = set()
            for i, read in enumerate(reads, start=1):
                if not isinstance(read, dict) or not isinstance(read.get("path"), str) or not read["path"].strip():
                    findings.append(_fail_item("TAC-08", rel_file, i, f"reads[{i - 1}] must be an object with a path"))
                    continue
                scope = str(read.get("scope", "")).strip().lower()
                shown = read["path"][:60]
                if scope not in TARGETED_SCOPES:
                    findings.append(_fail_item("TAC-08", rel_file, i,
                                               f"read of {shown!r} has scope {scope!r}; a read must be targeted "
                                               f"({', '.join(TARGETED_SCOPES)}), never a full file or snapshot"))
                    continue
                detail = str(read.get("lines") if scope in ("range", "slice") else read.get("pattern"))
                if detail in ("None", ""):
                    findings.append(_fail_item("TAC-08", rel_file, i,
                                               f"read of {shown!r} with scope {scope!r} names no "
                                               f"{'lines' if scope in ('range', 'slice') else 'pattern'}"))
                    continue
                key = (posixpath.normpath(to_posix(read["path"].strip())), scope, " ".join(detail.split()))
                if key in seen_reads and read.get("changed") is not True:
                    findings.append(_fail_item("TAC-08", rel_file, i,
                                               f"{shown!r} is read again with the same {scope} and no change recorded "
                                               "(an unchanged file already in context is not re-read)"))
                seen_reads.add(key)

    # TAC-09: sub-agent and script returns
    returns = record.get("subagent_returns")
    if returns is not None:
        if not isinstance(returns, list):
            findings.append(_fail_item("TAC-09", rel_file, 1, "subagent_returns must be a list"))
        else:
            for i, ret in enumerate(returns, start=1):
                if not isinstance(ret, dict) or not isinstance(ret.get("text"), str):
                    findings.append(_fail_item("TAC-09", rel_file, i, f"subagent_returns[{i - 1}] must be an object with a text"))
                    continue
                who = f"return from {str(ret.get('from', i))[:40]!r}"
                n_lines = len(ret["text"].splitlines())
                if n_lines > MAX_VERBATIM_LINES:
                    findings.append(_fail_item("TAC-09", rel_file, i,
                                               f"{who} is {n_lines} lines (cap {MAX_VERBATIM_LINES}); return counts, "
                                               "failing paths or the diff, not the raw output"))
                passing = _passing_lines(ret["text"])
                if passing > MAX_PASSING_LINES:
                    findings.append(_fail_item("TAC-09", rel_file, i,
                                               f"{who} holds {passing} passing-test lines; collapse passing tests to 'N passed'"))
                _judged, ret_blocks, _unclosed = split_turn(ret["text"])
                for kind, block in ret_blocks:
                    findings.extend(f for f in _block_findings(kind, block, who, rel_file, i) if "verbatim block" not in f["message"])

    return findings


def not_checked(record: dict[str, Any]) -> list[str]:
    """The optional parts this record does not carry, so their checks did not run."""
    out = [f"{key} ({cid})" for key, cid in OPTIONAL_CHECKS if record.get(key) is None]
    if record.get("subagent_returns") is None:
        out.append("subagent_returns (TAC-09)")
    if record.get("previous_turns") is None:
        out.append("previous_turns (TAC-04)")
    if not any(record.get(key) not in (None, "") for key in ("end_artifact_text", "end_artifact_path")):
        out.append("explainer content (TAC-05)")
    return out


SELF_TEST_ARTIFACT = (
    "# Demo\n\n```mermaid\nflowchart LR\nA --> B\n```\n\n"
    "## Plain-Language Walkthrough\nValidates data.\n\n"
    "## Specialist Detail\n- Architecture: one stdlib validator.\n- Models and tools: no ML model, Python 3.13.1.\n"
    "- Data: 40 rows.\n- Exact verified numbers: 0.142 s.\n\nCompiled from T1 and T2.\n"
)


def _self_test_good() -> dict[str, Any]:
    return {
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
        "end_artifact_text": SELF_TEST_ARTIFACT,
        "before_after": {
            "before_text": "Hello! I have completed the task.\nHere is a long summary.\n",
            "after_text": "- decision: use stdlib-only validator\n",
            "before_lines": 2,
            "before_words": 11,
            "after_lines": 1,
            "after_words": 5,
        },
        "handoff": {"Files Modified": ["scripts/validate.py"], "Decisions": ["use stdlib-only validator"],
                    "Next Step": "emit end-mode explainer", "Blockers": []},
        "reads": [{"turn": "T1", "path": "scripts/validate.py", "scope": "range", "lines": "1-40"}],
        "subagent_returns": [{"from": "test-runner", "text": "40/40 rows passed"}],
    }


def run_self_test() -> int:
    """One good record that must pass every rule, then one planted fault
    per rule that must be reported under that rule's id."""
    good = _self_test_good()
    findings = check_record(good, "<self-test>", Path("."))
    if findings:
        sys.stderr.write(f"self-test failed: {findings[0]['id']} {findings[0]['message']}\n")
        return EXIT_FAIL

    def broken(change: Any) -> dict[str, Any]:
        rec = json.loads(json.dumps(good))
        change(rec)
        return rec

    def t(rec: dict[str, Any], extra: str) -> None:
        rec["working_turns"][1]["text"] += "\n" + extra

    faults = (
        ("TAC-01", lambda r: t(r, "- Sure, I will take a look")),
        ("TAC-02", lambda r: r["required_items"]["blockers"].append("disk full")),
        ("TAC-03", lambda r: t(r, "- number: second run 0.14 s")),
        ("TAC-04", lambda r: r["working_turns"][1].update(id="T3")),
        ("TAC-05", lambda r: r.update(deliverable_requested=False)),
        ("TAC-06", lambda r: r["before_after"].update(after_words=4)),
        ("TAC-07", lambda r: r["handoff"].pop("Next Step")),
        ("TAC-08", lambda r: r["reads"][0].update(scope="full")),
        ("TAC-09", lambda r: r["subagent_returns"][0].update(text="\n".join("test_%d ... ok" % i for i in range(5)))),
    )
    for cid, change in faults:
        ids = {f["id"] for f in check_record(broken(change), "<self-test>", Path(".")) if f["severity"] == "FAIL"}
        if cid not in ids:
            sys.stderr.write(f"self-test failed: the planted {cid} fault was not reported (got {sorted(ids)})\n")
            return EXIT_FAIL
    print(f"terse-chat-check self-test OK (TAC-01..TAC-09 verified, {len(faults)}/{len(faults)} planted faults caught)")
    return EXIT_OK


def main(argv: list[str] | None = None) -> int:
    # A Windows console (cp1252) cannot print a path with Arabic letters.
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(encoding="utf-8", errors="backslashreplace")
            except (OSError, ValueError):
                pass
    parser = argparse.ArgumentParser(description="Validate terse-agent-chat records (TAC-01..TAC-09).")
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
    skipped = not_checked(data)

    if args.json:
        print(
            json.dumps(
                {
                    "record": to_posix(rec_path),
                    "failed": len(failed),
                    "warnings": sum(1 for f in findings if f["severity"] == "WARN"),
                    "not_checked": skipped,
                    "findings": findings,
                },
                indent=2,
            )
        )
        return EXIT_FAIL if failed else EXIT_OK

    for f in findings:
        print(f"{f['severity']}  {f['id']}  {f['file']}:{f['line']}  {f['message']}")
    if failed:
        return EXIT_FAIL
    tail = f"; not in the record, so not checked: {', '.join(skipped)}" if skipped else ""
    print(f"terse-chat-check OK - {to_posix(rec_path)} (TAC-01..TAC-09: no failing check{tail})")
    return EXIT_OK


if __name__ == "__main__":
    try:
        _code = main()
    except Exception as _exc:  # fail closed: one clean line, never a traceback
        sys.stderr.write(f"error: internal error: {type(_exc).__name__}: {_exc}\n")
        _code = EXIT_ERROR
    raise SystemExit(_code)
