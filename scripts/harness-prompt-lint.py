#!/usr/bin/env python3
"""Lint checks.md and progress.md against the format the harness-prompt
skill requires.

The skill says checks.md holds one row per requirement — step,
requirement, verdict and evidence — with pass, fail or unresolved as
the only verdicts, and that progress.md is the single record of where
the run stands, updated after each stage with the plan, the steps
done, running and blocked, the outputs with exact paths to the current
saved files, the decisions with what changed and why, the open issues
with failures, uncertainties and blockers, and the next action as the
next ready step. Raw logs stay behind a path instead of being pasted
whole. This linter checks exactly that format and fails with
file:line when it is broken.

Pre-registered thresholds (decided here, in the linter, before any
run — not tuned to fit a file):
    MAX_FENCE_LINES = 50   a fenced code block longer than 50 lines in
                           progress.md is a raw log pasted whole, not
                           a summary with a path behind it.

Checks:
    HPL-01  checks.md exists and holds a table whose header names
            step, requirement, verdict and evidence.
    HPL-02  Every checks.md row uses pass, fail or unresolved as its
            verdict — no other verdict, no blank verdict.
    HPL-03  Every checks.md row names a step and a requirement, and a
            row with a pass verdict carries evidence. A pass without
            evidence is not a pass; a missing evidence field stays
            visible on fail and unresolved rows instead of being
            filled with a guess.
    HPL-04  progress.md exists and carries the handoff sections: the
            plan (or the review scope, for a read-only review), the
            steps done, running and blocked, the outputs with exact
            paths, the decisions, the open issues, and the next action.
    HPL-05  progress.md names a next action — the next ready step —
            and carries no fenced code block longer than
            MAX_FENCE_LINES lines.

Usage:
    python3 harness-prompt-lint.py /path/to/run/dir
    python3 harness-prompt-lint.py /path/to/run/dir --json
    python3 harness-prompt-lint.py --checks checks.md --progress progress.md

Exit code 0 means both files pass; 1 means at least one check
failed; 2 means a file could not be read. Standard library only.

What this proves: the two files follow the required shape. What it
does not prove: that the checks were actually run, that the evidence
points at a real output, or that progress.md tells the truth — the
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


def _is_placeholder(text, echoes=False):
    """True when text is empty or only a placeholder once markdown
    decoration, HTML comments and closing punctuation are taken off."""
    t = re.sub(r"<!--.*?-->", "", text, flags=re.DOTALL).strip()
    t = re.sub(r"^[\s`*_~\[\](){}<>\-]+|[\s`*_~\[\](){}<>.!?:;,\-]+$", "", t).lower()
    if not t or t in PLACEHOLDER_EVIDENCE:
        return True
    if echoes and t in VERDICT_ECHOES:
        return True
    return any(t == p or (t.startswith(p) and not (t[len(p)].isalnum() or t[len(p)] in "-_/.")) for p in PLACEHOLDER_PREFIXES)

# progress.md sections, as heading text to look for (case-insensitive,
# substring match on a heading line). The plan entry may be the review
# scope instead, because a read-only review has no plan.md.
PROGRESS_SECTIONS = (
    ("plan", ("plan", "scope")),
    ("steps", ("steps", "done", "running", "blocked")),
    ("outputs", ("outputs",)),
    ("decisions", ("decisions",)),
    ("open issues", ("open issues", "issues")),
    ("next action", ("next action",)),
)


def _fail(findings, cid, path, line, message):
    findings.append({"id": cid, "file": path, "line": line, "message": message})


def _read_lines(path):
    with open(path, "r", encoding="utf-8", errors="replace") as f:
        return f.read().splitlines()


def _split_row(line):
    """Split a Markdown table row into cells, ignoring the outer pipes."""
    cells = [c.strip() for c in line.strip().strip("|").split("|")]
    return cells


def lint_checks(path, findings):
    """HPL-01, HPL-02, HPL-03: the checks.md table."""
    if not os.path.isfile(path):
        _fail(findings, "HPL-01", path, 0, "checks.md not found")
        return
    lines = _read_lines(path)
    header_idx = None
    header = None
    for idx, line in enumerate(lines):
        cells = _split_row(line)
        lowered = [c.lower() for c in cells]
        if {"step", "requirement", "verdict", "evidence"}.issubset(set(lowered)):
            header_idx = idx
            header = lowered
            break
    if header is None:
        _fail(findings, "HPL-01", path, 1,
              "no table header naming step, requirement, verdict and evidence — "
              "checks.md holds one row per requirement with those four columns")
        return
    step_i, req_i, verd_i, ev_i = (header.index("step"), header.index("requirement"),
                                  header.index("verdict"), header.index("evidence"))
    for idx in range(header_idx + 1, len(lines)):
        line = lines[idx]
        if not line.strip().startswith("|"):
            continue
        cells = _split_row(line)
        if len(cells) < len(header):
            _fail(findings, "HPL-01", path, idx + 1,
                  "table row has %d cells, expected %d — one row per requirement: step, requirement, verdict, evidence"
                  % (len(cells), len(header)))
            continue
        if all(re.match(r"^:?-+:?$", c.strip()) for c in cells):
            continue  # the separator row under the header
        verdict = cells[verd_i].strip().lower()
        if verdict not in VERDICTS:
            _fail(findings, "HPL-02", path, idx + 1,
                  "verdict %r is not pass, fail or unresolved — those are the only verdicts"
                  % cells[verd_i].strip())
        if not cells[step_i].strip():
            _fail(findings, "HPL-03", path, idx + 1, "row names no step")
        if not cells[req_i].strip():
            _fail(findings, "HPL-03", path, idx + 1, "row names no requirement")
        ev_val = cells[ev_i].strip()
        if verdict == "pass" and _is_placeholder(ev_val, echoes=True):
            _fail(findings, "HPL-03", path, idx + 1,
                  "pass verdict with no real evidence (%r) — a claim without evidence is not a pass" % ev_val)


def lint_progress(path, findings):
    """HPL-04, HPL-05: the progress.md handoff sections and bloat."""
    if not os.path.isfile(path):
        _fail(findings, "HPL-04", path, 0, "progress.md not found")
        return
    lines = _read_lines(path)
    headings = []
    for idx, line in enumerate(lines):
        if re.match(r"^#{1,6}\s+", line):
            headings.append((idx + 1, line.lower()))
    heading_text = " ".join(text for _, text in headings)
    for name, alternatives in PROGRESS_SECTIONS:
        if not any(alt in heading_text for alt in alternatives):
            _fail(findings, "HPL-04", path, len(lines),
                  "progress.md has no %s section — the handoff records the plan, steps done, "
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
        if not re.match(r"^\s*(#{1,6}\s+|[-*+]\s+)?[*_`]*next action", lowered):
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
              "progress.md names no next action — the handoff ends with the next ready step")
    fence_start = None
    for idx, line in enumerate(lines):
        if line.strip().startswith("```"):
            if fence_start is None:
                fence_start = idx
            else:
                length = idx - fence_start - 1
                if length > MAX_FENCE_LINES:
                    _fail(findings, "HPL-05", path, fence_start + 1,
                          "fenced code block runs %d lines, past the %d-line limit — "
                          "summarise the log as paths, verdicts and evidence and keep "
                          "the raw log behind a path instead of pasting it whole"
                          % (length, MAX_FENCE_LINES))
                fence_start = None
    if fence_start is not None:
        length = len(lines) - fence_start - 1
        if length > MAX_FENCE_LINES:
            _fail(findings, "HPL-05", path, fence_start + 1,
                  "unclosed fenced code block runs %d lines, past the %d-line limit — "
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
    try:
        lint_checks(checks_path, findings)
    except OSError as err:
        print("cannot read %s: %s" % (checks_path, err), file=sys.stderr)
        return 2
    try:
        lint_progress(progress_path, findings)
    except OSError as err:
        print("cannot read %s: %s" % (progress_path, err), file=sys.stderr)
        return 2

    files_scanned = [checks_path.replace("\\", "/"), progress_path.replace("\\", "/")]
    if args.json:
        print(json.dumps({"files_scanned": files_scanned, "failed": len(findings), "findings": findings}, indent=2))
        return 1 if findings else 0
    if not findings:
        print("Files scanned (2): %s, %s" % (files_scanned[0], files_scanned[1]))
        print("harness prompt lint — %s, %s: all checks passed" % (checks_path, progress_path))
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
