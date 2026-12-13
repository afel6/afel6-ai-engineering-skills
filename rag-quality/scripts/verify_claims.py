#!/usr/bin/env python3
"""Recompute committed RAG evaluation claims from committed per-row files.

Usage:
    python "${CLAUDE_SKILL_DIR}/scripts/verify_claims.py" --claims claims.json --rows rows.csv

claims.json is a list of objects like:
    {"name": "hit_at_5", "expected": 0.911, "tolerance": 0.001}

rows.csv is the committed per-row result file with one row per golden
question and a column per metric, for example a column named hit_at_5
holding 1 when an answer passage was in the top 5 and 0 otherwise.

The script recomputes each claim as the mean of its column and fails
(exit code 1) on any mismatch outside tolerance. It proves only that the
committed numbers recompute from the committed rows. It is not a live run:
it calls no model, no retriever and no database.

Exit codes: 0 all claims pass, 1 a claim failed (including a claim that
cannot be recomputed because a cell is empty or not a number, or whose
tolerance is not a finite number of zero or more; true and false are
not numbers) or the claims list
is empty (zero claims is no evidence), 2 bad input (a file that is
missing or unreadable, holds NUL bytes, a per-row file whose header
names one column twice, or a claims file that is not a JSON list of
objects with "name" and "expected"). Input errors print one
"ERROR: ..." line on stderr.

Each result line shows the tolerance that was used. The script cannot
tell a fair tolerance from a wide one: 1.0 on a rate passes any claim,
so read the tolerance beside the result. Files are read as UTF-8; a
leading byte-order mark (Excel's "CSV UTF-8") is accepted.
"""

import argparse
import csv
import io
import json
import math
import sys

EXIT_PASS, EXIT_CLAIM_FAILED, EXIT_BAD_INPUT = 0, 1, 2
DEFAULT_TOLERANCE = 0.001


class InputError(Exception):
    """A file cannot be read or the claims file has the wrong shape."""


def read_text_file(path: str, reader):
    try:
        # utf-8-sig: Excel's "CSV UTF-8" starts with a byte-order mark,
        # which would otherwise become part of the first column name.
        with open(path, encoding="utf-8-sig", newline="") as f:
            text = f.read()
        if "\x00" in text:
            raise InputError(f"cannot read {path}: it holds NUL bytes, so it is "
                             "not a text file (UTF-16 or a binary export?)")
        return reader(io.StringIO(text, newline=""))
    except FileNotFoundError:
        raise InputError(f"file not found: {path}") from None
    except UnicodeDecodeError:
        raise InputError(f"cannot read {path}: not valid UTF-8") from None
    except OSError as e:
        raise InputError(f"cannot read {path}: {e.strerror}") from None
    except (ValueError, csv.Error) as e:  # JSONDecodeError is a ValueError
        raise InputError(f"{path} is not valid: {e}") from None
    except RecursionError:
        raise InputError(f"{path} is not valid: nested too deeply to read") from None


def read_inputs(claims_path: str, rows_path: str):
    claims = read_text_file(claims_path, json.load)
    ok = isinstance(claims, list) and all(
        isinstance(c, dict) and isinstance(c.get("name"), str) and "expected" in c
        for c in claims)
    if not ok:
        raise InputError(f"{claims_path} must be a JSON list of objects "
                         'with a string "name" and an "expected"')
    rows = read_text_file(rows_path, lambda f: read_rows(f, rows_path))
    return claims, rows


def read_rows(handle, path):
    """The CSV rows as dicts. A header that names one column twice is
    refused: csv.DictReader keeps the last of the two without a word,
    so a claim would be checked against whichever column came last."""
    reader = csv.DictReader(handle)
    names = [name for name in (reader.fieldnames or []) if name is not None]
    twice = sorted({name for name in names if names.count(name) > 1})
    if twice:
        raise InputError(f"{path}: the header names the column '{twice[0]}' more than once; "
                         "name each column once so a claim points at one column")
    return list(reader)


def column_values(name: str, rows: list):
    """Return (values, None) or (None, reason) for the first bad cell."""
    values = []
    for n, row in enumerate(rows, start=1):
        cell = row[name]
        if cell is None or not cell.strip():
            return None, f"data row {n} is empty"
        try:
            values.append(float(cell))
        except ValueError:
            return None, f"data row {n} holds '{cell}', not a number"
    return values, None


def check_claim(claim: dict, rows: list):
    """Return (passed, line) for one claim."""
    name = claim["name"]
    try:
        expected = float(claim["expected"])
        tolerance = float(claim.get("tolerance", DEFAULT_TOLERANCE))
    except (TypeError, ValueError, OverflowError):
        return False, f"FAIL: {name}: expected and tolerance must be numbers"
    if isinstance(claim["expected"], bool) or not math.isfinite(expected):
        return False, f"FAIL: {name}: expected must be a finite number"
    if isinstance(claim.get("tolerance"), bool) or not math.isfinite(tolerance) or tolerance < 0:
        # Infinity would pass any claim, and NaN or a negative number
        # could pass none: neither is a tolerance. true is not a number
        # either: read as 1.0 it would pass any rate.
        return False, f"FAIL: {name}: tolerance must be a finite number, zero or more"
    if rows and name not in rows[0]:
        return False, f"FAIL: {name}: column missing from per-row file"
    values, reason = column_values(name, rows)
    if reason:
        return False, f"FAIL: {name}: {reason}"
    actual = sum(values) / len(values)
    passed = abs(actual - expected) <= tolerance
    status = "PASS" if passed else "FAIL"
    return passed, (f"{status}: {name}: expected {expected}, recomputed "
                    f"{actual:.4f} from {len(rows)} rows, tolerance {tolerance}")


def main() -> int:
    # A claim line may quote a non-ASCII cell; never fail on a narrow terminal encoding.
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(errors="backslashreplace")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--claims", required=True)
    parser.add_argument("--rows", required=True)
    args = parser.parse_args()

    try:
        claims, rows = read_inputs(args.claims, args.rows)
    except InputError as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return EXIT_BAD_INPUT

    if not claims:
        print("FAIL: no claims in the claims file; zero claims is no evidence")
        return EXIT_CLAIM_FAILED
    if not rows:
        print("FAIL: no rows in the per-row file")
        return EXIT_CLAIM_FAILED

    results = [check_claim(claim, rows) for claim in claims]
    for _, line in results:
        print(line)
    passed = sum(1 for ok, _ in results if ok)
    print(f"{passed}/{len(claims)} claims pass")
    return EXIT_PASS if passed == len(claims) else EXIT_CLAIM_FAILED


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as _exc:
        sys.stderr.write(f"internal error: {type(_exc).__name__}: {_exc}\n")
        raise SystemExit(3)
