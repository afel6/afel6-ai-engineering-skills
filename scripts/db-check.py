#!/usr/bin/env python3
"""Scan SQL migration files against the unsafe patterns in the database-design skill.

This is the executable half of the skill: the skill tells you what a safe
migration looks like, this script tests whether the migration files actually
do it. It checks the items that can be found by reading the SQL — the rest
of the skill still needs the manual checks (deploy order, rollback tested,
tested against production-sized data, and whether a DROP was genuinely
preceded by a deprecation).

Usage:
    python3 db-check.py /path/to/your/migrations
    python3 db-check.py /path/to/your/migrations --strict   # warnings also fail
    python3 db-check.py /path/to/your/migrations --json     # machine-readable output
    python3 db-check.py /path/to/your/migrations --no-evidence   # findings without excerpts
    python3 db-check.py /path/to/your/migrations --waivers scripts/waivers.json
    python3 db-check.py --self-test   # check the skill's own example migrations

Exit code 0 means no failing check; 1 means at least one check failed.
With --strict, any warning also fails the run. Exit code 2 means the
input could not be used, with or without --strict, and the run prints
one line on stderr saying so: the path is not a directory or .sql
file; or it holds no readable .sql file (Python and other migration
formats are not read), so nothing was checked; or the scan could not
read part of it, so it gives no verdict — the report over the files
that were read is still printed, but the exit code is 2 even when that
report has failures. A file that is not UTF-8 text (UTF-16, random
bytes) counts as a path the scan could not read. Standard library only.

A finding is a signal to look, not a verdict: read the flagged line before
you fix or waive it. To record a justified exception, put an ignore comment
on the flagged line, for example:
    -- db-check: ignore DB-02
For a longer-lived exception, use a waiver file instead (see
scripts/db-waivers.example.json):
    {"waivers": [{"id": "DB-02", "file": "0007_orders_status_index.sql",
                  "reason": "small table, built in the maintenance window",
                  "owner": "Raouf", "expires": "2027-01-31"}]}
A finding is waived when its check id matches and the waiver's file equals
the finding's path relative to the scanned folder (written with /), and today is on or before the expiry
date. A waiver needs a reason, an owner and an expiry date: one without
all three (an owner or reason of only spaces or invisible characters
counts as none) is skipped with a warning on stderr and waives nothing.
A waived finding is reported as WAIVED and does not fail the run. An
expired waiver is reported normally, with a note that it expired — renew
the waiver with a new expiry date or fix the finding.
A passing scan means only that the implemented checks passed. It is not
proof a migration is safe.

Checks (IDs match the skill's sections):
    DB-01  FAIL  DROP COLUMN / DROP TABLE / DROP SCHEMA / DROP DATABASE /
                  TRUNCATE (destructive); not a DROP TABLE of a table
                  the same file created without IF NOT EXISTS
    DB-02  WARN  CREATE INDEX without CONCURRENTLY (locks out writes)
    DB-03  FAIL  ALTER COLUMN TYPE change (rewrites the table under
                  an ACCESS EXCLUSIVE lock)
    DB-04  FAIL  ADD COLUMN NOT NULL without a DEFAULT (existing rows
                  cannot satisfy it); judged per added column, with or
                  without the word COLUMN. A serial, identity or
                  generated column is filled by PostgreSQL, so it is
                  not a DB-04 (DB-12 still warns of the rewrite)
    DB-05  WARN  CREATE INDEX CONCURRENTLY inside an explicit
                  transaction block (it cannot run in one)
    DB-06  WARN  a value added by ALTER TYPE ADD VALUE is used later in
                  the same explicit transaction (not usable until commit)
    DB-07  WARN  migration file with DDL and no transaction wrapper
    DB-08  WARN  ADD FOREIGN KEY without NOT VALID (validates the
                  whole table under a lock)
    DB-09  FAIL  RENAME COLUMN / RENAME TO on a table (old code still
                  reads the old name)
    DB-10  WARN  SET NOT NULL, or ADD CHECK without NOT VALID (full
                  table scan under an ACCESS EXCLUSIVE lock)
    DB-11  WARN  ADD UNIQUE / PRIMARY KEY without USING INDEX, REINDEX
                  or DROP INDEX without CONCURRENTLY
    DB-12  WARN  VACUUM FULL, CLUSTER, LOCK TABLE, or ADD COLUMN with a
                  volatile default, a serial or identity column, or a
                  generated column (table rewrite or explicit lock)
    DB-13  WARN  UPDATE or DELETE with no WHERE of its own (a WHERE
                  inside a subquery does not count)
    DB-14  WARN  a column named after a table the scanned files create
                  (user_id beside users) with no REFERENCES and no
                  FOREIGN KEY: a pointer the database does not check
DB-02 and DB-08 to DB-13 do not fire on a table the same file creates
(for DB-02: a table or materialized view created before the index): it
has no rows, readers or traffic yet. DB-14 is the only check that
reads across files.

Known limits, stated plainly:
    - DB-01 cannot tell whether a DROP was preceded by a deprecation in
      an earlier release. It flags every destructive drop; confirm the
      deprecation by hand, then waive or ignore it in writing.
    - DB-02 reads one file at a time. It still flags a plain CREATE
      INDEX on a table that an earlier migration file of the same,
      not yet deployed, release created. Use an ignore comment or a
      waiver for that index.
    - DB-07 cannot tell whether the migration runner wraps migrations
      in a transaction (most frameworks do). It flags files with no
      explicit wrapper; confirm the runner's behaviour, then waive it.
    - DB-01 does not read SQL built as text and run with EXECUTE, and
      it does not flag DROP VIEW or DROP MATERIALIZED VIEW.
    - DB-14 matches by name only (<name>_id beside a table <name>,
      <name>s, <name>es or <name>ies). It does not flag a pointer
      named after its role (owner_id, created_by) or one whose table
      is outside the scanned files, and there is no check that a
      foreign key column has an index: migrations do not show which
      columns the application filters or joins on.
    - The lock advice is PostgreSQL's. For SQLite and other engines
      see database-design/references/db-check.md.
    - DB-10 cannot see a validated CHECK (col IS NOT NULL) constraint
      added in an earlier migration, which makes SET NOT NULL cheap.
    - The statement splitter is deliberately simple: it understands
      single-quoted strings, double-quoted identifiers and dollar-quoted
      bodies, and strips line and block comments. SQL that hides a
      keyword inside a comment or an exotic quoted literal can fool it.
"""

import argparse
import json
import os
import pathlib
import re
import sys
import unicodedata
from datetime import date

SQL_EXTS = {".sql"}
SKIP_DIRS = {
    "node_modules", ".git", ".venv", "venv", "__pycache__",
    ".tox", ".pytest_cache", "coverage", ".next", "dist", "build",
}

CHECKS = {
    "DB-01": ("FAIL", "destructive DROP COLUMN / DROP TABLE"),
    "DB-02": ("WARN", "CREATE INDEX without CONCURRENTLY"),
    "DB-03": ("FAIL", "ALTER COLUMN TYPE change rewrites the table"),
    "DB-04": ("FAIL", "ADD COLUMN NOT NULL without a DEFAULT"),
    "DB-05": ("WARN", "CREATE INDEX CONCURRENTLY inside a transaction block"),
    "DB-06": ("WARN", "enum value added and used in the same transaction"),
    "DB-07": ("WARN", "migration file with DDL and no transaction wrapper"),
    "DB-08": ("WARN", "ADD FOREIGN KEY without NOT VALID"),
    "DB-09": ("FAIL", "RENAME of a column or table that old code still reads"),
    "DB-10": ("WARN", "constraint validated by a full table scan under a lock"),
    "DB-11": ("WARN", "index built, rebuilt or dropped under a lock"),
    "DB-12": ("WARN", "table rewrite or explicit table lock"),
    "DB-13": ("WARN", "UPDATE or DELETE with no WHERE"),
    "DB-14": ("WARN", "pointer column with no foreign key"),
}

DDL_KEYWORDS = re.compile(
    r"\b(CREATE|ALTER|DROP|TRUNCATE|COMMENT\s+ON)\b", re.IGNORECASE
)


def _is_e_string(text, i):
    """True when the quote at text[i] opens an E'' string, where a
    backslash escapes the next character (E'it\\'s')."""
    return (i > 0 and text[i - 1] in "Ee"
            and (i < 2 or not (text[i - 2].isalnum() or text[i - 2] in "_$")))


def _quoted_end(text, i):
    """Index just past the quoted text that starts at text[i] (a single
    quote, a double quote or a dollar tag), or len(text) when it never
    closes. Returns None when text[i] opens no quoted text."""
    c = text[i]
    if c == "$":
        m = DOLLAR_TAG_RE.match(text, i)
        if not m:
            return None
        j = text.find(m.group(0), i + len(m.group(0)))
        return len(text) if j == -1 else j + len(m.group(0))
    if c not in "'\"":
        return None
    escapes = c == "'" and _is_e_string(text, i)
    j = i + 1
    while j < len(text):
        if escapes and text[j] == "\\":
            j += 2
            continue
        if text[j] == c:
            if text.startswith(c * 2, j):
                j += 2
                continue
            return j + 1
        j += 1
    return len(text)


def strip_comments(text):
    """Remove -- line comments and /* */ block comments, keeping line numbers.

    Comment characters are replaced with spaces so every surviving
    character keeps its original line and column. Quoted text (strings,
    E'' strings, quoted identifiers and dollar-quoted bodies) is copied
    as it is, so a '--' or '/*' inside a string starts no comment.
    """
    out = []
    i = 0
    n = len(text)
    while i < n:
        end = _quoted_end(text, i) if text[i] in "'\"$" else None
        if end is not None:
            out.append(text[i:end])
            i = end
        elif text.startswith("--", i):
            j = text.find("\n", i)
            if j == -1:
                out.append(" " * (n - i))
                break
            out.append(" " * (j - i))
            i = j
        elif text.startswith("/*", i):
            j = text.find("*/", i + 2)
            if j == -1:
                out.append(" " * (n - i))
                break
            seg = text[i:j + 2]
            out.append("".join("\n" if c == "\n" else " " for c in seg))
            i = j + 2
        else:
            out.append(text[i])
            i += 1
    return "".join(out)


DOLLAR_TAG_RE = re.compile(r"\$[A-Za-z_][A-Za-z0-9_]*\$|\$\$")


def split_statements(text):
    """Split cleaned SQL into (start_line, statement_text) pairs.

    Semicolons inside single-quoted strings, double-quoted identifiers
    and dollar-quoted bodies do not split. Line numbers are 1-based.
    """
    statements = []
    buf = []
    stmt_start_line = 1
    line = 1
    i = 0
    n = len(text)
    in_single = False
    in_double = False
    dollar_tag = None
    while i < n:
        c = text[i]
        if c == "\n":
            line += 1
        if dollar_tag is not None:
            if text.startswith(dollar_tag, i):
                buf.append(dollar_tag)
                i += len(dollar_tag)
                dollar_tag = None
                continue
            buf.append(c)
            i += 1
            continue
        if in_single:
            buf.append(c)
            if in_single == "e" and c == "\\" and i + 1 < n:
                buf.append(text[i + 1])
                line += text[i + 1] == "\n"
                i += 2
                continue
            if c == "'":
                if text.startswith("''", i):
                    buf.append("'")
                    i += 2
                    continue
                in_single = False
            i += 1
            continue
        if in_double:
            buf.append(c)
            if c == '"':
                if text.startswith('""', i):
                    buf.append('"')
                    i += 2
                    continue
                in_double = False
            i += 1
            continue
        m = DOLLAR_TAG_RE.match(text, i) if c == "$" else None
        if m:
            if not buf:
                stmt_start_line = line
            dollar_tag = m.group(0)
            buf.append(dollar_tag)
            i += len(dollar_tag)
            continue
        if c == "'":
            if not buf:
                stmt_start_line = line
            in_single = "e" if _is_e_string(text, i) else True
            buf.append(c)
            i += 1
            continue
        if c == '"':
            if not buf:
                stmt_start_line = line
            in_double = True
            buf.append(c)
            i += 1
            continue
        if c == ";":
            buf.append(c)
            stmt = "".join(buf).strip()
            if stmt:
                statements.append((stmt_start_line, stmt))
            buf = []
            stmt_start_line = line
            i += 1
            continue
        if not buf and c in " \t\r\n":
            # Leading whitespace is not part of the statement: skipping it
            # keeps buf empty so the first real character sets the start line.
            i += 1
            continue
        if not buf:
            stmt_start_line = line
        buf.append(c)
        i += 1
    stmt = "".join(buf).strip()
    if stmt:
        statements.append((stmt_start_line, stmt))
    return statements


def blank_literals(stmt):
    """Blank the contents of single-quoted strings and double-quoted identifiers.

    Keywords inside a string literal are data, not SQL: an INSERT of the
    text 'never DROP TABLE users' must not trip the DROP check. Positions
    are preserved (contents become spaces) so line numbers stay valid.
    Dollar-quoted bodies are left intact: they contain real SQL.
    """
    out = []
    i = 0
    n = len(stmt)
    while i < n:
        c = stmt[i]
        if c == "'":
            out.append(c)
            i += 1
            while i < n:
                if stmt[i] == "'":
                    if stmt.startswith("''", i):
                        out.append("  ")
                        i += 2
                        continue
                    out.append("'")
                    i += 1
                    break
                out.append(" " if stmt[i] != "\n" else "\n")
                i += 1
            continue
        if c == '"':
            out.append(c)
            i += 1
            while i < n:
                if stmt[i] == '"':
                    if stmt.startswith('""', i):
                        out.append("  ")
                        i += 2
                        continue
                    out.append('"')
                    i += 1
                    break
                out.append(" " if stmt[i] != "\n" else "\n")
                i += 1
            continue
        out.append(c)
        i += 1
    return "".join(out)


def ignored(lines, line_no, check_id):
    """True when the flagged line carries an ignore comment for this check."""
    if 1 <= line_no <= len(lines):
        return f"db-check: ignore {check_id}" in lines[line_no - 1]
    return False


def check_db01(line_no, stmt, lines):
    findings = []
    m = re.search(r"\bDROP\s+(COLUMN|TABLE)\b", stmt, re.IGNORECASE)
    if not m:
        m = re.search(
            r"\bALTER\s+TABLE\b[^;]*\bDROP\s+(?:IF\s+EXISTS\s+)?(?!CONSTRAINT\b|DEFAULT\b|NOT\s+NULL\b|IDENTITY\b|EXPRESSION\b|INDEX\b|KEY\b|FOREIGN\s+KEY\b|PRIMARY\s+KEY\b|CHECK\b|PARTITION\b)((?:[^\W\d]|\")[\w$\"]*)",
            stmt,
            re.IGNORECASE | re.DOTALL,
        )
        kind = "COLUMN"
    else:
        kind = m.group(1).upper()
    wide = re.match(r"\s*(TRUNCATE)\b", stmt, re.IGNORECASE) \
        or re.search(r"\bDROP\s+(SCHEMA|DATABASE)\b", stmt, re.IGNORECASE)
    if wide and not m and not ignored(lines, line_no, "DB-01"):
        what = wide.group(1).upper()
        findings.append((
            "DB-01",
            line_no,
            (f"TRUNCATE in a migration deletes every row and cannot be undone by the next "
             "deploy" if what == "TRUNCATE" else f"destructive DROP {what} in a migration")
            + " - confirm nothing still reads the data, and ship it as its own deploy "
            "after the old code is gone",
            stmt.strip().splitlines()[0].strip()[:160] if stmt.strip() else "",
        ))
    if m and not ignored(lines, line_no, "DB-01"):
        findings.append((
            "DB-01",
            line_no,
            f"destructive DROP {kind} in a migration — confirm the column "
            "or table was deprecated and unused in a prior release, and ship the "
            "drop in a separate deploy after the old code is gone",
            stmt.splitlines()[0].strip()[:160] if stmt else "",
        ))
    return findings


def check_db02(line_no, stmt, lines):
    findings = []
    m = re.search(r"\bCREATE\s+(UNIQUE\s+)?INDEX\s+(?!CONCURRENTLY\b)", stmt, re.IGNORECASE)
    if m and not ignored(lines, line_no, "DB-02"):
        findings.append((
            "DB-02",
            line_no,
            "CREATE INDEX without CONCURRENTLY locks out writes for the whole "
            "build — use CREATE INDEX CONCURRENTLY, which takes two scans and "
            "no write lock",
            stmt.splitlines()[0].strip()[:160] if stmt else "",
        ))
    return findings


def check_db03(line_no, stmt, lines):
    findings = []
    # The keyword must sit right after the column name: ALTER COLUMN
    # type SET DEFAULT ... changes a default on a column named "type",
    # not a type. COLUMN is optional in PostgreSQL.
    if re.search(
        r"\bALTER\s+TABLE\b.*?\bALTER\s+(?:COLUMN\s+)?(?!COLUMN\b)" + IDENT
        + r"\s+(?:SET\s+DATA\s+)?TYPE\b",
        stmt, re.IGNORECASE | re.DOTALL,
    ) and not ignored(lines, line_no, "DB-03"):
        findings.append((
            "DB-03",
            line_no,
            "ALTER COLUMN TYPE rewrites the whole table under an ACCESS EXCLUSIVE "
            "lock — use expand and contract instead: add the new column, "
            "backfill, switch readers, drop the old one",
            stmt.splitlines()[0].strip()[:160] if stmt else "",
        ))
    return findings


IDENT = r'(?:"[^"]*"|[^\W\d][\w$]*)'
QNAME = IDENT + r"(?:\s*\.\s*" + IDENT + r")*"
ALTER_TABLE_RE = re.compile(
    r"\s*ALTER\s+TABLE\s+(?:IF\s+EXISTS\s+)?(?:ONLY\s+)?(" + QNAME + r")\s*\*?\s*(.*)\Z",
    re.IGNORECASE | re.DOTALL)
ADD_COLUMN_RE = re.compile(
    r"\s*ADD\s+(?:COLUMN\s+)?(?:IF\s+NOT\s+EXISTS\s+)?"
    r"(?!(?:COLUMN|CONSTRAINT|CHECK|UNIQUE|PRIMARY|FOREIGN|EXCLUDE|NOT)\b)" + IDENT + r"\s+\S",
    re.IGNORECASE)


def split_actions(text):
    """Split the action list of one ALTER TABLE on its top-level commas."""
    parts, depth, start = [], 0, 0
    for i, ch in enumerate(text):
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        elif ch == "," and depth == 0:
            parts.append(text[start:i])
            start = i + 1
    parts.append(text[start:])
    return parts


def alter_table_actions(stmt):
    """(table name as written, [actions]) for an ALTER TABLE statement, else None."""
    m = ALTER_TABLE_RE.match(stmt)
    if not m:
        return None
    return m.group(1), split_actions(m.group(2))


# A DEFAULT that gives existing rows a value. DEFAULT NULL, DEFAULT
# NULL::type and DEFAULT (NULL) give them none, so NOT NULL still fails.
REAL_DEFAULT_RE = re.compile(r"\bDEFAULT\s+(?!\(*\s*NULL\b)", re.IGNORECASE)

# A column PostgreSQL fills for every existing row as it is added: a
# serial type (its sequence is the default), an identity column, or a
# stored generated column. NOT NULL on it needs no DEFAULT. The serial
# type is read where the type stands, right after the column name, so a
# column merely named serial_no is not one.
SERIAL_ADD_RE = re.compile(
    r"\s*ADD\s+(?:COLUMN\s+)?(?:IF\s+NOT\s+EXISTS\s+)?(?!COLUMN\b)" + IDENT
    + r"\s+(?:small|big)?serial\b",
    re.IGNORECASE)
GENERATED_RE = re.compile(r"\bGENERATED\s+(?:ALWAYS|BY\s+DEFAULT)\s+AS\b", re.IGNORECASE)


def _fills_rows(action):
    """True when the added column gets a value for every existing row."""
    return bool(REAL_DEFAULT_RE.search(action) or SERIAL_ADD_RE.match(action)
                or GENERATED_RE.search(action))


def check_db04(line_no, stmt, lines):
    findings = []
    parsed = alter_table_actions(stmt)
    if parsed:
        # One ALTER TABLE can add several columns: judge each one, so a
        # DEFAULT on the first does not excuse a NOT NULL on the second.
        hit = any(
            ADD_COLUMN_RE.match(action)
            and re.search(r"\bNOT\s+NULL\b", action, re.IGNORECASE)
            and not _fills_rows(action)
            for action in parsed[1])
    else:
        hit = (re.search(r"\bADD\s+COLUMN\b", stmt, re.IGNORECASE)
               and re.search(r"\bNOT\s+NULL\b", stmt, re.IGNORECASE)
               and not _fills_rows(stmt))
    if hit and not ignored(lines, line_no, "DB-04"):
        findings.append((
            "DB-04",
            line_no,
            "ADD COLUMN NOT NULL without a DEFAULT fails on existing rows — "
            "add the column nullable with a default, backfill, then add the "
            "NOT NULL constraint",
            stmt.splitlines()[0].strip()[:160] if stmt else "",
        ))
    return findings


def check_db05(line_no, stmt, lines, has_begin):
    findings = []
    if (
        has_begin
        and re.search(r"\bCREATE\s+(UNIQUE\s+)?INDEX\s+CONCURRENTLY\b", stmt, re.IGNORECASE)
        and not ignored(lines, line_no, "DB-05")
    ):
        findings.append((
            "DB-05",
            line_no,
            "CREATE INDEX CONCURRENTLY cannot run inside a transaction block — "
            "split it into its own migration outside a transaction, or remove "
            "the BEGIN wrapper",
            stmt.splitlines()[0].strip()[:160] if stmt else "",
        ))
    return findings


ADD_VALUE_RE = re.compile(
    r"\bALTER\s+TYPE\s+[^;']*?\bADD\s+VALUE\s+(?:IF\s+NOT\s+EXISTS\s+)?('(?:[^']|'')*')",
    re.IGNORECASE,
)
TX_OPEN_RE = re.compile(r"\s*(BEGIN|START\s+TRANSACTION)\b", re.IGNORECASE)
TX_CLOSE_RE = re.compile(r"\s*(COMMIT|END|ROLLBACK)\b(?!\s+TO\b)", re.IGNORECASE)


def check_db06(statements, lines):
    """Flag the first use of an enum value in the transaction that added it."""
    findings = []
    added = {}  # quoted literal -> line of its ADD VALUE, open transaction only
    in_tx = False
    for line_no, stmt in statements:
        code = blank_literals(stmt)
        if TX_OPEN_RE.match(code) or TX_CLOSE_RE.match(code):
            in_tx, added = bool(TX_OPEN_RE.match(code)), {}
        elif in_tx:
            for literal, add_line in added.items():
                skip = ignored(lines, line_no, "DB-06") or ignored(lines, add_line, "DB-06")
                if literal in stmt and not skip:
                    findings.append((
                        "DB-06",
                        line_no,
                        f"enum value {literal} added by ALTER TYPE ADD VALUE on line "
                        f"{add_line} is used in the same transaction — it cannot be "
                        "used until the transaction commits; move the use into a "
                        "later migration, or commit before using it",
                        stmt.splitlines()[0].strip()[:160],
                    ))
            added = {k: v for k, v in added.items() if k not in stmt}
            m = ADD_VALUE_RE.search(stmt)
            added = {**added, m.group(1): line_no} if m else added
    return findings


def check_db08(line_no, stmt, lines):
    findings = []
    if (
        (
            re.search(r"\bADD\b.*\bFOREIGN\s+KEY\b", stmt, re.IGNORECASE | re.DOTALL)
            or re.search(r"\bALTER\s+TABLE\b.*\bADD\b.*\bREFERENCES\b", stmt, re.IGNORECASE | re.DOTALL)
        )
        and not re.search(r"\bNOT\s+VALID\b", stmt, re.IGNORECASE)
        and not ignored(lines, line_no, "DB-08")
    ):
        findings.append((
            "DB-08",
            line_no,
            "ADD FOREIGN KEY / inline REFERENCES without NOT VALID validates the whole table under "
            "a lock — add it as NOT VALID, then run VALIDATE CONSTRAINT "
            "separately",
            stmt.splitlines()[0].strip()[:160] if stmt else "",
        ))
    return findings


def table_key(name):
    """A table name for comparison: unquoted, lower case, without its schema."""
    return name.split(".")[-1].strip().strip('"').lower()


CREATE_TABLE_RE = re.compile(
    r"\s*CREATE\s+(?:(?:GLOBAL|LOCAL)\s+)?(?:TEMP(?:ORARY)?\s+|UNLOGGED\s+)?TABLE\s+"
    r"(?:IF\s+NOT\s+EXISTS\s+)?(" + QNAME + r")", re.IGNORECASE)
# The table a plain CREATE INDEX builds on: CREATE [UNIQUE] INDEX
# [IF NOT EXISTS] [name] ON [ONLY] table.
CREATE_INDEX_ON_RE = re.compile(
    r"\s*CREATE\s+(?:UNIQUE\s+)?INDEX\s+(?:IF\s+NOT\s+EXISTS\s+)?(?:" + IDENT + r"\s+)?"
    r"ON\s+(?:ONLY\s+)?(" + QNAME + r")", re.IGNORECASE)
CREATE_MATVIEW_RE = re.compile(
    r"\s*CREATE\s+MATERIALIZED\s+VIEW\s+(?:IF\s+NOT\s+EXISTS\s+)?(" + QNAME + r")", re.IGNORECASE)
DROP_TABLE_RE = re.compile(r"\s*DROP\s+TABLE\s+(?:IF\s+EXISTS\s+)?(.*?)\s*(?:CASCADE|RESTRICT)?\s*;?\s*\Z",
                           re.IGNORECASE | re.DOTALL)
WRITE_RE = re.compile(r"\s*(UPDATE|DELETE\s+FROM)\s+(?:ONLY\s+)?(" + QNAME + r")", re.IGNORECASE)
VOLATILE_DEFAULT_RE = re.compile(
    r"\bDEFAULT\b[^,]*\b(gen_random_uuid|uuid_generate_v\w+|random|clock_timestamp|timeofday|nextval)\s*\(",
    re.IGNORECASE | re.DOTALL)
QUIET_LOCK_RE = re.compile(r"\bIN\s+(ACCESS\s+SHARE|ROW\s+SHARE|ROW\s+EXCLUSIVE)\s+MODE\b", re.IGNORECASE)


def outside_parens(text):
    """The text with every parenthesised group blanked: what is left is
    the statement's own clauses, not those of its subqueries."""
    out, depth = [], 0
    for ch in text:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        elif depth == 0:
            out.append(ch)
            continue
        out.append(" ")
    return "".join(out)


def split_spans(text, start, end):
    """(start, end) of each top-level comma-separated part of text[start:end]."""
    spans, depth, begin = [], 0, start
    for i in range(start, end):
        ch = text[i]
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth = max(0, depth - 1)
        elif ch == "," and depth == 0:
            spans.append((begin, i))
            begin = i + 1
    spans.append((begin, end))
    return spans


def ident_key(name):
    return name.strip().strip('"').lower()


TABLE_CONSTRAINT_RE = re.compile(r"\s*(?:CONSTRAINT|PRIMARY|UNIQUE|CHECK|FOREIGN|EXCLUDE|LIKE)\b", re.IGNORECASE)
FOREIGN_KEY_COLS_RE = re.compile(
    r"\s*(?:ADD\s+)?(?:CONSTRAINT\s+" + IDENT + r"\s+)?FOREIGN\s+KEY\s*\(([^)]*)\)", re.IGNORECASE)
ADD_COLUMN_NAME_RE = re.compile(
    r"\s*ADD\s+(?:COLUMN\s+)?(?:IF\s+NOT\s+EXISTS\s+)?(" + IDENT + r")", re.IGNORECASE)
TEMP_TABLE_RE = re.compile(r"\s*CREATE\s+(?:(?:GLOBAL|LOCAL)\s+)?TEMP(?:ORARY)?\b", re.IGNORECASE)
IF_NOT_EXISTS_RE = re.compile(r"\bTABLE\s+IF\s+NOT\s+EXISTS\b", re.IGNORECASE)


def new_schema():
    """What DB-14 needs from every scanned file: the tables created, the
    *_id columns with no reference, and the columns a foreign key covers."""
    return {"tables": set(), "columns": [], "fks": set()}


def collect_schema(schema, rel, line_no, code, raw, lines):
    """Record the schema facts of one statement for DB-14.

    code is the statement with literals blanked, raw the same statement
    as written (same positions).
    """
    def note_column(table, name_start, name_end, part_code):
        col = ident_key(raw[name_start:name_end])
        if re.search(r"\bREFERENCES\b", part_code, re.IGNORECASE):
            schema["fks"].add((table, col))
        elif col.endswith("_id") and len(col) > 3:
            col_line = line_no + code.count("\n", 0, name_start)
            if not ignored(lines, col_line, "DB-14") and not ignored(lines, line_no, "DB-14"):
                shown = lines[col_line - 1].strip()[:160] if 1 <= col_line <= len(lines) else ""
                schema["columns"].append((table, col, rel, col_line, shown))

    def note_foreign_key(table, part_start, part_code):
        m = FOREIGN_KEY_COLS_RE.match(part_code)
        if m:
            for name in raw[part_start + m.start(1):part_start + m.end(1)].split(","):
                schema["fks"].add((table, ident_key(name)))
        return bool(m)

    made = CREATE_TABLE_RE.match(code)
    if made:
        if TEMP_TABLE_RE.match(code):
            return
        table = table_key(raw[made.start(1):made.end(1)])
        schema["tables"].add(table)
        open_at = made.end() + len(code[made.end():]) - len(code[made.end():].lstrip())
        if open_at >= len(code) or code[open_at] != "(":
            return  # CREATE TABLE ... AS, PARTITION OF: no column list to read
        depth, close_at = 0, len(code)
        for i in range(open_at, len(code)):
            if code[i] == "(":
                depth += 1
            elif code[i] == ")":
                depth -= 1
                if depth == 0:
                    close_at = i
                    break
        for start, end in split_spans(code, open_at + 1, close_at):
            part = code[start:end]
            if TABLE_CONSTRAINT_RE.match(part):
                note_foreign_key(table, start, part)
                continue
            m = re.match(r"\s*(" + IDENT + r")", part)
            if m:
                note_column(table, start + m.start(1), start + m.end(1), part)
        return
    m = ALTER_TABLE_RE.match(code)
    if m:
        table = table_key(raw[m.start(1):m.end(1)])
        for start, end in split_spans(code, m.start(2), m.end(2)):
            part = code[start:end]
            if note_foreign_key(table, start, part):
                continue
            if ADD_COLUMN_RE.match(part):
                name = ADD_COLUMN_NAME_RE.match(part)
                note_column(table, start + name.start(1), start + name.end(1), part)


def check_db14(schema):
    """DB-14 over every scanned file: a column named after a table that
    the scanned migrations create (user_id beside users) with no inline
    REFERENCES and no FOREIGN KEY anywhere in the scanned files.

    The name match is deliberately narrow. A column whose name matches
    no scanned table (entity_id, owner_id, stripe_customer_id) is not
    flagged: the script cannot tell a pointer from an outside id.
    """
    findings = []
    for table, col, rel, line_no, shown in schema["columns"]:
        if (table, col) in schema["fks"]:
            continue
        stem = col[:-3]
        names = [stem, stem + "s", stem + "es"] + ([stem[:-1] + "ies"] if stem.endswith("y") else [])
        if table in names:
            continue  # the table's own key, named after the table
        target = next((n for n in names if n in schema["tables"]), None)
        if target is None:
            continue
        findings.append((rel, line_no,
                         f"column {table}.{col} is named after table {target} but has no REFERENCES and no "
                         "FOREIGN KEY, so the database does not check the pointer - add the foreign key "
                         "(on a live table: NOT VALID, then VALIDATE CONSTRAINT), or state why not in an "
                         "ignore comment or a waiver", shown))
    return findings


def check_lock_rules(line_no, stmt, raw, lines, created):
    """DB-09 to DB-13: renames, validation scans, index work under a
    lock, rewrites and whole-table writes.

    stmt is the statement with literals blanked, raw the same statement
    as written (same positions). created holds the tables this file has
    created so far: a table that did not exist before the migration has
    no rows to scan, no readers to break and no traffic to block, so
    these rules do not fire on it.
    """
    findings = []
    first = stmt.strip().splitlines()[0].strip()[:160] if stmt.strip() else ""

    def add(check_id, message):
        if not ignored(lines, line_no, check_id):
            findings.append((check_id, line_no, message, first))

    parsed = alter_table_actions(stmt)
    if parsed:
        m = ALTER_TABLE_RE.match(stmt)
        if table_key(raw[m.start(1):m.end(1)]) in created:
            return findings
        for action in parsed[1]:
            if re.match(r"\s*RENAME\s+(?!CONSTRAINT\b)", action, re.IGNORECASE):
                add("DB-09", "RENAME breaks every instance of the old code still reading the old "
                    "name - add the new column or a view, write to both, switch readers, "
                    "then drop the old name in a later deploy")
            if re.match(r"\s*ALTER\s+(?:COLUMN\s+)?(?!COLUMN\b)" + IDENT + r"\s+SET\s+NOT\s+NULL\b",
                        action, re.IGNORECASE):
                add("DB-10", "SET NOT NULL scans the whole table under an ACCESS EXCLUSIVE lock - "
                    "add CHECK (col IS NOT NULL) NOT VALID, VALIDATE CONSTRAINT it, then SET NOT "
                    "NULL (PostgreSQL 12 and later skip the scan when that constraint is valid)")
            if re.match(r"\s*ADD\s+(?:CONSTRAINT\s+" + IDENT + r"\s+)?CHECK\b", action, re.IGNORECASE) \
                    and not re.search(r"\bNOT\s+VALID\b", action, re.IGNORECASE):
                add("DB-10", "ADD CHECK without NOT VALID scans the whole table under an ACCESS "
                    "EXCLUSIVE lock - add it as NOT VALID, then run VALIDATE CONSTRAINT separately")
            if re.match(r"\s*ADD\s+(?:CONSTRAINT\s+" + IDENT + r"\s+)?(?:UNIQUE|PRIMARY\s+KEY)\b",
                        action, re.IGNORECASE) \
                    and not re.search(r"\bUSING\s+INDEX\b", action, re.IGNORECASE):
                add("DB-11", "ADD UNIQUE / PRIMARY KEY builds its index while the table is locked "
                    "against writes - build the index with CREATE UNIQUE INDEX CONCURRENTLY "
                    "first, then attach it with ADD CONSTRAINT ... USING INDEX")
            if ADD_COLUMN_RE.match(action) and (
                    VOLATILE_DEFAULT_RE.search(action)
                    or re.search(r"\b(?:small|big)?serial\b|\bGENERATED\s+(?:ALWAYS|BY\s+DEFAULT)\s+AS\b",
                                 action, re.IGNORECASE)):
                add("DB-12", "ADD COLUMN with a volatile default, a serial or identity column, or "
                    "a stored generated column rewrites the whole table under an ACCESS EXCLUSIVE "
                    "lock - add the column nullable, backfill in batches, then add the default")
        return findings
    if re.match(r"\s*DROP\s+INDEX\s+(?!CONCURRENTLY\b)", stmt, re.IGNORECASE):
        add("DB-11", "DROP INDEX without CONCURRENTLY takes an ACCESS EXCLUSIVE lock on the table - "
            "use DROP INDEX CONCURRENTLY in a migration of its own, outside a transaction")
    if re.match(r"\s*REINDEX\b", stmt, re.IGNORECASE) and not re.search(r"\bCONCURRENTLY\b", stmt, re.IGNORECASE):
        add("DB-11", "REINDEX without CONCURRENTLY blocks writes to the table for the whole "
            "rebuild - use REINDEX ... CONCURRENTLY, outside a transaction")
    if re.match(r"\s*VACUUM\b[^;]*\bFULL\b", stmt, re.IGNORECASE) or re.match(r"\s*CLUSTER\b", stmt, re.IGNORECASE):
        add("DB-12", "VACUUM FULL / CLUSTER rewrites the whole table under an ACCESS EXCLUSIVE "
            "lock - it does not belong in a migration; schedule it in a maintenance window")
    if re.match(r"\s*LOCK\s+(?:TABLE\s+)?", stmt, re.IGNORECASE) and not QUIET_LOCK_RE.search(stmt):
        add("DB-12", "explicit LOCK TABLE blocks other sessions until the transaction ends - "
            "keep the transaction short, set lock_timeout, or work in batches without the lock")
    m = WRITE_RE.match(stmt)
    # Only a WHERE of the statement itself limits the rows it touches; a
    # WHERE inside a subquery does not.
    if m and not re.search(r"\bWHERE\b", outside_parens(stmt), re.IGNORECASE) \
            and table_key(raw[m.start(2):m.end(2)]) not in created:
        verb = "UPDATE" if m.group(1).upper() == "UPDATE" else "DELETE"
        add("DB-13", f"{verb} with no WHERE touches every row in one transaction - add the WHERE, "
            "or backfill in batches so locks and WAL stay small")
    return findings


STATEMENT_CHECKS = (
    check_db01,
    check_db02,
    check_db03,
    check_db04,
    check_db08,
)


def scan_file(path, rel, schema=None):
    """Return (findings, has_ddl, has_begin) for one .sql file.

    schema, when given, collects the facts DB-14 needs across files.
    """
    # A file that is not UTF-8 text (permission denied, UTF-16, random
    # bytes; a NUL marks UTF-16 without a BOM) is counted and named as
    # unreadable, never skipped in silence.
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            raw = f.read()
    except (OSError, UnicodeDecodeError):
        return None
    if "\x00" in raw:
        return None
    lines = raw.splitlines()
    cleaned = strip_comments(raw)
    statements = split_statements(cleaned)
    found = {cid: [] for cid in CHECKS}
    has_ddl, first_ddl_line = False, 0
    # First pass: an explicit transaction wrapper anywhere in the file
    # applies to every statement in it, whatever the order.
    has_begin = any(TX_OPEN_RE.match(blank_literals(stmt)) for _, stmt in statements)
    created = set()
    # Tables this file made new (no IF NOT EXISTS, or temporary): only
    # these are safe to drop again without a look (DB-01).
    fresh = set()
    for line_no, stmt in statements:
        code = blank_literals(stmt)
        if DDL_KEYWORDS.search(code) and not has_ddl:
            has_ddl, first_ddl_line = True, line_no
        results = [r for fn in STATEMENT_CHECKS for r in fn(line_no, code, lines)]
        if schema is not None:
            collect_schema(schema, rel, line_no, code, stmt, lines)
        dropped = DROP_TABLE_RE.match(code)
        if dropped:
            names = {table_key(n) for n in stmt[dropped.start(1):dropped.end(1)].split(",")}
            if names and names <= fresh:
                # DB-01: a table this file created holds nothing that
                # existed before the migration, so dropping it loses nothing.
                results = [r for r in results if r[0] != "DB-01"]
                fresh -= names
                created -= names
        altered = ALTER_TABLE_RE.match(code)
        if altered and table_key(stmt[altered.start(1):altered.end(1)]) in created:
            # DB-08: a foreign key added to a table this file created has
            # no rows to validate (the shape pg_dump writes).
            results = [r for r in results if r[0] != "DB-08"]
        on = CREATE_INDEX_ON_RE.match(code)
        if on and table_key(stmt[on.start(1):on.end(1)]) in created:
            # DB-02: an index on a table this file created earlier builds on
            # a table with no rows and no writers, so there is nothing to
            # lock out, and CONCURRENTLY could not run inside the file's
            # transaction anyway (DB-05).
            results = [r for r in results if r[0] != "DB-02"]
        results += check_lock_rules(line_no, code, stmt, lines, created)
        made = CREATE_TABLE_RE.match(code)
        if made:
            created.add(table_key(stmt[made.start(1):made.end(1)]))
            if TEMP_TABLE_RE.match(code) or not IF_NOT_EXISTS_RE.search(code[:made.start(1)]):
                fresh.add(table_key(stmt[made.start(1):made.end(1)]))
        made = CREATE_MATVIEW_RE.match(code)
        if made:
            # DB-02: a materialized view this file created has no readers
            # yet, so its index (REFRESH ... CONCURRENTLY needs a unique
            # one) locks nobody out.
            created.add(table_key(stmt[made.start(1):made.end(1)]))
        for cid, f_line, msg, snippet in results + check_db05(line_no, code, lines, has_begin):
            found[cid].append((rel, f_line, msg, snippet))
    for cid, f_line, msg, snippet in check_db06(statements, lines):
        found[cid].append((rel, f_line, msg, snippet))
    if has_ddl and not has_begin and not ignored(lines, first_ddl_line, "DB-07"):
        # A file that must run outside a transaction by design, such as one
        # holding only a CREATE INDEX CONCURRENTLY, is exempt: flagging it
        # for having no wrapper would push the reader toward adding a BEGIN
        # that DB-05 then flags.
        ddl_stmts = [blank_literals(stmt) for _, stmt in statements if DDL_KEYWORDS.search(blank_literals(stmt))]
        must_run_outside_tx = bool(ddl_stmts) and all(
            re.search(r"\b(?:CREATE\s+(?:UNIQUE\s+)?INDEX|DROP\s+INDEX)\s+CONCURRENTLY\b", s, re.IGNORECASE)
            or re.search(r"\bREINDEX\b[^;]*\bCONCURRENTLY\b", s, re.IGNORECASE)
            for s in ddl_stmts
        )
        if not must_run_outside_tx:
            found["DB-07"].append((
                rel,
                first_ddl_line,
                "migration file contains DDL and no transaction wrapper — confirm the "
                "migration runner wraps migrations in a transaction, or add BEGIN and "
                "COMMIT, so a failure rolls the whole migration back",
                lines[first_ddl_line - 1].strip()[:160] if lines else "",
            ))
    return found, has_ddl, has_begin


def _report_path(path, root):
    """Path relative to the scanned folder, with / on every OS."""
    return pathlib.PurePath(os.path.relpath(path, root)).as_posix()


def walk_sql(root, traversal_errors):
    """Yield .sql files, skipping vendored dirs, recording traversal gaps."""
    root_real = os.path.realpath(root)

    def on_error(exc):
        traversal_errors.setdefault(
            _report_path(getattr(exc, "filename", root), root), str(exc)
        )

    for dirpath, dirnames, filenames in os.walk(root, onerror=on_error):
        flagged_dirs, flagged_files = set(), set()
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
        dirnames[:] = [d for d in dirnames if d not in flagged_dirs and d not in SKIP_DIRS]
        filenames[:] = [f for f in filenames if f not in flagged_files]
        for name in filenames:
            if os.path.splitext(name)[1].lower() in SQL_EXTS:
                yield os.path.join(dirpath, name)


def _visible(text):
    """text without invisible format characters (zero-width space, byte
    order mark and the like) and surrounding whitespace."""
    return "".join(ch for ch in text if unicodedata.category(ch) != "Cf").strip()


def load_waivers(path):
    """Load a waiver file. Returns a list of waiver dicts.

    A waiver without a valid expiry date, an id, a non-empty string
    file, or a reason and an owner that show text once spaces and
    invisible characters are removed is skipped with a warning on
    stderr; backslashes in file become /.
    """
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            data = json.load(f)
        entries = data.get("waivers", []) if isinstance(data, dict) else None
        if not isinstance(entries, list):
            raise ValueError("expected an object with a waivers list")
    except (OSError, ValueError, RecursionError) as exc:  # includes UnicodeDecodeError, JSONDecodeError
        print(f"cannot read waivers file {path}: {exc}", file=sys.stderr)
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
        if not all(isinstance(w.get(key), str) and _visible(w[key]) for key in ("reason", "owner")):
            print(f"warning: skipping waiver without a reason and an owner (both must be non-empty text): {w}",
                  file=sys.stderr)
            continue
        waivers.append(
            {**w, "file": wfile.replace("\\", "/"), "expires_date": expires_date}
        )
    return waivers


def apply_waivers(found, waivers):
    """Split findings into active, waived and expired-waiver notes.

    A finding is waived when a waiver's id matches and its file equals the
    finding's path relative to the scanned folder (written with /).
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


def split_message(msg):
    """(what is wrong, what to do) for --json. A finding message joins the
    two with a dash: " — " in DB-01 to DB-08, " - " in the later checks."""
    sep = " \u2014 " if " \u2014 " in msg else " - "
    message, _, remediation = msg.partition(sep)
    return message, remediation


def _self_test_finding(cid, passed, ok_message, ok_evidence, fail_message, fail_fix):
    return {
        "id": cid,
        "severity": "PASS" if passed else "FAIL",
        "file": "self-test",
        "line": 0,
        "message": ok_message if passed else fail_message,
        "evidence": ok_evidence if passed else "",
        "remediation": "No action." if passed else fail_fix,
    }


def self_test():
    """Check the skill's own example migrations.

    A safe migration (an additive nullable column inside a transaction)
    must produce no findings. An unsafe migration (a DROP COLUMN and a
    plain CREATE INDEX with no transaction wrapper) must fail DB-01.
    Returns (findings, failed, warned).
    """
    import tempfile

    findings = []
    safe = "BEGIN;\nALTER TABLE orders ADD COLUMN notes text;\nCOMMIT;\n"
    unsafe = ("ALTER TABLE orders DROP COLUMN legacy_code;\n"
              "CREATE INDEX idx_orders_email ON orders (email);\n")
    with tempfile.TemporaryDirectory() as root:
        safe_path = os.path.join(root, "0001_safe.sql")
        unsafe_path = os.path.join(root, "0002_unsafe.sql")
        with open(safe_path, "w", encoding="utf-8") as f:
            f.write(safe)
        with open(unsafe_path, "w", encoding="utf-8") as f:
            f.write(unsafe)
        safe_found, _, _ = scan_file(safe_path, "0001_safe.sql")
        unsafe_found, _, _ = scan_file(unsafe_path, "0002_unsafe.sql")
    safe_n = sum(len(v) for v in safe_found.values())
    findings.append(_self_test_finding(
        "DB-S1",
        safe_n == 0,
        "the skill's safe example migration produces no findings",
        "BEGIN, ADD COLUMN notes text, COMMIT",
        f"the skill's safe example migration should be clean, but produced {safe_n} findings",
        "Fix the checks in this script, or fix the example migration in the skill.",
    ))
    findings.append(_self_test_finding(
        "DB-S2",
        bool(unsafe_found.get("DB-01")),
        "the unsafe example migration fails DB-01 (DROP COLUMN)",
        "ALTER TABLE orders DROP COLUMN legacy_code",
        "the unsafe example migration did not fail DB-01",
        "Fix the DB-01 check in this script.",
    ))
    failed = sum(1 for f in findings if f["severity"] == "FAIL")
    warned = sum(1 for f in findings if f["severity"] == "WARN")
    return findings, failed, warned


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
        description="Scan SQL migration files against the unsafe patterns in the database-design skill."
    )
    parser.add_argument("path", nargs="?", default=".", help="directory of .sql migrations, or a single .sql file (default: current directory)")
    parser.add_argument("--strict", action="store_true", help="warnings also fail the run")
    parser.add_argument("--json", action="store_true", help="print findings as JSON instead of text")
    parser.add_argument("--no-evidence", action="store_true", help="omit evidence excerpts from text and JSON output")
    parser.add_argument("--waivers", metavar="FILE", default=None, help="JSON waiver file (see scripts/db-waivers.example.json)")
    parser.add_argument("--self-test", action="store_true", help="check the skill's own example migrations")
    args = parser.parse_args(argv)

    if args.self_test:
        findings, failed, warned = self_test()
        if args.json:
            print(json.dumps({"findings": findings, "failed": failed, "warnings": warned}, indent=2))
        else:
            for f in findings:
                loc = f["file"] if f["line"] == 0 else f"{f['file']}:{f['line']}"
                print(f"{f['severity']}  {f['id']}  {loc}  {f['message']}")
                if f["evidence"]:
                    print(f"        {f['evidence'][:200]}")
        return 1 if failed or (args.strict and warned) else 0

    root = os.path.abspath(args.path)
    if os.path.isfile(root) and os.path.splitext(root)[1].lower() in SQL_EXTS:
        files = [root]
        scan_root = os.path.dirname(root) or "."
    elif os.path.isdir(root):
        files = None
        scan_root = root
    else:
        print(f"not a directory or .sql file: {root}", file=sys.stderr)
        return 2

    found = {cid: [] for cid in CHECKS}
    scanned = 0
    unreadable_paths = set()
    traversal_errors = {}
    if files is None:
        files = list(walk_sql(scan_root, traversal_errors))
    schema = new_schema()
    for path in files:
        rel = _report_path(path, scan_root)
        result = scan_file(path, rel, schema)
        if result is None:
            unreadable_paths.add(rel)
            continue
        scanned += 1
        file_found, _, _ = result
        for cid, items in file_found.items():
            found[cid].extend(items)
    found["DB-14"].extend(check_db14(schema))
    unreadable_paths.update(traversal_errors)
    unreadable = len(unreadable_paths)
    if scanned == 0:
        # Nothing was read, so no check ran: that is not a pass.
        gap = (f"; {unreadable} path(s) could not be read: " + ", ".join(sorted(unreadable_paths)[:5])
               + (" ..." if unreadable > 5 else "")) if unreadable else ""
        print(f"db-check: nothing was checked: no readable SQL migration file in {scan_root} "
              f"(db-check reads only .sql files, not Python or other migration formats){gap}", file=sys.stderr)
        return 2

    waivers = load_waivers(args.waivers) if args.waivers else []
    found, waived, expired = apply_waivers(found, waivers)
    expired_keys = {(cid, rel, line_no): w for cid, rel, line_no, w in expired}

    failed = sum(len(found[cid]) for cid, (sev, _) in CHECKS.items() if sev == "FAIL")
    warned = sum(len(found[cid]) for cid, (sev, _) in CHECKS.items() if sev == "WARN")

    if args.json:
        findings = []
        for cid in sorted(CHECKS):
            for rel, line_no, msg, snippet in found[cid]:
                message, remediation = split_message(msg)
                entry = {
                    "id": cid,
                    "severity": CHECKS[cid][0],
                    "file": rel,
                    "line": line_no,
                    "message": message,
                    "evidence": "" if args.no_evidence else snippet,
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
            message, remediation = split_message(msg)
            findings.append({
                "id": cid,
                "severity": "WAIVED",
                "file": rel,
                "line": line_no,
                "message": message,
                "evidence": "" if args.no_evidence else snippet,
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
            print(incomplete_scan_line("db-check", sorted(unreadable_paths), scanned), file=sys.stderr)
            return 2
        return 1 if failed or (args.strict and warned) else 0

    print(f"database-design migration scan — {root}\n")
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
    print("Not checked here (needs a human): deploy order, whether a DROP was")
    print("preceded by a deprecation, whether the rollback was tested, whether the")
    print("migration was tested against production-sized data — see database-design/SKILL.md.")
    if unreadable:
        print(incomplete_scan_line("db-check", sorted(unreadable_paths), scanned), file=sys.stderr)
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
