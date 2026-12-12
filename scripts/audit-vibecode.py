#!/usr/bin/env python3
"""Audit a codebase against the greppable checks in the vibecode-security skill.

This is the executable half of the skill: the skill tells you what good looks
like, this script tests whether the code actually does it. It checks the items
that can be found by reading the code — the rest of the skill's lists still
need the manual check (IDOR console test, prompt injection, price-from-browser,
SSRF allowlist, rate limits, and the rest).

Usage:
    python3 audit-vibecode.py /path/to/your/app
    python3 audit-vibecode.py /path/to/your/app --strict   # warnings also fail
    python3 audit-vibecode.py /path/to/your/app --json     # machine-readable output
    python3 audit-vibecode.py /path/to/your/app --no-evidence   # findings without excerpts
    python3 audit-vibecode.py /path/to/your/app --waivers scripts/waivers.json

Exit code 0 means no failing check; 1 means at least one check failed.
With --strict, any warning also fails the run. Exit code 2 means the
input could not be used, with or without --strict, and the run prints
one line on stderr saying so: the path is not a directory; or it holds
no readable source file, so nothing was checked; or the scan could not
read part of it — a source file, a built artifact in an output
directory, or a path the walk could not traverse. A scan with
incomplete coverage cannot vouch for what it never saw, so it gives no
verdict: the report over the files that were read is still printed,
but the exit code is 2 even when that report has failures. A file that
is not UTF-8 text (UTF-16, random bytes) counts as a path the scan
could not read. Standard library only.

A finding is a signal to look, not a verdict: read the flagged line before
you fix or waive it. To record a justified exception, put an ignore comment
on the flagged line, for example:
    # audit-vibecode: ignore VIB-02
    // audit-vibecode: ignore VIB-03
For a longer-lived exception, use a waiver file instead (see
scripts/waivers.example.json):
    {"waivers": [{"id": "VIB-02", "file": "src/config.js",
                  "reason": "Firebase web key, public by design",
                  "owner": "Raouf", "expires": "2027-01-31"}]}
A finding is waived when its check id matches and the waiver's file equals
the finding's path relative to the scanned folder (written with /), and today is on or before the expiry
date. A waived finding is reported as WAIVED and does not fail the run. An
expired waiver is reported normally, with a note that it expired — renew
the waiver with a new expiry date or fix the finding.
A passing audit means only that the implemented checks passed. It is not
proof of security.
Every finding's evidence is redacted at creation (see redact_evidence):
a matched credential is flagged, never printed — not in text output,
not in JSON, not in a waived finding. But redaction is not a promise
that an excerpt is safe to share: an evidence line can still contain
unrelated private data from the same line (another value, a name, an
address). A finding is shareable using its rule, file, line, and field
name alone. Excerpts are for local debugging — never paste them into a
ticket or a CI comment. When you share output, run with --no-evidence:
findings still fire with id, severity, file, line, message, and
remediation, and no evidence is emitted at all.

Checks (IDs match the skill's sections):
    VIB-01  FAIL  auth token stored in localStorage / sessionStorage
    VIB-02  FAIL  server secret exposed with NEXT_PUBLIC_ / VITE_ prefix
    VIB-03  FAIL  SQL built from strings ($queryRawUnsafe, Prisma.raw,
                  string concatenation, f-string SQL passed to execute)
                  NOTE: Prisma's $queryRaw tagged template parameterises
                  interpolated values, so it is NOT flagged. For Python
                  files the check parses the file (ast module) instead
                  of matching lines: it catches multiline SQL built by
                  concatenation, triple-quoted f-strings, %-formatting
                  and .format(), and it does NOT flag a static f-string
                  with no interpolation. A file Python cannot parse
                  falls back to the old line regex. For JavaScript and
                  TypeScript files the check joins each statement
                  across lines first (js_statements.py): it catches
                  SQL built by concatenation over several lines and
                  SQL in a template literal with an interpolated
                  value, and it does NOT flag a static template
                  literal with no interpolation. The joiner is not a
                  parser: SQL built through an alias, a helper, or a
                  computed property can still evade it. When the
                  script is copied on its own without
                  js_statements.py, the script exits 2 with a
                  message that the helper is missing.
    VIB-04  FAIL  Math.random / random.* used to make a token or secret
    VIB-05  WARN  JWT accepted with alg none (heuristic — confirm it is
                  real verification config, not a test or comment)
    VIB-06  WARN  CREATE VIEW without security_invoker (needs an RLS review;
                  not every view needs it)
    VIB-07  FAIL  source maps shipped in a build output directory
                  (any .map file, or an inline sourceMappingURL)
    VIB-08  FAIL  .git folder inside a web-served directory
    VIB-09  WARN  hardcoded secret-looking value in source
    VIB-10  WARN  server bound to 0.0.0.0 (confirm it sits behind an
                  authenticated reverse proxy, or bind 127.0.0.1)
    VIB-12  WARN  hardcoded secret assigned across lines, or built by
                  string concatenation, in a Python file — the cases
                  the VIB-09 line regex cannot see (ast module). The
                  same check runs on JavaScript and TypeScript files
                  on joined statements (js_statements.py): a secret
                  built by concatenation over several lines, a secret
                  in a template literal (which VIB-09 cannot see at
                  all), or a secret in an object literal value.
"""

import argparse
import ast
import json
import os
import pathlib
import re
import sys
from datetime import date

# A run from an installed skill must leave the skill folder as it was
# installed. Python would write a __pycache__ folder beside the Python
# files this script loads, so bytecode writing is switched off first.
sys.dont_write_bytecode = True

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from js_statements import (
        js_string_spans,
        normalize_js_statements,
        source_lines,
        strip_js_strings,
    )
except ModuleNotFoundError as exc:
    if exc.name != "js_statements":
        raise
    sys.stderr.write(
        "audit-vibecode: js_statements.py is missing; it must sit beside this script.\n"
    )
    sys.exit(2)


def _report_path(path, root):
    """Path relative to the scanned folder, with / on every OS."""
    return pathlib.PurePath(os.path.relpath(path, root)).as_posix()


CODE_EXTS = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".py", ".sql"}
SKIP_DIRS = {
    "node_modules", ".git", ".venv", "venv", "__pycache__",
    ".tox", ".pytest_cache", "coverage", ".next",
}
# Directories whose contents are build output, not source. Code-pattern
# checks skip them; artifact checks (source maps, .git) look inside them.
OUTPUT_DIRS = {"dist", "build", "out", ".next", "public", "www", "html"}

TOKEN_WORDS = r"token|auth|session|jwt|access|refresh|secret|password|passwd|otp|nonce|reset"

# Variable names that are public by design, not secrets, even with a
# NEXT_PUBLIC_ / VITE_ prefix. A Firebase web API key is a public client
# identifier (restricted by API rules, not by secrecy); a *_PUBLIC_KEY is
# a cryptographic public key, which is meant to be public.
PUBLIC_KEY_NAMES = {
    "FIREBASE_API_KEY",
    "STRIPE_PUBLISHABLE_KEY",
    "SUPABASE_ANON_KEY",
    "SUPABASE_PUBLISHABLE_KEY",
    "POSTHOG_KEY",
    "ALGOLIA_SEARCH_KEY",
    "MAPBOX_ACCESS_TOKEN",
    "SENTRY_DSN",
}

CHECKS = {
    "VIB-01": ("FAIL", "auth token in localStorage / sessionStorage"),
    "VIB-02": ("FAIL", "server secret with NEXT_PUBLIC_ / VITE_ prefix"),
    "VIB-03": ("FAIL", "SQL built from strings"),
    "VIB-04": ("FAIL", "Math.random / random.* used for a token"),
    "VIB-05": ("WARN", "JWT accepted with alg none (heuristic)"),
    "VIB-06": ("WARN", "CREATE VIEW without security_invoker"),
    "VIB-07": ("FAIL", "source maps shipped in build output"),
    "VIB-08": ("FAIL", ".git folder inside a web-served directory"),
    "VIB-09": ("WARN", "hardcoded secret-looking value"),
    "VIB-10": ("WARN", "server bound to 0.0.0.0"),
    "VIB-12": ("WARN", "hardcoded secret assigned across lines (Python AST)"),
}


# A credential value must never reach the output: not in text mode, not in
# JSON, not in a waived finding. Every finding's evidence passes through
# redact_evidence() at creation, so the scanner can flag a secret without
# printing it into logs, CI output, or a JSON file. The variable name and
# the fact a value was present are kept; only the value is masked. The
# helper is idempotent, so applying it twice (at creation and again at
# assembly) changes nothing.
_SENSITIVE_NAME = (
    r"[A-Za-z0-9_.\-]*?(?:key|secret|password|passwd|pwd|token|auth|"
    r"private|credential|bearer)[A-Za-z0-9_.\-]*"
)
_TOKEN_PREFIXES = (
    r"sk[-_][A-Za-z0-9_\-]{8,}",  # OpenAI / Stripe-style sk_ keys
    r"(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{8,}",  # GitHub personal tokens
    r"github_pat_[A-Za-z0-9_]{8,}",
    r"xox[baprs]-[A-Za-z0-9\-]{10,}",  # Slack tokens
    r"AKIA[0-9A-Z]{16}",  # AWS access key id
    # A JWT: three base64url segments separated by dots.
    r"eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}",
)


def redact_evidence(text):
    """Mask credential values in a source-line snippet.

    Keeps the variable name and the fact a value was present; never the
    value itself. Covers, in order: known token prefixes anywhere in the
    line, Bearer/Basic tokens, values assigned to a sensitive-named
    variable (quoted or bare), and any other long high-entropy quoted
    string. URLs, paths and SQL contain slashes or spaces, so they
    survive; a value the patterns do not recognise is NOT masked — the
    skill states that limit plainly.
    """
    if not text:
        return text
    for pattern in _TOKEN_PREFIXES:
        text = re.sub(pattern, "[REDACTED]", text)
    text = re.sub(r"(Bearer\s+)[A-Za-z0-9_\-./+=]{8,}", r"\1[REDACTED]", text, flags=re.IGNORECASE)
    text = re.sub(r"(Basic\s+)[A-Za-z0-9+/=]{8,}", r"\1[REDACTED]", text, flags=re.IGNORECASE)
    # Quoted value after a sensitive-named variable:
    #   OPENAI_API_KEY = "sk-..."  /  "api_key": 'ghp_...'  /  NEXT_PUBLIC_X="..."
    text = re.sub(
        r"(" + _SENSITIVE_NAME + r"[\"']?\s*[:=]\s*)([\"'])([^\"']+)\2",
        r"\1\2[REDACTED]\2",
        text,
        flags=re.IGNORECASE,
    )
    # Bare value after a sensitive-named variable:  api_key = sk-...
    # The value class excludes opening brackets, so a call or a bracketed
    # value is not half-eaten: api_key = get_key() redacts to
    # api_key = [REDACTED](), not api_key = [REDACTED]) with a dangling
    # closer, and key = [1, 2, 3] is left alone — it holds no credential.
    text = re.sub(
        r"(" + _SENSITIVE_NAME + r"[\"']?\s*[:=]\s*)([^\s,;\)\]\}\"'\([{]+)",
        r"\1[REDACTED]",
        text,
        flags=re.IGNORECASE,
    )
    # Any other long high-entropy quoted string (a token with no name
    # nearby). Slashes and spaces are excluded, so URLs, paths and SQL
    # are left alone.
    text = re.sub(r"([\"'])[A-Za-z0-9_\-+=]{24,}\1", r"\1[REDACTED]\1", text)
    return text


def is_env_file(name):
    return name == ".env" or name.startswith(".env.")


def is_code_file(path):
    _, ext = os.path.splitext(path)
    return ext.lower() in CODE_EXTS or is_env_file(os.path.basename(path))


def is_test_file(rel):
    """True for test files only: test dirs, or test/spec filename patterns.

    A substring match would wrongly skip production files such as
    contest.ts, so match path components and filename patterns instead.
    rel is the path inside the scanned folder, with /, so folders above
    the scanned folder never count.
    """
    parts = [p.lower() for p in rel.split("/")]
    if any(p in ("test", "tests", "__tests__", "spec", "specs") for p in parts):
        return True
    name = parts[-1]
    return (
        name.startswith("test_")
        or name.endswith("_test.py")
        or ".test." in name
        or ".spec." in name
    )


def read_text(path):
    """The file's text, or None when it cannot be read as UTF-8 text
    (permission denied, UTF-16, random bytes): such a file is counted
    and named as unreadable, never skipped in silence. A NUL character
    marks UTF-16 without a BOM, which decodes as UTF-8 but is not text."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            text = f.read()
    except (OSError, UnicodeDecodeError):
        return None
    return None if "\x00" in text else text


def _readable(path):
    """True when the file can be opened for reading (one byte)."""
    try:
        with open(path, "rb") as f:
            f.read(1)
        return True
    except OSError:
        return False


def _walk(root, traversal_errors):
    """os.walk that records the paths it could not traverse — and
    removes them from the walk's own inputs before yielding.

    traversal_errors is a dict rel-path -> reason, shared across the
    walks of one run so a path is recorded once. Two gaps are recorded:
    a directory os.walk cannot list (reported via onerror), and a
    symlinked path os.walk never follows — a dangling link, or a link
    whose target escapes the scanned tree. A link whose target stays
    inside the tree is not a problem: the target is walked by its real
    path.

    The boundary is enforced here, at walk time, not by the reader:
    a flagged link is removed from dirnames/filenames before the
    yield, so no consumer of this walk — the pattern checks, the
    artifact checks, the build-artifact count — ever sees the path
    and the file is never opened. The exclusion is still recorded in
    traversal_errors, so the run reports the gap and --strict fails
    it instead of silently scanning a partial tree. Paths are stored
    relative to root, so the unreadable count and the unreadable list
    agree.
    """
    root_real = os.path.realpath(root)

    def on_error(exc):
        traversal_errors.setdefault(
            _report_path(getattr(exc, "filename", root), root), str(exc)
        )

    for dirpath, dirnames, filenames in os.walk(root, onerror=on_error):
        flagged_dirs = set()
        flagged_files = set()
        for entry in list(dirnames) + list(filenames):
            full = os.path.join(dirpath, entry)
            if os.path.islink(full):
                target = os.path.realpath(full)
                if not os.path.exists(full):
                    reason = "symlinked path excluded from the scan (dangling link — target does not exist)"
                elif not (
                    target == root_real or target.startswith(root_real + os.sep)
                ):
                    reason = "symlinked path excluded from the scan (target outside the scanned tree)"
                else:
                    continue
                traversal_errors.setdefault(_report_path(full, root), reason)
                if entry in dirnames:
                    flagged_dirs.add(entry)
                else:
                    flagged_files.add(entry)
        # Exclude flagged links from the scan inputs before yielding:
        # nothing downstream may open a file outside the project tree,
        # even one that was already flagged.
        dirnames[:] = [d for d in dirnames if d not in flagged_dirs]
        filenames[:] = [f for f in filenames if f not in flagged_files]
        yield dirpath, dirnames, filenames


def walk_source(root, traversal_errors):
    """Yield code files, skipping vendored dirs.

    Paths the walk could not traverse are recorded in traversal_errors
    instead of silently skipped — a directory the walk never entered
    is a coverage gap, not an empty directory.
    """
    for dirpath, dirnames, filenames in _walk(root, traversal_errors):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and d not in OUTPUT_DIRS]
        for name in filenames:
            # The audit script contains the flagged strings as its own
            # patterns, and its test file contains them as fixtures —
            # neither is an app, so the script must not audit either.
            if name.startswith("audit-vibecode") or name.startswith("test_audit_vibecode"):
                continue
            path = os.path.join(dirpath, name)
            if is_code_file(path):
                yield path


def ignored(line, check_id):
    return f"audit-vibecode: ignore {check_id}" in line


def check_vib01(path, text):
    """Auth token in localStorage / sessionStorage."""
    findings = []
    pattern = re.compile(
        r"(localStorage|sessionStorage)\s*\.\s*(getItem|setItem)\s*\(\s*['\"][^'\"]*("
        + TOKEN_WORDS + r")[^'\"]*['\"]",
        re.IGNORECASE,
    )
    prop = re.compile(
        r"(localStorage|sessionStorage)\s*(?:\.\s*(token|accessToken|refreshToken|authToken|jwt)\b"
        r"|\[\s*['\"][^'\"]*(" + TOKEN_WORDS + r")[^'\"]*['\"]\s*\])",
        re.IGNORECASE,
    )
    for i, line in enumerate(source_lines(text), 1):
        if ignored(line, "VIB-01"):
            continue
        if pattern.search(line) or prop.search(line):
            findings.append((i, "token kept in browser storage — move it to a server-set HttpOnly cookie (skill: Auth)", redact_evidence(line.strip())))
    return findings


def check_vib02(path, text):
    """Server secret exposed to the frontend build."""
    findings = []
    pattern = re.compile(
        r"\b(NEXT_PUBLIC|VITE)_([A-Z0-9_]*?(KEY|SECRET|TOKEN|PASSWORD|PASSWD|PRIVATE))\b"
    )
    for i, line in enumerate(source_lines(text), 1):
        if ignored(line, "VIB-02"):
            continue
        for m in pattern.finditer(line):
            suffix = m.group(2)
            if suffix in PUBLIC_KEY_NAMES or suffix.endswith("PUBLIC_KEY"):
                continue
            findings.append((i, "secret with a NEXT_PUBLIC_ / VITE_ prefix is baked into the frontend build — keep it server-side", redact_evidence(line.strip())))
            break
    return findings


_SQL_KEYWORD_RE = re.compile(r"\b(SELECT|INSERT|UPDATE|DELETE)\b", re.IGNORECASE)


def _string_expr(node):
    """Static text of a string-building expression, or None.

    Returns (text, dynamic): text is the string with every interpolated
    part replaced by a placeholder, dynamic is True when any part comes
    from outside the literal — an f-string placeholder, a concatenated
    variable, a %-format value, or a .format() argument. A plain string
    constant is (value, False); anything that is not a string expression
    at all is None.
    """
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value, False
    if isinstance(node, ast.JoinedStr):
        parts = []
        dynamic = False
        for value in node.values:
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                parts.append(value.value)
            elif isinstance(value, ast.FormattedValue):
                dynamic = True
                parts.append("{}")
            else:
                return None
        return "".join(parts), dynamic
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left = _string_expr(node.left)
        right = _string_expr(node.right)
        if left is None and right is None:
            return None
        if left is None:
            return right[0], True
        if right is None:
            return left[0], True
        return left[0] + right[0], left[1] or right[1]
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod):
        left = _string_expr(node.left)
        if left is None:
            return None
        return left[0], True
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr == "format":
        base = _string_expr(node.func.value)
        if base is None:
            return None
        return base[0], bool(node.args or node.keywords)
    return None


def _ast_sql_findings(tree, lines):
    """VIB-03 for Python, by parsing instead of matching lines.

    Flags a string expression that contains a SQL keyword and is built
    from outside the literal — an f-string with a placeholder, a
    concatenation with a variable, %-formatting, or .format() with
    arguments — when it is assigned to a name, returned, or passed to
    execute() / executemany(). A static string, including a static
    f-string with no placeholder, is not flagged: it is the query text
    a parameterised call needs. A name first assigned a static SQL
    string and then extended with += is flagged at the += line. What
    this does not follow: SQL text built in another function, joined
    with "".join, or formatted from a variable holding the template.
    """
    findings = []

    def flag(node, message):
        line_no = node.lineno
        if ignored(lines[line_no - 1], "VIB-03"):
            return
        if not any(f[0] == line_no for f in findings):
            findings.append((line_no, message, redact_evidence(lines[line_no - 1].strip())))

    def check_expr(node, message):
        parsed = _string_expr(node)
        if parsed is None:
            return False
        text, dynamic = parsed
        if dynamic and _SQL_KEYWORD_RE.search(text):
            flag(node, message)
            return True
        return False

    # Names first assigned a static SQL string: extending one with +=
    # turns a safe query into string-built SQL.
    sql_vars = set()
    for node in ast.walk(tree):
        if isinstance(node, (ast.Assign, ast.AnnAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            value = node.value
            if value is None:
                continue
            parsed = _string_expr(value)
            if parsed is not None and _SQL_KEYWORD_RE.search(parsed[0]):
                # Only a static assignment joins this set: a name first
                # assigned dynamic SQL was already flagged at that line,
                # so extending it needs no second finding.
                if not parsed[1]:
                    for target in targets:
                        if isinstance(target, ast.Name):
                            sql_vars.add(target.id)
            check_expr(
                value,
                "SQL built from strings with interpolation — use parameterised queries",
            )
        elif isinstance(node, ast.Return):
            if node.value is not None:
                check_expr(
                    node.value,
                    "SQL built from strings with interpolation — use parameterised queries",
                )
        elif isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name):
            if node.target.id in sql_vars and not (
                isinstance(node.value, ast.Constant) and isinstance(node.value.value, str)
            ):
                flag(
                    node,
                    "SQL string extended with a variable — use parameterised queries",
                )
        elif isinstance(node, ast.Call):
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else (
                func.id if isinstance(func, ast.Name) else ""
            )
            if name in ("execute", "executemany") and node.args:
                check_expr(
                    node.args[0],
                    "SQL built from strings passed to execute() — use parameterised queries",
                )
    return findings


def _regex_python_sql_findings(lines):
    """VIB-03 for Python when the file cannot be parsed: the old line
    regex, kept so a syntax error does not also silence the check."""
    findings = []
    sql_vars = set()
    assign = re.compile(
        r"(\w+)\s*=\s*f['\"][^'\"]*\b(SELECT|INSERT|UPDATE|DELETE)\b", re.IGNORECASE
    )
    for line in lines:
        m = assign.search(line)
        if m:
            sql_vars.add(m.group(1))
    for i, line in enumerate(lines, 1):
        if ignored(line, "VIB-03"):
            continue
        if re.search(r"\.(execute|executemany)\s*\(\s*f['\"]", line):
            findings.append((i, "f-string passed to execute() builds SQL from strings — use parameterised queries", redact_evidence(line.strip())))
        elif sql_vars and re.search(r"\.(execute|executemany)\s*\(\s*(" + "|".join(sorted(sql_vars)) + r")\b", line):
            findings.append((i, "f-string SQL executed through a variable — use parameterised queries", redact_evidence(line.strip())))
    return findings


_JS_SQL_SHAPE_RE = re.compile(
    r"(?:^|[(;]|__X__)\s*(?:(?:/\*.*?\*/|--[^\n]*(?:\n|$))\s*)*"
    r"(?:EXPLAIN\s+(?:ANALYZE\s+)?)?(?:"
    r"(SELECT)\b.*?\b(FROM)\b"
    r"|(INSERT)\s+(INTO)\b"
    r"|(UPDATE)\s+(?:ONLY\s+)?[A-Za-z_\"][A-Za-z0-9_\".]*(?:\s+(?:AS\s+)?[A-Za-z_]\w*)?\s+(SET)\b"
    r"|(DELETE)\s+(FROM)\b)",
    re.IGNORECASE | re.DOTALL,
)


def _case_style(word):
    return "upper" if word.isupper() else "lower" if word.islower() else "mixed"


def _looks_like_sql(sql_text):
    """True when text reads as a SQL statement, not an English sentence.

    The statement must start the text (or follow an opening bracket, a
    semicolon or an interpolated value); SQL comments (/* ... */ or
    -- to the end of the line) may come before it. A UI string such as
    "Select a plan from the list" or "Delete from cart" starts with a
    capitalised verb and goes on with a lower-case "from", so it is not
    SQL: a capitalised verb counts only when the second keyword is
    capitalised too (Select..From). An all-upper or all-lower verb
    counts with the second keyword in any case (SELECT..from,
    select..FROM), because a sentence does not start that way but
    hand-written SQL often does. Not caught: SQL written with a
    capitalised verb and a lower-case second keyword ("Select * from
    users"). Still flagged: a sentence that starts with an all-lower or
    all-upper verb ("select a file from your computer", "DELETE FROM
    CART?").
    """
    for m in _JS_SQL_SHAPE_RE.finditer(sql_text):
        verb, second = [_case_style(g) for g in m.groups() if g]
        if verb != "mixed" or second == "mixed":
            return True
    return False


def _js_literal_body(text, code, start, end):
    """Text of one string literal, each ${...} replaced by __X__."""
    body = "".join(
        text[i] if code[i].isspace() or text[i].isspace() else "\0"
        for i in range(start + 1, end - 1)
    )
    return re.sub("\0+", " __X__ ", body)


def _js_sql_literals(text, code):
    """(joined, template_sql) for one joined statement.

    joined is the statement's string literals read as one string:
    literals joined by + alone are glued together, anything else
    between two literals becomes __X__, so SQL split over several
    literals ("SELECT id " + "FROM users") or around a variable
    ("UPDATE " + table + " SET ...") is still read as one statement.
    template_sql is True when a template literal holds SQL with an
    interpolated ${...} value.
    """
    parts = []
    template_sql = False
    prev_end = None
    for start, end in sorted(js_string_spans(text)):
        if prev_end is not None and start < prev_end:
            continue  # a literal nested inside a template's ${...}
        if prev_end is not None:
            parts.append("" if not code[prev_end:start].strip(" \t\r\n+()") else " __X__ ")
        body = _js_literal_body(text, code, start, end)
        if text[start] == "`" and "__X__" in body and _looks_like_sql(body):
            template_sql = True
        parts.append(body)
        prev_end = end
    return "".join(parts), template_sql


def check_vib03(path, text):
    """SQL built from strings.

    Prisma's $queryRaw tagged template parameterises interpolated values,
    so a ${...} inside it is safe and is NOT flagged. The traps are
    $queryRawUnsafe, Prisma.raw, string concatenation, and f-string SQL
    that reaches execute() through a variable. For Python files the
    f-string and concatenation traps are found by parsing the file
    (see _ast_sql_findings): the line regex missed multiline SQL, and
    it falsely flagged a static f-string with no interpolation.
    """
    findings = []
    lines = source_lines(text)
    # $queryRawUnsafe with ${...} interpolation (both tagged template and call form): genuinely unsafe.
    for m in re.finditer(r"\$queryRawUnsafe\s*\(?\s*`[^`]*\$\{", text, re.DOTALL):
        line_no = text.count("\n", 0, m.start()) + 1
        if ignored(lines[line_no - 1], "VIB-03"):
            continue
        findings.append((line_no, "$queryRawUnsafe with ${...} interpolation builds SQL from user input — use the typed client or Prisma.sql with parameters", redact_evidence(lines[line_no - 1].strip())))
    # $queryRawUnsafe without interpolation: may still be unsafe; warn.
    for i, line in enumerate(lines, 1):
        if ignored(line, "VIB-03"):
            continue
        if "$queryRawUnsafe" in line and "${" not in line and not any(
            f[0] == i for f in findings
        ):
            findings.append((i, "$queryRawUnsafe does not parameterise — verify its arguments are placeholders, not interpolated values", redact_evidence(line.strip())))
        if "Prisma.raw(" in line:
            findings.append((i, "Prisma.raw builds a raw SQL fragment — safe only for trusted, fixed fragments, never user input", redact_evidence(line.strip())))
    # JavaScript/TypeScript: SQL keyword inside a string joined by +,
    # or inside a template literal with an interpolated value. The
    # statements are joined across lines first, so a query built over
    # several lines is read as one statement with the line it starts
    # on.
    if path.endswith((".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs")):
        for stmt in normalize_js_statements(text):
            if "$queryRaw" in stmt.text and "$queryRawUnsafe" not in stmt.text:
                continue  # the tagged template parameterises; $queryRawUnsafe is unsafe and handled above/below
            code = strip_js_strings(stmt.text)
            sql_text, template_sql = _js_sql_literals(stmt.text, code)
            if not _looks_like_sql(sql_text):
                continue
            message = None
            if re.search(r"\+\s*[A-Za-z_$]", code):
                message = "SQL built by string concatenation — use parameterised queries"
            elif template_sql:
                message = "SQL built by template-literal interpolation — use parameterised queries"
            if message is None:
                continue
            if any(ignored(lines[n - 1], "VIB-03") for n in range(stmt.first_line, stmt.end_line + 1)):
                continue
            if not any(stmt.start_line <= f[0] <= stmt.end_line for f in findings):
                findings.append((stmt.start_line, message, redact_evidence(lines[stmt.start_line - 1].strip())))
    # Python: parse the file; fall back to the line regex on a syntax error.
    if path.endswith(".py"):
        try:
            tree = ast.parse(text)
        except SyntaxError:
            tree = None
        if tree is not None:
            findings.extend(_ast_sql_findings(tree, lines))
        else:
            findings.extend(_regex_python_sql_findings(lines))
    return findings


def check_vib04(path, text):
    """Math.random / random.* used to make a token."""
    findings = []
    for i, line in enumerate(source_lines(text), 1):
        if ignored(line, "VIB-04"):
            continue
        low = line.lower()
        if re.search(r"math\.random\s*\(", line, re.IGNORECASE) and re.search(TOKEN_WORDS, low):
            findings.append((i, "Math.random is predictable — use crypto.randomBytes / getRandomValues for tokens", redact_evidence(line.strip())))
        if re.search(r"random\.(random|choice|randint|randrange|sample)\s*\(", line) and re.search(TOKEN_WORDS, low):
            findings.append((i, "random.* is predictable — use the secrets module for tokens", redact_evidence(line.strip())))
    return findings


def check_vib05(path, text):
    """JWT accepted with alg none — a heuristic, not proof."""
    findings = []
    patterns = [
        re.compile(r"alg\w*\s*[:=]\s*['\"]none['\"]", re.IGNORECASE),
        re.compile(r"algorithms\s*[:=]\s*\[[^\]]*['\"]none['\"]", re.IGNORECASE),
    ]
    for i, line in enumerate(source_lines(text), 1):
        if ignored(line, "VIB-05"):
            continue
        if any(p.search(line) for p in patterns):
            findings.append((i, "JWT accepted with alg none — confirm this is real verification config, not a test or comment, then pin the expected algorithm server-side", redact_evidence(line.strip())))
    return findings


def check_vib06(path, text):
    """CREATE VIEW without security_invoker."""
    findings = []
    if not path.endswith(".sql"):
        return findings
    for m in re.finditer(r"CREATE\s+(OR\s+REPLACE\s+)?VIEW\b", text, re.IGNORECASE):
        stmt = text[m.start():text.find(";", m.start())]
        if "security_invoker" not in stmt.lower():
            line_no = text.count("\n", 0, m.start()) + 1
            if ignored(source_lines(text)[line_no - 1], "VIB-06"):
                continue
            findings.append((line_no, "view without security_invoker — review whether it exposes RLS-protected rows; not every view needs it", redact_evidence(source_lines(text)[line_no - 1].strip())))
    return findings


def check_vib07(path, text):
    """Source maps shipped in build output (config flag)."""
    findings = []
    if re.search(r"productionBrowserSourceMaps\s*:\s*true", text):
        for i, line in enumerate(source_lines(text), 1):
            if ignored(line, "VIB-07"):
                continue
            if "productionBrowserSourceMaps" in line:
                findings.append((i, "productionBrowserSourceMaps is on — do not ship source maps to production", redact_evidence(line.strip())))
    return findings


_SECRET_VALUE_RE = re.compile(
    r"(api[_-]?key|secret|password|passwd|pwd|private[_-]?key)\s*[:=]\s*['\"][A-Za-z0-9_\-./+=]{8,}['\"]",
    re.IGNORECASE,
)
_SECRET_PLACEHOLDERS = ("your-", "xxx", "change-me", "example", "placeholder", "***", "todo")
_SECRET_ENV_MARKERS = ("process.env", "os.environ", "os.getenv", "getenv(", "environ[")


def check_vib09(path, text):
    """Hardcoded secret-looking value in source."""
    findings = []
    if is_test_file(path):
        return findings
    if os.path.basename(path) == ".env.example":
        return findings
    for i, line in enumerate(source_lines(text), 1):
        if ignored(line, "VIB-09"):
            continue
        if _SECRET_VALUE_RE.search(line):
            low = line.lower()
            if any(p in low for p in _SECRET_ENV_MARKERS):
                continue
            if any(p in low for p in _SECRET_PLACEHOLDERS):
                continue
            findings.append((i, "hardcoded secret-looking value — move it to a server-side environment variable", redact_evidence(line.strip())))
    return findings


def check_vib10(path, text):
    """Server bound to 0.0.0.0.

    0.0.0.0 answers on every network interface, so a dev server bound
    to it is public on the local network, not local. A bind behind an
    authenticated reverse proxy, or inside a container that must be
    reachable, is legitimate — that is why this is a warning, not a
    failure. An allowlist that names 0.0.0.0 is not a bind and is not
    flagged. Test files are skipped, as in VIB-09.
    """
    findings = []
    if is_test_file(path):
        return findings
    if os.path.basename(path) == ".env.example":
        return findings
    key_value = re.compile(
        r"([A-Za-z_][A-Za-z0-9_]*)\s*[:=]\s*['\"]?0\.0\.0\.0['\"]?"
    )
    cli_host = re.compile(r"--host[= ]0\.0\.0\.0\b")
    call_bind = re.compile(r"\b(bind|listen|serve)\s*\([^)]*['\"]0\.0\.0\.0['\"]")
    for i, line in enumerate(source_lines(text), 1):
        if ignored(line, "VIB-10"):
            continue
        hit = False
        for m in key_value.finditer(line):
            key = m.group(1).lower()
            if "allow" in key:
                continue
            if "host" in key or "bind" in key or "listen" in key:
                hit = True
                break
        if not hit and (cli_host.search(line) or call_bind.search(line)):
            hit = True
        if hit:
            findings.append((i, "server bound to 0.0.0.0 — confirm it sits behind an authenticated reverse proxy, or bind 127.0.0.1", redact_evidence(line.strip())))
    return findings


_SENSITIVE_NAME_RE = re.compile(
    r"(key|secret|password|passwd|pwd|token|auth|private|credential|bearer)",
    re.IGNORECASE,
)


def _contains_env_call(node):
    """True when a value is read from the environment, not hardcoded."""
    for child in ast.walk(node):
        if isinstance(child, ast.Call):
            func = child.func
            name = ""
            if isinstance(func, ast.Attribute):
                name = func.attr
            elif isinstance(func, ast.Name):
                name = func.id
            if name in ("getenv", "get") and isinstance(func, ast.Attribute):
                value = func.value
                if isinstance(value, ast.Attribute) and value.attr == "environ":
                    return True
                if isinstance(value, ast.Name) and value.id == "os":
                    return True
            if name == "getenv":
                return True
        if isinstance(child, ast.Attribute):
            if child.attr == "environ" and isinstance(child.value, ast.Name) and child.value.id == "os":
                return True
    return False


def _static_secret_text(node):
    """Static text of a secret-value expression, or None.

    A single string constant, an f-string's constant parts, or string
    constants joined by +. Anything built from a call or a name is not
    a hardcoded value, so it returns None.
    """
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        parts = []
        for value in node.values:
            if isinstance(value, ast.Constant) and isinstance(value.value, str):
                parts.append(value.value)
            elif isinstance(value, ast.FormattedValue):
                parts.append("{}")
            else:
                return None
        return "".join(parts)
    if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
        left = _static_secret_text(node.left)
        right = _static_secret_text(node.right)
        if left is None or right is None:
            return None
        return left + right
    return None


_JS_STRING_RE = re.compile(
    r"""'(?:[^'\\\n]|\\.)*'|"(?:[^"\\\n]|\\.)*"|`(?:[^`\\]|\\.)*`""",
    re.DOTALL,
)
_JS_ASSIGN_RE = re.compile(r"\b([A-Za-z_$][A-Za-z0-9_$]*)\s*=(?![=>])")
_JS_KEY_RE = re.compile(r"[{,]\s*[\"']?([A-Za-z_$][A-Za-z0-9_$-]*)[\"']?\s*:")


def _js_value_end(code_value):
    """Index where an assigned value ends in stripped code: the first
    semicolon, comma, or closing bracket at the value's own bracket
    depth, or the end of the value. Strings are already blanked in
    stripped code, so a comma inside a string does not cut the value
    short, and a comma inside a nested call or array does not either.
    """
    depth = 0
    for i, ch in enumerate(code_value):
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            if depth == 0:
                return i
            depth -= 1
        elif ch in ";," and depth == 0:
            return i
    return len(code_value)


def _js_secret_findings(path, text):
    """VIB-12 for JavaScript/TypeScript, on joined statements.

    Finds an assignment to a sensitive-named variable, or a sensitive
    key in an object literal, whose value is a secret no single line
    holds whole: string fragments joined by + over several lines, or
    a template literal (which VIB-09 cannot see at all). A value with
    an interpolated ${...} is not purely hardcoded, so it is not
    flagged; a value read from the environment is not flagged either.
    Only the shapes the line regex cannot see are flagged, and a
    finding VIB-09 already fires on the first line is not repeated.
    """
    findings = []
    lines = source_lines(text)
    for stmt in normalize_js_statements(text):
        code = strip_js_strings(stmt.text)
        # Every sensitive-named assignment or object key in the statement
        # is a candidate; the first one whose value is a string expression
        # is checked. Quoted keys are blanked in stripped code, so the key
        # pattern runs on the raw text — and a match whose opening brace
        # or comma sits inside a string (JSON text in a string, for
        # example) is not a key at all, so it is skipped.
        candidates = [
            m.end() for m in _JS_ASSIGN_RE.finditer(code)
            if _SENSITIVE_NAME_RE.search(m.group(1))
        ]
        spans = js_string_spans(stmt.text)
        candidates += [
            m.end() for m in _JS_KEY_RE.finditer(stmt.text)
            if not any(s <= m.start() < e for s, e in spans)
            and _SENSITIVE_NAME_RE.search(m.group(1))
        ]
        raw_value = None
        for value_at in candidates:
            code_value = code[value_at:]
            value_code = code_value[:_js_value_end(code_value)]
            # A hardcoded secret is a string expression: string literals,
            # optionally joined by + and wrapped in parentheses. An
            # object, array, call, ternary or lookup that merely contains
            # strings (a schema, a field list, an allowlist) is not one.
            if re.sub(r"\bas\s+(?:const|string)\b", "", value_code).strip(" \t\r\n+()"):
                continue
            raw_value = stmt.text[value_at:value_at + len(value_code)]
            break
        if raw_value is None:
            continue
        if re.search(r"process\.env|getenv\(|os\.environ", raw_value):
            continue
        literals = _JS_STRING_RE.findall(raw_value)
        if not literals:
            continue
        if any(lit.startswith("`") and "${" in lit for lit in literals):
            continue  # an interpolated value is not purely hardcoded
        joined = "".join(lit[1:-1] for lit in literals)
        if len(joined) < 8:
            continue
        if any(p in joined.lower() for p in _SECRET_PLACEHOLDERS):
            continue
        multi_line = stmt.end_line > stmt.start_line
        has_template = any(lit.startswith("`") for lit in literals)
        if not multi_line and not has_template:
            continue  # a single-line plain string belongs to VIB-09
        if _SECRET_VALUE_RE.search(lines[stmt.start_line - 1]):
            continue  # VIB-09 already fires on the first line
        if any(ignored(lines[n - 1], "VIB-12") for n in range(stmt.first_line, stmt.end_line + 1)):
            continue
        findings.append((stmt.start_line, "hardcoded secret assigned across lines — move it to a server-side environment variable", redact_evidence(lines[stmt.start_line - 1].strip())))
    return findings


def check_vib12(path, text):
    """Hardcoded secret assigned across lines (Python AST, JS/TS statements).

    The VIB-09 line regex cannot see a secret whose value no single
    line holds whole — a parenthesised implicit concatenation split
    over lines, or a value built by + from short fragments — so this
    check parses the file and reads the whole value. It fires only
    where VIB-09 does not already fire on the assignment's first line,
    so one secret is never reported twice. Dict values with a
    sensitive key are covered the same way. A value read from the
    environment, or a placeholder, is not flagged.

    JavaScript and TypeScript files get the same check on joined
    statements (js_statements.py): a secret built by concatenation
    over several lines, a secret in a template literal — which VIB-09
    cannot see at all — or a secret in an object literal value. The
    joiner is not a parser: a secret built through an alias, a
    helper, or .join is not followed, and a template literal nested
    inside another template's ${...} ends the match early.
    """
    findings = []
    if is_test_file(path):
        return findings
    if os.path.basename(path) == ".env.example":
        return findings
    if path.endswith((".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs")):
        return _js_secret_findings(path, text)
    if not path.endswith(".py"):
        return findings
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return findings
    lines = source_lines(text)

    def check_value(line_no, value_node):
        if _contains_env_call(value_node):
            return
        # Only the shapes the line regex cannot see: a concatenation,
        # an f-string, or a constant that spans lines. A plain
        # single-line string literal belongs to VIB-09.
        if isinstance(value_node, ast.Constant):
            if (value_node.end_lineno or line_no) <= line_no:
                return
        secret = _static_secret_text(value_node)
        if secret is None or len(secret) < 8:
            return
        low = secret.lower()
        if any(p in low for p in _SECRET_PLACEHOLDERS):
            return
        if _SECRET_VALUE_RE.search(lines[line_no - 1]):
            return
        if ignored(lines[line_no - 1], "VIB-12"):
            return
        findings.append((line_no, "hardcoded secret assigned across lines — move it to a server-side environment variable", redact_evidence(lines[line_no - 1].strip())))

    for node in ast.walk(tree):
        if isinstance(node, ast.Assign):
            for target in node.targets:
                if isinstance(target, ast.Name) and _SENSITIVE_NAME_RE.search(target.id):
                    check_value(node.lineno, node.value)
        elif isinstance(node, ast.AnnAssign):
            if (
                node.value is not None
                and isinstance(node.target, ast.Name)
                and _SENSITIVE_NAME_RE.search(node.target.id)
            ):
                check_value(node.lineno, node.value)
        elif isinstance(node, ast.Dict):
            for key, value in zip(node.keys, node.values):
                if (
                    isinstance(key, ast.Constant)
                    and isinstance(key.value, str)
                    and _SENSITIVE_NAME_RE.search(key.value)
                ):
                    check_value(key.lineno, value)
    return findings


CODE_CHECKS = {
    "VIB-01": check_vib01,
    "VIB-02": check_vib02,
    "VIB-03": check_vib03,
    "VIB-04": check_vib04,
    "VIB-05": check_vib05,
    "VIB-06": check_vib06,
    "VIB-07": check_vib07,
    "VIB-09": check_vib09,
    "VIB-10": check_vib10,
    "VIB-12": check_vib12,
}


def artifact_checks(root, traversal_errors):
    """VIB-07 (map files, inline maps) and VIB-08 (.git in served dirs)."""
    findings = {"VIB-07": [], "VIB-08": []}
    map_count = 0
    for dirpath, dirnames, filenames in _walk(root, traversal_errors):
        parts = set(os.path.relpath(dirpath, root).split(os.sep))
        if ".git" in dirnames and parts & OUTPUT_DIRS:
            findings["VIB-08"].append((0, ".git folder inside a web-served directory — block .git in the web server config", redact_evidence(dirpath)))
        if parts & OUTPUT_DIRS:
            for name in filenames:
                fpath = os.path.join(dirpath, name)
                if name.endswith(".map"):
                    map_count += 1
                    if len(findings["VIB-07"]) < 5:
                        findings["VIB-07"].append((0, "source map shipped in build output — do not ship source maps to production", redact_evidence(fpath)))
                elif name.endswith((".js", ".css")):
                    text = read_text(fpath)
                    if text and "sourceMappingURL=data:" in text:
                        findings["VIB-07"].append((0, "inline source map shipped in build output — do not ship source maps to production", redact_evidence(fpath)))
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS or d in OUTPUT_DIRS or d == ".git"]
    if map_count > 5:
        findings["VIB-07"].append((0, f"...and {map_count - 5} more .map files", ""))
    return findings


# Extensions checked for readability under build output dirs. Built
# code is not source, so the pattern checks skip it — but a file the
# scan cannot read is still a coverage gap.
BUILD_EXTS = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".css", ".map"}


def count_unreadable_build_artifacts(root, traversal_errors):
    """Count built files that cannot be read; return (count, [rel paths]).

    Build output (dist, build, out, .next, public, www, html) is
    skipped by the pattern checks, but a file the scan cannot read is
    still a gap: the scan cannot vouch for it. Only readability is
    tested here — no pattern check runs on built code. Vendored dirs
    (node_modules, .git, virtualenvs) are never descended into.
    """
    count = 0
    paths = []
    prune = SKIP_DIRS - OUTPUT_DIRS
    for dirpath, dirnames, filenames in _walk(root, traversal_errors):
        dirnames[:] = [d for d in dirnames if d not in prune]
        parts = set(os.path.relpath(dirpath, root).split(os.sep))
        if not (parts & OUTPUT_DIRS):
            continue
        for name in filenames:
            _, ext = os.path.splitext(name)
            if ext.lower() in BUILD_EXTS:
                path = os.path.join(dirpath, name)
                if not _readable(path):
                    count += 1
                    paths.append(_report_path(path, root))
    return count, paths


def load_waivers(path):
    """Load a waiver file. Returns a list of waiver dicts.

    Format: {"waivers": [{"id", "file", "reason", "owner", "expires"}]}.
    A waiver without a parseable expiry date is invalid and skipped with
    a warning on stderr — an exception with no expiry is not an exception.
    A waiver whose file is missing, not a string or empty is skipped the
    same way; backslashes in file become /.
    """
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        print(f"cannot read waivers file {path}: {exc}", file=sys.stderr)
        raise SystemExit(2)
    entries = data.get("waivers", []) if isinstance(data, dict) else None
    if not isinstance(entries, list):
        print(
            f"cannot read waivers file {path}: expected an object with a waivers list",
            file=sys.stderr,
        )
        raise SystemExit(2)
    waivers = []
    for w in entries:
        if not isinstance(w, dict):
            print(f"warning: skipping waiver that is not an object: {w}", file=sys.stderr)
            continue
        try:
            expires_date = date.fromisoformat(w["expires"])
        except (KeyError, ValueError, TypeError):
            print(
                f"warning: skipping waiver without a valid expiry date: {w}",
                file=sys.stderr,
            )
            continue
        wfile = w.get("file")
        if "id" not in w or not isinstance(wfile, str) or not wfile:
            print(f"warning: skipping waiver without id and file: {w}", file=sys.stderr)
            continue
        waivers.append(
            {**w, "file": wfile.replace("\\", "/"), "expires_date": expires_date}
        )
    return waivers


def apply_waivers(found, waivers):
    """Split findings into active, waived and expired-waiver notes.

    A finding is waived when a waiver's id matches and its file equals
    the finding's file path (relative to the scanned folder, with /), and today is on or before the
    waiver's expiry date. An expired match is reported normally, with a
    note. Returns (active, waived, expired) where active has the same
    shape as found, waived is a list of (cid, rel, line, msg, snippet,
    waiver) and expired is a list of (cid, rel, line, waiver).
    """
    today = date.today()
    active = {cid: [] for cid in found}
    waived = []
    expired = []
    for cid, items in found.items():
        for rel, line_no, msg, snippet in items:
            match = None
            for w in waivers:
                if w["id"] == cid and w["file"] == rel:
                    match = w
                    break
            if match is None:
                active[cid].append((rel, line_no, msg, snippet))
            elif today <= match["expires_date"]:
                waived.append((cid, rel, line_no, msg, snippet, match))
            else:
                expired.append((cid, rel, line_no, match))
                active[cid].append((rel, line_no, msg, snippet))
    return active, waived, expired


def incomplete_scan_line(name, paths, scanned):
    """The one stderr line for a scan that read some files but not all.

    House rule: fail closed. A scan that could not read part of its
    input gives no verdict, so the run exits 2 with this line, with or
    without --strict. The report over the files that were read is still
    printed on stdout, so a real finding is not hidden.
    """
    shown = ", ".join(paths[:5]) + (" ..." if len(paths) > 5 else "")
    return (f"{name}: incomplete scan, no verdict: {len(paths)} path(s) could not be read: {shown}; "
            f"the report covers only the {scanned} file(s) that were read; fix or remove each path "
            "(a file must be readable UTF-8 text, a link must point inside the scanned folder), then run again")


def main(argv=None):
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(encoding="utf-8", errors="backslashreplace")
            except (OSError, ValueError):
                pass
    parser = argparse.ArgumentParser(
        description="Audit a codebase against the greppable checks in the vibecode-security skill."
    )
    parser.add_argument("path", nargs="?", default=".", help="directory to audit (default: current directory)")
    parser.add_argument("--strict", action="store_true", help="warnings also fail the run")
    parser.add_argument("--json", action="store_true", help="print findings as JSON instead of text")
    parser.add_argument("--no-evidence", action="store_true", help="omit evidence excerpts from text and JSON output (findings still fire)")
    parser.add_argument("--waivers", metavar="FILE", default=None, help="JSON waiver file (see scripts/waivers.example.json)")
    args = parser.parse_args(argv)

    root = os.path.abspath(args.path)
    if not os.path.isdir(root):
        print(f"not a directory: {root}", file=sys.stderr)
        return 2

    found = {cid: [] for cid in CHECKS}
    scanned = 0
    # Unreadable paths are a SET: one path can be both an unreadable
    # file and a traversal problem (a dangling symlink), and it must
    # count once, not twice.
    unreadable_paths = set()
    traversal_errors = {}
    for path in walk_source(root, traversal_errors):
        text = read_text(path)
        if text is None:
            unreadable_paths.add(_report_path(path, root))
            continue
        scanned += 1
        rel = _report_path(path, root)
        for cid, fn in CODE_CHECKS.items():
            for line_no, msg, snippet in fn(rel, text):
                found[cid].append((rel, line_no, msg, redact_evidence(snippet)))

    artifacts = artifact_checks(root, traversal_errors)
    _, built_paths = count_unreadable_build_artifacts(root, traversal_errors)
    unreadable_paths.update(built_paths)
    unreadable_paths.update(traversal_errors)
    unreadable = len(unreadable_paths)
    if scanned == 0 and not any(artifacts.values()):
        # Nothing was read, so no check ran: that is not a pass.
        gap = (f"; {unreadable} path(s) could not be read: " + ", ".join(sorted(unreadable_paths)[:5])
               + (" ..." if unreadable > 5 else "")) if unreadable else ""
        print(f"audit-vibecode: nothing was checked: no readable source file "
              f"({', '.join(sorted(CODE_EXTS))} or .env) in {root}{gap}", file=sys.stderr)
        return 2
    for cid, items in artifacts.items():
        for line_no, msg, snippet in items:
            found[cid].append((snippet if snippet else root, line_no, msg, ""))

    waivers = load_waivers(args.waivers) if args.waivers else []
    found, waived, expired = apply_waivers(found, waivers)
    expired_keys = {(cid, rel, line_no): w for cid, rel, line_no, w in expired}

    failed = sum(len(found[cid]) for cid, (sev, _) in CHECKS.items() if sev == "FAIL")
    warned = sum(len(found[cid]) for cid, (sev, _) in CHECKS.items() if sev == "WARN")

    if args.json:
        findings = []
        for cid in sorted(CHECKS):
            for rel, line_no, msg, snippet in found[cid]:
                message, _, remediation = msg.partition(" — ")
                entry = {
                    "id": cid,
                    "severity": CHECKS[cid][0],
                    "file": rel,
                    "line": line_no,
                    "message": message,
                    "evidence": "" if args.no_evidence else redact_evidence(snippet),
                    "remediation": remediation,
                }
                w = expired_keys.get((cid, rel, line_no))
                if w is not None:
                    entry["waiver"] = {
                        "status": "expired",
                        "expires": w["expires"],
                        "owner": w.get("owner", ""),
                        "reason": w.get("reason", ""),
                    }
                findings.append(entry)
        for cid, rel, line_no, msg, snippet, w in waived:
            message, _, remediation = msg.partition(" — ")
            findings.append({
                "id": cid,
                "severity": "WAIVED",
                "file": rel,
                "line": line_no,
                "message": message,
                "evidence": "" if args.no_evidence else redact_evidence(snippet),
                "remediation": remediation,
                "waiver": {
                    "status": "waived",
                    "expires": w["expires"],
                    "owner": w.get("owner", ""),
                    "reason": w.get("reason", ""),
                },
            })
        out = {
            "root": root,
            "scanned_files": scanned,
            "unreadable_files": unreadable,
            "unreadable_paths": sorted(unreadable_paths),
            "failed": failed,
            "warnings": warned,
            "waived": len(waived),
            "expired_waivers": len(expired),
            "findings": findings,
        }
        print(json.dumps(out, indent=2))
        if unreadable:
            print(incomplete_scan_line("audit-vibecode", sorted(unreadable_paths), scanned), file=sys.stderr)
            return 2
        return 1 if failed or (args.strict and warned) else 0

    print(f"vibecode-security audit — {root}\n")
    for cid in sorted(CHECKS):
        severity, title = CHECKS[cid]
        items = found[cid]
        if not items:
            print(f"PASS  {cid}  {title}")
            continue
        for rel, line_no, msg, snippet in items:
            loc = f"{rel}:{line_no}" if line_no else rel
            print(f"{severity}  {cid}  {loc}  {msg}")
            if snippet and not args.no_evidence:
                print(f"        {snippet[:160]}")
            w = expired_keys.get((cid, rel, line_no))
            if w is not None:
                print(f"        waiver expired {w['expires']} (owner: {w.get('owner', '')}) — renew it or fix the finding")

    if waived:
        print("\nWaived findings:")
        for cid, rel, line_no, msg, snippet, w in waived:
            loc = f"{rel}:{line_no}" if line_no else rel
            print(f"WAIVED  {cid}  {loc}  {msg} (waived until {w['expires']}, owner: {w.get('owner', '')})")

    print(f"\nScanned {scanned} files ({unreadable} path(s) could not be read).")
    summary = f"{failed} failed, {warned} warnings"
    if waived:
        summary += f", {len(waived)} waived"
    print(summary + ".")
    if unreadable:
        print("INCOMPLETE — some files could not be read; a clean result does not cover them.")
        shown = sorted(unreadable_paths)[:5]
        print("Unreadable: " + ", ".join(shown) + (" ..." if len(unreadable_paths) > 5 else ""))
        print(f"WITHHELD — no verdict: {unreadable} path(s) could not be read, so coverage is incomplete and this run exits 2. Fix or remove each path, then run again.")
    print("Not checked here (needs a human): IDOR console test, prompt injection,")
    print("price-from-browser, SSRF allowlist, rate limits — see vibecode-security/SKILL.md.")
    if unreadable:
        print(incomplete_scan_line("audit-vibecode", sorted(unreadable_paths), scanned), file=sys.stderr)
        return 2
    if failed or (args.strict and warned):
        return 1
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as _exc:
        sys.stderr.write(f"internal error: {type(_exc).__name__}: {_exc}\n")
        raise SystemExit(3)
