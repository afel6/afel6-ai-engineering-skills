"""g3 p97: RAG-08 compares numbers written with the Arabic decimal separator (probes RQ-C1, RQ-C5)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "rag-eval.py")


def run(claim, passage):
    row = {"query": "q", "retrieved": ["d1"], "relevant": ["d1"], "answer": "", "cited": ["d1"],
           "claims": [{"text": claim, "cited": ["d1"]}], "passages": {"d1": passage}}
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "eval.jsonl")
        with open(path, "w", encoding="utf-8") as f:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")
        p = subprocess.run([sys.executable, SCRIPT, path, "--json"],
                           capture_output=True, text=True, encoding="utf-8")
        return p.returncode


class ArabicDecimal(unittest.TestCase):
    def test_swapped_arabic_decimal_digits_fail(self):
        self.assertEqual(run("النمو ٢٫٥ بالمئة", "النمو ٥٫٢ بالمئة"), 1)

    def test_arabic_decimal_equals_ascii_decimal(self):
        self.assertEqual(run("النمو ٥٫٢ بالمئة", "النمو 5.2 بالمئة"), 0)

    def test_arabic_thousands_separator_equals_comma(self):
        self.assertEqual(run("الإيراد ١٬٥٢٠ دينار", "الإيراد 1,520 دينار"), 0)


if __name__ == "__main__":
    unittest.main()
