#!/usr/bin/env python3
"""Executable standard for the how-to-build-a-skill skill.

Checks one skill folder against the failure modes found in four grading
rounds of this repo. Thirteen checks, SBC-01 to SBC-13:

    SBC-01  Structure: closed frontmatter, name equals the folder and the
            skill.yaml name, descriptions equal, on one line, given once
            and at most 400 characters, every code fence closed, UTF-8
            without a byte-order mark.
    SBC-02  Forbidden figures: no contradicted or unverified figure from
            the owner's drop list, in any doc or script of the skill.
    SBC-03  Restricted figures: a figure that may be quoted only with a
            caveat carries the required words on the same line.
    SBC-04  Source type: a token, cost or benchmark figure names its
            source type on the same line (independent, provider self-eval,
            vendor claim or simulation).
    SBC-05  Provenance: arXiv ids and quoted figures trace to a SOURCES.md
            entry that names the skill; a size claim about the skill's own
            file holds against a characters/4 estimate.
    SBC-06  Docs match code: every ${CLAUDE_SKILL_DIR} path, flag, check-id
            range and file named in --help exists.
    SBC-07  The gate can fail: the checker exits non-zero on a missing
            path, an empty file, an empty folder and unreadable bytes; it
            has a --self-test and a test that asserts a failing exit.
    SBC-08  Crash safety: no traceback, crash exit or Unicode error on
            non-ASCII paths and bytes under a cp1252 console; every text
            open (open, os.fdopen, read_text, write_text) names its
            encoding.
    SBC-09  Windows portability: no unguarded Unix-only import or call, no
            hard-coded temp path, no child process started as "python3".
    SBC-10  Tests and regression: every script has a test file that names
            it; with --base REV, every changed script has a changed test
            and a CHANGELOG change.
    SBC-11  Licence and attribution: every linked repo and every package a
            doc tells the reader to install has a SOURCES.md or
            THIRD_PARTY_NOTICES.md entry that states a licence.
    SBC-12  Install proof: install.py installs the skill alone, every path
            resolves in the installed copy and the installed script runs.
    SBC-13  Token rules: no instruction to paste whole logs or files or to
            shorten the user's prompt; --self-test collapses passing cases
            to a count.

Usage:
    python skill-build-check.py <skill_dir> [--repo ROOT] [--base REV]
           [--no-run] [--only IDS] [--json] [--strict] [--verbose]
           [--probe-timeout SECONDS]
    python skill-build-check.py --repo ROOT --all [same options]
    python skill-build-check.py --list-forbidden [--output FILE]
    python skill-build-check.py --self-test

SBC-06, SBC-07, SBC-08, SBC-12 and SBC-13 start the skill's own scripts
with harmless arguments (a missing path, an empty file, an empty folder, a
file of unreadable bytes, --help, --self-test). Pass --no-run for a skill
whose scripts you do not trust; the parts that need a run are then reported
as not run. A part that cannot run (no SOURCES.md, no install.py, no
--base) is reported as not run too, never as passed, and --strict fails on
it. A probed script gets a short list of environment variables and its own
process group. That is hygiene, not a sandbox: the script can still write
wherever the user can.

Nothing is passed over in silence. A file that is too large, not UTF-8 or
not a regular file fails; a folder that is a link is never entered and
fails; the folders .git, node_modules and __pycache__ are named as not
read. At most 50 findings are listed for one check in one file; the rest
are counted in one more finding.

The cp1252 console is simulated with PYTHONIOENCODING unless the checker
runs on Windows. A simulation is not a Windows run and the report says so.

Exit codes:
    0  No check failed (with --strict: none warned and none was skipped).
    1  At least one check failed.
    2  Invalid usage, a path that is not a skill folder, an unknown
       --base revision, or an unexpected internal error (fail closed, one
       clean line on stderr, never a traceback). With --all, an internal
       error in one skill is a failed finding for that skill instead, and
       the other skills are still checked.

Standard library only. Reports all paths with forward slashes.
"""

import sys

if (__name__ == "__main__" and sys.path and not getattr(sys.flags, "safe_path", False)
        and not sys.flags.isolated):
    # Started as a plain script, the folder that holds this file is first on
    # the import path, so a file there named like a standard module would be
    # imported in its place. This checker imports nothing from its own folder.
    del sys.path[0]

import argparse
import ast
import bisect
import codecs
import json
import os
import re
import shutil
import signal
import stat
import subprocess
import tempfile
import time
import unicodedata

EXIT_OK, EXIT_FAILED, EXIT_USAGE = 0, 1, 2
MAX_DESCRIPTION_CHARS = 400
SELF_SKILL = "how-to-build-a-skill"
LIST_FILE = SELF_SKILL + "/references/forbidden-figures.md"
RULED_OUT_REPO = "PrimeIntellect-ai/" + "prime-agent"
PROBE_TIMEOUT = 30
LONG_RUN_FACTOR = 10          # --self-test and install.py get ten probe timeouts
MAX_OUTPUT_BYTES = 8 * 1024 * 1024
KEPT_OUTPUT_BYTES = 512 * 1024
MAX_TEXT_BYTES = 2 * 1024 * 1024
MAX_LISTED = 50               # findings listed per check and file; the rest are counted
DOC_SUFFIXES = (".md", ".yaml", ".yml", ".txt")
MARKDOWN_SUFFIXES = (".md", ".markdown", ".mdx")
PROSE_SUFFIXES = DOC_SUFFIXES + MARKDOWN_SUFFIXES + (".rst", ".adoc", ".html", ".htm")
SCRIPT_SUFFIXES = (".mjs", ".cjs", ".js", ".ts", ".sh", ".bash", ".zsh", ".ps1", ".bat", ".cmd", ".rb")
TEXT_SUFFIXES = DOC_SUFFIXES + MARKDOWN_SUFFIXES + SCRIPT_SUFFIXES + (
    ".py", ".pyi", ".tsx", ".jsx", ".json", ".jsonl", ".toml", ".ini", ".cfg", ".rst", ".adoc", ".html",
    ".htm", ".xml", ".csv", ".tsv", ".j2", ".tmpl", ".sql", ".go", ".rs")
SKIP_DIRS = ("__pycache__", ".git", "node_modules")
SHARED_DOC_DIRS = ("docs", "prompts")
SHARED_CODE_DIRS = ("examples", "servers", ".github")

CHECKS = [
    ("SBC-01", "structure"),
    ("SBC-02", "forbidden figures"),
    ("SBC-03", "restricted figures"),
    ("SBC-04", "source type on the same line"),
    ("SBC-05", "provenance"),
    ("SBC-06", "docs match code"),
    ("SBC-07", "the gate can fail"),
    ("SBC-08", "crash safety on non-ASCII input"),
    ("SBC-09", "Windows portability"),
    ("SBC-10", "tests and regression"),
    ("SBC-11", "licence and attribution"),
    ("SBC-12", "install proof"),
    ("SBC-13", "token rules"),
]
CHECK_IDS = [cid for cid, _title in CHECKS]

PCT = r"\s?(?:%|percent\b)"
MULT = r"\s?(?:x|×)(?!\w)"
DASH = r"\s?(?:–|—|-|to)\s?"

_LINE_BREAKS = {ord(c): " " for c in "\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029"}


def split_lines(text):
    """The lines of a text. Only a newline ends a line; CRLF and a lone CR count as one."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").translate(_LINE_BREAKS).split("\n")
    if lines and lines[-1] == "":
        lines.pop()
    return lines


# --------------------------------------------------------------- figures
#
# Forbidden figures are matched on a normalised copy of the text (see
# normalise): compatibility forms folded, lower case, digits for number
# words, "%" for percent words, no thousands separators, "k" and "thousand"
# multiplied out, one kind of dash. Each rule: id, the figure as the owner's
# list names it, the verdict, a pattern for the figure, and two lists of
# context patterns that must all be found near the figure. Narrow context is
# the paragraph and the headings above it. Wide context adds the text close
# by in the same section, for a figure that is only wrong beside one name.
# One id may have several rules.

_MCP = r"\bmcps?\b|model context protocol"
_CLI = r"\bclis?\b|command[- ]line"
_TOKEN_LOOSE = r"\btok(?:en)?s?\b|\bcosts?\b|cheap|expens|overhead|context window"
_TOKEN_TIGHT = (r"\btokens\b|\btoken (?:costs?|use|usage|counts?|overhead|spend|budget|bills?|savings?)\b"
                r"|\bcosts?\b|\bcostl|cheap|expens|overhead|context window|prompt size|\bcontext\b")
_NOT_A_MULTIPLE = (r"(?!\w|\s?(?:zoom|retina|optical|magnif|speed|playback|scale|dpi|resolution|asset"
                   r"|image|lens))")
_COMPARED = (r"(?:as|the|more|fewer|less|cheaper|smaller|larger|higher|lower|bigger|costlier|costly"
             r"|expensive|difference|different|what|its|that)\b")
_MONEY = (r"[$€£¥]\s?\d|\d\s?[$€£¥]|\busd(?:\b|(?=\d))|\beur\b|\bdollars?\b|\beuros?\b|\bbucks?\b"
          r"|\d\s?cents?\b|\byen\b")
_RANGE = r"\s?(?:-|to|and|\.\.|\|)\s?"
_NUM = r"(?<![\d.])(?<!\d,)"
_END = r"(?!\d|[.,]\d)"
_NOT_UNITS = (r"(?!\s?(?:stars?|users?|downloads?|forks?|lines?|rows?|commits?|followers?|installs?|issues?"
              r"|members?|files?|tests?|ms|px|mb|kb|gb)\b)")
_LEAD = (r"(?:is|are|was|were|by|of|about|roughly|around|nearly|almost|up to|over|than|falls?|fell|drops?"
         r"|dropped|changes?)")


def multiple(n):
    """Pattern for "n times" as people write it: 4x, x4, 4-fold, 4:1, a factor of 4, 4 times as."""
    num = r"(?<![\w.,:$-])~?%d(?:\.0)?" % n
    return (r"(?:" + num + r"\s?x" + _NOT_A_MULTIPLE
            + r"|(?<![\w.])x\s?%d(?!\w|[.,]\d)" % n
            + r"|" + num + r"\s?-?\s?fold\b"
            + r"|" + num + r"\s?:\s?1(?![\d:])"
            + r"|\bfactor\s{1,3}of\s{1,3}~?%d(?!\d|[.,]\d)" % n
            + r"|" + num + r"\s?-\s?times\b"
            + r"|(?:\b" + _LEAD + r"\s{1,3}|~)" + r"%d(?:\.0)?\s{1,3}times\b" % n
            + r"|" + num + r"\s{1,3}times\s{1,3}" + _COMPARED + r")")


_F01 = ("F01", "CLI versus MCP token cost: ~114K against ~27K, about 4× cheaper",
        "contradicted; the gap had closed to about 5% by November 2026")
_F02 = ("F02", "Tool Search recomputed as 88.7%", "not the vendor's figure; quote 85% as a provider self-eval")
_F03 = ("F03", "Elastic 63.6%", "unverified; dropped")
_F05 = ("F05", "Aider ~700-token floor", "unverified; dropped")
_F06 = ("F06", "70× spread between harnesses", "unverified; dropped")
_F08 = ("F08", "Caveman v5 proxy 42.9% and 57.2%", "unverified; dropped")
_F10 = ("F10", "Compaction trigger at 70–80%", "unverified; dropped")
_F11 = ("F11", "ARC + Select 93.6%", "partially verified; mechanism only, never the figure")
_F12 = ("F12", "Selective reads ~370×", "partially verified; quote the measured pair, never the multiple")
_F13 = ("F13", "Caveman ~1,160-token overhead", "partially verified; do not quote")
_F14 = ("F14", "Progressive spec discovery 10,000–20,000 down to 455–910",
        "partially verified; direction only, never the figures")
_SAVING = r"tok|\bsav|reduc|fewer|\bcut|cheaper|\bcosts?\b|compress"

FORBIDDEN = [
    _F01 + (_NUM + r"114000\b" + _NOT_UNITS, [], [_MCP + "|" + _CLI, _TOKEN_LOOSE]),
    _F01 + (_NUM + r"27000\b" + _NOT_UNITS, [], [_MCP, _CLI, _TOKEN_LOOSE]),
    _F01 + (multiple(4) + r"|" + _NUM + r"400%"
            r"|(?<![\d.,/])1\s?/\s?4(?:th)?\s{1,3}(?:of\s{1,3})?(?:the\s{1,3})?(?:tokens?|costs?|price)\b"
            r"|\bquadrupl\w*"
            r"|\b(?:a|one)[\s-]quarter\s{1,3}(?:of\s{1,3})?(?:the\s{1,3}|its\s{1,3})?"
            r"(?:tokens?|token\s{1,3}costs?|costs?|price)\b",
            [_MCP, _CLI, _TOKEN_TIGHT], []),
    _F02 + (_NUM + r"(?:88\.70?|0\.8870?)" + _END, [], [r"tool[\s-]?search"]),
    _F02 + (_NUM + r"88\.70?%", [r"tok|\bsav|reduc|fewer|\bcut|definition"], []),
    _F03 + (_NUM + r"(?:63\.60?|0\.6360?)" + _END, [], [r"\belastic"]),
    _F03 + (_NUM + r"63\.60?%", [r"tok|\bsav|reduc|fewer|cheaper|\bcosts?\b|compress"], []),
    ("F04", "Adobe: compressing prompts harms quality", "unverified; dropped",
     r"\badobe\b(?!\s{1,3}(?:acrobat|photoshop|illustrator|pdf|reader|firefly|express|premiere|indesign"
     r"|lightroom|creative))", [],
     [r"compress|shorten|shrink|condens|squeez|trimm|minif|compact|abbreviat|truncat|shorter|terse",
      r"prompt|request|instruction"]),
    _F05 + (_NUM + r"700[\s-]{0,3}(?:(?:input|output|prompt|extra|system|base|fixed)[\s-]{1,3}){0,2}tok",
            [], [r"\baider"]),
    _F05 + (_NUM + r"700\b" + _END + _NOT_UNITS, [],
            [r"\baider", r"floor|\bminimum|baseline|\bfixed\b|overhead"]),
    _F06 + (multiple(70), [r"spread|\bgap\b"], []),
    _F06 + (multiple(70), [r"harness|framework|\bagents?\b",
                           r"tok|cost|overhead|differ|var(?:y|ies|iation)|expens|cheap|burn|wasteful|\blean"
                           r"|consum"], []),
    ("F07", "OpenClaw ~26,000 tokens", "unverified; dropped",
     _NUM + r"26000\b" + _NOT_UNITS, [], [r"open[\s-]?claw"]),
    _F08 + (_NUM + r"(?:42\.90?|57\.20?|0\.4290?|0\.5720?)" + _END, [], [r"caveman"]),
    _F08 + (_NUM + r"(?:42\.9|57\.2)0?%", [r"tok|\bsav|reduc|fewer|proxy|compress"], []),
    ("F09", "Zylos 15–30% (any Zylos figure or claim)", "unverified; dropped", r"zylos", [], []),
    _F10 + (_NUM + r"70\s?%?\s?(?:-\s?to\s?-|-|to|and|/|\.{2,3}|~)\s?80\s?%"
            r"|" + _NUM + r"70%[^\n%.]{0,30}\b80%",
            [r"compact|summari|context window|histor|conversation"], []),
    _F10 + (_NUM + r"0\.70?\s?(?:-|to|,|and)\s?0\.80?" + _END, [r"compact|context window"], []),
    _F10 + (_NUM + r"0\.70?\n[^\n]{0,40}?" + _NUM + r"0\.80?" + _END, [r"compact"], []),
    _F11 + (_NUM + r"(?:93\.60?|0\.9360?)" + _END, [], [r"\barc\b"]),
    _F11 + (_NUM + r"93\.60?%", [r"select|tok|\bsav|reduc|fewer|accura|compress"], []),
    _F12 + (multiple(370),
            [r"select|target|\bread|snapshot|tok|context|\bfind\b|full file|cheap|\bcost"], []),
    _F12 + (_NUM + r"370(?:th)?\b(?![.,]\d)", [], [r"selective|targeted", r"\bread"]),
    _F13 + (_NUM + r"1160\b" + _END + _NOT_UNITS, [], [r"caveman"]),
    _F13 + (_NUM + r"1160\b" + _END + _NOT_UNITS, [r"overhead", r"\btok"], []),
    _F14 + (_NUM + r"10000" + _RANGE + r"20000\b", [r"\bspecs?\b|discover|openapi|schema|swagger"], []),
    _F14 + (_NUM + r"455\s?(?:-|to|and|or|,|\.\.|\|)\s?910\b"
            r"|" + _NUM + r"10000\b[^\n]{0,40}?\b455\b|" + _NUM + r"20000\b[^\n]{0,40}?\b910\b",
            [r"\btok|\bspecs?\b|discover|context"], []),
    _F14 + (_NUM + r"455\b[^\n]{0,60}?\b910\b", [r"spec|discover|openapi|schema"], []),
    ("F15", "Nadir block-masking dollar savings", "simulation; the rule only, never the dollars",
     _MONEY, [r"\bnadir\b", r"mask|cach|\bblocks?\b"], []),
]
FORBIDDEN_INFO = {}
for _rule in FORBIDDEN:
    FORBIDDEN_INFO.setdefault(_rule[0], (_rule[1], _rule[2]))
FORBIDDEN_COMPILED = [(_rule[0], re.compile(_rule[3]), [re.compile(c) for c in _rule[4]],
                       [re.compile(c) for c in _rule[5]]) for _rule in FORBIDDEN]

_UNITS = ("zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen "
          "sixteen seventeen eighteen nineteen").split()
_TENS = "twenty thirty forty fifty sixty seventy eighty ninety".split()
_NUMBER = {word: value for value, word in enumerate(_UNITS)}
_NUMBER.update({word: 20 + 10 * i for i, word in enumerate(_TENS)})
_FIRST_WORD = "|".join(_UNITS[2:] + _TENS)
_ANY_WORD = "|".join(_UNITS[1:] + _TENS + ["hundred", "thousand"])
_ONE_NUMBER = r"(?:\d{1,3}(?:\.\d{1,2})?|%s)" % "|".join(_UNITS[1:] + _TENS)
_CHARS = {ord(c): "-" for c in "\u2010\u2011\u2012\u2013\u2014\u2015\u2212"}
_CHARS.update({ord(c): " " for c in "\xa0\u2007\u202f\u3000"})
_CHARS.update({ord(c): None for c in "\u200b\u200c\u200d\u2060\ufeff\xad"})    # zero-width characters and the soft hyphen
_CHARS[0xd7] = "x"
_CHARS[0xff05] = "%"
_CHARS[0x2044] = "/"


def _number_words(match):
    total = current = 0
    for word in re.split(r"[\s-]+", match.group(0)):
        if word == "hundred":
            current = max(current, 1) * 100
        elif word == "thousand":
            total += max(current, 1) * 1000
            current = 0
        elif word != "a":
            current += _NUMBER[word]
    return str(total + current)


def _times_thousand(match):
    return str(int(round(float(match.group(1)) * 1000)))


def _range_unit(match):
    first, between, second, gap, unit = match.groups()
    return first + " " + unit + between + second + gap + unit


# Every pattern is bounded: none may take time that grows with the square of
# the input, whatever the text is.
_NORMALISERS = [
    (re.compile(r"(?<=\d)_(?=\d)"), lambda m: ""),
    (re.compile(r"_"), lambda m: " "),
    (re.compile(r"\b(%s)fold\b" % _FIRST_WORD), lambda m: m.group(1) + "-fold"),
    (re.compile(r"(?<![\w.,])(%s)(\s{0,3}(?:-|to|or|and)\s{0,3})(%s)(\s{0,3})(thousand\b|k\b)"
                % (_ONE_NUMBER, _ONE_NUMBER)), _range_unit),
    (re.compile(r"\bhundred\s{1,3}and\s{1,3}(?=(?:%s)\b)" % _ANY_WORD), lambda m: "hundred "),
    (re.compile(r"\b(?:(?:%s)|(?:one|a)(?=[\s-]{1,3}(?:hundred|thousand)\b))(?:[\s-]{1,3}(?:%s))*\b"
                % (_FIRST_WORD, _ANY_WORD)), _number_words),
    (re.compile(r"(?<![\d.])(\d{1,3})\s{1,3}point\s{1,3}(\d{1,2})\b"), lambda m: "%s.%s" % m.groups()),
    (re.compile(r"(?<=\d)\s{0,3}-?\s{0,3}(?:per[\s-]?cent|pct)\b"), lambda m: "%"),
    (re.compile(r"(?<=\d)\s{1,3}%"), lambda m: "%"),
    (re.compile(r"(?<![\d.])(?<!\d,)(\d{1,9}),(\d{1,2})%"), lambda m: "%s.%s%%" % m.groups()),
    (re.compile(r"(?<![\d.])(?<!\d,)(\d{1,9}(?:\.\d{1,3})?)\s{0,3}thousand\b"), _times_thousand),
    (re.compile(r"(?<![\d.])(?<!\d,)(\d{1,9}(?:\.\d{1,3})?)\s?k\b"), _times_thousand),
    (re.compile(r"(?<![\d.])(?<!\d,)([1-9]\d{0,2})((?:[., ]\d{3}){1,4})(?!\d)"),
     lambda m: m.group(1) + re.sub(r"[., ]", "", m.group(2))),
]


HEADING_RE = re.compile(r"\s{0,3}(#{1,6})\s")
CONTEXT_SPAN = 1500
WIDE_SPAN = 600
_BLANK_LINE_RE = re.compile(r"\n[ \t]*\n")
_DIGIT_RE = re.compile(r"\d")


def normalise(text):
    """The text as the forbidden rules read it. Every line keeps its line number."""
    text = unicodedata.normalize("NFKC", "\n".join(split_lines(text))).lower().translate(_CHARS)

    def keep_lines(match, replace):
        new = replace(match)
        return new + "\n" * (match.group(0).count("\n") - new.count("\n"))
    for pattern, replace in _NORMALISERS:
        text = pattern.sub(lambda m, replace=replace: keep_lines(m, replace), text)
    return text


class _Layout:
    """Where the lines, paragraphs and headings of a normalised text are."""

    def __init__(self, text, markdown):
        self.text = text
        lines = text.split("\n")
        self.starts = []
        at = 0
        for line in lines:
            self.starts.append(at)
            at += len(line) + 1
        self.end = len(text)
        count = len(lines)
        self.first = [0] * count          # first line of the paragraph a line is in
        self.last = [0] * count           # the line after that paragraph
        self.heading_lines = []
        self.parent = []                  # for each heading, the heading it sits under, or -1
        levels, open_levels = [], []
        start = 0
        while start < count:
            if not lines[start].strip():
                self.first[start], self.last[start] = start, start + 1
                start += 1
                continue
            end = start
            while end < count and lines[end].strip():
                end += 1
            for line in range(start, end):
                self.first[line], self.last[line] = start, end
            heading = HEADING_RE.match(lines[start]) if markdown else None
            if heading:
                level = len(heading.group(1))
                while open_levels and levels[open_levels[-1]] >= level:
                    open_levels.pop()
                self.parent.append(open_levels[-1] if open_levels else -1)
                open_levels.append(len(self.heading_lines))
                self.heading_lines.append(start)
                levels.append(level)
            start = end
        self.found = {}

    def offset(self, line):
        return self.starts[line] if line < len(self.starts) else self.end

    def line_of(self, position):
        return bisect.bisect_right(self.starts, position) - 1

    def ranges(self, match):
        """(narrow, wide) lists of character ranges that give a match its context."""
        line = self.line_of(match.start())
        low, high = self.offset(self.first[line]), self.offset(self.last[line])
        if high - low > 2 * CONTEXT_SPAN:
            low, high = max(low, match.start() - CONTEXT_SPAN), min(high, match.end() + CONTEXT_SPAN)
        narrow = [(low, high)]
        heading = bisect.bisect_right(self.heading_lines, line) - 1
        section_low = self.offset(self.heading_lines[heading]) if heading >= 0 else 0
        section_high = (self.offset(self.heading_lines[heading + 1])
                        if heading + 1 < len(self.heading_lines) else self.end)
        while heading >= 0:
            at = self.heading_lines[heading]
            narrow.append((self.offset(at), self.offset(at + 1)))
            heading = self.parent[heading]
        wide = narrow + [(max(section_low, match.start() - WIDE_SPAN), min(section_high, match.end() + WIDE_SPAN))]
        return narrow, wide

    def has(self, pattern, ranges):
        positions = self.found.get(pattern)
        if positions is None:
            positions = self.found[pattern] = [m.start() for m in pattern.finditer(self.text)]
        for low, high in ranges:
            at = bisect.bisect_left(positions, low)
            if at < len(positions) and positions[at] < high:
                return True
        return False


def scan_forbidden(text, markdown=True):
    """[(line number, rule id)] for every forbidden figure in the text, in line order."""
    layout = _Layout(normalise(text), markdown)
    hits = set()
    for fid, pattern, narrow, wide in FORBIDDEN_COMPILED:
        for match in pattern.finditer(layout.text):
            found = match.group(0)
            if "\n" in found and _BLANK_LINE_RE.search(found):
                continue
            if narrow or wide:
                near, far = layout.ranges(match)
                if not (all(layout.has(context, near) for context in narrow)
                        and all(layout.has(context, far) for context in wide)):
                    continue
            digit = _DIGIT_RE.search(found)
            hits.add((layout.line_of(match.start() + (digit.start() if digit else 0)) + 1, fid))
    return sorted(hits)


VENDOR = [r"vendor claim|provider self-eval|vendor self-eval|author self-eval"]

# Each restricted rule: id, the figure, the pattern that finds it on a
# line, context patterns for the same line, the groups of words the line
# must hold (one match per group), the words to say in the finding, and
# the names one of which the SOURCES.md entry must hold.

RESTRICTED = [
    ("R01", "Manus input to output about 100:1", r"(?<![\d.])(?<!\d,)100\s?:\s?1\b(?!\d)",
     [r"manus|tokens?\b|input[^.;]{0,30}output|output[^.;]{0,30}input"], [r"manus", r"vendor claim"],
     "name Manus and \"vendor claim\"; it is Manus's own figure, not independent", ["manus"]),
    ("R02", "Code execution with MCP 98.7%", r"(?<![\d.])98\.7" + PCT,
     [r"code execution|code mode|tokens?\b|150,000|\bcontext\b|fewer|reduc|\bsav|\bcut"],
     [VENDOR[0], r"one (?:worked |illustrative )?(?:example|workflow)|single example|not a benchmark"],
     "a vendor label and the one-example caveat", ["anthropic"]),
    ("R03", "LLMLingua 20×", r"(?<![\d.])(?<!\d,)20" + MULT,
     [r"llmlingua", r"compress|tok|prompt|ratio|smaller|shorter"],
     [r"up to"], "\"up to\"; never on code or user prompts", ["llmlingua"]),
    ("R04", "Caveman 8.5%", r"(?<![\d.])8\.5" + PCT, [r"caveman|terse|tokens?\b|brevity"],
     [r"jetbrains"], "\"JetBrains reports 8.5%\"", ["jetbrains"]),
    ("R05", "Caveman 65%", r"(?<![\d.])65" + PCT, [r"caveman"],
     [r"8\.5", r"claim"], "the claimed figure next to the measured 8.5%", ["jetbrains", "caveman"]),
    ("R06", "Anthropic context editing 84%", r"(?<![\d.])84" + PCT, [r"context[- ]editing"],
     VENDOR, "\"provider self-eval\"", ["anthropic"]),
    ("R07", "Tool Search 85%", r"(?<![\d.])85" + PCT,
     [r"tool search", r"tokens?\b|definition|\bcontext\b|reduc|fewer|\bless\b|\bsav|\bcut"],
     VENDOR, "\"provider self-eval\"", ["anthropic"]),
    ("R08", "Programmatic tool calling 37%", r"(?<![\d.])37" + PCT,
     [r"programmatic|tool[- ]call"], VENDOR, "\"provider self-eval\"", ["anthropic"]),
    ("R09", "Cache discounts 50–97%", r"(?<![\d.])50" + DASH + r"97" + PCT,
     [r"cach|discount|pric|token|cost|cheap|input"],
     [r"provider pricing"], "\"provider pricing\"; never a skill saving", []),
    ("R10", "Morph Compact 50–70%", r"(?<![\d.])50" + DASH + r"70" + PCT, [r"morph"],
     VENDOR, "\"vendor claim\"", ["morph"]),
    ("R11", "OpenHands condenser up to 2×",
     r"(?<![\d.])(?<!\d,)2" + MULT + r"(?!\s(?:zoom|retina|optical|magnif|asset|image|lens|scale|dpi"
     r"|resolution|speed|playback))", [r"openhands"],
     [r"up to", VENDOR[0]], "\"up to\" and \"vendor claim\"", ["openhands"]),
    ("R12", "Factory.ai 3.70 against 3.44 and 3.35", r"(?<![\d.])3\.(?:70|44|35)\b",
     [r"factory", r"scor|eval|compress|summar|rat(?:ed|ing)|quality|handoff|probe"],
     VENDOR, "\"vendor self-eval\"", ["factory"]),
    ("R13", "Observation masking about 53%", r"(?<![\d.])5[03]" + PCT,
     [r"mask", r"observation|tool (?:output|result)|\bcosts?\b|solve|summar|agent"],
     [r"jetbrains", r"\bindependent"], "JetBrains and \"independent\"; a harness feature, never a skill saving",
     ["jetbrains", "2508.21433"]),
    ("R14", "Aider diffs 20% to 61%", r"(?<![\d.])61" + PCT, [r"aider"],
     VENDOR, "\"vendor self-eval\" (Aider's own benchmark)", ["aider"]),
    ("R15", "Chain-of-Draft 68–92.4% fewer output tokens, 80% on GSM8K",
     r"(?<![\d.])(?:68|80|92\.4)" + PCT,
     [r"chain[- ]of[- ]draft|\bcod\b", r"tok|draft|reason|accura|gsm8k|math|few-shot|zero-shot|output"],
     [r"few-shot", r"\bindependent"], "\"few-shot\" and \"independent\"; math and logic only",
     ["2502.18600", "chain-of-draft", "chain of draft"]),
    ("R16", "Multi-CoD +24.5 pp", r"(?<![\d.])24\.5\s?(?:pp\b|%|percentage points?\b|points?\b)",
     [r"cod\b|draft|swe-bench"],
     [r"\bindependent"], "\"independent\"; a reliability fix, not a saving", ["2509.25243", "multi-cod"]),
    ("R17", "TALE-EP 67%", r"(?<![\d.])67" + PCT, [r"\btale(?:-ep)?\b", r"tok|budget|reason|output|math"],
     [r"math", r"\bindependent"], "\"math\" and \"independent\"", ["tale"]),
    ("R18", "Selective reads 43,445 against 340", r"(?<![\d.])(?<!\d,)43,?445\b", [],
     [r"(?<![\d.])(?<!\d,)340\b", r"\bindependent"], "the measured pair with \"independent\"", ["43,445"]),
    ("R19", "Ponytail and RTK cost figures", r"\d" + PCT,
     [r"\bponytail\b|\brtk\b", r"cost|tok|cheap|expens|effort|\bsav|spend"],
     [r"jetbrains"], "JetBrains as the source", ["jetbrains"]),
]

ONE_EXAMPLE_LABEL = [rule[1] for rule in RESTRICTED if rule[0] == "R02"][0]
SOURCE_TYPE_RE = re.compile(
    r"provider self-eval|vendor claim|vendor self-eval|author self-eval|provider pricing"
    r"|\bsimulat(?:ion|ed)\b|own measurement", re.I)
INDEPENDENT_RE = re.compile(r"\bindependent(?:ly)?\b", re.I)
NEGATION_BEFORE_RE = re.compile(
    r"\b(?:no|not|non|never|without|lacks?|isn't|aren't|wasn't)\b[\s\w-]{0,14}$", re.I)
# A line with one of these words is never judged: it says itself that the figure is no claim.
NON_CLAIM_RE = re.compile(
    r"\billustrative\b|\bhypothetical\b|worked example|own setting"
    r"|\b(?:never|do not|don't|cannot|must not)\s+(?:claim|quote|promise|say|write)\b", re.I)
# These words excuse a figure only when no saving is stated right beside it.
WEAK_NON_CLAIM_RE = re.compile(
    r"\bthreshold\b|\bbudget\b|\blimit\b|\bdefault\b|\bzoom|\bopacity\b|\bwidth\b|\bheight\b|\bcontrast\b"
    r"|\bno more than\b|\bat most\b|\bat least\b"
    r"|\b(?:if|when|unless|until|once|while)\b[^.;]{0,40}\b(?:more than|less than|fewer than|over|under"
    r"|above|below|exceeds?|at least|at most|reach(?:es)?)\b"
    r"|\b(?:if|when|unless|until|once|while)\s+~?\d", re.I)
SAVING_BEFORE_RE = re.compile(
    r"\b(?:sav\w*|cuts?|cutting|reduc\w*|shrinks?|shrank|shrunk|drop\w*|fell|compress\w*|trim\w*)"
    r"(?:\W+\w+){0,3}\W*$", re.I)
SAVING_AFTER_RE = re.compile(
    r"(?:\W*\w+){0,2}\W*\b(?:fewer|less|cheaper|smaller|lower|savings?|reduction|cut)\b", re.I)
_FIGURE = r"\d{1,12}(?:\.\d{1,6})?"
_TIMES_OF = r"(?:as|more|fewer|less|cheaper|smaller|larger|bigger|faster|slower|the|lower|higher|its|that|what)"
PERCENT_RE = re.compile(
    r"(?<![\w.])" + _FIGURE + r"\s?(?:%|percent\b|pp\b|percentage points?\b"
    r"|points?\s(?:fewer|more|higher|lower|better|worse)\b)", re.I)
MULTIPLE_RE = re.compile(
    r"(?<![\w.])\d{1,12}(?:[.,]\d{1,6})?\s?(?:x|×)(?!\w|\s(?:zoom|retina|optical|magnif|asset|image|lens"
    r"|scale|dpi|resolution|speed|playback))"
    r"|(?<![\w.])" + _FIGURE + r"[- ]?fold\b"
    r"|(?<![\w.])" + _FIGURE + r"[- ]?times\s" + _TIMES_OF + r"\b"
    r"|\b(?:by|of|fell|falls|drops?|dropped)\s" + _FIGURE + r"[- ]?times\b", re.I)
RATIO_RE = re.compile(r"(?<![\w.:])" + _FIGURE + r"\s?:\s?1\b(?![\d:])")
TOKEN_PAIR_RE = re.compile(
    r"(?<![\w.,])(\d[\d,.]{0,20}\s?[km]?)\s?(?:to|→|->|–|-)\s?~?(\d[\d,.]{0,20}\s?[km]?)\s+tokens?\b", re.I)
TOKEN_COUNT_RE = re.compile(
    r"(?<![\w.,])(\d[\d,.]{0,20}\s?[km]?)\s+(fewer\s+|less\s+)?tokens?\b", re.I)
TOKEN_LIMIT_BEFORE_RE = re.compile(
    r"\b(?:at|to|under|below|above|over|after|within|beyond|past|every|per|than|of)\s+(?:about\s+|roughly\s+|~\s?)?$", re.I)
TOKEN_CONTEXT_RE = re.compile(
    r"\btokens?\b|\bcontext\b|\bprompts?\b|\bcosts?\b|\bcheaper\b|\bsavings?\b|\bspend\b|compress", re.I)
RESULT_CONTEXT_RE = re.compile(
    r"benchmark|accuracy|solve rate|success rate|pass rate|\bscores?\b|\bswe-bench\b|\bgsm8k\b|\bevals?\b",
    re.I)
# A claim is one of these words anywhere on the line, or a comparative next to the figure.
CLAIM_WORD_RE = re.compile(
    r"\bsav|\bcut(?!\s?-?off)|reduc|shr[aiu]nk|\bdrop|\bfell\b|compress|increas|improv|\bgain|overhead"
    r"|\bremoved\b"
    r"|dominat|→|->|measured|\breports?\b|\bfound\b|\bclaims?\b|\brais|\bbeat|outperform|\bscored\b"
    r"|\bversus\b|\bvs\b", re.I)
_COMPARATIVE = r"\b(?:fewer|less|lower|cheaper|smaller|faster|more|higher|larger)\b"
COMPARATIVE_BEFORE_RE = re.compile(_COMPARATIVE + r"(?:\W+\w+){0,3}\W*$", re.I)
COMPARATIVE_AFTER_RE = re.compile(r"(?:\W*\w+){0,3}\W*" + _COMPARATIVE, re.I)
COMPARATIVE_IN_RE = re.compile(_COMPARATIVE + r"|\b(?:better|worse)\b", re.I)    # "59 points fewer"
NEAR_CHARS = 48               # how far "next to the figure" reaches, in characters
PAIR_CLAIM_RE = re.compile(r"→|->|\bsav|\bcut(?!\s?-?off)|reduc|shr[aiu]nk|\bfell\b|\bdrop", re.I)
PAIR_FROM_RE = re.compile(r"\bfrom\b", re.I)
PAIR_GROWTH_RE = re.compile(r"\bgrew\b|\bgrows?\b|\brose\b|balloon|bloat|\bswell|\bclimb|\bjump", re.I)

ARXIV_RE = re.compile(r"arxiv(?:\.org/(?:abs|pdf)/|[:\s]\s?)(\d{4}\.\d{4,5})", re.I)
PLAIN_SCRIPT_RE = re.compile(
    r"(?<![\w/.}-])((?:scripts|examples|bin|tools)/[\w./-]{0,200}?\w\.(?:py|mjs|cjs|js|ts|sh|bash|ps1))"
    r"(?![\w-])")
RUN_BEFORE_RE = re.compile(r"\b(?:python[\d.]*|py)(?:\.exe)?\s+(?:-\w+\s+)*[\"']?$", re.I)
PLAIN_RUN_RE = re.compile(r"\b(?:python[\d.]*|py|node|bash|sh)(?:\.exe)?\s+(?:-\w+\s+)*[\"']?$", re.I)
RUNS_AT_IMPORT_RE = re.compile(r"^(?:sys\.exit\(|raise SystemExit\(|main\(\))", re.M)
BLOCK_SCALAR_RE = re.compile(r"^[>|][+-]?\d?$")
REF_RE = re.compile(r"\$\{CLAUDE_SKILL_DIR\}/([^\s\"'`<>()\[\]{}|,;]+)(<?)")
REF_TRAILING = ".:"
FLAG_RE = re.compile(r"(?<![\w-])(--[a-z][a-z0-9-]*)")
CODE_SPAN_RE = re.compile(r"`([^`]+)`")
ID_RANGE_RE = re.compile(
    r"\b([A-Z]{2,6})-(\d{2,3})\s?(?:to|through|–|—|-|\.\.\.?|…)\s?\1-(\d{2,3})\b")
SINGLE_ID_RE = re.compile(r"(?<![\w-])([A-Z]{2,6})-(\d{2,3})(?![\w-])")
HELP_PATH_RE = re.compile(r"(?<![\w/.-])((?:scripts|examples|references)/[\w./-]{0,200}\w\.\w{1,12})")
SIZE_CLAIM_RE = re.compile(r"\b(?:under|below|at most|within)\s+~?(\d[\d,]{0,11})\s+tokens\b", re.I)
SELF_WORD_RE = re.compile(r"\bthis (?:file|skill)\b|\bSKILL\.md\b", re.I)
GITHUB_RE = re.compile(r"(?:github\.com|gitlab\.com|bitbucket\.org|codeberg\.org)/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+)")
INSTALL_RE = re.compile(
    r"\b(pip3?|pipx|uv pip|uv tool|npm|pnpm|yarn|cargo|brew|go|gem|apt-get|apt|dnf|yum|conda|mamba|choco|winget"
    r"|scoop|apk)\s+(install|add|i)\s+([^`\n;&|]+)"
    r"|\b(npx|uvx|pipx run)\s+([^`\n;&|]+)"
    r"|\b(docker)\s+(pull)\s+([^`\n;&|]+)")
# An installer fetched from the web and piped straight into a shell. The host is what gets checked.
PIPED_INSTALL_RE = re.compile(
    r"\b(?:curl|wget)\b[^`\n|]{0,200}?https?://([A-Za-z0-9.-]+)[^`\n|]*\|\s*(?:sudo\s+)?(?:ba|z|da)?sh\b"
    r"|\b(?:iwr|irm|Invoke-WebRequest|Invoke-RestMethod)\b[^`\n|]{0,200}?https?://([A-Za-z0-9.-]+)[^`\n|]*\|\s*iex\b",
    re.I)
INSTALL_WORD_RE = re.compile(
    r"\binstall\w*|\brequires?\b|\bneeds?\b|\bprerequisites?\b|\bdepend\w*|\bset ?up\b", re.I)
# Hosts reserved for documentation: a command that points at one is an example.
DOC_HOST_RE = re.compile(r"\b[\w.-]+\.(?:example|invalid|test)\b|\bexample\.(?:com|org|net)\b", re.I)
# A licence statement, not a licence name in passing ("MIT researchers", "Apache Kafka").
_LICENCE_NAMES = r"(?:MIT|BSD|ISC|PSF|zlib|EPL|Apache|MPL)"
LICENCE_RE = re.compile(
    r"\bApache[- ](?:License[ ,]*)?(?:Version )?2(?:\.0)?\b|\bBSD-[0-4]-Clause\b|\bMPL[- ]?2\.0\b"
    r"|\bL?GPL(?:[- v]?[23])|\bAGPL|\bCC[- ]BY|\bCC0\b|\bUnlicense\b|Python Software Foundation"
    r"|public domain|\bproprietary\b|\bcommercial (?:licen[cs]e|product|software|terms)"
    r"|\b" + _LICENCE_NAMES + r"\b(?:[- ]\d(?:\.\d)?)?[\s,-]*(?:[Ll]icen[cs]e\w*|notice)"
    r"|[Ll]icen[cs]e\w*:?\s+(?:is\s+|under\s+(?:the\s+)?)?" + _LICENCE_NAMES + r"\b"
    r"|\(" + _LICENCE_NAMES + r"\s*[;,)]|(?:—|–|:)\s*" + _LICENCE_NAMES + r"\s*[,;.]")
NO_LICENCE_RE = re.compile(
    r"NOASSERTION|\bno licen[cs]e\b|\bunlicensed\b|without a licen[cs]e|licen[cs]e:? (?:none|unknown)", re.I)
NO_COPY_RE = re.compile(r"copies no code|no code (?:is |was )?copied|nothing (?:is |was )?copied", re.I)
MAIN_GUARD_RE = re.compile(r"if\s+__name__\s*==\s*[\"']__main__[\"']")
FAIL_EXIT_ASSERT_RE = re.compile(
    r"returncode[^\n]{0,200}\b[123]\b|assertNotEqual\([^\n]{0,200}(?:returncode|code)"
    r"|\b(?:rc|code|status|exit_code)\b[^\n]{0,200}[,=]\s*[123]\b|SystemExit|EXIT_FAIL")
UNIX_ONLY_MODULES = {"fcntl", "pwd", "grp", "resource", "termios", "tty", "pty", "posix", "syslog"}
UNIX_ONLY_ATTRS = {
    "os": {"fork", "getuid", "geteuid", "getgid", "getegid", "chown", "killpg", "setsid", "mkfifo",
           "getpgid", "setuid", "setgid", "uname"},
    "signal": {"SIGKILL", "SIGALRM", "SIGHUP", "SIGUSR1", "SIGUSR2", "SIGSTOP", "alarm"},
}
TEMP_LITERAL_RE = re.compile(r"^/(?:tmp|var/tmp)(?:/|$)|^/dev/null$")
PYTHON_NAMES = {"python3", "python", "python2"}
NEGATED_RE = re.compile(
    r"\b(?:never|not|don't|doesn't|do not|does not|no|avoid|without|instead of|rather than|refuse|forbid)\b"
    r"[^.!?;:]*$", re.I)
TOKEN_RULE_PATTERNS = [
    (re.compile(r"\b(?:paste|include|print|dump|output|return|send|show|attach|quote)\b[^.!?]{0,40}"
                r"\b(?:full|entire|whole|complete)\b[^.!?]{0,30}\b(?:logs?|files?|output|snapshot"
                r"|transcript|history|page|diff)\b", re.I),
     "tells the agent to put a whole log, file or output into the chat",
     "say which slice to read or return, and where the full output is saved"),
    (re.compile(r"\bread\b[^.!?]{0,20}\b(?:whole|entire|full)\b[^.!?]{0,20}\b(?:file|repo|repository"
                r"|codebase|snapshot)\b", re.I),
     "tells the agent to read a whole file or repo",
     "name a search, a line range or a targeted lookup"),
    (re.compile(r"\b(?:compress|shorten|abbreviate|paraphrase|summari[sz]e)\b[^.!?]{0,25}\buser'?s?\s+"
                r"(?:prompt|message|request|words)\b", re.I),
     "tells the agent to shorten the user's prompt",
     "leave the user's words as they are; brevity is for the agent's own chat"),
    (re.compile(r"\b(?:rewrite|reprint|re-emit|output|emit)\b[^.!?]{0,20}\b(?:whole|entire|full)\b"
                r"[^.!?]{0,10}\bfile\b", re.I),
     "tells the agent to output a whole file where a diff would do",
     "ask for a minimal diff"),
    (re.compile(r"\b(?:echo|print|paste|show|repeat|send|return)\b[^.!?]{0,20}\b(?:every|each|all)\s+lines?\b"
                r"[^.!?]{0,30}\b(?:logs?|output|file|transcript|trace)\b", re.I),
     "tells the agent to put a whole log, file or output into the chat",
     "say which slice to read or return, and where the full output is saved"),
    (re.compile(r"\b(?:print|show|output|paste|send|emit)\b[^.!?]{0,15}\bfile\b[^.!?]{0,20}"
                r"\b(?:again|from top to bottom|in full|top to bottom)\b", re.I),
     "tells the agent to output a whole file where a diff would do",
     "ask for a minimal diff"),
]
PASS_LINE_RE = re.compile(r"^\s*(?:(?:PASS|OK|ok|passed)\b|✓|✔|\[x\])")
PLATFORM_GUARD_RE = re.compile(r"hasattr|platform|attr='name'|win32|'nt'|posix|importerror")


class UsageError(Exception):
    """A problem with the command line or a path; exit 2 with one line."""


# ----------------------------------------------------------------- reading

def posix(path):
    return path.replace("\\", "/")


def rel_to(path, root):
    try:
        rel = os.path.relpath(path, root)
    except ValueError:
        rel = path
    if rel.startswith(".."):
        rel = path
    return posix(rel)


def read_bytes(path):
    with open(path, "rb") as handle:
        return handle.read()


def decode(data):
    """(text, problem). problem is None, "bom" or "not-utf8"."""
    problem = None
    if data.startswith(b"\xef\xbb\xbf"):
        problem = "bom"
        data = data[3:]
    try:
        return data.decode("utf-8"), problem
    except UnicodeDecodeError:
        return None, "not-utf8"


def read_text(path):
    """(text, problem) for one file.

    problem is None, "bom", "not-utf8", "binary", "not-a-file", "unreadable" or "too-large". Only a regular
    file is opened, so a named pipe or a device in the folder cannot hang the run. "binary" is the one
    problem that is not reported: a file with no text suffix whose first 8 KB are not UTF-8 text.
    """
    try:
        info = os.stat(path)
    except (OSError, ValueError):
        return None, "unreadable"
    if not stat.S_ISREG(info.st_mode):
        return None, "not-a-file"
    known = path.lower().endswith(TEXT_SUFFIXES)
    try:
        with open(path, "rb") as handle:
            head = handle.read(8192)
            if not known:
                # A file with no known text suffix is text unless its first bytes say otherwise.
                if head.startswith((codecs.BOM_UTF16_LE, codecs.BOM_UTF16_BE)):
                    return None, "not-utf8"
                if head.count(b"\x00") * 100 > len(head):
                    return None, "binary"
                try:
                    codecs.getincrementaldecoder("utf-8")().decode(head)
                except UnicodeDecodeError:
                    return None, "binary"
            if info.st_size > MAX_TEXT_BYTES:
                return None, "too-large"
            data = head + handle.read(MAX_TEXT_BYTES)
    except OSError:
        return None, "unreadable"
    return decode(data)


FENCE_RE = re.compile(r"(`{3,}|~{3,})(.*)$")


class Doc:
    """One text file, split into lines, with the lines inside a Markdown fence marked."""

    def __init__(self, path, rel, text, markdown):
        self.path = path
        self.rel = rel
        self.text = text
        self.markdown = markdown
        self.lines = split_lines(text)
        self.fenced = [False] * len(self.lines)
        self.open_fence = 0     # the line of a fence that is never closed, or 0
        if not markdown:
            return
        fence, opened = None, 0
        for i, line in enumerate(self.lines):
            run = FENCE_RE.match(line.lstrip())
            if fence is None:
                if run and not (run.group(1)[0] == "`" and "`" in run.group(2)):
                    fence, opened = run.group(1), i + 1
                    self.fenced[i] = True
            else:
                self.fenced[i] = True
                # A fence closes on a run of the same character, at least as long, with nothing after it.
                if (run and run.group(1)[0] == fence[0] and len(run.group(1)) >= len(fence)
                        and not run.group(2).strip()):
                    fence = None
        if fence is not None:
            self.open_fence = opened


def is_prose(path):
    """True for a file the label checks read: a document suffix, or a name with no suffix at all."""
    name = os.path.basename(path).lower()
    return name.endswith(PROSE_SUFFIXES) or "." not in name


def load_doc(path, root, problems=None):
    """The file as a Doc, or None. A file that should have been read and was not goes into problems."""
    text, problem = read_text(path)
    if problems is not None and problem not in (None, "binary"):
        entry = (rel_to(path, root), problem)
        if entry not in problems:
            problems.append(entry)
    if text is None:
        return None
    return Doc(path, rel_to(path, root), text, path.lower().endswith(MARKDOWN_SUFFIXES))


def is_link(path):
    """True for a symbolic link and, where Python can tell, a Windows junction."""
    return os.path.islink(path) or getattr(os.path, "isjunction", lambda _path: False)(path)


def linked_part(base, parts):
    """The first folder on the way from base through parts that is a link, or None."""
    path = base
    for part in parts:
        path = os.path.join(path, part)
        if is_link(path):
            return path
    return None


def walk_files(folder, suffixes=None, problems=None, root=None):
    """Every file under the folder, or those with one of the suffixes (matched in any letter case).

    Three kinds of folder are never read, and each goes into problems so that the report names it: a
    folder that is a link, a folder that cannot be listed, and a folder named in SKIP_DIRS."""
    found = []

    def note(path, problem):
        if problems is not None:
            entry = (rel_to(path, root) if root else posix(path), problem)
            if entry not in problems:
                problems.append(entry)

    for base, dirs, files in os.walk(folder, onerror=lambda exc: note(exc.filename or folder, "unreadable-folder")):
        kept = []
        for name in sorted(dirs):
            path = os.path.join(base, name)
            if is_link(path):
                note(path, "linked-folder")
            elif name in SKIP_DIRS:
                note(path, "skipped-folder")
            else:
                kept.append(name)
        dirs[:] = kept
        for name in sorted(files):
            if suffixes is None or name.lower().endswith(suffixes):
                found.append(os.path.join(base, name))
    return found


def name_on_disk(path):
    """The folder's name as the disk spells it; Windows and macOS open a name typed in any letter case."""
    parent, name = os.path.split(os.path.normpath(os.path.abspath(path)))
    try:
        names = os.listdir(parent)
    except OSError:
        return name
    if name in names:
        return name
    same = [entry for entry in names if entry.lower() == name.lower()]
    return same[0] if len(same) == 1 else name


def has_entry(folder, name):
    """True when the folder holds an entry spelled exactly like name."""
    try:
        return name in os.listdir(folder)
    except OSError:
        return False


_SELF = {}


def is_this_checker(path):
    """True for this file, reached by any path, and for a byte-for-byte copy of it."""
    if path not in _SELF:
        own = os.path.abspath(__file__)
        try:
            same = os.path.samefile(path, own)
        except (OSError, ValueError, AttributeError):
            same = False
        if not same:
            try:
                same = os.path.getsize(path) == os.path.getsize(own) and read_bytes(path) == read_bytes(own)
            except OSError:
                same = False
        _SELF[path] = same
    return _SELF[path]


def parse(source):
    """The syntax tree, or None when Python cannot build one."""
    try:
        return ast.parse(source)
    except (SyntaxError, ValueError, RecursionError, MemoryError):
        return None


def frontmatter(lines):
    if not lines or lines[0] != "---":
        return None
    for i in range(1, len(lines)):
        if lines[i] == "---":
            return lines[1:i]
    return None


def top_values(lines, key):
    """[(index, value)] for every top-level "key:" line."""
    prefix = key + ":"
    found = []
    for index, line in enumerate(lines):
        if line.startswith(prefix):
            value = line[len(prefix):].strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in "\"'":
                value = value[1:-1]
            found.append((index, value))
    return found


def top_value(lines, key):
    found = top_values(lines, key)
    return found[0][1] if found else None


def runs_on(lines, index):
    """True when the value on this line carries on over the next line."""
    return (bool(lines[index].split(":", 1)[1].strip()) and index + 1 < len(lines)
            and lines[index + 1][:1] in (" ", "\t") and bool(lines[index + 1].strip()))


def unsafe_ref(ref):
    """True for a path that could leave the folder it is joined to."""
    parts = re.split(r"[\\/]", ref)
    return ref[:1] in ("/", "\\") or ".." in parts or re.match(r"[A-Za-z]:", ref) is not None


def split_entries(text, heading_split=False):
    """SOURCES.md entries: a top-level "- " bullet and its continuation lines."""
    entries, current = [], []
    for line in split_lines(text):
        starts = line.startswith("## ") if heading_split else line.startswith("- ")
        if starts or (not heading_split and line.startswith("#")):
            if current:
                entries.append("\n".join(current))
            current = [line] if starts else []
        elif current:
            current.append(line)
    if current:
        entries.append("\n".join(current))
    return entries


# ----------------------------------------------------------------- context

_CONTROL_RE = re.compile(r"[\x00-\x08\x0a-\x1f\x7f-\x9f\u2028\u2029]")


def one_line(text, tabs=False):
    """The text with every control character written as \\xNN, so that it stays on one report line."""
    text = _CONTROL_RE.sub(lambda m: "\\x%02x" % ord(m.group(0)), text)
    return text if tabs else text.replace("\t", "\\x09")


class Report:
    def __init__(self):
        self.findings = []
        self.notes = {cid: [] for cid in CHECK_IDS}
        self.skipped = set()
        self.scanned = set()
        self._seen = set()

    def add(self, cid, severity, file, line, message, evidence="", remediation=""):
        file, message = one_line(file), one_line(message)
        evidence, remediation = one_line(evidence.strip(), tabs=True), one_line(remediation)
        key = (cid, severity, file, line, message)
        if key in self._seen:
            return
        self._seen.add(key)
        self.findings.append({
            "id": cid, "severity": severity, "file": file, "line": line, "message": message,
            "evidence": evidence.strip()[:240], "remediation": remediation,
        })

    def skip(self, cid, note):
        note = one_line(note)
        self.skipped.add(cid)
        if note not in self.notes[cid]:
            self.notes[cid].append(note)

    def status(self, cid):
        severities = {f["severity"] for f in self.findings if f["id"] == cid}
        if "FAIL" in severities:
            return "FAIL"
        if "WARN" in severities:
            return "WARN"
        if cid in self.skipped:
            return "SKIP"
        return "PASS"


class Skill:
    """What the checks need to know about one skill folder."""

    def __init__(self, skill_dir, repo):
        self.dir = skill_dir
        self.repo = repo
        self.name = name_on_disk(skill_dir)
        self.problems = []
        self.files = []         # every text file in the folder
        self.docs = []          # the ones the reference checks read
        self.label_docs = []    # the ones the label checks read: every prose file
        for path in walk_files(skill_dir, None, self.problems, repo):
            doc = load_doc(path, repo, self.problems)
            if doc is None:
                continue
            self.files.append(doc)
            if path.lower().endswith(DOC_SUFFIXES):
                self.docs.append(doc)
            if is_prose(path):
                self.label_docs.append(doc)
        skill_md = os.path.join(skill_dir, "SKILL.md")
        if not os.path.isfile(skill_md) and not any(rel == rel_to(skill_md, repo) for rel, _p in self.problems):
            self.problems.append((rel_to(skill_md, repo), "not-a-file"))
        self.refs = []
        self.plain_runs = []    # commands that run a repo script named without ${CLAUDE_SKILL_DIR}
        self.bad_refs = []      # paths the docs name that could leave the skill folder; never opened
        named, run = [], set()
        for doc in self.docs:
            for i, line in enumerate(doc.lines):
                for match in REF_RE.finditer(line):
                    if match.group(2):
                        continue
                    ref = match.group(1).rstrip(REF_TRAILING)
                    if unsafe_ref(ref):
                        self.bad_refs.append((doc, i + 1, ref))
                        continue
                    self.refs.append((doc, i + 1, ref))
                    self._name(ref, line[max(0, match.start() - 200):match.start()], named, run)
                for match in PLAIN_SCRIPT_RE.finditer(line):
                    if not unsafe_ref(match.group(1)):
                        before = line[max(0, match.start() - 200):match.start()]
                        self._name(match.group(1), before, named, run)
                        if PLAIN_RUN_RE.search(before) and self.resolve(match.group(1)) is not None:
                            self.plain_runs.append((doc, i + 1, match.group(1)))
        self.outside = []   # files the docs name that live outside the skill folder
        for _doc, _line, ref in self.refs:
            parts = [part for part in ref.split("/") if part]
            for base in (self.dir, self.repo):
                folder = os.path.join(base, *parts)
                if os.path.isdir(folder):
                    # A linked folder is reported by the walk of the skill folder; it is never entered.
                    link = linked_part(base, parts)
                    if link is None:
                        named.extend(p for p in walk_files(folder, None, self.problems, repo) if p not in named)
                    elif (rel_to(link, repo), "linked-folder") not in self.problems:
                        self.problems.append((rel_to(link, repo), "linked-folder"))
                    break
        inside = os.path.normcase(os.path.abspath(skill_dir)) + os.sep
        for path in named:
            if not os.path.normcase(os.path.abspath(path)).startswith(inside) and path not in self.outside:
                self.outside.append(path)
        local = os.path.join(skill_dir, "scripts")
        if os.path.isdir(local) and not is_link(local):
            named.extend(p for p in walk_files(local, None, self.problems, repo) if p not in named)
        self.scripts = [p for p in named if p.lower().endswith(".py")]
        self.other_scripts = [p for p in named if p.lower().endswith(SCRIPT_SUFFIXES)]
        self.sources = {}
        self.modules = []
        for path in list(self.scripts):
            for module in local_imports(path, self.source(path)):
                if module not in self.scripts and module not in self.modules:
                    self.modules.append(module)
        # A script is a command when it guards its entry point, when a doc shows it being run, or when it
        # runs at import. A module that a doc only names is not probed.
        self.cli = [p for p in self.scripts
                    if p in run or MAIN_GUARD_RE.search(self.source(p) or "")
                    or RUNS_AT_IMPORT_RE.search(self.source(p) or "")]

    def _name(self, ref, before, named, run):
        path = self.resolve(ref)
        if path is None:
            return
        if path not in named:
            named.append(path)
        if RUN_BEFORE_RE.search(before.replace("${CLAUDE_SKILL_DIR}/", "")):
            run.add(path)

    def resolve(self, ref):
        """The file a doc names, in the skill folder or the repository. Never a path through "..", an
        absolute path or a linked folder."""
        if unsafe_ref(ref):
            return None
        parts = [part for part in ref.split("/") if part]
        for base in (self.dir, self.repo):
            path = os.path.join(base, *parts)
            if os.path.isfile(path) and linked_part(base, parts[:-1]) is None:
                return path
        return None

    def source(self, path):
        if path not in self.sources:
            self.sources[path] = read_text(path)[0]
        return self.sources[path]

    def rel(self, path):
        return rel_to(path, self.repo)

    def within(self, path):
        """The path relative to the skill folder, or None when it lies outside."""
        inside = os.path.normcase(os.path.abspath(self.dir)) + os.sep
        if os.path.normcase(os.path.abspath(path)).startswith(inside):
            return rel_to(os.path.abspath(path), os.path.abspath(self.dir))
        return None


def local_imports(path, source):
    tree = parse(source) if source else None
    if tree is None:
        return []
    names = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.extend(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            names.append(node.module.split(".")[0])
    found = []
    for name in names:
        candidate = os.path.join(os.path.dirname(path), name + ".py")
        if os.path.isfile(candidate) and candidate != path and candidate not in found:
            found.append(candidate)
    return found


PATH_LOADERS = ("spec_from_file_location", "SourceFileLoader", "load_source")


def loads_by_path(source):
    """True when the source calls a loader that takes a file path.

    Such a load writes bytecode beside the loaded file, as a plain import does.
    Only a call counts; the name in a comment or a string does not.
    """
    tree = parse(source) if source else None
    if tree is None:
        return False
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
            if name in PATH_LOADERS:
                return True
    return False


class Sources:
    """SOURCES.md and THIRD_PARTY_NOTICES.md, as entries."""

    def __init__(self, repo):
        self.present = False
        self.unread = []
        self.entries = []
        self.text = ""
        for name, by_heading in (("SOURCES.md", False), ("THIRD_PARTY_NOTICES.md", True)):
            path = os.path.join(repo, name)
            if not os.path.lexists(path):
                continue
            text, problem = read_text(path)
            if text is None:
                self.unread.append((name, problem))
                continue
            if name == "SOURCES.md":
                self.present = True
            self.text += "\n" + text
            self.entries.extend(split_entries(text, by_heading))

    def naming(self, term):
        pattern = re.compile(r"(?<![\w-])" + re.escape(term) + r"(?![\w-])", re.I)
        return [entry for entry in self.entries if pattern.search(entry)]

    @staticmethod
    def cites(entry, skill):
        return re.search(r"(?<![\w-])" + re.escape(skill) + r"(?![\w-])", entry) is not None


# ------------------------------------------------------------ line judging

def _not_negated(line, match):
    return not NEGATION_BEFORE_RE.search(line[max(0, match.start() - 40):match.start()])


def has_source_type(line):
    if SOURCE_TYPE_RE.search(line):
        return True
    return any(_not_negated(line, match) for match in INDEPENDENT_RE.finditer(line))


def restricted_hits(line):
    """(rule id, label, missing words text, source names) per restricted figure on the line."""
    hits = []
    for rid, label, pattern, context, required, words, names in RESTRICTED:
        if not re.search(pattern, line, re.I):
            continue
        if not all(re.search(c, line, re.I) for c in context):
            continue
        missing = False
        for group in required:
            if group == r"\bindependent":
                ok = any(_not_negated(line, m) for m in INDEPENDENT_RE.finditer(line))
            else:
                ok = re.search(group, line, re.I) is not None
            if not ok:
                missing = True
        hits.append((rid, label, words if missing else None, names))
    return hits


# The Anthropic "Code execution with MCP" figure (R02), also as its token pair. It is one worked example:
# a sentence that holds it may not also tell the reader to expect, plan for or count on that saving.
ONE_EXAMPLE_FIGURE_RE = re.compile(
    r"(?<![\d.])98\.7" + PCT
    + r"|(?<![\d.,])150[,\s]?000\b[^.;]{0,60}?(?<![\d.,])2[,\s]?000\b"
    + r"|(?<![\d.,])150\s?k\b[^.;]{0,40}?(?<![\d.,])2\s?k\b", re.I)
EXPECTED_SAVING_RE = re.compile(
    r"\bexpect(?:s|ed|ing)?\b|\bguarantee[sd]?\b|\bpromis(?:e|es|ed|ing)\b|\btypical(?:ly)?\b"
    r"|\bon average\b|\bplan (?:for|on)\b|\bcount on\b|\brely on\b|\bbudget for\b"
    r"|\b(?:always|usually|routinely)\s+(?:\w+\s+)?(?:sav|cut|reduc|drop|fall|shrink|get|see)\w*"
    r"|(?:\b(?:will|should|must)|'ll)\s+(?:\w+\s+)?(?:save|see|get|cut|drop|fall|shrink|reduce)\b"
    r"|\byou(?:r\s+[\w-]+)?\s+(?:get|save|see)s?\b", re.I)
EXPECTATION_DENIED_RE = re.compile(
    r"(?:\b(?:no|not|non|never|without|nor|cannot|nobody)\b|n't)"
    r"(?:\s+(?!(?:so|and|but|then|yet|because|which|you)\b)[\w'-]+){0,4}\s+$", re.I)
SENTENCE_END_RE = re.compile(r"(?<=[.!?])[\"')\]]*\s+(?=[\"'`(\[]*[A-Z])")


def expected_saving(line):
    """The words that quote the one-worked-example figure as a saving to expect, or None.

    Only the sentence that holds the figure is read; a promise in another sentence is not seen.
    """
    start = 0
    spans = []
    for end in SENTENCE_END_RE.finditer(line):
        spans.append((start, end.start()))
        start = end.end()
    spans.append((start, len(line)))
    for begin, stop in spans:
        sentence = line[begin:stop]
        if not ONE_EXAMPLE_FIGURE_RE.search(sentence):
            continue
        for match in EXPECTED_SAVING_RE.finditer(sentence):
            if not EXPECTATION_DENIED_RE.search(sentence[max(0, match.start() - 60):match.start()] + " "):
                return match.group(0)
    return None


def _amount(text):
    text = re.sub(r"[,\s]", "", text.lower()).rstrip(".")
    factor = 1
    if text.endswith("k"):
        factor, text = 1000, text[:-1]
    elif text.endswith("m"):
        factor, text = 1000000, text[:-1]
    try:
        return float(text) * factor
    except ValueError:
        return None


def _figures(line):
    for pattern in (PERCENT_RE, MULTIPLE_RE, RATIO_RE):
        for match in pattern.finditer(line):
            yield match


def _beside(line, match):
    return line[max(0, match.start() - NEAR_CHARS):match.start()], line[match.end():match.end() + NEAR_CHARS]


def token_count_saving(line):
    """True for a saving given as a token count: "saves 12,000 tokens", "9k fewer tokens"."""
    for match in TOKEN_COUNT_RE.finditer(line):
        before = line[max(0, match.start() - NEAR_CHARS):match.start()]
        # "cut at 100,000 tokens" and "trimmed to 4,000 tokens" name a limit, not a saving.
        if TOKEN_LIMIT_BEFORE_RE.search(before):
            continue
        if match.group(2) or SAVING_BEFORE_RE.search(before):
            return True
    return False


def figure_kind(line):
    """What kind of unlabelled figure the line holds: "token", "result" or None."""
    if token_count_saving(line):
        return "token"
    pair = TOKEN_PAIR_RE.search(line)
    if pair:
        if PAIR_CLAIM_RE.search(line):
            return "token"
        if PAIR_FROM_RE.search(line):
            # "from 43,000 to 300 tokens" reports a result; "from 256 to 512 tokens" is a setting
            # unless the line says the count grew.
            first, second = _amount(pair.group(1)), _amount(pair.group(2))
            if first is None or second is None or first > second or PAIR_GROWTH_RE.search(line):
                return "token"
    figures = list(_figures(line))
    if not figures:
        return None
    if not CLAIM_WORD_RE.search(line):
        for match in figures:
            before, after = _beside(line, match)
            if COMPARATIVE_BEFORE_RE.search(before) or COMPARATIVE_AFTER_RE.match(after) \
                    or COMPARATIVE_IN_RE.search(match.group(0)):
                break
        else:
            return None
    if TOKEN_CONTEXT_RE.search(line):
        return "token"
    if RESULT_CONTEXT_RE.search(line):
        return "result"
    return None


def states_a_saving(line):
    """True when a saving word sits right beside a figure, as in "saves 40%" or "40% fewer"."""
    for match in _figures(line):
        before, after = _beside(line, match)
        if SAVING_BEFORE_RE.search(before) or SAVING_AFTER_RE.match(after):
            return True
    return False


def unlabelled_figure(line):
    """ "token" or "result" when the line states a figure as a result and names no source type."""
    kind = figure_kind(line)
    if kind is None or has_source_type(line) or NON_CLAIM_RE.search(line):
        return None
    if WEAK_NON_CLAIM_RE.search(line) and not states_a_saving(line) and not token_count_saving(line):
        return None
    return kind


# ----------------------------------------------------------------- running

# The skill's scripts are started with these variables only, read by name,
# so a token or key in the caller's environment never reaches them. This is
# hygiene, not a sandbox: a probed script runs with the caller's rights and
# can read and write whatever the caller can.
PROBE_ENV_NAMES = ("PATH", "PATHEXT", "SYSTEMROOT", "SYSTEMDRIVE", "WINDIR", "COMSPEC",
                   "TEMP", "TMP", "TMPDIR", "HOME", "USERPROFILE", "HOMEDRIVE", "HOMEPATH", "USERNAME",
                   "APPDATA", "LOCALAPPDATA", "LANG", "LC_ALL", "LC_CTYPE")


def probe_env():
    env = {}
    for name in PROBE_ENV_NAMES:
        value = os.environ.get(name)
        if value is not None:
            env[name] = value
    env["PYTHONIOENCODING"] = "cp1252"
    env["PYTHONUTF8"] = "0"
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    return env


def own_group():
    """Popen arguments that start a script in a process group of its own, so that it can be stopped
    together with whatever it started."""
    if os.name == "nt":
        return {"creationflags": getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)}
    return {"start_new_session": True}


def stop_tree(proc):
    """Stop a script that is still running, and every process it started."""
    if os.name == "nt":
        try:
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], stdin=subprocess.DEVNULL,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=20, check=False)
        except (OSError, subprocess.SubprocessError):
            pass
    elif hasattr(os, "killpg"):
        try:
            os.killpg(proc.pid, getattr(signal, "SIGKILL", signal.SIGTERM))
        except OSError:
            pass
    try:
        proc.kill()
    except OSError:
        pass


def run_script(path, args, cwd, timeout):
    """(exit code, output). The code is None when the script did not start, did not finish in time or
    printed more than the limit; the output then says which. Output goes to a file, not a pipe, so a
    child that outlives a killed script cannot hold the run open. A script that is stopped is stopped
    with the processes it started; a child left behind by a script that ends by itself is not."""
    with tempfile.TemporaryFile() as sink:
        try:
            proc = subprocess.Popen([sys.executable, path] + list(args), stdin=subprocess.DEVNULL,
                                    stdout=sink, stderr=subprocess.STDOUT, env=probe_env(), cwd=cwd,
                                    **own_group())
        except OSError as exc:
            return None, "could not start: %s" % exc
        deadline = time.monotonic() + timeout
        problem = None
        while proc.poll() is None and problem is None:
            if time.monotonic() > deadline:
                problem = "did not finish in %d seconds" % timeout
            elif os.fstat(sink.fileno()).st_size > MAX_OUTPUT_BYTES:
                problem = "printed more than %d MB" % (MAX_OUTPUT_BYTES // (1024 * 1024))
            else:
                time.sleep(0.02)
        if problem:
            stop_tree(proc)
            proc.wait()
            return None, problem
        size = os.fstat(sink.fileno()).st_size
        if size > MAX_OUTPUT_BYTES:
            return None, "printed more than %d MB" % (MAX_OUTPUT_BYTES // (1024 * 1024))
        sink.seek(0)
        data = sink.read(KEPT_OUTPUT_BYTES)
        if size > 2 * KEPT_OUTPUT_BYTES:
            sink.seek(size - KEPT_OUTPUT_BYTES)
            data += b"\n" + sink.read(KEPT_OUTPUT_BYTES)
        elif size > KEPT_OUTPUT_BYTES:
            data += sink.read()
    return proc.returncode, data.decode("utf-8", "replace")


class Probes:
    """Throwaway inputs for the dynamic checks. Named with non-ASCII where the disk allows."""

    def __init__(self, timeout=PROBE_TIMEOUT):
        self.timeout = timeout
        self.stopped = {}   # script -> why it is not started again
        self.root = tempfile.mkdtemp(prefix="sbc_probe_")
        self.cwd = os.path.join(self.root, "cwd")
        os.mkdir(self.cwd)
        self.non_ascii = True
        stem = "اختبار-测试-é"
        try:
            self.empty_file = self._file(stem + "-empty.json", b"")
        except (OSError, UnicodeError):
            self.non_ascii = False
            stem = "probe"
            self.empty_file = self._file(stem + "-empty.json", b"")
        self.garbage = self._file(stem + "-bytes.json", b"\xff\xfe\x00\x81 garbage \x9d\x8f\xc3\x28")
        self.bom = self._file(stem + "-bom.json", b"\xef\xbb\xbf{}")
        self.empty_dir = os.path.join(self.root, stem + "-dir")
        os.mkdir(self.empty_dir)
        self.missing = os.path.join(self.root, stem + "-missing.json")
        self.results = {}

    def _file(self, name, data):
        path = os.path.join(self.root, name)
        with open(path, "wb") as handle:
            handle.write(data)
        return path

    def cases(self):
        return [("a missing path", self.missing), ("an empty file", self.empty_file),
                ("an empty folder", self.empty_dir), ("a file of unreadable bytes", self.garbage),
                ("a JSON file with a byte-order mark", self.bom)]

    def run(self, script, key, args, long=False):
        """Run once per (script, key). A script that hung or flooded its output is not started again."""
        cache_key = (script, key)
        if cache_key not in self.results:
            if script in self.stopped:
                return None, self.stopped[script]
            timeout = self.timeout * (LONG_RUN_FACTOR if long else 1)
            code, output = run_script(script, args, self.cwd, timeout)
            if code is None and not long and not output.startswith("could not start"):
                self.stopped[script] = output
            self.results[cache_key] = (code, output)
        return self.results[cache_key]

    def close(self):
        shutil.rmtree(self.root, ignore_errors=True)


def first_line_of(output, needle):
    for line in output.splitlines():
        if needle in line:
            return line.strip()
    return output.strip().splitlines()[-1].strip() if output.strip() else ""


# ------------------------------------------------------------------ checks

UNREAD = {
    "bom": ("file starts with a byte-order mark", "save the file as UTF-8 without a byte-order mark"),
    "not-utf8": ("file is not UTF-8; it was not read", "save the file as UTF-8"),
    "not-a-file": ("not a regular file; it was not read", "ship regular files only"),
    "unreadable": ("the file cannot be opened; it was not read", "fix the link or the file's permissions"),
    "too-large": ("text file is larger than %d MB; it was not read" % (MAX_TEXT_BYTES // (1024 * 1024)),
                  "split the file or move it out of the skill"),
    "linked-folder": ("the folder is a link; it was not followed and nothing under it was read",
                      "ship the folder itself, not a link to it"),
    "unreadable-folder": ("the folder cannot be listed; nothing under it was read",
                          "fix the folder's permissions or remove it"),
}


def report_unread(problems, report, cid):
    """A file that was not read was not checked: say so as a failure, never pass over it."""
    for rel, problem in problems:
        if problem == "skipped-folder":
            # Dependency, cache and version-control folders are left out on purpose; the report says so.
            report.skip("SBC-02", "not read: folder %s" % rel)
            continue
        if cid != "SBC-01" and problem == "bom":
            continue
        message, fix = UNREAD[problem]
        report.add(cid, "FAIL", rel, 1 if problem in ("bom", "not-utf8") else 0, message, remediation=fix)


def _one_value(lines, key, rel, offset, where, report, fallback=0):
    """(value, line number) of a top-level key. A key given twice or over two lines is a finding."""
    found = top_values(lines, key)
    if not found:
        return None, fallback
    index, value = found[0]
    if len(found) > 1:
        report.add("SBC-01", "FAIL", rel, found[1][0] + offset, "%s gives %s twice" % (where, key),
                   remediation="keep one %s line" % key)
    if runs_on(lines, index) and not BLOCK_SCALAR_RE.match(value):
        report.add("SBC-01", "FAIL", rel, index + offset,
                   "%s %s must be on one line; here it runs on to the next" % (where, key),
                   remediation="write the %s on one line, in quotes" % key)
        return None, index + offset
    return value, index + offset


def check_structure(skill, report):
    cid = "SBC-01"
    skill_md = os.path.join(skill.dir, "SKILL.md")
    rel_md = skill.rel(skill_md)
    report_unread(skill.problems, report, cid)
    for doc in skill.files:
        if doc.open_fence:
            report.add(cid, "FAIL", doc.rel, doc.open_fence,
                       "code fence opened on line %d is never closed; the lines after it were not checked"
                       % doc.open_fence, remediation="close the fence")
    doc = next((d for d in skill.docs if d.path == skill_md), None)
    if doc is None:
        return
    front = frontmatter(doc.lines)
    if front is None:
        report.add(cid, "FAIL", rel_md, 1, "SKILL.md has no closed frontmatter",
                   remediation="start the file with '---', name:, description: and a closing '---'")
        return
    body_start = len(front) + 2
    if not any(line.strip() for line in doc.lines[body_start:]):
        report.add(cid, "FAIL", rel_md, min(body_start + 1, max(1, len(doc.lines))),
                   "SKILL.md has no text after the frontmatter",
                   remediation="write the skill's instructions below the closing '---'")
    folded = len(report.findings)
    name, name_line = _one_value(front, "name", rel_md, 2, "frontmatter", report, 2)
    description, description_line = _one_value(front, "description", rel_md, 2, "frontmatter", report, 3)
    folded = any("must be on one line" in f["message"] for f in report.findings[folded:])
    if name != skill.name and not (name is None and top_values(front, "name")):
        report.add(cid, "FAIL", rel_md, name_line,
                   "frontmatter name %r is not the folder name %r" % (name, skill.name),
                   remediation="make name equal the folder name")
    if description is None and top_values(front, "description"):
        pass    # reported above: it runs over two lines
    elif not description:
        report.add(cid, "FAIL", rel_md, description_line, "frontmatter has no description")
    elif BLOCK_SCALAR_RE.match(description):
        report.add(cid, "FAIL", rel_md, description_line,
                   "description is a YAML block scalar; it cannot be compared",
                   remediation="write the description on one line, in quotes")
    elif len(description) > MAX_DESCRIPTION_CHARS:
        report.add(cid, "FAIL", rel_md, description_line,
                   "description is %d characters; the limit is %d" % (len(description), MAX_DESCRIPTION_CHARS),
                   remediation="shorten the description in SKILL.md and skill.yaml together")
    yaml_path = os.path.join(skill.dir, "skill.yaml")
    yaml_doc = next((d for d in skill.docs if d.path == yaml_path), None)
    if yaml_doc is None:
        if not any(rel == skill.rel(yaml_path) for rel, _p in skill.problems):
            report.add(cid, "FAIL", skill.rel(yaml_path), 0, "skill.yaml is missing",
                       remediation="add skill.yaml with name, title, description, category and include_in_prompt")
        return
    rel_yaml = skill.rel(yaml_path)
    values = {}
    for key in ("name", "title", "description", "category", "include_in_prompt"):
        if not top_values(yaml_doc.lines, key):
            report.add(cid, "FAIL", rel_yaml, 0, "skill.yaml has no %s" % key)
        values[key] = _one_value(yaml_doc.lines, key, rel_yaml, 1, "skill.yaml", report)
    for key in ("title", "category", "include_in_prompt"):
        value, value_line = values[key]
        if value is None or not top_values(yaml_doc.lines, key):
            continue
        if not value.strip():
            report.add(cid, "FAIL", rel_yaml, value_line, "skill.yaml %s is empty" % key,
                       remediation="give %s a value" % key)
        elif key == "include_in_prompt" and value not in ("true", "false"):
            report.add(cid, "FAIL", rel_yaml, value_line,
                       "skill.yaml include_in_prompt must be true or false, not %s" % one_line(value)[:40],
                       remediation="write include_in_prompt: true or include_in_prompt: false, without quotes")
    yaml_name, yaml_name_line = values["name"]
    if yaml_name is not None and yaml_name != skill.name:
        report.add(cid, "FAIL", rel_yaml, yaml_name_line,
                   "skill.yaml name %r is not the folder name %r" % (yaml_name, skill.name))
    yaml_description, yaml_description_line = values["description"]
    if yaml_description is not None and BLOCK_SCALAR_RE.match(yaml_description):
        report.add(cid, "FAIL", rel_yaml, yaml_description_line,
                   "skill.yaml description is a YAML block scalar; it cannot be compared",
                   remediation="write the description on one line, in quotes")
    elif description and not folded and yaml_description is not None and yaml_description != description:
        report.add(cid, "FAIL", rel_yaml, yaml_description_line,
                   "skill.yaml description differs from the SKILL.md description",
                   remediation="copy the SKILL.md description into skill.yaml character for character")


def list_file_is_generated(doc):
    """True for the forbidden-figures file while it still equals --list-forbidden, whatever its line ends."""
    if not doc.rel.endswith(LIST_FILE):
        return False
    return [line.rstrip() for line in split_lines(doc.text.strip())] == split_lines(forbidden_listing().strip())


def figure_docs(docs):
    return [doc for doc in docs if not list_file_is_generated(doc)]


def check_forbidden(docs, report):
    for doc in figure_docs(docs):
        report.scanned.add(doc.path)
        for line_no, fid in scan_forbidden(doc.text, doc.markdown):
            label, verdict = FORBIDDEN_INFO[fid]
            line = doc.lines[line_no - 1] if line_no <= len(doc.lines) else ""
            report.add("SBC-02", "FAIL", doc.rel, line_no,
                       "forbidden figure %s: %s (%s)" % (fid, label, verdict), line,
                       "remove the figure; the list is in %s" % LIST_FILE)


def check_ruled_out(docs, report):
    for doc in figure_docs(docs):
        for i, line in enumerate(doc.lines):
            if RULED_OUT_REPO.lower() in line.lower():
                report.add("SBC-11", "FAIL", doc.rel, i + 1, "names a repo the owner ruled out", line,
                           "remove every mention of it")


def check_labels(docs, report, sources=None, skill_name=None):
    """SBC-03 and SBC-04 over prose lines, and the SBC-05 source lookup for quoted figures."""
    for doc in figure_docs(docs):
        if not is_prose(doc.path):
            continue
        report.scanned.add(doc.path)
        if doc.open_fence and skill_name is None:
            # In a skill folder the structure check reports this; a shared file has no structure check.
            report.add("SBC-04", "FAIL", doc.rel, doc.open_fence,
                       "code fence opened on line %d is never closed; the lines after it were not checked"
                       % doc.open_fence, remediation="close the fence")
        for i, line in enumerate(doc.lines):
            if doc.fenced[i] or not line.strip():
                continue
            restricted = restricted_hits(line)
            flagged = False
            for rid, label, missing, names in restricted:
                if missing:
                    flagged = True
                    report.add("SBC-03", "FAIL", doc.rel, i + 1,
                               "restricted figure %s (%s) lacks its required words" % (rid, label), line,
                               "on the same line, add %s" % missing)
                if sources is not None and sources.present and names and skill_name:
                    cited = [e for name in names for e in sources.naming(name) if sources.cites(e, skill_name)]
                    if not cited:
                        report.add("SBC-05", "FAIL", doc.rel, i + 1,
                                   "quoted figure %s (%s) has no SOURCES.md entry that names this skill"
                                   % (rid, label), line,
                                   "add a SOURCES.md entry for the source with \"Cited in: `%s`\"" % skill_name)
            promised = expected_saving(line)
            if promised:
                flagged = True
                report.add("SBC-03", "FAIL", doc.rel, i + 1,
                           "restricted figure R02 (%s) is quoted as a saving to expect (\"%s\")"
                           % (ONE_EXAMPLE_LABEL, promised), line,
                           "say it is one worked example in a vendor post, and remove the words that promise it")
            if flagged or (restricted and not flagged and has_source_type(line)):
                continue
            kind = unlabelled_figure(line)
            if kind is None:
                continue
            if kind == "token":
                report.add("SBC-04", "FAIL", doc.rel, i + 1,
                           "token or cost figure with no source type on the same line", line,
                           "add independent, provider self-eval, vendor claim or simulation, "
                           "or mark the line illustrative")
            else:
                report.add("SBC-04", "WARN", doc.rel, i + 1,
                           "result figure with no source type on the same line", line,
                           "add independent, provider self-eval, vendor claim or simulation")


def check_provenance(skill, sources, report):
    cid = "SBC-05"
    for name, problem in sources.unread:
        report.add(cid, "FAIL", name, 0, "%s is not readable UTF-8 text (%s); its entries were not read"
                   % (name, problem), remediation="save the file as UTF-8")
    if not sources.present:
        if not any(name == "SOURCES.md" for name, _problem in sources.unread):
            report.skip(cid, "not run: no SOURCES.md at the repo root")
    else:
        for doc in figure_docs(skill.docs):
            for i, line in enumerate(doc.lines):
                for match in ARXIV_RE.finditer(line):
                    paper = match.group(1)
                    entries = [e for e in sources.entries if paper in e]
                    if paper not in sources.text:
                        report.add(cid, "FAIL", doc.rel, i + 1,
                                   "arXiv:%s is not in SOURCES.md" % paper, line,
                                   "add a SOURCES.md entry for the paper with \"Cited in: `%s`\"" % skill.name)
                    elif not any(sources.cites(e, skill.name) for e in entries):
                        report.add(cid, "WARN", doc.rel, i + 1,
                                   "the SOURCES.md entry for arXiv:%s does not name this skill" % paper, line,
                                   "add `%s` to the entry's \"Cited in\" list" % skill.name)
    skill_md = next((d for d in skill.docs if d.path == os.path.join(skill.dir, "SKILL.md")), None)
    if skill_md is None:
        return
    estimate = len(skill_md.text) // 4
    for i, line in enumerate(skill_md.lines):
        match = SIZE_CLAIM_RE.search(line)
        if not match or not SELF_WORD_RE.search(line):
            continue
        claimed = int(match.group(1).replace(",", ""))
        if estimate > claimed:
            report.add(cid, "WARN", skill_md.rel, i + 1,
                       "the file claims under %d tokens; characters/4 estimates %d" % (claimed, estimate), line,
                       "trim the file or correct the claim (the estimate is not a tokenizer count)")


def argparse_flags(source):
    flags = set()
    tree = parse(source)
    if tree is None:
        return flags
    for node in ast.walk(tree):
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) \
                and node.func.attr == "add_argument":
            for arg in node.args:
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str) and arg.value.startswith("--"):
                    flags.add(arg.value)
    return flags


def check_docs_match_code(skill, report, probes):
    cid = "SBC-06"
    for doc, line_no, ref in skill.bad_refs:
        report.add(cid, "FAIL", doc.rel, line_no,
                   "${CLAUDE_SKILL_DIR}/%s leaves the skill folder; it was not read" % ref,
                   doc.lines[line_no - 1], "name a path inside the skill, with no '..' and no leading slash")
    for doc, line_no, ref in skill.refs:
        if skill.resolve(ref) is None and not os.path.isdir(os.path.join(skill.dir, *ref.split("/"))) \
                and not os.path.isdir(os.path.join(skill.repo, *ref.split("/"))):
            report.add(cid, "FAIL", doc.rel, line_no, "${CLAUDE_SKILL_DIR}/%s does not exist" % ref,
                       doc.lines[line_no - 1], "fix the path or add the file")
    by_name = {os.path.basename(path): path for path in skill.scripts}
    all_text = "\n".join(doc.text for doc in skill.docs)
    for doc in skill.docs:
        for i, line in enumerate(doc.lines):
            spans = [line] if doc.fenced[i] else CODE_SPAN_RE.findall(line)
            for name, path in by_name.items():
                # A script with an argparse parser has the options its parser adds: the word left in a
                # comment or a message after the option was removed does not count. A script that reads
                # its options by hand is matched on its text.
                known = argparse_flags(skill.source(path) or "") or set(FLAG_RE.findall(skill.source(path) or ""))
                if "argparse" in (skill.source(path) or ""):
                    known.add("--help")
                for span in spans:
                    if name not in span:
                        continue
                    for flag in FLAG_RE.findall(span):
                        if flag not in known:
                            report.add(cid, "FAIL", doc.rel, i + 1,
                                       "%s has no %s option" % (name, flag), line,
                                       "remove the option from the doc or add it to the script")
    combined = "\n".join(skill.source(p) or "" for p in skill.scripts + skill.modules)
    for doc in skill.docs:
        for i, line in enumerate(doc.lines):
            for match in ID_RANGE_RE.finditer(line):
                prefix, first, last = match.group(1), match.group(2), match.group(3)
                if not re.search(r"\b%s-\d" % re.escape(prefix), combined):
                    continue
                missing = ["%s-%0*d" % (prefix, len(first), n) for n in range(int(first), int(last) + 1)
                           if not re.search(r"\b%s-%0*d\b" % (re.escape(prefix), len(first), n), combined)]
                if missing:
                    report.add(cid, "FAIL", doc.rel, i + 1,
                               "the doc names %s but the script has no %s" % (match.group(0), ", ".join(missing)),
                               line, "name only the check ids the script runs")
    # One id of a family the scripts use (two ids or more with that prefix) must be an id they have.
    families = {}
    for found in SINGLE_ID_RE.finditer(combined):
        families.setdefault(found.group(1), set()).add(found.group(0))
    for doc in skill.docs:
        for i, line in enumerate(doc.lines):
            in_range = [m.span() for m in ID_RANGE_RE.finditer(line)]
            for match in SINGLE_ID_RE.finditer(line):
                have = families.get(match.group(1), ())
                if len(have) < 2 or match.group(0) in have or len(match.group(2)) != len(next(iter(have)).split("-")[1]):
                    continue
                if any(start <= match.start() < end for start, end in in_range):
                    continue
                # "There is no VIB-11" says the same as the script does.
                if NEGATED_RE.search(line[max(0, match.start() - 60):match.start()]):
                    continue
                report.add(cid, "FAIL", doc.rel, i + 1,
                           "the doc names %s but the script has no %s" % (match.group(0), match.group(0)),
                           line, "name only the check ids the script runs")
    for path in skill.cli:
        source = skill.source(path) or ""
        undocumented = sorted(f for f in argparse_flags(source)
                              if f not in ("--help", "--version") and f not in all_text)
        if undocumented:
            report.add(cid, "WARN", skill.rel(path), 0,
                       "option the skill's docs never name: %s" % ", ".join(undocumented),
                       remediation="document the option or remove it")
    if probes is None:
        report.skip(cid, "not run: files named in --help (--no-run)")
        return
    for path in skill.cli:
        _code, output = probes.run(path, "help", ["--help"])
        for named in sorted(set(HELP_PATH_RE.findall(output))):
            if skill.resolve(named) is None:
                report.add(cid, "FAIL", skill.rel(path), 0,
                           "--help names %s, which does not exist" % named,
                           first_line_of(output, named), "add the file or correct the help text")


def not_probed(skill, report, cid):
    """Say what the probes do not cover, so a skill with nothing to probe is never shown as passed."""
    if not skill.cli and cid == "SBC-07":
        report.skip(cid, "not run: %s names no Python script, so no gate was probed" % skill.name)
    for path in skill.other_scripts:
        report.skip(cid, "not run: %s is not a Python script; only Python scripts are probed" % skill.rel(path))


def check_gate_can_fail(skill, report, probes):
    cid = "SBC-07"
    for path in skill.cli:
        source = skill.source(path) or ""
        if "--self-test" not in source:
            report.add(cid, "WARN", skill.rel(path), 0, "the script has no --self-test",
                       remediation="add a --self-test that runs built-in passing and failing cases")
        tests = test_files_naming(skill.repo, path)
        if tests and not any(FAIL_EXIT_ASSERT_RE.search(text) for _p, text in tests):
            report.add(cid, "WARN", rel_to(tests[0][0], skill.repo), 0,
                       "no test asserts a failing exit code for %s" % os.path.basename(path),
                       remediation="add a test that feeds a bad input and asserts exit 1")
    not_probed(skill, report, cid)
    if probes is None:
        report.skip(cid, "not run: exit-code probes (--no-run)")
        return
    for path in skill.cli:
        for label, target in probes.cases()[:4]:
            code, output = probes.run(path, label, [target])
            if code is None:
                report.add(cid, "FAIL", skill.rel(path), 0, "the script %s on %s" % (output, label),
                           remediation="return at once, with a non-zero exit, when there is nothing to check")
                break
            if code == 0:
                report.add(cid, "FAIL", skill.rel(path), 0,
                           "the script exits 0 on %s" % label, first_line_of(output, "") or "(no output)",
                           "exit non-zero when there is nothing to check")
        if "--self-test" not in (skill.source(path) or "") or path in probes.stopped:
            continue
        code, output = probes.run(path, "self-test", ["--self-test"], long=True)
        if code is None:
            report.add(cid, "FAIL", skill.rel(path), 0, "--self-test %s" % output,
                       remediation="make --self-test finish, quickly and with no input")
        elif code != 0:
            report.add(cid, "FAIL", skill.rel(path), 0,
                       "--self-test exits %d: the script fails its own cases" % code,
                       first_line_of(output, "FAIL"), "fix the script or the case that fails")


def _is_path_call(node):
    func = node.func if isinstance(node, ast.Call) else None
    name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
    return name in ("Path", "PurePath", "PosixPath", "WindowsPath")


def encoding_findings(source):
    """(line, severity, message) for text read or written with the platform's default encoding.

    None when the source does not parse."""
    found = []
    tree = parse(source)
    if tree is None:
        return None
    for node in ast.walk(tree):
        if not isinstance(node, ast.Call):
            continue
        keywords = {k.arg for k in node.keywords if k.arg}
        spread = any(k.arg is None for k in node.keywords)
        func = node.func
        builtin_open = isinstance(func, ast.Name) and func.id == "open" or \
            isinstance(func, ast.Attribute) and func.attr == "open" and \
            isinstance(func.value, ast.Name) and func.value.id == "io"
        path_open = isinstance(func, ast.Attribute) and func.attr == "open" and _is_path_call(func.value)
        fd_open = isinstance(func, ast.Attribute) and func.attr == "fdopen" and \
            isinstance(func.value, ast.Name) and func.value.id == "os"
        if builtin_open or path_open or fd_open:
            first = 0 if path_open else 1               # position of mode; encoding follows buffering
            mode = node.args[first] if len(node.args) > first else None
            for keyword in node.keywords:
                if keyword.arg == "mode":
                    mode = keyword.value
            if mode is not None and not (isinstance(mode, ast.Constant) and isinstance(mode.value, str)):
                continue
            if mode is not None and "b" in mode.value:
                continue
            if "encoding" not in keywords and not spread and len(node.args) <= first + 2:
                found.append((node.lineno, "FAIL", "%s without encoding" % ("os.fdopen()" if fd_open else "open()")))
        elif isinstance(func, ast.Attribute) and func.attr in ("read_text", "write_text"):
            positional = 1 if func.attr == "read_text" else 2
            if "encoding" not in keywords and len(node.args) < positional:
                found.append((node.lineno, "FAIL", "%s() without encoding" % func.attr))
        elif isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) \
                and func.value.id == "subprocess" and not spread and "encoding" not in keywords:
            for keyword in node.keywords:
                if keyword.arg in ("text", "universal_newlines") and isinstance(keyword.value, ast.Constant) \
                        and keyword.value.value:
                    found.append((node.lineno, "WARN", "child output decoded without encoding"))
    return found


def check_crash_safety(skill, report, probes):
    cid = "SBC-08"
    for path in skill.scripts + skill.modules:
        source = skill.source(path)
        if source is None:
            report.add(cid, "FAIL", skill.rel(path), 0, "the script is not UTF-8")
            continue
        found = encoding_findings(source)
        if found is None:
            report.add(cid, "WARN", skill.rel(path), 0,
                       "the script does not parse under Python %d.%d; static checks skipped" % sys.version_info[:2])
            continue
        for line_no, severity, message in found:
            report.add(cid, severity, skill.rel(path), line_no,
                       "%s: the default is cp1252 on Windows" % message,
                       split_lines(source)[line_no - 1], "pass encoding=\"utf-8\"")
    not_probed(skill, report, cid)
    if probes is None:
        report.skip(cid, "not run: non-ASCII probes under a cp1252 console (--no-run)")
        return
    if not probes.non_ascii:
        report.skip(cid, "not run: this disk cannot hold non-ASCII file names; ASCII names used")
    for path in skill.cli:
        runs = [("--help", "help", ["--help"])] + [(label, label, [target]) for label, target in probes.cases()]
        for label, key, args in runs:
            code, output = probes.run(path, key, args)
            problem = None
            if code is None:
                problem = output
            elif "Traceback (most recent call last)" in output:
                problem = "a traceback"
            elif re.search(r"Unicode(?:En|De)codeError", output):
                problem = "a Unicode error"
            elif code == 3 or code < 0:
                problem = "crash exit %d" % code
            if problem:
                evidence = first_line_of(output, "Error") if code is not None else output
                report.add(cid, "FAIL", skill.rel(path), 0,
                           "%s on %s under a cp1252 console" % (problem, label), evidence,
                           "catch the error, print one clean line and exit 2")
            if code is None and path in probes.stopped:
                break


class GuardVisitor(ast.NodeVisitor):
    """Collects Unix-only imports and calls that nothing guards.

    A try block guards everything in it. An if guards a name only when its test asks about the platform
    (os.name, sys.platform, hasattr) or mentions that name; "if sys.version_info" guards nothing."""

    def __init__(self):
        self.tries = 0
        self.tests = []
        self.found = []
        self.commands = set()       # ids of lists already reported as a child process

    def guarded(self, name):
        if self.tries:
            return True
        name = name.lower()
        return any(PLATFORM_GUARD_RE.search(test) or name in test for test in self.tests)

    def visit_Try(self, node):
        self.tries += 1
        self.generic_visit(node)
        self.tries -= 1

    def visit_If(self, node):
        test = ast.dump(node.test).lower()
        # "if os.fork():" calls fork, it does not guard it: the test guards its own calls only when it asks
        # about the platform, as in "if hasattr(os, 'getuid') and os.getuid() == 0".
        self.tests.append(test if PLATFORM_GUARD_RE.search(test) else "")
        self.visit(node.test)
        self.tests.pop()
        self.tests.append(test)
        for child in ast.iter_child_nodes(node):
            if child is not node.test:
                self.visit(child)
        self.tests.pop()

    visit_IfExp = visit_If

    def _missing(self, node, what, name):
        if not self.guarded(name):
            self.found.append((node.lineno, "FAIL", "%s, which Windows lacks" % what,
                               "guard it with try/except ImportError, hasattr() or an os.name test"))

    def visit_Import(self, node):
        for alias in node.names:
            root = alias.name.split(".")[0]
            if root in UNIX_ONLY_MODULES:
                self._missing(node, "imports %s" % alias.name, root)

    def visit_ImportFrom(self, node):
        root = (node.module or "").split(".")[0]
        if root in UNIX_ONLY_MODULES:
            self._missing(node, "imports %s" % node.module, root)
        for alias in node.names:
            if alias.name in UNIX_ONLY_ATTRS.get(root, ()):
                self._missing(node, "imports %s.%s" % (root, alias.name), alias.name)

    def visit_Attribute(self, node):
        if isinstance(node.value, ast.Name) and node.attr in UNIX_ONLY_ATTRS.get(node.value.id, ()):
            self._missing(node, "uses %s.%s" % (node.value.id, node.attr), node.attr)
        self.generic_visit(node)

    def _python(self, node, value):
        self.found.append((node.lineno, "FAIL", "starts a child process as %r" % value, "use sys.executable"))

    def visit_List(self, node):
        # ["python3", "x.py"] or ["python", "-m", ...] is a command line, wherever it is built.
        elts = node.elts
        if len(elts) >= 2 and all(isinstance(e, ast.Constant) and isinstance(e.value, str) for e in elts[:2]) \
                and elts[0].value in PYTHON_NAMES and (elts[1].value.startswith("-") or elts[1].value.endswith(".py")):
            self._python(node, elts[0].value)
        elif len(elts) >= 2 and isinstance(elts[0], ast.Constant) and elts[0].value in PYTHON_NAMES \
                and not isinstance(elts[1], ast.Constant) and id(node) not in self.commands:
            # ["python3", script]: most likely a command line, but the second item is not known here.
            self.found.append((node.lineno, "WARN", "a list starts with %r and a computed item" % elts[0].value,
                               "if this is a command line, use sys.executable"))
        self.generic_visit(node)

    visit_Tuple = visit_List

    def visit_Call(self, node):
        func = node.func
        owner = func.value.id if isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name) else ""
        first = node.args[0] if node.args else None
        if owner == "subprocess" and isinstance(first, (ast.List, ast.Tuple)) and first.elts:
            head = first.elts[0]
            if isinstance(head, ast.Constant) and head.value in PYTHON_NAMES:
                self._python(node, head.value)
                self.commands.add(id(first))
        if (owner == "subprocess" or owner == "os" and func.attr in ("system", "popen")) \
                and isinstance(first, ast.Constant) and isinstance(first.value, str):
            words = first.value.split()
            if words and words[0] in PYTHON_NAMES:
                self._python(node, words[0])
        if owner == "subprocess":
            for keyword in node.keywords:
                if keyword.arg == "shell" and isinstance(keyword.value, ast.Constant) and keyword.value.value:
                    self.found.append((node.lineno, "WARN", "runs a command with shell=True",
                                       "pass the command as a list"))
        name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
        if name in ("open", "Path", "join", "makedirs", "mkdir", "NamedTemporaryFile"):
            for arg in node.args:
                self._literal(arg)
        self.generic_visit(node)

    def visit_Assign(self, node):
        self._literal(node.value)
        self.generic_visit(node)

    def visit_Return(self, node):
        self._literal(node.value)
        self.generic_visit(node)

    def visit_keyword(self, node):
        self._literal(node.value)
        self.generic_visit(node)

    def _literal(self, value):
        text = None
        if isinstance(value, ast.Constant) and isinstance(value.value, str):
            text = value.value
        elif isinstance(value, ast.JoinedStr) and value.values and isinstance(value.values[0], ast.Constant) \
                and isinstance(value.values[0].value, str):
            text = value.values[0].value
        if text is not None and TEMP_LITERAL_RE.search(text):
            self.found.append((value.lineno, "FAIL", "hard-coded Unix path %r" % text,
                               "use tempfile.gettempdir() or os.devnull"))


def check_windows(skill, report):
    cid = "SBC-09"
    for path in skill.scripts + skill.modules:
        source = skill.source(path)
        if not source:
            continue
        tree = parse(source)
        if tree is None:
            continue
        visitor = GuardVisitor()
        try:
            visitor.visit(tree)
        except (RecursionError, MemoryError):
            report.add(cid, "WARN", skill.rel(path), 0,
                       "the script nests too deeply to analyse; Windows checks stopped part way")
        lines = split_lines(source)
        for line_no, severity, message, fix in sorted(set(visitor.found)):
            report.add(cid, severity, skill.rel(path), line_no, message, lines[line_no - 1], fix)


def test_files_naming(repo, script):
    """(path, text) of test files under scripts/tests that name the script."""
    tests_dir = os.path.join(repo, "scripts", "tests")
    name = os.path.basename(script)
    stem = os.path.splitext(name)[0]
    found = []
    if not os.path.isdir(tests_dir):
        return found
    for path in walk_files(tests_dir, (".py",)):
        text = read_text(path)[0]
        if text and (name in text or re.search(r"(?<![\w-])%s(?![\w-])" % re.escape(stem), text)):
            found.append((path, text))
    return found


def git(repo, *args):
    try:
        proc = subprocess.run(["git", "-C", repo, "-c", "core.quotepath=off"] + list(args),
                              capture_output=True, stdin=subprocess.DEVNULL, timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        return None, ""
    return proc.returncode, proc.stdout.decode("utf-8", "replace")


def changed_files(repo, base):
    code, _out = git(repo, "rev-parse", "--verify", "--quiet", base + "^{commit}")
    if code is None:
        raise UsageError("--base needs git, which did not run")
    if code != 0:
        raise UsageError("--base %s is not a revision of %s" % (base, posix(repo)))
    _code, diff = git(repo, "diff", "--name-only", "--relative", base)
    _code, untracked = git(repo, "ls-files", "--others", "--exclude-standard")
    return sorted({posix(line.strip()) for line in (diff + untracked).splitlines() if line.strip()})


def check_tests(skill, report, base, changed):
    cid = "SBC-10"
    for path in skill.cli:
        if not test_files_naming(skill.repo, path):
            report.add(cid, "FAIL", skill.rel(path), 0, "no test file under scripts/tests names this script",
                       remediation="add a test file that runs the script on passing and failing inputs")
    if base is None:
        report.skip(cid, "not run: regression rule (pass --base REV to compare with a revision)")
        return
    scripts = [f for f in changed if f.startswith("scripts/") and f.endswith(".py")
               and not f.startswith("scripts/tests/")]
    tests = [f for f in changed if f.startswith("scripts/tests/")]
    test_text = {}
    for rel in tests:
        test_text[rel] = read_text(os.path.join(skill.repo, *rel.split("/")))[0] or ""
    for rel in scripts:
        name = os.path.basename(rel)
        stem = os.path.splitext(name)[0]
        if not any(name in text or stem in text for text in test_text.values()):
            report.add(cid, "FAIL", rel, 0, "changed since %s with no changed test that names it" % base,
                       remediation="add or change a test that fails without this change")
    if scripts and "CHANGELOG.md" not in changed:
        report.add(cid, "FAIL", "CHANGELOG.md", 0,
                   "scripts changed since %s but CHANGELOG.md did not" % base,
                   remediation="add a CHANGELOG entry for the change")


def install_targets(line):
    """Package names a doc line tells the reader to install."""
    names = []
    for match in INSTALL_RE.finditer(line):
        rest = match.group(3) or match.group(5) or match.group(8) or ""
        words = rest.replace('"', " ").replace("'", " ").split()
        skip_next = False
        for word in words:
            if skip_next:
                skip_next = False
                continue
            if word in ("-r", "--requirement", "-c", "-e", "--index-url", "--extra-index-url", "-p", "--with"):
                skip_next = True
                continue
            if word.startswith("-") or word.startswith("$") or word.startswith("<") or word.startswith("."):
                continue
            name = re.split(r"[=<>~!\[]", word)[0]
            if "@" in name[1:]:
                name = name[0] + name[1:].split("@")[0]
            name = name.strip(".,:)")
            if name and re.search(r"[A-Za-z]", name) and "/" not in name.lstrip("@").replace("/", "", 1):
                names.append(name)
            if match.group(4):
                break
    return names


def check_licence(skill, sources, report):
    cid = "SBC-11"
    wanted = []
    for doc in skill.docs:
        for i, line in enumerate(doc.lines):
            for match in GITHUB_RE.finditer(line):
                repo_name = match.group(2).rstrip(".")
                if repo_name.endswith(".git"):
                    repo_name = repo_name[:-4]
                wanted.append((doc, i + 1, "%s/%s" % (match.group(1), repo_name), "repo"))
            if doc.fenced[i]:
                spans = [line]
            elif INSTALL_WORD_RE.search(CODE_SPAN_RE.sub(" ", line)):
                spans = CODE_SPAN_RE.findall(line)
            else:
                # A command in a code span with no word outside it that tells
                # the reader to install it is an example, not a recommendation.
                spans = []
            for span in spans:
                if DOC_HOST_RE.search(span):
                    continue
                for name in install_targets(span):
                    wanted.append((doc, i + 1, name, "package"))
                for match in PIPED_INSTALL_RE.finditer(span):
                    wanted.append((doc, i + 1, match.group(1) or match.group(2), "installer from"))
    if not wanted:
        return
    if not sources.present:
        if any(name == "SOURCES.md" for name, _problem in sources.unread):
            report.add(cid, "FAIL", "SOURCES.md", 0, "SOURCES.md is not readable UTF-8 text; no licence was checked",
                       remediation="save the file as UTF-8")
        else:
            report.skip(cid, "not run: no SOURCES.md at the repo root")
        return
    for doc, line_no, name, kind in wanted:
        entries = sources.naming(name)
        line = doc.lines[line_no - 1]
        if not entries:
            report.add(cid, "FAIL", doc.rel, line_no,
                       "%s %s has no SOURCES.md or THIRD_PARTY_NOTICES.md entry" % (kind, name), line,
                       "add an entry that states its licence")
            continue
        text = "\n".join(entries)
        if NO_LICENCE_RE.search(text):
            copied = not NO_COPY_RE.search(text) or kind == "package"
            report.add(cid, "FAIL" if copied else "WARN", doc.rel, line_no,
                       "%s %s is recorded with no licence" % (kind, name), line,
                       "do not recommend, install or copy from it")
        elif not LICENCE_RE.search(text):
            report.add(cid, "FAIL", doc.rel, line_no,
                       "the entry for %s %s states no licence" % (kind, name), line,
                       "read the licence at the source and state it in the entry")


def check_install(skill, report, probes):
    cid = "SBC-12"
    for path in skill.cli:
        source = skill.source(path) or ""
        if "dont_write_bytecode" in source:
            continue
        if local_imports(path, source):
            report.add(cid, "WARN", skill.rel(path), 0,
                       "a run writes __pycache__ into the installed skill folder",
                       remediation="set sys.dont_write_bytecode = True before the local imports")
        elif loads_by_path(source):
            report.add(cid, "WARN", skill.rel(path), 0,
                       "a run writes __pycache__ beside the file it loads by path, "
                       "inside the installed skill folder when that file ships with the skill",
                       remediation="set sys.dont_write_bytecode = True before the file is loaded")
    # install.py copies a repo file only when a Markdown file names it as ${CLAUDE_SKILL_DIR}/<path>. A
    # command that runs scripts/x.py under its plain name works in the repo and not in the installed copy,
    # even when another line names the same file with the prefix: the plain path is read from the
    # user's folder, where the file is not.
    copied = {ref for _doc, _line, ref in skill.refs}
    for doc, line_no, ref in skill.plain_runs:
        in_skill = os.path.isfile(os.path.join(skill.dir, *ref.split("/")))
        if not in_skill:
            why = ("the plain path does not reach the installed copy" if ref in copied
                   else "so install.py does not copy it")
            report.add(cid, "FAIL", doc.rel, line_no,
                       "the doc runs %s without ${CLAUDE_SKILL_DIR}/, %s" % (ref, why),
                       doc.lines[line_no - 1],
                       "name the file as ${CLAUDE_SKILL_DIR}/%s so the installed skill has it" % ref)
    installer = os.path.join(skill.repo, "install.py")
    if probes is None:
        report.skip(cid, "not run: install proof (--no-run)")
        return
    if not os.path.isfile(installer):
        report.skip(cid, "not run: no install.py at the repo root")
        return
    target = os.path.join(probes.root, "installed-" + skill.name)
    code, output = run_script(installer, ["--target", target, "--skills", skill.name], probes.cwd,
                              probes.timeout * LONG_RUN_FACTOR)
    installed = os.path.join(target, skill.name)
    if code != 0 or not os.path.isfile(os.path.join(installed, "SKILL.md")):
        report.add(cid, "FAIL", skill.rel(os.path.join(skill.dir, "SKILL.md")), 0,
                   "install.py did not install the skill alone (exit %s)" % code,
                   first_line_of(output, "rror"), "run install.py --target DIR --skills %s and fix what it reports"
                   % skill.name)
        return
    for doc, line_no, ref in skill.refs:
        if not os.path.exists(os.path.join(installed, *ref.split("/"))):
            report.add(cid, "FAIL", doc.rel, line_no,
                       "%s is missing from the installed skill" % ref, doc.lines[line_no - 1],
                       "name the file as ${CLAUDE_SKILL_DIR}/%s in a Markdown file so install.py copies it" % ref)
    for path in skill.cli:
        rel_in_repo = skill.within(path) or skill.rel(path)
        copy = os.path.join(installed, *rel_in_repo.split("/"))
        if not os.path.isfile(copy):
            continue
        if path in probes.stopped:
            report.skip(cid, "not run: the installed copy of %s; the script %s earlier"
                        % (skill.rel(path), probes.stopped[path]))
            continue
        code, output = run_script(copy, ["--help"], probes.cwd, probes.timeout)
        if code != 0 or "Traceback (most recent call last)" in output:
            report.add(cid, "FAIL", skill.rel(path), 0,
                       "the installed copy does not run --help (exit %s)" % code,
                       first_line_of(output, "Error"), "make the script run from the installed folder alone")
            continue
        for named in sorted(set(HELP_PATH_RE.findall(output))):
            if not os.path.exists(os.path.join(installed, *named.split("/"))):
                report.add(cid, "FAIL", skill.rel(path), 0,
                           "--help names %s, which the installed skill lacks" % named,
                           first_line_of(output, named),
                           "name the file as ${CLAUDE_SKILL_DIR}/%s in a Markdown file, or drop it from the help"
                           % named)
    for base, dirs, _files in os.walk(installed):
        if "__pycache__" in dirs:
            report.add(cid, "FAIL", skill.rel(os.path.join(skill.dir, "SKILL.md")), 0,
                       "install.py copied a __pycache__ folder into %s" % rel_to(base, target))


def check_token_rules(skill, report, probes):
    cid = "SBC-13"
    for doc in skill.docs:
        if not doc.markdown:
            continue
        for i, line in enumerate(doc.lines):
            if doc.fenced[i]:
                continue
            for pattern, message, fix in TOKEN_RULE_PATTERNS:
                match = pattern.search(line)
                if match and not NEGATED_RE.search(line[max(0, match.start() - 160):match.start()]):
                    report.add(cid, "WARN", doc.rel, i + 1, message, line, fix)
    if probes is None:
        report.skip(cid, "not run: --self-test output size (--no-run)")
        return
    for path in skill.cli:
        if "--self-test" not in (skill.source(path) or "") or path in probes.stopped:
            continue
        code, output = probes.run(path, "self-test", ["--self-test"], long=True)
        if code is None:
            report.skip(cid, "not run: --self-test output size of %s; it %s" % (skill.rel(path), output))
            continue
        lines = output.splitlines()
        passing = [line for line in lines if PASS_LINE_RE.search(line)]
        if len(passing) >= 10:
            report.add(cid, "WARN", skill.rel(path), 0,
                       "--self-test prints %d passing lines (%d bytes)" % (len(passing), len(output.encode("utf-8"))),
                       passing[0], "print failing cases and one count line; keep the full list behind --verbose")


# ------------------------------------------------------------------ driver

def run_skill(skill, report, options, sources, probes, changed):
    only = options.only
    def wanted(cid):
        return only is None or cid in only
    # SBC-02 reads every text file the skill ships and every file its docs name, whatever the suffix.
    scan, seen, outside_problems = [], set(), []
    for doc in skill.files:
        if not is_this_checker(doc.path):
            seen.add(doc.path)
            scan.append(doc)
    for path in skill.outside + skill.scripts + skill.modules:
        if path in seen or is_this_checker(path):
            continue
        seen.add(path)
        doc = load_doc(path, skill.repo, outside_problems)
        if doc is not None:
            scan.append(doc)
    if wanted("SBC-01"):
        check_structure(skill, report)
        report_unread(outside_problems, report, "SBC-01")
    elif wanted("SBC-02"):
        report_unread(skill.problems + outside_problems, report, "SBC-02")
    else:
        report_unread([p for p in skill.problems if p[1] == "skipped-folder"], report, "SBC-02")
    if wanted("SBC-02"):
        check_forbidden(scan, report)
    if wanted("SBC-03") or wanted("SBC-04") or wanted("SBC-05"):
        check_labels(skill.label_docs, report, sources, skill.name)
    if wanted("SBC-05"):
        check_provenance(skill, sources, report)
    if wanted("SBC-06"):
        check_docs_match_code(skill, report, probes)
    if wanted("SBC-07"):
        check_gate_can_fail(skill, report, probes)
    if wanted("SBC-08"):
        check_crash_safety(skill, report, probes)
    if wanted("SBC-09"):
        check_windows(skill, report)
    if wanted("SBC-10"):
        check_tests(skill, report, options.base, changed)
    if wanted("SBC-11"):
        check_ruled_out(scan, report)
        check_licence(skill, sources, report)
    if wanted("SBC-12"):
        check_install(skill, report, probes)
    if wanted("SBC-13"):
        check_token_rules(skill, report, probes)


def shared_files(repo, problems):
    """(docs, others): the text files that belong to no single skill, read by --all.

    docs go through the label checks and the forbidden-figure check; others through the forbidden-figure
    check only. The test folder under scripts is left out: its fixtures quote the figures on purpose."""
    docs, others = [], []
    for name in sorted(os.listdir(repo)):
        path = os.path.join(repo, name)
        if os.path.isdir(path):
            continue
        (docs if name.lower().endswith(MARKDOWN_SUFFIXES) else others).append(path)
    for folder in SHARED_DOC_DIRS:
        if os.path.isdir(os.path.join(repo, folder)):
            for path in walk_files(os.path.join(repo, folder), None, problems, repo):
                (docs if is_prose(path) else others).append(path)
    for folder in SHARED_CODE_DIRS:
        if os.path.isdir(os.path.join(repo, folder)):
            others.extend(walk_files(os.path.join(repo, folder), None, problems, repo))
    scripts = os.path.join(repo, "scripts")
    if os.path.isdir(scripts):
        for name in sorted(os.listdir(scripts)):
            path = os.path.join(scripts, name)
            if os.path.isdir(path):
                continue
            (docs if name.lower().endswith(MARKDOWN_SUFFIXES) else others).append(path)
    def load(paths):
        loaded = []
        for path in paths:
            if is_this_checker(path):
                continue
            doc = load_doc(path, repo, problems)
            if doc is not None:
                loaded.append(doc)
        return loaded
    return load(docs), load(others)


def discover_skills(repo):
    return sorted(name for name in os.listdir(repo)
                  if os.path.isdir(os.path.join(repo, name)) and has_entry(os.path.join(repo, name), "SKILL.md"))


def cap_findings(findings):
    """At most MAX_LISTED findings per check and file; the rest are counted in one more finding."""
    listed, extra = [], {}
    for finding in findings:
        key = (finding["id"], finding["file"])
        if key not in extra:
            extra[key] = [0, "WARN", len(listed)]
        count = extra[key]
        if count[0] < MAX_LISTED:
            listed.append(finding)
            count[2] = len(listed)
        elif finding["severity"] == "FAIL":
            count[1] = "FAIL"
        count[0] += 1
    for (cid, file), (count, severity, at) in sorted(extra.items(), key=lambda item: -item[1][2]):
        if count > MAX_LISTED:
            listed.insert(at, {
                "id": cid, "severity": severity, "file": file, "line": 0,
                "message": "%d more findings of this check in this file are not listed" % (count - MAX_LISTED),
                "evidence": "", "remediation": "fix the listed findings and run the check again"})
    return listed


def summarise(report, options):
    only = options.only
    checks = []
    for cid, title in CHECKS:
        if only is not None and cid not in only:
            continue
        checks.append({"id": cid, "title": title, "status": report.status(cid), "notes": report.notes[cid]})
    counts = {status: sum(1 for c in checks if c["status"] == status) for status in ("PASS", "FAIL", "WARN", "SKIP")}
    findings = [f for f in report.findings if only is None or f["id"] in only]
    findings.sort(key=lambda f: (f["id"], f["file"], f["line"]))
    findings = cap_findings(findings)
    failed = counts["FAIL"] > 0 or (options.strict and (counts["WARN"] > 0 or counts["SKIP"] > 0))
    return {
        "checks": checks, "findings": findings, "passed": counts["PASS"], "failed": counts["FAIL"],
        "warned": counts["WARN"], "skipped": counts["SKIP"], "strict": bool(options.strict),
        "files_scanned": len(report.scanned),
        "windows_run": os.name == "nt",
        "console": "cp1252 set with PYTHONIOENCODING on Windows" if os.name == "nt" else
                   "cp1252 simulated with PYTHONIOENCODING on %s; not a Windows run" % sys.platform,
        "exit": EXIT_FAILED if failed else EXIT_OK,
    }


def print_text(summary, title, options):
    out = []
    for finding in summary["findings"]:
        where = finding["file"] + (":%d" % finding["line"] if finding["line"] else "")
        out.append("%-4s  %s  %s  %s" % (finding["severity"], finding["id"], where, finding["message"]))
        if options.verbose:
            if finding["evidence"]:
                out.append("      > " + finding["evidence"])
            if finding["remediation"]:
                out.append("      fix: " + finding["remediation"])
    for check in summary["checks"]:
        for note in check["notes"]:
            out.append("SKIP  %s  %s" % (check["id"], note))
        if options.verbose and check["status"] == "PASS":
            out.append("PASS  %s  %s" % (check["id"], check["title"]))
    total = len(summary["checks"])
    line = "%s: %d of %d checks passed" % (title, summary["passed"], total)
    extras = [("failed", summary["failed"]), ("warned", summary["warned"]),
              ("not fully run", summary["skipped"])]
    line += "".join(", %d %s" % (count, label) for label, count in extras if count)
    out.append(line + ".")
    if not options.no_run:
        out.append("Console: %s." % summary["console"])
    print("\n".join(out))


def forbidden_listing():
    lines = [
        "# Forbidden and restricted figures",
        "",
        "Generated by `skill-build-check.py --list-forbidden`. Do not edit by hand: a test compares this file",
        "with that output, and SBC-02 exempts this file only while the two are equal. The verdicts are the",
        "repo owner's verification list of 11 December 2026.",
        "",
        "## Never use (SBC-02)",
        "",
        "| id | figure | verdict |",
        "| --- | --- | --- |",
    ]
    seen = set()
    for fid, label, verdict, _pattern, _narrow, _wide in FORBIDDEN:
        if fid not in seen:
            seen.add(fid)
            lines.append("| %s | %s | %s |" % (fid, label, verdict))
    lines += [
        "",
        "Also never named in a skill (SBC-11): the repo `%s`, which the owner ruled out." % RULED_OUT_REPO,
        "",
        "## Quote only with these words on the same line (SBC-03)",
        "",
        "| id | figure | the line must also hold |",
        "| --- | --- | --- |",
    ]
    for rid, label, _pattern, _context, _required, words, _names in RESTRICTED:
        lines.append("| %s | %s | %s |" % (rid, label, words))
    lines += [
        "",
        "R02 is one worked example (150,000 to 2,000 tokens in one workflow). Quote it as that, never as a saving to expect:",
        "SBC-03 also fails a sentence that holds the figure, or that token pair, with words such as \"expect\",",
        "\"you will save\", \"guarantees\", \"typical\" or \"plan for\", unless the sentence denies them (\"do not expect\").",
        "Only the sentence that holds the figure is read.",
        "",
        "## Source types (SBC-04)",
        "",
        "A token, cost or benchmark figure names one of these on its own line: independent, provider",
        "self-eval, vendor claim, simulation. Accepted variants: vendor self-eval, author self-eval, provider",
        "pricing, own measurement. \"Not independent\" is not a source type.",
        "",
        "A line is not read as a quoted result when it is marked illustrative, hypothetical, worked example or",
        "own setting, or when it says never, do not or must not claim, quote, promise, say or write the",
        "figure. A line that sets a threshold, budget, limit or default, a display setting (zoom, opacity,",
        "width, height, contrast), \"at most\", \"at least\", \"no more than\", or a condition (\"if\" or \"when\"",
        "before the figure) is passed over too, unless a saving stands beside one of its figures.",
    ]
    return "\n".join(lines) + "\n"


def self_test():
    cases = []
    def case(name, ok):
        cases.append((name, bool(ok)))
    def figures(text):
        return [fid for _line, fid in scan_forbidden(text, True)]
    case("contradicted claim on one line", figures("The CLI is about 4x cheaper than MCP in tokens.") == ["F01"])
    case("contradicted claim across a paragraph",
         scan_forbidden("Prefer the CLI over MCP\nfor token use: it is\nabout 4x cheaper.\n", True) == [(3, "F01")])
    case("contradicted claim in words", figures("MCP costs four times the tokens of the CLI.") == ["F01"])
    case("innocent multiple", not figures("The build is 4x faster."))
    case("dropped figure", bool(figures("Elastic measured 63.6%.")))
    case("dropped figure under its heading", bool(figures("## Elastic\n\nIntro.\n\nIt measured 63.6%.\n")))
    case("innocent name", not figures("Elastic is a LangGraph user."))
    case("every forbidden rule compiles", len(FORBIDDEN_COMPILED) == len(FORBIDDEN))
    case("every restricted rule compiles", all(re.compile(rule[2]) for rule in RESTRICTED))
    case("restricted figure without its words",
         any(hit[2] for hit in restricted_hits("Input dominates ~100:1 (Manus, independent).")))
    case("restricted figure with its words",
         not any(hit[2] for hit in restricted_hits("Manus reports about 100:1 input to output (vendor claim).")))
    case("one worked example quoted as a saving to expect",
         expected_saving("Expect 98.7% fewer tokens (vendor claim, one worked example).") == "Expect")
    case("one worked example, told not to expect it",
         expected_saving("One example fell 98.7% (vendor claim, one example); do not expect that figure.") is None)
    case("unlabelled token figure", figure_kind("This saves 40% of tokens.") == "token")
    case("threshold is not a claim", figure_kind("Send 5% of traffic to the canary.") is None)
    case("label counts", has_source_type("40% fewer tokens (provider self-eval)"))
    case("negated label does not count", not has_source_type("40% fewer tokens (no independent reproduction)"))
    case("text open without encoding", encoding_findings("open('a')") == [(1, "FAIL", "open() without encoding")])
    case("binary open is fine", encoding_findings("open('a', 'rb')") == [])
    case("unguarded Unix-only import", bool(_windows_findings("import fcntl\n")))
    case("os.fdopen without encoding",
         encoding_findings("import os\nos.fdopen(3, 'w')") == [(2, "FAIL", "os.fdopen() without encoding")])
    case("python name before a computed item",
         [f[1] for f in _windows_findings("def f(script):\n    return ['python3', script]\n")] == ["WARN"])
    case("contradicted claim with odd spacing and a full-width sign",
         figures("MCP uses 4\u00a0\u00d7 the tokens of the CLI.") == ["F01"])
    case("line ends of every kind count as one line break",
         scan_forbidden("a\r\nb\rc\n\nElastic measured 63.6%.\n", True) == [(5, "F03")])
    case("a budget is not a saving", unlabelled_figure("Keep the tool output under 2,000 tokens.") is None)
    case("a saving beside a limit still needs a label",
         unlabelled_figure("At most 3 tools, which saves 40% of tokens.") is not None)
    case("a path that leaves the skill folder", unsafe_ref("../other/x.md") and not unsafe_ref("references/x.md"))
    case("install target", install_targets("pip install examplepkg==1.2") == ["examplepkg"])
    case("listing names every forbidden id", all(rule[0] in forbidden_listing() for rule in FORBIDDEN))
    failed = [name for name, ok in cases if not ok]
    for name in failed:
        print("FAIL  self-test case: %s" % name)
    print("self-test: %d of %d cases passed" % (len(cases) - len(failed), len(cases)))
    return EXIT_FAILED if failed else EXIT_OK


def _windows_findings(source):
    visitor = GuardVisitor()
    visitor.visit(ast.parse(source))
    return visitor.found


class Parser(argparse.ArgumentParser):
    def error(self, message):
        raise UsageError(message)


def parse_args(argv):
    parser = Parser(description="Check one skill folder against the build standard (SBC-01 to SBC-13).")
    parser.add_argument("skill_dir", nargs="?", help="the skill folder to check")
    parser.add_argument("--repo", help="the repo root (default: the folder above the skill)")
    parser.add_argument("--all", action="store_true", help="check every skill under --repo and the shared docs")
    parser.add_argument("--base", metavar="REV", help="compare with this git revision for the regression rule")
    parser.add_argument("--no-run", action="store_true", help="do not start the skill's scripts")
    parser.add_argument("--only", metavar="IDS", help="run only these checks, for example SBC-02,SBC-04")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    parser.add_argument("--strict", action="store_true", help="fail on a warning or a check that did not fully run")
    parser.add_argument("--verbose", action="store_true", help="print evidence, fixes and passing checks")
    parser.add_argument("--probe-timeout", metavar="SECONDS", type=float, default=PROBE_TIMEOUT,
                        help="stop a probed script after this long (default %d); --self-test and install.py get "
                             "%d times as long" % (PROBE_TIMEOUT, LONG_RUN_FACTOR))
    parser.add_argument("--list-forbidden", action="store_true", help="print the forbidden-figures file and exit")
    parser.add_argument("--output", metavar="FILE", help="with --list-forbidden: write the file here, as UTF-8 "
                                                         "with LF line ends, instead of printing it")
    parser.add_argument("--self-test", action="store_true", help="run the built-in cases and exit")
    options = parser.parse_args(argv)
    if options.only is not None:
        ids = {part.strip().upper() for part in options.only.split(",") if part.strip()}
        if not ids:
            raise UsageError("--only needs at least one check id")
        unknown = sorted(ids - set(CHECK_IDS))
        if unknown:
            raise UsageError("unknown check id: %s" % ", ".join(unknown))
        options.only = ids
    if options.base is not None and (not options.base.strip() or options.base.startswith("-")):
        raise UsageError("--base needs a git revision")
    if not 0 < options.probe_timeout <= 3600:
        raise UsageError("--probe-timeout needs a number of seconds between 0 and 3600")
    if options.output and not options.list_forbidden:
        raise UsageError("--output goes with --list-forbidden")
    return options


def needs_probes(options):
    if options.no_run:
        return False
    dynamic = {"SBC-06", "SBC-07", "SBC-08", "SBC-12", "SBC-13"}
    return options.only is None or bool(dynamic & options.only)


def run(options):
    if options.list_forbidden:
        data = forbidden_listing().encode("utf-8")
        if options.output:
            try:
                with open(options.output, "wb") as handle:
                    handle.write(data)
            except OSError as exc:
                raise UsageError("cannot write %s: %s" % (posix(options.output), exc.strerror or exc))
        elif hasattr(sys.stdout, "buffer"):
            sys.stdout.flush()
            sys.stdout.buffer.write(data)   # bytes, so Windows does not turn LF into CRLF
            sys.stdout.buffer.flush()
        else:
            sys.stdout.write(data.decode("utf-8"))
        return EXIT_OK
    if options.self_test:
        return self_test()
    if options.all:
        if options.skill_dir:
            raise UsageError("give a skill folder or --all, not both")
        if not options.repo:
            raise UsageError("--all needs --repo ROOT")
        repo = os.path.abspath(options.repo)
        if not os.path.isdir(repo):
            raise UsageError("not a folder: %s" % posix(options.repo))
        names = discover_skills(repo)
        if not names:
            raise UsageError("no skill folder under %s" % posix(options.repo))
        skill_dirs = [os.path.join(repo, name) for name in names]
    else:
        if not options.skill_dir:
            raise UsageError("give a skill folder, or --repo ROOT --all")
        skill_dir = os.path.abspath(options.skill_dir)
        if not os.path.isdir(skill_dir):
            raise UsageError("not a folder: %s" % posix(options.skill_dir))
        if not has_entry(skill_dir, "SKILL.md"):
            raise UsageError("not a skill folder (no SKILL.md): %s" % posix(options.skill_dir))
        if os.path.isdir(os.path.join(skill_dir, "SKILL.md")):
            raise UsageError("not a skill folder (SKILL.md is a folder): %s" % posix(options.skill_dir))
        repo = os.path.abspath(options.repo) if options.repo else os.path.dirname(skill_dir)
        if not os.path.isdir(repo):
            raise UsageError("not a folder: %s" % posix(options.repo))
        skill_dir = os.path.join(os.path.dirname(skill_dir), name_on_disk(skill_dir))
        skill_dirs = [skill_dir]
    changed = changed_files(repo, options.base) if options.base is not None else []
    sources = Sources(repo)
    probes = Probes(options.probe_timeout) if needs_probes(options) else None
    report = Report()
    try:
        for skill_dir in skill_dirs:
            try:
                run_skill(Skill(skill_dir, repo), report, options, sources, probes, changed)
            except Exception as exc:
                if not options.all:
                    raise
                # One skill that breaks the checker must not hide the findings of the others.
                first = "SBC-01" if options.only is None or "SBC-01" in options.only else sorted(options.only)[0]
                report.add(first, "FAIL", rel_to(skill_dir, repo), 0,
                           "internal error while checking this skill: %s: %s" % (type(exc).__name__, exc),
                           remediation="report this as a fault of the checker; this skill was not fully checked")
        if options.all:
            problems = []
            docs, others = shared_files(repo, problems)
            wanted = options.only
            if wanted is None or "SBC-02" in wanted:
                report_unread(problems, report, "SBC-02")
                check_forbidden(docs + others, report)
            else:
                report_unread([p for p in problems if p[1] == "skipped-folder"], report, "SBC-02")
            if wanted is None or "SBC-11" in wanted:
                check_ruled_out(docs + others, report)
            if wanted is None or wanted & {"SBC-03", "SBC-04"}:
                # CHANGELOG.md is a history log, not guidance: it is scanned for forbidden figures only.
                check_labels([d for d in docs if d.rel != "CHANGELOG.md"], report)
    finally:
        if probes is not None:
            probes.close()
    summary = summarise(report, options)
    title = "%d skills and the shared files" % len(skill_dirs) if options.all else os.path.basename(skill_dirs[0])
    if options.json:
        payload = dict(summary)
        payload["repo"] = posix(repo)
        if options.all:
            payload["skills_checked"] = len(skill_dirs)
        else:
            payload["skill"] = os.path.basename(skill_dirs[0])
        print(json.dumps(payload, indent=2, ensure_ascii=True))
    else:
        print_text(summary, title, options)
    return summary["exit"]


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    try:
        return run(parse_args(sys.argv[1:] if argv is None else argv))
    except UsageError as exc:
        print("skill-build-check: %s" % exc, file=sys.stderr)
        return EXIT_USAGE
    except SystemExit as exc:
        return exc.code if isinstance(exc.code, int) else EXIT_USAGE
    except Exception as exc:  # fail closed: one clean line, never a traceback
        print("skill-build-check: internal error: %s: %s" % (type(exc).__name__, exc), file=sys.stderr)
        return EXIT_USAGE


if __name__ == "__main__":
    sys.exit(main())
