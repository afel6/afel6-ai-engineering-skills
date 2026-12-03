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

Exit code 0 means no failing check; 1 means at least one check failed.
With --strict, any warning also fails the run. Standard library only.

Checks (IDs match the skill's sections):
    VIB-01  FAIL  auth token stored in localStorage / sessionStorage
    VIB-02  FAIL  server secret exposed with NEXT_PUBLIC_ / VITE_ prefix
    VIB-03  FAIL  SQL built from strings ($queryRaw interpolation, f-string execute)
    VIB-04  FAIL  Math.random / random.* used to make a token or secret
    VIB-05  FAIL  JWT accepted with alg none
    VIB-06  WARN  CREATE VIEW without security_invoker (test it as a second user)
    VIB-07  FAIL  source maps shipped in a build output directory
    VIB-08  FAIL  .git folder inside a web-served directory
    VIB-09  WARN  hardcoded secret-looking value in source

A finding is a signal to look, not a verdict: read the flagged line before
you fix or waive it, and record waivers in writing like the skill says.
"""

import argparse
import os
import re
import sys

CODE_EXTS = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".py", ".sql"}
SKIP_DIRS = {
    "node_modules", ".git", ".venv", "venv", "__pycache__",
    ".tox", ".pytest_cache", "coverage", ".next",
}
# Directories whose contents are build output, not source. Code-pattern
# checks skip them; artifact checks (source maps, .git) look inside them.
OUTPUT_DIRS = {"dist", "build", "out", ".next", "public", "www", "html"}

TOKEN_WORDS = r"token|auth|session|jwt|access|refresh|secret|password|passwd|otp|nonce|reset"

CHECKS = {
    "VIB-01": ("FAIL", "auth token in localStorage / sessionStorage"),
    "VIB-02": ("FAIL", "server secret with NEXT_PUBLIC_ / VITE_ prefix"),
    "VIB-03": ("FAIL", "SQL built from strings"),
    "VIB-04": ("FAIL", "Math.random / random.* used for a token"),
    "VIB-05": ("FAIL", "JWT accepted with alg none"),
    "VIB-06": ("WARN", "CREATE VIEW without security_invoker"),
    "VIB-07": ("FAIL", "source maps shipped in build output"),
    "VIB-08": ("FAIL", ".git folder inside a web-served directory"),
    "VIB-09": ("WARN", "hardcoded secret-looking value"),
}


def is_env_file(name):
    return name == ".env" or name.startswith(".env.")


def is_code_file(path):
    _, ext = os.path.splitext(path)
    return ext.lower() in CODE_EXTS or is_env_file(os.path.basename(path))


def read_text(path):
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            return f.read()
    except OSError:
        return None


def walk_source(root):
    """Yield code files, skipping vendored, generated and hidden dirs."""
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and d not in OUTPUT_DIRS]
        for name in filenames:
            # The audit script contains the flagged strings as its own
            # patterns — it must not audit itself.
            if name.startswith("audit-vibecode"):
                continue
            path = os.path.join(dirpath, name)
            if is_code_file(path):
                yield path


def walk_all(root):
    """Yield every file, skipping only vendored dirs (for artifact checks)."""
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS or d == ".git"]
        for name in filenames:
            yield os.path.join(dirpath, name)


def check_vib01(path, text):
    """Auth token in localStorage / sessionStorage."""
    findings = []
    pattern = re.compile(
        r"(localStorage|sessionStorage)\s*\.\s*(getItem|setItem)\s*\(\s*['\"][^'\"]*("
        + TOKEN_WORDS + r")[^'\"]*['\"]",
        re.IGNORECASE,
    )
    prop = re.compile(
        r"(localStorage|sessionStorage)\s*\.\s*(token|accessToken|refreshToken|authToken|jwt)\b"
    )
    for i, line in enumerate(text.splitlines(), 1):
        if pattern.search(line) or prop.search(line):
            findings.append((i, "token kept in browser storage — move it to a server-set HttpOnly cookie (skill: Auth)", line.strip()))
    return findings


def check_vib02(path, text):
    """Server secret exposed to the frontend build."""
    findings = []
    pattern = re.compile(
        r"\b(NEXT_PUBLIC|VITE)_[A-Z0-9_]*(KEY|SECRET|TOKEN|PASSWORD|PASSWD|PRIVATE)\b"
    )
    for i, line in enumerate(text.splitlines(), 1):
        if pattern.search(line):
            findings.append((i, "secret with a NEXT_PUBLIC_ / VITE_ prefix is baked into the frontend build — keep it server-side", line.strip()))
    return findings


def check_vib03(path, text):
    """SQL built from strings."""
    findings = []
    if "$queryRawUnsafe" in text:
        for i, line in enumerate(text.splitlines(), 1):
            if "$queryRawUnsafe" in line:
                findings.append((i, "$queryRawUnsafe takes raw SQL — use the typed client or Prisma.sql with parameters", line.strip()))
    # $queryRaw with a ${...} interpolation inside the template literal.
    for m in re.finditer(r"\$queryRaw\s*`[^`]*\$\{", text, re.DOTALL):
        line_no = text.count("\n", 0, m.start()) + 1
        snippet = text.splitlines()[line_no - 1].strip()
        findings.append((line_no, "$queryRaw with ${...} interpolation is an injection — use Prisma.sql with parameters", snippet))
    if path.endswith(".py"):
        for i, line in enumerate(text.splitlines(), 1):
            if re.search(r"\.(execute|executemany)\s*\(\s*f['\"]", line):
                findings.append((i, "f-string passed to execute() builds SQL from strings — use parameterised queries", line.strip()))
    return findings


def check_vib04(path, text):
    """Math.random / random.* used to make a token."""
    findings = []
    for i, line in enumerate(text.splitlines(), 1):
        low = line.lower()
        if re.search(r"math\.random\s*\(", line, re.IGNORECASE) and re.search(TOKEN_WORDS, low):
            findings.append((i, "Math.random is predictable — use crypto.randomBytes / getRandomValues for tokens", line.strip()))
        if re.search(r"random\.(random|choice|randint|randrange|sample)\s*\(", line) and re.search(TOKEN_WORDS, low):
            findings.append((i, "random.* is predictable — use the secrets module for tokens", line.strip()))
    return findings


def check_vib05(path, text):
    """JWT accepted with alg none."""
    findings = []
    patterns = [
        re.compile(r"alg\w*\s*[:=]\s*['\"]none['\"]", re.IGNORECASE),
        re.compile(r"algorithms\s*[:=]\s*\[[^\]]*['\"]none['\"]", re.IGNORECASE),
    ]
    for i, line in enumerate(text.splitlines(), 1):
        if any(p.search(line) for p in patterns):
            findings.append((i, "JWT accepted with alg none — pin the expected algorithm server-side", line.strip()))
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
            findings.append((line_no, "view over RLS tables without security_invoker — test it as a second user", text.splitlines()[line_no - 1].strip()))
    return findings


def check_vib07(path, text):
    """Source maps shipped in build output."""
    findings = []
    if re.search(r"productionBrowserSourceMaps\s*:\s*true", text):
        for i, line in enumerate(text.splitlines(), 1):
            if "productionBrowserSourceMaps" in line:
                findings.append((i, "productionBrowserSourceMaps is on — do not ship source maps to production", line.strip()))
    return findings


def check_vib09(path, text):
    """Hardcoded secret-looking value in source."""
    findings = []
    name = os.path.basename(path)
    if "test" in name.lower() or "spec" in name.lower():
        return findings
    if name == ".env.example":
        return findings
    pattern = re.compile(
        r"(api[_-]?key|secret|password|passwd|pwd|private[_-]?key)\s*[:=]\s*['\"][A-Za-z0-9_\-./+=]{8,}['\"]",
        re.IGNORECASE,
    )
    placeholders = ("your-", "xxx", "change-me", "example", "placeholder", "***", "todo")
    for i, line in enumerate(text.splitlines(), 1):
        if pattern.search(line):
            low = line.lower()
            if any(p in low for p in ("process.env", "os.environ", "os.getenv", "getenv(", "environ[")):
                continue
            if any(p in low for p in placeholders):
                continue
            findings.append((i, "hardcoded secret-looking value — move it to a server-side environment variable", line.strip()))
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
}


def artifact_checks(root):
    """VIB-07 (map files in output dirs) and VIB-08 (.git in served dirs)."""
    findings = {"VIB-07": [], "VIB-08": []}
    map_count = 0
    for dirpath, dirnames, filenames in os.walk(root):
        parts = set(os.path.relpath(dirpath, root).split(os.sep))
        # .git inside a web-served directory
        if ".git" in dirnames and parts & OUTPUT_DIRS:
            findings["VIB-08"].append((0, ".git folder inside a web-served directory — block .git in the web server config", dirpath))
        if parts & OUTPUT_DIRS:
            for name in filenames:
                if name.endswith(".js.map"):
                    map_count += 1
                    if len(findings["VIB-07"]) < 5:
                        findings["VIB-07"].append((0, "source map shipped in build output — do not ship source maps to production", os.path.join(dirpath, name)))
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS or d == ".git"]
    if map_count > 5:
        findings["VIB-07"].append((0, f"...and {map_count - 5} more .map files", ""))
    return findings


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Audit a codebase against the greppable checks in the vibecode-security skill."
    )
    parser.add_argument("path", nargs="?", default=".", help="directory to audit (default: current directory)")
    parser.add_argument("--strict", action="store_true", help="warnings also fail the run")
    args = parser.parse_args(argv)

    root = os.path.abspath(args.path)
    if not os.path.isdir(root):
        print(f"not a directory: {root}", file=sys.stderr)
        return 2

    found = {cid: [] for cid in CHECKS}
    for path in walk_source(root):
        text = read_text(path)
        if text is None:
            continue
        rel = os.path.relpath(path, root)
        for cid, fn in CODE_CHECKS.items():
            for line_no, msg, snippet in fn(path, text):
                found[cid].append((rel, line_no, msg, snippet))

    artifacts = artifact_checks(root)
    for cid, items in artifacts.items():
        for line_no, msg, snippet in items:
            found[cid].append((snippet if snippet else root, line_no, msg, ""))

    print(f"vibecode-security audit — {root}\n")
    failed = warned = 0
    for cid in sorted(CHECKS):
        severity, title = CHECKS[cid]
        items = found[cid]
        if not items:
            print(f"PASS  {cid}  {title}")
            continue
        for rel, line_no, msg, snippet in items:
            loc = f"{rel}:{line_no}" if line_no else rel
            print(f"{severity}  {cid}  {loc}  {msg}")
            if snippet:
                print(f"        {snippet[:160]}")
        if severity == "FAIL":
            failed += len(items)
        else:
            warned += len(items)

    print(f"\n{failed} failed, {warned} warnings.")
    print("Not checked here (needs a human): IDOR console test, prompt injection,")
    print("price-from-browser, SSRF allowlist, rate limits — see vibecode-security/SKILL.md.")
    if failed or (args.strict and warned):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
