"""Regression tests for scripts/rag-eval.py.

Each test builds its inputs in a temp dir and runs the script. Run from
the repo root:

    python3 -m unittest discover -s scripts/tests -v

The suite proves what the evaluator catches and what it deliberately does
not judge — an evaluator that cannot tell a grounded citation from an
ungrounded one cannot be trusted as a CI gate.
"""

import functools
import json
import os
import subprocess
import sys
import tempfile
import types
import unittest
from unittest import mock

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "rag-eval.py")
SCRIPT = os.path.normpath(SCRIPT)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import script_runs  # noqa: E402


def run_rag(files, args=None, env=None):
    """Create an eval dir from {relative path: content}, run the script
    (with env as its environment when given), return
    (returncode, stdout, stderr)."""
    with tempfile.TemporaryDirectory() as root:
        for rel, content in files.items():
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(content)
        cmd = [sys.executable, SCRIPT, root] + (args or [])
        proc = subprocess.run(cmd, capture_output=True, text=True,
                              encoding="utf-8", errors="replace", env=env,
                              timeout=script_runs.RUN_TIMEOUT_SECONDS)
        return proc.returncode, proc.stdout, proc.stderr


def run_rag_file(content, args=None, env=None):
    return run_rag({"eval.jsonl": content}, args=args, env=env)


def run_self_test(args=None):
    cmd = [sys.executable, SCRIPT, "--self-test"] + (args or [])
    proc = subprocess.run(cmd, capture_output=True, text=True,
                          encoding="utf-8", errors="replace")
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

    def test_self_test_pins_recall_as_share_of_relevant_docs(self):
        code, out, _ = run_self_test(["--json"])
        self.assertEqual(code, 0, out)
        s4 = [f for f in json.loads(out)["findings"] if f["id"] == "RAG-S4"]
        self.assertEqual(len(s4), 1, out)
        self.assertEqual(s4[0]["severity"], "PASS", s4[0])
        self.assertIn("0.5", s4[0]["message"])

    def test_self_test_fails_a_hit_rate_recall(self):
        # One of two relevant docs retrieved is a hit (1.0) but Recall@5 0.5.
        module = load_rag_eval_module()
        module.recall_at_k = lambda retrieved, relevant, k: (
            None if not relevant else float(bool(set(relevant) & set(retrieved[:k]))))
        findings, failed, _ = module.self_test()
        s4 = [f for f in findings if f["id"] == "RAG-S4"]
        self.assertEqual(len(s4), 1, findings)
        self.assertEqual(s4[0]["severity"], "FAIL", s4[0])
        self.assertGreater(failed, 0)

    def test_usage_text_runs_python_not_python3(self):
        doc = load_rag_eval_module().__doc__
        self.assertIn("python rag-eval.py --self-test", doc)
        self.assertNotIn("python3 ", doc)


def load_rag_eval_module():
    """Load rag-eval.py as a module, for the stub-NLI unit tests."""
    import importlib.util
    spec = importlib.util.spec_from_file_location("rag_eval", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def claim_row(claim_text, passage_text, cited=("D1",)):
    return json.dumps({
        "query": "q1", "retrieved": ["D1"], "relevant": ["D1"],
        "answer": "See the cited passage.",
        "cited": list(cited),
        "claims": [{"text": claim_text, "cited": list(cited)}],
        "passages": {"D1": passage_text},
    }) + "\n"


class TestClaimSupport(unittest.TestCase):
    def test_supported_claim_passes_proxy(self):
        row = claim_row(
            "Revenue was 5.2 billion.",
            "Revenue in 2024 was 5.2 billion dollars.",
        )
        code, out, _ = run_rag_file(row, args=["--json"])
        data = json.loads(out)
        self.assertEqual(code, 0, out)
        self.assertTrue(any(
            f["id"] == "RAG-08" and f["severity"] == "PASS"
            for f in data["findings"]
        ))

    def test_unsupported_claim_fails_proxy(self):
        row = claim_row(
            "The company acquired a rival in 2023.",
            "Revenue in 2024 was 5.2 billion dollars.",
        )
        code, out, _ = run_rag_file(row)
        self.assertEqual(code, 1, out)
        self.assertIn("RAG-08", out)
        self.assertIn("lexical claim-coverage proxy", out)
        self.assertIn("not entailment", out)

    def test_proxy_cannot_catch_a_contradiction(self):
        # "Revenue rose sharply" shares every content word with
        # "Revenue fell sharply" and says the opposite. The proxy
        # passes it — shared words are not support — and only the
        # NLI hook or a human reading can catch it. This test pins
        # that limit: the proxy must not claim entailment.
        row = claim_row(
            "Revenue rose sharply.",
            "Revenue fell sharply.",
        )
        code, out, _ = run_rag_file(row, args=["--json"])
        data = json.loads(out)
        self.assertEqual(code, 0, out)
        self.assertTrue(any(
            f["id"] == "RAG-08" and f["severity"] == "PASS"
            for f in data["findings"]
        ))

    def test_claim_without_passage_text_warns_not_fails(self):
        row = json.dumps({
            "query": "q1", "retrieved": ["D1"], "relevant": ["D1"],
            "answer": "See the cited passage.",
            "cited": ["D1"],
            "claims": [{"text": "Revenue was 5.2 billion.", "cited": ["D1"]}],
        }) + "\n"
        code, out, _ = run_rag_file(row)
        self.assertEqual(code, 0, out)
        self.assertIn("RAG-08", out)
        self.assertIn("cannot be checked", out)

    def test_rows_without_claims_skip_rag08(self):
        row = json.dumps({
            "query": "q1", "retrieved": ["D1"], "relevant": ["D1"],
            "answer": "No numbers here.", "cited": ["D1"],
        }) + "\n"
        code, out, _ = run_rag_file(row, args=["--json"])
        data = json.loads(out)
        self.assertEqual(code, 0, out)
        self.assertTrue(any(
            f["id"] == "RAG-08" and f["severity"] == "SKIP"
            for f in data["findings"]
        ))

    def test_coverage_threshold_is_pre_registered_and_honoured(self):
        # Half the claim's content words appear in the passage:
        # coverage 0.5 passes the 0.2 default, fails a 0.8 floor.
        row = claim_row(
            "Revenue grew in the fourth quarter.",
            "Revenue grew while costs stayed flat.",
        )
        code, _, _ = run_rag_file(row)
        self.assertEqual(code, 0)
        code, out, _ = run_rag_file(
            row, args=["--min-claim-coverage", "0.8"]
        )
        self.assertEqual(code, 1, out)
        self.assertIn("RAG-08", out)

    def test_unavailable_nli_model_skips_cleanly(self):
        # A stand-in transformers whose pipeline cannot load the model:
        # the hook must skip, not crash and not fail.
        code, out, _ = run_rag_with_transformers(UNLOADABLE_TRANSFORMERS)
        self.assertEqual(code, 0, out)
        self.assertIn("RAG-08", out)
        self.assertIn("skipped", out.lower())
        self.assertIn(UNLOADABLE_REASON, out)

    def test_stub_nli_entailment_decides(self):
        module = load_rag_eval_module()
        rows = [(1, {
            "query": "q1", "retrieved": ["D1"], "relevant": ["D1"],
            "answer": "See the cited passage.",
            "cited": ["D1"],
            "claims": [{"text": "Revenue rose sharply.", "cited": ["D1"]}],
            "passages": {"D1": "Revenue fell sharply."},
        })]
        # The proxy passes this (shared words); the stub NLI
        # refuses it, and the NLI verdict fails the run.
        findings, _, _ = module.evaluate(
            rows, nli=lambda premise, hypo: (False, 0.1)
        )
        self.assertTrue(any(
            f["id"] == "RAG-08" and f["severity"] == "FAIL"
            and "NLI hook" in f["message"]
            for f in findings
        ))
        findings, _, _ = module.evaluate(
            rows, nli=lambda premise, hypo: (True, 0.9)
        )
        self.assertFalse(any(
            f["id"] == "RAG-08" and f["severity"] == "FAIL"
            for f in findings
        ))


class TestClaimSupportArabic(unittest.TestCase):
    def test_pure_arabic_claim_against_unrelated_passage_fails(self):
        # The old [a-z0-9]+ tokeniser stripped the whole claim to
        # an empty word set, so this unsupported Arabic claim passed
        # by having nothing to fail on. It must fail now.
        row = claim_row(
            "نجيب محفوظ كاتب مصري",
            "الإيرادات ارتفعت في الربع الرابع",
        )
        code, out, _ = run_rag_file(row)
        self.assertEqual(code, 1, out)
        self.assertIn("RAG-08", out)
        self.assertIn("lexical claim-coverage proxy 0.00", out)

    def test_pure_arabic_claim_against_supporting_passage_passes(self):
        row = claim_row(
            "نجيب محفوظ كاتب مصري",
            "نجيب محفوظ كاتب مصري مشهور",
        )
        code, out, _ = run_rag_file(row, args=["--json"])
        data = json.loads(out)
        self.assertEqual(code, 0, out)
        self.assertTrue(any(
            f["id"] == "RAG-08" and f["severity"] == "PASS"
            for f in data["findings"]
        ))

    def test_mixed_arabic_and_english_claim_works(self):
        # Half the content words are Arabic, half English: the
        # supporting passage passes, the unrelated one fails.
        row = claim_row(
            "نجيب محفوظ wrote أولاد حارتنا",
            "نجيب محفوظ wrote أولاد حارتنا in 1959",
        )
        code, out, _ = run_rag_file(row, args=["--json"])
        data = json.loads(out)
        self.assertEqual(code, 0, out)
        self.assertTrue(any(
            f["id"] == "RAG-08" and f["severity"] == "PASS"
            for f in data["findings"]
        ))
        row = claim_row(
            "نجيب محفوظ wrote أولاد حارتنا",
            "Revenue in 2024 was 5.2 billion dollars.",
        )
        code, out, _ = run_rag_file(row)
        self.assertEqual(code, 1, out)
        self.assertIn("RAG-08", out)

    def test_arabic_claim_coverage_is_measured_not_none(self):
        # Direct unit check: Arabic words are content words now,
        # so coverage is a number, not the None that used to mean
        # "nothing to check".
        module = load_rag_eval_module()
        self.assertEqual(
            module.claim_coverage(
                "نجيب محفوظ كاتب مصري",
                "نجيب محفوظ كاتب مصري مشهور",
            ),
            1.0,
        )
        self.assertEqual(
            module.claim_coverage(
                "نجيب محفوظ كاتب مصري",
                "الإيرادات ارتفعت في الربع الرابع",
            ),
            0.0,
        )
        self.assertEqual(
            module.claim_content_words("السنة ١٩٨٨"),
            {"السنة", "١٩٨٨"},
        )

    def test_claim_with_no_content_words_is_skipped_never_passed(self):
        # A claim of stopwords only has nothing to check: it is
        # warned and skipped, and must never produce a RAG-08 PASS
        # — not on its own, and not beside a passing claim, where
        # the PASS summary must count only the checked claim.
        row = claim_row("What is it?", "Revenue was 5.2 billion.")
        code, out, _ = run_rag_file(row, args=["--json"])
        data = json.loads(out)
        self.assertEqual(code, 0, out)
        self.assertTrue(any(
            f["id"] == "RAG-08" and f["severity"] == "WARN"
            and "skipped" in f["message"]
            and "not counted as passing" in f["message"]
            for f in data["findings"]
        ))
        self.assertFalse(any(
            f["id"] == "RAG-08" and f["severity"] == "PASS"
            for f in data["findings"]
        ))
        rows = claim_row(
            "Revenue was 5.2 billion.",
            "Revenue in 2024 was 5.2 billion dollars.",
        ) + claim_row("What is it?", "Revenue was 5.2 billion.")
        # Two rows in one file: the second claim_row call builds a
        # second line, so both claims are checked in one run.
        code, out, _ = run_rag_file(rows, args=["--json"])
        data = json.loads(out)
        self.assertEqual(code, 0, out)
        passed = [
            f for f in data["findings"]
            if f["id"] == "RAG-08" and f["severity"] == "PASS"
        ]
        self.assertEqual(len(passed), 1)
        self.assertIn("all 1 checked claims passed", passed[0]["message"])
        self.assertTrue(any(
            f["id"] == "RAG-08" and f["severity"] == "WARN"
            and "skipped" in f["message"]
            for f in data["findings"]
        ))


class TestJudgeReport(unittest.TestCase):
    def test_nli_failure_is_warn_when_judge_uncalibrated(self):
        # Same stub refusal as the test above, but with no report
        # vouching for the judge: the verdict becomes a warning
        # that it is untrusted, and the proxy still stands — here
        # the proxy passes, so nothing fails the run.
        module = load_rag_eval_module()
        rows = [(1, {
            "query": "q1", "retrieved": ["D1"], "relevant": ["D1"],
            "answer": "See the cited passage.",
            "cited": ["D1"],
            "claims": [{"text": "Revenue rose sharply.", "cited": ["D1"]}],
            "passages": {"D1": "Revenue fell sharply."},
        })]
        findings, _, _ = module.evaluate(
            rows, nli=lambda premise, hypo: (False, 0.1),
            judge_calibrated=False,
        )
        untrusted = [f for f in findings if "untrusted" in f["message"]]
        self.assertEqual(len(untrusted), 1, findings)
        self.assertEqual(
            (untrusted[0]["id"], untrusted[0]["severity"]), ("RAG-08", "WARN"))
        # The remediation names judge-eval.py where it ships: beside
        # this script.
        self.assertIn("judge-eval.py (bundled beside this script)",
                      untrusted[0]["remediation"])
        self.assertNotIn("scripts/judge-eval.py", untrusted[0]["remediation"])
        self.assertFalse(any(
            f["id"] == "RAG-08" and f["severity"] == "FAIL"
            for f in findings
        ))
        self.assertFalse(any(
            f["id"] == "RAG-08" and f["severity"] == "PASS"
            for f in findings
        ))

    def test_nli_failure_is_fail_when_judge_calibrated(self):
        # A calibrated judge's refusal still fails the run.
        module = load_rag_eval_module()
        rows = [(1, {
            "query": "q1", "retrieved": ["D1"], "relevant": ["D1"],
            "answer": "See the cited passage.",
            "cited": ["D1"],
            "claims": [{"text": "Revenue rose sharply.", "cited": ["D1"]}],
            "passages": {"D1": "Revenue fell sharply."},
        })]
        findings, _, _ = module.evaluate(
            rows, nli=lambda premise, hypo: (False, 0.1),
            judge_calibrated=True,
        )
        self.assertTrue(any(
            f["id"] == "RAG-08" and f["severity"] == "FAIL"
            and "NLI hook" in f["message"]
            for f in findings
        ))

    def test_load_judge_calibration(self):
        module = load_rag_eval_module()
        with tempfile.TemporaryDirectory() as root:
            good = os.path.join(root, "good.json")
            with open(good, "w") as f:
                json.dump({"calibrated": True, "n": 50}, f)
            self.assertTrue(module.load_judge_calibration(good))
            bad = os.path.join(root, "bad.json")
            with open(bad, "w") as f:
                json.dump({"calibrated": False, "n": 50}, f)
            self.assertFalse(module.load_judge_calibration(bad))
            broken = os.path.join(root, "broken.json")
            with open(broken, "w") as f:
                f.write("{not json")
            self.assertFalse(module.load_judge_calibration(broken))
            self.assertFalse(module.load_judge_calibration(
                os.path.join(root, "missing.json")))

    def test_judge_report_without_nli_model_is_warn(self):
        # A report with no NLI hook is ignored and reported as a
        # loud warning, not a quiet skip: the report gates nothing
        # and the lexical proxy runs uncalibrated.
        row = claim_row(
            "Revenue was 5.2 billion.",
            "Revenue in 2024 was 5.2 billion dollars.",
        )
        code, out, _ = run_rag_file(
            row, args=["--judge-report", "no-such-report.json"]
        )
        self.assertEqual(code, 0, out)
        self.assertIn("judge report ignored", out)
        self.assertIn("gates nothing", out)
        self.assertIn("uncalibrated", out)

    def test_judge_report_without_nli_model_fails_under_strict(self):
        # The warning above is a warning, so --strict fails the run:
        # warnings fail under --strict elsewhere in this script.
        row = claim_row(
            "Revenue was 5.2 billion.",
            "Revenue in 2024 was 5.2 billion dollars.",
        )
        code, out, _ = run_rag_file(
            row, args=["--judge-report", "no-such-report.json", "--strict"]
        )
        self.assertEqual(code, 1, out)
        self.assertIn("judge report ignored", out)

    def test_judge_report_with_unloadable_model_is_not_untrusted(self):
        # The hook skipped cleanly, so there is no verdict to
        # distrust: no untrusted warning must appear.
        code, out, _ = run_rag_with_transformers(
            UNLOADABLE_TRANSFORMERS, args=("--judge-report", "no-such-report.json"))
        self.assertEqual(code, 0, out)
        self.assertIn("skipped", out.lower())
        self.assertIn(UNLOADABLE_REASON, out)
        self.assertNotIn("untrusted", out.lower())


FAKE_TRANSFORMERS = """import types

def pipeline(task, model=None):
    def classifier(inputs):
        return [{{"label": {label!r}, "score": 0.9}}]
    classifier.model = types.SimpleNamespace(
        config=types.SimpleNamespace(id2label={id2label!r}))
    return classifier
"""

UNNAMED_LABELS = {0: "LABEL_0", 1: "LABEL_1", 2: "LABEL_2"}
MNLI_LABELS = {0: "ENTAILMENT", 1: "NEUTRAL", 2: "CONTRADICTION"}

UNLOADABLE_REASON = "stand-in model cannot be loaded"
UNLOADABLE_TRANSFORMERS = f"""def pipeline(task, model=None):
    raise OSError({UNLOADABLE_REASON!r})
"""


def run_rag_with_transformers(source, args=()):
    """Run the CLI on one claim row with --nli-model stub and a
    stand-in transformers package (module text source) on PYTHONPATH,
    so no model is downloaded. Returns (returncode, stdout, stderr)."""
    with tempfile.TemporaryDirectory() as fake_dir:
        with open(os.path.join(fake_dir, "transformers.py"), "w") as f:
            f.write(source)
        return run_rag_file(
            claim_row("Revenue was 5.2 billion.",
                      "Revenue in 2024 was 5.2 billion dollars."),
            args=["--nli-model", "stub", *args],
            env={**os.environ, "PYTHONPATH": fake_dir})


def run_rag_with_fake_nli(id2label, label, args=()):
    """Run the CLI with a stand-in transformers whose classifier
    carries id2label and always answers label."""
    return run_rag_with_transformers(
        FAKE_TRANSFORMERS.format(id2label=id2label, label=label), args)


def load_stub_nli(module, id2label, label):
    """load_nli against an in-process stand-in transformers module."""
    namespace = {}
    exec(FAKE_TRANSFORMERS.format(id2label=id2label, label=label), namespace)
    fake = types.ModuleType("transformers")
    fake.pipeline = namespace["pipeline"]
    with mock.patch.dict(sys.modules, {"transformers": fake}):
        return module.load_nli("stub")


class TestNliLabels(unittest.TestCase):
    def test_unnamed_labels_are_refused_with_one_line(self):
        # GLUE MNLI order is 0=entailment, 2=contradiction: guessing
        # LABEL_2 as entailment would score contradictions as support.
        code, out, err = run_rag_with_fake_nli(UNNAMED_LABELS, "LABEL_2")
        self.assertEqual(code, 2, out + err)
        self.assertNotIn("Traceback", err)
        lines = stderr_lines(types.SimpleNamespace(stderr=err))
        self.assertEqual(len(lines), 1, err)
        self.assertIn("ENTAILMENT", lines[0])
        self.assertNotIn("PASS", out)

    def test_refused_without_a_label_map(self):
        module = load_rag_eval_module()
        for id2label in (UNNAMED_LABELS, None, {0: "ENTAILMENT", 1: "entailment"}):
            with self.subTest(id2label=id2label):
                with self.assertRaises(module.NliLabelError):
                    load_stub_nli(module, id2label, "LABEL_0")

    def test_entailment_is_taken_only_from_the_named_label(self):
        module = load_rag_eval_module()
        cases = (
            (MNLI_LABELS, "ENTAILMENT", True),
            (MNLI_LABELS, "CONTRADICTION", False),
            ({0: "contradiction", 1: "neutral", 2: "entailment"}, "entailment", True),
            ({0: "entailment", 1: "not_entailment"}, "not_entailment", False),
            ({0: "entailment", 1: "not_entailment"}, "entailment", True),
        )
        for id2label, label, entailed in cases:
            with self.subTest(label=label, id2label=id2label):
                nli = load_stub_nli(module, id2label, label)
                self.assertEqual(nli("premise", "hypothesis"), (entailed, 0.9))

    def test_named_labels_run_and_remediation_points_beside_the_script(self):
        code, out, err = run_rag_with_fake_nli(MNLI_LABELS, "ENTAILMENT", args=("--json",))
        self.assertEqual(code, 0, out + err)
        warns = [f for f in json.loads(out)["findings"]
                 if f["id"] == "RAG-08" and f["severity"] == "WARN"]
        self.assertEqual(len(warns), 1, out)
        self.assertIn("judge-eval.py (bundled beside this script)", warns[0]["remediation"])
        self.assertNotIn("scripts/judge-eval.py", warns[0]["remediation"])


run_alone = functools.partial(script_runs.run_alone, SCRIPT)
stderr_lines = script_runs.stderr_lines


class TestMissingHelper(unittest.TestCase):
    def test_missing_unicode_tokens_is_fatal_with_clear_message(self):
        proc = run_alone(["--help"])
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertIn("unicode_tokens.py", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertEqual(len(stderr_lines(proc)), 1)

    def test_judge_report_without_judge_eval_is_fatal(self):
        with tempfile.TemporaryDirectory() as reports:
            report = os.path.join(reports, "judge-report.json")
            with open(report, "w") as f:
                json.dump({"calibrated": True, "n": 50}, f)
            proc = run_alone(
                ["{project}", "--judge-report", report],
                siblings=("unicode_tokens.py",),
                project_files={"eval.jsonl": claim_row(
                    "Revenue was 5.2 billion.",
                    "Revenue in 2024 was 5.2 billion dollars.")},
            )
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("judge-eval.py", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)

if __name__ == "__main__":
    unittest.main()
