#!/usr/bin/env python3
"""Lint checks.md and progress.md against the format the harness-prompt
skill requires.

The skill says checks.md holds one row per requirement - step,
requirement, verdict and evidence - with pass, fail or unresolved as
the only verdicts, and that progress.md is the single record of where
the run stands, updated after each stage with the plan, the steps
done, running and blocked, the outputs with exact paths to the current
saved files, the decisions with what changed and why, the open issues
with failures, uncertainties and blockers, and the next action as the
next ready step. Raw logs stay behind a path instead of being pasted
whole. This linter checks exactly that format and fails with
file:line when it is broken.

Pre-registered thresholds (decided here, in the linter, before any
run - not tuned to fit a file):
    MAX_FENCE_LINES = 50   a fenced code block longer than 50 lines in
                           progress.md is a raw log pasted whole, not
                           a summary with a path behind it.

Checks:
    HPL-01  checks.md exists and holds a table whose header names
            step, requirement, verdict and evidence, with at least one
            row under it. A table inside a code fence, or inside an
            HTML comment that spans lines, is an example, not the
            table. A file may hold several such tables. Another table
            (a header row and its separator, after a blank or text
            line, that names at most one of the four columns) ends the
            checks table: its rows are not judged. A later table that
            names two or three of the four is a checks table with a
            column missing and fails.
    HPL-02  Every checks.md row uses pass, fail or unresolved as its
            verdict - no other verdict, no blank verdict. Case and
            Markdown decoration (**pass**, `pass`) are ignored.
    HPL-03  Every checks.md row names a step and a requirement (not a
            bare placeholder such as TBD, n/a, ? or a dash), and a
            row with a pass verdict carries evidence. A pass without
            evidence is not a pass; a missing evidence field stays
            visible on fail and unresolved rows instead of being
            filled with a guess. Evidence is refused when it is a
            placeholder (TBD, n/a), holds no letter and no digit (a
            dash, a slash, an emoji, <br>, &nbsp;), only repeats the
            verdict (ok, done), or is made only of words from the closed list
            VAGUE_WORDS ("tests pass", "looks good", "verified"): it
            must name something a reader can open or count - a path,
            a command, a number, a link, or who did what.
    HPL-04  progress.md exists and carries the handoff sections: the
            plan (or the review scope, for a read-only review), the
            steps done, running and blocked, the outputs with exact
            paths, the decisions, the open issues, and the next action.
            A section is a heading (# or underlined) or a label at the
            start of a line ("**Outputs:**", "Outputs:") that holds the
            section's word as a whole word.
    HPL-05  progress.md names a next action - the next ready step,
            under a heading or label that may be numbered ("## 6. Next
            action") - and carries no fenced code block (``` or ~~~,
            at any indent) longer than MAX_FENCE_LINES lines.

Usage:
    python3 harness-prompt-lint.py /path/to/run/dir
    python3 harness-prompt-lint.py /path/to/run/dir --json
    python3 harness-prompt-lint.py --checks checks.md --progress progress.md

Exit code 0 means both files keep the format; 1 means at least one
check failed; 2 means a file could not be read or is not UTF-8 text
(a UTF-8 byte-order mark is accepted). Exit 0 is about the format
only: the last line counts the pass, fail and unresolved rows, so a
table of unresolved rows is not reported as passed. Standard library
only.

What this proves: the two files follow the required shape. What it
does not prove: that the checks were actually run, that the evidence
points at a real output, or that progress.md tells the truth - the
linter reads the files, it cannot verify the run behind them.
"""

import argparse
import json
import os
import re
import sys

MAX_FENCE_LINES = 50
VERDICTS = ("pass", "fail", "unresolved")
PLACEHOLDER_EVIDENCE = {"tbd", "todo", "tba", "n/a", "na", "none", "pending", "-", "--", "...", "?"}
# A cell that opens with one of these is a placeholder whatever follows
# ("TBD - later", "pending review", "n/a (trivial)").
PLACEHOLDER_PREFIXES = ("tbd", "todo", "tba", "n/a", "pending", "to be done", "to be decided",
                        "to be determined", "to be added", "see above", "see below", "will add",
                        "fill in", "later")
# A cell that only repeats the verdict is not evidence for it.
VERDICT_ECHOES = {"ok", "okay", "done", "yes", "y", "pass", "passed", "works", "fine", "good",
                  "\u2705", "\u2713", "\u2714", "\u2714\ufe0f"}


# Words that say a check went well without naming anything a reader can
# open or count. A pass row whose evidence is made only of these words
# (and holds no digit, path, link or code span) is not evidence. The
# list is closed: evidence with any other word passes, true or not.
VAGUE_WORDS = frozenset("""
a above again all already also and appears are as be been believe below by can check checked checks
clean complete completed confirm confirmed correct correctly did do does done error errors everything
evident expected fine found fully good great has have i is issue issues it its just later lgtm log logs
look looked looks machine manually me my no none not now obvious obviously ok okay on output pass passed
passes passing probably problem problems properly ran result results reviewed right run same see seems
self should so successful successfully success sure test tested testing tests that the think this to
trivial trust verified verify was we were will with work worked working works yes
absolutely accepted acceptable any anything approved at behave behaved behaves broke broken but certainly
clear clearly definitely double each every for got green happy in nothing of order perfect perfectly
regression regressions report reported sanity smoke solid stable still then there twice usual valid
validated well went
""".split())
ANCHOR_RE = re.compile(r"\d|[/\\`#@]|\w\.\w")


def _is_vague(text):
    """True when the text names nothing: no digit, path, link, code span
    or file name, and every word in it is on VAGUE_WORDS. Text in a
    script without Latin letters is never judged."""
    if ANCHOR_RE.search(text):
        return False
    words = re.findall(r"[^\W\d_]+", text.lower())
    return bool(words) and all(w.isascii() and w in VAGUE_WORDS for w in words)


def _bare(text):
    """The text without HTML comments, bare tags (<br>), character
    entities (&nbsp;), markdown decoration and closing punctuation."""
    t = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL)
    t = re.sub(r"</?[A-Za-z][A-Za-z0-9]*\s*/?>|&#?\w+;", " ", t).strip()
    return re.sub(r"^[\s`*_~\[\](){}<>\-]+|[\s`*_~\[\](){}<>.!?:;,\-]+$", "", t).lower()


def _names_nothing(text):
    """True for a step or requirement cell that is empty, a bare
    placeholder (TBD, n/a, ?) or holds no letter and no digit."""
    t = _bare(text)
    return not t or t in PLACEHOLDER_EVIDENCE or not any(ch.isalnum() for ch in t)


def _is_placeholder(text, echoes=False):
    """True when text is empty or only a placeholder once markdown
    decoration, HTML comments and closing punctuation are taken off."""
    t = _bare(text)
    if not t or t in PLACEHOLDER_EVIDENCE:
        return True
    if not any(ch.isalnum() for ch in t):
        return True  # a dash, a slash, an emoji: no letter and no digit names nothing
    if echoes and t in VERDICT_ECHOES:
        return True
    return any(t == p or (t.startswith(p) and not (t[len(p)].isalnum() or t[len(p)] in "-_/.")) for p in PLACEHOLDER_PREFIXES)

# progress.md sections, as heading text to look for (case-insensitive,
# substring match on a heading line). The plan entry may be the review
# scope instead, because a read-only review has no plan.md.
PROGRESS_SECTIONS = (
    ("plan", ("plan", "plans", "scope")),
    ("steps", ("step", "steps", "done", "running", "blocked")),
    ("outputs", ("output", "outputs")),
    ("decisions", ("decision", "decisions")),
    ("open issues", ("open issues", "issue", "issues")),
    ("next action", ("next action", "next actions")),
)
# "**Outputs:** ...", "Outputs: ...", "- Next action: ..." - a label of at
# most six words at the start of a line.
LABEL_LINE_RE = re.compile(r"^\s*(?:[-*+]\s+)?(?:\*\*|__)?([A-Za-z][A-Za-z,/& -]{1,60}?)(?:\*\*|__)?\s*:")


def _fail(findings, cid, path, line, message):
    findings.append({"id": cid, "file": path, "line": line, "message": message})


class Unreadable(Exception):
    """A file that is there but is not UTF-8 text."""


def _read_lines(path):
    """The file's lines. A UTF-8 byte-order mark is dropped. Bytes that
    are not UTF-8, or NUL bytes (UTF-16 saved by a Windows editor), raise
    Unreadable: the linter never judges text it had to guess at."""
    with open(path, "rb") as f:
        raw = f.read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        raise Unreadable("%s is not UTF-8 text; save it as UTF-8" % path) from None
    if "\x00" in text:
        raise Unreadable("%s holds NUL bytes (is it UTF-16?); it is not UTF-8 text, save it as UTF-8" % path)
    return text.splitlines()


CELL_SPLIT_RE = re.compile(r"(`+)(?:(?!\1).)+?\1|\\\||(\|)")


def _split_row(line):
    """Split a Markdown table row into cells, ignoring the outer pipes.
    A pipe written as \\| or inside a `code span` is part of its cell."""
    body = line.strip()
    cuts = [m.start() for m in CELL_SPLIT_RE.finditer(body) if m.group(2)]
    cells, start = [], 0
    for cut in cuts:
        cells.append(body[start:cut])
        start = cut + 1
    cells.append(body[start:])
    if cuts and not cells[0].strip():
        cells = cells[1:]
    if cuts and cells and not cells[-1].strip():
        cells = cells[:-1]
    return [c.strip() for c in cells]


def _plain(cell):
    """A cell without Markdown decoration, lower case: '**Pass**' -> 'pass'."""
    return re.sub(r"[*_`~]", "", cell).strip().lower()


FENCE_RE = re.compile(r"^\s{0,3}(`{3,}|~{3,})")
# For the size limit a fence may sit at any indent (a fenced block nested
# under a list item is indented four spaces or more).
ANY_FENCE_RE = re.compile(r"^(\s*)(`{3,}|~{3,})")


def _commented_lines(lines):
    """The indexes of lines inside an HTML comment that spans lines: from
    the line after the one that opens it through the line that closes it.
    A comment that opens and closes on one line hides nothing else."""
    inside, open_ = set(), False
    for idx, line in enumerate(lines):
        if open_:
            inside.add(idx)
            if "-->" in line:
                open_ = "<!--" in line.split("-->")[-1]
        else:
            tail = line.rsplit("<!--", 1)
            open_ = len(tail) == 2 and "-->" not in tail[1]
    return inside


def _fenced_lines(lines):
    """The indexes of lines inside a fenced code block, fences included."""
    inside, fence = set(), None
    for idx, line in enumerate(lines):
        m = FENCE_RE.match(line)
        if fence is None and m:
            fence = m.group(1)
            inside.add(idx)
        elif fence is not None:
            inside.add(idx)
            if m and m.group(1)[0] == fence[0] and len(m.group(1)) >= len(fence) and not line.strip().strip(fence[0]):
                fence = None
    return inside


def lint_checks(path, findings, counts):
    """HPL-01, HPL-02, HPL-03: the checks.md table. counts gets the
    number of rows per verdict."""
    if not os.path.isfile(path):
        _fail(findings, "HPL-01", path, 0, "checks.md not found")
        return
    lines = _read_lines(path)
    fenced = _fenced_lines(lines)
    commented = _commented_lines(lines)
    names = {"step", "requirement", "verdict", "evidence"}
    header = None          # the current table's header cells
    in_block = False       # still in the run of lines right under a header
    after_table_line = False   # the line before this one was a table line
    tables = rows = 0

    def is_separator(text):
        parts = _split_row(text)
        return "|" in text and bool(parts) and all(re.match(r"^:?-+:?$", c.strip()) for c in parts)

    for idx, line in enumerate(lines):
        if idx in fenced or idx in commented:
            after_table_line = False
            continue
        if not line.strip():
            in_block = after_table_line = False
            continue
        if "|" not in line:
            in_block = after_table_line = False
            continue
        starts_block, after_table_line = not after_table_line, True
        cells = _split_row(line)
        lowered = [_plain(c) for c in cells]
        if names.issubset(set(lowered)):
            header, in_block = lowered, True
            tables += 1
            step_i, req_i, verd_i, ev_i = (header.index("step"), header.index("requirement"),
                                          header.index("verdict"), header.index("evidence"))
            continue
        if header is None:
            continue
        if (starts_block and idx + 1 < len(lines) and is_separator(lines[idx + 1]) and not is_separator(line)
                and len(names & set(lowered)) < 2):
            # A header row with its separator, after a blank or text line,
            # that names at most one of the four columns: another table (a
            # legend, a cost table). Its rows are not checks rows. A header
            # that names two or three of them is a checks table with a
            # column missing, and its rows fail below.
            header, in_block = None, False
            continue
        # A row is a line that starts with a pipe, or any line with a
        # pipe in the run right under a header (a table without outer pipes).
        if not (line.strip().startswith("|") or in_block):
            continue
        if all(re.match(r"^:?-+:?$", c.strip()) for c in cells):
            continue  # the separator row under the header
        if len(cells) < len(header):
            _fail(findings, "HPL-01", path, idx + 1,
                  "table row has %d cells, expected %d - one row per requirement: step, requirement, verdict, evidence"
                  % (len(cells), len(header)))
            continue
        rows += 1
        verdict = _plain(cells[verd_i])
        if verdict not in VERDICTS:
            _fail(findings, "HPL-02", path, idx + 1,
                  "verdict %r is not pass, fail or unresolved - those are the only verdicts"
                  % cells[verd_i].strip())
        else:
            counts[verdict] += 1
        if _names_nothing(cells[step_i]):
            _fail(findings, "HPL-03", path, idx + 1, "row names no step")
        if _names_nothing(cells[req_i]):
            _fail(findings, "HPL-03", path, idx + 1, "row names no requirement")
        ev_val = cells[ev_i].strip()
        if verdict == "pass" and _is_placeholder(ev_val, echoes=True):
            _fail(findings, "HPL-03", path, idx + 1,
                  "pass verdict with no real evidence (%r) - a claim without evidence is not a pass" % ev_val)
        elif verdict == "pass" and _is_vague(ev_val):
            _fail(findings, "HPL-03", path, idx + 1,
                  "pass verdict whose evidence names nothing (%r) - name a path, a command, a number, "
                  "a link or who did what" % ev_val)
    if not tables:
        _fail(findings, "HPL-01", path, 1,
              "no table header naming step, requirement, verdict and evidence - "
              "checks.md holds one row per requirement with those four columns"
              + (" (a table inside a code fence or an HTML comment is an example, not the table)"
                 if fenced or commented else ""))
    elif not rows and not findings:
        _fail(findings, "HPL-01", path, 1,
              "the checks table has no rows - one row per requirement; a table with no rows checks nothing")


def lint_progress(path, findings):
    """HPL-04, HPL-05: the progress.md handoff sections and bloat."""
    if not os.path.isfile(path):
        _fail(findings, "HPL-04", path, 0, "progress.md not found")
        return
    lines = _read_lines(path)
    fenced = _fenced_lines(lines)
    headings = []
    for idx, line in enumerate(lines):
        if idx in fenced:
            continue
        label = LABEL_LINE_RE.match(line)
        if re.match(r"^#{1,6}\s+", line):
            headings.append(line.lower())
        elif (idx + 1 < len(lines) and line.strip() and "|" not in line
              and re.match(r"^\s{0,3}(=+|-{2,})\s*$", lines[idx + 1])):
            headings.append(line.lower())  # a setext heading: text over ==== or ----
        elif label and len(label.group(1).split()) <= 6:
            headings.append(label.group(1).lower())
    for name, alternatives in PROGRESS_SECTIONS:
        wanted = re.compile(r"(?<![A-Za-z0-9])(?:%s)(?![A-Za-z0-9])" % "|".join(re.escape(a) for a in alternatives))
        if not any(wanted.search(text) for text in headings):
            _fail(findings, "HPL-04", path, len(lines),
                  "progress.md has no %s section - the handoff records the plan, steps done, "
                  "running and blocked, outputs with exact paths, decisions, open issues, "
                  "and the next action" % name)
    # HPL-05: a next action must be present and non-empty, and no
    # fenced block may run past MAX_FENCE_LINES lines.
    next_found = False
    for idx, line in enumerate(lines):
        lowered = line.lower()
        # Only a heading or a label line counts ("## Next action",
        # "**Next action:** ..."); a sentence that mentions the words
        # elsewhere in the file does not.
        if not re.match(r"^\s*(#{1,6}\s+|[-*+]\s+)?(\d+[.)]\s+)?[*_`]*next action", lowered):
            continue
        after = re.sub(r"^(s\b)?[#:\s*_`]*", "", lowered.split("next action", 1)[1]).strip()
        if not _is_placeholder(after):
            next_found = True
            break
        rest = lines[idx + 1:]
        for j, follow in enumerate(rest):
            s = follow.strip()
            if not s or re.match(r"^<!--.*-->$", s):
                continue
            if j == 0 and re.match(r"^(=+|-{2,})$", s):
                continue  # the underline of "Next action" written as a setext heading
            if re.match(r"^#{1,6}\s+", s):
                break  # hit next heading before any content
            if j + 1 < len(rest) and re.match(r"^(=+|-+)\s*$", rest[j + 1].strip()) and rest[j + 1].strip():
                break  # a setext heading ("Title" over "====") is the next section
            cleaned = re.sub(r"^([-*+]|\d+[.)])\s+(\[[ xX]?\]\s*)?", "", s)
            if not _is_placeholder(cleaned):
                next_found = True
            break
    if not next_found:
        _fail(findings, "HPL-05", path, len(lines),
              "progress.md names no next action - the handoff ends with the next ready step")
    fence_start = fence = None
    fence_indent = 0
    for idx, line in enumerate(lines):
        m = ANY_FENCE_RE.match(line)
        if fence is None and m:
            fence_start, fence, fence_indent = idx, m.group(2), len(m.group(1).expandtabs(4))
        elif fence is not None and m and m.group(2)[0] == fence[0] and len(m.group(2)) >= len(fence) \
                and len(m.group(1).expandtabs(4)) <= fence_indent + 3 and not line.strip().strip(fence[0]):
            length = idx - fence_start - 1
            if length > MAX_FENCE_LINES:
                _fail(findings, "HPL-05", path, fence_start + 1,
                      "fenced code block runs %d lines, past the %d-line limit - "
                      "summarise the log as paths, verdicts and evidence and keep "
                      "the raw log behind a path instead of pasting it whole"
                      % (length, MAX_FENCE_LINES))
            fence_start = fence = None
    if fence_start is not None:
        length = len(lines) - fence_start - 1
        if length > MAX_FENCE_LINES:
            _fail(findings, "HPL-05", path, fence_start + 1,
                  "unclosed fenced code block runs %d lines, past the %d-line limit - "
                  "summarise the log as paths, verdicts and evidence and keep the "
                  "raw log behind a path instead of pasting it whole"
                  % (length, MAX_FENCE_LINES))


def main(argv=None):
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(encoding="utf-8", errors="backslashreplace")
            except (OSError, ValueError):
                pass
    parser = argparse.ArgumentParser(
        description="Lint checks.md and progress.md against the harness-prompt skill format.")
    parser.add_argument("directory", nargs="?", default=".",
                        help="run directory holding checks.md and progress.md (default: current directory)")
    parser.add_argument("--checks", help="path to checks.md (overrides the directory default)")
    parser.add_argument("--progress", help="path to progress.md (overrides the directory default)")
    parser.add_argument("--json", action="store_true", help="print findings as JSON instead of text")
    args = parser.parse_args(argv)

    checks_path = args.checks or os.path.join(args.directory, "checks.md")
    progress_path = args.progress or os.path.join(args.directory, "progress.md")
    findings = []
    counts = {v: 0 for v in VERDICTS}
    try:
        lint_checks(checks_path, findings, counts)
    except Unreadable as err:
        print("cannot read: %s" % err, file=sys.stderr)
        return 2
    except OSError as err:
        print("cannot read %s: %s" % (checks_path, err.strerror or err), file=sys.stderr)
        return 2
    try:
        lint_progress(progress_path, findings)
    except Unreadable as err:
        print("cannot read: %s" % err, file=sys.stderr)
        return 2
    except OSError as err:
        print("cannot read %s: %s" % (progress_path, err.strerror or err), file=sys.stderr)
        return 2

    files_scanned = [checks_path.replace("\\", "/"), progress_path.replace("\\", "/")]
    if args.json:
        print(json.dumps({"files_scanned": files_scanned, "failed": len(findings), "verdicts": counts,
                          "findings": findings}, indent=2))
        return 1 if findings else 0
    if not findings:
        print("Files scanned (2): %s, %s" % (files_scanned[0], files_scanned[1]))
        not_done = counts["fail"] + counts["unresolved"]
        print("harness prompt lint - format OK. Rows: %d pass, %d fail, %d unresolved%s"
              % (counts["pass"], counts["fail"], counts["unresolved"],
                 " (%d row(s) are not a pass: the run is not done)" % not_done if not_done else ""))
        return 0
    print("Files scanned (2): %s, %s" % (files_scanned[0], files_scanned[1]))
    for f in findings:
        print("FAIL  %s  %s:%d  %s" % (f["id"], f["file"], f["line"], f["message"]))
    print("\n%d failed check(s)." % len(findings))
    return 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as _exc:
        sys.stderr.write(f"internal error: {type(_exc).__name__}: {_exc}\n")
        raise SystemExit(3)
