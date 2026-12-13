"""RAG-08: a number's sign is part of the match (probe RAG-P01).

A leading ASCII hyphen-minus or U+2212 MINUS SIGN directly before the
digits makes the number negative; an explicit "+" or no sign is
positive. A hyphen inside a range or compound ("10-20", "COVID-19",
"2024-05-01") or a bullet dash followed by a space is not a sign.
"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.normpath(os.path.join(HERE, "..", "rag-eval.py"))

_spec = importlib.util.spec_from_file_location("rag_eval_rg_sign", SCRIPT)
mod = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(mod)


def run(claim, passage):
    row = {"query": "q", "retrieved": ["d1"], "relevant": ["d1"], "answer": "", "cited": ["d1"],
           "claims": [{"text": claim, "cited": ["d1"]}], "passages": {"d1": passage}}
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "eval.jsonl")
        with open(path, "w", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        p = subprocess.run([sys.executable, SCRIPT, path, "--json"],
                           capture_output=True, text=True, encoding="utf-8")
        return p.returncode, p.stdout


class SignFlipsFail(unittest.TestCase):
    def test_ascii_minus_against_unsigned_fails(self):
        code, out = run("Net income for 2024 was -3.1 million dollars.",
                        "Net income for 2024 was 3.1 million dollars.")
        self.assertEqual(code, 1, out)
        self.assertIn("RAG-08", out)

    def test_unicode_minus_against_unsigned_fails(self):
        code, out = run("Net income for 2024 was −3.1 million dollars.",
                        "Net income for 2024 was 3.1 million dollars.")
        self.assertEqual(code, 1, out)
        self.assertIn("RAG-08", out)

    def test_minus_against_explicit_plus_fails(self):
        code, out = run("Operating margin changed by -4.5 percent in 2024.",
                        "Operating margin changed by +4.5 percent in 2024.")
        self.assertEqual(code, 1, out)

    def test_unsigned_claim_against_negative_passage_fails(self):
        self.assertEqual(mod.numbers_missing_from("income was 3.1", "income was -3.1"), ["3.1"])

    def test_missing_number_is_reported_with_its_sign(self):
        self.assertEqual(mod.numbers_missing_from("income was -3.1", "income was 3.1"), ["-3.1"])


class SameSignPasses(unittest.TestCase):
    def test_same_negative_passes(self):
        code, out = run("Net income for 2024 was -3.1 million dollars.",
                        "Net income for 2024 was -3.1 million dollars.")
        self.assertEqual(code, 0, out)

    def test_unicode_minus_equals_ascii_minus(self):
        code, out = run("Net income for 2024 was −3.1 million dollars.",
                        "Net income for 2024 was -3.1 million dollars.")
        self.assertEqual(code, 0, out)

    def test_explicit_plus_equals_unsigned(self):
        code, out = run("Operating margin changed by +4.5 percent in 2024.",
                        "Operating margin changed by 4.5 percent in 2024.")
        self.assertEqual(code, 0, out)

    def test_negative_zero_equals_zero(self):
        self.assertEqual(mod.numbers_missing_from("change was -0.0", "change was 0"), [])


class HyphensThatAreNotSigns(unittest.TestCase):
    def test_range_is_not_negative(self):
        self.assertEqual(mod.numbers_missing_from("enrolled 10-20 patients", "enrolled 10 to 20 patients"), [])
        self.assertEqual(mod.numbers_missing_from("enrolled 10−20 patients", "enrolled 10 to 20 patients"), [])

    def test_compound_word_is_not_negative(self):
        self.assertEqual(mod.numbers_missing_from("COVID-19 cases rose", "COVID 19 cases rose"), [])

    def test_iso_date_is_not_negative(self):
        self.assertEqual(mod.numbers_missing_from("filed on 2024-05-01", "filed 2024 05 01"), [])

    def test_bullet_dash_followed_by_space_is_not_negative(self):
        self.assertEqual(mod.numbers_missing_from("- 20 patients enrolled", "20 patients enrolled"), [])

    def test_end_to_end_range_and_compound_pass(self):
        code, out = run("The trial enrolled 10-20 patients with COVID-19 on 2024-05-01.",
                        "The trial enrolled 10-20 patients with COVID-19 on 2024-05-01.")
        self.assertEqual(code, 0, out)


if __name__ == "__main__":
    unittest.main()
