"""Tests for scripts/memory-eval.py.

Run from the repo root:

    python3 -m unittest discover -s scripts/tests -v

The tests prove the baseline measures something real: it scores perfectly
when the supporting fact is distinctive, it can be fooled by a distractor
that shares more keywords with the question, and its held-out split is
deterministic. The multi-document tests prove the both-documents rule:
a question whose answer lives in no single fact fails at top-1 and
passes at top-k only when both supporting documents were retrieved and
the joined output contains the answer; a joined string that contains
the answer with one supporting document missing scores 0; and a
question the baseline fails stays in the set and counts against it —
the set is scored exactly as given, never filtered by performance.
"""

import importlib.util
import os
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "memory-eval.py")
SCRIPT = os.path.normpath(SCRIPT)

spec = importlib.util.spec_from_file_location("memory_eval", SCRIPT)
memory_eval = importlib.util.module_from_spec(spec)
spec.loader.exec_module(memory_eval)


def write_factset(items):
    """Write items as JSONL to a temp file. Returns the path."""
    import json

    fd, path = tempfile.mkstemp(suffix=".jsonl")
    with os.fdopen(fd, "w") as f:
        for item in items:
            f.write(json.dumps(item) + "\n")
    return path


def items_with_split(n, held_out_at=4):
    """n items; the item at index held_out_at is held out, rest train."""
    items = []
    for i in range(n):
        items.append({
            "question": f"What is the capital of country{i}?",
            "answer": f"City{i}",
            "facts": [f"The capital of country{i} is City{i}."],
            "split": "held_out" if i == held_out_at else "train",
        })
    return items


class TestBaselineScoring(unittest.TestCase):
    def test_distinctive_facts_score_perfectly(self):
        path = write_factset(items_with_split(5))
        try:
            items = memory_eval.load_factset(path)
            report = memory_eval.run_baseline(items)
            self.assertEqual(report["held_out"], 1)
            self.assertEqual(report["top1_accuracy"], 1.0)
            self.assertEqual(report["topk_accuracy"], 1.0)
        finally:
            os.unlink(path)

    def test_distractor_can_fool_the_baseline(self):
        # The question shares more keywords with the distractor fact than
        # with the supporting fact, so the baseline retrieves the wrong one.
        # This is the point of the baseline: it is beatable, and it proves
        # the fact set is not trivially easy. The supporting fact is long
        # (many extra tokens dilute its Jaccard score); the distractor is
        # short and shares both question keywords.
        path = write_factset([{
            "question": "What is the capital of Zorvia?",
            "answer": "Northport",
            "facts": [
                "The capital of Zorvia is Northport, a busy port city on the northern coast.",
                "The Zorvia capital region elects its own council.",
            ],
            "split": "held_out",
        }])
        try:
            items = memory_eval.load_factset(path)
            report = memory_eval.run_baseline(items)
            self.assertEqual(report["top1_accuracy"], 0.0)
            self.assertEqual(report["topk_accuracy"], 1.0)
        finally:
            os.unlink(path)

    def test_split_rules_and_bad_lines(self):
        # Without an explicit split, every 5th item is held out.
        items = [
            {"question": f"Q{i}?", "answer": f"A{i}",
             "facts": [f"Fact {i} is A{i}."]}
            for i in range(10)
        ]
        _, held_out = memory_eval.split_items(items)
        self.assertEqual(len(held_out), 2)  # items 5 and 10
        # An explicit split wins over the default rule.
        items[4]["split"] = "train"
        _, held_out = memory_eval.split_items(items)
        self.assertEqual(len(held_out), 1)
        # A bad line fails loudly with a line number.
        fd, path = tempfile.mkstemp(suffix=".jsonl")
        with os.fdopen(fd, "w") as f:
            f.write('{"question": "Q?", "answer": "A", "facts": ["F."]}\n')
            f.write("{not json}\n")
        try:
            with self.assertRaises(SystemExit) as ctx:
                memory_eval.load_factset(path)
            self.assertIn(":2:", str(ctx.exception))
        finally:
            os.unlink(path)


class TestMultiDocument(unittest.TestCase):
    def test_multi_doc_passes_only_when_facts_combine(self):
        # The worked example from the skill: the answer "Cardionex,
        # Clinic B" appears in no single fact. The top-1 fact is the
        # prescription, which does not contain the clinic, so top-1
        # fails; the joined top-3 output contains both facts, so
        # top-k passes. The retrieved facts must come from both
        # documents — that is what "combining" means here.
        path = write_factset([{
            "question": "Which drug was prescribed by Dr. Amara, and which clinic stocks it?",
            "answer": "Cardionex, Clinic B",
            "documents": [
                {"doc": "prescriptions",
                 "facts": ["Dr. Amara prescribed Cardionex."]},
                {"doc": "clinics",
                 "facts": ["Clinic B stocks Cardionex.",
                           "Clinic B is in Rovaniemi."]},
            ],
            "split": "held_out",
        }])
        try:
            items = memory_eval.load_factset(path)
            self.assertTrue(memory_eval.is_multi_doc(items[0]))
            report = memory_eval.run_baseline(items)
            self.assertEqual(report["held_out"], 1)
            self.assertEqual(report["multi_doc_held_out"], 1)
            self.assertEqual(report["top1_accuracy"], 0.0)
            self.assertEqual(report["topk_accuracy"], 1.0)
            self.assertEqual(report["multi_doc_topk_accuracy"], 1.0)
            self.assertEqual(
                report["results"][0]["docs"], ["prescriptions", "clinics"]
            )
        finally:
            os.unlink(path)

    def test_multi_doc_fails_when_a_distractor_breaks_the_join(self):
        # Same question, but a distractor fact ranks between the two
        # supporting facts. The joined output then reads "...Cardionex.
        # Dr. Amara runs a clinic... Clinic B stocks Cardionex.", so
        # the answer "Cardionex, Clinic B" never appears verbatim and
        # the question fails — even though both supporting facts were
        # retrieved. The joined-output rule is order-sensitive, and
        # this test pins that behaviour.
        path = write_factset([{
            "question": "Which drug was prescribed by Dr. Amara, and which clinic stocks it?",
            "answer": "Cardionex, Clinic B",
            "documents": [
                {"doc": "prescriptions",
                 "facts": ["Dr. Amara prescribed Cardionex."]},
                {"doc": "clinics",
                 "facts": ["Clinic B stocks Cardionex.",
                           "Clinic B is in Rovaniemi."]},
            ],
            "split": "held_out",
        }, {
            "question": "What does Dr. Amara do?",
            "answer": "runs a clinic",
            "facts": ["Dr. Amara runs a clinic in the city centre."],
            "split": "train",
        }])
        try:
            items = memory_eval.load_factset(path)
            report = memory_eval.run_baseline(items)
            self.assertEqual(report["top1_accuracy"], 0.0)
            self.assertEqual(report["topk_accuracy"], 0.0)
        finally:
            os.unlink(path)

    def test_documents_format_validation(self):
        # A document without facts fails loudly with a line number.
        fd, path = tempfile.mkstemp(suffix=".jsonl")
        with os.fdopen(fd, "w") as f:
            f.write('{"question": "Q?", "answer": "A", "documents": [{"doc": "d1", "facts": []}]}\n')
        try:
            with self.assertRaises(SystemExit) as ctx:
                memory_eval.load_factset(path)
            self.assertIn(":1:", str(ctx.exception))
        finally:
            os.unlink(path)
        # A documents item loads with its facts flattened, in order.
        path = write_factset([{
            "question": "Q?",
            "answer": "A",
            "documents": [
                {"doc": "d1", "facts": ["Fact one."]},
                {"doc": "d2", "facts": ["Fact two."]},
            ],
            "split": "held_out",
        }])
        try:
            items = memory_eval.load_factset(path)
            self.assertEqual(items[0]["facts"], ["Fact one.", "Fact two."])
            self.assertFalse(memory_eval.is_multi_doc(
                {"documents": [{"doc": "d1", "facts": ["F."]}]}))
        finally:
            os.unlink(path)


class TestMultiDocBothDocumentsRule(unittest.TestCase):
    """The fixed scoring rule: a multi-document question scores 1 only
    when BOTH supporting documents are retrieved AND the expected answer
    appears in the joined output. Adjoining strings earn no credit, and
    the set is scored exactly as given — a question the baseline fails
    stays in and counts against it."""

    def test_failed_multi_doc_question_stays_in_the_set(self):
        # The baseline fails this question (a distractor breaks the
        # join). The question must still be in the results and count
        # in the denominator — the set is selected before the baseline
        # runs and is never filtered by how it performs.
        path = write_factset([{
            "question": "Which drug was prescribed by Dr. Amara, and which clinic stocks it?",
            "answer": "Cardionex, Clinic B",
            "documents": [
                {"doc": "prescriptions",
                 "facts": ["Dr. Amara prescribed Cardionex."]},
                {"doc": "clinics",
                 "facts": ["Clinic B stocks Cardionex.",
                           "Clinic B is in Rovaniemi."]},
            ],
            "split": "held_out",
        }, {
            "question": "What does Dr. Amara do?",
            "answer": "runs a clinic",
            "facts": ["Dr. Amara runs a clinic in the city centre."],
            "split": "train",
        }])
        try:
            items = memory_eval.load_factset(path)
            report = memory_eval.run_baseline(items)
            self.assertEqual(report["held_out"], 1)
            self.assertEqual(len(report["results"]), 1)
            self.assertEqual(
                report["results"][0]["question"],
                "Which drug was prescribed by Dr. Amara, and which clinic stocks it?",
            )
            self.assertTrue(report["results"][0]["multi_doc"])
            self.assertFalse(report["results"][0]["topk_correct"])
            self.assertEqual(report["multi_doc_held_out"], 1)
            self.assertEqual(report["multi_doc_topk_accuracy"], 0.0)
        finally:
            os.unlink(path)

    def test_answer_in_joined_output_without_both_docs_scores_zero(self):
        # The joined top-2 output is "Dr. Amara prescribed Cardionex.
        # Clinic B stocks it." — the answer "Cardionex, Clinic B"
        # appears in it across the fact boundary, but the clinics
        # document was never retrieved (the second fact is a train
        # item's flat fact, not a clinics fact). The old joined-output
        # rule would have scored this 1; the both-documents rule
        # scores it 0.
        path = write_factset([{
            "question": "Which drug was prescribed by Dr. Amara, and which clinic stocks it?",
            "answer": "Cardionex, Clinic B",
            "documents": [
                {"doc": "prescriptions",
                 "facts": ["Dr. Amara prescribed Cardionex."]},
                {"doc": "clinics",
                 "facts": ["Clinic B stocks Cardionex.",
                           "Clinic B is in Rovaniemi."]},
            ],
            "split": "held_out",
        }, {
            "question": "What does Clinic B stock?",
            "answer": "it",
            "facts": ["Clinic B stocks it."],
            "split": "train",
        }])
        try:
            items = memory_eval.load_factset(path)
            report = memory_eval.run_baseline(items, top_k=2)
            result = report["results"][0]
            self.assertTrue(result["multi_doc"])
            # The answer string really is in the joined output — that
            # is the flaw this test pins.
            self.assertIn(
                memory_eval.normalize("Cardionex, Clinic B"),
                memory_eval.normalize(result["output"]),
            )
            self.assertEqual(result["docs"], ["prescriptions"])
            self.assertEqual(
                result["supporting_docs"], ["clinics", "prescriptions"]
            )
            self.assertFalse(result["both_docs_retrieved"])
            self.assertFalse(result["topk_correct"])
            self.assertEqual(report["multi_doc_topk_accuracy"], 0.0)
        finally:
            os.unlink(path)

    def test_both_docs_retrieved_and_answer_matches_scores_one(self):
        path = write_factset([{
            "question": "Which drug was prescribed by Dr. Amara, and which clinic stocks it?",
            "answer": "Cardionex, Clinic B",
            "documents": [
                {"doc": "prescriptions",
                 "facts": ["Dr. Amara prescribed Cardionex."]},
                {"doc": "clinics",
                 "facts": ["Clinic B stocks Cardionex.",
                           "Clinic B is in Rovaniemi."]},
            ],
            "split": "held_out",
        }])
        try:
            items = memory_eval.load_factset(path)
            report = memory_eval.run_baseline(items)
            result = report["results"][0]
            self.assertTrue(result["both_docs_retrieved"])
            self.assertEqual(result["docs"], ["prescriptions", "clinics"])
            self.assertEqual(
                result["supporting_docs"], ["clinics", "prescriptions"]
            )
            self.assertTrue(result["topk_correct"])
            self.assertEqual(report["multi_doc_topk_accuracy"], 1.0)
        finally:
            os.unlink(path)

    def test_json_output_parses_and_reports_per_question_scores(self):
        import contextlib
        import io
        import json

        path = write_factset([{
            "question": "Which drug was prescribed by Dr. Amara, and which clinic stocks it?",
            "answer": "Cardionex, Clinic B",
            "documents": [
                {"doc": "prescriptions",
                 "facts": ["Dr. Amara prescribed Cardionex."]},
                {"doc": "clinics",
                 "facts": ["Clinic B stocks Cardionex.",
                           "Clinic B is in Rovaniemi."]},
            ],
            "split": "held_out",
        }])
        try:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = memory_eval.main(["--json", path])
            self.assertEqual(rc, 0)
            report = json.loads(buf.getvalue())
            self.assertEqual(report["held_out"], 1)
            self.assertEqual(report["top_k"], 3)
            self.assertEqual(report["multi_doc_held_out"], 1)
            self.assertEqual(report["multi_doc_topk_accuracy"], 1.0)
            self.assertEqual(len(report["results"]), 1)
            result = report["results"][0]
            self.assertTrue(result["multi_doc"])
            self.assertTrue(result["topk_correct"])
            self.assertEqual(result["docs"], ["prescriptions", "clinics"])
            self.assertEqual(
                result["supporting_docs"], ["clinics", "prescriptions"]
            )
            self.assertTrue(result["both_docs_retrieved"])
        finally:
            os.unlink(path)


if __name__ == "__main__":
    unittest.main()
