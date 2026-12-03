"""Regression tests for scripts/rag-eval.py.

Each test builds its inputs in a temp dir and runs the script. Run from
the repo root:

    python3 -m unittest discover -s scripts/tests -v

The suite proves what the evaluator catches and what it deliberately does
not judge — an evaluator that cannot tell a grounded citation from an
ungrounded one cannot be trusted as a CI gate.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "rag-eval.py")
SCRIPT = os.path.normpath(SCRIPT)


def run_rag(files, args=None):
    """Create an eval dir from {relative path: content}, run the script,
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


def run_rag_file(content, args=None):
    return run_rag({"eval.jsonl": content}, args=args)


def run_self_test(args=None):
    cmd = [sys.executable, SCRIPT, "--self-test"] + (args or [])
    proc = subprocess.run(cmd, capture_output=True, text=True)
    return proc.returncode, proc.stdout, proc.stderr


KNOWN_ROWS = "\n".join([
    json.dumps({"query": "q1", "retrieved": ["A", "C", "D", "E", "F"], "relevant": ["A", "B"], "answer": "The answer is here.", "cited": []}),
    json.dumps({"query": "q2", "retrieved": ["Y", "Z", "X"], "relevant": ["X"], "answer": "See the document.", "cited": []}),
    json.dumps({"query": "q3", "retrieved": ["P", "Q"], "relevant": ["M", "N"], "answer": "Nothing found.", "cited": []}),
]) + "\n"


class TestMetrics(unittest.TestCase):
    def test_metrics_on_known_rows(self):
        # Row 1: R@5 0.5, R@10 0.5, MRR 1.0, P@5 0.2
        # Row 2: R@5 1.0, R@10 1.0, MRR 1/3, P@5 0.2
        # Row 3: R@5 0.0, R@10 0.0, MRR 0.0, P@5 0.0
        code, out, _ = run_rag_file(KNOWN_ROWS, args=["--json"])
        data = json.loads(out)
        self.assertEqual(data["summary"]["n_scored"], 3)
        self.assertAlmostEqual(data["summary"]["recall5"], 0.5)
        self.assertAlmostEqual(data["summary"]["recall10"], 0.5)
        self.assertAlmostEqual(data["summary"]["mrr"], 4 / 9, places=3)
        self.assertAlmostEqual(data["summary"]["precision5"], 2 / 15, places=3)

    def test_threshold_below_metric_fails(self):
        code, out, _ = run_rag_file(KNOWN_ROWS, args=["--min-recall5", "0.9"])
        self.assertEqual(code, 1, out)
        self.assertIn("RAG-04", out)
        self.assertIn("below the threshold", out)

    def test_threshold_above_metric_passes(self):
        # Warnings (the retrieval miss) do not fail without --strict.
        code, out, _ = run_rag_file(KNOWN_ROWS, args=["--min-recall5", "0.4"])
        self.assertEqual(code, 0, out)


class TestCitations(unittest.TestCase):
    def test_citation_to_unretrieved_doc_flagged(self):
        row = json.dumps({
            "query": "q1", "retrieved": ["D1", "D2"], "relevant": ["D1"],
            "answer": "The filing says so.", "cited": ["D9"],
        }) + "\n"
        code, out, _ = run_rag_file(row)
        self.assertEqual(code, 1, out)
        self.assertIn("RAG-01", out)
        self.assertIn("never retrieved", out)

    def test_numeric_claim_without_citation_flagged(self):
        row = json.dumps({
            "query": "What was the revenue?",
            "retrieved": ["D1"], "relevant": ["D1"],
            "answer": "Revenue was 5.2 billion.", "cited": [],
        }) + "\n"
        code, out, _ = run_rag_file(row)
        self.assertEqual(code, 1, out)
        self.assertIn("RAG-02", out)

    def test_numeric_claim_with_citation_not_flagged(self):
        row = json.dumps({
            "query": "What was the revenue?",
            "retrieved": ["D1"], "relevant": ["D1"],
            "answer": "Revenue was 5.2 billion.", "cited": ["D1"],
        }) + "\n"
        code, out, _ = run_rag_file(row)
        self.assertEqual(code, 0, out)
        self.assertNotIn("RAG-02", out)

    def test_number_echoed_from_query_not_flagged(self):
        # The year comes from the question, not from the answer's claims.
        row = json.dumps({
            "query": "What happened in 2024?",
            "retrieved": ["D1"], "relevant": ["D1"],
            "answer": "In 2024 the company changed its name.", "cited": [],
        }) + "\n"
        code, out, _ = run_rag_file(row)
        self.assertEqual(code, 0, out)
        self.assertNotIn("RAG-02", out)


class TestDiagnosis(unittest.TestCase):
    def test_worst_rows_report_retrieval_miss(self):
        code, out, _ = run_rag_file(KNOWN_ROWS)
        self.assertIn("Worst rows by Recall@5", out)
        self.assertIn("retrieval miss", out)
        self.assertIn("q3", out)

    def test_empty_relevant_row_warned_and_skipped(self):
        rows = "\n".join([
            json.dumps({"query": "q1", "retrieved": ["A"], "relevant": ["A"], "answer": "Yes.", "cited": []}),
            json.dumps({"query": "q2", "retrieved": ["B"], "relevant": [], "answer": "Yes.", "cited": []}),
        ]) + "\n"
        code, out, _ = run_rag_file(rows, args=["--json"])
        data = json.loads(out)
        self.assertEqual(data["summary"]["n_scored"], 1)
        self.assertEqual(data["summary"]["recall5"], 1.0)
        self.assertIn("RAG-05", out)

    def test_json_output_has_shared_finding_format(self):
        code, out, _ = run_rag_file(KNOWN_ROWS, args=["--json"])
        data = json.loads(out)
        for finding in data["findings"]:
            for key in ("id", "severity", "file", "line", "message", "evidence", "remediation"):
                self.assertIn(key, finding)


class TestEmptyEvaluation(unittest.TestCase):
    def test_empty_file_with_minimum_fails(self):
        # The gate case: zero scored questions cannot satisfy a minimum.
        code, out, _ = run_rag_file("", args=["--min-recall5", "0.8"])
        self.assertEqual(code, 1, out)
        self.assertIn("RAG-04", out)
        self.assertIn("no questions were scored", out)
        self.assertIn("0 scored rows", out)

    def test_empty_file_with_minimum_fails_json(self):
        code, out, _ = run_rag_file("", args=["--min-recall5", "0.8", "--json"])
        self.assertEqual(code, 1, out)
        data = json.loads(out)
        self.assertEqual(data["summary"]["n_scored"], 0)
        self.assertTrue(any(
            f["id"] == "RAG-04" and f["severity"] == "FAIL"
            for f in data["findings"]
        ))

    def test_all_rows_unscored_with_minimum_fails(self):
        # Non-empty file, but every row lists no relevant docs, so
        # nothing is scored — the gate must still fail.
        rows = "\n".join([
            json.dumps({"query": "q1", "retrieved": ["A"], "relevant": [], "answer": "Yes.", "cited": []}),
            json.dumps({"query": "q2", "retrieved": ["B"], "relevant": [], "answer": "Yes.", "cited": []}),
        ]) + "\n"
        code, out, _ = run_rag_file(rows, args=["--min-recall5", "0.8", "--json"])
        self.assertEqual(code, 1, out)
        data = json.loads(out)
        self.assertEqual(data["summary"]["n_scored"], 0)
        self.assertTrue(any(f["id"] == "RAG-04" for f in data["findings"]))

    def test_empty_file_without_threshold_reports_zero(self):
        # Diagnostic run: no gate requested, so no gate fails — but the
        # count is still reported honestly and no pass is claimed.
        code, out, _ = run_rag_file("", args=["--json"])
        self.assertEqual(code, 0, out)
        data = json.loads(out)
        self.assertEqual(data["summary"]["n_scored"], 0)
        self.assertEqual(data["summary"]["n_rows"], 0)
        self.assertFalse(any(f["id"] == "RAG-04" for f in data["findings"]))

    def test_passing_run_carries_scored_count(self):
        code, out, _ = run_rag_file(KNOWN_ROWS, args=["--min-recall5", "0.4"])
        self.assertEqual(code, 0, out)
        self.assertIn("3 scored rows", out)

    def test_failing_run_carries_scored_count(self):
        code, out, _ = run_rag_file(KNOWN_ROWS, args=["--min-recall5", "0.9", "--json"])
        self.assertEqual(code, 1, out)
        data = json.loads(out)
        self.assertEqual(data["summary"]["n_scored"], 3)
        self.assertTrue(any(f["id"] == "RAG-04" for f in data["findings"]))
        code2, out2, _ = run_rag_file(KNOWN_ROWS, args=["--min-recall5", "0.9"])
        self.assertIn("3 scored rows", out2)


class TestSelfTest(unittest.TestCase):
    def test_self_test_passes(self):
        code, out, _ = run_self_test()
        self.assertEqual(code, 0, out)
        for check_id in ("RAG-S1", "RAG-S2", "RAG-S3"):
            self.assertIn(check_id, out)
        self.assertIn("0.911", out)
        self.assertIn("0.868", out)


if __name__ == "__main__":
    unittest.main()
