#!/usr/bin/env python3
"""Validate a pipeline run manifest the way data-pipelines says to.

This is the executable half of the data-pipelines skill: the skill says
every run must write a manifest recording rows read and written, dedup
and quarantine counts, the schema version, and the result of every
quality check with its threshold, and that rows in must be compared
against rows out on every run. This script checks the manifest — it
does not read the data, so it cannot catch a wrong transform, a
silently dropped column, or a threshold chosen after the fact.

Usage:
    python3 pipeline-check.py /path/to/manifest.json
    python3 pipeline-check.py /path/to/manifest.json --strict
    python3 pipeline-check.py --self-test
        # checks the skill's own fictional filings example figures.

Manifest format (one JSON object):
    {"pipeline": "filings-ingest",
     "run_id": "2026-12-04T06:00:00Z",
     "code_version": "1.4.2",
     "schema_version": 3,
     "source_snapshot": "edgar-2026-12-04",
     "window_start": "2026-12-03",
     "window_end": "2026-12-04",
     "rows_read": 1200,
     "rows_written": 1195,
     "rows_deduped": 5,
     "rows_quarantined": 0,
     "row_count_tolerance": 0.01,
     "status": "success",
     "checks": [
       {"name": "unique_filing_id", "status": "pass",
        "rows_checked": 1200, "failures": 0, "threshold": 0},
       ...],
     "supersessions": [
       {"cik": "0000191348",
        "form_type_base": "10-K",
        "fiscal_period_end": "2024-12-31",
        "superseded_filing_id": "JPM-FY2024-10K",
        "superseding_filing_id": "JPM-FY2024-10KA-RESTATED"}]}

The "supersessions" field is optional: one entry per filing this run
superseded, naming the company, the base form type, the fiscal
period end, and both filing ids. The skill defines it in
data-pipelines/SKILL.md; a manifest that lists no supersessions is
not claiming there were none, only that none were recorded, and the
checker cannot see a supersession the pipeline never recorded.

Rules, in the skill's words:
- rows_written must equal rows_read minus rows_deduped minus
  rows_quarantined, within the declared row_count_tolerance. The
  tolerance is a pre-registered threshold: a manifest without one
  fails, because a tolerance chosen after seeing the counts is a
  tolerance chosen to pass.
- A run that scored zero rows or ran zero quality checks fails the
  gate instead of passing silently, because no evidence cannot
  satisfy a minimum quality bar. The scored counts are printed
  beside every verdict, so a reader can see how many rows and checks
  the verdict rests on.
- A quality check that failed cannot sit inside a run marked
  success: a run cannot be both failed and successful.
- A recorded supersession must name the company, the base form
  type, the fiscal period end and both filing ids, the two filing
  ids must differ, and no two supersessions may name a different
  restatement for the same company and period. When supersessions
  are recorded but the quarantine count does not cover them, the
  run warns, because the superseded rows may have been quarantined
  on an earlier run instead of this one.

Exit code 0 means no failing check; 1 means at least one check
failed. With --strict, warnings also fail. Standard library only.

What this script does NOT do: it does not read the source or the
loaded data, so it cannot tell whether the rows are the right rows,
whether a transform was correct, or whether a check's threshold was
pre-registered or picked after the fact. It also cannot see a
supersession the pipeline never recorded: two filings for the same
company and period with no supersessions entry pass this checker,
so the detection itself still needs the identity key in
data-pipelines/SKILL.md and a human reading the manifest. A passing
run means only that the implemented checks passed.
"""

import argparse
import json
import math
import os
import sys

CHECKS = {
    "PIP-01": ("FAIL", "manifest unreadable or incomplete"),
    "PIP-02": ("FAIL", "run scored zero rows or zero quality checks"),
    "PIP-03": ("FAIL", "row-count mismatch beyond the declared tolerance"),
    "PIP-04": ("FAIL", "failed quality check inside a run marked success"),
    "PIP-05": ("WARN", "quality check warned"),
    "PIP-06": ("FAIL", "schema version not recorded"),
    "PIP-07": ("PASS", "headline summary"),
    "PIP-08": ("FAIL", "supersession record contradictory or incomplete"),
    "PIP-09": ("WARN", "superseded filings not covered by the quarantine count"),
}

REQUIRED_FIELDS = (
    "pipeline", "run_id", "code_version", "schema_version",
    "source_snapshot", "window_start", "window_end",
    "rows_read", "rows_written", "rows_deduped", "rows_quarantined",
    "row_count_tolerance", "status", "checks",
)

INT_FIELDS = ("rows_read", "rows_written", "rows_deduped", "rows_quarantined")

# One entry per superseded filing, as data-pipelines/SKILL.md defines
# it: every field is a non-empty string, and the two filing ids name
# two different filings.
SUPERSESSION_FIELDS = (
    "cik", "form_type_base", "fiscal_period_end",
    "superseded_filing_id", "superseding_filing_id",
)


def load_manifest(path):
    """Read a manifest file. Returns (manifest, problems)."""
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            manifest = json.load(f)
    except OSError as exc:
        return None, [f"cannot read file: {exc}"]
    except UnicodeDecodeError as exc:
        return None, [f"not UTF-8 text (save the manifest as UTF-8): {exc}"]
    except json.JSONDecodeError as exc:
        return None, [f"not valid JSON: {exc}"]
    if not isinstance(manifest, dict):
        return None, ["manifest is not a JSON object"]
    return manifest, []


def validate_manifest(manifest):
    """Check a manifest has the fields pipeline-check needs.

    Returns a list of problem strings.
    """
    problems = []
    for field in REQUIRED_FIELDS:
        if field not in manifest:
            problems.append(f"manifest has no '{field}' field")
    for field in INT_FIELDS:
        if field in manifest and (isinstance(manifest[field], bool) or not isinstance(manifest[field], int)):
            problems.append(f"'{field}' is not an integer")
        elif field in manifest and manifest[field] < 0:
            problems.append(f"'{field}' is negative")
    if "row_count_tolerance" in manifest:
        tol = manifest["row_count_tolerance"]
        if not isinstance(tol, (int, float)) or isinstance(tol, bool) or not math.isfinite(tol):
            problems.append("'row_count_tolerance' is not a finite number")
        elif tol < 0 or tol > 1:
            problems.append("'row_count_tolerance' is outside 0 to 1")
    if "status" in manifest and manifest["status"] not in ("success", "failed"):
        problems.append(f"'status' is {manifest['status']!r}, expected 'success' or 'failed'")
    if "checks" in manifest and not isinstance(manifest["checks"], list):
        problems.append("'checks' is not a list")
    if isinstance(manifest.get("checks"), list):
        for i, check in enumerate(manifest["checks"]):
            if not isinstance(check, dict):
                problems.append(f"check {i} is not an object")
                continue
            for field in ("name", "status"):
                if field not in check:
                    problems.append(f"check {i} has no '{field}' field")
            if check.get("status") not in ("pass", "fail", "warn"):
                problems.append(f"check {i} has status {check.get('status')!r}, expected 'pass', 'fail' or 'warn'")
            for field in ("rows_checked", "failures"):
                if field in check and (isinstance(check[field], bool) or not isinstance(check[field], int)):
                    problems.append(f"check {i} '{field}' is not an integer")
                elif field in check and check[field] < 0:
                    problems.append(f"check {i} '{field}' is negative")
    if "supersessions" in manifest:
        entries = manifest["supersessions"]
        if not isinstance(entries, list):
            problems.append("'supersessions' is not a list")
        else:
            for i, entry in enumerate(entries):
                if not isinstance(entry, dict):
                    problems.append(f"supersession {i} is not an object")
                    continue
                for field in SUPERSESSION_FIELDS:
                    if field not in entry:
                        problems.append(f"supersession {i} has no '{field}' field")
                    elif not isinstance(entry[field], str) or not entry[field]:
                        problems.append(f"supersession {i} '{field}' is not a non-empty string")
    return problems


def evaluate(manifest):
    """Run the checks over a validated manifest.

    Returns (findings, summary). summary always carries n_rows_read
    and n_checks, so a caller can always see how many rows and checks
    a verdict rests on.
    """
    findings = []
    checks = manifest.get("checks", [])
    if not isinstance(checks, list):
        checks = []
    n_checks = len(checks)
    n_rows = manifest.get("rows_read", 0) if isinstance(manifest.get("rows_read"), int) else 0
    summary = {"n_rows_read": n_rows, "n_checks": n_checks}

    # PIP-02: the empty-evaluation lesson. A run with no rows or no
    # checks scored cannot satisfy any quality bar. It fires only when
    # the field is present but empty: a missing field is PIP-01's job.
    if (manifest.get("rows_read") == 0 or
            (isinstance(manifest.get("checks"), list) and len(manifest["checks"]) == 0)):
        findings.append({
            "id": "PIP-02",
            "severity": "FAIL",
            "file": "manifest.json",
            "line": 0,
            "message": f"run scored {n_rows} rows and {n_checks} quality checks, so no quality bar can be satisfied",
            "evidence": f"rows_read {n_rows}, checks {n_checks}",
            "remediation": "Score at least one row and run at least one quality check, then re-run.",
        })

    # PIP-03: rows in against rows out, within the declared tolerance.
    # The tolerance must be present: it is a pre-registered threshold,
    # and a manifest without one fails instead of defaulting to one.
    if "row_count_tolerance" not in manifest:
        findings.append({
            "id": "PIP-03",
            "severity": "FAIL",
            "file": "manifest.json",
            "line": 0,
            "message": "no row_count_tolerance declared, so the row-count comparison has no threshold",
            "evidence": "row_count_tolerance field missing",
            "remediation": "Declare the tolerance in the manifest before the run, beside the reason it was chosen.",
        })
    elif (all(isinstance(manifest.get(f), int) and not isinstance(manifest.get(f), bool) for f in INT_FIELDS)
          and isinstance(manifest["row_count_tolerance"], (int, float))
          and not isinstance(manifest["row_count_tolerance"], bool)
          and math.isfinite(manifest["row_count_tolerance"])):
        read = manifest["rows_read"]
        written = manifest["rows_written"]
        expected = read - manifest["rows_deduped"] - manifest["rows_quarantined"]
        allowed = manifest["row_count_tolerance"] * read if read else 0
        if abs(written - expected) > allowed:
            findings.append({
                "id": "PIP-03",
                "severity": "FAIL",
                "file": "manifest.json",
                "line": 0,
                "message": f"rows_written {written} does not match rows_read {read} minus deduped {manifest['rows_deduped']} minus quarantined {manifest['rows_quarantined']} (expected {expected}, allowed drift {allowed:.1f})",
                "evidence": f"read {read}, written {written}, deduped {manifest['rows_deduped']}, quarantined {manifest['rows_quarantined']}, tolerance {manifest['row_count_tolerance']}",
                "remediation": "Find the missing rows: compare the source count for the window against rows read, then rows read against rows written, before trusting the load.",
            })

    # PIP-04: a failed check inside a run marked success, and a check
    # that reports failures while claiming to pass. Both are the same
    # contradiction: the run cannot be both failed and successful.
    if manifest.get("status") == "success":
        failed = [c for c in checks if isinstance(c, dict) and c.get("status") == "fail"]
        for c in failed:
            findings.append({
                "id": "PIP-04",
                "severity": "FAIL",
                "file": "manifest.json",
                "line": 0,
                "message": f"quality check {c.get('name')!r} failed but the run is marked success",
                "evidence": f"check status fail, failures {c.get('failures')}",
                "remediation": "Mark the run failed, or fix the data and re-run: a run cannot be both failed and successful.",
            })
    lying = [c for c in checks
             if isinstance(c, dict) and c.get("status") == "pass"
             and isinstance(c.get("failures"), int) and c["failures"] > 0]
    for c in lying:
        findings.append({
            "id": "PIP-04",
            "severity": "FAIL",
            "file": "manifest.json",
            "line": 0,
            "message": f"quality check {c.get('name')!r} reports {c['failures']} failures but status pass",
            "evidence": f"check status pass, failures {c['failures']}",
            "remediation": "Fix the check to report fail when it finds failures, or fix the data and re-run.",
        })

    # PIP-05: warnings are reported, and fail the run only with --strict.
    warned = [c for c in checks if isinstance(c, dict) and c.get("status") == "warn"]
    if warned:
        findings.append({
            "id": "PIP-05",
            "severity": "WARN",
            "file": "manifest.json",
            "line": 0,
            "message": f"{len(warned)} quality check(s) warned: {', '.join(str(c.get('name')) for c in warned)}",
            "evidence": "",
            "remediation": "Read the warned checks: a warning is drift that might be real, not a pass.",
        })

    # PIP-06: the schema version is what makes a dataset reproducible.
    if "schema_version" not in manifest:
        findings.append({
            "id": "PIP-06",
            "severity": "FAIL",
            "file": "manifest.json",
            "line": 0,
            "message": "no schema_version recorded, so the run cannot be reproduced from its manifest",
            "evidence": "schema_version field missing",
            "remediation": "Record the schema version in the manifest for every run.",
        })
    elif isinstance(manifest["schema_version"], bool) or not isinstance(manifest["schema_version"], int):
        findings.append({
            "id": "PIP-06",
            "severity": "FAIL",
            "file": "manifest.json",
            "line": 0,
            "message": f"schema_version is {manifest['schema_version']!r}, not an integer version",
            "evidence": "",
            "remediation": "Record the schema version as an integer in the manifest.",
        })

    # PIP-08: a recorded supersession must be internally consistent.
    # The shape (all five fields present as non-empty strings) is
    # PIP-01's job, so here only entries that passed that shape are
    # judged: the two filing ids must differ, one filing cannot be
    # superseded twice, and one company and period cannot name two
    # different restatements.
    entries = manifest.get("supersessions")
    if isinstance(entries, list):
        well_formed = [
            e for e in entries
            if isinstance(e, dict)
            and all(isinstance(e.get(f), str) and e[f] for f in SUPERSESSION_FIELDS)
        ]
        for e in well_formed:
            if e["superseded_filing_id"] == e["superseding_filing_id"]:
                findings.append({
                    "id": "PIP-08",
                    "severity": "FAIL",
                    "file": "manifest.json",
                    "line": 0,
                    "message": f"supersession names the same filing as superseded and superseding: {e['superseded_filing_id']!r}",
                    "evidence": f"cik {e['cik']}, period {e['fiscal_period_end']}",
                    "remediation": "Record the original filing as superseded and the amendment as superseding: the two ids must differ.",
                })
        seen_superseded = {}
        for e in well_formed:
            key = e["superseded_filing_id"]
            if key in seen_superseded:
                findings.append({
                    "id": "PIP-08",
                    "severity": "FAIL",
                    "file": "manifest.json",
                    "line": 0,
                    "message": f"filing {key!r} is listed as superseded twice",
                    "evidence": f"cik {e['cik']}, period {e['fiscal_period_end']}",
                    "remediation": "Record each superseded filing once: a filing has exactly one restatement per run.",
                })
            seen_superseded[key] = e
        seen_period = {}
        for e in well_formed:
            key = (e["cik"], e["form_type_base"], e["fiscal_period_end"])
            if key in seen_period and seen_period[key] != e["superseding_filing_id"]:
                findings.append({
                    "id": "PIP-08",
                    "severity": "FAIL",
                    "file": "manifest.json",
                    "line": 0,
                    "message": f"two supersessions name different restatements for the same company and period: {seen_period[key]!r} and {e['superseding_filing_id']!r}",
                    "evidence": f"cik {e['cik']}, form {e['form_type_base']}, period {e['fiscal_period_end']}",
                    "remediation": "One company and period has one latest amendment: decide which filing supersedes and record only that one.",
                })
            seen_period.setdefault(key, e["superseding_filing_id"])

        # PIP-09: the skill counts every superseded filing's rows in
        # rows_quarantined, so the quarantine count must cover the
        # recorded supersessions. This warns instead of failing,
        # because the superseded rows may have been quarantined on
        # an earlier run rather than this one.
        n_superseded = len(well_formed)
        quarantined = manifest.get("rows_quarantined")
        if n_superseded and isinstance(quarantined, int) and quarantined < n_superseded:
            findings.append({
                "id": "PIP-09",
                "severity": "WARN",
                "file": "manifest.json",
                "line": 0,
                "message": f"{n_superseded} supersession(s) recorded but only {quarantined} rows quarantined",
                "evidence": f"supersessions {n_superseded}, rows_quarantined {quarantined}",
                "remediation": "Confirm the superseded rows were quarantined: either count them in rows_quarantined on this run, or point at the earlier run whose manifest quarantined them.",
            })

    # PIP-07: the headline summary, so the JSON output carries the counts.
    if n_rows or n_checks:
        findings.append({
            "id": "PIP-07",
            "severity": "PASS",
            "file": "manifest.json",
            "line": 0,
            "message": f"run scored {n_rows} rows and {n_checks} quality checks",
            "evidence": f"rows_read {n_rows}, rows_written {manifest.get('rows_written')}, checks {n_checks}",
            "remediation": "No action. Compare against the previous run's manifest before claiming an improvement.",
        })

    return findings, summary


def self_test():
    """Check the skill's own fictional filings example figures.

    The skill's worked example is a fictional filings load of 1,200
    rows read, 5 deduped, 1,195 written, with 4 quality checks and
    schema version 3. This test builds that manifest and checks that
    the checker passes it, and that a variant with 1,000 rows written
    fails PIP-03. It verifies the arithmetic, not a real run: the
    numbers are the skill's illustrative example, and this test only
    proves the script compares rows the way the skill defines it.
    Returns (findings, failed, warned).
    """
    findings = []

    def base_manifest(**overrides):
        manifest = {
            "pipeline": "filings-ingest",
            "run_id": "2026-12-04T06:00:00Z",
            "code_version": "1.4.2",
            "schema_version": 3,
            "source_snapshot": "edgar-2026-12-04",
            "window_start": "2026-12-03",
            "window_end": "2026-12-04",
            "rows_read": 1200,
            "rows_written": 1195,
            "rows_deduped": 5,
            "rows_quarantined": 0,
            "row_count_tolerance": 0.01,
            "status": "success",
            "checks": [
                {"name": "unique_filing_id", "status": "pass", "rows_checked": 1200, "failures": 0, "threshold": 0},
                {"name": "not_null_company", "status": "pass", "rows_checked": 1195, "failures": 0, "threshold": 0},
                {"name": "accepted_filing_type", "status": "pass", "rows_checked": 1195, "failures": 0, "threshold": 0},
                {"name": "filings_to_companies", "status": "pass", "rows_checked": 1195, "failures": 0, "threshold": 0},
            ],
        }
        manifest.update(overrides)
        return manifest

    # PIP-S1: the fictional example manifest passes.
    manifest = base_manifest()
    problems = validate_manifest(manifest)
    more, summary, = evaluate(manifest)
    failed = sum(1 for f in more if f["severity"] == "FAIL")
    if not problems and failed == 0 and summary["n_rows_read"] == 1200 and summary["n_checks"] == 4:
        findings.append({
            "id": "PIP-S1",
            "severity": "PASS",
            "file": "self-test",
            "line": 0,
            "message": "the skill's fictional filings manifest passes: 1200 read, 5 deduped, 1195 written, 4 checks",
            "evidence": "1200 - 5 - 0 = 1195, within tolerance 0.01",
            "remediation": "No action.",
        })
    else:
        findings.append({
            "id": "PIP-S1",
            "severity": "FAIL",
            "file": "self-test",
            "line": 0,
            "message": f"the skill's fictional filings manifest does not pass: problems {problems}, failed {failed}",
            "evidence": "",
            "remediation": "Fix the row-count comparison in this script.",
        })

    # PIP-S2: the same manifest with 1,000 rows written fails PIP-03.
    manifest = base_manifest(rows_written=1000)
    more, _, = evaluate(manifest)
    if any(f["id"] == "PIP-03" and f["severity"] == "FAIL" for f in more):
        findings.append({
            "id": "PIP-S2",
            "severity": "PASS",
            "file": "self-test",
            "line": 0,
            "message": "a manifest with 1000 rows written against 1200 read fails PIP-03, as the skill requires",
            "evidence": "expected 1195, got 1000, allowed drift 12.0",
            "remediation": "No action.",
        })
    else:
        findings.append({
            "id": "PIP-S2",
            "severity": "FAIL",
            "file": "self-test",
            "line": 0,
            "message": "a manifest with 1000 rows written against 1200 read did not fail PIP-03",
            "evidence": "",
            "remediation": "Fix the row-count comparison in this script.",
        })

    # PIP-S3: the same manifest with one recorded supersession and
    # its row quarantined passes: 1200 read, 5 deduped, 1
    # quarantined, 1194 written.
    supersession = {
        "cik": "0000191348",
        "form_type_base": "10-K",
        "fiscal_period_end": "2024-12-31",
        "superseded_filing_id": "JPM-FY2024-10K",
        "superseding_filing_id": "JPM-FY2024-10KA-RESTATED",
    }
    manifest = base_manifest(rows_quarantined=1, rows_written=1194,
                             supersessions=[supersession])
    problems = validate_manifest(manifest)
    more, _, = evaluate(manifest)
    failed = sum(1 for f in more if f["severity"] == "FAIL")
    if not problems and failed == 0:
        findings.append({
            "id": "PIP-S3",
            "severity": "PASS",
            "file": "self-test",
            "line": 0,
            "message": "a manifest with one recorded supersession and its row quarantined passes",
            "evidence": "1200 - 5 - 1 = 1194, superseded JPM-FY2024-10K by JPM-FY2024-10KA-RESTATED",
            "remediation": "No action.",
        })
    else:
        findings.append({
            "id": "PIP-S3",
            "severity": "FAIL",
            "file": "self-test",
            "line": 0,
            "message": f"a manifest with one recorded supersession does not pass: problems {problems}, failed {failed}",
            "evidence": "",
            "remediation": "Fix the supersession check in this script.",
        })

    # PIP-S4: a supersession that names the same filing as superseded
    # and superseding fails PIP-08.
    bad = dict(supersession, superseding_filing_id="JPM-FY2024-10K")
    manifest = base_manifest(rows_quarantined=1, rows_written=1194,
                             supersessions=[bad])
    more, _, = evaluate(manifest)
    if any(f["id"] == "PIP-08" and f["severity"] == "FAIL" for f in more):
        findings.append({
            "id": "PIP-S4",
            "severity": "PASS",
            "file": "self-test",
            "line": 0,
            "message": "a supersession naming the same filing as superseded and superseding fails PIP-08, as the skill requires",
            "evidence": "superseded JPM-FY2024-10K, superseding JPM-FY2024-10K",
            "remediation": "No action.",
        })
    else:
        findings.append({
            "id": "PIP-S4",
            "severity": "FAIL",
            "file": "self-test",
            "line": 0,
            "message": "a supersession naming the same filing as superseded and superseding did not fail PIP-08",
            "evidence": "",
            "remediation": "Fix the supersession check in this script.",
        })

    # PIP-S5: a supersession recorded with no rows quarantined warns
    # PIP-09, because the superseded rows may have been quarantined
    # on an earlier run.
    manifest = base_manifest(supersessions=[supersession])
    more, _, = evaluate(manifest)
    if any(f["id"] == "PIP-09" and f["severity"] == "WARN" for f in more):
        findings.append({
            "id": "PIP-S5",
            "severity": "PASS",
            "file": "self-test",
            "line": 0,
            "message": "a supersession recorded with 0 rows quarantined warns PIP-09, as the skill requires",
            "evidence": "1 supersession, rows_quarantined 0",
            "remediation": "No action.",
        })
    else:
        findings.append({
            "id": "PIP-S5",
            "severity": "FAIL",
            "file": "self-test",
            "line": 0,
            "message": "a supersession recorded with 0 rows quarantined did not warn PIP-09",
            "evidence": "",
            "remediation": "Fix the supersession check in this script.",
        })

    failed = sum(1 for f in findings if f["severity"] == "FAIL")
    warned = sum(1 for f in findings if f["severity"] == "WARN")
    return findings, failed, warned


def print_text(findings, summary, scanned, unreadable):
    order = {"FAIL": 0, "WARN": 1, "PASS": 2}
    for f in sorted(findings, key=lambda x: (order[x["severity"]], x["id"], x["line"])):
        loc = f["file"] if f["line"] == 0 else f"{f['file']}:{f['line']}"
        print(f"{f['severity']}  {f['id']}  {loc}  {f['message']}")
        if f["evidence"]:
            print(f"        {f['evidence'][:200]}")
    if summary is not None:
        print(
            f"\nRun scored {summary['n_rows_read']} rows and {summary['n_checks']} quality checks."
        )
    failed = sum(1 for f in findings if f["severity"] == "FAIL")
    warned = sum(1 for f in findings if f["severity"] == "WARN")
    print(f"\nScanned {scanned} files ({unreadable} could not be read).")
    print(f"{failed} failed, {warned} warnings.")
    print("Still needs a human: whether the rows are the right rows,")
    print("whether the transform was correct, and whether each check's")
    print("threshold was pre-registered or picked after the fact — see")
    print("data-pipelines/SKILL.md.")
    print("A passing run means only that the implemented checks passed. It is not")
    print("proof the data is correct.")


def main(argv=None):
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(encoding="utf-8", errors="backslashreplace")
            except (OSError, ValueError):
                pass
    parser = argparse.ArgumentParser(
        description="Validate a pipeline run manifest: rows in vs out, checks, and schema version."
    )
    parser.add_argument("path", nargs="?", default=".", help="run manifest JSON file, or a directory containing one .json file (default: current directory)")
    parser.add_argument("--strict", action="store_true", help="warnings also fail the run")
    parser.add_argument("--json", action="store_true", help="print findings as JSON instead of text")
    parser.add_argument("--self-test", action="store_true", help="check the skill's own fictional filings example figures")
    args = parser.parse_args(argv)

    if args.self_test:
        findings, failed, warned = self_test()
        if args.json:
            print(json.dumps({"findings": findings, "failed": failed, "warnings": warned}, indent=2))
        else:
            print_text(findings, None, 0, 0)
        return 1 if failed or (args.strict and warned) else 0

    path = os.path.abspath(args.path)
    if os.path.isdir(path):
        candidates = sorted(f for f in os.listdir(path) if f.endswith(".json"))
        if len(candidates) != 1:
            print(f"expected exactly one .json file in {path}, found {len(candidates)}", file=sys.stderr)
            return 2
        manifest_path = os.path.join(path, candidates[0])
    else:
        manifest_path = path
    if not os.path.exists(manifest_path):
        print(f"no such file: {manifest_path}", file=sys.stderr)
        return 2

    manifest, read_problems = load_manifest(manifest_path)
    findings = [
        {
            "id": "PIP-01",
            "severity": "FAIL",
            "file": os.path.basename(manifest_path),
            "line": 0,
            "message": msg,
            "evidence": "",
            "remediation": "Fix the manifest file so it is valid JSON with the fields the skill requires.",
        }
        for msg in read_problems
    ]
    scanned = 1
    unreadable = 1 if read_problems and manifest is None else 0

    summary = {"n_rows_read": 0, "n_checks": 0}
    if manifest is not None:
        problems = validate_manifest(manifest)
        for msg in problems:
            findings.append({
                "id": "PIP-01",
                "severity": "FAIL",
                "file": os.path.basename(manifest_path),
                "line": 0,
                "message": msg,
                "evidence": "",
                "remediation": "Fix the manifest so it has every required field with the right type.",
            })
        # evaluate() runs even when validation found problems: the
        # specific checks are the ones that name the missing tolerance
        # (PIP-03) or the missing schema version (PIP-06), and PIP-01
        # alone would not say which quality rule was broken.
        more, summary = evaluate(manifest)
        findings += more

    failed = sum(1 for f in findings if f["severity"] == "FAIL")
    warned = sum(1 for f in findings if f["severity"] == "WARN")

    if args.json:
        print(json.dumps({
            "root": manifest_path,
            "scanned_files": scanned,
            "unreadable_files": unreadable,
            "failed": failed,
            "warnings": warned,
            "summary": summary,
            "findings": findings,
        }, indent=2))
        return 1 if failed or (args.strict and warned) else 0

    print_text(findings, summary, scanned, unreadable)
    return 1 if failed or (args.strict and warned) else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as _exc:
        sys.stderr.write(f"internal error: {type(_exc).__name__}: {_exc}\n")
        raise SystemExit(3)
