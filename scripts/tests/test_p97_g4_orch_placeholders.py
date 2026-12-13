"""G4 p97: harness-orchestrate refuses placeholder evidence written another way (HP-P11, HP-P12)."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "harness-orchestrate.py"


def run(evidence):
    rec = {"run": "ledger", "ceiling": 40.0, "next_call_max_cost": 2.0, "sprints": [
        {"id": "s1", "planner_spec": "spec.md", "contract": "contract.md", "generator_output": "app/",
         "attempts": [{"verdict": "pass", "cost": 2.0, "evidence": evidence}], "status": "passed", "handoff": None}]}
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp) / "run.json"
        path.write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
        proc = subprocess.run([sys.executable, str(SCRIPT), str(path)], capture_output=True, text=True,
                              encoding="utf-8", errors="replace")
        return proc.returncode, proc.stdout + proc.stderr


class PlaceholderEvidence(unittest.TestCase):
    def test_evidence_promised_for_later_is_refused(self):
        for ev in ("screenshot to follow", "test run to come", "Playwright report coming soon"):
            with self.subTest(ev=ev):
                rc, out = run(ev)
                self.assertEqual(rc, 1, out)
                self.assertIn("ORC-05", out)

    def test_fullwidth_placeholder_is_refused(self):
        rc, out = run("ＴＢＤ")
        self.assertEqual(rc, 1, out)

    def test_guard_real_evidence_mentioning_follow_up_passes(self):
        for ev in ("playwright run 3, shot-2.png", "follow-up test run 12 passed", "evaluator note app/ledger.py:41"):
            with self.subTest(ev=ev):
                rc, out = run(ev)
                self.assertEqual(rc, 0, out)


if __name__ == "__main__":
    unittest.main()
