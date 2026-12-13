#!/usr/bin/env python3
"""Verify committed claims by recomputing them. A template: copy it
into your repo, write your own claims file, and run it before every
release.

A claim is one committed number or statement plus the command that
recomputes it. The template runs each command, prints PASS or FAIL per
claim, prints how many passed, and exits 0 only when every claim
passes. A claims file with zero claims fails: a check that runs on
nothing proves nothing.

Claims file: JSON or JSONL, saved as UTF-8 (a byte order mark is
accepted). JSON accepts a list of claims or {"claims": [...]}. JSONL
accepts one claim object per line. Each claim:

    {"id": "V-01",
     "statement": "the example data adds up to its stated total",
     "command": ["{python}", "-c", "import json; d = json.load(open('example-data.json')); print('total', sum(d['values'])); assert sum(d['values']) == d['total']"],
     "contains": "total 60"}

"id" names the claim (text or a whole number, unique in the file),
"statement" says what it claims in plain words, "command" is the argv
list that recomputes it: exit 0 means the claim holds, any other exit
means it failed. The word {python} at the start of a command stands
for the Python that runs this template, because "python3" is not a
command on every machine (a stock Windows install has only "python").
"command" may also be a string.
On POSIX it is split with shlex.split (shell quoting, no shell is run).
On Windows it is split by split_windows below: whitespace separates,
double quotes group, single quotes group when they start a word, and a
backslash is kept as written unless it comes before a double quote
(\\" is a literal quote), so C:\\Users\\x\\python.exe survives. Prefer the
argv list: it means the same on every system. No shell is run, so a
command string that uses | && || ; < or > outside quotes fails without
being run: the words after the operator would reach the first program
as plain arguments. Put a shell in the argv list when you need one:
["sh", "-c", "a | b"]. A command that only prints or returns (echo,
printf, true) fails too, also when run through env: it restates the
number, it does not recompute it. Commands read no input: their standard input is empty.
"contains" is optional: a non-empty substring that
must appear in the command's standard output or standard error for the
claim to pass. Test runners such as unittest write their summary to
standard error, so standard output alone would miss it.
"cwd" is optional: the directory the command runs in, relative to the
claims file. Any other key is refused, so a misspelt "contains" cannot
switch its check off without a word.

Usage:
    python3 verify-template.py claims.json
    python3 verify-template.py claims.jsonl --timeout 120
    python3 verify-template.py claims.json --json

Exit codes: 0 every claim passed; 1 at least one claim failed;
2 the claims file itself is unusable (missing, not UTF-8, malformed,
zero claims, duplicate ids, an unknown key, a claim whose id,
statement, command, contains or cwd is missing, empty or of the wrong
type) or --timeout is not a number above 0.

Standard library only. No claim from any project is hard-coded here:
write your own claims, one per number your README commits to.
"""

import argparse
import json
import math
import os
import re
import shlex
import subprocess
import sys

CLAIM_KEYS = ("id", "statement", "command", "contains", "cwd")
PYTHON_WORD = "{python}"
# Programs that print their arguments or only return: a claim that runs
# one restates its number and recomputes nothing.
RESTATING_PROGRAMS = ("echo", "printf", "true", ":")
# A whole word of an unquoted command string that only a shell would act on.
SHELL_WORD_RE = re.compile(r"^(?:\|\|?|&&?|;|\d*[<>].*|.*(?:;|&&|\|))$")


def _is_text(value):
    return isinstance(value, str) and value.strip() != ""


def _check_claim(claim, n, path):
    """Raise ValueError when claim n cannot be run as written."""
    where = f"claim {n} in {path}"
    if not isinstance(claim, dict):
        raise ValueError(f"{where} is not an object")
    for field in ("id", "statement", "command"):
        if field not in claim:
            raise ValueError(f"{where} is missing {field!r}")
    unknown = sorted(str(key) for key in claim if key not in CLAIM_KEYS)
    if unknown:
        raise ValueError(f"{where} has the unknown key {unknown[0]!r}; "
                         f"the keys are {', '.join(CLAIM_KEYS)}")
    ident = claim["id"]
    if not (_is_text(ident) or (isinstance(ident, int) and not isinstance(ident, bool))):
        raise ValueError(f"{where}: 'id' must be non-empty text or a whole number")
    if not _is_text(claim["statement"]):
        raise ValueError(f"{where}: 'statement' must be non-empty text")
    command = claim["command"]
    is_argv = (isinstance(command, list) and command
               and all(isinstance(part, (str, int, float)) and not isinstance(part, bool)
                       for part in command)
               and str(command[0]).strip() != "")
    if not (_is_text(command) or is_argv):
        raise ValueError(f"{where}: 'command' must be a non-empty list of words "
                         f"(text or numbers) or a non-empty string")
    for field in ("contains", "cwd"):
        if field in claim and not _is_text(claim[field]):
            raise ValueError(f"{where}: {field!r} must be non-empty text; "
                             f"leave the key out when it is not needed")


def load_claims(path):
    """Read a claims file. Returns a list of claim dicts.

    Raises ValueError with a plain message when the file is missing,
    not UTF-8, malformed, empty, has duplicate ids, or a claim has an
    unknown key or a missing, empty or wrongly typed field.
    """
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            text = f.read()
    except UnicodeDecodeError:
        raise ValueError(f"claims file {path} is not UTF-8 text; save it as UTF-8") from None
    except OSError as e:
        raise ValueError(f"cannot read claims file {path}: {e}")
    too_deep = f"{path} is nested too deeply to be a claims file"
    try:
        data = json.loads(text)
        claims = data["claims"] if isinstance(data, dict) else data
    except RecursionError:
        raise ValueError(too_deep) from None
    except (ValueError, KeyError, TypeError):
        claims = None
    if claims is None:
        # Not one JSON document: try one claim object per line.
        claims = []
        for n, line in enumerate(text.splitlines(), 1):
            line = line.strip()
            if not line:
                continue
            try:
                claims.append(json.loads(line))
            except RecursionError:
                raise ValueError(too_deep) from None
            except ValueError as e:
                raise ValueError(f"{path} line {n} is not valid JSON: {e}")
    if not isinstance(claims, list):
        raise ValueError(f"{path} must hold a JSON list of claims, "
                         f"{{\"claims\": [...]}} or one claim per line")
    if not claims:
        raise ValueError(f"{path} holds zero claims: a check that runs "
                         f"on nothing proves nothing; write at least one claim")
    seen = set()
    for n, claim in enumerate(claims, 1):
        _check_claim(claim, n, path)
        key = str(claim["id"]).strip()
        if key in seen:
            raise ValueError(f"duplicate claim id {key!r} in {path}")
        seen.add(key)
    return claims


def shell_operator(command, windows=False):
    """The first word of a command string that only a shell would act on
    (| && || ; a redirect), or None. Quoted text is never an operator:
    double quotes group anywhere, single quotes too on POSIX, and on
    POSIX a backslash keeps the next character. An & or | inside a word,
    as in a URL, is left alone."""
    words, word, quote, i = [], [], None, 0
    while i < len(command):
        ch = command[i]
        if quote:
            if ch == quote:
                quote = None
            word.append("Q")
        elif ch == "\\" and not windows and i + 1 < len(command):
            word.append("Q")
            i += 1
        elif ch == '"' or (ch == "'" and not windows):
            quote = ch
            word.append("Q")
        elif ch.isspace():
            if word:
                words.append("".join(word))
            word = []
        else:
            word.append(ch)
        i += 1
    if word:
        words.append("".join(word))
    for masked in words:
        if SHELL_WORD_RE.match(masked):
            return masked
    return None


def split_windows(command):
    """Split a command string for Windows without eating backslashes.

    Whitespace separates words. Double quotes group, anywhere in a word
    (--name="a b" is one word, --name=a b). Single quotes group only
    when they start a word, so the same claims file works on POSIX. A
    run of backslashes is literal unless a double quote follows it:
    2n backslashes then a quote give n backslashes and the quote opens
    or closes a group; 2n+1 give n backslashes and a literal quote (the
    Microsoft C runtime rule). Raises ValueError on an unclosed quote.
    """
    words, word, quote, started, i = [], [], None, False, 0
    while i < len(command):
        ch = command[i]
        if ch == "\\" and quote != "'":
            j = i
            while j < len(command) and command[j] == "\\":
                j += 1
            run = j - i
            if j < len(command) and command[j] == '"':
                word.append("\\" * (run // 2))
                if run % 2:
                    word.append('"')
                    j += 1
            else:
                word.append("\\" * run)
            started, i = True, j
            continue
        if quote:
            if ch == quote:
                quote = None
            else:
                word.append(ch)
        elif ch == '"' or (ch == "'" and not started):
            quote, started = ch, True
        elif ch.isspace():
            if started:
                words.append("".join(word))
                word, started = [], False
        else:
            word.append(ch)
            started = True
        i += 1
    if quote:
        raise ValueError("No closing quotation")
    if started:
        words.append("".join(word))
    return words


def _program_name(word):
    """The program a command word names, without its folder or .exe."""
    program = os.path.basename(word).lower()
    return program[:-4] if program.endswith(".exe") else program


def _failed(claim, reason):
    return {"id": claim["id"], "statement": claim["statement"],
            "passed": False, "reason": reason}


def run_claim(claim, timeout, base_dir):
    """Run one claim's command. Returns a result dict."""
    command = claim["command"]
    if isinstance(command, str):
        operator = shell_operator(command, windows=os.name == "nt")
        if operator:
            return _failed(claim, f"not run: the command string uses {operator.replace('Q', '')!r} "
                                  f"outside quotes, but no shell is run; use an argv list "
                                  f"such as [\"sh\", \"-c\", \"...\"]")
        try:
            argv = split_windows(command) if os.name == "nt" else shlex.split(command)
        except ValueError as e:
            return _failed(claim, f"could not split command string: {e}")
    else:
        argv = [str(part) for part in command]
    if not argv:
        return _failed(claim, "the command is empty")
    program = _program_name(argv[0])
    if program == "env":
        # env runs the first word after its options and NAME=value
        # pairs: judge that program, not env itself.
        rest = [w for w in argv[1:] if not w.startswith("-") and "=" not in w]
        program = _program_name(rest[0]) if rest else program
    if program in RESTATING_PROGRAMS:
        return _failed(claim, f"not run: {program!r} only prints or returns, so the claim "
                              f"restates its number; the command must recompute it")
    if argv[0] == PYTHON_WORD:
        argv[0] = sys.executable
    cwd = base_dir
    if claim.get("cwd"):
        cwd = os.path.join(base_dir, claim["cwd"])
    try:
        proc = subprocess.run(argv, capture_output=True, text=True,
                              errors="replace", timeout=timeout, cwd=cwd,
                              stdin=subprocess.DEVNULL)
    except subprocess.TimeoutExpired:
        return _failed(claim, f"timed out after {timeout}s")
    except (OSError, ValueError) as e:
        return _failed(claim, f"could not run command: {e}")
    if proc.returncode != 0:
        # The last lines carry the error; the first are a traceback header.
        detail = (proc.stderr.strip() or proc.stdout.strip())[-200:]
        return _failed(claim, f"exit {proc.returncode}" + (f": {detail}" if detail else ""))
    if claim.get("contains") is not None \
            and claim["contains"] not in proc.stdout + proc.stderr:
        # Show what the command did print, on one line, so the reader need
        # not run the command again by hand to see why the text is missing.
        shown = " ".join((proc.stdout + proc.stderr).split())[-200:]
        return _failed(claim, f"output did not contain {claim['contains']!r}; "
                              + (f"last output: {shown}" if shown else "the command printed nothing"))
    return {"id": claim["id"], "statement": claim["statement"],
            "passed": True, "reason": ""}


def verify(claims, timeout=60, base_dir="."):
    """Run every claim. Returns {"results": [...], "passed": n,
    "failed": m}."""
    results = [run_claim(c, timeout, base_dir) for c in claims]
    passed = sum(1 for r in results if r["passed"])
    return {"results": results, "passed": passed,
            "failed": len(results) - passed}


def main(argv=None):
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(encoding="utf-8", errors="backslashreplace")
            except (OSError, ValueError):
                pass
    parser = argparse.ArgumentParser(
        description="Verify committed claims by recomputing them.")
    parser.add_argument("claims", help="claims file (JSON or JSONL)")
    parser.add_argument("--timeout", type=float, default=60,
                        help="seconds allowed per claim command (default 60)")
    parser.add_argument("--json", action="store_true",
                        help="print results as JSON instead of text")
    args = parser.parse_args(argv)
    if not (math.isfinite(args.timeout) and args.timeout > 0):
        print("verify: --timeout must be a number of seconds above 0", file=sys.stderr)
        return 2

    try:
        claims = load_claims(args.claims)
    except ValueError as e:
        print(f"verify: {e}", file=sys.stderr)
        return 2
    base_dir = os.path.dirname(os.path.abspath(args.claims))
    outcome = verify(claims, timeout=args.timeout, base_dir=base_dir)
    total = len(outcome["results"])

    if args.json:
        print(json.dumps(outcome, indent=2))
    else:
        for r in outcome["results"]:
            status = "PASS" if r["passed"] else "FAIL"
            line = f"{status} {r['id']}: {r['statement']}"
            if not r["passed"]:
                line += f" - {r['reason']}"
            print(line)
        print(f"\n{outcome['passed']} of {total} claims passed.")
        if outcome["failed"]:
            print("Fix the failing claims before you release: a README "
                  "number with no passing recomputation behind it is a "
                  "claim, not a result.")
    return 0 if outcome["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
