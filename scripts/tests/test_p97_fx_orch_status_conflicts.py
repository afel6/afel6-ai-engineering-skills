"""harness-orchestrate.py: a sprint's status must agree with its last verdict and handoff.

Two contradictory records were accepted (probes HP-P13, HP-P14):
- a sprint marked blocked whose last attempt passed: a blocked handoff hands a
  failing sprint to a human with its last failing evidence, so it ends on a
  verdict that is not a pass;
- a sprint marked passed that still carries a handoff: a passed sprint has
  handoff null (the skill's own example), or it was not handed to a human.
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "harness-orchestrate.py"


def att(verdict, cost=1.0):
    return {"verdict": verdict, "cost": cost, "evidence": "evaluator note app/ledger.py:41"}


HANDOFF = {"objections": "CSV export drops BOM", "attempts_spent": 2,
           "last_failing_evidence": "shot-7.png and test run 12", "decision": "change the contract"}


def record(attempts, status, handoff=None):
    return {"run": "ledger", "ceiling": 40.0, "next_call_max_cost": 2.0,
            "sprints": [{"id": "s1", "planner_spec": "spec.md", "contract": "contract.md",
                         "generator_output": "app/", "attempts": attempts, "status": status,
                         "handoff": handoff}]}


def run(rec):
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "run.json"
        path.write_text(json.dumps(rec), encoding="utf-8")
        proc = subprocess.run([sys.executable, str(SCRIPT), str(path)],
                              capture_output=True, text=True, encoding="utf-8")
        return proc.returncode, proc.stdout + proc.stderr


class StatusConflicts(unittest.TestCase):
    def test_blocked_sprint_whose_last_attempt_passed_fails(self):
        code, out = run(record([att("fail"), att("pass")], "blocked", dict(HANDOFF)))
        self.assertEqual(code, 1, out)
        self.assertIn("ORC-05", out)
        self.assertIn("last attempt passed", out)

    def test_passed_sprint_with_a_handoff_fails(self):
        code, out = run(record([att("fail"), att("pass")], "passed", dict(HANDOFF)))
        self.assertEqual(code, 1, out)
        self.assertIn("ORC-05", out)
        self.assertIn("handoff", out)

    def test_passed_sprint_with_null_handoff_passes(self):
        code, out = run(record([att("fail"), att("pass")], "passed", None))
        self.assertEqual(code, 0, out)

    def test_blocked_sprint_ending_on_a_failure_passes(self):
        code, out = run(record([att("fail"), att("fail")], "blocked", dict(HANDOFF)))
        self.assertEqual(code, 0, out)


if __name__ == "__main__":
    unittest.main()
