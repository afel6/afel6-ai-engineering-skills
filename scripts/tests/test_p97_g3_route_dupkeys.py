"""g3 p97: a routing record that states a key twice is refused (probe RP-P13)."""
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "rag-route-check.py")
RECORD = ('{"question_set": "golden-100", "n_questions": 100, "current_pattern": "keyword", '
          '"candidate_pattern": "agentic", "baseline": {"pattern": "keyword", "correct": 78, "n_questions": 100, '
          '"latency_p50_ms": 420, "cost_per_query_usd": 0.004}, "candidate": {"pattern": "agentic", "correct": 86, '
          '"n_questions": 100, "latency_p50_ms": 2100, "cost_per_query_usd": 0.031}, "thresholds": {"min_quality_gain": 5, '
          '"max_latency_p50_ms": 3000, "max_cost_per_query_usd": 0.05, PRE}, "decision": "adopt", "run_id": "r1"}')


def run(text):
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "route.json")
        with open(path, "w", encoding="utf-8") as f:
            f.write(text)
        p = subprocess.run([sys.executable, SCRIPT, path], capture_output=True, text=True, encoding="utf-8")
        return p.returncode, p.stdout + p.stderr


class DuplicateKeys(unittest.TestCase):
    def test_key_stated_twice_fails(self):
        rc, out = run(RECORD.replace("PRE", '"pre_registered": false, "pre_registered": true'))
        self.assertEqual(rc, 1, out)
        self.assertIn("ROUTE-01", out)

    def test_clean_record_still_passes(self):
        rc, out = run(RECORD.replace("PRE", '"pre_registered": true'))
        self.assertEqual(rc, 0, out)


if __name__ == "__main__":
    unittest.main()
