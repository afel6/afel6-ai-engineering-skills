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
could not read. Two kinds of folder are left out without counting as a
gap: a link named like a vendored folder the scan never enters
(node_modules, .venv, venv, __pycache__, .tox, .pytest_cache,
coverage), and a Python virtualenv under any other name, known by a
pyvenv.cfg file beside a bin or Scripts folder (env/, myenv/). A
skipped virtualenv is named in the report ("Skipped 1 virtualenv
folder(s): env") and in the JSON field skipped_virtualenvs, so the
skip is never silent. Standard library only.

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
    VIB-01  FAIL  auth token stored in localStorage / sessionStorage:
                  the key is a string that holds a token word, or a
                  name that holds token, jwt, secret or password
                  (TOKEN_KEY, authTokenKey)
    VIB-02  FAIL  server secret exposed with a public build prefix:
                  NEXT_PUBLIC_, VITE_, EXPO_PUBLIC_, REACT_APP_,
                  NUXT_PUBLIC_ or GATSBY_
    VIB-03  FAIL  SQL built from strings ($queryRawUnsafe, Prisma.raw,
                  string concatenation, f-string SQL passed to
                  execute, executemany, executescript, SQLAlchemy
                  text, Django raw or RawSQL, pandas read_sql or
                  read_sql_query)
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
                  computed property can still evade it. A template
                  that holds program text with a whole static query
                  in a quoted string of that program
                  (`db.exec("insert into t values (1)")`) is not
                  flagged: no value is put into that query. When the
                  script is copied on its own without
                  js_statements.py, the script exits 2 with a
                  message that the helper is missing.
    VIB-04  FAIL  Math.random / random.* used to make a token or secret
    VIB-05  WARN  JWT accepted with alg none, or decoded with the
                  signature check off (PyJWT verify_signature False,
                  or the verify keyword of jwt.decode set to False)
                  (heuristic — confirm it is real verification
                  config, not a test or comment)
    VIB-06  WARN  CREATE VIEW without security_invoker (needs an RLS review;
                  not every view needs it)
    VIB-07  FAIL  source maps shipped in a build output directory
                  (any .map file, or an inline sourceMappingURL), or
                  switched on in the build config (Next's
                  productionBrowserSourceMaps, build.sourcemap true or
                  'inline' in a vite.config file)
    VIB-08  FAIL  .git folder inside a web-served directory
    VIB-09  WARN  hardcoded secret-looking value in source: a quoted
                  value of 8 or more characters after a name that ends
                  in api_key, secret, secret_key, secret_access_key,
                  access_key, password, passwd, pwd, private_key,
                  passphrase or pass (the name may be quoted, as in a
                  dict or a header); a long value with a letter and a
                  digit after a name that ends in token; a credential
                  in a known format wherever it stands (a Stripe live
                  key, an sk- API key, a GitHub or Slack token, an AWS
                  access key id, a literal Bearer token, a JWT unless
                  its payload names the anon role); and a database
                  connection string that holds a password
                  (postgres, mysql, mongodb, redis, amqp, mssql,
                  clickhouse), unless the password is a placeholder
                  or the host is local. Not read: a value from the
                  environment, a placeholder, a test file,
                  .env.example. In a dotenv file (named .env, or
                  .env.<suffix> such as .env.local) only the first
                  shape is read (a quoted value after a secret name),
                  since a gitignored dotenv file is where a secret
                  belongs; the script does not read .gitignore. A
                  secret under a name outside this list, or with no
                  known format, passes: this is a pattern list, not a
                  secret scanner with entropy checks.
    VIB-10  WARN  server bound to 0.0.0.0 (confirm it sits behind an
                  authenticated reverse proxy, or bind 127.0.0.1).
                  Read: a host, bind or listen setting equal to
                  0.0.0.0; --host or --bind followed by 0.0.0.0, in
                  one string or as the next item of an argument
                  list; bind(), listen() or serve() given 0.0.0.0;
                  a (host, port) pair such as ("0.0.0.0", 8000),
                  the form Python's socket and http.server take; and
                  a host key set through the environment
                  (os.environ["OLLAMA_HOST"] = "0.0.0.0"); and an
                  argparse option named for a host, bind or listen
                  address with default="0.0.0.0" on the same line
                  (add_argument("--host", default="0.0.0.0")). A
                  name with "allow" in it is an allowlist, not a
                  bind. Not read: a host built at run time.
    VIB-12  WARN  hardcoded secret assigned across lines, or built by
                  string concatenation, in a Python file — the cases
                  the VIB-09 line regex cannot see (ast module). The
                  same check runs on JavaScript and TypeScript files
                  on joined statements (js_statements.py): a secret
                  built by concatenation over several lines, a secret
                  in a template literal (which VIB-09 cannot see at
                  all), or a secret in an object literal value. A
                  fetch credentials mode (credentials: "same-origin",
                  "include" or "omit") is not a secret.
    VIB-13  FAIL  CORS open to every origin together with
                  credentials: allow_origins holding "*" (or an
                  allow_origin_regex that matches everything) with
                  allow_credentials=True (FastAPI, Starlette);
                  Flask-CORS origins "*" with supports_credentials;
                  django-cors-headers CORS_ALLOW_ALL_ORIGINS with
                  CORS_ALLOW_CREDENTIALS; a JavaScript options object
                  with credentials: true and origin: true, "*" or
                  ["*"]; the two headers written by hand in one file.
                  Not read: origins from a setting or a function, an
                  origin echoed back from the request, a proxy config.
    VIB-14  WARN  React's dangerouslySetInnerHTML fed with a value
                  that is not a constant. Passes: a string with no
                  ${...}, a const of the same file that holds one, a
                  name in capitals with an underscore, a sanitiser
                  call (sanitize, purify, xss, escapeHtml in the
                  name), JSON.stringify(...), a translation looked up
                  by a fixed key. Not read: el.innerHTML = ..., Vue's
                  v-html, whether a sanitiser is configured safely.
    VIB-15  WARN  debug mode switched on in code (Python): debug=True
                  passed to run(), run_simple(), run_app(), FastAPI(),
                  Starlette(), Quart(), Sanic() or Bottle(); DEBUG =
                  True at the top of a settings or config file or in
                  a class named like one; app.debug = True;
                  config["DEBUG"] = True; config.update(DEBUG=True).
                  Not flagged: a value read from the environment or a
                  setting, a file or class named for development or
                  tests. Interactive API docs (FastAPI docs_url) are
                  NOT flagged: FastAPI() serves them by default and a
                  public API serves them on purpose.
    VIB-16  FAIL  password hashed with a fast hash: hashlib.md5,
                  sha1, sha256 and the like (or hashlib.new) called
                  on, or updated with, a value named password,
                  passwd, pwd or passphrase; a weak hasher first in
                  Django's PASSWORD_HASHERS or passlib's CryptContext;
                  in JavaScript createHash(...).update(password),
                  CryptoJS.MD5(password), md5(password),
                  subtle.digest(..., password). Not flagged: a
                  pre-hash inside a bcrypt, scrypt, Argon2 or PBKDF2
                  call, the Pwned Passwords range lookup (pwned or
                  hibp within 8 lines), a name such as password_hash,
                  a hash of anything not named as a password.
    VIB-17  FAIL  session cookie (named session, sid, token, jwt,
                  auth, login or remember; not csrf or xsrf) set
                  without HttpOnly or Secure: Python set_cookie()
                  with httponly or secure missing or False;
                  SESSION_COOKIE_SECURE or SESSION_COOKIE_HTTPONLY set
                  to False; res.cookie(), cookies.set() or
                  setCookie() with no options, or an options object
                  that lacks a flag or sets it false; express-session
                  options with httpOnly or secure false;
                  document.cookie = "session=..."; a Set-Cookie
                  header written as one string, or sent with
                  send_header("Set-Cookie", name) where name holds
                  one string or f-string set in the same function.
                  Not flagged: a flag
                  read from a setting or a variable, options passed
                  as a name or spread, a development or test file.

VIB-13 to VIB-17 skip test files, as VIB-09, VIB-10 and VIB-12 do.
The ids run from 01 to 17 with no check numbered 11.

A WARN check (VIB-05, VIB-06, VIB-09, VIB-10, VIB-12, VIB-14, VIB-15)
does not fail the run: a hardcoded secret alone exits 0. The text
report says so in one line whenever it holds a warning. Run with
--strict before a launch, so that every warning is fixed, waived or
ignored in writing.
"""

import argparse
import ast
import json
import os
import pathlib
import posixpath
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


JS_EXTS = (".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".mts", ".cts")
HTML_EXTS = (".html", ".htm")
CODE_EXTS = set(JS_EXTS) | {".py", ".sql"} | set(HTML_EXTS)
_HTML_SCRIPT_RE = re.compile(r"<script\b([^>]*)>(.*?)</script\s*>", re.IGNORECASE | re.DOTALL)
_HTML_JS_TYPES = ("", "text/javascript", "application/javascript", "module")


def html_inline_scripts(text):
    """The text of an HTML file with everything but inline JavaScript blanked.

    Each character outside the body of a <script> tag that has no src and a
    JavaScript type (or none) becomes a space, and every newline is kept, so
    line numbers stay those of the HTML file. Markup, a <script src=...> tag
    and a JSON or template script block are not read.
    """
    out = [ch if ch == "\n" else " " for ch in text]
    for m in _HTML_SCRIPT_RE.finditer(text):
        attrs = m.group(1)
        if re.search(r"\bsrc\s*=", attrs, re.IGNORECASE):
            continue
        kind = re.search(r"\btype\s*=\s*['\"]?([^'\"\s>]*)", attrs, re.IGNORECASE)
        if (kind.group(1).lower() if kind else "") not in _HTML_JS_TYPES:
            continue
        out[m.start(2):m.end(2)] = text[m.start(2):m.end(2)]
    return "".join(out)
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
    "VIB-02": ("FAIL", "server secret with a public build prefix (NEXT_PUBLIC_, VITE_ and the like)"),
    "VIB-03": ("FAIL", "SQL built from strings"),
    "VIB-04": ("FAIL", "Math.random / random.* used for a token"),
    "VIB-05": ("WARN", "JWT accepted with alg none or the signature check off (heuristic)"),
    "VIB-06": ("WARN", "CREATE VIEW without security_invoker"),
    "VIB-07": ("FAIL", "source maps shipped in build output"),
    "VIB-08": ("FAIL", ".git folder inside a web-served directory"),
    "VIB-09": ("WARN", "hardcoded secret-looking value"),
    "VIB-10": ("WARN", "server bound to 0.0.0.0"),
    "VIB-12": ("WARN", "hardcoded secret assigned across lines (Python AST)"),
    "VIB-13": ("FAIL", "CORS open to every origin together with credentials"),
    "VIB-14": ("WARN", "dangerouslySetInnerHTML fed with a value that is not a constant"),
    "VIB-15": ("WARN", "debug mode switched on in code"),
    "VIB-16": ("FAIL", "password hashed with a fast hash (MD5, SHA-1, bare SHA-2)"),
    "VIB-17": ("FAIL", "session cookie set without HttpOnly or Secure"),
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
    # The password of a URL: scheme://user:password@host.
    text = re.sub(r"(\b[A-Za-z][A-Za-z0-9+.\-]*://[^:/\s'\"@]*:)[^@\s'\"/]{3,}(@)", r"\1[REDACTED]\2", text)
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
    """True for a dotenv file name: exactly .env, or .env.<suffix>.

    One appended dot turns both cases into a single .env. prefix test.
    """
    return (name + ".").startswith(".env.")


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


# Vendored folders no walk of this script ever enters. A link under one of these names is dropped like the
# folder itself, so a node_modules that is a link into a package store is not a coverage gap.
NEVER_ENTERED_DIRS = SKIP_DIRS - OUTPUT_DIRS - {".git"}


def _is_virtualenv(path):
    """True for a Python virtualenv under any name: a real pyvenv.cfg file beside a real bin or Scripts folder.

    python -m venv env and virtualenv write exactly that. Both marks are needed, and neither may be a link, so
    a folder with only a pyvenv.cfg, or only a bin, is still scanned.
    """
    marker = os.path.join(path, "pyvenv.cfg")
    if os.path.islink(marker) or not os.path.isfile(marker):
        return False
    return any(os.path.isdir(os.path.join(path, name)) and not os.path.islink(os.path.join(path, name))
               for name in ("bin", "Scripts"))


def _walk(root, traversal_errors, skipped_venvs=None):
    """os.walk that records the paths it could not traverse — and
    removes them from the walk's own inputs before yielding.

    Two kinds of folder are left out without counting as a gap. A link
    named like a vendored folder the scan never enters (node_modules,
    .venv, venv and the rest of NEVER_ENTERED_DIRS) is dropped like
    the folder itself. A virtualenv under any other name (env/, a
    folder with pyvenv.cfg beside bin or Scripts) is not source: it is
    left out with its links, and its path is added to skipped_venvs so
    the run names it.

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
        for entry in list(dirnames):
            full = os.path.join(dirpath, entry)
            if os.path.islink(full):
                if entry in NEVER_ENTERED_DIRS:
                    dirnames.remove(entry)
            elif entry not in SKIP_DIRS and _is_virtualenv(full):
                dirnames.remove(entry)
                if skipped_venvs is not None:
                    skipped_venvs.add(_report_path(full, root))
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


def walk_source(root, traversal_errors, skipped_venvs=None):
    """Yield code files, skipping vendored dirs.

    Paths the walk could not traverse are recorded in traversal_errors
    instead of silently skipped — a directory the walk never entered
    is a coverage gap, not an empty directory.
    """
    for dirpath, dirnames, filenames in _walk(root, traversal_errors, skipped_venvs):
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


_CREDENTIAL_WORDS = frozenset(("token", "jwt", "secret", "password", "passwd"))


def _name_words(name):
    """The lower-cased words of an identifier: AUTH_TOKEN_KEY, authTokenKey and jwtKey split at _ and at case."""
    return {word.lower() for word in re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", name)}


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
    # The key is often a constant: localStorage.setItem(TOKEN_KEY, t). Only the words that name a credential
    # count in a name, so THEME_KEY, SESSION_STATE_KEY and lastAccessedKey pass.
    named = re.compile(r"(?:localStorage|sessionStorage)\s*\.\s*(?:getItem|setItem)\s*\(\s*([A-Za-z_$][\w$.]*)\s*[,)]")

    def named_key(line):
        return any(_CREDENTIAL_WORDS & _name_words(m.group(1).rsplit(".", 1)[-1]) for m in named.finditer(line))

    for i, line in enumerate(source_lines(text), 1):
        if ignored(line, "VIB-01"):
            continue
        if pattern.search(line) or prop.search(line) or named_key(line):
            findings.append((i, "token kept in browser storage — move it to a server-set HttpOnly cookie (skill: Auth)", redact_evidence(line.strip())))
    return findings


def check_vib02(path, text):
    """Server secret exposed to the frontend build."""
    findings = []
    pattern = re.compile(
        r"\b(NEXT_PUBLIC|VITE|EXPO_PUBLIC|REACT_APP|NUXT_PUBLIC|GATSBY)_"
        r"([A-Z0-9_]*?(KEY|SECRET|TOKEN|PASSWORD|PASSWD|PRIVATE))\b"
    )
    for i, line in enumerate(source_lines(text), 1):
        if ignored(line, "VIB-02"):
            continue
        for m in pattern.finditer(line):
            suffix = m.group(2)
            if suffix in PUBLIC_KEY_NAMES or suffix.endswith("PUBLIC_KEY"):
                continue
            findings.append((i, f"secret with a {m.group(1)}_ prefix is baked into the frontend build — keep it server-side", redact_evidence(line.strip())))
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


# Calls whose first argument is SQL text: the DB-API cursor methods, SQLAlchemy's text(), Django's raw() and
# RawSQL(), and pandas read_sql() / read_sql_query().
_PY_SQL_CARRIERS = frozenset((
    "execute", "executemany", "executescript", "text", "raw", "RawSQL", "read_sql", "read_sql_query",
))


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
            if name in _PY_SQL_CARRIERS and node.args:
                check_expr(
                    node.args[0],
                    f"SQL built from strings passed to {name}() — use parameterised queries",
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


_QUOTED_SEGMENT_RE = re.compile(r"""(["'])(?:(?!\1)[^\\\n]|\\.)*\1""")


def _blank_static_quoted_sql(body):
    """A template literal's text with each quoted string that holds a whole static query blanked.

    A template that holds program text (a code generator, a test that builds a script) can hold a query in a
    quoted string of that program: `db.exec("insert into t values (1)")`. No value of the template is put into
    that query, so it is not SQL built from strings. Only a quoted segment on one line, with no interpolated
    value inside it, is blanked; a query outside quotes, or with a ${...} between its quotes, is read as before.
    """
    def blank(match):
        segment = match.group(0)
        if "__X__" in segment or not _SQL_KEYWORD_RE.search(segment):
            return segment
        return segment[0] + " " * (len(segment) - 2) + segment[-1]

    return _QUOTED_SEGMENT_RE.sub(blank, body)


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
        if text[start] == "`":
            body = _blank_static_quoted_sql(body)
            if "__X__" in body and _looks_like_sql(body):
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
    if path.endswith(JS_EXTS):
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
        if re.search(r"random\.(random|choices?|randint|randrange|sample|getrandbits|randbytes)\s*\(", line) and re.search(TOKEN_WORDS, low):
            findings.append((i, "random.* is predictable — use the secrets module for tokens", redact_evidence(line.strip())))
    return findings


def check_vib05(path, text):
    """JWT accepted with alg none — a heuristic, not proof."""
    findings = []
    patterns = [
        re.compile(r"alg\w*\s*[:=]\s*['\"]none['\"]", re.IGNORECASE),
        re.compile(r"algorithms\s*[:=]\s*\[[^\]]*['\"]none['\"]", re.IGNORECASE),
    ]
    # PyJWT with the signature check switched off accepts any token, like alg none.
    unverified = [
        re.compile(r"verify_signature['\"]?\s*[:=]\s*False\b"),
        re.compile(r"\bjwt\.decode\s*\([^)]*\bverify\s*=\s*False\b"),
    ]
    for i, line in enumerate(source_lines(text), 1):
        if ignored(line, "VIB-05"):
            continue
        if any(p.search(line) for p in patterns):
            findings.append((i, "JWT accepted with alg none — confirm this is real verification config, not a test or comment, then pin the expected algorithm server-side", redact_evidence(line.strip())))
        elif any(p.search(line) for p in unverified):
            findings.append((i, "JWT decoded with the signature check off — confirm the token is verified elsewhere before it is trusted, or verify it here with a pinned algorithm", redact_evidence(line.strip())))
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
    if _VITE_CONFIG_RE.fullmatch(os.path.basename(path)):
        for i, line in enumerate(source_lines(text), 1):
            if ignored(line, "VIB-07"):
                continue
            if _VITE_SOURCEMAP_RE.search(line):
                findings.append((i, "build.sourcemap is on in the Vite config — do not ship source maps to production", redact_evidence(line.strip())))
    return findings


_VITE_CONFIG_RE = re.compile(r"vite\.config\.(?:js|ts|mjs|cjs|mts|cts)")
_VITE_SOURCEMAP_RE = re.compile(r"\bsourcemap\s*:\s*(?:true\b|['\"]inline['\"])")


_SECRET_VALUE_RE = re.compile(
    r"(api[_-]?key|secret|password|passwd|pwd|private[_-]?key)\s*[:=]\s*['\"][A-Za-z0-9_\-./+=]{8,}['\"]",
    re.IGNORECASE,
)
_SECRET_PLACEHOLDERS = ("your-", "xxx", "change-me", "example", "placeholder", "***", "todo")
_SECRET_ENV_MARKERS = ("process.env", "os.environ", "os.getenv", "getenv(", "environ[")

# The shapes the pattern above does not read (each returns the span of the value, so the value can be masked).
# A name with a quoted value: the name may be quoted itself ('PASSWORD': '...'), may end in a key word
# (AWS_SECRET_ACCESS_KEY, SECRET_KEY), or be nodemailer's pass; the value may hold punctuation. A value that
# starts with $ is an interpolation, not a literal.
_SECRET_NAMED_RE = re.compile(
    r"(?:api[_-]?key|secret(?:[_-]?access)?[_-]?key|secret|password|passwd|pwd|private[_-]?key|access[_-]?key"
    r"|passphrase|\bpass)['\"]?\s*[:=]\s*(['\"])(?!\$)([A-Za-z0-9_\-./+=!@#%^&*?~$]{8,})\1",
    re.IGNORECASE,
)
# A name that ends in token, with a long value that holds a letter and a digit.
_SECRET_TOKEN_NAME_RE = re.compile(r"token['\"]?\s*[:=]\s*(['\"])([A-Za-z0-9_\-./+=]{16,})\1", re.IGNORECASE)
# Credentials that carry their own format, wherever they stand on the line.
_SECRET_FORMAT_RES = (
    re.compile(r"\b[sr]k_live_[A-Za-z0-9]{16,}"),                      # Stripe live secret / restricted key
    re.compile(r"\bsk-(?:(?:proj|ant|or|svcacct)-[A-Za-z0-9_\-]{20,}|[A-Za-z0-9]{20,})"),  # OpenAI-style keys
    re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}"),                       # GitHub tokens
    re.compile(r"\bgithub_pat_[A-Za-z0-9_]{30,}"),
    re.compile(r"\bxox[baprs]-[A-Za-z0-9\-]{20,}"),                    # Slack tokens
    re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"),                      # AWS access key id
    re.compile(r"\bBearer\s+([A-Za-z0-9_\-.=]{20,})"),                 # a literal bearer token
)
_SECRET_JWT_RE = re.compile(r"\beyJ[A-Za-z0-9_\-]{10,}\.(eyJ[A-Za-z0-9_\-]{10,})\.[A-Za-z0-9_\-]{10,}")
# A connection string that holds a password: scheme://user:password@host.
_SECRET_URL_RE = re.compile(
    r"\b(?:postgres(?:ql)?|mysql|mariadb|mongodb|rediss?|amqps?|mssql|sqlserver|clickhouse)(?:\+\w+)?://"
    r"([^:/\s'\"@]*):([^@\s'\"/]{3,})@([^\s'\"/:?]+)",
    re.IGNORECASE,
)
_URL_PLACEHOLDER_PASSWORDS = frozenset((
    "password", "pass", "passwd", "pwd", "secret", "changeme", "postgres", "root", "admin", "user", "username",
    "test", "dev", "guest", "mysql", "redis", "mongo", "example",
))
_LOCAL_HOSTS = frozenset(("localhost", "127.0.0.1", "[::1]", "0.0.0.0", "host", "hostname"))


def _is_public_jwt(payload):
    """True when a JWT's payload names the anon role: a Supabase anon key is public by design."""
    import base64
    import binascii
    try:
        data = json.loads(base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4)))
    except (ValueError, binascii.Error):
        return False
    return isinstance(data, dict) and data.get("role") == "anon"


def _secret_spans(line):
    """Spans of the hardcoded secret values on a line that _SECRET_VALUE_RE does not read (the shapes above)."""
    spans = []
    low = line.lower()
    env_read = any(p in low for p in _SECRET_ENV_MARKERS)

    def placeholder(value):
        return any(p in value.lower() for p in _SECRET_PLACEHOLDERS)

    if not env_read:
        for m in _SECRET_NAMED_RE.finditer(line):
            if not placeholder(m.group(2)):
                spans.append(m.span(2))
        for m in _SECRET_TOKEN_NAME_RE.finditer(line):
            value = m.group(2)
            if not placeholder(value) and re.search(r"\d", value) and re.search(r"[A-Za-z]", value) and (
                    not value.startswith(("/", ".", "http"))):
                spans.append(m.span(2))
    for pattern in _SECRET_FORMAT_RES:
        for m in pattern.finditer(line):
            group = pattern.groups
            if not placeholder(m.group(group)) and re.search(r"\d", m.group(group)):
                spans.append(m.span(group))
    for m in _SECRET_JWT_RE.finditer(line):
        if not _is_public_jwt(m.group(1)):
            spans.append(m.span())
    for m in _SECRET_URL_RE.finditer(line):
        user, password, host = m.group(1), m.group(2), m.group(3).lower()
        if (password.lower() in _URL_PLACEHOLDER_PASSWORDS or password == user or placeholder(password)
                or password[:1] in "${<%[" or host in _LOCAL_HOSTS or host.startswith(("$", "{", "<", "%"))):
            continue
        spans.append(m.span(2))
    return spans


def _mask_spans(line, spans):
    """The line with each span replaced by [REDACTED]."""
    for start, end in sorted(set(spans), reverse=True):
        line = line[:start] + "[REDACTED]" + line[end:]
    return line


def check_vib09(path, text):
    """Hardcoded secret-looking value in source."""
    findings = []
    if is_test_file(path):
        return findings
    if os.path.basename(path) == ".env.example":
        return findings
    # A dotenv file (.env, .env.local, ...) is where a secret belongs, so only the first pattern reads it (a quoted
    # value after a secret name), as before; the wider shapes are for source files.
    env_file = is_env_file(os.path.basename(path))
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
        elif not env_file:
            spans = _secret_spans(line)
            if spans:
                findings.append((i, "hardcoded secret-looking value — move it to a server-side environment variable", redact_evidence(_mask_spans(line, spans).strip())))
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
    # --host or --bind, then 0.0.0.0 after "=", a space, or as the next
    # quoted item of an argument list: ["--bind", "0.0.0.0"].
    cli_host = re.compile(r"--(?:host|bind)(?:[= ]|['\"]\s*,\s*['\"])0\.0\.0\.0\b")
    # A (host, port) pair: ("0.0.0.0", 8000) or ("0.0.0.0", PORT). The
    # second item must be a number or a name, so a pair of two texts
    # is not read as an address. The parenthesis must open a pair of
    # its own: one that follows a name, as in table.get("0.0.0.0", x),
    # opens a call's arguments and is not read here.
    address_pair = re.compile(
        r"(?<![\w.\])])\(\s*['\"]0\.0\.0\.0['\"]\s*,\s*(?:\d+|[A-Za-z_][A-Za-z0-9_.]*)\s*\)"
    )
    assigned_name = re.compile(r"^\s*([A-Za-z_][A-Za-z0-9_.]*)\s*(?::[^=]*)?=(?!=)")
    # A key set through the environment: os.environ["OLLAMA_HOST"] = "0.0.0.0",
    # os.environ.setdefault("HOST", "0.0.0.0"), process.env["BIND_ADDRESS"] = "0.0.0.0".
    env_key = re.compile(
        r"\benv(?:iron)?\s*(?:\[\s*['\"]([A-Za-z_][A-Za-z0-9_]*)['\"]\s*\]\s*=(?!=)"
        r"|\.\s*setdefault\s*\(\s*['\"]([A-Za-z_][A-Za-z0-9_]*)['\"]\s*,)\s*['\"]0\.0\.0\.0['\"]"
    )
    call_bind = re.compile(r"\b(bind|listen|serve)\s*\([^)]*['\"]0\.0\.0\.0['\"]")
    # An argparse option whose name holds host, bind or listen, with
    # default="0.0.0.0": ap.add_argument("--host", default="0.0.0.0").
    argparse_default = re.compile(
        r"\badd_argument\s*\((?P<names>(?:\s*['\"]-[\w-]*['\"]\s*,)+)[^)]*?\bdefault\s*=\s*['\"]0\.0\.0\.0['\"]"
    )
    for i, line in enumerate(source_lines(text), 1):
        if ignored(line, "VIB-10"):
            continue
        hit = False
        for m in list(key_value.finditer(line)) + list(env_key.finditer(line)):
            key = (m.group(1) or m.group(2)).lower()
            if "allow" in key:
                continue
            if "host" in key or "bind" in key or "listen" in key:
                hit = True
                break
        if not hit and (cli_host.search(line) or call_bind.search(line)):
            hit = True
        if not hit:
            m = argparse_default.search(line)
            names = m.group("names").lower() if m else ""
            if m and "allow" not in names and any(w in names for w in ("host", "bind", "listen")):
                hit = True
        if not hit and address_pair.search(line):
            target = assigned_name.match(line)
            if not (target and "allow" in target.group(1).lower()):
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


_FETCH_CREDENTIALS_MODES = ("same-origin", "include", "omit")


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
            (m.end(), m.group(1)) for m in _JS_ASSIGN_RE.finditer(code)
            if _SENSITIVE_NAME_RE.search(m.group(1))
        ]
        spans = js_string_spans(stmt.text)
        candidates += [
            (m.end(), m.group(1)) for m in _JS_KEY_RE.finditer(stmt.text)
            if not any(s <= m.start() < e for s, e in spans)
            and _SENSITIVE_NAME_RE.search(m.group(1))
        ]
        raw_value = None
        for value_at, key_name in candidates:
            code_value = code[value_at:]
            value_code = code_value[:_js_value_end(code_value)]
            # A hardcoded secret is a string expression: string literals,
            # optionally joined by + and wrapped in parentheses. An
            # object, array, call, ternary or lookup that merely contains
            # strings (a schema, a field list, an allowlist) is not one.
            if re.sub(r"\bas\s+(?:const|string)\b", "", value_code).strip(" \t\r\n+()"):
                continue
            raw_value = stmt.text[value_at:value_at + len(value_code)]
            # fetch(url, { credentials: "same-origin" }): a credentials
            # mode is one of three fixed words, not a secret.
            if (key_name.strip("'\"`").lower() == "credentials"
                    and "".join(lit[1:-1] for lit in _JS_STRING_RE.findall(raw_value)) in _FETCH_CREDENTIALS_MODES):
                raw_value = None
                continue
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
        if _SECRET_VALUE_RE.search(lines[stmt.start_line - 1]) or _secret_spans(lines[stmt.start_line - 1]):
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
    if path.endswith(JS_EXTS):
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
        if _SECRET_VALUE_RE.search(lines[line_no - 1]) or _secret_spans(lines[line_no - 1]):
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


# ---------------------------------------------------------------------------
# VIB-13 to VIB-17: five faults a real FastAPI + React job planted and no
# check looked for. Each rule reads only the plain, literal shape of the
# fault; anything it cannot tell from the text (a setting, a variable, a
# helper) passes, and the reference file lists what is not read.
# ---------------------------------------------------------------------------

# A file or folder named for development or tests: settings/dev.py,
# settings_dev.py, local_settings.py, config/development.py.
_DEV_PATH_WORDS = frozenset(("dev", "development", "local", "test", "tests", "testing"))
_DEV_CLASS_WORDS = frozenset(("dev", "devel", "development", "local", "test", "tests", "testing"))


def _is_dev_class_name(name):
    """True when a class name holds a development or test word (DevelopmentConfig, LocalSettings,
    Dev_Settings), read word by word: DeviceConfig, LocaleSettings and ContestConfig are not."""
    words = re.findall(r"[A-Z]+(?![a-z])|[A-Z]?[a-z]+|\d+", name)
    return any(word.lower() in _DEV_CLASS_WORDS for word in words)


def _is_dev_only_file(rel):
    for part in rel.lower().split("/"):
        stem = part.rsplit(".", 1)[0] if "." in part else part
        if _DEV_PATH_WORDS & set(re.split(r"[._\-]", stem)):
            return True
    return False


def _new_check_skips(path):
    """The new checks leave test files alone, as VIB-09, VIB-10 and VIB-12 do."""
    return is_test_file(path) or os.path.basename(path) == ".env.example"


def _py_tree(path, text):
    if not path.endswith(".py"):
        return None
    try:
        return ast.parse(text)
    except SyntaxError:
        return None


def _py_parents(tree):
    parents = {}
    for node in ast.walk(tree):
        for child in ast.iter_child_nodes(node):
            parents[child] = node
    return parents


def _py_dotted(node):
    """Dotted name of a call target: app.add_middleware -> "app.add_middleware"."""
    parts = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
    return ".".join(reversed(parts))


def _py_is(node, value):
    """True when node is the literal True or False given."""
    return isinstance(node, ast.Constant) and node.value is value


def _py_in_dev_class(node, parents):
    while node in parents:
        node = parents[node]
        if isinstance(node, ast.ClassDef) and _is_dev_class_name(node.name):
            return True
    return False


class _Flagger:
    """Collects findings for one file; an ignore comment on any line of the flagged statement waives it."""

    def __init__(self, text, check_id):
        self.lines = source_lines(text)
        self.check_id = check_id
        self.findings = []

    def flag(self, first, message, last=None):
        last = min(last or first, len(self.lines))
        if any(ignored(self.lines[n - 1], self.check_id) for n in range(first, last + 1)):
            return
        if not any(f[0] == first for f in self.findings):
            self.findings.append((first, message, redact_evidence(self.lines[first - 1].strip())))

    def flag_node(self, node, message):
        self.flag(node.lineno, message, getattr(node, "end_lineno", None))


def _line_of(text, pos):
    return text.count("\n", 0, pos) + 1


def _js_paren_end(code, open_at):
    """Index of the bracket that closes the one at open_at in stripped code, or -1."""
    depth = 0
    for i in range(open_at, len(code)):
        if code[i] in "([{":
            depth += 1
        elif code[i] in ")]}":
            depth -= 1
            if depth == 0:
                return i
    return -1


def _js_split_args(code, start, end):
    """(start, end) spans of the top-level arguments between two brackets of stripped code."""
    spans = []
    depth = 0
    arg_start = start
    for i in range(start, end):
        ch = code[i]
        if ch in "([{":
            depth += 1
        elif ch in ")]}":
            depth -= 1
        elif ch == "," and depth == 0:
            spans.append((arg_start, i))
            arg_start = i + 1
    if code[arg_start:end].strip() or spans:
        spans.append((arg_start, end))
    return [(s, e) for s, e in spans if e > s]


_CORS_MESSAGE = ("CORS lets every origin send the user's cookies (any origin together with credentials) "
                 "; list the allowed origins by name, or switch credentials off")
_ANY_ORIGIN_REGEXES = frozenset((".*", "^.*$", ".+", "^.+$", "https?://.*", "^https?://.*$", "https://.*", "^https://.*$"))
_ACAO_STAR_RE = re.compile(r"Access-Control-Allow-Origin['\"`]\s*\]?\s*[,:=]\s*['\"`]\*['\"`]", re.IGNORECASE)
_ACAC_TRUE_RE = re.compile(r"Access-Control-Allow-Credentials['\"`]\s*\]?\s*[,:=]\s*['\"`]?true", re.IGNORECASE)
_JS_CORS_CRED_RE = re.compile(r"\bcredentials\s*:\s*true\b")
_JS_CORS_ANY_RE = re.compile(r"\borigin\s*:\s*(?:true\b|['\"`]\*['\"`]|\[\s*['\"`]\*['\"`]\s*\])")


def _py_has_star(node):
    if isinstance(node, ast.Constant):
        return node.value == "*"
    if isinstance(node, (ast.List, ast.Tuple, ast.Set)):
        return any(isinstance(e, ast.Constant) and e.value == "*" for e in node.elts)
    return False


def check_vib13(path, text):
    """CORS open to every origin together with credentials.

    Read: a Python call with allow_origins holding "*" (or allow_origin_regex
    that matches everything) and allow_credentials=True, the form FastAPI and
    Starlette take; Flask-CORS with origins "*" and supports_credentials=True;
    django-cors-headers with CORS_ALLOW_ALL_ORIGINS and CORS_ALLOW_CREDENTIALS
    both True in one file; a JavaScript options object with credentials: true
    and origin: true, "*" or ["*"]; and the two headers written by hand in one
    file. Not read: origins from a setting or a function, an origin echoed
    back from the request, a proxy or gateway config.
    """
    if _new_check_skips(path):
        return []
    out = _Flagger(text, "VIB-13")
    lines = out.lines
    tree = _py_tree(path, text)
    if tree is not None:
        allow_all = credentials = None
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                kw = {k.arg: k.value for k in node.keywords if k.arg}
                regex = kw.get("allow_origin_regex")
                any_origin = _py_has_star(kw.get("allow_origins")) or (
                    isinstance(regex, ast.Constant) and regex.value in _ANY_ORIGIN_REGEXES)
                if any_origin and _py_is(kw.get("allow_credentials"), True):
                    out.flag_node(node, _CORS_MESSAGE)
                elif _py_is(kw.get("supports_credentials"), True) and (_py_has_star(kw.get("origins")) or any(
                        isinstance(d, ast.Dict) and any(
                            isinstance(k, ast.Constant) and k.value == "origins" and _py_has_star(v)
                            for k, v in zip(d.keys, d.values))
                        for d in ast.walk(node))):
                    out.flag_node(node, _CORS_MESSAGE)
            elif isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name):
                name = node.targets[0].id
                if name in ("CORS_ALLOW_ALL_ORIGINS", "CORS_ORIGIN_ALLOW_ALL") and _py_is(node.value, True):
                    allow_all = node
                elif name == "CORS_ALLOW_CREDENTIALS" and _py_is(node.value, True):
                    credentials = node
        if allow_all is not None and credentials is not None:
            out.flag_node(allow_all, _CORS_MESSAGE)
    if path.endswith(JS_EXTS):
        for stmt in normalize_js_statements(text):
            code = strip_js_strings(stmt.text)
            if not _JS_CORS_CRED_RE.search(code):
                continue
            spans = js_string_spans(stmt.text)
            for m in _JS_CORS_ANY_RE.finditer(stmt.text):
                if not any(s <= m.start() < e for s, e in spans):
                    out.flag(stmt.first_line + stmt.text.count("\n", 0, m.start()), _CORS_MESSAGE, stmt.end_line)
                    break
    if path.endswith(JS_EXTS) or path.endswith(".py"):
        star = [i for i, line in enumerate(lines, 1) if _ACAO_STAR_RE.search(line)]
        if star and any(_ACAC_TRUE_RE.search(line) for line in lines):
            out.flag(star[0], _CORS_MESSAGE)
    return out.findings


_JS_HTML_KEY_RE = re.compile(r"(?<![.\w$])__html\s*:")
_JS_CONST_RE = re.compile(r"\bconst\s+([A-Za-z_$][\w$]*)\s*(?::[^=;\n]+)?=(?![=>])")
_JS_SANITISER_RE = re.compile(r"sanitiz|sanitis|purify|xss|escapehtml|escape_html", re.IGNORECASE)
_JS_CALL_RE = re.compile(r"((?:[A-Za-z_$][\w$]*\s*\.\s*)*[A-Za-z_$][\w$]*)\s*\(")


def _js_static_string(text, code, start, end):
    """True when text[start:end] is only string literals (joined by +) with no ${...} inside."""
    if code[start:end].strip(" \t\r\n+()"):
        return False
    literals = _JS_STRING_RE.findall(text[start:end])
    return bool(literals) and not any(lit.startswith("`") and "${" in lit for lit in literals)


def _js_html_value_is_safe(text, code, start, end, constants):
    if _js_static_string(text, code, start, end):
        return True
    value = code[start:end].strip()
    while value.startswith("(") and _js_paren_end(value, 0) == len(value) - 1:
        value = value[1:-1].strip()
    if re.fullmatch(r"[A-Za-z_$][\w$]*", value):
        # A constant of this file, or a name written like one (THEME_INIT_SCRIPT).
        return value in constants or re.fullmatch(r"[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+", value) is not None
    m = _JS_CALL_RE.match(value)
    if not m:
        return False
    close = _js_paren_end(value, m.end() - 1)
    if close < 0:
        return False
    callee = re.sub(r"\s+", "", m.group(1))
    rest = value[close + 1:].strip()
    if _JS_SANITISER_RE.search(callee):
        return rest == ""
    if callee == "JSON.stringify":
        return re.fullmatch(r"(?:\.\s*replace\s*\([^()]*\)\s*)*", rest) is not None
    if callee in ("t", "i18n.t", "i18next.t"):
        # A translation looked up by a fixed key, with no values put into it.
        return rest == "" and not value[m.end():close].strip()
    return False


def check_vib14(path, text):
    """React's dangerouslySetInnerHTML fed with a value that is not a constant.

    Every __html: value in a JavaScript or TypeScript file is read. It passes
    when it is a string with no ${...}, a const of the same file that holds
    such a string, a name written in capitals with an underscore, the result
    of a sanitiser call (a name with sanitize, purify, xss or escapeHtml),
    JSON.stringify(...) (structured data in a script tag) or a translation
    looked up by a fixed key. Anything else is a warning: read the line and
    make sure the HTML cannot hold what a user typed.
    """
    if _new_check_skips(path) or not path.endswith(JS_EXTS):
        return []
    out = _Flagger(text, "VIB-14")
    code = strip_js_strings(text)
    if not _JS_HTML_KEY_RE.search(code):
        return []
    constants = set()
    for m in _JS_CONST_RE.finditer(code):
        end = m.end() + _js_value_end(code[m.end():])
        if _js_static_string(text, code, m.end(), end):
            constants.add(m.group(1))
    for m in _JS_HTML_KEY_RE.finditer(code):
        end = m.end() + _js_value_end(code[m.end():])
        if not _js_html_value_is_safe(text, code, m.end(), end, constants):
            out.flag(_line_of(text, m.start()),
                     "raw HTML from a value that is not a constant goes into dangerouslySetInnerHTML "
                     ": sanitise it (DOMPurify) or render it as text; a user's text here is stored XSS",
                     _line_of(text, end))
    return out.findings


_DEBUG_CALLEES = frozenset(("run", "run_simple", "run_app", "FastAPI", "Starlette", "Quart", "Sanic", "Bottle"))
_SETTINGS_FILE_RE = re.compile(r"(?:settings|config|conf|configuration)[\w.\-]*\.py")
_SETTINGS_CLASS_RE = re.compile(r"config|settings", re.IGNORECASE)
_DEBUG_MESSAGE = ("debug mode is switched on in code; read it from the environment and keep it off in "
                  "production: a debug server shows stack traces, settings and, in Flask, a console that runs code")


def check_vib15(path, text):
    """Debug mode switched on in code (Python web frameworks).

    Read: debug=True passed to run(), run_simple(), run_app(), FastAPI(),
    Starlette(), Quart(), Sanic() or Bottle(); DEBUG = True at the top of a
    settings or config file, or in a class named like one; app.debug = True;
    config["DEBUG"] = True and config.update(DEBUG=True). Not flagged: a
    value read from the environment or a setting, a file or class named for
    development or tests, asyncio.run(debug=True). Interactive API docs
    (FastAPI's docs_url) are not flagged: FastAPI() serves them by default
    and a public API serves them on purpose, so the text cannot tell.
    """
    if _new_check_skips(path) or _is_dev_only_file(path):
        return []
    tree = _py_tree(path, text)
    if tree is None:
        return []
    out = _Flagger(text, "VIB-15")
    parents = _py_parents(tree)
    settings_file = _SETTINGS_FILE_RE.fullmatch(os.path.basename(path)) is not None or (
        {"settings", "config"} & set(path.lower().split("/")[:-1]))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            dotted = _py_dotted(node.func)
            name = dotted.rsplit(".", 1)[-1]
            kw = {k.arg: k.value for k in node.keywords if k.arg}
            if name in _DEBUG_CALLEES and _py_is(kw.get("debug"), True) and not dotted.startswith(("asyncio.", "loop.")):
                if not _py_in_dev_class(node, parents):
                    out.flag_node(node, _DEBUG_MESSAGE)
            elif name in ("update", "from_mapping") and dotted.endswith(("config." + name,)) and _py_is(kw.get("DEBUG"), True):
                out.flag_node(node, _DEBUG_MESSAGE)
        elif isinstance(node, ast.Assign) and len(node.targets) == 1 and _py_is(node.value, True):
            target = node.targets[0]
            owner = parents.get(node)
            if isinstance(target, ast.Name) and target.id == "DEBUG":
                if isinstance(owner, ast.Module) and settings_file:
                    out.flag_node(node, _DEBUG_MESSAGE)
                elif isinstance(owner, ast.ClassDef) and _SETTINGS_CLASS_RE.search(owner.name) and not _is_dev_class_name(owner.name):
                    out.flag_node(node, _DEBUG_MESSAGE)
            elif isinstance(target, ast.Attribute) and target.attr == "debug" and isinstance(target.value, ast.Name) and (
                    target.value.id in ("app", "application")):
                out.flag_node(node, _DEBUG_MESSAGE)
            elif isinstance(target, ast.Subscript) and isinstance(target.slice, ast.Constant) and target.slice.value == "DEBUG" and (
                    _py_dotted(target.value).endswith("config")):
                out.flag_node(node, _DEBUG_MESSAGE)
    return out.findings


_FAST_HASHES = frozenset((
    "md4", "md5", "sha1", "sha224", "sha256", "sha384", "sha512",
    "sha3_224", "sha3_256", "sha3_384", "sha3_512", "blake2b", "blake2s",
))
_PASSWORD_WORDS = frozenset(("password", "passwd", "pwd", "passphrase"))
# A name that holds a password word and one of these is not the password itself: password_hash, passwordSalt.
_NOT_THE_PASSWORD_WORDS = frozenset((
    "hash", "hashed", "hashes", "hasher", "salt", "digest", "reset", "token", "hint", "policy", "field", "label",
    "length", "min", "max", "strength", "changed", "updated", "expires", "expiry", "age",
))
_SLOW_HASH_RE = re.compile(r"bcrypt|argon2|scrypt|pbkdf2|hashpw|checkpw|kdf", re.IGNORECASE)
_PWNED_RE = re.compile(r"pwned|hibp", re.IGNORECASE)
_WEAK_DJANGO_HASHERS = ("MD5PasswordHasher", "SHA1PasswordHasher", "CryptPasswordHasher")
_WEAK_PASSLIB_SCHEMES = frozenset((
    "plaintext", "md5_crypt", "sha1_crypt", "des_crypt", "bsdi_crypt", "bigcrypt", "crypt16",
    "hex_md4", "hex_md5", "hex_sha1", "hex_sha256", "hex_sha512", "ldap_md5", "ldap_sha1",
    "ldap_salted_md5", "ldap_salted_sha1", "ldap_plaintext", "mysql323", "mysql41", "lmhash", "nthash",
))
_JS_IDENT_RE = re.compile(r"[A-Za-z_$][\w$]*")
_JS_CREATE_HASH_RE = re.compile(r"\bcreateHash\s*\(")
_JS_HASHER_VAR_RE = re.compile(r"\b([A-Za-z_$][\w$]*)\s*=\s*(?:[\w$]+\s*\.\s*)*createHash\s*\(")
_JS_FAST_HASH_CALL_RE = re.compile(
    r"(?<![\w$.])(?:CryptoJS\s*\.\s*(?:MD5|SHA1|SHA224|SHA256|SHA384|SHA512|SHA3)|md5|sha1|sha256|sha512)\s*\("
    r"|\bsubtle\s*\.\s*digest\s*\(")


def _names_a_password(name):
    words = _name_words(name)
    return bool(words & _PASSWORD_WORDS) and not (words & _NOT_THE_PASSWORD_WORDS)


def _py_names_a_password(node):
    for child in ast.walk(node):
        if isinstance(child, ast.Name) and _names_a_password(child.id):
            return True
        if isinstance(child, ast.Attribute) and _names_a_password(child.attr):
            return True
        if isinstance(child, ast.Subscript) and isinstance(child.slice, ast.Constant) and isinstance(
                child.slice.value, str) and _names_a_password(child.slice.value):
            return True
        if isinstance(child, ast.Call) and isinstance(child.func, ast.Attribute) and child.func.attr == "get" and (
                child.args and isinstance(child.args[0], ast.Constant) and isinstance(child.args[0].value, str)
                and _names_a_password(child.args[0].value)):
            return True
    return False


def _fast_hash_message(algo):
    return (f"password hashed with a fast hash ({algo}); use Argon2id, scrypt or bcrypt: "
            "a fast hash of a stolen table is guessed at billions of tries a second")


def _pwned_nearby(lines, first, last):
    return _PWNED_RE.search("\n".join(lines[max(0, first - 9):last + 8])) is not None


def check_vib16(path, text):
    """A password hashed with a fast hash (MD5, SHA-1, a bare SHA-2).

    Python: hashlib.md5/sha1/sha256/... or hashlib.new("md5", ...) called on,
    or updated with, a value whose name holds password, passwd, pwd or
    passphrase; a weak hasher first in Django's PASSWORD_HASHERS; a weak
    scheme first in passlib's CryptContext. JavaScript: createHash(...) with
    .update(password), CryptoJS.MD5(password) and the like, md5(password),
    subtle.digest(..., password). Not flagged: a hash inside a bcrypt, scrypt,
    Argon2 or PBKDF2 call (a pre-hash), the Pwned Passwords range lookup (the
    word pwned or hibp within 8 lines), a name such as password_hash or
    passwordSalt, and a hash of anything that is not named as a password.
    """
    if _new_check_skips(path):
        return []
    out = _Flagger(text, "VIB-16")
    lines = out.lines
    tree = _py_tree(path, text)
    if tree is not None:
        parents = _py_parents(tree)

        def algo_of(call):
            dotted = _py_dotted(call.func)
            name = dotted.rsplit(".", 1)[-1]
            if name in _FAST_HASHES and dotted in (name, "hashlib." + name):
                return name, 0
            if dotted in ("hashlib.new", "new") and call.args and isinstance(call.args[0], ast.Constant) and (
                    str(call.args[0].value).lower().replace("-", "") in _FAST_HASHES):
                return str(call.args[0].value), 1
            return None, 0

        def excused(call):
            node = call
            while node in parents:
                node = parents[node]
                if isinstance(node, ast.Call) and _SLOW_HASH_RE.search(_py_dotted(node.func)):
                    return True
            return _pwned_nearby(lines, call.lineno, getattr(call, "end_lineno", call.lineno))

        hashers = {}
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Call):
                algo, _ = algo_of(node.value)
                if algo:
                    for target in node.targets:
                        if isinstance(target, ast.Name):
                            hashers[target.id] = algo
        dev_file = _is_dev_only_file(path)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                algo, data_at = algo_of(node)
                data = list(node.args[data_at:data_at + 1]) + [k.value for k in node.keywords if k.arg in ("string", "data")]
                if algo and any(_py_names_a_password(d) for d in data) and not excused(node):
                    out.flag_node(node, _fast_hash_message(algo))
                elif isinstance(node.func, ast.Attribute) and node.func.attr == "update" and isinstance(
                        node.func.value, ast.Name) and node.func.value.id in hashers and any(
                        _py_names_a_password(a) for a in node.args) and not excused(node):
                    out.flag_node(node, _fast_hash_message(hashers[node.func.value.id]))
                elif _py_dotted(node.func).rsplit(".", 1)[-1] == "CryptContext" and not dev_file:
                    schemes = next((k.value for k in node.keywords if k.arg == "schemes"), None)
                    if isinstance(schemes, (ast.List, ast.Tuple)) and schemes.elts and isinstance(
                            schemes.elts[0], ast.Constant) and schemes.elts[0].value in _WEAK_PASSLIB_SCHEMES:
                        out.flag_node(node, _fast_hash_message(str(schemes.elts[0].value)))
            elif isinstance(node, ast.Assign) and not dev_file and any(
                    isinstance(t, ast.Name) and t.id == "PASSWORD_HASHERS" for t in node.targets):
                if isinstance(node.value, (ast.List, ast.Tuple)) and node.value.elts and isinstance(
                        node.value.elts[0], ast.Constant) and str(node.value.elts[0].value).endswith(_WEAK_DJANGO_HASHERS):
                    if not _py_in_dev_class(node, parents):
                        out.flag_node(node, _fast_hash_message(str(node.value.elts[0].value).rsplit(".", 1)[-1]))
    if path.endswith(JS_EXTS):
        code = strip_js_strings(text)

        def arg_names_password(open_at):
            close = _js_paren_end(code, open_at)
            return close > 0 and any(_names_a_password(n) for n in _JS_IDENT_RE.findall(code[open_at:close]))

        def js_flag(pos, algo):
            first = _line_of(text, pos)
            stmt_end = code.find(";", pos)
            last = _line_of(text, stmt_end if stmt_end > 0 else pos)
            if _pwned_nearby(lines, first, last):
                return
            if _SLOW_HASH_RE.search(lines[first - 1]):
                return
            out.flag(first, _fast_hash_message(algo), last)

        def algo_at(open_at):
            literal = re.match(r"\(\s*['\"`]([\w\-]+)['\"`]", text[open_at:])
            return literal.group(1) if literal else "a digest"

        for m in _JS_CREATE_HASH_RE.finditer(code):
            close = _js_paren_end(code, m.end() - 1)
            update = re.compile(r"\s*\.\s*update\s*\(").match(code, close + 1) if close > 0 else None
            if update and arg_names_password(update.end() - 1):
                js_flag(m.start(), algo_at(m.end() - 1))
        for m in _JS_HASHER_VAR_RE.finditer(code):
            for update in re.finditer(r"\b" + re.escape(m.group(1)) + r"\s*\.\s*update\s*\(", code[m.end():]):
                if arg_names_password(m.end() + update.end() - 1):
                    js_flag(m.end() + update.start(), algo_at(m.end() - 1))
        for m in _JS_FAST_HASH_CALL_RE.finditer(code):
            if arg_names_password(m.end() - 1):
                name = re.sub(r"\s+", "", code[m.start():m.end() - 1])
                js_flag(m.start(), algo_at(m.end() - 1) if name.endswith("digest") else name.rsplit(".", 1)[-1].lower())
    return out.findings


_SESSION_COOKIE_RE = re.compile(r"sess|token|jwt|auth(?!or)|login|remember|(?<![a-z])sid(?![a-z])", re.IGNORECASE)
_NOT_SESSION_COOKIE_RE = re.compile(r"csrf|xsrf", re.IGNORECASE)
_SET_COOKIE_HEADER_RE = re.compile(
    r"['\"`]Set-Cookie['\"`]\s*\]?\s*[,:=]\s*f?(['\"`])((?:(?!\1)[^\\\n]|\\.)*)\1", re.IGNORECASE)
_JS_COOKIE_CALL_RE = re.compile(r"(?:\.\s*cookie|\bcookies\s*(?:\(\s*\))?\s*\.\s*set|\bsetCookie)\s*\(", re.IGNORECASE)
_JS_DOCUMENT_COOKIE_RE = re.compile(r"\bdocument\s*\.\s*cookie\s*=(?!=)")
_JS_SESSION_CONFIG_RE = re.compile(r"\b(?:session|cookieSession|expressSession)\s*\(\s*\{")
_DJANGO_COOKIE_SETTINGS = {"SESSION_COOKIE_SECURE": "Secure", "SESSION_COOKIE_HTTPONLY": "HttpOnly"}


def _is_session_cookie(name):
    return bool(name) and _SESSION_COOKIE_RE.search(name) is not None and not _NOT_SESSION_COOKIE_RE.search(name)


def _cookie_message(missing, how=""):
    return (f"session cookie set without {' and '.join(missing)}{how}; set HttpOnly, Secure and SameSite=Lax "
            "on the cookie that holds the session (skill: Auth)")


def _py_set_cookie_value(call, name, parents):
    """The text of the one string (or f-string, with {} for each value) that
    `name` is assigned in the function or module holding `call`, or None when
    it is assigned anything else or more than once there."""
    scope = _py_scope_of(call, parents)
    if scope is None:
        return None
    values = []
    for node in ast.walk(scope):
        if node is not scope and isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        if isinstance(node, (ast.Assign, ast.AnnAssign, ast.AugAssign)):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if not any(isinstance(t, ast.Name) and t.id == name for t in targets):
                continue
            if isinstance(node, ast.Assign) and _py_scope_of(node, parents) is scope:
                values.append(node.value)
            else:
                values.append(None)
    if len(values) != 1 or values[0] is None:
        return None
    value = values[0]
    if isinstance(value, ast.Constant) and isinstance(value.value, str):
        return value.value
    if isinstance(value, ast.JoinedStr):
        return "".join(part.value if isinstance(part, ast.Constant) and isinstance(part.value, str) else "{}"
                       for part in value.values)
    return None


def _py_scope_of(node, parents):
    scope = parents.get(node)
    while scope is not None and not isinstance(scope, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Module)):
        scope = parents.get(scope)
    return scope


def check_vib17(path, text):
    """A session cookie set without HttpOnly or without Secure.

    A cookie counts as a session cookie by its name (session, sid, token,
    jwt, auth, login, remember; not csrf or xsrf, which a page must be able
    to read). Read: Python set_cookie() with httponly or secure missing or
    False; Django and Flask SESSION_COOKIE_SECURE / SESSION_COOKIE_HTTPONLY
    set to False; JavaScript res.cookie(), cookies.set() and setCookie() with
    no options or with an options object that lacks a flag or sets it false;
    express-session and cookie-session options with httpOnly or secure false;
    document.cookie = "session=..."; and a Set-Cookie header written as one
    string, or sent with send_header("Set-Cookie", name) where name is
    assigned one string or f-string in the same function. Not flagged: a flag read from a setting or a variable, options
    passed as a name or spread, a development or test file.
    """
    if _new_check_skips(path):
        return []
    out = _Flagger(text, "VIB-17")
    dev_file = _is_dev_only_file(path)
    tree = _py_tree(path, text)
    if tree is not None:
        parents = _py_parents(tree)
        constants = {}
        for node in tree.body:
            if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) and isinstance(node.value.value, str):
                for target in node.targets:
                    if isinstance(target, ast.Name):
                        constants[target.id] = node.value.value

        def cookie_name(node):
            if node is None:
                return ""
            if isinstance(node, ast.Name) and node.id in constants:
                return constants[node.id]
            return _static_secret_text(node) or _py_dotted(node)

        def missing_flags(kw):
            return [label for key, label in (("httponly", "HttpOnly"), ("secure", "Secure"))
                    if key not in kw or _py_is(kw[key], False)]

        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                kw = {k.arg: k.value for k in node.keywords}
                if isinstance(node.func, ast.Attribute) and node.func.attr in ("set_cookie", "set_signed_cookie"):
                    if None in kw:
                        continue  # **options: the flags may come from there
                    name = cookie_name(node.args[0] if node.args else kw.get("key"))
                    missing = missing_flags(kw)
                    if missing and _is_session_cookie(name):
                        out.flag_node(node, _cookie_message(missing))
                elif (isinstance(node.func, ast.Attribute) and node.func.attr in ("send_header", "add_header")
                      and len(node.args) == 2 and isinstance(node.args[1], ast.Name)
                      and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)
                      and node.args[0].value.lower() == "set-cookie"):
                    # The header value built first in a variable: cookie = f"sid={tok}; Path=/".
                    value = _py_set_cookie_value(node, node.args[1].id, parents)
                    head = re.match(r"\s*([\w.\-]+)=", value or "")
                    if head and _is_session_cookie(head.group(1)):
                        missing = [label for label in ("HttpOnly", "Secure") if label.lower() not in value.lower()]
                        if missing:
                            out.flag_node(node, _cookie_message(missing))
                elif not dev_file:
                    off = [label for key, label in _DJANGO_COOKIE_SETTINGS.items() if _py_is(kw.get(key), False)]
                    if off:
                        out.flag_node(node, _cookie_message(off))
            elif isinstance(node, ast.Assign) and not dev_file and len(node.targets) == 1 and _py_is(node.value, False):
                target = node.targets[0]
                key = target.id if isinstance(target, ast.Name) else (
                    target.slice.value if isinstance(target, ast.Subscript) and isinstance(target.slice, ast.Constant) else None)
                if key in _DJANGO_COOKIE_SETTINGS and not _py_in_dev_class(node, parents):
                    out.flag_node(node, _cookie_message([_DJANGO_COOKIE_SETTINGS[key]]))
    if path.endswith(JS_EXTS):
        code = strip_js_strings(text)
        spans = sorted(js_string_spans(text))

        def literal_at(start, end):
            """The text of the one string literal that fills code[start:end], or None."""
            if code[start:end].strip():
                return None
            inside = [(s, e) for s, e in spans if start <= s and e <= end]
            if len(inside) != 1 or "${" in text[inside[0][0]:inside[0][1]]:
                return None
            return text[inside[0][0] + 1:inside[0][1] - 1]

        for m in _JS_COOKIE_CALL_RE.finditer(code):
            close = _js_paren_end(code, m.end() - 1)
            if close < 0:
                continue
            args = _js_split_args(code, m.end(), close)
            names = [literal_at(s, e) for s, e in args[:2]]
            at = next((i for i, n in enumerate(names) if n is not None), None)
            if at is None or not _is_session_cookie(names[at]):
                continue
            rest = args[at + 2:]
            if len(rest) > 1:
                continue
            if not rest:
                missing = ["HttpOnly", "Secure"]
            else:
                options = code[rest[0][0]:rest[0][1]].strip()
                if not options.startswith("{"):
                    continue  # options passed as a name: cannot tell
                spread = "..." in options
                missing = [label for key, label in (("httpOnly", "HttpOnly"), ("secure", "Secure"))
                           if re.search(r"\b" + key + r"\s*:\s*false\b", options)
                           or (not spread and not re.search(r"\b" + key + r"\b", options))]
            if missing:
                out.flag(_line_of(text, m.start()), _cookie_message(missing), _line_of(text, close))
        for m in _JS_DOCUMENT_COOKIE_RE.finditer(code):
            # Strings are blanked to spaces in code, so the literal is the first span after the
            # "=" with only whitespace between them in the original text.
            literal = next((text[s + 1:e - 1] for s, e in spans
                            if s >= m.end() and not text[m.end():s].strip()), None)
            head = re.match(r"\s*([\w.\-]+)=", literal or "")
            if head and _is_session_cookie(head.group(1)):
                out.flag(_line_of(text, m.start()), _cookie_message(["HttpOnly"], " (a cookie set from script cannot be HttpOnly)"))
        for m in _JS_SESSION_CONFIG_RE.finditer(code):
            close = _js_paren_end(code, code.index("(", m.start()))
            options = code[m.end():close if close > 0 else len(code)]
            missing = [label for key, label in (("httpOnly", "HttpOnly"), ("secure", "Secure"))
                       if re.search(r"\b" + key + r"\s*:\s*false\b", options)]
            if missing:
                out.flag(_line_of(text, m.start()), _cookie_message(missing), _line_of(text, max(close, m.start())))
    if path.endswith(JS_EXTS) or path.endswith(".py"):
        for m in _SET_COOKIE_HEADER_RE.finditer(text):
            head = re.match(r"\s*([\w.\-]+)=", m.group(2))
            if not head or not _is_session_cookie(head.group(1)):
                continue
            low = m.group(2).lower()
            missing = [label for label in ("HttpOnly", "Secure") if label.lower() not in low]
            if missing:
                out.flag(_line_of(text, m.start()), _cookie_message(missing))
    return out.findings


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
    "VIB-13": check_vib13,
    "VIB-14": check_vib14,
    "VIB-15": check_vib15,
    "VIB-16": check_vib16,
    "VIB-17": check_vib17,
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
BUILD_EXTS = set(JS_EXTS) | {".css", ".map"}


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
    same way; backslashes in file become /, and a leading ./ , a doubled
    / and surrounding spaces are removed.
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
        if "id" not in w or not isinstance(wfile, str) or not wfile.strip():
            print(f"warning: skipping waiver without id and file: {w}", file=sys.stderr)
            continue
        waivers.append(
            {**w, "file": posixpath.normpath(wfile.strip().replace("\\", "/")), "expires_date": expires_date}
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
    skipped_venvs = set()
    for path in walk_source(root, traversal_errors, skipped_venvs):
        text = read_text(path)
        if text is None:
            unreadable_paths.add(_report_path(path, root))
            continue
        scanned += 1
        rel = _report_path(path, root)
        if path.lower().endswith(HTML_EXTS):
            text = html_inline_scripts(text)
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
            "skipped_virtualenvs": sorted(skipped_venvs),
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
    if skipped_venvs:
        shown = sorted(skipped_venvs)
        print(f"Skipped {len(shown)} virtualenv folder(s): " + ", ".join(shown[:5]) + (" ..." if len(shown) > 5 else "")
              + " (installed packages, not this project's source).")
    summary = f"{failed} failed, {warned} warnings"
    if waived:
        summary += f", {len(waived)} waived"
    print(summary + ".")
    if warned and not args.strict:
        print("Warnings do not fail this run (they are findings to read, a hardcoded secret among them); "
              "run with --strict to fail on them.")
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
