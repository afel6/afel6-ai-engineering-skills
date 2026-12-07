"""Regression tests for scripts/loadtest-check.py.

Each test builds its inputs in a temp dir and runs the script. Run from
the repo root:

    python3 -m unittest discover -s scripts/tests -v

The suite proves what the checker catches and what it deliberately does
not judge — a checker that cannot tell an empty run from a passing one
cannot be trusted as a CI gate.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "loadtest-check.py")
SCRIPT = os.path.normpath(SCRIPT)


def run_check(content, args=None):
    """Write content to results.json in a temp dir, run the script on it,
    return (returncode, stdout, stderr)."""
    with tempfile.TemporaryDirectory() as root:
        path = os.path.join(root, "results.json")
        with open(path, "w") as f:
            f.write(content)
        cmd = [sys.executable, SCRIPT, path] + (args or [])
        proc = subprocess.run(cmd, capture_output=True, text=True)
        return proc.returncode, proc.stdout, proc.stderr


def run_self_test(args=None):
    cmd = [sys.executable, SCRIPT, "--self-test"] + (args or [])
    proc = subprocess.run(cmd, capture_output=True, text=True)
    return proc.returncode, proc.stdout, proc.stderr


def result(**overrides):
    """A passing flat-format result; overrides replace fields, and a
    value of None deletes the field."""
    base = {
        "tool": "k6",
        "duration_s": 600,
        "requests": 120000,
        "errors": 45,
        "p50_ms": 180,
        "p99_ms": 950,
        "p999_ms": 2100,
        "mean_ms": 210,
        "thresholds": {"p99_ms_max": 1000, "max_error_rate": 0.01},
    }
    for key, value in overrides.items():
        if value is None:
            base.pop(key, None)
        else:
            base[key] = value
    return json.dumps(base)


K6_SUMMARY = json.dumps({
    "metrics": {
        "http_req_duration": {"values": {
            "avg": 210.0, "p(50)": 180.0, "p(99)": 950.0, "p(99.9)": 2100.0}},
        "http_req_failed": {"values": {
            "rate": 0.000375, "passes": 45, "fails": 119955}},
        "http_reqs": {"values": {"count": 120000, "rate": 200.0}},
    },
    "state": {"testRunDurationMs": 600000},
    "thresholds": {"p99_ms_max": 1000, "max_error_rate": 0.01},
})


def k6_summary(failed, legacy=False):
    """A k6 summary of 1,000 requests; failed holds the http_req_failed
    Rate's values. k6 counts a Rate's true values as passes and its
    false values as fails, and http_req_failed is true for a failed
    request, so passes is the error count. legacy=True writes the
    --summary-export shape: each metric's values sit on the metric
    itself, a Rate's rate is named value, and there is no state."""
    metrics = {
        "http_req_duration": {
            "avg": 210.0, "p(50)": 180.0, "p(99)": 950.0, "p(99.9)": 2100.0},
        "http_req_failed": dict(failed),
        "http_reqs": {"count": 1000, "rate": 100.0},
    }
    if legacy:
        rate_values = metrics["http_req_failed"]
        if "rate" in rate_values:
            rate_values["value"] = rate_values.pop("rate")
        body = {"metrics": metrics}
    else:
        body = {"metrics": {name: {"values": values}
                            for name, values in metrics.items()},
                "state": {"testRunDurationMs": 10000}}
    body["thresholds"] = {"p99_ms_max": 1000, "max_error_rate": 0.01}
    return json.dumps(body)


class TestPassingRun(unittest.TestCase):
    def test_safe_run_passes(self):
        code, out, _ = run_check(result())
        self.assertEqual(code, 0, out)
        self.assertIn("LOAD-08", out)
        self.assertIn("120000 requests", out)

    def test_safe_run_json_reports_counts(self):
        code, out, _ = run_check(result(), args=["--json"])
        self.assertEqual(code, 0, out)
        data = json.loads(out)
        self.assertEqual(data["summary"]["n_requests"], 120000)
        self.assertAlmostEqual(data["summary"]["error_rate"], 0.000375)
        self.assertEqual(data["failed"], 0)

    def test_k6_native_summary_passes(self):
        code, out, _ = run_check(K6_SUMMARY)
        self.assertEqual(code, 0, out)
        self.assertIn("120000 requests", out)

    def test_error_rate_computed_from_counts(self):
        # No error_rate field: 45 / 120000 must be computed, not assumed 0.
        code, out, _ = run_check(result(error_rate=None))
        self.assertEqual(code, 0, out)
        self.assertIn("error rate 0.0004", out)


class TestEmptyEvaluation(unittest.TestCase):
    def test_zero_requests_fails_load01(self):
        code, out, _ = run_check(result(requests=0))
        self.assertEqual(code, 1, out)
        self.assertIn("LOAD-01", out)
        self.assertIn("zero requests", out)

    def test_missing_requests_fails_load01(self):
        code, out, _ = run_check(result(requests=None))
        self.assertEqual(code, 1, out)
        self.assertIn("LOAD-01", out)

    def test_zero_requests_fails_even_with_thresholds(self):
        # A gate with no evidence cannot pass: thresholds are declared,
        # but nothing was measured against them.
        code, out, _ = run_check(result(requests=0, errors=0))
        self.assertEqual(code, 1, out)
        self.assertIn("LOAD-01", out)

    def test_invalid_json_fails(self):
        code, out, _ = run_check("{not json")
        self.assertEqual(code, 1, out)
        self.assertIn("LOAD-01", out)


class TestMeanOnly(unittest.TestCase):
    def test_mean_only_fails_load02(self):
        code, out, _ = run_check(result(p99_ms=None))
        self.assertEqual(code, 1, out)
        self.assertIn("LOAD-02", out)
        self.assertIn("mean", out)

    def test_no_latency_at_all_fails_load02(self):
        code, out, _ = run_check(result(p99_ms=None, mean_ms=None, p50_ms=None))
        self.assertEqual(code, 1, out)
        self.assertIn("LOAD-02", out)


class TestPreRegistration(unittest.TestCase):
    def test_missing_thresholds_fails_load03(self):
        code, out, _ = run_check(result(thresholds=None))
        self.assertEqual(code, 1, out)
        self.assertIn("LOAD-03", out)

    def test_incomplete_thresholds_fails_load03(self):
        code, out, _ = run_check(result(thresholds={"p99_ms_max": 1000}))
        self.assertEqual(code, 1, out)
        self.assertIn("LOAD-03", out)
        self.assertIn("max_error_rate", out)

    def test_incomplete_thresholds_other_side_fails_load03(self):
        code, out, _ = run_check(result(thresholds={"max_error_rate": 0.01}))
        self.assertEqual(code, 1, out)
        self.assertIn("LOAD-03", out)
        self.assertIn("p99_ms_max", out)


class TestThresholdBreaches(unittest.TestCase):
    def test_error_rate_above_max_fails_load04(self):
        code, out, _ = run_check(result(errors=2400))
        self.assertEqual(code, 1, out)
        self.assertIn("LOAD-04", out)
        self.assertIn("0.0200", out)

    def test_missing_error_count_fails_load04(self):
        code, out, _ = run_check(result(errors=None))
        self.assertEqual(code, 1, out)
        self.assertIn("LOAD-04", out)

    def test_p99_above_max_fails_load05(self):
        code, out, _ = run_check(result(p99_ms=1400))
        self.assertEqual(code, 1, out)
        self.assertIn("LOAD-05", out)
        self.assertIn("1400", out)

    def test_p99_exactly_at_max_passes(self):
        code, out, _ = run_check(result(p99_ms=1000))
        self.assertEqual(code, 0, out)


class TestK6RateMetric(unittest.TestCase):
    def test_failed_requests_are_the_rate_passes(self):
        code, out, _ = run_check(
            k6_summary({"rate": 0.05, "passes": 50, "fails": 950}))
        self.assertEqual(code, 1, out)
        self.assertIn("LOAD-04", out)
        self.assertIn("errors: 50 of 1000 requests", out)

    def test_error_rate_comes_from_passes_when_rate_is_absent(self):
        # 5 failed of 1,000 is 0.005, inside the 0.01 maximum; reading
        # the 995 successful requests as errors would fail the run.
        code, out, _ = run_check(k6_summary({"passes": 5, "fails": 995}))
        self.assertEqual(code, 0, out)
        self.assertIn("error rate 0.0050", out)

    def test_fails_alone_is_not_an_error_count(self):
        code, out, _ = run_check(k6_summary({"fails": 995}))
        self.assertEqual(code, 1, out)
        self.assertIn("LOAD-04", out)
        self.assertIn("error count missing", out)

    def test_summary_export_shape_is_read(self):
        code, out, _ = run_check(
            k6_summary({"rate": 0.05, "passes": 50, "fails": 950},
                       legacy=True))
        self.assertEqual(code, 1, out)
        self.assertNotIn("LOAD-01", out)
        self.assertNotIn("LOAD-02", out)
        self.assertIn("error rate 0.0500", out)
        self.assertIn("errors: 50 of 1000 requests", out)


class TestWarnings(unittest.TestCase):
    def test_missing_p999_warns_load06(self):
        code, out, _ = run_check(result(p999_ms=None))
        self.assertEqual(code, 0, out)
        self.assertIn("LOAD-06", out)

    def test_missing_duration_warns_load07(self):
        code, out, _ = run_check(result(duration_s=None))
        self.assertEqual(code, 0, out)
        self.assertIn("LOAD-07", out)

    def test_strict_makes_warnings_fail(self):
        code, out, _ = run_check(result(p999_ms=None), args=["--strict"])
        self.assertEqual(code, 1, out)
        self.assertIn("LOAD-06", out)


class TestSelfTest(unittest.TestCase):
    def test_self_test_passes(self):
        code, out, _ = run_self_test()
        self.assertEqual(code, 0, out)
        self.assertIn("LOAD-S1", out)
        self.assertIn("LOAD-S2", out)
        self.assertIn("LOAD-S3", out)


if __name__ == "__main__":
    unittest.main()
