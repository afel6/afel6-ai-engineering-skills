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
The validity tests prove the scorer means what it says: numbers match
as numbers ("100" does not match "10"), a negated answer is wrong even
when the expected text appears, and a fact carried by two documents
keeps both associations instead of silently dropping one.
"""

import functools
import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "memory-eval.py")
SCRIPT = os.path.normpath(SCRIPT)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import script_runs  # noqa: E402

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
            self.assertEqual(report["single_doc"]["top1_accuracy"], 1.0)
            self.assertEqual(report["single_doc"]["topk_accuracy"], 1.0)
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
            self.assertEqual(report["single_doc"]["top1_accuracy"], 0.0)
            self.assertEqual(report["single_doc"]["topk_accuracy"], 1.0)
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
            f.write('{"question": "Q?", "answer": "A", "facts": ["F is A."]}\n')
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
            # No single-document questions: the single-doc denominator
            # is zero, so its accuracy is missing, not zero.
            self.assertEqual(report["single_doc"]["n"], 0)
            self.assertIsNone(report["single_doc"]["top1_accuracy"])
            self.assertEqual(report["multi_doc"]["top1_accuracy"], 0.0)
            self.assertEqual(report["multi_doc_topk_accuracy"], 1.0)
            self.assertEqual(
                report["source_coverage"]["baseline"]["coverage"], 1.0
            )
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
            self.assertEqual(report["multi_doc"]["top1_accuracy"], 0.0)
            self.assertEqual(report["multi_doc_topk_accuracy"], 0.0)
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


class TestSeparateDenominators(unittest.TestCase):
    """The three numbers are reported on separate denominators.

    Single-document answer accuracy, multi-document answer accuracy
    and source coverage are three different questions with three
    different denominators. Adding multi-document questions that fail
    at top-1 must leave the single-document figure untouched, and a
    system that answers well without covering both sources must not
    look better than it is."""

    def test_single_doc_accuracy_unchanged_by_failing_multi_doc(self):
        # The grader's example, exactly: 3 correct answers on 4
        # single-document questions is 75%. Adding 6 multi-document
        # questions that fail at top-1 must leave it at 75% — if the
        # number moves, the denominators are pooled and the report is
        # wrong.
        single_doc = [
            {
                "question": f"What is the capital of country{i}?",
                "answer": f"City{i}",
                "facts": [f"The capital of country{i} is City{i}."],
                "split": "held_out",
            }
            for i in range(3)
        ] + [{
            "question": "What is the capital of Zorvia?",
            "answer": "Northport",
            "facts": [
                "The capital of Zorvia is Northport, a busy port city on the northern coast.",
                "The Zorvia capital region elects its own council.",
            ],
            "split": "held_out",
        }]
        path = write_factset(single_doc)
        try:
            items = memory_eval.load_factset(path)
            report = memory_eval.run_baseline(items)
            self.assertEqual(report["single_doc"]["n"], 4)
            self.assertEqual(report["single_doc"]["top1_accuracy"], 0.75)
        finally:
            os.unlink(path)

        path = write_factset(single_doc + _six_failing_multi_doc())
        try:
            items = memory_eval.load_factset(path)
            report = memory_eval.run_baseline(items)
            self.assertEqual(report["single_doc"]["n"], 4)
            self.assertEqual(report["single_doc"]["top1_accuracy"], 0.75)
            self.assertEqual(report["multi_doc"]["n"], 6)
            self.assertEqual(report["multi_doc"]["top1_accuracy"], 0.0)
            self.assertEqual(report["multi_doc_topk_accuracy"], 0.0)
        finally:
            os.unlink(path)

    def test_source_coverage_is_its_own_number(self):
        # Coverage counts both-documents-retrieved whether or not the
        # answer matched, so it can differ from answer accuracy. Here
        # the multi-document answer accuracy is 0.0 while coverage is
        # 1/6 — the first pair retrieves both documents but its join
        # is broken by the distractor, so it covers its sources and
        # still fails the question.
        path = write_factset(_single_doc_four() + _six_failing_multi_doc())
        try:
            items = memory_eval.load_factset(path)
            report = memory_eval.run_baseline(items)
            coverage = report["source_coverage"]["baseline"]
            self.assertEqual(coverage["n"], 6)
            self.assertEqual(
                coverage["both_docs_retrieved"],
                sum(
                    1
                    for r in report["results"]
                    if r["multi_doc"] and r["both_docs_retrieved"]
                ),
            )
            self.assertEqual(coverage["coverage"], 1 / 6)
            self.assertNotEqual(
                coverage["coverage"], report["multi_doc_topk_accuracy"]
            )
            # The memory-model half is specified, not implemented.
            self.assertIsNone(report["source_coverage"]["memory_model"])
        finally:
            os.unlink(path)

    def test_json_contains_all_three_numbers_with_denominators(self):
        import contextlib
        import io
        import json

        path = write_factset(_single_doc_four() + _six_failing_multi_doc())
        try:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = memory_eval.main(["--json", path])
            self.assertEqual(rc, 0)
            report = json.loads(buf.getvalue())
            self.assertEqual(report["single_doc"]["n"], 4)
            self.assertEqual(report["single_doc"]["top1_accuracy"], 0.75)
            self.assertEqual(report["multi_doc"]["n"], 6)
            self.assertEqual(report["multi_doc"]["topk_accuracy"], 0.0)
            self.assertEqual(report["source_coverage"]["baseline"]["n"], 6)
            self.assertEqual(
                report["source_coverage"]["baseline"]["coverage"], 1 / 6
            )
            self.assertIsNone(report["source_coverage"]["memory_model"])
        finally:
            os.unlink(path)

    def test_shared_answer_rule_for_both_systems(self):
        # One rule scores the final answer for both systems: the
        # expected answer, normalised, appears verbatim in the output.
        self.assertTrue(
            memory_eval.answer_matches(
                "The answer is Cardionex, Clinic B.", "Cardionex, Clinic B"
            )
        )
        self.assertFalse(
            memory_eval.answer_matches("Cardionex", "Cardionex, Clinic B")
        )
        item = {
            "question": "Which drug was prescribed by Dr. Amara, and which clinic stocks it?",
            "answer": "Cardionex, Clinic B",
            "documents": [
                {"doc": "prescriptions",
                 "facts": ["Dr. Amara prescribed Cardionex."]},
                {"doc": "clinics",
                 "facts": ["Clinic B stocks Cardionex."]},
            ],
        }
        # Correct answer with both documents cited: (1, 1, 1).
        scored = memory_eval.score_generated_answer(
            "Cardionex, Clinic B", item, ["prescriptions", "clinics"]
        )
        self.assertEqual(
            (scored["answer_correct"], scored["source_covered"],
             scored["joint_success"]),
            (True, True, True),
        )
        # Correct answer with only one document cited: the answer is
        # still right, but coverage is NOT demonstrated — (1, 0, 0).
        # The three numbers stay separate, so the system cannot look
        # better than it is by answering well without showing its
        # sources.
        scored = memory_eval.score_generated_answer(
            "Cardionex, Clinic B", item, ["prescriptions"]
        )
        self.assertEqual(
            (scored["answer_correct"], scored["source_covered"],
             scored["joint_success"]),
            (True, False, False),
        )
        # A wrong answer with both documents cited: coverage shown,
        # answer wrong — (0, 1, 0).
        scored = memory_eval.score_generated_answer(
            "Dermaclear, Clinic C", item, ["prescriptions", "clinics"]
        )
        self.assertEqual(
            (scored["answer_correct"], scored["source_covered"],
             scored["joint_success"]),
            (False, True, False),
        )


class TestOneScoringRule(unittest.TestCase):
    """One scoring rule, three results, for BOTH systems.

    Answer correctness, source coverage and joint success are defined
    identically in both arms. A correct answer missing one source
    scores (1, 0, 0) whether it came from the retrieval baseline or
    from a memory model — the memory model can no longer look better
    than it is by answering well without showing its sources."""

    def test_baseline_answer_without_both_docs_scores_1_0_0(self):
        # The joined top-2 output contains the answer, but only the
        # prescriptions document was retrieved. The baseline earns
        # answer credit and nothing else: (1, 0, 0).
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
            self.assertTrue(result["answer_correct"])
            self.assertFalse(result["source_covered"])
            self.assertFalse(result["joint_success"])
            self.assertEqual(
                (result["answer_correct"], result["source_covered"],
                 result["joint_success"]),
                (True, False, False),
            )
            # The block numbers say the same thing: the answer is in
            # the output, no source is covered, no joint success.
            self.assertEqual(report["multi_doc"]["answer_accuracy"], 1.0)
            self.assertEqual(report["multi_doc"]["coverage"], 0.0)
            self.assertEqual(report["multi_doc"]["joint_accuracy"], 0.0)
            # The old joint-only figure still agrees: it is joint
            # success under its old name.
            self.assertEqual(report["multi_doc_topk_accuracy"], 0.0)
        finally:
            os.unlink(path)

    def test_generated_answer_one_doc_cited_matches_baseline_scores(self):
        # The same situation in the memory-model arm: a correct answer
        # citing only one of two supporting documents. The triple must
        # be identical to the baseline's triple above — (1, 0, 0) in
        # both arms, or the comparison is not one rule.
        item = {
            "question": "Which drug was prescribed by Dr. Amara, and which clinic stocks it?",
            "answer": "Cardionex, Clinic B",
            "documents": [
                {"doc": "prescriptions",
                 "facts": ["Dr. Amara prescribed Cardionex."]},
                {"doc": "clinics",
                 "facts": ["Clinic B stocks Cardionex."]},
            ],
        }
        scored = memory_eval.score_generated_answer(
            "Cardionex, Clinic B", item, ["prescriptions"]
        )
        self.assertEqual(
            (scored["answer_correct"], scored["source_covered"],
             scored["joint_success"]),
            (True, False, False),
        )
        # A single-document question that names its one document gets
        # the same treatment: correct answer, the one document not
        # cited, is (1, 0, 0).
        single = {
            "question": "What is the capital of France?",
            "answer": "Paris",
            "documents": [
                {"doc": "geo", "facts": ["The capital of France is Paris."]},
            ],
        }
        scored = memory_eval.score_generated_answer("Paris", single, [])
        self.assertEqual(
            (scored["answer_correct"], scored["source_covered"],
             scored["joint_success"]),
            (True, False, False),
        )
        # And a flat facts list names no document, so coverage is not
        # defined and joint success follows the answer alone.
        flat = {
            "question": "What is the capital of France?",
            "answer": "Paris",
            "facts": ["The capital of France is Paris."],
        }
        scored = memory_eval.score_generated_answer("Paris", flat, [])
        self.assertTrue(scored["answer_correct"])
        self.assertIsNone(scored["source_covered"])
        self.assertTrue(scored["joint_success"])

    def test_json_report_carries_all_three_results(self):
        import contextlib
        import io
        import json

        path = write_factset(
            _single_doc_four() + _six_failing_multi_doc()
        )
        try:
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                rc = memory_eval.main(["--json", path])
            self.assertEqual(rc, 0)
            report = json.loads(buf.getvalue())
            # All three results, with their denominators, for the
            # baseline on each axis.
            for axis in ("single_doc", "multi_doc"):
                block = report[axis]
                for key in ("answer_accuracy", "coverage",
                            "joint_accuracy"):
                    self.assertIn(key, block)
                self.assertIn("n", block)
                self.assertIn("coverage_n", block)
            self.assertEqual(report["single_doc"]["n"], 4)
            # The Zorvia distractor crowds the supporting fact out of
            # the top-3, so the joined output has no answer: answer
            # accuracy is 0.75 here, the same as top-1 on this set.
            self.assertEqual(report["single_doc"]["answer_accuracy"], 0.75)
            self.assertEqual(report["single_doc"]["joint_accuracy"], 0.75)
            # Flat single-document questions name no document, so
            # their coverage is missing, not zero.
            self.assertIsNone(report["single_doc"]["coverage"])
            self.assertEqual(report["single_doc"]["coverage_n"], 0)
            self.assertEqual(report["multi_doc"]["n"], 6)
            self.assertEqual(report["multi_doc"]["answer_accuracy"], 0.0)
            self.assertEqual(report["multi_doc"]["coverage"], 1 / 6)
            self.assertEqual(report["multi_doc"]["joint_accuracy"], 0.0)
            # The memory-model half is still specified, not
            # implemented: the field stays null until a memory-model
            # run fills it in.
            self.assertIsNone(report["source_coverage"]["memory_model"])
        finally:
            os.unlink(path)


class TestAnswerValidity(unittest.TestCase):
    """The scorer's definition of correctness: numbers match as
    numbers, negated answers fail, and a fact carried by two
    documents keeps both associations. All three rules apply
    identically to both arms — answer_matches is the one shared
    rule, so a fix here tightens the baseline and the memory model
    together."""

    def test_numbers_match_as_numbers_not_substrings(self):
        # "10" inside "100" is not the number 10.
        self.assertFalse(memory_eval.answer_matches("100", "10"))
        self.assertTrue(memory_eval.answer_matches("10", "10"))
        # Since v0.10.0 the unit is part of the number: the 10 in
        # "the dose is 10 mg" carries the unit mg, so a bare
        # expected "10" does not match it. Write the expected answer
        # with its unit when the fact carries one.
        self.assertFalse(
            memory_eval.answer_matches("the dose is 10 mg", "10")
        )
        # A "10" inside a thousands-separated number is not a match.
        self.assertFalse(
            memory_eval.answer_matches("the dose is 10,000 mg", "10")
        )
        # Decimals agree within 1%: 10.5 matches, 10.7 does not —
        # with the same unit on both sides.
        self.assertTrue(
            memory_eval.answer_matches("the dose is 10.5 mg", "10.5 mg")
        )
        self.assertFalse(
            memory_eval.answer_matches("the dose is 10.5 mg", "10.5")
        )
        self.assertFalse(
            memory_eval.answer_matches("the dose is 10.7 mg", "10.5 mg")
        )
        # Units in the expected answer are fine; the number is what
        # must match.
        self.assertTrue(
            memory_eval.answer_matches("the dose is 10 mg", "10 mg")
        )
        # Non-numeric answers keep the substring rule.
        self.assertTrue(
            memory_eval.answer_matches("Cardionex", "Cardionex")
        )

    def test_thousands_separators_parse_as_one_number(self):
        # Regression: an expected answer written as "10,000 mg"
        # used to fall back to literal string matching, because
        # _parse_expected_number did not strip commas — so the
        # skill's own example, "10,000 mg" earns credit for "10 g",
        # scored 0. The comma is a group separator, not a boundary:
        # "10,000" is the number 10000 on both sides of the
        # comparison, in the expected answer and in the output.
        self.assertTrue(
            memory_eval.answer_matches("the dose is 10,000 mg", "10 g")
        )
        self.assertTrue(
            memory_eval.answer_matches(
                "the dose is 10,000 mg", "10,000 mg"
            )
        )
        self.assertTrue(
            memory_eval.answer_matches("the dose is 10000 mg", "10 g")
        )
        self.assertTrue(
            memory_eval.answer_matches(
                "the dose is 1,000,000 mg", "1 kg"
            )
        )
        # A thousands-separated number is still one number, not a
        # smaller number hiding inside it.
        self.assertFalse(
            memory_eval.answer_matches("the dose is 10,000 mg", "10")
        )
        self.assertFalse(
            memory_eval.answer_matches("the dose is 10,000 mg", "10 mg")
        )
        self.assertFalse(
            memory_eval.answer_matches("10,000", "10")
        )
        # A comma followed by a space is still prose punctuation,
        # not a separator: the 10 is stated, the 20 is refused.
        self.assertTrue(
            memory_eval.answer_matches("The answer is 10, not 20", "10")
        )
        # Negation still fails a thousands-separated answer.
        self.assertFalse(
            memory_eval.answer_matches("not 10,000 mg", "10,000 mg")
        )

    def test_negated_answers_fail(self):
        self.assertFalse(memory_eval.answer_matches("not 10", "10"))
        self.assertFalse(
            memory_eval.answer_matches(
                "it is not Cardionex", "Cardionex"
            )
        )
        self.assertFalse(
            memory_eval.answer_matches("never prescribed", "prescribed")
        )
        self.assertFalse(
            memory_eval.answer_matches(
                "Dr. Amara did not prescribe Cardionex", "Cardionex"
            )
        )

    def test_negation_elsewhere_does_not_fail_the_match(self):
        # The negation belongs to the Amoxil, not the Cardionex.
        self.assertTrue(
            memory_eval.answer_matches(
                "the drug is Cardionex, not Amoxil", "Cardionex"
            )
        )
        # One clean statement of the answer passes even when another
        # clause negates it.
        self.assertTrue(
            memory_eval.answer_matches(
                "It is not 10. The dose is 10.", "10"
            )
        )
        # A negation word the expected answer itself contains does
        # not count against it.
        self.assertTrue(
            memory_eval.answer_matches(
                "the answer is not applicable", "not applicable"
            )
        )
        # A comma is prose punctuation here, not a separator: the 10
        # is stated, the 20 is refused.
        self.assertTrue(
            memory_eval.answer_matches("The answer is 10, not 20", "10")
        )

    def test_shared_fact_keeps_both_document_associations(self):
        # The same fact text is carried by two documents: the
        # clinics document lists it first, the prescriptions
        # document lists it second. The old fact_docs kept only the
        # last document ("prescriptions"), so retrieving this fact
        # could never credit the clinics document.
        item = {
            "question": (
                "Which clinic stocks Cardionex, and what did "
                "Dr. Amara prescribe?"
            ),
            "answer": "Cardionex, Clinic B",
            "documents": [
                {"doc": "clinics",
                 "facts": ["Clinic B stocks Cardionex.",
                           "Clinic B is in Rovaniemi."]},
                {"doc": "prescriptions",
                 "facts": ["Dr. Amara prescribed Cardionex.",
                           "Clinic B stocks Cardionex."]},
            ],
            "split": "held_out",
        }
        path = write_factset([item])
        try:
            items = memory_eval.load_factset(path)
            self.assertEqual(
                memory_eval.fact_docs(items[0])[
                    "Clinic B stocks Cardionex."
                ],
                ["clinics", "prescriptions"],
            )
            # The shared fact ranks first (it shares "clinic",
            # "stocks" and "Cardionex" with the question). At top-1
            # it is the only fact retrieved — and it must credit
            # BOTH documents it comes from, so source coverage is
            # satisfied by that one retrieval.
            report = memory_eval.run_baseline(items, top_k=1)
            result = report["results"][0]
            self.assertEqual(
                result["docs"], ["clinics", "prescriptions"]
            )
            self.assertTrue(result["source_covered"])
            # The single fact does not contain the two-part answer,
            # so answer correctness is still 0 at top-1 — the
            # association fix credits sources, not answers.
            self.assertFalse(result["answer_correct"])
            self.assertFalse(result["joint_success"])
            # At top-3 the joined output contains the answer and
            # both documents are retrieved: (1, 1, 1).
            report = memory_eval.run_baseline(items, top_k=3)
            result = report["results"][0]
            self.assertTrue(result["answer_correct"])
            self.assertTrue(result["source_covered"])
            self.assertTrue(result["joint_success"])
        finally:
            os.unlink(path)

    def test_run_covering_one_of_two_documents_scores_coverage_zero(self):
        # The standard worked example, retrieved at top-1: only the
        # prescriptions fact is retrieved, so the clinics document
        # is missing and source coverage is 0 for the question.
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
            report = memory_eval.run_baseline(items, top_k=1)
            result = report["results"][0]
            self.assertEqual(result["docs"], ["prescriptions"])
            self.assertFalse(result["source_covered"])
            self.assertFalse(result["joint_success"])
        finally:
            os.unlink(path)


def _single_doc_four():
    """3 distinctive single-document questions the baseline answers
    plus 1 it fails at top-1 (a distractor outranks the supporting
    fact): 3 correct on 4, top-1 accuracy 0.75."""
    return [
        {
            "question": f"What is the capital of country{i}?",
            "answer": f"City{i}",
            "facts": [f"The capital of country{i} is City{i}."],
            "split": "held_out",
        }
        for i in range(3)
    ] + [{
        "question": "What is the capital of Zorvia?",
        "answer": "Northport",
        "facts": [
            "The capital of Zorvia is Northport, a busy port city on the northern coast.",
            "The Zorvia capital region elects its own council.",
        ],
        "split": "held_out",
    }]


def _six_failing_multi_doc():
    """6 multi-document questions, each with its own train distractor
    that ranks between the two supporting facts and breaks the join,
    so every one fails at top-k. The first pair still retrieves both
    supporting documents (coverage 1/6); the rest do not, because a
    cross-pair fact wins the third retrieval slot on a tie."""
    pairs = [
        ("Amara", "Cardionex", "Clinic B", "Rovaniemi"),
        ("Basim", "Dermaclear", "Clinic C", "Split"),
        ("Camila", "Ferrovit", "Clinic D", "Tbilisi"),
        ("Dario", "Glucomet", "Clinic E", "Gdansk"),
        ("Elara", "Herbex", "Clinic F", "Bergen"),
        ("Farid", "Ivermec", "Clinic G", "Porto"),
    ]
    items = []
    for doctor, drug, clinic, city in pairs:
        items.append({
            "question": (
                f"Which drug was prescribed by Dr. {doctor}, "
                "and which clinic stocks it?"
            ),
            "answer": f"{drug}, {clinic}",
            "documents": [
                {"doc": "prescriptions",
                 "facts": [f"Dr. {doctor} prescribed {drug}."]},
                {"doc": "clinics",
                 "facts": [f"{clinic} stocks {drug}.",
                           f"{clinic} is in {city}."]},
            ],
            "split": "held_out",
        })
        items.append({
            "question": f"What does Dr. {doctor} do?",
            "answer": "runs a clinic",
            "facts": [f"Dr. {doctor} runs a clinic in the city centre."],
            "split": "train",
        })
    return items


class TestSignAndUnits(unittest.TestCase):
    """Sign and unit are part of the number: +10 does not earn
    credit for -10, and 10 g does not earn credit for 10 mg.
    The rules apply identically to both arms — answer_matches is
    the one shared rule, so a fix here tightens the baseline and
    the memory model together."""

    def test_sign_is_part_of_the_number(self):
        # An expected negative matches only a negative.
        self.assertFalse(memory_eval.answer_matches("10", "-10"))
        self.assertFalse(memory_eval.answer_matches("+10", "-10"))
        self.assertTrue(memory_eval.answer_matches("-10", "-10"))
        # A bare expected number matches the same value with no
        # sign or an explicit +, but never a negative.
        self.assertTrue(memory_eval.answer_matches("+10", "10"))
        self.assertTrue(memory_eval.answer_matches("10", "+10"))
        self.assertFalse(memory_eval.answer_matches("-10", "10"))
        self.assertFalse(memory_eval.answer_matches("-10", "+10"))

    def test_unit_must_match_or_convert(self):
        # Same dimension, wrong value: 10 g is not 10 mg.
        self.assertFalse(memory_eval.answer_matches("10 g", "10 mg"))
        self.assertFalse(memory_eval.answer_matches("10 mg", "10 g"))
        # A defined conversion earns credit at the converted value.
        self.assertTrue(memory_eval.answer_matches("10000 mg", "10 g"))
        self.assertTrue(memory_eval.answer_matches("10 g", "10000 mg"))
        # The wrong converted value does not.
        self.assertFalse(memory_eval.answer_matches("1000 mg", "10 g"))
        # Length converts too; a different dimension never does.
        self.assertTrue(memory_eval.answer_matches("1 km", "1000 m"))
        self.assertFalse(memory_eval.answer_matches("10 km", "10 m"))
        # Decimals convert within the 1% tolerance.
        self.assertTrue(memory_eval.answer_matches("500 ml", "0.5 l"))
        # % and $ never convert and must match exactly.
        self.assertFalse(memory_eval.answer_matches("10%", "10"))
        self.assertTrue(memory_eval.answer_matches("10%", "10%"))
        self.assertTrue(memory_eval.answer_matches("$10", "$10"))
        self.assertFalse(memory_eval.answer_matches("10", "$10"))

    def test_unit_expected_or_given_alone_fails(self):
        # Unit expected, none given — and the reverse.
        self.assertFalse(memory_eval.answer_matches("10 mg", "10"))
        self.assertFalse(memory_eval.answer_matches("10", "10 mg"))
        # An unknown word after the number is prose, not a unit:
        # a count of 10 patients is still the number 10.
        self.assertTrue(memory_eval.answer_matches("10 patients", "10"))
        # But when the expected answer itself names the word, it
        # is a literal unit and must match word for word.
        self.assertTrue(
            memory_eval.answer_matches("10 tablets", "10 tablets")
        )
        self.assertFalse(memory_eval.answer_matches("10", "10 tablets"))


class TestArabicAnswers(unittest.TestCase):
    """Unicode-aware tokenisation: an Arabic answer used to
    normalise to the empty string, so answer_matches returned
    False for every pure-Arabic answer and the baseline scored 0%
    on Arabic questions by construction. The shared tokeniser
    keeps Arabic words and Eastern Arabic numerals as tokens, so
    the same verbatim rule that scores English now scores Arabic.
    No diacritic or letter-variant normalisation is applied: neither
    skill states such a rule, so matching is exact on the tokens
    as written."""

    def test_normalize_keeps_arabic_words(self):
        # The old [a-z0-9]+ pattern returned "" for this.
        self.assertEqual(
            memory_eval.normalize("نجيب محفوظ"), "نجيب محفوظ"
        )
        self.assertEqual(
            memory_eval.tokenize("نجيب محفوظ كاتب"),
            {"نجيب", "محفوظ", "كاتب"},
        )
        # Eastern Arabic numerals are tokens too.
        self.assertEqual(
            memory_eval.normalize("السنة ١٩٨٨"), "السنة ١٩٨٨"
        )

    def test_no_diacritic_or_alef_normalisation_is_invented(self):
        # A word written with diacritics, and an Alef variant, stay
        # exactly as written — they are different tokens from the
        # bare forms, because no skill states a rule for them.
        self.assertEqual(memory_eval.normalize("نَجِيب"), "نَجِيب")
        self.assertNotEqual(
            memory_eval.normalize("نَجِيب"),
            memory_eval.normalize("نجيب"),
        )
        self.assertNotEqual(
            memory_eval.normalize("أحمد"),
            memory_eval.normalize("احمد"),
        )

    def test_arabic_expected_answer_matches(self):
        self.assertTrue(
            memory_eval.answer_matches(
                "الكاتب نجيب محفوظ كتب أولاد حارتنا", "نجيب محفوظ"
            )
        )
        self.assertFalse(
            memory_eval.answer_matches(
                "الكاتب طه حسين كتب الأيام", "نجيب محفوظ"
            )
        )
        # Mixed Arabic and English in one answer.
        self.assertTrue(
            memory_eval.answer_matches(
                "The author is نجيب محفوظ", "نجيب محفوظ"
            )
        )
        # A Latin transliteration is not the Arabic name: matching
        # is on the tokens as written, in either script.
        self.assertFalse(
            memory_eval.answer_matches(
                "نجيب محفوظ is the author", "Naguib Mahfouz"
            )
        )
        self.assertTrue(
            memory_eval.answer_matches(
                "نجيب محفوظ is the author", "نجيب محفوظ"
            )
        )

    def test_arabic_baseline_scores_above_zero(self):
        # End to end: the keyword baseline retrieves and scores an
        # Arabic question instead of 0% by construction.
        items = [
            {
                "question": "من كتب أولاد حارتنا؟",
                "answer": "نجيب محفوظ",
                "facts": ["نجيب محفوظ كتب أولاد حارتنا"],
                "split": "held_out",
            },
            {
                "question": "من كتب الأيام؟",
                "answer": "طه حسين",
                "facts": ["طه حسين كتب الأيام"],
                "split": "train",
            },
        ]
        report = memory_eval.run_baseline(items)
        self.assertEqual(report["held_out"], 1)
        self.assertEqual(
            report["single_doc"]["answer_accuracy"], 1.0
        )
        self.assertTrue(report["results"][0]["answer_correct"])


class TestUnscorableAnswers(unittest.TestCase):
    """The tokeniser keeps only ASCII a-z, 0-9 and Arabic: an expected
    answer it drops characters from must fail closed, never match."""

    # Kept Arabic punctuation (؟) must not hide the dropped é: letters
    # and digits are counted, not every kept character.
    DROPPED = ("北京", "café", "café ؟")
    REASON = ("uses characters the scorer drops (only ASCII a-z, 0-9 and "
              "Arabic U+0600-U+06FF are kept); rewrite it or widen "
              "scripts/unicode_tokens.py")

    def test_dropped_characters_never_score_true(self):
        for answer in self.DROPPED:
            for output in ("The answer is Paris", f"The answer is {answer}"):
                with self.subTest(answer=answer, output=output):
                    with self.assertRaises(ValueError) as ctx:
                        memory_eval.answer_matches(output, answer)
                    self.assertEqual(str(ctx.exception),
                                     f"expected answer '{answer}' {self.REASON}")

    def test_generated_answer_scorer_refuses_dropped_characters(self):
        item = {"question": "Capital?", "answer": "北京", "facts": ["北京"]}
        with self.assertRaises(ValueError):
            memory_eval.score_generated_answer("The answer is Paris", item, [])

    def test_load_factset_names_line_and_answer(self):
        for answer in self.DROPPED:
            path = write_factset([
                {"question": "Q1?", "answer": "Paris", "facts": ["Paris."]},
                {"question": "Q2?", "answer": answer, "facts": [answer]},
            ])
            try:
                with self.subTest(answer=answer):
                    with self.assertRaises(SystemExit) as ctx:
                        memory_eval.load_factset(path)
                    self.assertEqual(str(ctx.exception),
                                     f"{path}:2: answer '{answer}' {self.REASON}")
            finally:
                os.unlink(path)

    def test_fullwidth_digits_stay_scorable_as_a_number(self):
        # The tokeniser drops fullwidth digits, but the answer parses
        # as the number 10%, so it is matched as a number, not refused.
        self.assertTrue(memory_eval.answer_matches("The rate is 10%.", "１０%"))

    def test_numeric_and_arabic_answers_stay_scorable(self):
        self.assertTrue(memory_eval.answer_matches("The rate is 10%.", "10%"))
        self.assertFalse(memory_eval.answer_matches("The rate is 12%.", "10%"))
        self.assertTrue(memory_eval.answer_matches("الكاتب نجيب محفوظ", "نجيب محفوظ"))
        self.assertFalse(memory_eval.answer_matches("الكاتب طه حسين", "نجيب محفوظ"))
        path = write_factset([
            {"question": "Rate?", "answer": "10%", "facts": ["The rate is 10%."]},
            {"question": "من؟", "answer": "نجيب محفوظ", "facts": ["نجيب محفوظ"]},
        ])
        try:
            self.assertEqual(len(memory_eval.load_factset(path)), 2)
        finally:
            os.unlink(path)


class TestUnreadableFactSet(unittest.TestCase):
    def assert_one_friendly_line(self, proc):
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertEqual(len(stderr_lines(proc)), 1, proc.stderr)

    def run_cli(self, path):
        """Run the CLI on the fact set at path."""
        return subprocess.run([sys.executable, SCRIPT, path], capture_output=True,
                              text=True, timeout=script_runs.RUN_TIMEOUT_SECONDS)

    def test_missing_file_is_one_line(self):
        with tempfile.TemporaryDirectory() as root:
            proc = self.run_cli(os.path.join(root, "missing.jsonl"))
        self.assert_one_friendly_line(proc)
        self.assertIn("missing.jsonl: file not found", proc.stderr)

    def test_directory_is_one_line(self):
        with tempfile.TemporaryDirectory() as root:
            proc = self.run_cli(root)
        self.assert_one_friendly_line(proc)
        self.assertIn("cannot read", proc.stderr)

    def run_on(self, data):
        """Run the CLI on a fact set holding the bytes data."""
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "facts.jsonl")
            with open(path, "wb") as f:
                f.write(data)
            return self.run_cli(path)

    def test_non_utf8_file_is_one_line(self):
        proc = self.run_on(b'{"question": "Q?", "answer": "caf\xe9", "facts": ["F."]}\n')
        self.assert_one_friendly_line(proc)
        self.assertIn("not valid UTF-8", proc.stderr)

    GOOD_LINE = b'{"question": "Q?", "answer": "A", "facts": ["A."]}\n'

    def test_line_that_is_not_an_object_is_one_line(self):
        for line in (b"5", b"null"):
            with self.subTest(line=line):
                proc = self.run_on(self.GOOD_LINE + line + b"\n")
                self.assert_one_friendly_line(proc)
                self.assertIn("facts.jsonl:2: each line must be a JSON object",
                              proc.stderr)

    def test_answer_that_is_not_a_string_is_one_line(self):
        for answer in (b"10", b"null"):
            with self.subTest(answer=answer):
                proc = self.run_on(self.GOOD_LINE + b'{"question": "Q?", "answer": '
                                   + answer + b', "facts": ["It is 10."]}\n')
                self.assert_one_friendly_line(proc)
                self.assertIn("facts.jsonl:2: 'answer' must be a string",
                              proc.stderr)

    def assert_line_refused(self, line, message):
        """A second line holding line ends the run with one message."""
        proc = self.run_on(self.GOOD_LINE + line + b"\n")
        self.assert_one_friendly_line(proc)
        self.assertIn(f"facts.jsonl:2: {message}", proc.stderr)

    def test_question_that_is_not_a_string_is_one_line(self):
        for question in (b"5", b"null", b'["Q?"]'):
            with self.subTest(question=question):
                self.assert_line_refused(
                    b'{"question": ' + question + b', "answer": "A", "facts": ["A."],'
                    b' "split": "held_out"}', "'question' must be a string")

    def test_fact_that_is_not_a_string_is_one_line(self):
        for facts in (b"[5]", b"[[1]]", b'["A.", 5]'):
            with self.subTest(facts=facts):
                self.assert_line_refused(
                    b'{"question": "Q?", "answer": "A", "facts": ' + facts + b"}",
                    "each fact must be a string")

    def test_document_fact_that_is_not_a_string_is_one_line(self):
        for facts in (b"[5]", b"[[1]]", b'["A.", 5]'):
            with self.subTest(facts=facts):
                self.assert_line_refused(
                    b'{"question": "Q?", "answer": "A", "documents": [{"doc": "d1",'
                    b' "facts": ["A."]}, {"doc": "d2", "facts": ' + facts + b"}]}",
                    "each fact must be a string")

    def test_doc_name_that_is_not_a_string_is_one_line(self):
        for doc in (b"[1]", b"5", b"null"):
            with self.subTest(doc=doc):
                self.assert_line_refused(
                    b'{"question": "Q?", "answer": "A", "documents": [{"doc": "d1",'
                    b' "facts": ["A."]}, {"doc": ' + doc + b', "facts": ["B."]}]}',
                    "'doc' must be a string")


class TestHeldOutEveryOption(unittest.TestCase):
    def run_with(self, value):
        """Run the CLI on a one-line fact set with --held-out-every value."""
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "facts.jsonl")
            with open(path, "wb") as f:
                f.write(TestUnreadableFactSet.GOOD_LINE)
            return subprocess.run(
                [sys.executable, SCRIPT, path, "--held-out-every", value],
                capture_output=True, text=True,
                timeout=script_runs.RUN_TIMEOUT_SECONDS)

    def test_value_below_one_is_refused_in_one_line(self):
        for value in ("0", "-1", "-5"):
            with self.subTest(value=value):
                proc = self.run_with(value)
                self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
                self.assertNotIn("Traceback", proc.stderr)
                self.assertEqual(
                    stderr_lines(proc)[-1],
                    "memory-eval.py: error: argument --held-out-every: "
                    "must be 1 or more, got " + value)

    def test_value_that_is_not_a_whole_number_is_refused_in_one_line(self):
        proc = self.run_with("2.5")
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertEqual(stderr_lines(proc)[-1],
                         "memory-eval.py: error: argument --held-out-every: "
                         "must be a whole number, got '2.5'")

    def test_one_holds_out_every_item(self):
        proc = self.run_with("1")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("held-out questions: 1", proc.stdout)

    def test_split_items_refuses_a_value_below_one(self):
        # The Python entry point eval-protocol.md's score.py calls.
        items = [{"question": "Q?", "answer": "A", "facts": ["A."]}]
        for value in (0, -1):
            with self.subTest(value=value):
                with self.assertRaises(ValueError) as caught:
                    memory_eval.split_items(items, held_out_every=value)
                self.assertEqual(str(caught.exception),
                                 f"held_out_every must be 1 or more, got {value}")


run_alone = functools.partial(script_runs.run_alone, SCRIPT)
stderr_lines = script_runs.stderr_lines


class TestMissingHelper(unittest.TestCase):
    def test_missing_unicode_tokens_is_fatal_with_clear_message(self):
        proc = run_alone(["--help"])
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertIn("unicode_tokens.py", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertEqual(len(stderr_lines(proc)), 1)

if __name__ == "__main__":
    unittest.main()
