"""Regression tests for scripts/pipeline-check.py.

Each test builds its inputs in a temp dir and runs the script. Run from
the repo root:

    python3 -m unittest discover -s scripts/tests -v

The suite proves what the checker catches and what it deliberately does
not judge — a checker that cannot tell a clean manifest from a
contradictory one cannot be trusted as a CI gate.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "pipeline-check.py")
SCRIPT = os.path.normpath(SCRIPT)


def run_check(files, args=None):
    """Create a manifest dir from {relative path: content}, run the
    script, return (returncode, stdout, stderr)."""
    with tempfile.TemporaryDirectory() as root:
        for rel, content in files.items():
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write(content)
        cmd = [sys.executable, SCRIPT, root] + (args or [])
        proc = subprocess.run(cmd, capture_output=True, text=True)
        return proc.returncode, proc.stdout, proc.stderr


def run_check_file(content, args=None):
    return run_check({"manifest.json": content}, args=args)


def run_self_test(args=None):
    cmd = [sys.executable, SCRIPT, "--self-test"] + (args or [])
    proc = subprocess.run(cmd, capture_output=True, text=True)
    return proc.returncode, proc.stdout, proc.stderr


def good_manifest(**overrides):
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
        ],
    }
    manifest.update(overrides)
    return json.dumps(manifest)


class TestGoodManifest(unittest.TestCase):
    def test_good_manifest_passes(self):
        code, out, _ = run_check_file(good_manifest())
        self.assertEqual(code, 0, out)
        self.assertIn("1200 rows", out)
        self.assertIn("2 quality checks", out)

    def test_good_manifest_json(self):
        code, out, _ = run_check_file(good_manifest(), args=["--json"])
        self.assertEqual(code, 0, out)
        data = json.loads(out)
        self.assertEqual(data["failed"], 0)
        self.assertEqual(data["summary"]["n_rows_read"], 1200)
        self.assertEqual(data["summary"]["n_checks"], 2)

    def test_quarantined_rows_reconcile(self):
        # 1200 read, 5 deduped, 10 quarantined, 1185 written: exact.
        code, out, _ = run_check_file(good_manifest(
            rows_quarantined=10, rows_written=1185))
        self.assertEqual(code, 0, out)

    def test_failed_run_with_failed_check_passes(self):
        # A run honestly marked failed is not a contradiction.
        manifest = good_manifest(status="failed")
        data = json.loads(manifest)
        data["checks"][0] = {"name": "unique_filing_id", "status": "fail",
                             "rows_checked": 1200, "failures": 3, "threshold": 0}
        code, out, _ = run_check_file(json.dumps(data))
        self.assertEqual(code, 0, out)


class TestPip01(unittest.TestCase):
    def test_invalid_json_fails(self):
        code, out, _ = run_check_file("{not json")
        self.assertEqual(code, 1)
        self.assertIn("PIP-01", out)

    def test_missing_field_fails(self):
        data = json.loads(good_manifest())
        del data["run_id"]
        code, out, _ = run_check_file(json.dumps(data))
        self.assertEqual(code, 1)
        self.assertIn("PIP-01", out)
        self.assertIn("run_id", out)

    def test_negative_rows_fails(self):
        code, out, _ = run_check_file(good_manifest(rows_read=-5))
        self.assertEqual(code, 1)
        self.assertIn("PIP-01", out)

    def test_bad_check_status_fails(self):
        data = json.loads(good_manifest())
        data["checks"][0]["status"] = "maybe"
        code, out, _ = run_check_file(json.dumps(data))
        self.assertEqual(code, 1)
        self.assertIn("PIP-01", out)

    def test_tolerance_out_of_range_fails(self):
        code, out, _ = run_check_file(good_manifest(row_count_tolerance=2.0))
        self.assertEqual(code, 1)
        self.assertIn("PIP-01", out)


class TestPip02(unittest.TestCase):
    def test_zero_rows_fails(self):
        code, out, _ = run_check_file(good_manifest(
            rows_read=0, rows_written=0, rows_deduped=0))
        self.assertEqual(code, 1)
        self.assertIn("PIP-02", out)
        self.assertIn("0 rows", out)

    def test_zero_checks_fails(self):
        code, out, _ = run_check_file(good_manifest(checks=[]))
        self.assertEqual(code, 1)
        self.assertIn("PIP-02", out)
        self.assertIn("0 quality checks", out)

    def test_empty_manifest_file_fails(self):
        code, out, _ = run_check_file("{}")
        self.assertEqual(code, 1)
        self.assertIn("PIP-01", out)


class TestPip03(unittest.TestCase):
    def test_row_mismatch_fails(self):
        code, out, _ = run_check_file(good_manifest(rows_written=1000))
        self.assertEqual(code, 1)
        self.assertIn("PIP-03", out)
        self.assertIn("1000", out)

    def test_small_drift_within_tolerance_passes(self):
        # 1200 read, 5 deduped, 1190 written: 5 short, allowed 12.0.
        code, out, _ = run_check_file(good_manifest(rows_written=1190))
        self.assertEqual(code, 0, out)

    def test_missing_tolerance_fails(self):
        data = json.loads(good_manifest())
        del data["row_count_tolerance"]
        code, out, _ = run_check_file(json.dumps(data))
        self.assertEqual(code, 1)
        self.assertIn("PIP-03", out)

    def test_zero_tolerance_is_exact(self):
        # Tolerance 0 means written must equal read minus deduped minus
        # quarantined exactly: 1194 is one short, so it fails.
        code, out, _ = run_check_file(good_manifest(
            row_count_tolerance=0, rows_written=1194))
        self.assertEqual(code, 1)
        self.assertIn("PIP-03", out)


class TestPip04(unittest.TestCase):
    def test_failed_check_in_success_run_fails(self):
        data = json.loads(good_manifest())
        data["checks"][0] = {"name": "unique_filing_id", "status": "fail",
                             "rows_checked": 1200, "failures": 3, "threshold": 0}
        code, out, _ = run_check_file(json.dumps(data))
        self.assertEqual(code, 1)
        self.assertIn("PIP-04", out)

    def test_pass_check_with_failures_fails(self):
        data = json.loads(good_manifest())
        data["checks"][0]["failures"] = 3
        code, out, _ = run_check_file(json.dumps(data))
        self.assertEqual(code, 1)
        self.assertIn("PIP-04", out)


class TestPip05(unittest.TestCase):
    def test_warned_check_warns_but_passes(self):
        data = json.loads(good_manifest())
        data["checks"][0]["status"] = "warn"
        code, out, _ = run_check_file(json.dumps(data))
        self.assertEqual(code, 0, out)
        self.assertIn("PIP-05", out)

    def test_warned_check_fails_with_strict(self):
        data = json.loads(good_manifest())
        data["checks"][0]["status"] = "warn"
        code, out, _ = run_check_file(json.dumps(data), args=["--strict"])
        self.assertEqual(code, 1)
        self.assertIn("PIP-05", out)


class TestPip06(unittest.TestCase):
    def test_missing_schema_version_fails(self):
        data = json.loads(good_manifest())
        del data["schema_version"]
        code, out, _ = run_check_file(json.dumps(data))
        self.assertEqual(code, 1)
        self.assertIn("PIP-06", out)

    def test_non_integer_schema_version_fails(self):
        code, out, _ = run_check_file(good_manifest(schema_version="v3"))
        self.assertEqual(code, 1)
        self.assertIn("PIP-06", out)


class TestPip08(unittest.TestCase):
    def supersession(self, **overrides):
        entry = {
            "cik": "0000191348",
            "form_type_base": "10-K",
            "fiscal_period_end": "2024-12-31",
            "superseded_filing_id": "JPM-FY2024-10K",
            "superseding_filing_id": "JPM-FY2024-10KA-RESTATED",
        }
        entry.update(overrides)
        return entry

    def test_recorded_supersession_passes(self):
        # 1200 read, 5 deduped, 1 quarantined, 1194 written: exact.
        code, out, _ = run_check_file(good_manifest(
            rows_quarantined=1, rows_written=1194,
            supersessions=[self.supersession()]))
        self.assertEqual(code, 0, out)
        self.assertNotIn("PIP-08", out)
        self.assertNotIn("PIP-09", out)

    def test_no_supersessions_field_passes(self):
        # The field is optional: a manifest without it is not claiming
        # there were no supersessions, only that none were recorded.
        code, out, _ = run_check_file(good_manifest())
        self.assertEqual(code, 0, out)
        self.assertNotIn("PIP-08", out)
        self.assertNotIn("PIP-09", out)

    def test_supersessions_not_a_list_fails(self):
        code, out, _ = run_check_file(good_manifest(
            supersessions={"cik": "0000191348"}))
        self.assertEqual(code, 1)
        self.assertIn("PIP-01", out)

    def test_supersession_missing_field_fails(self):
        entry = self.supersession()
        del entry["superseding_filing_id"]
        code, out, _ = run_check_file(good_manifest(
            rows_quarantined=1, rows_written=1194,
            supersessions=[entry]))
        self.assertEqual(code, 1)
        self.assertIn("PIP-01", out)
        self.assertIn("superseding_filing_id", out)

    def test_same_filing_both_sides_fails(self):
        code, out, _ = run_check_file(good_manifest(
            rows_quarantined=1, rows_written=1194,
            supersessions=[self.supersession(
                superseding_filing_id="JPM-FY2024-10K")]))
        self.assertEqual(code, 1)
        self.assertIn("PIP-08", out)

    def test_same_filing_superseded_twice_fails(self):
        other = self.supersession(
            superseding_filing_id="JPM-FY2024-10KA-RESTATED-2")
        code, out, _ = run_check_file(good_manifest(
            rows_quarantined=2, rows_written=1193,
            supersessions=[self.supersession(), other]))
        self.assertEqual(code, 1)
        self.assertIn("PIP-08", out)

    def test_two_restatements_for_same_period_fails(self):
        first = self.supersession()
        second = self.supersession(
            superseded_filing_id="JPM-FY2024-10KA-RESTATED",
            superseding_filing_id="JPM-FY2024-10KA-RESTATED-2")
        code, out, _ = run_check_file(good_manifest(
            rows_quarantined=2, rows_written=1193,
            supersessions=[first, second]))
        self.assertEqual(code, 1)
        self.assertIn("PIP-08", out)


class TestPip09(unittest.TestCase):
    def test_supersession_without_quarantined_rows_warns_but_passes(self):
        entry = {
            "cik": "0000191348",
            "form_type_base": "10-K",
            "fiscal_period_end": "2024-12-31",
            "superseded_filing_id": "JPM-FY2024-10K",
            "superseding_filing_id": "JPM-FY2024-10KA-RESTATED",
        }
        code, out, _ = run_check_file(good_manifest(supersessions=[entry]))
        self.assertEqual(code, 0, out)
        self.assertIn("PIP-09", out)

    def test_supersession_without_quarantined_rows_fails_with_strict(self):
        entry = {
            "cik": "0000191348",
            "form_type_base": "10-K",
            "fiscal_period_end": "2024-12-31",
            "superseded_filing_id": "JPM-FY2024-10K",
            "superseding_filing_id": "JPM-FY2024-10KA-RESTATED",
        }
        code, out, _ = run_check_file(good_manifest(supersessions=[entry]),
                                      args=["--strict"])
        self.assertEqual(code, 1)
        self.assertIn("PIP-09", out)


class TestSelfTest(unittest.TestCase):
    def test_self_test_passes(self):
        code, out, _ = run_self_test()
        self.assertEqual(code, 0, out)
        self.assertIn("PIP-S1", out)
        self.assertIn("PIP-S2", out)
        self.assertIn("PIP-S3", out)
        self.assertIn("PIP-S4", out)
        self.assertIn("PIP-S5", out)


if __name__ == "__main__":
    unittest.main()
