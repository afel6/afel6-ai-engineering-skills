"""P97 grader g2: LOAD-04 must gate on the worse of the error count and
the stated error rate, also when the two agree within the 0.0005 band.

Before this fix 400 errors on 540,000 requests (0.074%) passed a 0.05%
maximum because the stated rate 0.0003 was close enough to count as
agreeing and the gate read only the stated rate.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "loadtest-check.py"
TH = {"p99_ms_max": 350, "max_error_rate": 0.0005}


def run(obj):
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "result.json"
        p.write_text(json.dumps(obj), encoding="utf-8")
        r = subprocess.run([sys.executable, str(SCRIPT), str(p), "--json"], capture_output=True,
                           text=True, encoding="utf-8")
        return r.returncode, {f["id"] for f in json.loads(r.stdout)["findings"] if f.get("severity") == "FAIL"}


class GateOnTheWorseFigure(unittest.TestCase):
    def test_flat_count_over_max_with_low_stated_rate(self):
        code, ids = run({"requests": 540000, "errors": 400, "error_rate": 0.0003, "p50_ms": 40,
                         "p99_ms": 300, "p999_ms": 800, "duration_s": 1800, "thresholds": TH})
        self.assertEqual(code, 1)
        self.assertIn("LOAD-04", ids)

    def test_k6_passes_over_max_with_low_stated_rate(self):
        code, ids = run({"metrics": {"http_req_duration": {"avg": 48, "p(50)": 40, "p(99)": 290, "p(99.9)": 800},
                                     "http_req_failed": {"value": 0.0003, "passes": 400, "fails": 539600},
                                     "http_reqs": {"count": 540000}},
                         "state": {"testRunDurationMs": 1800000}, "thresholds": TH})
        self.assertEqual(code, 1)
        self.assertIn("LOAD-04", ids)

    def test_both_figures_under_max_still_pass(self):
        code, ids = run({"requests": 540000, "errors": 200, "error_rate": 0.00037, "p50_ms": 40,
                         "p99_ms": 300, "p999_ms": 800, "duration_s": 1800, "thresholds": TH})
        self.assertEqual((code, ids), (0, set()))


if __name__ == "__main__":
    unittest.main()
