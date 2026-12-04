"""Regression tests for examples/agent-harness-safety/approval_store.py.

Each test exercises the atomic approval store directly: issue an
approval, consume it, and check the store refuses every replay. Run
from the repo root:

    python3 -m unittest discover -s scripts/tests -v

The suite proves what the store enforces and what it deliberately
does not claim: single-use and binding to actor, target, action and
amount, in one process. It does not prove durability across a crash —
the store lives in memory — or that the downstream effect happened
exactly once.
"""

import importlib.util
import os
import threading
import unittest

STORE = os.path.normpath(os.path.join(
    os.path.dirname(__file__), "..", "..", "examples",
    "agent-harness-safety", "approval_store.py"))
TS_PATH = os.path.normpath(os.path.join(
    os.path.dirname(__file__), "..", "..", "examples",
    "agent-harness-safety", "approval_store.ts"))

spec = importlib.util.spec_from_file_location("approval_store", STORE)
approval_store = importlib.util.module_from_spec(spec)
spec.loader.exec_module(approval_store)

ApprovalStore = approval_store.ApprovalStore


class ApprovalStoreTest(unittest.TestCase):
    def setUp(self):
        self.store = ApprovalStore()

    def _issue(self, actor="agent-1", target="order-123", action="refund", amount=50):
        return self.store.issue(actor, target, action, amount)

    def test_first_use_honoured(self):
        approval = self._issue()
        self.assertTrue(self.store.consume(approval, "agent-1", "order-123", "refund", 50))
        self.assertEqual(self.store.status(approval), "used")

    def test_replay_refused(self):
        approval = self._issue()
        self.assertTrue(self.store.consume(approval, "agent-1", "order-123", "refund", 50))
        self.assertFalse(self.store.consume(approval, "agent-1", "order-123", "refund", 50))
        self.assertEqual(self.store.status(approval), "used")

    def test_wrong_actor_refused_and_approval_survives(self):
        approval = self._issue()
        self.assertFalse(self.store.consume(approval, "agent-2", "order-123", "refund", 50))
        self.assertEqual(self.store.status(approval), "unused")
        self.assertTrue(self.store.consume(approval, "agent-1", "order-123", "refund", 50))

    def test_wrong_target_refused(self):
        approval = self._issue()
        self.assertFalse(self.store.consume(approval, "agent-1", "order-124", "refund", 50))
        self.assertEqual(self.store.status(approval), "unused")

    def test_wrong_action_refused(self):
        approval = self._issue()
        self.assertFalse(self.store.consume(approval, "agent-1", "order-123", "delete", 50))
        self.assertEqual(self.store.status(approval), "unused")

    def test_wrong_amount_refused(self):
        approval = self._issue()
        self.assertFalse(self.store.consume(approval, "agent-1", "order-123", "refund", 500))
        self.assertEqual(self.store.status(approval), "unused")
        self.assertTrue(self.store.consume(approval, "agent-1", "order-123", "refund", 50))

    def test_unknown_id_refused(self):
        self.assertFalse(self.store.consume("appr-nope", "agent-1", "order-123", "refund", 50))
        self.assertEqual(self.store.status("appr-nope"), "unknown")

    def test_simultaneous_consumes_admit_exactly_one(self):
        approval = self._issue()
        barrier = threading.Barrier(2)
        results = []

        def consume():
            barrier.wait(timeout=30)
            results.append(self.store.consume(
                approval, "agent-1", "order-123", "refund", 50))

        threads = [threading.Thread(target=consume) for _ in range(2)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=30)
        self.assertFalse(any(t.is_alive() for t in threads), "a consumer thread did not finish")
        self.assertEqual(sorted(results), [False, True],
                         "two simultaneous consumes must admit exactly one, got %s" % results)

    def test_two_approvals_are_independent(self):
        first = self._issue()
        second = self._issue()
        self.assertTrue(self.store.consume(first, "agent-1", "order-123", "refund", 50))
        self.assertTrue(self.store.consume(second, "agent-1", "order-123", "refund", 50))

    def test_typescript_port_exists_with_same_api(self):
        """The TypeScript reference must exist and expose the same
        three methods. This checks the port is present and aligned, not
        that it runs — run `node approval_store.ts` for the live demo."""
        self.assertTrue(os.path.isfile(TS_PATH), "approval_store.ts missing")
        with open(TS_PATH, "r", encoding="utf-8") as f:
            text = f.read()
        for method in ("issue(", "consume(", "status("):
            self.assertIn(method, text, "TypeScript port is missing %s" % method)
        self.assertIn("used = true", text,
                      "TypeScript port must mark the approval used in the consume step")


if __name__ == "__main__":
    unittest.main()
