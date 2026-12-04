"""Regression tests for scripts/harness-orchestrate.py.

Each test builds a run record in a temp dir and runs the validator
through its CLI and directly. Run from the repo root:

    python3 -m unittest discover -s scripts/tests -v

The suite proves what the validator catches and what it deliberately
does not claim: the attempt cap, the blocked handoff, and the spending
ceiling with the next call's maximum cost reserved. It does not prove
the agents did the work the record claims.
"""

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "harness-orchestrate.py"))

spec = importlib.util.spec_from_file_location("harness_orchestrate", SCRIPT)
orchestrate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(orchestrate)


def base_record(**overrides):
    record = {
        "run": "test-app",
        "ceiling": 200.0,
        "next_call_max_cost": 5.0,
        "sprints": [
            {
                "id": "sprint-1",
                "planner_spec": "spec.md",
                "contract": "contract.md",
                "generator_output": "app/",
                "attempts": [
                    {"verdict": "fail", "cost": 12.5, "evidence": "evaluator note, file and line"},
                    {"verdict": "pass", "cost": 10.0, "evidence": "screenshot and test run"},
                ],
                "status": "passed",
                "handoff": None,
            }
        ],
    }
    record.update(overrides)
    return record


def blocked_sprint(sprint_id="sprint-2", attempts=3, handoff=True):
    sprint = {
        "id": sprint_id,
        "planner_spec": "spec.md",
        "contract": "contract.md",
        "generator_output": "app/",
        "attempts": [
            {"verdict": "fail", "cost": 9.0, "evidence": "evaluator note %d" % i}
            for i in range(attempts)
        ],
        "status": "blocked",
        "handoff": {
            "objections": "evaluator objections",
            "attempts_spent": attempts,
            "last_failing_evidence": "screenshot and test run",
            "decision": "change the contract, change the design, or drop the feature",
        } if handoff else None,
    }
    return sprint


def run_cli(record):
    with tempfile.TemporaryDirectory() as root:
        path = os.path.join(root, "run.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(record, f)
        proc = subprocess.run(
            [sys.executable, SCRIPT, path],
            capture_output=True, text=True, timeout=60,
        )
        return proc.returncode, proc.stdout


def finding_ids(record):
    return [f["id"] for f in orchestrate.validate(record)]


class OrchestrateTest(unittest.TestCase):
    def test_valid_record_passes(self):
        record = base_record()
        record["sprints"].append(blocked_sprint())
        self.assertEqual(orchestrate.validate(record), [])
        code, out = run_cli(record)
        self.assertEqual(code, 0, out)
        self.assertIn("all checks passed", out)

    def test_fourth_attempt_fails_orc02(self):
        record = base_record()
        record["sprints"][0]["attempts"].append(
            {"verdict": "fail", "cost": 1.0, "evidence": "again"})
        record["sprints"][0]["attempts"].append(
            {"verdict": "fail", "cost": 1.0, "evidence": "again"})
        self.assertIn("ORC-02", finding_ids(record))
        code, out = run_cli(record)
        self.assertEqual(code, 1, out)

    def test_three_failures_without_blocked_handoff_fail_orc03(self):
        record = base_record()
        sprint = blocked_sprint(handoff=False)
        sprint["status"] = "passed"
        record["sprints"].append(sprint)
        self.assertIn("ORC-03", finding_ids(record))

    def test_blocked_handoff_missing_field_fails_orc03(self):
        record = base_record()
        sprint = blocked_sprint()
        del sprint["handoff"]["decision"]
        record["sprints"].append(sprint)
        self.assertIn("ORC-03", finding_ids(record))

    def test_handoff_attempt_count_mismatch_fails_orc05(self):
        record = base_record()
        sprint = blocked_sprint()
        sprint["handoff"]["attempts_spent"] = 2
        record["sprints"].append(sprint)
        self.assertIn("ORC-05", finding_ids(record))

    def test_ceiling_breach_fails_orc04(self):
        record = base_record(ceiling=20.0)
        self.assertIn("ORC-04", finding_ids(record))

    def test_next_call_reservation_blocks_a_sprint(self):
        """Spent 196 of a 200 ceiling with a 5.00 next-call maximum:
        the remaining 4.00 cannot cover the next call, so the run
        must have stopped before the second sprint."""
        record = base_record(ceiling=200.0, next_call_max_cost=5.0)
        record["sprints"][0]["attempts"] = [
            {"verdict": "fail", "cost": 100.0, "evidence": "note"},
            {"verdict": "pass", "cost": 96.0, "evidence": "note"},
        ]
        record["sprints"].append(blocked_sprint())
        self.assertIn("ORC-04", finding_ids(record))

    def test_pass_without_evidence_fails_orc05(self):
        record = base_record()
        record["sprints"][0]["attempts"][1]["evidence"] = ""
        self.assertIn("ORC-05", finding_ids(record))

    def test_missing_contract_fails_orc01(self):
        record = base_record()
        del record["sprints"][0]["contract"]
        self.assertIn("ORC-01", finding_ids(record))

    def test_missing_ceiling_fails_orc04(self):
        record = base_record()
        del record["ceiling"]
        self.assertIn("ORC-04", finding_ids(record))

    def test_empty_sprints_fails_orc01(self):
        record = base_record(sprints=[])
        self.assertIn("ORC-01", finding_ids(record))

    def test_negative_cost_fails_orc05(self):
        record = base_record()
        record["sprints"][0]["attempts"][0]["cost"] = -1.0
        self.assertIn("ORC-05", finding_ids(record))

    def test_cli_missing_file_exits_2(self):
        proc = subprocess.run(
            [sys.executable, SCRIPT, "/nonexistent/run.json"],
            capture_output=True, text=True, timeout=60,
        )
        self.assertEqual(proc.returncode, 2)


if __name__ == "__main__":
    unittest.main()
