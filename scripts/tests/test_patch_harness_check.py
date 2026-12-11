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
import shutil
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
        version. Uses the real rollback command: the v2 snapshot
        stays on disk, the rollback is logged, and the new commit
        notes it was based on the rollback."""
        with tempfile.TemporaryDirectory() as root:
            store = ref.AtomicStore(root)
            first = store.stage([{"path": "/a", "value": 1}], 1, "w", "v2")
            store.approve(first)
            self.assertEqual(store.live_version(), 2)
            self.assertEqual(store.rollback(1), 1)
            self.assertEqual(store.live_version(), 1)
            self.assertEqual(store.high_water(), 2)
            self.assertEqual(store.live_state(), {})
            self.assertEqual(sorted(store.snapshot_versions()), [1, 2])
            rollbacks = [e for e in store.changelog() if e.get("event") == "rollback"]
            self.assertEqual(len(rollbacks), 1)
            self.assertEqual(rollbacks[0].get("version"), 1)
            self.assertEqual(rollbacks[0].get("from"), 2)
            self.assertIn("time", rollbacks[0])
            second = store.stage([{"path": "/b", "value": 2}], 1, "w", "after rollback")
            self.assertEqual(store.approve(second), 3)
            self.assertEqual(sorted(store.snapshot_versions()), [1, 2, 3])
            commits = [e for e in store.changelog() if e.get("event") == "commit"]
            self.assertTrue(commits[-1].get("based_on_rollback"),
                            "the commit after a rollback must note it in the changelog")

    def test_typescript_port_exists(self):
        ts_path = os.path.join(os.path.dirname(REF), "atomic_commit.ts")
        self.assertTrue(os.path.isfile(ts_path), "atomic_commit.ts missing")
        with open(ts_path, "r", encoding="utf-8") as f:
            text = f.read()
        for token in ("finishCommit", "recover", "VersionClaimError", "NeedsHuman"):
            self.assertIn(token, text, "TypeScript port is missing %s" % token)

    def test_typescript_port_refuses_a_negative_price(self):
        # Round 3 decision 5: the port validates the whole staged state the way the Python reference does. The demo is
        # run when this machine's Node.js can run a .ts file directly; on an older Node.js the test is skipped.
        node = shutil.which("node")
        if node is None:
            self.skipTest("node is not installed")
        ts_path = os.path.join(os.path.dirname(REF), "atomic_commit.ts")
        with tempfile.TemporaryDirectory() as tmp:
            proc = subprocess.run([node, ts_path], capture_output=True, text=True, timeout=120, cwd=tmp,
                                  encoding="utf-8", errors="replace")
        if "ERR_UNKNOWN_FILE_EXTENSION" in proc.stderr:
            self.skipTest("this Node.js does not run TypeScript files directly")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = proc.stdout.splitlines()
        self.assertEqual([line for line in lines if not line.endswith(": PASS")], [])
        for label in ("commit", "negative price refused", "own validator used", "validator off"):
            self.assertIn(label + ": PASS", lines)


class ReferencePatchTest(unittest.TestCase):
    """Array paths, add/remove ops and rollback against the reference:
    the skill claims RFC 6902 add, replace and remove, and the worked
    example walks /products/0/price, so the reference must implement
    them, not just flat-dict replacement."""

    def _seeded_store(self, root):
        store = ref.AtomicStore(root)
        store.approve(store.stage(
            [{"path": "/products", "value": [
                {"name": "a", "price": 65},
                {"name": "b", "price": 58},
                {"name": "c", "price": 90},
            ]}], 1, "w", "seed"))
        return store

    def test_array_index_replace(self):
        with tempfile.TemporaryDirectory() as root:
            store = self._seeded_store(root)
            store.approve(store.stage(
                [{"path": "/products/0/price", "value": 58.5}], 2, "w", "discount"))
            self.assertEqual(store.live_state()["products"][0]["price"], 58.5)
            self.assertEqual(store.live_state()["products"][1]["price"], 58)

    def test_add_appends_to_list_and_inserts_at_index(self):
        with tempfile.TemporaryDirectory() as root:
            store = self._seeded_store(root)
            store.approve(store.stage(
                [{"op": "add", "path": "/products/-",
                  "value": {"name": "d", "price": 10}}], 2, "w", "append"))
            self.assertEqual(len(store.live_state()["products"]), 4)
            store.approve(store.stage(
                [{"op": "add", "path": "/products/1",
                  "value": {"name": "x", "price": 1}}], 3, "w", "insert"))
            names = [p["name"] for p in store.live_state()["products"]]
            self.assertEqual(names, ["a", "x", "b", "c", "d"])

    def test_add_sets_dict_key(self):
        with tempfile.TemporaryDirectory() as root:
            store = ref.AtomicStore(root)
            store.approve(store.stage(
                [{"op": "add", "path": "/flag", "value": True}], 1, "w", "add key"))
            self.assertTrue(store.live_state()["flag"])

    def test_remove_dict_key_and_list_item(self):
        with tempfile.TemporaryDirectory() as root:
            store = self._seeded_store(root)
            store.approve(store.stage(
                [{"op": "remove", "path": "/products/2"}], 2, "w", "drop c"))
            names = [p["name"] for p in store.live_state()["products"]]
            self.assertEqual(names, ["a", "b"])
            store.approve(store.stage(
                [{"op": "add", "path": "/flag", "value": True}], 3, "w", "add flag"))
            store.approve(store.stage(
                [{"op": "remove", "path": "/flag"}], 4, "w", "drop flag"))
            self.assertNotIn("flag", store.live_state())

    def test_multi_remove_runs_in_descending_index_order(self):
        """Removals listed in ascending index order must still remove
        the items they named: removing /products/0 first would shift
        /products/1 onto the wrong item."""
        with tempfile.TemporaryDirectory() as root:
            store = self._seeded_store(root)
            store.approve(store.stage(
                [{"op": "remove", "path": "/products/0"},
                 {"op": "remove", "path": "/products/1"}], 2, "w", "drop a and b"))
            names = [p["name"] for p in store.live_state()["products"]]
            self.assertEqual(names, ["c"])

    def test_rollback_restores_snapshot_and_logs(self):
        with tempfile.TemporaryDirectory() as root:
            store = self._seeded_store(root)
            store.approve(store.stage(
                [{"path": "/products/0/price", "value": 58.5}], 2, "w", "discount"))
            # Roll back to v2, the seeded state: the discount is gone,
            # the seed price is back, and v3's snapshot stays on disk.
            self.assertEqual(store.rollback(2), 2)
            self.assertEqual(store.live_version(), 2)
            self.assertEqual(store.high_water(), 3)
            self.assertEqual(store.live_state()["products"][0]["price"], 65)
            self.assertEqual(store.snapshot_versions(), [1, 2, 3])
            rollbacks = [e for e in store.changelog() if e.get("event") == "rollback"]
            self.assertEqual(len(rollbacks), 1)
            self.assertEqual(rollbacks[0]["version"], 2)
            self.assertEqual(rollbacks[0]["from"], 3)
            self.assertIn("time", rollbacks[0])

    def test_rollback_unknown_version_raises(self):
        with tempfile.TemporaryDirectory() as root:
            store = ref.AtomicStore(root)
            with self.assertRaises(ValueError):
                store.rollback(99)
            self.assertEqual(store.live_version(), 1)

    def test_rollback_refuses_with_pending_commit(self):
        """A rollback must never swallow an approved commit that is
        mid-flight: with a durable pending record it refuses, and
        recovery still finishes the commit."""
        with tempfile.TemporaryDirectory() as root:
            store = ref.AtomicStore(root)
            session = store.stage([{"path": "/a", "value": 1}], 1, "w", "change")
            with self.assertRaises(ref.SimulatedCrash):
                store.approve(session, crash_after="reservation")
            with self.assertRaises(RuntimeError):
                store.rollback(1)
            self.assertEqual(store.recover(), "recovered")
            self.assertEqual(store.live_version(), 2)

    def test_unsupported_op_fails_before_reservation(self):
        with tempfile.TemporaryDirectory() as root:
            store = ref.AtomicStore(root)
            with self.assertRaises(ValueError):
                store.stage([{"op": "move", "path": "/a", "value": 1}], 1, "w", "bad op")
            self.assertEqual(store.live_version(), 1)
            self.assertFalse(store.has_pending())

    def test_replace_missing_list_index_raises(self):
        with tempfile.TemporaryDirectory() as root:
            store = self._seeded_store(root)
            with self.assertRaises(ValueError):
                store.stage([{"path": "/products/9/price", "value": 1}], 2, "w", "bad index")
            self.assertEqual(store.live_version(), 2)

    def test_remove_missing_key_raises(self):
        with tempfile.TemporaryDirectory() as root:
            store = ref.AtomicStore(root)
            with self.assertRaises(ValueError):
                store.stage([{"op": "remove", "path": "/nope"}], 1, "w", "bad remove")
            self.assertEqual(store.live_version(), 1)


class RunnerPathTest(unittest.TestCase):
    def test_cli_path_checks_copy_of_reference(self):
        """--path runs the four checks against a module at another
        location, so the runner checks a user's own store, not just
        the repo's static example."""
        with tempfile.TemporaryDirectory() as root:
            copy = os.path.join(root, "my_store.py")
            shutil.copy(REF, copy)
            code, out = run_cli(["--path", copy])
            self.assertEqual(code, 0, out)
            self.assertIn("4 passed, 0 failed.", out)
            self.assertIn(copy, out)

    def test_cli_path_checks_failing_user_module(self):
        """A user module that cannot hold the protocol fails the run
        instead of silently falling back to the reference."""
        stub = (
            "class SimulatedCrash(Exception):\n"
            "    pass\n"
            "class VersionClaimError(Exception):\n"
            "    pass\n"
            "class NeedsHuman(Exception):\n"
            "    pass\n"
            "class AtomicStore:\n"
            "    def __init__(self, root):\n"
            "        raise RuntimeError('not a store')\n"
        )
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "broken_store.py")
            with open(path, "w", encoding="utf-8") as f:
                f.write(stub)
            code, out = run_cli(["--path", path])
            self.assertEqual(code, 1, out)
            self.assertIn("0 passed, 4 failed.", out)

    def test_cli_path_missing_file_exits_2(self):
        code, out = run_cli(["--path", "/nonexistent/store.py"])
        self.assertEqual(code, 2)
        self.assertEqual(out, "")

    def test_cli_json_names_reference(self):
        code, out = run_cli(["--json"])
        self.assertEqual(code, 0, out)
        data = json.loads(out)
        self.assertEqual(data["reference"], REF)


class InstalledLayoutTest(unittest.TestCase):
    def test_runs_with_no_arguments_from_installed_skill_folder(self):
        # Installed, the script sits in <skill>/scripts and the
        # reference in <skill>/examples/deterministic-agent-harness.
        with tempfile.TemporaryDirectory() as skill, \
                tempfile.TemporaryDirectory() as elsewhere:
            scripts_dir = os.path.join(skill, "scripts")
            example_dir = os.path.join(skill, "examples", "deterministic-agent-harness")
            os.makedirs(scripts_dir)
            os.makedirs(example_dir)
            shutil.copy(SCRIPT, scripts_dir)
            shutil.copy(REF, example_dir)
            proc = subprocess.run(
                [sys.executable, os.path.join(scripts_dir, "patch-harness-check.py")],
                capture_output=True, text=True, cwd=elsewhere, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)


class StageValidationTest(unittest.TestCase):
    """stage() validates the whole resulting state and names the winner."""

    def _store(self, root):
        store = ref.AtomicStore(root)
        seed = [{"op": "add", "path": "/products", "value": [{"id": "p1", "price": 65, "quantity": 4}]},
                {"op": "add", "path": "/shipping", "value": {"fee": 5}}]
        store.approve(store.stage(seed, 1, "seed", "seed"))
        return store

    def test_invalid_numbers_are_refused_at_stage(self):
        bad = ([{"path": "/products/0/price", "value": -5}], [{"path": "/products/0/price", "value": "-5"}],
               [{"path": "/products/0/price", "value": -0.01}], [{"path": "/products/0/price", "value": None}],
               [{"path": "/products/0/quantity", "value": -1}], [{"path": "/shipping/fee", "value": -5}],
               [{"path": "/products/0", "value": {"id": "p1", "price": -5, "quantity": 1}}],
               [{"op": "add", "path": "/products/-", "value": {"id": "p2", "price": -5, "quantity": 1}}])
        for patches in bad:
            with self.subTest(patches=patches), tempfile.TemporaryDirectory() as root:
                store = self._store(root)
                with self.assertRaises(ValueError):
                    store.stage(patches, 2, "w", "bad")
                self.assertEqual(store.live_version(), 2)

    def test_valid_and_custom_validated_patches_stage(self):
        with tempfile.TemporaryDirectory() as root:
            store = self._store(root)
            store.stage([{"path": "/products/0/price", "value": 0}], 2, "w", "free")
            store.stage([{"path": "/shipping/fee", "value": -5}], 2, "w", "credit", validator=False)

    def test_loser_error_names_the_winning_session(self):
        with tempfile.TemporaryDirectory() as root:
            store = self._store(root)
            first = store.stage([{"path": "/products/0/price", "value": 60}], 2, "a", "a")
            second = store.stage([{"path": "/products/0/price", "value": 61}], 2, "b", "b")
            store.approve(first)
            with self.assertRaises(ref.VersionClaimError) as caught:
                store.approve(second)
            self.assertEqual(caught.exception.winner, first)
            self.assertIn(first, str(caught.exception))


if __name__ == "__main__":
    unittest.main()
