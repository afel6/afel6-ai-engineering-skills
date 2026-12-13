"""G4 p97: terse-chat-check matches required numbers and exact values as whole numbers (TC-P01, TC-P02)."""
import unittest

import json
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent


def run_script(script, args, files):
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        for name, content in files.items():
            path = base / name
            path.parent.mkdir(parents=True, exist_ok=True)
            if not isinstance(content, str):
                content = json.dumps(content, ensure_ascii=False)
            path.write_text(content, encoding="utf-8")
        proc = subprocess.run([sys.executable, str(SCRIPTS / script)] + list(args), cwd=base,
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        return proc.returncode, proc.stdout + proc.stderr


def record(text, numbers=(), exact=None):
    rec = {"working_turns": [{"id": "T1", "text": text}],
           "required_items": {"decisions": [], "blockers": [], "numbers": list(numbers)}}
    if exact:
        rec["verified_numbers"] = [{"exact": exact}]
    return rec


class TerseNumbersAreWholeNumbers(unittest.TestCase):
    def check(self, rec):
        return run_script("terse-chat-check.py", ["r.json"], {"r.json": rec})

    def test_required_number_inside_a_longer_number_is_dropped(self):
        rc, out = self.check(record("- number: 1213 passed in 48.207 s", numbers=["213 passed"]))
        self.assertEqual(rc, 1, out)
        self.assertIn("TAC-02", out)

    def test_exact_value_inside_a_longer_number_is_missing(self):
        rc, out = self.check(record("- number: recall 10.874 on holdout", exact="0.874"))
        self.assertEqual(rc, 1, out)
        self.assertIn("TAC-03", out)

    def test_guard_numbers_beside_words_and_punctuation_still_match(self):
        rc, out = self.check(record("- number: 213 passed, recall=0.874 (holdout); v2 gave 4.812 s.",
                                    numbers=["213 passed", "v2"], exact="0.874"))
        self.assertEqual(rc, 0, out)

    def test_guard_items_that_are_text_still_match_as_text(self):
        rc, out = self.check(record("- decision: pin the parser to the stdlib json module",
                                    numbers=[]) | {"required_items": {"decisions": ["parser to the stdlib"], "blockers": [], "numbers": []}})
        self.assertEqual(rc, 0, out)


if __name__ == "__main__":
    unittest.main()
