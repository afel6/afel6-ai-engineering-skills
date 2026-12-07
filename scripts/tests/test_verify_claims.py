"""Tests for rag-quality/scripts/verify_claims.py, run as a subprocess."""

import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.normpath(os.path.join(
    os.path.dirname(__file__), "..", "..", "rag-quality", "scripts", "verify_claims.py"))


def run_script(claims, rows, claims_raw=None, env=None):
    """Run the script on temp files; claims_raw overrides the claims file text.

    Passing rows=None leaves the rows file missing; claims=None leaves the
    claims file missing.
    """
    with tempfile.TemporaryDirectory() as tmp:
        claims_path = os.path.join(tmp, "claims.json")
        rows_path = os.path.join(tmp, "rows.csv")
        if claims_raw is not None:
            with open(claims_path, "w", encoding="utf-8") as f:
                f.write(claims_raw)
        elif claims is not None:
            with open(claims_path, "w", encoding="utf-8") as f:
                json.dump(claims, f)
        if rows is not None:
            with open(rows_path, "w", encoding="utf-8", newline="") as f:
                f.write(rows)
        return subprocess.run(
            [sys.executable, SCRIPT, "--claims", claims_path, "--rows", rows_path],
            capture_output=True, text=True, timeout=60,
            env=None if env is None else {**os.environ, **env})


class VerifyClaimsTest(unittest.TestCase):
    def assert_no_traceback(self, res):
        self.assertNotIn("Traceback", res.stdout + res.stderr)

    def assert_one_error_line(self, res):
        self.assertEqual(res.returncode, 2)
        self.assert_no_traceback(res)
        lines = res.stderr.strip().splitlines()
        self.assertEqual(len(lines), 1, res.stderr)
        self.assertTrue(lines[0].startswith("ERROR: "), lines[0])
        return lines[0]

    def test_empty_cell_fails_that_claim_only(self):
        res = run_script(
            [{"name": "recall_at_5", "expected": 0.5},
             {"name": "mrr", "expected": 0.75}],
            "id,recall_at_5,mrr\nq1,1,1\nq2,,0.5\n")
        self.assertEqual(res.returncode, 1)
        self.assertIn("FAIL: recall_at_5: data row 2 is empty", res.stdout)
        self.assertIn("PASS: mrr", res.stdout)
        self.assert_no_traceback(res)

    def test_short_row_counts_as_empty(self):
        res = run_script([{"name": "recall_at_5", "expected": 0.5}],
                         "id,recall_at_5\nq1,1\nq2\n")
        self.assertEqual(res.returncode, 1)
        self.assertIn("data row 2 is empty", res.stdout)
        self.assert_no_traceback(res)

    def test_non_numeric_cell_fails_claim(self):
        res = run_script([{"name": "recall_at_5", "expected": 0.5}],
                         "id,recall_at_5\nq1,1\nq2,abc\n")
        self.assertEqual(res.returncode, 1)
        self.assertIn("holds 'abc', not a number", res.stdout)
        self.assert_no_traceback(res)

    def test_non_ascii_cell_with_ascii_stdout_still_fails_claim(self):
        res = run_script([{"name": "recall_at_5", "expected": 0.5}],
                         "id,recall_at_5\nq1,1\nq2,n/a—\n",
                         env={"PYTHONIOENCODING": "ascii"})
        self.assertEqual(res.returncode, 1, res.stderr)
        self.assert_no_traceback(res)
        fails = [l for l in res.stdout.splitlines() if l.startswith("FAIL: recall_at_5")]
        self.assertEqual(len(fails), 1, res.stdout)

    def test_non_numeric_expected_fails_claim(self):
        res = run_script([{"name": "recall_at_5", "expected": "high"}],
                         "id,recall_at_5\nq1,1\n")
        self.assertEqual(res.returncode, 1)
        self.assertIn("expected and tolerance must be numbers", res.stdout)
        self.assert_no_traceback(res)

    def test_huge_integer_expected_fails_claim(self):
        raw = '[{"name": "recall_at_5", "expected": 1' + "0" * 400 + "}]"
        res = run_script(None, "id,recall_at_5\nq1,1\n", claims_raw=raw)
        self.assertEqual(res.returncode, 1, res.stderr)
        self.assert_no_traceback(res)
        fails = [l for l in res.stdout.splitlines() if l.startswith("FAIL: recall_at_5")]
        self.assertEqual(len(fails), 1, res.stdout)

    def test_huge_integer_cell_fails_claim(self):
        res = run_script([{"name": "recall_at_5", "expected": 0.5}],
                         "id,recall_at_5\nq1,1" + "0" * 400 + "\n")
        self.assertEqual(res.returncode, 1, res.stderr)
        self.assert_no_traceback(res)
        fails = [l for l in res.stdout.splitlines() if l.startswith("FAIL: recall_at_5")]
        self.assertEqual(len(fails), 1, res.stdout)

    def test_over_long_integer_in_claims_exits_2(self):
        raw = '[{"name": "recall_at_5", "expected": 1' + "0" * 5000 + "}]"
        res = run_script(None, "id,recall_at_5\nq1,1\n", claims_raw=raw)
        self.assert_one_error_line(res)

    def test_deeply_nested_claims_exits_2(self):
        res = run_script(None, "id,recall_at_5\nq1,1\n", claims_raw="[" * 100000 + "]" * 100000)
        self.assert_one_error_line(res)

    def test_missing_rows_file_exits_2(self):
        res = run_script([{"name": "a", "expected": 1}], None)
        line = self.assert_one_error_line(res)
        self.assertTrue(line.startswith("ERROR: file not found"), line)

    def test_missing_claims_file_exits_2(self):
        res = run_script(None, "id,a\nq1,1\n")
        line = self.assert_one_error_line(res)
        self.assertTrue(line.startswith("ERROR: file not found"), line)

    def test_claims_not_json_exits_2(self):
        res = run_script(None, "id,a\nq1,1\n", claims_raw="not json")
        self.assert_one_error_line(res)

    def test_claims_not_a_list_exits_2(self):
        res = run_script({"name": "x"}, "id,a\nq1,1\n")
        self.assert_one_error_line(res)

    def test_claim_without_expected_exits_2(self):
        res = run_script([{"name": "a"}], "id,a\nq1,1\n")
        self.assert_one_error_line(res)

    def test_empty_claims_list_fails(self):
        # Zero claims is zero evidence: the gate must not pass on "0/0".
        res = run_script([], "id,hit_at_5\nq1,1\n")
        self.assertEqual(res.returncode, 1, res.stdout + res.stderr)
        self.assert_no_traceback(res)
        lines = res.stdout.strip().splitlines()
        self.assertEqual(len(lines), 1, res.stdout)
        self.assertTrue(lines[0].startswith("FAIL: no claims"), lines[0])
        self.assertNotIn("claims pass", res.stdout)

    def test_help_names_the_per_question_column_hit_at_5(self):
        # A 0/1 per-question column is a hit rate, not Recall@k.
        res = subprocess.run([sys.executable, SCRIPT, "--help"],
                             capture_output=True, text=True, timeout=60)
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn("hit_at_5", res.stdout)
        self.assertNotIn("recall_at_5", res.stdout)

    def test_matching_claims_pass(self):
        res = run_script(
            [{"name": "recall_at_5", "expected": 0.5},
             {"name": "mrr", "expected": 0.75}],
            "id,recall_at_5,mrr\nq1,1,1\nq2,0,0.5\n")
        self.assertEqual(res.returncode, 0, res.stdout)
        self.assertIn("2/2 claims pass", res.stdout)

    def test_mismatched_claim_fails(self):
        res = run_script([{"name": "mrr", "expected": 0.9}], "id,mrr\nq1,1\nq2,0.5\n")
        self.assertEqual(res.returncode, 1, res.stdout)
        self.assertIn("FAIL: mrr", res.stdout)
        self.assertIn("0/1 claims pass", res.stdout)

    def test_claim_tolerance_is_inclusive(self):
        # Mean 0.75 against 0.5: a gap of exactly 0.25, exact in binary.
        rows = "id,mrr\nq1,1\nq2,0.5\n"
        res = run_script([{"name": "mrr", "expected": 0.5, "tolerance": 0.25}], rows)
        self.assertEqual(res.returncode, 0, res.stdout)
        res = run_script([{"name": "mrr", "expected": 0.5, "tolerance": 0.2}], rows)
        self.assertEqual(res.returncode, 1, res.stdout)

    def test_missing_column_fails_claim(self):
        res = run_script([{"name": "mrr", "expected": 1}], "id,hit_at_5\nq1,1\n")
        self.assertEqual(res.returncode, 1, res.stdout)
        self.assertIn("FAIL: mrr: column missing", res.stdout)
        self.assert_no_traceback(res)


if __name__ == "__main__":
    unittest.main()
