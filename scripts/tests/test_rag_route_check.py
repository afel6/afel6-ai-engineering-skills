"""Regression tests for scripts/rag-route-check.py.

Each test builds its inputs in a temp dir and runs the script. Run from
the repo root:

    python3 -m unittest discover -s scripts/tests -v

The suite proves the checker catches a routing decision made without
evidence — no keyword baseline, no paired cost and latency table,
thresholds written after the numbers, or an adoption the measured
gain does not support — and that it accepts a complete record whose
gain clears pre-registered thresholds.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "rag-route-check.py")
SCRIPT = os.path.normpath(SCRIPT)


def run_route(files, args=None):
    """Create a dir from {relative path: content}, run the script,
    return (returncode, stdout, stderr)."""
    with tempfile.TemporaryDirectory() as root:
        for rel, content in files.items():
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write(content)
        cmd = [sys.executable, SCRIPT, root] + (args or [])
        proc = subprocess.run(cmd, capture_output=True, text=True)
        return proc.returncode, proc.stdout, proc.stderr


def run_route_record(record, args=None):
    return run_route({"route.json": json.dumps(record)}, args=args)


def run_self_test(args=None):
    cmd = [sys.executable, SCRIPT, "--self-test"] + (args or [])
    proc = subprocess.run(cmd, capture_output=True, text=True)
    return proc.returncode, proc.stdout, proc.stderr


def complete_record(**overrides):
    record = {
        "question_set": "golden-100",
        "n_questions": 100,
        "current_pattern": "keyword",
        "candidate_pattern": "agentic",
        "baseline": {
            "pattern": "keyword", "correct": 78,
            "n_questions": 100, "latency_p50_ms": 420,
            "cost_per_query_usd": 0.004,
        },
        "candidate": {
            "pattern": "agentic", "correct": 86,
            "n_questions": 100, "latency_p50_ms": 2100,
            "cost_per_query_usd": 0.031,
        },
        "thresholds": {
            "min_quality_gain": 5,
            "max_latency_p50_ms": 3000,
            "max_cost_per_query_usd": 0.05,
            "pre_registered": True,
        },
        "decision": "adopt",
        "run_id": "run-test-1",
    }
    for key, value in overrides.items():
        if isinstance(value, dict) and isinstance(record.get(key), dict):
            record[key].update(value)
        else:
            record[key] = value
    return record


class TestCompleteRecord(unittest.TestCase):
    def test_complete_record_passes(self):
        code, out, _ = run_route_record(complete_record(), args=["--json"])
        data = json.loads(out)
        self.assertEqual(code, 0, out)
        self.assertTrue(any(
            f["id"] == "ROUTE-06" and f["severity"] == "PASS"
            for f in data["findings"]
        ))

    def test_keep_decision_passes_without_clearing_gain(self):
        # Keeping the simpler pattern needs the evidence present,
        # not a gain that clears the threshold.
        record = complete_record(decision="keep")
        record["candidate"]["correct"] = 79
        code, out, _ = run_route_record(record)
        self.assertEqual(code, 0, out)

    def test_json_output_has_shared_finding_format(self):
        code, out, _ = run_route_record(complete_record(), args=["--json"])
        data = json.loads(out)
        for finding in data["findings"]:
            for key in ("id", "severity", "file", "line", "message", "evidence", "remediation"):
                self.assertIn(key, finding)


class TestMissingInputs(unittest.TestCase):
    def test_empty_record_fails(self):
        code, out, _ = run_route_record({})
        self.assertEqual(code, 1, out)
        self.assertIn("ROUTE-01", out)

    def test_invalid_json_fails(self):
        code, out, _ = run_route({"route.json": "{not json"})
        self.assertEqual(code, 1, out)
        self.assertIn("ROUTE-01", out)

    def test_missing_baseline_fails(self):
        record = complete_record()
        del record["baseline"]
        code, out, _ = run_route_record(record)
        self.assertEqual(code, 1, out)
        self.assertIn("ROUTE-02", out)

    def test_missing_candidate_fails(self):
        record = complete_record()
        del record["candidate"]
        code, out, _ = run_route_record(record)
        self.assertEqual(code, 1, out)
        self.assertIn("ROUTE-03", out)

    def test_zero_scored_questions_fail(self):
        # No check passes on zero items: a baseline over no
        # questions is no baseline at all.
        record = complete_record()
        record["baseline"]["n_questions"] = 0
        record["baseline"]["correct"] = 0
        record["candidate"]["n_questions"] = 0
        record["candidate"]["correct"] = 0
        record["n_questions"] = 0
        code, out, _ = run_route_record(record)
        self.assertEqual(code, 1, out)
        self.assertIn("ROUTE-02", out)

    def test_baseline_without_keyword_warns(self):
        record = complete_record()
        record["baseline"]["pattern"] = "semantic"
        code, out, _ = run_route_record(record)
        self.assertEqual(code, 0, out)
        self.assertIn("ROUTE-02", out)
        self.assertIn("not 'keyword'", out)

    def test_baseline_without_keyword_warn_fails_strict(self):
        record = complete_record()
        record["baseline"]["pattern"] = "semantic"
        code, out, _ = run_route_record(record, args=["--strict"])
        self.assertEqual(code, 1, out)


class TestPairedTable(unittest.TestCase):
    def test_missing_cost_or_latency_fails(self):
        record = complete_record()
        del record["candidate"]["cost_per_query_usd"]
        code, out, _ = run_route_record(record)
        self.assertEqual(code, 1, out)
        self.assertIn("ROUTE-03", out)

    def test_different_question_sets_fail(self):
        record = complete_record()
        record["candidate"]["n_questions"] = 90
        record["candidate"]["correct"] = 80
        code, out, _ = run_route_record(record)
        self.assertEqual(code, 1, out)
        self.assertIn("ROUTE-03", out)
        self.assertIn("same question set", out)

    def test_record_count_disagreeing_with_arms_fails(self):
        record = complete_record(n_questions=120)
        code, out, _ = run_route_record(record)
        self.assertEqual(code, 1, out)
        self.assertIn("ROUTE-03", out)


class TestThresholds(unittest.TestCase):
    def test_missing_thresholds_fail(self):
        record = complete_record()
        del record["thresholds"]
        code, out, _ = run_route_record(record)
        self.assertEqual(code, 1, out)
        self.assertIn("ROUTE-04", out)

    def test_unregistered_thresholds_fail(self):
        record = complete_record()
        record["thresholds"]["pre_registered"] = False
        code, out, _ = run_route_record(record)
        self.assertEqual(code, 1, out)
        self.assertIn("ROUTE-04", out)
        self.assertIn("pre-registered", out)

    def test_missing_threshold_value_fails(self):
        record = complete_record()
        del record["thresholds"]["max_latency_p50_ms"]
        code, out, _ = run_route_record(record)
        self.assertEqual(code, 1, out)
        self.assertIn("ROUTE-04", out)


class TestAdoptionDecision(unittest.TestCase):
    def test_gain_below_minimum_fails_adoption(self):
        record = complete_record()
        record["candidate"]["correct"] = 80
        code, out, _ = run_route_record(record)
        self.assertEqual(code, 1, out)
        self.assertIn("ROUTE-05", out)
        self.assertIn("below the pre-registered minimum", out)

    def test_latency_above_maximum_fails_adoption(self):
        record = complete_record()
        record["candidate"]["latency_p50_ms"] = 5000
        code, out, _ = run_route_record(record)
        self.assertEqual(code, 1, out)
        self.assertIn("ROUTE-05", out)

    def test_cost_above_maximum_fails_adoption(self):
        record = complete_record()
        record["candidate"]["cost_per_query_usd"] = 0.09
        code, out, _ = run_route_record(record)
        self.assertEqual(code, 1, out)
        self.assertIn("ROUTE-05", out)

    def test_missing_decision_fails(self):
        record = complete_record()
        del record["decision"]
        code, out, _ = run_route_record(record)
        self.assertEqual(code, 1, out)
        self.assertIn("ROUTE-05", out)


class TestSelfTest(unittest.TestCase):
    def test_self_test_passes(self):
        code, out, _ = run_self_test()
        self.assertEqual(code, 0, out)
        for check_id in ("ROUTE-S1", "ROUTE-S2"):
            self.assertIn(check_id, out)
        self.assertIn("gain 86 - 78 = 8", out)


if __name__ == "__main__":
    unittest.main()
