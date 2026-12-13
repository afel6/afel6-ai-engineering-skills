"""g3 p97: the minus sign U+2212 is a sign in memory-eval's scorer (probes MV-C2, MV-C3)."""
import importlib.util
import os
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("memory_eval_p97", os.path.join(HERE, "..", "memory-eval.py"))
me = importlib.util.module_from_spec(spec)
spec.loader.exec_module(me)


class UnicodeMinus(unittest.TestCase):
    def test_unicode_minus_does_not_earn_credit_for_bare_number(self):
        self.assertFalse(me.answer_matches("the reading was −10", "10"))

    def test_unicode_minus_earns_credit_for_negative_number(self):
        self.assertTrue(me.answer_matches("the reading was −10", "-10"))

    def test_expected_answer_with_unicode_minus(self):
        self.assertTrue(me.answer_matches("the reading was -10", "−10"))


if __name__ == "__main__":
    unittest.main()
