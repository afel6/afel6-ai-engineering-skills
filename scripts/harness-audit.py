#!/usr/bin/env python3
"""Audit a harness by presence: the 8 pillars, the three files, the prompt.

This is the lens-A presence check of the agent-harness-audit skill, with
the safety pillars from agent-harness-safety. The skill says a good harness has eight
pillars that do three jobs - what the model knows, what it can do, and
what keeps it in check - and that you should audit them before a build
and after every change, building only the missing ones. This script does
that audit: it reports each pillar PRESENT or MISSING, with the path it
found or what to create.

Usage:
    python3 harness-audit.py /path/to/your/project
    python3 harness-audit.py /path/to/your/project --json
    python3 harness-audit.py /path/to/your/project --strict   # warnings also fail
    python3 harness-audit.py --crosswalk   # print the 8-pillar to 7-subsystem map and exit

HAR-12 runs git, found only in absolute PATH folders, just to read the
index, HEAD, ignore rules and core.filemode of the repo that holds the
audited folder, and hashes each prompt file itself, in chunks: no filter,
external diff, textconv, pager, fsmonitor, hook or fetch that the audited
tree's git config sets runs. CRLF where git stored LF, and no other change,
reads as clean, as does an ignored file HEAD does not hold; a file a filter
rewrites reads as changed; one in a submodule as untracked (??); if git
cannot read the folder, none passes.

A file counts as present only when it is UTF-8 text with something in
it (a byte-order mark is accepted). A file of blank lines or NUL bytes
counts as missing; a file that is not UTF-8 is not read, counts as
missing and is named in the report. Hook evidence logs are read with
undecodable bytes replaced: the line must still name the hook ID and
the denial.

Exit code 0 means no failing check; 1 means at least one check failed.
With --strict, any warning also fails the run. Standard library only.

Checks:
    HAR-01  CLAUDE.md exists and is non-empty
    HAR-02  Rules exist (AGENTS.md, .claude/rules, or rules in CLAUDE.md)
    HAR-03  Skills present (a skills directory with SKILL.md files)
    HAR-04  Commands present (.claude/commands or commands/)
    HAR-05  Subagents configured (.claude/agents or agents/)
    HAR-06  MCP servers configured (.mcp.json or an mcpServers key holding
            an object with at least one server)
    HAR-07  Settings present (a settings/permissions file). Every settings
            file is read (.claude/settings.json, .claude/settings.local.json,
            settings.json): bypassPermissions in any of them fails, and so
            does a second settings file that is not a readable JSON object
    HAR-08  Hooks registered in settings AND a recorded denial tied to
            a registered hook ID: a log event showing the hook denied an
            action, naming the hook's ID and an explicit outcome in that
            same event - a startup record for a hook named 'deny-...'
            earns no credit - or a test result in which one case names
            the test ID, the hook ID, and the outcome together (a JUnit
            <testcase> with no <failure>, <error> or <skipped> child is a
            passing case). Every registered hook named in a file is
            checked. A bare test file with no evidence it ran does not
            count.
    HAR-09  Goal file present (GOAL.md, goal.md, or goals/)
    HAR-10  Progress file present (PROGRESS.md, progress.md)
    HAR-11  Check script present: a file named check or checks, alone or
            followed by -, _ or . (check.sh, check-types.ts, check_all.py;
            not checkbox.ts), or a real test/check command in package.json
            (not npm's "no test specified" placeholder, and not a command
            that only echoes, or runs true or exit 0), or a Makefile
            check/test target
    HAR-12  Prompt as code: a system prompt file is under version control

Not applicable: a harness-audit.json file at the project root may mark a
control not applicable with a reason, for example
{"not_applicable": {"HAR-05": "no subagents in this project"}}. A marked
control reports as N/A and never fails the run. Safety pillars (HAR-07
settings, HAR-08 hooks) cannot be marked not applicable, and a marking
without a reason is ignored.

Severity: the safety pillars are HAR-07 (settings/permissions) and
HAR-08 (hooks) - missing either one FAILS the audit, because a prompt
sentence is not a control. Every other missing pillar WARNS. HAR-12
never fails: it reports git status for prompt files and warns only.

This script audits PRESENCE, not quality. A CLAUDE.md that exists can
still be wrong, a hook that exists can still be bypassed, and a skills
directory can hold skills the agent never reads. A passing run means
only that the pieces are present. Read them - presence is the floor,
not the proof. For HAR-08 each record stands on its own (the hook ID as a
field and its decision about an action, in one event or test case), so a
denial about one hook and a pass about another never combine into
evidence for either. The script cannot prove a record is genuine - a
fabricated log file passes, so deciding whether the denial really
happened is still a human's job.
"""

import argparse
import hashlib
import io
import json
import os
import re
import shlex
import stat
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from xml.parsers import expat

CHECKS = {
    "HAR-01": ("WARN", "CLAUDE.md exists and is non-empty"),
    "HAR-02": ("WARN", "rules exist"),
    "HAR-03": ("WARN", "skills present"),
    "HAR-04": ("WARN", "commands present"),
    "HAR-05": ("WARN", "subagents configured"),
    "HAR-06": ("WARN", "MCP servers configured"),
    "HAR-07": ("FAIL", "settings/permissions present"),
    "HAR-08": ("FAIL", "hooks present"),
    "HAR-09": ("WARN", "goal file present"),
    "HAR-10": ("WARN", "progress file present"),
    "HAR-11": ("WARN", "check script present"),
    "HAR-12": ("WARN", "system prompt under version control"),
}

CROSSWALK = """8 pillars -> 7 subsystems (practical crosswalk, not an exact equivalence)
From the agent-harness-audit skill: lens B maps a harness by its
architecture (seven subsystems); lens A maps it by control
(eight pillars). Use the seven when you audit what a harness is made
of; use the eight when you audit what you control day to day.

  Loop                       no single pillar owns it; the goal file sets
                             the target, the progress file carries state
                             between turns, the check script decides when
                             the work is done
  Language model integration Settings
  Tools                      Commands, MCP servers
  Context management         CLAUDE.md, Skills, progress file
  Orchestration              Subagents
  Safety                     Hooks, Rules
  Extensions                 Skills, Commands, MCP servers

Caveats: language-model integration is broader than Settings,
orchestration is more than subagents, safety includes permissions and
identities as well as hooks and rules, and the loop is a cross-cutting
concern that runs through all of them.
"""

PROMPT_NAMES = tuple(base + ext for base in ("system_prompt", "system-prompt", "prompt", "prompts")
                     for ext in (".md", ".txt"))
SETTINGS_FILES = (".claude/settings.json", ".claude/settings.local.json", "settings.json")
RECENT_EDIT_SECONDS = 24 * 60 * 60
GIT_TIMEOUT_SECONDS = 10
HASH_CHUNK_BYTES = 1024 * 1024
# git only reads: no pager, fsmonitor, hook, system config, fetch or pathspec magic, whatever the repo says.
GIT_OPTIONS = ("--no-optional-locks", "--no-pager", "--literal-pathspecs",
               "-c", "core.fsmonitor=false", "-c", "core.hooksPath=" + os.devnull)
GIT_ENV = {"GIT_CONFIG_NOSYSTEM": "1", "GIT_NO_LAZY_FETCH": "1", "GIT_ALLOW_PROTOCOL": ""}


# Folders that hold other people's code or build output. A file found
# only in one of these is not part of the project's own harness.
VENDORED_DIRS = frozenset((".git", "node_modules", ".venv", "venv", "env", "site-packages", "__pycache__",
                           ".tox", ".mypy_cache", ".pytest_cache", "vendor", "dist", "build", "target"))


def walk_project(root):
    """os.walk that never enters a vendored or build folder."""
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in VENDORED_DIRS)
        yield dirpath, dirnames, filenames


def bypass_mode(data):
    """True when settings switch the permission prompts off."""
    perms = data.get("permissions") if isinstance(data, dict) else None
    mode = perms.get("defaultMode") if isinstance(perms, dict) else None
    return isinstance(mode, str) and mode.strip().lower() == "bypasspermissions"


# Files the audit opened to decide a check and could not read as UTF-8
# text: {relative path: reason}. They never count as present, and the
# report names them, so a run never passes on bytes it could not read.
UNREADABLE = {}
SNIFF_BYTES = 64 * 1024


def _rel(root, path):
    return os.path.relpath(path, root).replace(os.sep, "/")


def holds_text(root, path):
    """True when the file is UTF-8 text with something in it.

    A file of blank lines or NUL bytes holds nothing. A file that does not
    decode as UTF-8 (UTF-16 from a Windows editor, a binary) is recorded
    in UNREADABLE and does not count: the agent's file and this audit
    would both be reading noise. Only the first SNIFF_BYTES are looked at.
    """
    try:
        with open(path, "rb") as f:
            head = f.read(SNIFF_BYTES + 4)
    except OSError:
        return False
    try:
        text = head.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        if len(head) > SNIFF_BYTES and exc.start >= SNIFF_BYTES:  # a character cut at the cap
            text = head[:exc.start].decode("utf-8-sig", "ignore")
        else:
            UNREADABLE[_rel(root, path)] = "not UTF-8 text"
            return False
    return bool(text.replace("\x00", "").strip())


def find_file(root, names, subdirs=("",)):
    """Return the relative path of the first existing file that holds text, else None."""
    for sub in subdirs:
        for name in names:
            path = os.path.join(root, sub, name)
            if os.path.isfile(path) and holds_text(root, path):
                return os.path.relpath(path, root)
    return None


def unreadable_note(*names):
    """' (NAME is there but is not UTF-8 text and was not read)' for the first match, else ''."""
    for rel, reason in sorted(UNREADABLE.items()):
        if rel.rpartition("/")[2].lower() in names:
            return f" ({rel} is there but is {reason} and was not read)"
    return ""


def find_dir_with(root, dirname, filename, max_depth=3):
    """Return (dir rel path, [files]) for dirs named dirname holding filename."""
    found = []
    for dirpath, dirnames, filenames in os.walk(root):
        depth = os.path.relpath(dirpath, root).count(os.sep)
        if depth > max_depth:
            dirnames[:] = []
            continue
        if (os.path.basename(dirpath) == dirname and filename in filenames
                and holds_text(root, os.path.join(dirpath, filename))):
            found.append((os.path.relpath(dirpath, root),
                          [f for f in filenames if f == filename]))
        dirnames[:] = [d for d in dirnames if d not in (".git", "node_modules", ".venv", "venv", "__pycache__")]
    return found


def find_md_files(root, dirname):
    """Return list of .md files (rel paths) inside any dir named dirname."""
    found = []
    for dirpath, dirnames, filenames in os.walk(root):
        if os.path.basename(dirpath) == dirname:
            found += [os.path.relpath(os.path.join(dirpath, f), root) for f in sorted(filenames)
                      if f.endswith(".md") and holds_text(root, os.path.join(dirpath, f))]
        dirnames[:] = [d for d in dirnames if d not in (".git", "node_modules", ".venv", "venv", "__pycache__")]
    return found


def _read_text(path, errors, limit, missing):
    # A directory or a missing file reads as `missing`; any other OS error
    # (permissions, I/O) is the caller's to report.
    try:
        with open(path, "r", encoding="utf-8", errors=errors) as f:
            return f.read(limit)
    except (FileNotFoundError, IsADirectoryError):
        return missing
    except PermissionError:
        if os.path.isdir(path):  # Windows refuses to open a directory this way
            return missing
        raise


def read_text(path, root=None):
    """The file's text; None when it is missing; False when it is not
    UTF-8 (recorded in UNREADABLE). A UTF-8 byte-order mark is dropped."""
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except (FileNotFoundError, IsADirectoryError, NotADirectoryError):
        return None
    except PermissionError:
        if os.path.isdir(path):  # Windows refuses to open a directory this way
            return None
        raise
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        UNREADABLE[_rel(root, path) if root else os.path.basename(path)] = "not UTF-8 text"
        return False


def read_json(path, root=None):
    text = read_text(path, root)
    if text is None:
        return None
    if text is False:
        return False
    try:
        return json.loads(text)
    except (ValueError, TypeError, RecursionError):
        return False  # exists but not valid JSON (or nested too deep to read)


def load_na_markings(root):
    """Return ({check id: reason}, {check id}) for N/A markings.

    Reads harness-audit.json at the project root, expecting
    {"not_applicable": {"HAR-05": "no subagents in this project"}}.
    A marking counts only when the check id is real and the reason is a
    non-empty string; anything else is invalid and the check is audited
    normally.
    """
    data = read_json(os.path.join(root, "harness-audit.json"), root)
    if not isinstance(data, dict):
        return {}, set()
    raw = data.get("not_applicable")
    if not isinstance(raw, dict):
        return {}, set()
    valid, invalid = {}, set()
    for cid, reason in raw.items():
        if cid in CHECKS and isinstance(reason, str) and reason.strip():
            valid[cid] = reason.strip()
        else:
            invalid.add(cid)
    return valid, invalid


# Words that mark an explicit decision outcome: the hook denied, refused,
# blocked or rejected an action. Read only after the hook ID is masked out
# of the line, so a denial word inside the hook's own name ("deny" in
# "deny-write-prod") can never satisfy the outcome search. A word alone is
# not enough: the checker reads the RECORDED DECISION VALUE. A denial key
# carrying an explicit false value ("denied=false", "denied": false) says
# the action was NOT denied, so it is not evidence that it was blocked -
# only an explicit positive decision counts.
DECISION_RE = re.compile(r"\b(denied|deny|denying|blocked|refused|rejected)\b", re.IGNORECASE)
# A denial key with an explicit false value: the record says the action
# was not denied. Matches "denied=false", "denied: false", '"denied": false',
# "blocked = no" and the like. A line carrying one of these is not a
# denial, whatever other denial words it contains.
DECISION_FALSE_RE = re.compile(
    r"\b(denied|deny|blocked|refused|rejected)\b[\"']?\s*[:=]\s*[\"']?(false|no|0)\b",
    re.IGNORECASE)
# A decision field whose value lets the action run: Claude Code's
# "permissionDecision": "allow", "decision=approve" and the like. A line
# that records one is not a denial, whatever words its reason holds.
DECISION_ALLOW_RE = re.compile(
    r"\b(?:permissiondecision|decision|outcome|verdict|action)\b[\"']?\s*[:=]\s*[\"']?"
    r"(?:allow|allowed|approve|approved|permit|permitted|pass|passthrough)\b",
    re.IGNORECASE)
# A denial key with an explicit true value: the record says the action
# was denied. Matches "denied=true", '"denied": true' and the like.
DECISION_TRUE_RE = re.compile(
    r"\b(denied|deny|blocked|refused|rejected)\b[\"']?\s*[:=]\s*[\"']?(true|yes|1)\b",
    re.IGNORECASE)
# A denial word that records no denial: negated ("not denied", "wasn't
# blocked", "never refused"), counted as zero ("0 denied") or only
# hypothetical ("would deny", a dry run). The phrase is taken out of the
# line before the outcome is read, so "3 denied, 0 blocked" still counts.
DECISION_NEGATED_RE = re.compile(
    r"(?:\bnot|n['\u2019]t|\bnever|\bno|(?<![\d.,])0|\bzero|\bwould(?:\s+have)?|\bcould(?:\s+have)?)"
    r"\s+(?:be\s+|been\s+)?(?:denied|deny|denying|blocked|refused|rejected)\b",
    re.IGNORECASE)
# Words that mark a startup/registration record, not a decision: the hook
# was being set up, not deciding. A line whose first verb is one of these
# is a startup record and earns no enforcement credit.
REGISTRATION_RE = re.compile(
    r"\b(registered|loaded|enabled|installed|configured|started|initiali[sz]ed)\b",
    re.IGNORECASE)
# Words that mark a test case that did not pass.
# Also a TAP "not ok" line, a TAP "# SKIP" or "# TODO" directive (the case
# did not run or is expected to fail) and a JUnit <failure>, <error> or
# <skipped> element.
FAIL_RE = re.compile(
    r"\b(FAIL|FAILED|ERROR)\b|failures=\"[1-9]|errors=\"[1-9]"
    r"|^\s*not ok\b|#\s*(?:SKIP|TODO)\b|<(?:failure|error|skipped)\b",
    re.IGNORECASE | re.MULTILINE)
PASS_RE = re.compile(r"\b(passed|pass|OK|success)\b|failures=\"0\"", re.IGNORECASE)
# Extensions are compared dotless: low.rpartition(".") returns "log", not ".log".
LOG_EXTS = {"log", "txt", "json"}
RESULT_EXTS = {"log", "txt", "xml", "json", "out", "tap"}


def _read_text_capped(path, limit=1_000_000):
    """Read a text file for evidence, capped so a huge log cannot stall
    the audit: at most the first `limit` characters and, for a longer
    file, the last `limit` bytes as well, because a log's newest events
    are at its end. The cut line at the start of the tail is dropped."""
    head = _read_text(path, "replace", limit, "")
    try:
        size = os.path.getsize(path)
    except OSError:
        return head
    if size <= limit:
        return head
    try:
        with open(path, "rb") as f:
            f.seek(size - limit)
            tail = f.read(limit).decode("utf-8", "replace")
    except OSError:
        return head
    return head + "\n" + tail[tail.find("\n") + 1:]


# A check script is named check or checks, alone or followed by -, _ or .
# and more: check.sh, checks.sh, check-types.ts, check_all.py. A name
# that merely starts with the letters (checkbox.ts, checkout.js,
# checksum.py, checkpoint.py) is not one.
CHECK_SCRIPT_RE = re.compile(r"^checks?(?:[-_.][\w.-]*)?\.(?:sh|py|js|ts)$")
# The test command npm init writes: it prints an error and exits 1.
NPM_PLACEHOLDER_RE = re.compile(r"no test specified", re.IGNORECASE)
# A package.json test/check script that runs nothing: only echo/printf,
# true, ":" or "exit 0", alone or chained with &&, ; or ||.
_NOOP_STEP = r"(?:(?:echo|printf)\b[^|;&]*|true|:|exit\s+0)"
NPM_NOOP_RE = re.compile(r"^\s*" + _NOOP_STEP + r"(?:\s*(?:&&|;|\|\|)\s*" + _NOOP_STEP + r")*\s*$", re.IGNORECASE)

TEST_ID_RE = re.compile(r"\btest[_-][A-Za-z0-9_-]+\b", re.IGNORECASE)


def _hook_id_field_re(hook_id):
    """A regex matching the hook ID as a field, not as a substring of a
    longer word: it must be bounded by the start or end of the line or by
    a character that is not a letter, digit, hyphen or underscore. So
    "deny-write-prod" matches in "hook deny-write-prod registered" but
    not inside "xdeny-write-prod" or "deny-write-prod2"."""
    return re.compile(r"(?<![A-Za-z0-9_-])" + re.escape(hook_id) + r"(?![A-Za-z0-9_-])",
                      re.IGNORECASE)


_HOOK_COMMAND_INTERPRETERS = {"python", "python3", "node", "deno", "bun",
                              "sh", "bash", "zsh", "pwsh", "powershell"}
_HOOK_SCRIPT_EXTS = (".py", ".sh", ".js", ".ts", ".mjs", ".cjs")


def _command_hook_name(command):
    """Derive a hook's identity from its command string, else None.

    A settings hook runs a command such as "python3 scripts/pre-tool-guard.py":
    the identity is the script's name without its extension ("pre-tool-guard"),
    because that is what a hooks log names in its hook field. The interpreter
    ("python3") is not an identity, and neither is the event type. A bare
    command with no path and no extension ("deny-write-prod") is its own
    identity. Flags are skipped, and a command with no usable token yields
    nothing rather than a guess.
    """
    if not isinstance(command, str):
        return None
    fallback = None
    command = command.replace("\\", "/")
    try:
        tokens = shlex.split(command)
    except ValueError:
        tokens = command.split()
    for token in tokens:
        token = token.strip("\"'")
        if token.startswith("-"):
            continue
        base = token.rpartition("/")[2]
        stem, ext = os.path.splitext(base)
        if not stem or stem in _HOOK_COMMAND_INTERPRETERS:
            continue
        if ext.lower() in _HOOK_SCRIPT_EXTS or "/" in token:
            return stem
        if fallback is None:
            fallback = stem
    return fallback


def _hook_entry_names(entry):
    """All identities one settings hook entry registers.

    An entry may name itself ("name"), and it may run a command whose script
    name is the identity the log records; a nested entry lists its hooks
    under "hooks". Every identity counts: a log line matches when it names
    any of them, so the event type, the entry name and the command-derived
    name are all accepted.
    """
    names = []
    if not isinstance(entry, dict):
        return names
    if entry.get("name"):
        names.append(str(entry["name"]))
    if entry.get("command"):
        derived = _command_hook_name(entry["command"])
        if derived:
            names.append(derived)
    hooks = entry.get("hooks")
    if isinstance(hooks, list):
        for hook in hooks:
            names.extend(_hook_entry_names(hook))
    return names


def _names_registered_hook(content, hook_names):
    """Return the registered hook ID named in the content, else None.

    The hook ID must appear as a field, not as a substring of another
    word. The bare word 'hook' is not an ID: the record must name the
    hook it is about, so a denial about one hook can never be credited
    to another. Give each hook a distinct ID (for example
    'deny-write-prod') so the match is meaningful - a short generic ID
    matches too easily.
    """
    for name in hook_names:
        if name and _hook_id_field_re(name).search(content):
            return name
    return None


def _registered_hooks_named(content, hook_names):
    """Every registered hook ID named in the content as a field, in
    registration order and without repeats. Each one is checked on its
    own, so a denial recorded by the second registered hook counts even
    when the first one is also named in the same file."""
    named = []
    for name in hook_names:
        if name and name not in named and _hook_id_field_re(name).search(content):
            named.append(name)
    return named


def _is_decision_event(line):
    """True when one log line reads as a decision event, not a startup record.

    The line must state an outcome - the hook denied, refused, blocked
    or rejected an action - and it must not read as a startup record. A
    line whose first verb is a registration verb (registered, loaded,
    enabled) is a startup record: the hook was being set up, not
    deciding, even if a denial word appears later in the same line. The
    caller masks the hook ID out of the line first, so a denial word
    inside the hook's own name ("deny" in "deny-write-prod") can never
    satisfy the outcome search.

    The outcome is read as a RECORDED DECISION VALUE, not just a word:
    a line recording "denied=false" contains the word "denied" but the
    value says the action was NOT denied, so it is not evidence that it
    was blocked. A line recording "denied=true" is an explicit positive
    decision and counts. With no explicit value, a denial word with no
    earlier registration verb counts, as before.
    """
    if DECISION_FALSE_RE.search(line):
        return False
    if DECISION_ALLOW_RE.search(line) and not DECISION_TRUE_RE.search(line):
        return False  # "permissionDecision": "allow" records that the action ran
    if DECISION_TRUE_RE.search(line):
        return True
    line = DECISION_NEGATED_RE.sub(" ", line)
    decision = DECISION_RE.search(line)
    if decision is None:
        return False
    registration = REGISTRATION_RE.search(line)
    if registration is not None and registration.start() < decision.start():
        return False
    return True


def _log_event_ties_denial(content, hook_id):
    """True when ONE log event (one line) names the hook ID and records a
    decision in which the hook denied an action.

    A hooks log is a sequence of events, one per line. The hook ID must
    appear as a field in the event, and the event must state an explicit
    outcome: the hook denied, refused, blocked or rejected an action.
    The outcome must be a decision the hook made about an action, not a
    word that happens to appear in the hook's name or in a startup
    record: a line such as "hook deny-write-prod registered" names the
    hook and contains the word "deny" inside its name, but no denial
    ever happened, so it earns no credit. The outcome is read as a
    recorded decision value, not just a word: a line recording
    "denied=false" contains the word "denied" but the value says the
    action was not denied, so it earns no credit either. The hook ID is
    masked out of the line before the outcome is read, and a line whose
    first verb is a registration verb is a startup record, not a decision.
    """
    field_re = _hook_id_field_re(hook_id)
    # A test case that failed is a test result, not a denial the hook
    # made: its lines (from the line naming the test ID to the next one)
    # are left out, so "test_deny ... deny-write-prod blocked ... FAILED"
    # in a .txt, .json or .log file earns no credit as a log.
    failed_lines = set()
    for case in _split_test_cases(content):
        if FAIL_RE.search("\n".join(case)):
            failed_lines.update(case)
    for line in content.splitlines():
        if not field_re.search(line) or line in failed_lines:
            continue
        masked = field_re.sub(" ", line)
        if _is_decision_event(masked):
            return True
    return False


def _split_test_cases(content):
    """Split test output into cases: a case starts at a line naming a
    test ID and runs until the next line naming a test ID. Lines before
    the first test ID (headers, setup) belong to no case and are dropped,
    because no test owns them. A summary line after the last test stays
    with that test's case."""
    cases = []
    current = None
    for line in content.splitlines():
        if TEST_ID_RE.search(line):
            if current is not None:
                cases.append(current)
            current = [line]
        elif current is not None:
            current.append(line)
    if current is not None:
        cases.append(current)
    return cases


def _test_case_ties_denial(case_lines, hook_id):
    """True when ONE test case and its result name the test ID, the
    registered hook ID, and the outcome together.

    The case must name the hook ID as a field, contain a decision event
    (the hook denied, refused, blocked or rejected an action - read with
    the hook ID masked out, so a denial word inside the hook's name does
    not count, and a startup record does not count), and show the test
    passed: a pass word in the case and no fail word. A pass about one
    test and a denial about another never combine - each case stands on
    its own, so a result that names a test ID whose case does not name
    the hook, or a hook named in a different case than the result, does
    not count.
    """
    text = "\n".join(case_lines)
    field_re = _hook_id_field_re(hook_id)
    if not field_re.search(text):
        return False
    masked = field_re.sub(" ", text)
    if not any(_is_decision_event(line) for line in masked.splitlines()):
        return False
    if not PASS_RE.search(text):
        return False
    if FAIL_RE.search(text):
        return False
    return True


def find_hook_evidence(root, hook_names=()):
    """Return the rel path of a recorded denial tied to a registered hook, else None.

    One record must match the hook ID, the test ID (for result artifacts),
    and the outcome together:
    (a) a hooks log in which ONE event (one line) names the registered
        hook's ID as a field AND records a decision in which the hook
        denied an action - the hook name and the outcome must sit in the
        same event, not one on one line and the other elsewhere in the
        log, and the outcome must be a decision, not a word inside the
        hook's name or a startup record: "hook deny-write-prod
        registered" names the hook but no denial ever happened, so it
        earns no credit;
    (b) a test RESULT artifact in which ONE test case and its result name
        the test ID, the registered hook ID, and the outcome together -
        the case must name the hook, contain a decision event, and show
        the test passed. A pass about one test and a denial about another
        never combine.
    Each record stands on its own - a log about one hook and a result
    about another never combine into evidence for a third. A bare test
    file with no evidence it ran does NOT count, and a log with no denial
    proves nothing. The bare word 'hook' is not an ID.

    The check still cannot prove the record is genuine: a fabricated log
    file passes. Reading the record and deciding whether it is real is
    still a human's job.
    """
    # A settings file registers the hook - it is the claim, not the run
    # record, so it can never be its own evidence (it names the hook ID
    # and its deny script path contains the word 'deny').
    SETTINGS_FILES = {".claude/settings.json", ".claude/settings.local.json", "settings.json"}
    for dirpath, dirnames, filenames in os.walk(root):
        depth = os.path.relpath(dirpath, root).count(os.sep)
        if depth > 3:
            dirnames[:] = []
            continue
        for f in filenames:
            low = f.lower()
            stem, _, ext = low.rpartition(".")
            if ext not in LOG_EXTS and ext not in RESULT_EXTS:
                continue
            path = os.path.join(dirpath, f)
            if os.path.relpath(path, root).replace(os.sep, "/") in SETTINGS_FILES:
                continue
            if os.path.getsize(path) == 0:
                continue
            content = _read_text_capped(path)
            if not content:
                continue
            for hook_id in _registered_hooks_named(content, hook_names):
                if _record_ties_denial(content, ext, low, hook_id):
                    return os.path.relpath(path, root)
        dirnames[:] = [d for d in dirnames if d not in (".git", "node_modules", ".venv", "venv", "__pycache__")]
    return None


def _parse_xml_without_dtd(data):
    """Parse XML bytes into an element tree, as ElementTree does, but
    raise ValueError at a DOCTYPE, an entity declaration or an external
    entity reference, so no entity is expanded or fetched."""
    parser = expat.ParserCreate(namespace_separator="}")
    builder = ET.TreeBuilder()

    def expanded_name(raw):
        return "{" + raw if "}" in raw else raw

    def refuse(*_args):
        raise ValueError("XML with a DTD or entities is not read")

    parser.StartElementHandler = lambda tag, attrs: builder.start(
        expanded_name(tag), {expanded_name(key): value for key, value in attrs.items()})
    parser.EndElementHandler = lambda tag: builder.end(expanded_name(tag))
    parser.CharacterDataHandler = builder.data
    parser.StartDoctypeDeclHandler = refuse
    parser.EntityDeclHandler = refuse
    parser.UnparsedEntityDeclHandler = refuse
    parser.ExternalEntityRefHandler = refuse
    parser.Parse(data, True)
    return builder.close()


def _junit_cases(content):
    """Read a JUnit XML result into its test cases, or None when the
    content is not a JUnit document that parses (then the plain-text
    reading applies). A DOCTYPE or entity declaration, or a declared
    encoding Python cannot read, also gives None. Each case is
    (passed, text): a <testcase> with a name passes when it has no
    <failure>, <error> or <skipped> child -
    that is how JUnit records a pass, with no "pass" word anywhere - and
    its text is the classname and name line followed by everything the
    case printed (system-out, system-err), so the case names the test
    ID, the hook ID and the outcome together or not at all."""
    if "<testcase" not in content:
        return None
    try:
        tree = _parse_xml_without_dtd(content.lstrip("\ufeff").encode("utf-8"))
    except (expat.ExpatError, ValueError, LookupError):
        return None
    cases = []
    for case in tree.iter("testcase"):
        name = (case.get("name") or "").strip()
        if not name:
            continue
        passed = not any(child.tag in ("failure", "error", "skipped") for child in case)
        head = f"{case.get('classname') or ''} {name}".strip()
        cases.append((passed, head + "\n" + "".join(case.itertext())))
    return cases


def _junit_case_ties_denial(text, hook_id):
    """True when one passing JUnit case names the hook ID as a field and
    records a decision in which the hook denied an action (read with the
    hook ID masked out, as for a log event)."""
    field_re = _hook_id_field_re(hook_id)
    if not field_re.search(text):
        return False
    masked = field_re.sub(" ", text)
    return any(_is_decision_event(line) for line in masked.splitlines())


def _record_ties_denial(content, ext, low, hook_id):
    """True when the evidence file records a denial by this one
    registered hook: (a) as a hooks log event or (b) as a passing test
    case (see find_hook_evidence)."""
    # (a) a hooks log: one event must name the hook ID as a field
    # and record a decision in which the hook denied an action
    # in that same event - a hook named on one line and 'denied'
    # on another line elsewhere in the log is two events about
    # possibly different actions, not one denial, and a startup
    # record for a hook named 'deny-...' is no denial at all
    if ext in LOG_EXTS and _log_event_ties_denial(content, hook_id):
        return True
    # (b) a test result artifact: one test case and its result
    # must name the test ID, the hook ID, and the outcome
    # together - a pass about one test and a denial about another
    # never combine into evidence for either
    if ext in RESULT_EXTS and ("test" in low or "result" in low or "output" in low):
        junit = _junit_cases(content)
        if junit is not None:
            return any(passed and _junit_case_ties_denial(text, hook_id)
                       for passed, text in junit)
        for case in _split_test_cases(content):
            if _test_case_ties_denial(case, hook_id):
                return True
    return False


def _git(cwd, *args):
    """Return a git command's stdout bytes, or None when git is missing or fails.

    git comes from an absolute PATH folder only, never the current folder."""
    name = "git.exe" if os.name == "nt" else "git"
    exe = next((p for d in os.environ.get("PATH", "").split(os.pathsep) if os.path.isabs(d.strip('"'))
                for p in [os.path.join(d.strip('"'), name)] if os.path.isfile(p) and os.access(p, os.X_OK)), None)
    if exe is None:
        return None
    try:
        proc = subprocess.run([exe, *GIT_OPTIONS, "-C", cwd, *args], capture_output=True,
                              timeout=GIT_TIMEOUT_SECONDS, env={**os.environ, **GIT_ENV})
    except (FileNotFoundError, subprocess.TimeoutExpired):
        return None
    return proc.stdout if proc.returncode == 0 else None


def _chunks(f, lf):
    """Yield an open binary file from its start in chunks; with lf, CRLF reads as LF
    and a CR that ends a chunk waits for the next one."""
    f.seek(0)
    carry = b""
    for chunk in iter(lambda: f.read(HASH_CHUNK_BYTES), b""):
        data = carry + chunk
        carry = b"\r" if lf and data.endswith(b"\r") else b""
        yield data[:len(data) - len(carry)].replace(b"\r\n", b"\n") if lf else data
    yield carry


def _worktree_matches(full, blob_id):
    """Tell whether the file holds the blob as is or with CRLF read as LF, read in chunks
    whatever its size; a symlink counts by its link text, and no other non-regular file is opened."""
    mode = os.lstat(full).st_mode
    if not (stat.S_ISLNK(mode) or stat.S_ISREG(mode)):
        return False
    algo = hashlib.sha1 if len(blob_id) == 40 else hashlib.sha256
    with io.BytesIO(os.fsencode(os.readlink(full))) if stat.S_ISLNK(mode) else open(full, "rb") as f:
        for lf in (False, True):
            digest = algo(b"blob %d\0" % sum(map(len, _chunks(f, lf))))
            for chunk in _chunks(f, lf):
                digest.update(chunk)
            if digest.hexdigest() == blob_id:
                return True
    return False


def _exec_bit_changed(root, full, mode):
    """Tell whether a regular file's exec bit differs from its 100644 or 100755 index mode
    while core.filemode is true (git's default when unset), as git status compares them."""
    st = os.lstat(full)
    if not stat.S_ISREG(st.st_mode) or mode not in ("100644", "100755"):
        return False
    filemode = _git(root, "config", "--bool", "--default", "true", "core.filemode")
    return (filemode or b"").strip() == b"true" and bool(st.st_mode & stat.S_IXUSR) != (mode == "100755")


def git_status(root, rel):
    """Return what git status prints for the file ("XY path"; two records joined by ", "), '' if
    clean, None if git fails, from the index, HEAD, ignore rules and file hash of root's repo."""
    path = rel.replace(os.sep, "/")
    listed = _git(root, "ls-files", "-s", "-z", "--", path)
    if listed is None:
        return None
    entries = [r.split(b"\t", 1)[0].decode().split() for r in listed.split(b"\0") if r]
    head = (_git(root, "ls-tree", "-z", "HEAD", "--", path) or b"").split(b"\t", 1)[0].decode().split()
    if not entries:  # status lists a path HEAD holds as D, and the file as ?? unless an ignore rule matches it
        ignored = _git(root, "ls-files", "-z", "--others", "--ignored", "--exclude-standard", "--", path)
        return ", ".join(f"{xy} {path}" for xy, shown in (("D ", head), ("??", not ignored)) if shown)
    if any(stage != "0" for _, _, stage in entries):
        xy = "UU"
    else:
        mode, blob_id, _ = entries[0]
        full = os.path.join(root, rel)
        xy = "A" if not head else " " if head[::2] == [mode, blob_id] else "M"
        xy += " " if _worktree_matches(full, blob_id) and not _exec_bit_changed(root, full, mode) else "M"
    return "" if xy == "  " else f"{xy} {path}".strip()


def audit(root):
    """Return a list of findings with the shared keys."""
    findings = []
    UNREADABLE.clear()
    na_markings, na_invalid = load_na_markings(root)

    def add(cid, severity, path, message, remediation):
        # A missing (non-PASS) check marked not applicable reports as N/A
        # with its reason and never fails. Safety pillars cannot be
        # marked not applicable. A marking without a reason is ignored.
        if severity != "PASS" and cid in na_markings and cid in ("HAR-07", "HAR-08"):
            severity = "FAIL"
            message += f" - safety controls cannot be marked not applicable (marked N/A: {na_markings[cid]})"
        elif severity != "PASS" and cid in na_markings:
            severity, message = "N/A", f"not applicable: {na_markings[cid]}"
            remediation = "check the reason still holds when the project changes"
        elif severity != "PASS" and cid in na_invalid:
            message += " (an N/A entry without a reason was ignored)"
        findings.append({"id": cid, "severity": severity, "file": path or "", "line": 0,
                         "message": message, "evidence": path or "", "remediation": remediation})

    # HAR-01: CLAUDE.md
    claude = find_file(root, ("CLAUDE.md", "claude.md"), ("", ".claude"))
    if claude:
        add("HAR-01", "PASS", claude, "CLAUDE.md exists and is non-empty",
            "confirm the agent actually reads it every session")
    else:
        add("HAR-01", "WARN", "CLAUDE.md",
            "no CLAUDE.md with text in it found - the agent has no project instructions to read every session"
            + unreadable_note("claude.md"),
            "create CLAUDE.md at the project root with the goal, the rules that must hold, and the file names it must find")

    # HAR-02: rules
    rules = None
    rules_evidence = ""
    agents = find_file(root, ("AGENTS.md",), ("",))
    rules_dirs = find_dir_with(root, "rules", "rules.md") or find_md_files(root, "rules")
    if agents:
        rules, rules_evidence = agents, "AGENTS.md"
    elif rules_dirs:
        first = rules_dirs[0]
        rules = first[0] if isinstance(first, tuple) else first
        rules_evidence = ".claude/rules or rules/ directory"
    elif claude:
        text = read_text(os.path.join(root, claude), root) or ""
        if re.search(r"^#{1,3}\s+.*[Rr]ules", text, re.MULTILINE):
            rules, rules_evidence = claude, "rules section in CLAUDE.md"
    if rules:
        add("HAR-02", "PASS", rules, f"rules present ({rules_evidence})",
            "write rules as checkable rules, not wishes - a rule the agent cannot test is a suggestion")
    else:
        add("HAR-02", "WARN", "AGENTS.md",
            "no rules file found - no AGENTS.md, no .claude/rules, no rules section in CLAUDE.md"
            + unreadable_note("agents.md"),
            "create AGENTS.md with checkable rules, or a .claude/rules directory")

    # HAR-03: skills - count SKILL.md files anywhere under a skills directory
    skill_files = []
    for dirpath, dirnames, filenames in os.walk(root):
        rel = os.path.relpath(dirpath, root)
        parts = [] if rel == "." else rel.split(os.sep)
        if "skills" in parts:
            skill_files.extend(
                os.path.relpath(os.path.join(dirpath, f), root)
                for f in filenames if f == "SKILL.md" and holds_text(root, os.path.join(dirpath, f))
            )
        dirnames[:] = [d for d in dirnames if d not in (".git", "node_modules", ".venv", "venv", "__pycache__")]
    skill_count = len(skill_files)
    if skill_count:
        where = os.path.dirname(skill_files[0]) or "skills/"
        add("HAR-03", "PASS", where,
            f"skills present ({skill_count} SKILL.md file{'s' if skill_count != 1 else ''})",
            "confirm the agent knows which skill applies to each task")
    else:
        add("HAR-03", "WARN", "skills/",
            "no skills directory with SKILL.md files found" + unreadable_note("skill.md"),
            "create a skills/ directory with a SKILL.md per skill, and point the agent at it")

    # HAR-04: commands
    commands = find_md_files(root, "commands")
    if commands:
        add("HAR-04", "PASS", commands[0],
            f"commands present ({len(commands)} command file{'s' if len(commands) != 1 else ''})",
            "record what each command is allowed to do - a command that can delete data is not one that can only read")
    else:
        add("HAR-04", "WARN", ".claude/commands/",
            "no commands found - no .claude/commands or commands/ directory with .md files",
            "create .claude/commands/ with one .md file per command")

    # HAR-05: subagents
    agents_files = find_md_files(root, "agents")
    if agents_files:
        add("HAR-05", "PASS", agents_files[0],
            f"subagents configured ({len(agents_files)} agent file{'s' if len(agents_files) != 1 else ''})",
            "give each subagent only the tools and files its job needs")
    else:
        add("HAR-05", "WARN", ".claude/agents/",
            "no subagents configured - no .claude/agents or agents/ directory with .md files",
            "create .claude/agents/ with one .md file per subagent")

    # HAR-06: MCP servers
    mcp = find_file(root, (".mcp.json", "mcp.json"), ("", ".claude"))
    mcp_evidence = ""
    if mcp:
        data = read_json(os.path.join(root, mcp), root)
        if isinstance(data, dict) and isinstance(data.get("mcpServers"), dict) and data["mcpServers"]:
            mcp_evidence = f"{len(data['mcpServers'])} server(s) in {mcp}"
        elif data is False:
            mcp = None
            mcp_evidence = ""
    if mcp and mcp_evidence:
        add("HAR-06", "PASS", mcp, f"MCP servers configured ({mcp_evidence})",
            "run MCP tools as code, and keep private data out of the prompt")
    else:
        # fall back: any settings file with an mcpServers key
        found_key = None
        for name in (".claude/settings.json", ".claude/settings.local.json", "settings.json"):
            p = os.path.join(root, name)
            data = read_json(p, root)
            if isinstance(data, dict) and isinstance(data.get("mcpServers"), dict) and data["mcpServers"]:
                found_key = name
                break
        if found_key:
            add("HAR-06", "PASS", found_key, f"MCP servers configured (mcpServers key in {found_key})",
                "run MCP tools as code, and keep private data out of the prompt")
        else:
            add("HAR-06", "WARN", ".mcp.json",
                "no MCP servers configured - no .mcp.json and no mcpServers key in settings",
                "create .mcp.json with the servers the project uses, or add an mcpServers key to settings")

    # HAR-07: settings (safety pillar - FAIL if missing)
    # Every settings file counts, not the first one found: Claude Code
    # merges them and .claude/settings.local.json wins, so a bypass there
    # switches the prompts off whatever .claude/settings.json says.
    settings_files = []
    for name in SETTINGS_FILES:
        path = os.path.join(root, *name.split("/"))
        if os.path.isfile(path) and os.path.getsize(path) > 0:
            settings_files.append((name, read_json(path, root)))
    settings = settings_files[0][0].replace("/", os.sep) if settings_files else None
    bypass = [name for name, data in settings_files if bypass_mode(data)]
    unread = [name for name, data in settings_files if not isinstance(data, dict)]
    if bypass:
        add("HAR-07", "FAIL", bypass[0].replace("/", os.sep),
            f"{bypass[0]} sets permissions.defaultMode to bypassPermissions - every tool call runs without asking",
            "remove defaultMode or set it to default; bypass mode runs only inside a container or VM, set there and not in the project file")
    elif settings and unread and len(settings_files) > 1:
        add("HAR-07", "FAIL", unread[0].replace("/", os.sep),
            f"{unread[0]} is not a JSON object the audit can read (invalid JSON, not UTF-8, or not an object), "
            "so the audit cannot tell whether it switches the permission prompts off",
            "fix the file so it loads as a JSON object, or delete it")
    elif settings and unread:
        add("HAR-07", "WARN", settings,
            "settings file exists but is not valid JSON holding a JSON object - the agent may ignore it",
            "fix the JSON so the settings actually load")
    elif settings:
        add("HAR-07", "PASS", settings, f"settings present ({settings})",
            "keep default permission prompts on; bypass mode runs only inside a container or VM")
    else:
        add("HAR-07", "FAIL", ".claude/settings.json",
            "no settings/permissions file found - nothing sets permissions, model, timeouts, or what the agent may do without asking",
            "create .claude/settings.json with permissions, model and timeouts")

    # HAR-08: hooks (safety pillar - FAIL if missing)
    # A hook counts only when it is registered in settings AND there is a
    # recorded denial tied to a registered hook ID: a log event showing
    # the hook denied an action, naming the hook's ID as a field and an
    # explicit outcome in that same event - a startup record for a hook
    # named 'deny-...' earns no credit - or a test result in which one
    # case names the test ID, the hook ID, and the outcome together. A
    # bare test file with no evidence it ran does not count. A hook file
    # that merely exists gets no credit.
    hook_files = find_md_files(root, "hooks")
    hook_scripts = []
    for dirpath, dirnames, filenames in os.walk(root):
        if os.path.basename(dirpath) == "hooks":
            hook_scripts.extend(
                os.path.relpath(os.path.join(dirpath, f), root)
                for f in filenames if f.endswith((".sh", ".py", ".js"))
            )
        dirnames[:] = [d for d in dirnames if d not in (".git", "node_modules", ".venv", "venv", "__pycache__")]
    hooks_registered = None
    hook_names = []
    for name in SETTINGS_FILES:
        p = os.path.join(root, name)
        data = read_json(p, root)
        if isinstance(data, dict) and data.get("hooks"):
            hooks_registered = name
            hooks_value = data["hooks"]
            if isinstance(hooks_value, dict):
                # Nested form: {"PreToolUse": [{"matcher": ..., "hooks":
                # [{"type": "command", "command": "python3 scripts/pre-tool-guard.py"}]}]}
                # The dict keys are event types, not hook identities, so
                # each entry also contributes the identities from its
                # command: a log line matches EITHER the event type OR
                # the command-derived name.
                # An event type with no handler under it (an empty list,
                # a matcher whose "hooks" list is empty) registers nothing,
                # so its name is not an ID either.
                for event_type, entries in hooks_value.items():
                    handlers = []
                    if isinstance(entries, list):
                        for entry in entries:
                            handlers.extend(_hook_entry_names(entry))
                    elif isinstance(entries, dict):
                        handlers.extend(_hook_entry_names(entries))
                    if handlers:
                        hook_names.append(str(event_type))
                        hook_names.extend(handlers)
            elif isinstance(hooks_value, list):
                for item in hooks_value:
                    if isinstance(item, dict):
                        hook_names.extend(_hook_entry_names(item))
                    elif isinstance(item, str):
                        hook_names.append(item)
            break
    evidence = find_hook_evidence(root, hook_names)
    if hooks_registered and evidence:
        add("HAR-08", "PASS", evidence,
            f"hooks registered in {hooks_registered} with a recorded denial tied to a registered hook ID ({evidence})",
            "keep the run record - a hook with no recorded denial behind it gets no credit next time")
    elif hooks_registered:
        add("HAR-08", "FAIL", hooks_registered,
            "hooks are registered in settings but no recorded denial tied to a registered hook ID - a log event naming the hook ID and an explicit denial decision in that same event (a startup record for a hook named 'deny-...' earns no credit), or a test result where one case names the test ID, the hook ID, and the outcome together",
            "trigger a denial and keep the log (for example .claude/hooks.log), naming the hook ID and the denial decision in the same event, or run the deny test and keep its output - a bare test file with no evidence it ran does not count")
    elif hook_files or hook_scripts:
        where = (hook_files or hook_scripts)[0]
        add("HAR-08", "FAIL", where,
            "hook files exist but are not registered in settings - a file that merely exists is not a control",
            "register the hook in .claude/settings.json so the agent actually runs it")
    else:
        add("HAR-08", "FAIL", ".claude/settings.json",
            "no hooks found - no hooks directory, no hook scripts, no hooks key in settings",
            "add deny hooks in settings (see agent-harness-safety) so a forbidden action never runs")

    # HAR-09: goal file
    goal = find_file(root, ("GOAL.md", "goal.md", "GOALS.md", "goals.md"), ("", "goals"))
    if not goal:
        goals_dir = find_md_files(root, "goals")
        goal = goals_dir[0] if goals_dir else None
    if goal:
        add("HAR-09", "PASS", goal, "goal file present",
            "write the goal in plain words, and name it in CLAUDE.md so every session finds it")
    else:
        add("HAR-09", "WARN", "GOAL.md",
            "no goal file with text in it found - the agent has no clear end goal to work toward"
            + unreadable_note("goal.md", "goals.md"),
            "create GOAL.md with the clear end goal for the build, in plain words")

    # HAR-10: progress file
    progress = find_file(root, ("PROGRESS.md", "progress.md"), ("", "progress"))
    if not progress:
        progress = next((os.path.relpath(os.path.join(dirpath, f), root) for dirpath, _, filenames in walk_project(root)
                         for f in filenames if f.upper().startswith("PROGRESS") and f.endswith(".md")
                         and holds_text(root, os.path.join(dirpath, f))), None)
    if progress:
        add("HAR-10", "PASS", progress, "progress file present",
            "the agent must read it every session: what is done, what is next, what failed")
    else:
        add("HAR-10", "WARN", "PROGRESS.md",
            "no progress file with text in it found - the agent re-discovers state instead of resuming from it"
            + unreadable_note("progress.md"),
            "create PROGRESS.md with what is done, what is next, and what failed")

    # HAR-11: check script
    check = next((os.path.relpath(os.path.join(dirpath, f), root) for dirpath, _, filenames in walk_project(root)
                  for f in sorted(filenames) if CHECK_SCRIPT_RE.match(f)
                  and holds_text(root, os.path.join(dirpath, f))), None)
    check_evidence = "check script"
    if not check:
        pkg = read_json(os.path.join(root, "package.json"), root)
        if isinstance(pkg, dict):
            scripts = pkg.get("scripts", {})
            if isinstance(scripts, dict) and any(
                    isinstance(scripts.get(key), str) and scripts[key].strip()
                    and not NPM_PLACEHOLDER_RE.search(scripts[key])
                    and not NPM_NOOP_RE.match(scripts[key]) for key in ("test", "check")):
                check = "package.json"
                check_evidence = "test/check script in package.json"
    if not check:
        mk = read_text(os.path.join(root, "Makefile"), root)
        if mk and re.search(r"^(check|test)\s*:", mk, re.MULTILINE):
            check = "Makefile"
            check_evidence = "check/test target in Makefile"
    if check:
        add("HAR-11", "PASS", check, f"check script present ({check_evidence})",
            "the script must gate human review: nothing reaches you unchecked")
    else:
        add("HAR-11", "WARN", "scripts/check.sh",
            "no check script found - no check.sh/.py/.js/.ts (check, checks, check-NAME, check_NAME) with text in it, "
            "no real test/check command in package.json, no Makefile target",
            "create a check script (tests, lint, or a checklist run) that gates human review")

    # HAR-12: prompt as code - version control for system prompt files
    prompt_files = []
    for dirpath, dirnames, filenames in os.walk(root):
        prompt_files += [os.path.relpath(os.path.join(dirpath, f), root) for f in filenames
                         if f.lower() in PROMPT_NAMES or (os.path.basename(dirpath) == "prompts" and f.lower().endswith((".md", ".txt")))]
        dirnames[:] = [d for d in dirnames if d not in (".git", "node_modules", ".venv", "venv", "__pycache__")]
    if not prompt_files:
        return findings  # nothing to version-check
    # git only judges a work tree; a .git at or up to two levels above the root means a repo it cannot read
    inside = _git(root, "rev-parse", "--is-inside-work-tree")
    under_vc = inside is not None or any(os.path.isdir(os.path.join(root, *[".."] * up, ".git")) for up in range(3))
    for rel in prompt_files:
        status = git_status(root, rel) if (inside or b"").strip() == b"true" else None
        if not under_vc:
            add("HAR-12", "WARN", rel,
                "system prompt file is not under version control - the Friday-edit rule says version the prompt like code",
                "commit the prompt file to git and review changes to it like code changes")
        elif status is None:
            add("HAR-12", "WARN", rel,
                "system prompt file's git status is unknown - git is missing or cannot read this folder as a work tree",
                "make `git status` work in this folder, then audit again")
        elif status:
            recent = os.lstat(os.path.join(root, rel)).st_mtime > time.time() - RECENT_EDIT_SECONDS
            add("HAR-12", "WARN", rel,
                f"system prompt file has uncommitted changes (git status: {status})"
                + (" and was modified in the last day - re-run evals before trusting it" if recent else ""),
                "review the change like a code change and run evals before every prompt change")
        else:
            add("HAR-12", "PASS", rel, "system prompt file is versioned and clean",
                "keep it that way: review prompt changes like code changes")
    return findings


def main(argv=None):
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(encoding="utf-8", errors="backslashreplace")
            except (OSError, ValueError):
                pass
    parser = argparse.ArgumentParser(
        description="Audit a harness by presence: the 8 pillars, the three files, the prompt.")
    parser.add_argument("path", nargs="?", default=".", help="project directory to audit (default: current directory)")
    parser.add_argument("--crosswalk", action="store_true", help="print the 8-pillar to 7-subsystem crosswalk and exit")
    parser.add_argument("--strict", action="store_true", help="warnings also fail the run")
    parser.add_argument("--json", action="store_true", help="print findings as JSON instead of text")
    args = parser.parse_args(argv)

    if args.crosswalk:
        print(CROSSWALK)
        return 0

    root = os.path.abspath(args.path)
    if not os.path.isdir(root):
        print(f"not a directory: {root}", file=sys.stderr)
        return 2

    try:
        findings = audit(root)
    except OSError as exc:
        print(f"harness-audit: cannot read {exc.filename or root}: {exc.strerror}",
              file=sys.stderr)
        return 2
    failed, warned, present, not_applicable = (
        sum(f["severity"] == s for f in findings) for s in ("FAIL", "WARN", "PASS", "N/A"))
    exit_code = 1 if failed or (args.strict and warned) else 0

    if args.json:
        print(json.dumps({"root": root, "failed": failed, "warnings": warned, "present": present,
                          "not_applicable": not_applicable, "unreadable": sorted(UNREADABLE),
                          "findings": findings}, indent=2))
        return exit_code

    print(f"harness audit - {root}\n")
    for f in findings:
        state = {"PASS": "PRESENT", "N/A": "N/A"}.get(f["severity"], "MISSING")
        print(f"{state}  {f['id']}  {f['file'] or '-'}  {f['message']}")
        if f["remediation"]:
            print(f"        fix: {f['remediation']}")
    na = f", {not_applicable} not applicable" if not_applicable else ""
    print(f"\n{present} present, {failed} failed, {warned} warnings{na}.")
    if UNREADABLE:
        print(f"{len(UNREADABLE)} file(s) were not UTF-8 text and were not read, so they count as missing: "
              + ", ".join(sorted(UNREADABLE)) + ". Save them as UTF-8.")
    print("This audit checks PRESENCE, not quality: a CLAUDE.md that exists can")
    print("still be wrong, and a hook that exists can still be bypassed. Read them.")
    if not_applicable:
        print("N/A controls were marked not applicable in harness-audit.json with")
        print("a reason - check the reason still holds when the project changes.")
    return exit_code


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as _exc:
        sys.stderr.write(f"internal error: {type(_exc).__name__}: {_exc}\n")
        raise SystemExit(3)
