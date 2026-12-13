"""Grader G1 regression tests for launch-gate-check.py: a placeholder written in
fullwidth or other compatibility letters (U+FF34 U+FF22 U+FF24 for TBD) is still a
placeholder, and real text in another script is not.
Run from the repo root: python -m unittest scripts/tests/test_p97_g1_launch.py
"""
import importlib.util
import os
import sys
import unittest

REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
sys.dont_write_bytecode = True
_spec = importlib.util.spec_from_file_location("launch_gate_check_p97g1", os.path.join(REPO, "scripts", "launch-gate-check.py"))
lgc = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(lgc)


class FullwidthPlaceholder(unittest.TestCase):
    def test_fullwidth_placeholders_are_placeholders(self):
        for text in ("ＴＢＤ", "ｎ／ａ", "ＴＯＤＯ： ask the CTO", "？", "Ⅳ"[:0] + "ＮＯＮＥ"):
            with self.subTest(text=text):
                self.assertTrue(lgc._is_placeholder(text))

    def test_real_text_is_not_a_placeholder(self):
        for text in ("Nadia Haddad (CTO)", "نادية حداد", "Ｎａｄｉａ", "TBD-free restore drill booked"):
            with self.subTest(text=text):
                self.assertFalse(lgc._is_placeholder(text))


if __name__ == "__main__":
    unittest.main()
