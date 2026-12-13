#!/usr/bin/env python3
"""Runtime pre-tool guard: block destructive tool calls before they run.

The runtime half of the agent-harness-safety skill: a PreToolUse hook for Claude Code and a BeforeTool hook for Gemini
CLI. Payload (code.claude.com/docs/en/hooks, gemini-cli docs/hooks): one UTF-8 JSON object on stdin with
hook_event_name, tool_name, tool_input and cwd. Exit 2 blocks the call with stderr as the reason; exit 0 leaves the
normal flow.

It blocks recursive deletes, deletes of files a command picks itself (find -delete, git clean -fdx, rsync --delete,
shred), fetches and proxies to hosts off the allowlist, a download a shell runs as code ($(curl ...), iex (irm ...)),
reads and writes of .env files (templates pass) and dotenv list, get and -p, environment dumps, writes to this script
and the settings that register it (a fetch's output file and a path piped to a writer included), text piped into a shell
that echo or printf did not write as plain text, and query-injection shapes in MCP tools (in Gemini CLI, any tool it
does not know by name). Any tool it does not know by name is judged by its command, cmd, url, ws.url and path fields;
text handed to pwsh, bash or cmd is read with that shell's rules. Every form, and what passes, is listed in
agent-harness-safety/references/pre-tool-guard.md.

It fails closed: input that is not a UTF-8 JSON object, a missing field, text past MAX_JUDGED_CHARS or MAX_QUERY_CHARS,
and any internal error exit 2 with one line on stderr, and a second line when the log write fails. An unknown hook event
is allowed and logged. It reads the command text without running it, so code that builds a delete or a fetch at runtime
(eval of a variable, python -c) passes, and a curl whose host is only a variable is allowed with an unresolved-host
note.

Allowlist: empty, so every host a fetch, a WebFetch URL or a URL field names is blocked until hosts are added with
--allow-hosts in the hook command, PRE_TOOL_GUARD_ALLOWED_HOSTS (comma-separated) or ALLOWED_HOSTS below.
--allow-any-host counts every host as allowed instead: only the allowlist test changes, so a URL that names no host
(file:, mailto:), a fetch target it cannot read, an unsafe WebFetch URL, a .env upload and every other rule still block.
Nothing in a payload or the environment turns it on.

Log: denials and allows it could not fully judge, one JSON line each in .claude/hooks.log under the payload's cwd, never
the command, a host, a URL or file contents. A denial line is the evidence harness-audit.py asks for under HAR-08.

Beside it, loaded by path: pre_tool_guard_shell.py and pre_tool_guard_bash.py (without either, every call with command
or path text is blocked), pre_tool_guard_queries.py (without it every MCP call is blocked), pre_tool_guard_fetch.py
(without it every fetch, certutil and bitsadmin call, URL field, read, printf and command with an = in a word is
blocked) and pre_tool_guard_selftest.py (--self-test cases).

Usage (Python 3.10+, standard library only; exit 2 blocks, 0 allows):
    python pre-tool-guard.py < payload.json
    python pre-tool-guard.py --allow-hosts pypi.org,files.pythonhosted.org < payload.json
    python pre-tool-guard.py --allow-any-host < payload.json
    python pre-tool-guard.py --self-test
"""

import argparse
import collections
import functools
import importlib.util
import json
import os
import re
import sys
import types
from datetime import datetime, timezone

# A run from an installed skill must leave the skill folder as it was
# installed. Python would write a __pycache__ folder beside the Python
# files this script loads, so bytecode writing is switched off first.
sys.dont_write_bytecode = True

HOOK_ID = "pre-tool-guard"
# The folder of this script, which holds its query patterns and self-test cases.
HERE = os.path.dirname(os.path.abspath(__file__))
LOG_REL_PATH = os.path.join(".claude", "hooks.log")

# EMPTY on purpose: every outbound fetch is blocked until the operator
# adds the hosts this project fetches from (see the docstring).
ALLOWED_HOSTS = ()

# Tools this guard knows by name, per host. Any other tool is judged by the fields it carries (_check_fields), an MCP
# tool (in Gemini CLI, any other tool) is checked for query injections too, and an allowed one is logged as
# unjudged-tool.
SHELL_TOOLS = {"claude-code": ("Bash", "PowerShell"), "gemini-cli": ("run_shell_command",)}
FILE_TOOLS = {"claude-code": ("Read", "Write", "Edit", "MultiEdit", "NotebookEdit", "Grep", "Glob"),
              "gemini-cli": ("read_file", "write_file", "replace")}
FETCH_TOOLS = {"claude-code": ("WebFetch",), "gemini-cli": ("web_fetch",)}
EVENTS = {"PreToolUse": "claude-code", "BeforeTool": "gemini-cli"}
MCP_TOOL_PREFIX = "mcp__"
# Per file tool: the field it cannot run without, and the fields that name what it touches. Grep's pattern is a search
# regex, not a path, so only its path and glob are judged. Any other file tool needs one of PATH_FIELDS.
FILE_TOOL_FIELDS = {
    "Grep": ("pattern", ("path", "glob")),
    "Glob": ("pattern", ("pattern", "path")),
    "NotebookEdit": ("notebook_path", ("notebook_path",)),
}
PATH_FIELDS = ("file_path", "path")
# Any other tool: a string command or cmd is shell text (Monitor runs it in the Bash tool's shell; any other is read as
# Bash and as PowerShell, since the guard cannot tell which runs it), url and ws.url are fetch targets, and these fields
# (a string or a list of strings) name files.
COMMAND_FIELDS = ("command", "cmd")
FIELD_PATHS = ("path", "file_path", "paths", "include", "dir_path", "source", "destination", "from", "to")
COMMAND_DIALECTS = {"Monitor": ("bash",)}
OTHER_DIALECTS = ("bash", "powershell")
# Gemini CLI tools that only read: their paths get the .env rule, not the guard-file one.
GEMINI_READERS = ("grep_search", "search_file_content", "glob", "list_directory", "read_many_files")
# Caps, in characters, on the command, URL and path text and on the query text a call carries; past one the call is
# blocked. At each cap the slowest input measured on 2026-12-06 was answered in under 2 s (see the reference).
JUDGED_FIELDS = COMMAND_FIELDS + ("url", "notebook_path", "glob") + FIELD_PATHS
MAX_JUDGED_CHARS = 16000
MAX_QUERY_CHARS = 60000
TOO_LARGE_REASON = "the call carries more than %d characters of %s text, so the pre-tool guard blocked it"
ENV_FILE_REASON = "reading or writing a .env file is blocked by the pre-tool guard"

# A bare call to one of these dumps the environment (or the shell state) to stdout, so it is blocked only with no
# arguments at all: `export FOO=1` and `set -e` are ordinary and allowed.
ENV_DUMP_COMMANDS = ("env", "printenv", "export", "set")
# Words before a dump that leave it bare: sudo env and exec env still dump.
ENV_DUMP_RUNNERS = ("sudo", "doas", "exec", "command", "builtin")
# PowerShell's environment drive: listing it dumps every variable. In Bash text (a JS or YAML
# key) it counts only where the text may reach PowerShell (_may_reach_powershell), and in all of
# Gemini CLI's shell tool, which runs in powershell.exe on Windows.
ENV_DRIVE_WORDS = ("env:", "env:/", "env:*", "env:/*")
POWERSHELL_RUNNERS = frozenset(("pwsh", "powershell", "ssh"))

# Commands that run another command: in a segment that starts with one of these, a delete or a fetch is looked for at
# every word, and quoted words are judged as commands of their own.
WRAPPER_COMMANDS = frozenset((
    "sudo", "doas", "su", "env", "command", "builtin", "exec", "nohup", "time", "nice",
    "timeout", "stdbuf", "xargs", "find", "watch", "ssh", "wsl", "sh", "bash", "zsh",
    "dash", "ksh", "fish", "pwsh", "powershell", "cmd", "eval", "iex",
    "invoke-expression", "start-process", "saps", "start", "foreach-object", "trap",
    "source", ".", "&", "busybox", "toybox", "chroot", "setsid", "flock", "strace", "ltrace",
    "winpty", "script", "ionice", "taskset", "unshare", "chrt", "numactl",
))
# Interpreters a wrapper hands text to, and the rules that text is read by
# (pwsh -c "rm -r x" is PowerShell's rm, bash -c 'rm -r x' is Bash's).
INTERPRETERS = {"pwsh": "powershell", "powershell": "powershell", "cmd": "cmd",
                **dict.fromkeys(("sh", "bash", "zsh", "dash", "ksh", "fish"), "bash")}
# Shells that run text piped into them (iex runs the piped string; in Bash, source and . run it through /dev/stdin).
PIPE_SHELLS = {**INTERPRETERS, "iex": "powershell", "invoke-expression": "powershell", "source": "bash", ".": "bash"}
# Commands that may run a heredoc body written to a file or change what cat, tee, python or node runs, the shells by
# family (rbash, ksh93, bash5, yash, posh), and the target names that make a body a script.
BODY_RUNNERS = frozenset(PIPE_SHELLS).union("eval trap hash enable alias function".split())
SHELL_RE = re.compile(r"(?:r?(?:ba|z)|(?:m|l|o|pd|r)?k|[ady]?a|po|[oy]|t?c)?sh(?:-?[\d.]+)?|fish")
SCRIPT_NAME_RE = re.compile(r"\.(?:sh|bash|zsh|ksh|ps1|psm1|bat|cmd)$")
# Commands that read the rest of their line as one command line: cmd /c r^d /s x is rd /s x, and eval 'rm -r' '-f x' is
# rm -r -f x. Past MAX_NESTED_LINES of them in one command, the call is blocked rather than read line by line.
LINE_RUNNERS = frozenset(("cmd", "eval"))
MAX_NESTED_LINES = 4
# PowerShell Remove-Item and its aliases, and cmd's rd and del: a
# recurse switch alone deletes a tree. In PowerShell rm is one of them.
PS_DELETE_COMMANDS = frozenset(("remove-item", "ri", "del", "erase", "rd", "rmdir"))
FETCH_COMMANDS = frozenset(("curl", "wget", "iwr", "irm", "invoke-webrequest", "invoke-restmethod"))
# Windows downloaders, judged like iwr (pre_tool_guard_fetch.DOWNLOADERS picks their URLs).
FETCHERS = FETCH_COMMANDS | {"start-bitstransfer", "bitsadmin", "certutil"}
# The verbs a Bash glob command word (/usr/bin/r?, ha?h) is matched against.
KNOWN_VERBS = WRAPPER_COMMANDS | PS_DELETE_COMMANDS | FETCH_COMMANDS | BODY_RUNNERS | {"rm"}
# What xargs may run only with text that echo or printf wrote.
XARGS_DANGER = (KNOWN_VERBS | FETCHERS) - {"find"}
EGRESS_RULE = "curl-non-allowlisted-host"
# Builtins that store what they read in a variable they name (read NAME, printf -v NAME).
ROUTE_READERS = frozenset(("read", "mapfile", "readarray", "printf"))
PIPED_REASON = ("text piped into a shell (sh, bash, pwsh, cmd, iex) is judged only when echo or printf "
                "writes it with no variable, so the pre-tool guard blocked the call")
DOWNLOAD_RUN_REASON = ("a download a shell runs as code ($(curl ...), `curl ...`, iex (irm ...)) is blocked by the "
                       "pre-tool guard, whatever the host")
XARGS_REASON = ("text piped into xargs that runs a delete, a fetch, a shell or a wrapper is judged only when "
                "echo or printf writes it with no variable, so the pre-tool guard blocked the call")
NESTING_REASON = ("a command hands more than %d command lines to cmd or eval, so the pre-tool guard cannot "
                  "judge it and blocked it" % MAX_NESTED_LINES)
UNCLOSED_REASON = ("a quote or substitution is still open at the end of the command, so the pre-tool guard "
                   "cannot tell where it ends and blocked it")
BULK_DELETE_REASON = ("a delete of files the command picks itself (find -delete or -exec rm, git clean -f with "
                      "-d, -x or -X, rsync --delete, shred) is blocked by the pre-tool guard")
WRITE_TOOLS = ("Write", "Edit", "MultiEdit", "NotebookEdit", "write_file", "replace")
GUARD_TAMPER_REASON = ("changing the pre-tool guard or the settings that register it is blocked; "
                       "the user edits these files by hand")
BRACE_OVERFLOW_REASON = ("a brace group expands past %d words, so the pre-tool guard cannot judge "
                         "the command and blocked it")
# Nested command text (a -c string) is judged this many levels deep.
MAX_NESTING = 3
GUARD_ERROR = ("the pre-tool guard hit an internal error (%s) and blocked the call; "
               "run it with --self-test to check it")

# A Bash command word that is an expansion ($SHELL, "$BASH", $(...)).
EXPANSION_RE = re.compile(r"[$`]")
# A group ((...), {...}, $(...), `...`) whose output may feed a pipe.
GROUP_RE = re.compile(r"[(){}`]")
# Kept by every text a command hands on (_check_command): drive and dumpers for _env_dump, grep_ok for _grep_pattern.
JudgeContext = collections.namedtuple("JudgeContext", "drive dumpers grep_ok")
TOP_CONTEXT = JudgeContext(False, frozenset(), True)


def load_allowed_hosts(cli_value=""):
    """Merge the constant, the env var and --allow-hosts into one set."""
    items = list(ALLOWED_HOSTS) + os.environ.get("PRE_TOOL_GUARD_ALLOWED_HOSTS", "").split(",")
    return {host for item in items + (cli_value or "").split(",") if (host := item.strip().lower().rstrip("."))}


class AnyHost(frozenset):
    """The allowlist of --allow-any-host: every host the guard can read is on it."""

    def __contains__(self, host):
        return host is not None


ANY_HOST = AnyHost()


def _allow(rule="allowed", reason="no deny rule matched"):
    return {"decision": "allow", "rule": rule, "reason": reason}


def _deny(rule, reason, log_reason=None):
    """A denial. log_reason replaces reason in the log, so a host (which
    may be a misread option value such as a password) never lands there."""
    result = {"decision": "deny", "rule": rule, "reason": reason}
    return result if log_reason is None else {**result, "log_reason": log_reason}


def _missing_field(tool_name, field):
    return _deny("missing-field", "tool %s arrived without %s, so the pre-tool guard cannot judge it and "
                                  "blocked the call" % (tool_name, field))


def _is_env_word(word, dot_gate=True):
    """The shell module's is_env_word: word names a .env file (templates pass)."""
    return _shell().is_env_word(word, dot_gate)


def _name(word):
    """Lowercased basename without parentheses or .exe, a PowerShell build by its family: /bin/rm, ("curl.exe") and
    pwsh-preview.exe name rm, curl and pwsh (shell.command_name)."""
    return _shell().command_name(word)


def _verbs(word, dialect):
    """The names a command word may run: its own and, for a Bash glob with a letter or a bracket in it (/usr/bin/r?,
    [^0-9]?; not *, .**, nor a case pattern such as c*) ), every verb the guard knows that the glob matches."""
    name = _name(word)
    case_pattern = word.endswith(")") and "(" not in word
    globbed = any(ch in name for ch in _shell().GLOB_CHARS) and any(ch.isalpha() or ch == "[" for ch in name)
    if dialect != "bash" or case_pattern or not globbed:
        return {name}
    return {name} | {verb for verb in KNOWN_VERBS if _shell().glob_match(verb, name)}


def _command_positions(words, dialect):
    """(indexes of the words that run as commands, wrapped): the first word past assignments, keywords and redirections,
    and every later one after a wrapper or after a Bash command word that is an expansion ($SHELL -c)."""
    start = _shell().command_start(words, dialect)
    if start >= len(words):
        return [], False
    if _verbs(words[start], dialect) & WRAPPER_COMMANDS or (
            dialect == "bash" and EXPANSION_RE.search(words[start])):
        return range(start, len(words)), True
    return [start], False


def _names_at(dialect):
    """For the shell module: words -> (index, names it may run) of each word that runs as a command."""
    return lambda words: [(i, _verbs(words[i], dialect)) for i in _command_positions(list(words), dialect)[0]]


def _is_recursive_delete(name, flags, powershell):
    """flags: the shell module's delete_flags of the word name was read from."""
    rm_recursive_force, recurse = flags
    if name == "rm":
        return rm_recursive_force or (powershell and recurse)
    return name in PS_DELETE_COMMANDS and recurse


def _env_file_named(words, echo_text, dialects, pattern=-1):
    """True when a segment names a .env file. In echo text the name is only text, unless it is the target of a
    redirection; so is words[pattern], grep's pattern operand. A cmd or PowerShell wildcard has no leading-dot rule, but
    a word made only of * characters, optionally followed by any of ) ] } , ; (shell.lone_star), is not judged: a lone *
    is also PowerShell's multiplication and Select-Object's every property."""
    previous = ""
    for i, (word, dialect) in enumerate(zip(words, dialects)):
        windows = dialect != "bash"
        if (i != pattern and not (windows and _shell().lone_star(word)) and _is_env_word(word, not windows)
                and (not echo_text or _shell().REDIRECT_RE.fullmatch(previous))):
            return True
        previous = word
    return False


def _env_dump(words, dialects, drive, dumpers):
    """A dump (bare past NAME=value words and ENV_DUMP_RUNNERS, or a dumper variable such as $P after
    P=/usr/bin/env), or an env: drive word read as PowerShell or cmd, or as Bash with drive."""
    if any(w.lower() in ENV_DRIVE_WORDS and (drive or d != "bash") for w, d in zip(words, dialects, strict=True)):
        return True
    rest = list(words)
    while rest and (_shell().ASSIGNMENT_RE.match(rest[0]) or _name(rest[0]) in ENV_DUMP_RUNNERS):
        rest = rest[1:]
    return len(rest) == 1 and (_name(rest[0]) in ENV_DUMP_COMMANDS or rest[0] in dumpers)


def _dump_variables(segments):
    """$NAME and ${NAME} of each variable the text sets to a dumper (P=/usr/bin/env, export P=env)."""
    found = [word.split("=", 1) for words in segments for word in words if _shell().ASSIGNMENT_RE.match(word)]
    return {form % name.rstrip("+") for name, value in found for form in ("$%s", "${%s}")
            if _name(value) in ENV_DUMP_COMMANDS}


def _grep_pattern(words, start):
    """Index in words of the pattern operand of the grep or rg run as words[start], or -1 (GREP_FLAGS, GREP_ENV)."""
    flags, found, ended = _shell().GREP_FLAGS.get(words[start]), -1, False
    for i in range(start + 1, len(words)) if flags and _shell().GREP_ENV[words[start]] not in os.environ else ():
        if ended or words[i] == "-" or not words[i].startswith("-"):
            found = i if found < 0 else found
        elif words[i] != "--" and (words[i].startswith("--") or not set(words[i][1:]) <= flags):
            return -1
        ended = ended or words[i] == "--"
    return found if found > 0 and not _shell().UNSURE_PATTERN_RE.search(words[found]) else -1


def _at_run_time(word, glob=False):
    """A command word naming its program only at run time ($p, ${p/X/}, `...`, an xargs replace string
    such as {}: shell.xargs_marked) or, with glob, a glob (/bin/rb?sh, ./[f]); not $D/x, which runs x."""
    found = re.search(r"[$`{\x00]", _name(_shell().mark_expansions(word))) is not None
    return found or glob and _shell().globbed(word)


def _run_words(stage, program=False):
    """The words of a Bash stage at a command position or, with program, only the program it runs when that is known
    before run time (no glob) and no wrapper: its command word or the one after `timeout DURATION`."""
    stage = _shell().xargs_marked(stage)
    i = _shell().command_start(stage, "bash")
    i += 2 if re.fullmatch(r"timeout [\d.]+[smhd]?", " ".join(map(_name, stage[i:i + 2]))) else 0
    known = stage[i:] and not (_verbs(stage[i], "bash") & WRAPPER_COMMANDS or _at_run_time(stage[i], True))
    return stage[i:i + 1] if program and known else [stage[j] for j in _command_positions(stage, "bash")[0]]


def _may_reach_powershell(command, segments):
    """Any word of Bash text (quoted text split at spaces) names a POWERSHELL_RUNNERS program, or a command word of
    Bash's own reading (_run_words) names one by a glob or is known only at run time (_at_run_time)."""
    return any(_name(piece) in POWERSHELL_RUNNERS for words in segments for w in words for piece in w.split()) or any(
        _at_run_time(w) or _verbs(w, "bash") & POWERSHELL_RUNNERS for stage in _shell().bash_reading(command).stages
        for w in _run_words(stage))


def _may_run_bodies(command):
    """Bash text whose heredoc bodies may run as commands, so none is data: outside the bodies a function definition
    (shell.FUNCTION_DEF_RE), PATH or BASH_ in a word, a path to a reader name off a stage's program
    (shell.writes_reader), a target naming a script (SCRIPT_NAME_RE) or a stage that may run a body."""
    shell, reading, outside = _shell(), _shell().bash_reading(command), command.replace("\r\n", "\n")
    if not reading.data:
        return False
    for start, end, _ in reversed(reading.data):
        outside = outside[:start] + outside[end:]
    targets = {_name(word) for *_, words in reading.data for i, word in enumerate(words) if i > shell.command_start(
        words, "bash", False) and not shell.REDIRECT_RE.fullmatch(word) and not words[i - 1].startswith("<<")}
    return bool(shell.FUNCTION_DEF_RE.search(outside) or any(map(SCRIPT_NAME_RE.search, targets)) or any(
        re.search(r"\b(?:PATH|BASH_)", " ".join(stage)) or shell.writes_reader(stage, "=(" in outside)
        or _stage_runs_bodies(stage, targets) for stage in reading.stages))


def _stage_runs_bodies(stage, targets):
    """Among a stage's _run_words (only its program when known: node t.mjs), each also split at blanks, a
    shell (SHELL_RE), a BODY_RUNNERS name or a heredoc target (./f). Where the stage names a target (also by a
    glob or in a value: shell.names_target), also a run-time program ($X f, /bin/rb?sh f) and the value_pieces
    of its NAME=value and key=value words; of a word holding =! or led by ! (git alias text) always."""
    named = any(_shell().names_target(word, targets) for word in set(stage))
    runs = [run for word in _run_words(stage, True) for run in [word, *word.split()]] + [
        run for word in stage if named and "=" in word or "=!" in word or word.startswith("!")
        for run in _shell().value_pieces(word)]
    return any(_verbs(run, "bash") & (BODY_RUNNERS | targets) or SHELL_RE.fullmatch(_name(run))
               or named and _at_run_time(run, True) for run in runs)


def _word_dialects(words, positions, dialect):
    """The dialect each word is read in: the outer one, and after an
    interpreter at a command position (pwsh, bash, cmd) that interpreter's."""
    current, dialects = dialect, []
    for i, word in enumerate(words):
        dialects.append(current)
        current = INTERPRETERS.get(_name(word), current) if i in positions else current
    return dialects


def _nested_result(text, allowed_hosts, dialect, depth, context):
    """Judge text a command hands on as a command of its own: (deny result or None, unresolved)."""
    nested = _check_command(text, allowed_hosts, dialect, depth + 1, context)
    return (nested, False) if nested["decision"] == "deny" else (None, "note" in nested)


def _check_nested(words, dialects, allowed_hosts, depth, context):
    """Judge each quoted word of a wrapper's segment (bash -c 'rm -rf ~'), and the text after = or : in an option word
    (su --command='rm -rf ~'), as a command in the dialect it is handed to. Returns (deny or None, unresolved)."""
    unresolved = False
    texts = [(text, dialect) for word, dialect in zip(words, dialects, strict=True)
             for text in _shell().option_values(word)]
    for text, dialect in texts:
        if re.search(r"[\s{]", text):
            denied, found = _nested_result(text, allowed_hosts, dialect, depth, context)
            if denied is not None:
                return denied, False
            unresolved = unresolved or found
    return None, unresolved


def _off_allowlist(what, hosts, allowed_hosts):
    """A denial naming the first host off the allowlist (fetch.off_allowlist), or None."""
    denied = _fetch().off_allowlist(what, hosts, allowed_hosts)
    return None if denied is None else _deny(EGRESS_RULE, *denied)


def _spellings(words):
    """The words as fetch and proxy checks read them: each expansion marked,
    and again with each ${x:-WORD} replaced by its WORD when there is one."""
    shell = _shell()
    operands = [shell.parameter_operands(word) or word for word in words]
    return [[shell.mark_expansions(word) for word in each] for each in ([words, operands] if operands != words
                                                                         else [words])]


def _check_position(name, spellings, i, flags, dialect, allowed_hosts, depth, context):
    """Judge word i, run as name, with the words after it (spellings: the segment's words as _spellings gives them, the
    first as written; flags: their delete_flags). Returns (deny or None, unresolved)."""
    words = spellings[0]
    if _is_recursive_delete(name, flags, dialect == "powershell"):
        return _deny("rm-recursive-force", "a recursive delete (rm with recursive and force flags, Remove-Item "
                                           "-Recurse, rd /s) is blocked by the pre-tool guard"), False
    if name in LINE_RUNNERS and depth < MAX_NESTING:
        reader = "cmd" if name == "cmd" else dialect
        return _nested_result(" ".join(words[i + 1:]), allowed_hosts, reader, depth, context)
    aliases = _shell().git_alias_texts(words[i + 1:]) if name == "git" and depth < MAX_NESTING else []
    if aliases:  # git -c alias.x='!...' runs the text in a shell
        return _nested_result("\n".join(aliases), allowed_hosts, "bash", depth, context)
    if name == "dotenv" and _fetch().prints_env(words[i + 1:]):
        return _deny("env-file-in-command", _fetch().DOTENV_REASON), False
    if name not in FETCHERS:
        return None, False
    found = _fetch().merged([_fetch().fetch_hosts(name, each[i + 1:]) for each in spellings[1:]])
    if found is None:
        return _deny(EGRESS_RULE, _fetch().FETCH_UNJUDGED_REASON % name), False
    return _off_allowlist(name, found[0], allowed_hosts), found[1]


def _check_env_routes(spellings, positions, allowed_hosts):
    """Judge the proxies and config files a segment's variables point a
    fetch at, however they are set. Returns (deny result or None, unresolved)."""
    words, firsts = spellings[0], {}
    for i in positions:
        firsts.setdefault(_name(words[i]), i)
    readers = [(name, i) for name, i in firsts.items() if name in ROUTE_READERS]
    if any(_fetch().reads_route(name, words[i + 1:]) for name, i in readers):
        return _deny(EGRESS_RULE, _fetch().READ_ROUTE_REASON), False
    if not any("=" in word for word in words):
        return None, False
    fetching = any(name in FETCH_COMMANDS for name in firsts)
    found = _fetch().merged([_fetch().env_routes(words, each, fetching) for each in spellings[1:]])
    if found is None:
        return _deny(EGRESS_RULE, _fetch().CONFIG_ENV_REASON), False
    return _off_allowlist("a proxy", found[0], allowed_hosts), found[1]


def _segment_checks(words, positions, wrapped, dialects, allowed_hosts, depth, context):
    """Each check of one simple command, run in turn: (deny or None, unresolved).
    Linear in its words: delete flags are read once, a fetch, find, git or rsync
    verb is judged at its first position only (its arguments hold every later one's)."""
    if sum(bool(_verbs(words[i], dialects[i]) & LINE_RUNNERS) for i in positions) > MAX_NESTED_LINES:
        yield _deny("nesting-overflow", NESTING_REASON), False
        return
    flags, judged, spellings = _shell().delete_flags(words), set(), [words] + _spellings(words)
    deleters = []
    for i in positions:
        for name in _verbs(words[i], dialects[i]) - judged:
            judged |= {name} & (FETCHERS | _shell().DELETE_VERBS)
            deleters += [(name, i)] if name in _shell().DELETE_VERBS else []
            yield _check_position(name, spellings, i, flags[i], dialects[i], allowed_hosts, depth, context)
    # After every position, so rm -rf behind find -exec keeps its own rule.
    yield next(((_deny("bulk-delete", BULK_DELETE_REASON), False) for name, i in deleters
                if _shell().bulk_delete(name, words[i + 1:])), (None, False))
    yield _check_env_routes(spellings, positions, allowed_hosts)
    if wrapped and depth < MAX_NESTING:
        yield _check_nested(words, dialects, allowed_hosts, depth, context)


# Destructive-command rules. The command list (force push, hard reset, tree discard, destructive SQL through a
# database CLI, terraform destroy, kubectl delete, docker system prune, helm uninstall, mkfs, dd to a device, chmod 777
# on /) is adapted from garrytan/gstack (https://github.com/garrytan/gstack, careful/bin/check-careful.sh, MIT
# License). No code is copied from it: the rules below are written for this guard. Each rule is judged at a word that
# runs as a command (_command_positions), on that command's own arguments, so the same words inside a commit message,
# a grep pattern or a file name are text and pass. The data-file-truncate rule and the SQL fed to a database CLI as
# text (_sql_fed_as_text) are this repo's own additions, and so are the container and volume rule
# (_container_destructive), kubectl delete of a persistent volume (claim), dropdb through a container and MongoDB drops.
# gstack's notice, kept here so it travels with every copy of this file:
#
#   Copyright (c) 2026 Garry Tan
#
#   Permission is hereby granted, free of charge, to any person obtaining a copy of this software and associated
#   documentation files (the "Software"), to deal in the Software without restriction, including without
#   limitation the rights to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the
#   Software, and to permit persons to whom the Software is furnished to do so, subject to the following
#   conditions:
#
#   The above copyright notice and this permission notice shall be included in all copies or substantial portions
#   of the Software.
#
#   THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR IMPLIED, INCLUDING BUT NOT LIMITED
#   TO THE WARRANTIES OF MERCHANTABILITY, FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL
#   THE AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER IN AN ACTION OF
#   CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER
#   DEALINGS IN THE SOFTWARE.
SQL_CLIENTS = frozenset(("psql", "mysql", "mariadb", "sqlite3", "mongosh", "mongo", "sqlcmd"))
# DROP and TRUNCATE in SQL, a MongoDB shell's .dropDatabase() and .drop() (db.users.drop()), and its deletes with an
# empty filter, which remove every document (db.users.deleteMany({}), db.users.remove({})).
SQL_DROP_RE = re.compile(r"\b(?:DROP\s+(?:TABLE|DATABASE|SCHEMA)|TRUNCATE\s+(?:TABLE\s+)?\w)"
                         r"|\.\s*drop(?:Database)?\s*\(|\.\s*(?:deleteMany|remove)\s*\(\s*\{\s*\}\s*\)",
                         re.IGNORECASE)
# The start of a DELETE statement, and the SQL comments a WHERE does not count in.
SQL_DELETE_RE = re.compile(r"\bDELETE\s+FROM\b", re.IGNORECASE)
SQL_COMMENT_RE = re.compile(r"/\*.*?(?:\*/|$)|--[^\r\n]*", re.DOTALL)
SQL_WHERE_RE = re.compile(r"\bWHERE\b", re.IGNORECASE)
SQL_CLIENT_NAME_RE = re.compile("|".join(sorted(SQL_CLIENTS)), re.IGNORECASE)
# Programs that run a database CLI somewhere else and hand it their own standard input (docker exec -i db psql), and
# their verbs that start a command in a container or pod (docker run, docker compose exec, kubectl exec).
SQL_CARRIERS = frozenset(("docker", "podman", "nerdctl", "kubectl", "oc", "docker-compose", "podman-compose"))
CARRIER_VERBS = ("exec", "run")
# Programs that take dropdb as text when a container runs them (docker exec web grep -rn dropdb scripts/).
TEXT_COMMANDS = frozenset(("grep", "egrep", "fgrep", "rg", "cat", "echo", "printf", "sed", "awk", "ls", "find",
                           "head", "tail", "less", "more", "man", "which", "type", "file", "git", "wc"))
# Container CLIs, their compose front ends, and the options before a subcommand that take the next word.
CONTAINER_CLIS = frozenset(("docker", "podman", "nerdctl"))
COMPOSE_CLIS = frozenset(("docker-compose", "podman-compose"))
CONTAINER_VALUE_OPTIONS = frozenset(("-H", "--host", "-c", "--context", "--config", "-l", "--log-level",
                                     "-n", "--namespace", "--address", "--url", "--connection"))
COMPOSE_VALUE_OPTIONS = frozenset(("-f", "--file", "-p", "--project-name", "--project-directory", "--env-file",
                                   "--profile", "--ansi", "--progress", "--parallel"))
KUBECTL_VOLUME_KINDS = frozenset(("pvc", "pv", "persistentvolumeclaim", "persistentvolumeclaims",
                                  "persistentvolume", "persistentvolumes"))
KUBECTL_VALUE_OPTIONS = frozenset(("-n", "--namespace", "--context", "--kubeconfig", "--cluster", "--user", "-s",
                                   "--server", "--as"))
KUBECTL_NAMESPACE_KINDS = frozenset(("namespace", "namespaces", "ns"))
# OpenShift's oc takes the kubectl rules; a project is its name for a namespace.
OC_PROJECT_KINDS = frozenset(("project", "projects"))
# aws options that take the next word and may stand before the service or the verb (aws --profile prod s3 rm).
AWS_VALUE_OPTIONS = frozenset(("--profile", "--region", "--endpoint-url", "--output", "--query", "--color",
                               "--ca-bundle", "--cli-read-timeout", "--cli-connect-timeout", "--cli-binary-format"))
PROTECTED_BRANCHES = frozenset(("main", "master", "develop", "trunk", "production", "prod", "release"))
DD_SAFE_DEVICES = frozenset(("/dev/null", "/dev/zero", "/dev/stdout", "/dev/stderr", "/dev/tty"))
DISK_CMDLETS = frozenset(("format-volume", "clear-disk", "initialize-disk"))
HEREDOC_RE = re.compile(r"<<-?(?!<)")
GROUP_END_RE = re.compile(r"\s*'?(?:\}|\)|done|fi|esac)'?\s*$")
DATA_FILE_RE = re.compile(r"\.(?:db|db3|sqlite|sqlite3|duckdb|mdb|accdb)$", re.IGNORECASE)
ZERO_SIZE_RE = re.compile(r"<?0+[a-z]*", re.IGNORECASE)
DESTRUCTIVE_REASONS = {
    "git-force-push": "force-pushing or deleting a remote ref rewrites remote history and is blocked by the pre-tool guard",
    "git-reset-hard": "git reset --hard discards uncommitted work and is blocked by the pre-tool guard",
    "git-discard-tree": "discarding work (git checkout/restore of the whole tree, git checkout -f, git switch -f or "
                        "--discard-changes, git stash clear, git branch -D on a protected branch) is blocked by the "
                        "pre-tool guard",
    "sql-destructive-cli": "destructive SQL (DROP, TRUNCATE, DELETE with no WHERE, dropdb, a MongoDB delete with an "
                           "empty filter) through a database CLI is blocked by the pre-tool guard",
    "data-destructive-cli": "a command that drops, resets or flushes a database or a cache, or deletes a cloud "
                            "resource (alembic downgrade base, prisma migrate reset, rails db:drop, manage.py flush, "
                            "redis-cli FLUSHALL, a gcloud, az or aws delete and the like) is blocked by the pre-tool "
                            "guard",
    "infra-destructive": "a destructive infrastructure command (terraform destroy, kubectl or oc delete of a namespace, all, "
                         "a manifest or a persistent volume (claim), docker system prune -a or --volumes, removing "
                         "container volumes (docker compose down -v, docker volume rm or prune, docker rm -v), helm "
                         "uninstall, aws s3 rm --recursive, npm unpublish) is blocked by the pre-tool guard",
    "disk-destructive": "a destructive disk or root-permission command (mkfs, dd to a device, Format-Volume, recursive "
                        "chmod/chown on /) is blocked by the pre-tool guard",
    "data-file-truncate": "emptying a database file (truncate to size 0 on a .db, .sqlite, .duckdb or similar file) "
                          "is blocked by the pre-tool guard",
}


def _short_flags(args):
    """The letters of every single-dash option cluster in args (-af gives a and f)."""
    return {ch for word in args if word.startswith("-") and not word.startswith("--") for ch in word[1:]}


def _operands(args, value_options=()):
    """The words of args that are neither options nor the value of an option in value_options."""
    out, skip = [], False
    for word in args:
        if skip:
            skip = False
        elif word.startswith("-"):
            skip = word in value_options
        else:
            out.append(word)
    return out


def _is_tree_pathspec(word):
    """True when a git pathspec names the whole tree: a dot under any spelling (., ./, .//, .\\ in PowerShell), the
    repository root (:/, :(top)), or a glob that matches every path (*, **, :/*), with or without quotes."""
    spec = word.strip("'\"").replace("\\", "/")
    while spec.startswith("./"):
        spec = spec[2:]
    return spec.rstrip("/") in ("", ".", ":", ":(top)", "*", "**", ":/*", ":(top)*")


def _git_destructive(args):
    start = _shell()._git_command(args)
    verb, rest = "".join(args[start:start + 1]), args[start + 1:]
    short, plain = _short_flags(rest), _operands(rest)
    if verb == "push":
        protected = any(word.lstrip("+:").split(":")[-1].split("/")[-1].lower() in PROTECTED_BRANCHES
                        for word in plain[1:])
        deletes = "d" in short or "--delete" in rest or any(word.startswith(":") for word in plain[1:])
        if "f" in short or any(word in ("--force", "--mirror") or word.startswith("--force-with-lease")
                               for word in rest) or any(word.startswith("+") for word in plain[1:]) or (
                deletes and protected):
            return "git-force-push"
    if verb == "reset" and "--hard" in rest:
        return "git-reset-hard"
    whole_tree = any(_is_tree_pathspec(word) for word in plain)
    if verb == "checkout" and (whole_tree or "f" in short or "--force" in rest):
        return "git-discard-tree"
    if verb == "restore" and whole_tree and (
            "--worktree" in rest or "W" in short or not ("--staged" in rest or "S" in short)):
        return "git-discard-tree"
    if verb == "switch" and ("f" in short or "--force" in rest or "--discard-changes" in rest):
        return "git-discard-tree"
    if verb == "stash" and plain[:1] == ["clear"]:
        return "git-discard-tree"
    forced_delete = "D" in short or (("d" in short or "--delete" in rest) and ("f" in short or "--force" in rest))
    if verb == "branch" and forced_delete and any(
            word.split("/")[-1].lower() in PROTECTED_BRANCHES for word in plain):
        return "git-discard-tree"
    return None


def _infra_destructive(name, args):
    lowered = [word.lower() for word in args]
    if name in ("terraform", "tofu"):
        plain = _operands(lowered)
        return plain[:1] == ["destroy"] or (plain[:1] == ["apply"] and bool({"-destroy", "--destroy"} & set(lowered)))
    if name in ("kubectl", "oc"):
        plain = _operands(lowered, KUBECTL_VALUE_OPTIONS)
        kind = "".join(plain[1:2])  # the resource type, also in type/name form (ns/prod)
        namespaces = KUBECTL_NAMESPACE_KINDS | (OC_PROJECT_KINDS if name == "oc" else frozenset())
        return plain[:1] == ["delete"] and (
            kind == "all" or kind.split("/")[0] in namespaces | KUBECTL_VOLUME_KINDS or bool(
                {"--all", "--all-namespaces", "-f", "--filename", "-k", "--kustomize"} & set(lowered))
            or "A" in _short_flags(args) or any(word.startswith(("--filename=", "-f=")) for word in lowered))
    if name in CONTAINER_CLIS or name in COMPOSE_CLIS:
        return _container_destructive(name, lowered)
    if name == "helm":
        return _operands(lowered)[:1] in (["uninstall"], ["delete"], ["del"], ["un"]) and not any(
            word.startswith("--dry-run") for word in lowered)
    if name == "aws":
        plain = _operands(lowered, AWS_VALUE_OPTIONS)
        return plain[:2] in (["s3", "rm"], ["s3", "rb"]) and bool({"--recursive", "--force"} & set(lowered))
    return name == "npm" and _operands(lowered)[:1] == ["unpublish"]


def _subcommand(args, value_options):
    """(the first word of args that is not an option nor the value of an option in value_options, the words after it),
    or (None, []) when there is none."""
    i = 0
    while i < len(args):
        word = args[i]
        if not word.startswith("-") or word == "-":
            return word, args[i + 1:]
        i += 2 if word in value_options else 1
    return None, []


def _removes_volumes(args):
    """True when the options of a compose down or rm, or of a container rm, ask for its volumes to go (-v, -fsv,
    --volumes, --volumes=true)."""
    return "v" in _short_flags(args) or any(
        word == "--volumes" or (word.startswith("--volumes=") and word != "--volumes=false") for word in args)


def _container_destructive(name, args):
    """True when a docker, podman or nerdctl command (also docker-compose and podman-compose; args lowercased) deletes
    volumes or everything: compose down or rm with -v, volume rm or prune, system prune with -a or --volumes, system
    reset, and rm or container rm with -v. A -v anywhere else (docker run -v /data:/data) is a mount and passes."""
    verb, rest = (None, []) if name in COMPOSE_CLIS else _subcommand(args, CONTAINER_VALUE_OPTIONS)
    if name in COMPOSE_CLIS or verb == "compose":
        verb, rest = _subcommand(args if name in COMPOSE_CLIS else rest, COMPOSE_VALUE_OPTIONS)
        return verb in ("down", "rm") and _removes_volumes(rest)
    if verb == "container":
        verb, rest = _subcommand(rest, ())
        verb = "rm" if verb == "remove" else verb
    if verb == "volume":
        return _subcommand(rest, ())[0] in ("rm", "remove", "prune")
    if verb == "system":
        sub, after = _subcommand(rest, ())
        return sub == "reset" or (sub == "prune" and (
            "a" in _short_flags(after) or "--all" in after or any(word.startswith("--volumes") for word in after)))
    return verb == "rm" and _removes_volumes(rest)


def _disk_destructive(name, args):
    if name in DISK_CMDLETS:
        return True
    if name.startswith("mkfs"):
        return bool(_operands(args)) and not {"--help", "-h", "-V", "--version"} & set(args)
    if name == "dd":
        return any(word.startswith("of=/dev/") and word[3:] not in DD_SAFE_DEVICES for word in args)
    if name in ("chmod", "chown", "chgrp"):
        recursive = "R" in _short_flags(args) or "--recursive" in args
        return recursive and any(word in ("/", "/*", "/.") for word in _operands(args))
    return False


def _truncate_values(args):
    """(sizes, reference files) GNU truncate reads from its arguments: -s and -r alone, inside a flag cluster (-cs 0,
    -cs0) or as any prefix of --size and --reference, with the value joined (--si=0) or in the next word."""
    found, i = {"s": [], "r": []}, 0
    while i < len(args) and args[i] != "--":
        word, kind, value = args[i], None, None
        if word.startswith("--"):
            name, joined, value = word[2:].partition("=")
            kind = next((k for k, full in (("s", "size"), ("r", "reference")) if name and full.startswith(name)), None)
            value = value if joined else None
        elif word.startswith("-") and len(word) > 1:
            at = next((j for j, ch in enumerate(word) if j and ch in "sr"), None)
            kind, value = (word[at], word[at + 1:] or None) if at else (None, None)
        if kind and value is None:
            i += 1
            value = args[i] if i < len(args) else ""
        if kind:
            found[kind].append(value.strip("'\""))
        i += 1
    return found["s"], found["r"]


def _truncates_data_file(args):
    """True when the arguments of truncate set size 0 (0, 0K, "<0", or --reference=/dev/null) and name a database
    file."""
    sizes, references = _truncate_values(args)
    emptied = any(ZERO_SIZE_RE.fullmatch(size) for size in sizes) or "/dev/null" in references
    return emptied and any(DATA_FILE_RE.search(word) for word in args)


def _sql_destructive(text, cut=False):
    """True when text holds DROP TABLE, DATABASE or SCHEMA, TRUNCATE, or a DELETE FROM with no WHERE before its ;,
    the next DELETE FROM or the end of the text. A WHERE inside a SQL comment (-- to the end of the line, /* ... */)
    does not count. With cut (the text stops where a separator inside a quote cut it, shell.cut_segments) a DELETE is
    not judged: the rest of its statement is in another reading."""
    if SQL_DROP_RE.search(text):
        return True
    tails = () if cut else SQL_DELETE_RE.split(text)[1:]
    return any(not SQL_WHERE_RE.search(SQL_COMMENT_RE.sub(" ", tail).split(";")[0]) for tail in tails)


def _carried_sql(args, cut, nested=True):
    """True when the words after a container or pod exec or run (docker, podman or nerdctl exec or run, docker compose
    exec or run, kubectl or oc exec) run dropdb, or a database CLI with destructive SQL in its arguments, also one
    level inside a quoted command line (docker exec db sh -c "psql -c 'DROP TABLE users'")."""
    as_text = False
    for i, word in enumerate(args):
        as_text = as_text or _name(word) in TEXT_COMMANDS
        if (_name(word) == "dropdb" and not as_text) or (
                _name(word) in SQL_CLIENTS and _sql_destructive(" ".join(args[i + 1:]), cut)):
            return True
        if nested and len(word.split()) > 1 and _carried_sql(_shell().words_of(word, True), cut, False):
            return True
    return False


# Rule data-destructive-cli: project tools and cloud CLIs whose command drops, resets or flushes a database or a cache,
# or deletes a cloud resource. Each tool is read by its own name, also behind the runners below.
# Runners that start a project tool: the tool is their first word that is neither an option nor one of these verbs.
TOOL_RUNNERS = frozenset(("npx", "pnpm", "yarn", "bunx", "bun", "npm", "bundle", "poetry", "uv", "pipenv", "pdm",
                          "hatch", "rye"))
RUNNER_VERBS = frozenset(("exec", "run", "dlx", "x", "--"))
PYTHON_RE = re.compile(r"py(?:thon)?[\d.]*")
RAILS_TASKS = ("db:drop", "db:purge", "db:reset", "db:migrate:reset", "db:truncate_all")
ARTISAN_COMMANDS = frozenset(("migrate:fresh", "migrate:reset", "migrate:refresh", "db:wipe"))
CACHE_CLIS = frozenset(("redis-cli", "valkey-cli", "keydb-cli"))
CACHE_FLUSHES = frozenset(("flushall", "flushdb"))
# gcloud and az command groups whose delete removes data or the machines that hold it.
GCLOUD_GROUPS = frozenset(("sql", "projects", "compute", "container", "storage", "firestore", "spanner", "bigtable",
                           "redis", "secrets"))
AZ_GROUPS = frozenset(("group", "sql", "storage", "vm", "cosmosdb", "postgres", "mysql", "mariadb", "keyvault", "aks",
                       "redis"))
# aws service -> the verbs (or their prefixes) that delete a data store, a machine, a stack or a secret.
AWS_DELETES = {
    "rds": ("delete-db-instance", "delete-db-cluster", "delete-db-snapshot", "delete-global-cluster"),
    "docdb": ("delete-db-instance", "delete-db-cluster"), "neptune": ("delete-db-instance", "delete-db-cluster"),
    "dynamodb": ("delete-table", "delete-backup"), "redshift": ("delete-cluster",),
    "elasticache": ("delete-cache-cluster", "delete-replication-group", "delete-serverless-cache"),
    "memorydb": ("delete-cluster",), "opensearch": ("delete-domain",), "efs": ("delete-file-system",),
    "ec2": ("terminate-instances", "delete-volume", "delete-snapshot"), "eks": ("delete-cluster",),
    "cloudformation": ("delete-stack",), "s3api": ("delete-bucket", "delete-objects"),
    "secretsmanager": ("delete-secret",), "kms": ("schedule-key-deletion",),
    "backup": ("delete-backup-vault", "delete-recovery-point"), "ecr": ("delete-repository",),
    "lambda": ("delete-function",), "sqs": ("delete-queue",),
}
DATA_TOOLS = frozenset((
    "alembic", "prisma", "rails", "rake", "manage.py", "django-admin", "artisan", "dotnet", "supabase", "heroku",
    "sequelize", "sequelize-cli", "drizzle-kit", "knex", "gcloud", "gsutil", "az", "aws", "doctl", "gh", "firebase",
    "fly", "flyctl")) | CACHE_CLIS
MAX_RUNNER_DEPTH = 4


# Options of a cloud or platform CLI that take their value as the next word and may stand before the command:
# gcloud --project shop sql instances delete db. Read without them, the value ("shop") would pass for the command.
GLOBAL_VALUE_OPTIONS = {
    "gcloud": frozenset(("--project", "--account", "--configuration", "--format", "--verbosity", "--billing-project",
                         "--impersonate-service-account", "--flags-file", "--access-token-file", "--trace-token")),
    "az": frozenset(("--subscription", "--output", "-o", "--query")),
    "doctl": frozenset(("--context", "--access-token", "-t", "--config", "-c", "--output", "-o", "--api-url", "-u")),
    "firebase": frozenset(("--project", "-p", "--account", "--token")),
    "supabase": frozenset(("--workdir", "--profile", "--dns-resolver", "--network-id")),
    "heroku": frozenset(("--app", "-a", "--remote", "-r")),
}
GLOBAL_VALUE_OPTIONS["fly"] = GLOBAL_VALUE_OPTIONS["flyctl"] = frozenset(("--app", "-a", "--config", "-c",
                                                                          "--access-token", "-t"))


def _tool_destructive(name, args):
    """True when the tool name, with its arguments (lowercased), drops, resets or flushes data or deletes a cloud
    resource. The words are read as the tool's own operands and options, never as text. A tool in
    GLOBAL_VALUE_OPTIONS is read twice, with and without the values of those options as operands, and either
    reading blocks: the second reading only adds blocks."""
    options = GLOBAL_VALUE_OPTIONS.get(name, ())
    return _tool_destructive_read(name, args, ()) or (bool(options) and _tool_destructive_read(name, args, options))


def _tool_destructive_read(name, args, value_options):
    """_tool_destructive for one reading: the words after an option in value_options are not operands."""
    plain, flags = _operands(args, value_options), _short_flags(args)
    if name == "alembic":
        return _operands(args, ("-c", "--config", "-n", "--name", "-x"))[:2] == ["downgrade", "base"]
    if name == "prisma":
        return plain[:2] == ["migrate", "reset"] or (plain[:2] == ["db", "push"] and "--force-reset" in args)
    if name in ("rails", "rake"):
        return any(word == task or word.startswith(task + ":") for word in plain for task in RAILS_TASKS)
    if name in ("manage.py", "django-admin"):
        return plain[:1] in (["flush"], ["reset_db"])
    if name == "artisan":
        return "".join(plain[:1]) in ARTISAN_COMMANDS
    if name == "dotnet":
        return plain[:3] == ["ef", "database", "drop"]
    if name == "supabase":
        return plain[:2] == ["db", "reset"]
    if name == "heroku":
        return "".join(plain[:1]) in ("pg:reset", "apps:destroy")
    if name in ("sequelize", "sequelize-cli"):
        return "".join(plain[:1]) in ("db:drop", "db:migrate:undo:all")
    if name == "drizzle-kit":
        return plain[:1] == ["drop"]
    if name == "knex":
        return plain[:1] == ["migrate:rollback"] and "--all" in args
    if name in CACHE_CLIS:
        return bool(CACHE_FLUSHES & set(args))
    if name == "gcloud":
        recursive = "r" in flags or "--recursive" in args
        return plain[:1] != [] and plain[0] in GCLOUD_GROUPS and (
            "delete" in plain[1:4] or (plain[:2] == ["storage", "rm"] and recursive))
    if name == "gsutil":
        return "rb" in plain[:1] or ("rm" in plain[:1] and ("r" in flags or "R" in {ch for w in args if w[:1] == "-"
                                                                                  and w[:2] != "--" for ch in w[1:]}))
    if name == "az":
        return plain[:1] != [] and plain[0] in AZ_GROUPS and (
            ("delete" in plain[1:4] and plain[:2] != ["storage", "blob"]) or "delete-batch" in plain[1:4]
            or plain[:2] == ["keyvault", "purge"])
    if name == "aws":
        plain = _operands(args, AWS_VALUE_OPTIONS)
        return len(plain) > 1 and plain[1].startswith(AWS_DELETES.get(plain[0], ("\0",)))
    if name == "doctl":
        return plain[:1] != [] and plain[0] in ("databases", "kubernetes", "volume", "compute") and (
            "delete" in plain[1:4])
    if name == "gh":
        return plain[:2] == ["repo", "delete"]
    if name == "firebase":
        return plain[:1] == ["database:remove"] or (plain[:1] == ["firestore:delete"] and (
            "--all-collections" in args or "--recursive" in args or "r" in flags))
    if name in ("fly", "flyctl"):
        return plain[:1] != [] and plain[0] in ("apps", "volumes", "postgres") and "destroy" in plain[1:3]
    return False


# Windows wraps npx, gcloud, az and the tools under node_modules/.bin in a .cmd, .bat or .ps1 shim.
_SHIM_SUFFIX_RE = re.compile(r"\.(?:cmd|bat|ps1)$")


def _data_destructive(name, args, depth=0):
    """True when a command word (name, with the words after it) runs one of the DATA_TOOLS destructively: by its own
    name, behind a project runner (npx prisma ..., bundle exec rake ..., poetry run python manage.py ...), behind
    python -m or as a python script (python manage.py flush), behind php (php artisan ...), or after the exec or run
    of a container CLI (docker exec cache redis-cli FLUSHALL), unless a text program stands before it there."""
    if depth > MAX_RUNNER_DEPTH:
        return False
    name = _SHIM_SUFFIX_RE.sub("", name)  # npx.cmd, gcloud.ps1 and prisma.cmd run npx, gcloud and prisma
    lowered = [word.lower() for word in args]
    if name in CACHE_CLIS or name == "gsutil":
        if _tool_destructive(name, lowered if name in CACHE_CLIS else list(args)):
            return True
    elif name in DATA_TOOLS and _tool_destructive(name, lowered):
        return True
    rest = None
    if name in TOOL_RUNNERS:
        rest = next((args[i:] for i, word in enumerate(args)
                     if not word.startswith("-") and word.lower() not in RUNNER_VERBS), None)
    elif PYTHON_RE.fullmatch(name):
        if args[:1] == ["-m"]:
            rest = args[1:]
        else:
            rest = next((args[i:] for i, word in enumerate(args) if not word.startswith("-")), None)
            rest = rest if rest and rest[0].lower().endswith(".py") else None
    elif name == "php":
        rest = next((args[i:] for i, word in enumerate(args) if not word.startswith("-")), None)
    elif name in SQL_CARRIERS:
        for verb in CARRIER_VERBS:
            if verb not in args:
                continue
            for i, word in enumerate(args[args.index(verb) + 1:], args.index(verb) + 1):
                if _name(word) in TEXT_COMMANDS:
                    break
                if _SHIM_SUFFIX_RE.sub("", _name(word)) in DATA_TOOLS and _data_destructive(
                        _name(word), args[i + 1:], depth + 1):
                    return True
    return bool(rest) and _data_destructive(_name(rest[0]), rest[1:], depth + 1)


def _check_gstack_destructive(words, positions, cut=False):
    """Judge each word of a segment that runs as a command against the destructive-command rules. cut: the segment is
    one a separator inside a quote cut short (shell.cut_segments)."""
    for i in positions:
        name, args = _name(words[i]), list(words[i + 1:])
        rule = None
        if name == "git":
            rule = _git_destructive(args)
        elif name == "dropdb" or (name in SQL_CLIENTS and _sql_destructive(" ".join(args), cut)):
            rule = "sql-destructive-cli"
        elif name in SQL_CARRIERS and any(verb in args and _carried_sql(args[args.index(verb) + 1:], cut)
                                          for verb in CARRIER_VERBS):
            rule = "sql-destructive-cli"
        elif _infra_destructive(name, args):
            rule = "infra-destructive"
        elif _data_destructive(name, args):
            rule = "data-destructive-cli"
        elif _disk_destructive(name, args):
            rule = "disk-destructive"
        elif name == "truncate" and _truncates_data_file(args):
            rule = "data-file-truncate"
        if rule:
            return _deny(rule, DESTRUCTIVE_REASONS[rule])
    return None


def _check_segment(words, allowed_hosts, dialect, depth, echo_ok, context, cut=False):
    """Judge one simple command (context as _check_command reads it; cut as _check_gstack_destructive reads it).
    Returns (deny result or None, unresolved)."""
    positions, wrapped = _command_positions(words, dialect)
    dialects = _word_dialects(words, positions, dialect)
    unresolved = False
    for denied, found in _segment_checks(words, positions, wrapped, dialects, allowed_hosts, depth, context):
        if denied is not None:
            return denied, False
        unresolved = unresolved or found
    if _shell().writes_guard_file(words, positions):
        return _deny("guard-tamper", GUARD_TAMPER_REASON), False
    gstack_denied = _check_gstack_destructive(words, positions, cut)
    if gstack_denied is not None:
        return gstack_denied, False
    if _env_dump(words, dialects, context.drive, context.dumpers):
        return _deny("env-dump", "dumping the environment (env, printenv, export, set or env:) is "
                                 "blocked by the pre-tool guard"), False
    pattern = _grep_pattern(words, positions[0]) if context.grep_ok and positions else -1
    if _env_file_named(words, echo_ok and _name(words[0]) in _shell().ECHO_COMMANDS, dialects, pattern):
        return _deny("env-file-in-command", "reading a .env file is blocked by the pre-tool guard "
                                            "(a commit message naming one counts: use git commit -F)"), False
    return None, unresolved


def _piped_shell(stage, dialect):
    """The dialect of the shell a pipeline stage runs (sh, sudo bash, iex, a (sh) group; source and . in Bash), or None
    when it runs none. Separators in quotes are text there (Select-String 'sh|bash')."""
    shell = _shell()
    stage = shell.QUOTED_RE.sub(lambda match: shell.NESTED_SEPARATOR_RE.sub(" ", match.group()), stage)
    for words in shell.segments(stage, dialect):
        positions, _ = _command_positions(words, dialect)
        names = [name for i in positions for name in sorted(_verbs(words[i], dialect)) if name in PIPE_SHELLS]
        shells = [PIPE_SHELLS[name] for name in names if dialect == "bash" or name not in ("source", ".")]
        if shells:
            return shells[0]
    return None


def _xargs_command(stage, dialect):
    """The words of the command an xargs stage runs ([] for its default echo),
    or None when xargs is not one of the stage's commands (sudo xargs curl is)."""
    words = _shell().words_of(stage)
    positions, _ = _command_positions(words, dialect)
    at = next((i for i in positions if _name(words[i]) == "xargs"), None)
    return None if at is None else words[_shell().xargs_options(words, at + 1)[0]:]


def _runs_sql_client(stage, dialect):
    """True when a pipeline stage runs a database CLI: as its command, after a wrapper (sudo -u postgres psql), or
    inside a container or pod (docker exec -i db psql, kubectl exec -i pod -- psql)."""
    if not SQL_CLIENT_NAME_RE.search(stage):
        return False
    words = _shell().words_of(stage)
    positions, _ = _command_positions(words, dialect)
    names = [_name(words[i]) for i in positions]
    carried = any(name in SQL_CARRIERS for name in names) and any(_name(word) in SQL_CLIENTS for word in words)
    return carried or any(name in SQL_CLIENTS for name in names)


def _sql_fed_as_text(command, dialect):
    """True when destructive SQL written in the command itself reaches a database CLI's standard input: through a pipe,
    whatever writes the text and whatever stands in between (echo, printf, builtin echo, a group, a PowerShell string,
    ... | cat | psql), or in Bash through a heredoc (psql <<EOF, cat <<EOF | psql). The text of the stages before the
    CLI is searched as written, so a variable in it does not hide the statement (echo "DROP TABLE $T" | psql). SQL
    held in a file or a variable is not in the command and is not read."""
    shell, whole = _shell(), False
    for stages in shell.all_pipelines(command, dialect):
        clients = [i for i, stage in enumerate(stages) if _runs_sql_client(stage, dialect)]
        if any(_sql_destructive(" ".join(stages[:i])) for i in clients):
            return True
        # A heredoc body, and the inside of a group or loop that feeds the pipe ({ ...; } | psql, done | psql), are
        # not in the stage's own text: the whole command is searched then.
        whole = whole or (dialect == "bash" and any(
            HEREDOC_RE.search(" ".join(stages[:i + 1])) or (i and GROUP_END_RE.match(stages[i - 1])) for i in clients))
    return whole and _sql_destructive(command)


def _check_pipe(left, right, allowed_hosts, dialect, depth, context):
    """Judge one pipe: text a shell runs as a command, or text xargs adds to the end of its command. Returns a deny
    result or None."""
    command = _xargs_command(right, dialect)
    reader = _piped_shell(right, dialect) if command is None else dialect
    if reader is None:
        return None
    texts = None if GROUP_RE.search(left) or depth >= MAX_NESTING else _shell().echo_texts(left, dialect, reader)
    if command is not None and texts is None:
        positions, _ = _command_positions(command, dialect)
        names = {name for i in positions for name in _verbs(command[i], dialect)}
        return _deny("piped-to-shell", XARGS_REASON) if names & XARGS_DANGER else None
    if texts is None:
        return _deny("piped-to-shell", PIPED_REASON)
    if command is not None:
        line = _shell().join_words(command) or "echo"
        texts = [line + " " + " ".join(text.split()) for text in texts]
    return _nested_result("\n".join(texts), allowed_hosts, reader, depth, context)[0]


def _check_pipes(command, allowed_hosts, dialect, depth, context):
    """Judge text piped into a shell (echo '...' | sh, ... | iex) or into xargs: echo or printf text as a command in
    that shell's dialect; any other text, or a group feeding the pipe, is blocked. Returns a deny result or None."""
    for stages in _shell().all_pipelines(command, dialect):
        if _shell().pipes_a_guard_path(stages, dialect, _names_at(dialect)):
            return _deny("guard-tamper", GUARD_TAMPER_REASON)
        for left, right in zip(stages, stages[1:]):
            denied = _check_pipe(left, right, allowed_hosts, dialect, depth, context)
            if denied is not None:
                return denied
    if _sql_fed_as_text(command, dialect):
        return _deny("sql-destructive-cli", DESTRUCTIVE_REASONS["sql-destructive-cli"])
    return None


def _check_command(command, allowed_hosts, dialect="bash", depth=0, context=TOP_CONTEXT):
    """Judge a shell command string read in dialect (bash, powershell or cmd). context, kept by every text it hands on:
    whether an env: drive word counts in Bash, the variables set to a dumper and whether a grep pattern may be text
    (JudgeContext: drive, dumpers, grep_ok). Returns a decide() result dict."""
    try:
        return _judge_command(command, allowed_hosts, dialect, depth, context)
    except _shell().BraceOverflow:
        return _deny("brace-overflow", BRACE_OVERFLOW_REASON % _shell().MAX_BRACE_WORDS)
    except _shell().UnclosedQuote:
        return _deny("unclosed-quote", UNCLOSED_REASON)


def _judge_command(command, allowed_hosts, dialect, depth, context):
    """_check_command's work: echo text may name .env only when nothing is piped on (a | that quotes make echo's text
    does not count). Bash text no PowerShell may run is judged as data_blanked reads it, keep if _may_run_bodies."""
    unresolved = False
    blank = dialect == "bash" and not context.drive
    command = _shell().data_blanked(command, _may_run_bodies(command)) if blank else command
    echo_ok = "|" not in _shell().hide_quoted_text(command, dialect)
    segments = _shell().segments(command, dialect, depth == 0)
    drive = context.drive or (dialect == "bash" and _may_reach_powershell(command, segments))
    grep_ok = context.grep_ok and dialect == "bash" and not _shell().grep_unsure(command)
    context = JudgeContext(drive, context.dumpers | _dump_variables(segments), grep_ok)
    # Only a command that holds a DELETE has a segment the SQL rule must not judge when it is cut short.
    cut = _shell().cut_segments(command, dialect) if SQL_DELETE_RE.search(command) else ()
    for words in segments:
        denied, segment_unresolved = _check_segment(words, allowed_hosts, dialect, depth, echo_ok, context,
                                                    tuple(words) in cut)
        if denied is not None:
            return denied
        unresolved = unresolved or segment_unresolved
    if _shell().runs_download(command, dialect, _names_at(dialect), FETCHERS):
        return _deny("piped-to-shell", DOWNLOAD_RUN_REASON)
    piped = _check_pipes(command, allowed_hosts, dialect, depth, context)
    if piped is not None:
        return piped
    result = _allow()
    if unresolved:
        result["note"] = ("unresolved-host: a curl or wget call carried no literal host, "
                          "so its host could not be checked")
    return result


def _check_file_tool(tool_name, tool_input):
    required, fields = FILE_TOOL_FIELDS.get(tool_name, (None, PATH_FIELDS))
    named = [(field, each) for field in fields if isinstance(tool_input.get(field), str) for each in (
        _fetch().grep_globs(tool_input[field]) if field == "glob" else [tool_input[field]])]
    paths = [path for _, path in named]
    if required is None and not paths:
        return _missing_field(tool_name, "file_path")
    if required is not None and not isinstance(tool_input.get(required), str):
        return _missing_field(tool_name, required)
    if tool_name in WRITE_TOOLS and any(_shell().is_guard_file(path) for path in paths):
        return _deny("guard-tamper", GUARD_TAMPER_REASON)
    # Grep's glob: its rg --glob words but those led by ! (fetch.grep_globs); they beat hidden-file rules: no dot gate.
    if any(_is_env_word(path, (tool_name, field) != ("Grep", "glob")) for field, path in named):
        return _deny("env-file", ENV_FILE_REASON)
    return _allow()


def _strings(value):
    """A field's string, or the strings in its list (paths, include)."""
    return [each for each in (value if isinstance(value, list) else [value]) if isinstance(each, str)]


def _judged_chars(tool_name, tool_input):
    """How many characters of command, URL and path text the guard reads in tool_input."""
    ws = tool_input.get("ws")
    fields = JUDGED_FIELDS + (("pattern",) if tool_name in ("Glob", "glob") else ())
    values = [tool_input.get(field) for field in fields] + [ws.get("url") if isinstance(ws, dict) else None]
    return sum(len(each) for value in values for each in _strings(value))


def _check_fields(tool_name, tool_input, allowed_hosts):
    """Judge a tool the guard does not know by name by its fields. Returns (deny result or None, note or None)."""
    ws, note = tool_input.get("ws"), None
    commands = [each for field in COMMAND_FIELDS if isinstance(each := tool_input.get(field), str)]
    for command, dialect in ((each, dialect) for each in commands
                             for dialect in COMMAND_DIALECTS.get(tool_name, OTHER_DIALECTS)):
        result = _check_command(command, allowed_hosts, dialect)
        if result["decision"] == "deny":
            return result, None
        note = note or result.get("note")
    urls = _strings(tool_input.get("url")) + _strings(ws.get("url") if isinstance(ws, dict) else None)
    denied = next(filter(None, (_url_denial(url, allowed_hosts) for url in urls)), None)
    if denied is not None:
        return denied, None
    paths = [each for field in FIELD_PATHS for each in _strings(tool_input.get(field))]
    if tool_name not in GEMINI_READERS and any(_shell().is_guard_file(path) or _shell().is_guard_dir(path)
                                               for path in paths):
        return _deny("guard-tamper", GUARD_TAMPER_REASON), None
    # Gemini's glob lists names, so its pattern gets the leading-dot gate of the Glob tool.
    patterns = _strings(tool_input.get("pattern")) if tool_name == "glob" else []
    if any(_is_env_word(path, False) for path in paths) or any(_is_env_word(each) for each in patterns):
        return _deny("env-file", ENV_FILE_REASON), None
    return None, note


def _check_queries(tool_name, tool_input):
    """A denial when an MCP tool's strings are past MAX_QUERY_CHARS or match a query-injection shape, or None."""
    queries = _load_sibling(os.path.join(HERE, "pre_tool_guard_queries.py"))
    denied = queries.query_denial(tool_name, tool_input, MAX_QUERY_CHARS, TOO_LARGE_REASON)
    return None if denied is None else _deny(*denied)


def _url_denial(url, allowed_hosts):
    """A denial for a fetch URL whose host is off the allowlist or cannot be read (fetch.url_denial), or None."""
    denied = _fetch().url_denial(url, allowed_hosts)
    return None if denied is None else _deny("fetch-non-allowlisted-host", *denied)


def decide(payload, allowed_hosts):
    """Judge one hook payload: decision, rule, reason and maybe a note. A malformed call is blocked; an unknown event
    is allowed, and so is a tool the guard does not know by name when none of its fields is denied."""
    if not isinstance(payload, dict):
        return _deny("bad-payload", "the hook input is not a JSON object, so the pre-tool guard blocked the call")
    event = payload.get("hook_event_name")
    if not isinstance(event, str):
        return _deny("bad-payload", "hook_event_name is missing or not a string, so the pre-tool guard "
                                    "blocked the call")
    agent = EVENTS.get(event)
    if agent is None:
        return _allow("cannot-judge", "hook_event_name is %r, not a PreToolUse or BeforeTool event "
                                      "the guard knows" % (event,))
    tool_name = payload.get("tool_name")
    if not isinstance(tool_name, str) or not tool_name:
        return _missing_field("(unnamed)", "tool_name")
    tool_input = payload.get("tool_input")
    if not isinstance(tool_input, dict):
        return _missing_field(tool_name, "tool_input")
    if _judged_chars(tool_name, tool_input) > MAX_JUDGED_CHARS:
        return _deny("input-too-large", TOO_LARGE_REASON % (MAX_JUDGED_CHARS, "command, URL and path"))
    if tool_name in SHELL_TOOLS[agent]:
        command = tool_input.get("command")
        if not isinstance(command, str):
            return _missing_field(tool_name, "command")
        dialect = "powershell" if tool_name == "PowerShell" else "bash"
        gemini = agent == "gemini-cli"  # may run it in powershell.exe, where a,b is two words: grep patterns are judged
        return _check_command(command, allowed_hosts, dialect, context=JudgeContext(gemini, frozenset(), not gemini))
    if tool_name in FILE_TOOLS[agent]:
        return _check_file_tool(tool_name, tool_input)
    if tool_name in FETCH_TOOLS[agent]:
        url = tool_input.get("url")
        return _url_denial(url, allowed_hosts) or _allow() if isinstance(url, str) else _missing_field(tool_name, "url")
    denied, note = _check_fields(tool_name, tool_input, allowed_hosts)
    if denied is None and (agent == "gemini-cli" or tool_name.startswith(MCP_TOOL_PREFIX)):
        denied = _check_queries(tool_name, tool_input)
    if denied is not None:
        return denied
    result = _allow("unjudged-tool", "tool %s is not one this guard knows by name, so only its command, "
                                     "URL, path and query fields were judged" % tool_name)
    return {**result, "note": note} if note else result


def _load_sibling(path):
    """A module kept beside this script, loaded by its path. A missing file
    raises, so a call that needs it is blocked as an internal error."""
    spec = importlib.util.spec_from_file_location(os.path.basename(path)[:-3], path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@functools.lru_cache(maxsize=None)
def _shell():
    """pre_tool_guard_shell.py (how a command string splits into words), loaded on first use."""
    return _load_sibling(os.path.join(HERE, "pre_tool_guard_shell.py"))


@functools.lru_cache(maxsize=None)
def _fetch():
    """pre_tool_guard_fetch.py (curl and wget options), loaded on first use."""
    return _load_sibling(os.path.join(HERE, "pre_tool_guard_fetch.py"))


def should_log(result):
    """Log denials and allows it could not fully judge, not routine allows."""
    return (result["decision"] == "deny" or result.get("note") is not None
            or result["rule"] in ("cannot-judge", "unjudged-tool"))


def log_event(payload, result):
    """Append one JSON decision event to .claude/hooks.log. A failed write never changes the decision and is reported
    on stderr; the event never carries the command, the URL path, or file contents."""
    cwd = payload.get("cwd") if isinstance(payload, dict) else None
    base_dir = cwd if isinstance(cwd, str) and cwd else os.getcwd()
    event = {"timestamp": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"), "hook_id": HOOK_ID}
    if isinstance(payload, dict):
        for key in ("hook_event_name", "session_id", "tool_name", "tool_use_id"):
            value = payload.get(key)
            if isinstance(value, str) and value:
                event[key] = value
    event["decision"] = "denied" if result["decision"] == "deny" else "allowed"
    event["rule"] = result["rule"]
    event["reason"] = result.get("log_reason", result["reason"])
    if result.get("note"):
        event["note"] = result["note"]
    try:
        path = os.path.join(base_dir, LOG_REL_PATH)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "a", encoding="utf-8") as f:
            f.write(json.dumps(event) + "\n")
    except (OSError, ValueError) as exc:  # ValueError: a NUL byte in cwd
        print("pre-tool-guard: could not write %s (%s); the decision stands"
              % (LOG_REL_PATH, getattr(exc, "strerror", None) or type(exc).__name__), file=sys.stderr)


def main(argv=None):
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(encoding="utf-8", errors="backslashreplace")
            except (OSError, ValueError):
                pass
    parser = argparse.ArgumentParser(description="PreToolUse / BeforeTool guard: block destructive "
                                                 "tool calls before they run.")
    parser.add_argument("--allow-hosts", default="",
                        help="comma-separated hosts allowed for outbound fetch, added to PRE_TOOL_GUARD_ALLOWED_HOSTS")
    parser.add_argument("--allow-any-host", action="store_true", help="count every host as allowed for outbound "
                        "fetch; every other rule still applies (off by default)")
    parser.add_argument("--self-test", action="store_true",
                        help="run the built-in block/allow cases and check the denial log line")
    parser.add_argument("--json", action="store_true", help="print self-test findings as JSON")
    args = parser.parse_args(argv)
    try:
        if args.self_test:
            return _run_self_test(args.json)
        return _run_hook(ANY_HOST if args.allow_any_host else load_allowed_hosts(args.allow_hosts))
    except Exception as exc:  # noqa: BLE001 - fail closed: a guard that crashes must block the call
        # Only the exception type: its message may quote the command.
        print(GUARD_ERROR % type(exc).__name__, file=sys.stderr)
        return 2


def _run_self_test(as_json):
    """Run the built-in cases kept in pre_tool_guard_selftest.py beside this script."""
    try:
        cases = _load_sibling(os.path.join(HERE, "pre_tool_guard_selftest.py"))
    except OSError:
        print("pre-tool-guard: pre_tool_guard_selftest.py is not beside this script", file=sys.stderr)
        return 2
    guard = types.SimpleNamespace(decide=decide, log_event=log_event, HOOK_ID=HOOK_ID,
                                  LOG_REL_PATH=LOG_REL_PATH, ANY_HOST=ANY_HOST)
    return cases.run(guard, as_json)


def _run_hook(allowed):
    """Judge the payload on stdin, read as UTF-8 bytes, against the allowed hosts; unparsable input is blocked."""
    try:
        payload = json.loads(sys.stdin.buffer.read().decode("utf-8"))
    except (ValueError, RecursionError):  # not JSON, not UTF-8, or nested too deeply to read
        payload = None
    try:
        result = decide(payload, allowed)
    except Exception as exc:  # noqa: BLE001 - fail closed, and log the denial like any other
        result = _deny("internal-error", GUARD_ERROR % type(exc).__name__)
    if should_log(result):
        log_event(payload, result)
    if result["decision"] == "deny":
        print(result["reason"], file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
