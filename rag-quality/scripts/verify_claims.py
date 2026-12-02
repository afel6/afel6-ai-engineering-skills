#!/usr/bin/env python3
"""Recompute committed RAG evaluation claims from committed per-row files.

Usage:
    python3 verify_claims.py --claims claims.json --rows rows.csv

claims.json is a list of objects like:
    {"name": "recall_at_5", "expected": 0.911, "tolerance": 0.001}

rows.csv is the committed per-row result file with one row per golden
question and a column per metric, for example a column named recall_at_5
holding 1 when the answer passage was in the top 5 and 0 otherwise.

The script recomputes each claim as the mean of its column and fails
(exit code 1) on any mismatch outside tolerance. It proves only that the
committed numbers recompute from the committed rows. It is not a live run:
it calls no model, no retriever and no database.
"""

import argparse
import csv
import json
import sys


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--claims", required=True)
    parser.add_argument("--rows", required=True)
    args = parser.parse_args()

    with open(args.claims, encoding="utf-8") as f:
        claims = json.load(f)

    with open(args.rows, encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))

    if not rows:
        print("FAIL: no rows in the per-row file")
        return 1

    failures = 0
    for claim in claims:
        name = claim["name"]
        expected = float(claim["expected"])
        tolerance = float(claim.get("tolerance", 0.001))
        try:
            values = [float(row[name]) for row in rows]
        except KeyError:
            print(f"FAIL: {name}: column missing from per-row file")
            failures += 1
            continue
        actual = sum(values) / len(values)
        status = "PASS" if abs(actual - expected) <= tolerance else "FAIL"
        if status == "FAIL":
            failures += 1
        print(f"{status}: {name}: expected {expected}, recomputed {actual:.4f} "
              f"from {len(rows)} rows")

    print(f"{len(claims) - failures}/{len(claims)} claims pass")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
