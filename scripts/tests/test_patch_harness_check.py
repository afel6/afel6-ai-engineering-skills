"""Regression tests for scripts/patch-harness-check.py and the
reference implementation in examples/deterministic-agent-harness/
atomic_commit.py.

The tests run the runner end to end through its CLI, then check each
barrier directly against the reference: the sequential double
approval, the barrier-synchronised parallel approval, the
mid-persistence kill with roll-forward, and the post-reservation
double restart. Run from the repo root:

    python3 -m unittest discover -s scripts/tests -v

The suite proves what the runner catches and what it deliberately
does not claim: the protocol holds when the crash is injected at an
exact point and the restart is a fresh load of the same directory.
It does not prove survival of a real power cut or a real SIGKILL
mid-write.
"""

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "patch-harness-check.py"))
REF = os.path.normpath(os.path.join(
    os.path.dirname(__file__), "..", "..", "examples",
    "deterministic-agent-harness", "atomic_commit.py"))

spec = importlib.util.spec_from_file_location("patch_harness_check", SCRIPT)
runner = importlib.util.module_from_spec(spec)
spec.loader.exec_module(runner)

ref_spec = importlib.util.spec_from_file_location("atomic_commit", REF)
ref = importlib.util.module_from_spec(ref_spec)
ref_spec.loader.exec_module(ref)


def run_cli(args=None):
    proc = subprocess.run(
        [sys.executable, SCRIPT] + (args or []),
        capture_output=True, text=True, timeout=120,
    )
    return proc.returncode, proc.stdout


class RunnerCliTest(unittest.TestCase):
    def test_cli_passes_all_four(self):
        code, out = run_cli()
        self.assertEqual(code, 0, out)
        for cid in ("PHC-01", "PHC-02", "PHC-03", "PHC-04"):
            self.assertIn(cid, out)
            self.assertIn("PASS  %s" % cid, out)
        self.assertIn("4 passed, 0 failed.", out)

    def test_cli_json_reports_four_passes(self):
        code, out = run_cli(["--json"])
        self.assertEqual(code, 0, out)
        data = json.loads(out)
        self.assertEqual(data["failed"], 0)
        self.assertEqual(len(data["findings"]), 4)
        self.assertTrue(all(f["passed"] for f in data["findings"]))


class BarrierTest(unittest.TestCase):
    def test_sequential_double_approval(self):
        passed, message = runner.check_sequential_double_approval(ref)
        self.assertTrue(passed, message)

    def test_barrier_parallel_approval(self):
        passed, message = runner.check_barrier_parallel_approval(ref)
        self.assertTrue(passed, message)

    def test_mid_persistence_kill(self):
        passed, message = runner.check_mid_persistence_kill(ref)
        self.assertTrue(passed, message)

    def test_post_reservation_double_restart(self):
        passed, message = runner.check_post_reservation_double_restart(ref)
        self.assertTrue(passed, message)


class ReferenceEdgeTest(unittest.TestCase):
    def test_crash_before_reservation_leaves_nothing(self):
        """A crash before the pending record is durable leaves the
        store exactly as it was: no pending record, live unchanged."""
        with tempfile.TemporaryDirectory() as root:
            store = ref.AtomicStore(root)
            session = store.stage([{"path": "/price", "value": 58.5}], 1, "writer-a", "change")
            # No crash hook fires before the reservation in the
            # reference, so simulate it: staging alone must not
            # change live state or leave a pending record.
            self.assertFalse(store.has_pending())
            self.assertEqual(store.live_version(), 1)
            self.assertEqual(store.live_state(), {})
            self.assertEqual(store.recover(), "nothing")
            store.approve(session)
            self.assertEqual(store.live_version(), 2)

    def test_recovery_refuses_unreconcilable_live_version(self):
        """If the live version matches neither the base nor the new
        version, recovery stops and requires a human instead of
        guessing."""
        with tempfile.TemporaryDirectory() as root:
            store = ref.AtomicStore(root)
            session = store.stage([{"path": "/price", "value": 58.5}], 1, "writer-a", "change")
            try:
                store.approve(session, crash_after="reservation")
            except ref.SimulatedCrash:
                pass
            # Tamper: move live to a version the pending record knows
            # nothing about.
            with open(os.path.join(root, "live.json"), "w", encoding="utf-8") as f:
                json.dump({"version": 99, "state": {}, "high_water": 99}, f)
            restarted = ref.AtomicStore(root)
            with self.assertRaises(ref.NeedsHuman):
                restarted.recover()
            self.assertTrue(restarted.has_pending(),
                            "the pending record must be left in place for the human")

    def test_rollback_then_new_commit_uses_high_water_mark(self):
        """A change committed after a rollback takes the next version
        past the highest version ever created, not past the live
        version."""
        with tempfile.TemporaryDirectory() as root:
            store = ref.AtomicStore(root)
            first = store.stage([{"path": "/a", "value": 1}], 1, "w", "v2")
            store.approve(first)
            self.assertEqual(store.live_version(), 2)
            # Roll back live to v1 by hand, as the skill's rollback
            # command would: the v2 snapshot stays on disk.
            with open(os.path.join(root, "live.json"), "w", encoding="utf-8") as f:
                json.dump({"version": 1, "state": {}, "high_water": 2}, f)
            second = store.stage([{"path": "/b", "value": 2}], 1, "w", "after rollback")
            self.assertEqual(store.approve(second), 3)
            self.assertEqual(sorted(store.snapshot_versions()), [1, 2, 3])

    def test_typescript_port_exists(self):
        ts_path = os.path.join(os.path.dirname(REF), "atomic_commit.ts")
        self.assertTrue(os.path.isfile(ts_path), "atomic_commit.ts missing")
        with open(ts_path, "r", encoding="utf-8") as f:
            text = f.read()
        for token in ("finishCommit", "recover", "VersionClaimError", "NeedsHuman"):
            self.assertIn(token, text, "TypeScript port is missing %s" % token)


if __name__ == "__main__":
    unittest.main()
