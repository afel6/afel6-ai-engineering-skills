"""G4 p97: recursive-improvement-check carries the incumbent across rounds (RI-P17) and needs round numbers 1, 2, 3... (RI-P18)."""
import copy
import re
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

DOC = (SCRIPTS.parent / "recursive-improvement-loop" / "references" / "run-schema.md").read_text(encoding="utf-8")
BASE = json.loads(re.search(r"```json\n(.*?)```", DOC, re.S).group(1))


def two_rounds(base2, score2=0.8, number2=2):
    rec = copy.deepcopy(BASE)
    r2 = copy.deepcopy(rec["rounds"][0])
    r2.update(round=number2, staging_dir="runs/ledger-loop-001/stage-r2", base_score=base2)
    r2["candidates"][0]["score"] = score2
    rec["rounds"].append(r2)
    return rec


class IncumbentAcrossRounds(unittest.TestCase):
    def check(self, rec):
        return run_script("recursive-improvement-check.py", ["run.json"], {"run.json": rec})

    def test_promotion_over_a_stale_base_after_an_earlier_promotion_fails(self):
        rc, out = self.check(two_rounds(0.5, 0.8))
        self.assertEqual(rc, 1, out)
        self.assertIn("RIL-04", out)

    def test_repeated_round_number_fails(self):
        rc, out = self.check(two_rounds(1.0, 1.2, number2=1))
        self.assertEqual(rc, 1, out)
        self.assertIn("RIL-04", out)

    def test_guard_round_two_based_on_the_promoted_winner_passes(self):
        rc, out = self.check(two_rounds(1.0, 1.2))
        self.assertEqual(rc, 0, out)

    def test_guard_doc_example_passes(self):
        rc, out = self.check(BASE)
        self.assertEqual(rc, 0, out)


if __name__ == "__main__":
    unittest.main()
