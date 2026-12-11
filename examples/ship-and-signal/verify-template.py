#!/usr/bin/env python3
"""Verify committed claims by recomputing them. A template: copy it
into your repo, write your own claims file, and run it before every
release.

A claim is one committed number or statement plus the command that
recomputes it. The template runs each command, prints PASS or FAIL per
claim, prints how many passed, and exits 0 only when every claim
passes. A claims file with zero claims fails: a check that runs on
nothing proves nothing.

Claims file: JSON or JSONL. JSON accepts a list of claims or
{"claims": [...]}. JSONL accepts one claim object per line. Each claim:

    {"id": "V-01",
     "statement": "the example data adds up to its stated total",
     "command": ["python3", "-c", "import json; d = json.load(open('example-data.json')); assert sum(d['values']) == d['total']"],
     "contains": "total 60"}

"id" names the claim, "statement" says what it claims in plain words,
"command" is the argv list that recomputes it — exit 0 means the claim
holds, any other exit means it failed. "command" may also be a string.
On POSIX it is split with shlex.split (shell quoting, no shell is run).
On Windows it is split by split_windows below: whitespace separates,
double quotes group, single quotes group when they start a word, and a
backslash is kept as written unless it comes before a double quote
(\\" is a literal quote), so C:\\Users\\x\\python.exe survives. Prefer the
argv list: it means the same on every system. "contains" is optional: a substring that
must appear in the command's standard output or standard error for the
claim to pass — test runners such as unittest write their summary to
standard error, so standard output alone would miss it.
"cwd" is optional: the directory the command runs in, relative to the
claims file.

Usage:
    python3 verify-template.py claims.json
    python3 verify-template.py claims.jsonl --timeout 120
    python3 verify-template.py claims.json --json

Exit codes: 0 every claim passed; 1 at least one claim failed;
2 the claims file itself is unusable (missing, malformed, zero claims,
duplicate ids, a claim missing id, statement or command).

Standard library only. No claim from any project is hard-coded here:
write your own claims, one per number your README commits to.
"""

import argparse
import json
import os
import shlex
import subprocess
import sys


def load_claims(path):
    """Read a claims file. Returns a list of claim dicts.

    Raises ValueError with a plain message when the file is missing,
    malformed, empty, has duplicate ids, or a claim is missing id,
    statement or command.
    """
    try:
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
    except OSError as e:
        raise ValueError(f"cannot read claims file {path}: {e}")
    try:
        data = json.loads(text)
        claims = data["claims"] if isinstance(data, dict) else data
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
            except ValueError as e:
                raise ValueError(f"{path} line {n} is not valid JSON: {e}")
    if not isinstance(claims, list):
        raise ValueError(f"{path} must hold a JSON list of claims, "
                         f"{{\"claims\": [...]}} or one claim per line")
    if not claims:
        raise ValueError(f"{path} holds zero claims — a check that runs "
                         f"on nothing proves nothing; write at least one claim")
    seen = set()
    for n, claim in enumerate(claims, 1):
        if not isinstance(claim, dict):
            raise ValueError(f"claim {n} in {path} is not an object")
        for field in ("id", "statement", "command"):
            if field not in claim:
                raise ValueError(
                    f"claim {n} in {path} is missing {field!r}: {claim}")
        if claim["id"] in seen:
            raise ValueError(
                f"duplicate claim id {claim['id']!r} in {path}")
        seen.add(claim["id"])
    return claims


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


def run_claim(claim, timeout, base_dir):
    """Run one claim's command. Returns a result dict."""
    command = claim["command"]
    if isinstance(command, str):
        try:
            argv = split_windows(command) if os.name == "nt" else shlex.split(command)
        except ValueError as e:
            return {"id": claim["id"], "statement": claim["statement"],
                    "passed": False, "reason": f"could not split command string: {e}"}
    else:
        argv = [str(part) for part in command]
    cwd = base_dir
    if claim.get("cwd"):
        cwd = os.path.join(base_dir, claim["cwd"])
    try:
        proc = subprocess.run(argv, capture_output=True, text=True,
                              errors="replace", timeout=timeout, cwd=cwd)
    except subprocess.TimeoutExpired:
        return {"id": claim["id"], "statement": claim["statement"],
                "passed": False,
                "reason": f"timed out after {timeout}s"}
    except OSError as e:
        return {"id": claim["id"], "statement": claim["statement"],
                "passed": False, "reason": f"could not run command: {e}"}
    if proc.returncode != 0:
        # The last lines carry the error; the first are a traceback header.
        detail = (proc.stderr.strip() or proc.stdout.strip())[-200:]
        return {"id": claim["id"], "statement": claim["statement"],
                "passed": False,
                "reason": f"exit {proc.returncode}"
                          + (f": {detail}" if detail else "")}
    if claim.get("contains") is not None \
            and claim["contains"] not in proc.stdout + proc.stderr:
        return {"id": claim["id"], "statement": claim["statement"],
                "passed": False,
                "reason": f"output did not contain {claim['contains']!r}"}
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
                line += f" — {r['reason']}"
            print(line)
        print(f"\n{outcome['passed']} of {total} claims passed.")
        if outcome["failed"]:
            print("Fix the failing claims before you release: a README "
                  "number with no passing recomputation behind it is a "
                  "claim, not a result.")
    return 0 if outcome["failed"] == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
