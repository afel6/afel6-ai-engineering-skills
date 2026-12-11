"""Round-3 regression tests for rag-eval, rag-route-check, doc-layout-check,
memory-eval and the shared tokeniser.

Each test names the defect it guards. Fixtures live in fixtures_r3/.
Run with
    python -m unittest scripts/tests/test_r3_regressions_b.py -v
R3_SCRIPTS_DIR points the tests at another scripts directory.
"""
import os
import subprocess
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.environ.get("R3_SCRIPTS_DIR") or os.path.normpath(os.path.join(HERE, ".."))
FIX = os.path.join(HERE, "fixtures_r3")


def run(script, fixture):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    proc = subprocess.run(
        [sys.executable, os.path.join(SCRIPTS, script), os.path.join(FIX, fixture)],
        capture_output=True, text=True, encoding="utf-8", errors="replace", env=env)
    return proc.returncode, proc.stdout + proc.stderr


class TestRagEvalNumbers(unittest.TestCase):
    def test_number_that_is_only_a_substring_of_the_query_fails(self):
        self.assertEqual(run("rag-eval.py", "rag_p01.jsonl")[0], 1)

    def test_number_echoed_from_the_query_passes_despite_punctuation(self):
        # "In 2020," / "2020," / "20%" / "1,000" are the same numbers as
        # 2020 / 2020 / 20 / 1000.
        for name in ("rag_p08.jsonl", "rag_p10.jsonl", "rag_p11.jsonl", "rag_p12.jsonl"):
            with self.subTest(fixture=name):
                rc, out = run("rag-eval.py", name)
                self.assertEqual(rc, 0, out)

    def test_cited_number_missing_from_its_passage_fails(self):
        for name in ("rag_p13.jsonl", "rag_p14.jsonl", "rag_p15.jsonl"):
            with self.subTest(fixture=name):
                rc, out = run("rag-eval.py", name)
                self.assertEqual(rc, 1, out)
                self.assertIn("RAG-08", out)


class TestRagRouteArms(unittest.TestCase):
    def test_complete_record_still_passes(self):
        rc, out = run("rag-route-check.py", "route_ok_adopt.json")
        self.assertEqual(rc, 0, out)

    def test_arm_without_a_pattern_name_fails(self):
        for name in ("route_v01.json", "route_v02.json"):
            with self.subTest(fixture=name):
                rc, out = run("rag-route-check.py", name)
                self.assertEqual(rc, 1, out)

    def test_nan_is_a_finding_not_a_crash(self):
        for name in ("route_v12.json", "route_v14.json"):
            with self.subTest(fixture=name):
                rc, out = run("rag-route-check.py", name)
                self.assertEqual(rc, 1, out)
                self.assertNotIn("Traceback", out)


class TestDocLayoutCaptions(unittest.TestCase):
    def test_correct_layouts_pass(self):
        # nearest caption belongs to the second figure; explicit caption ids
        # that cross; two panels sharing one caption by id.
        for name in ("layout_t01.json", "layout_t05.json", "layout_t07.json", "layout_t08.json"):
            with self.subTest(fixture=name):
                rc, out = run("doc-layout-check.py", name)
                self.assertEqual(rc, 0, out)

    def test_figure_without_a_caption_still_fails(self):
        for name in ("layout_t02.json", "layout_t03.json"):
            with self.subTest(fixture=name):
                rc, out = run("doc-layout-check.py", name)
                self.assertEqual(rc, 1, out)

    def test_figure_that_is_not_an_object_is_a_finding(self):
        rc, out = run("doc-layout-check.py", "layout_fig_string.json")
        self.assertEqual(rc, 1, out)
        self.assertIn("DOC-04", out)


class TestMemoryEvalFacts(unittest.TestCase):
    def test_valid_fact_file_loads(self):
        rc, out = run("memory-eval.py", "mem_ok.jsonl")
        self.assertEqual(rc, 0, out)

    def test_multi_document_item_answered_by_one_fact_is_rejected(self):
        rc, out = run("memory-eval.py", "mem_multi_in_one_fact.jsonl")
        self.assertEqual(rc, 1, out)
        self.assertIn("multi-document", out)

    def test_single_document_item_with_no_carrying_fact_is_rejected(self):
        rc, out = run("memory-eval.py", "mem_single_answer_absent.jsonl")
        self.assertEqual(rc, 1, out)
        self.assertIn("single-document", out)


class TestArabicTokens(unittest.TestCase):
    def test_arabic_question_mark_is_not_part_of_a_word(self):
        sys.path.insert(0, SCRIPTS)
        try:
            import importlib
            import unicode_tokens
            importlib.reload(unicode_tokens)
            tokens = unicode_tokens.word_tokens("ما هي نفاذية البئر؟")
        finally:
            sys.path.remove(SCRIPTS)
        self.assertEqual(tokens[-1], "البئر")


if __name__ == "__main__":
    unittest.main()
