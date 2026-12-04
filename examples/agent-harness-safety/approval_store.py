"""Atomic approval store: single-use approvals bound to one actor, one
target, one action and one amount.

Reference implementation for the agent-harness-safety skill. An approval
is issued by a human for an exact tuple (actor, target, action, amount)
and is consumed at most once: the check that the approval exists, is
unused and matches the tuple, and the marking of it as used happen
inside one lock, so two simultaneous consumes of the same approval
cannot both succeed. The second one is refused.

What this proves: in one process, a captured approval cannot be replayed
with a changed field, cannot be replayed unchanged a second time, and
cannot be honoured twice when two requests present it at the same time.

What it does not prove: durability across a crash (this store lives in
memory — restart it and the approvals are gone, so a production store
needs the same check-and-consume against durable storage), that the
human saw the right target before approving, or that the downstream
effect happened exactly once (that needs the idempotency check in
agent-production). It is a reference, not a production store: no
persistence, no expiry, no audit log of its own.

Usage:
    store = ApprovalStore()
    approval_id = store.issue(actor="agent-1", target="order-123",
                              action="refund", amount=50)
    store.consume(approval_id, actor="agent-1", target="order-123",
                  action="refund", amount=50)   # True, first use
    store.consume(approval_id, actor="agent-1", target="order-123",
                  action="refund", amount=50)   # False, already used
    store.consume(approval_id, actor="agent-1", target="order-123",
                  action="refund", amount=500)  # False, amount differs

Standard library only. A TypeScript port of the same logic lives in
approval_store.ts beside this file.
"""

import itertools
import threading
import uuid


class ApprovalStore:
    """Single-use approvals, bound to (actor, target, action, amount).

    Every public method takes the store lock for its whole body, so the
    check (exists, unused, fields match) and the consume (mark used)
    are one indivisible step. Two threads presenting the same approval
    at the same time get exactly one True between them.
    """

    def __init__(self):
        self._lock = threading.Lock()
        self._approvals = {}  # approval_id -> dict(actor, target, action, amount, used)
        self._counter = itertools.count(1)

    def issue(self, actor, target, action, amount):
        """Record a new approval for the exact tuple. Returns its id.

        Amount is compared by equality at consume time, so issue and
        consume must agree on the type: issue 50 and consume 50, not
        "50" against 50.
        """
        approval_id = "appr-%06d-%s" % (next(self._counter), uuid.uuid4().hex[:8])
        with self._lock:
            self._approvals[approval_id] = {
                "actor": actor,
                "target": target,
                "action": action,
                "amount": amount,
                "used": False,
            }
        return approval_id

    def consume(self, approval_id, actor, target, action, amount):
        """Atomically check and consume an approval. Returns True only
        on the single honoured use.

        Returns False when the id is unknown, when the approval was
        already used, or when any one of actor, target, action or
        amount differs from what was approved. A False never consumes
        anything, so a refused attempt does not burn the approval.
        """
        with self._lock:
            record = self._approvals.get(approval_id)
            if record is None:
                return False
            if record["used"]:
                return False
            if record["actor"] != actor:
                return False
            if record["target"] != target:
                return False
            if record["action"] != action:
                return False
            if record["amount"] != amount:
                return False
            record["used"] = True
            return True

    def status(self, approval_id):
        """Return "unused", "used", or "unknown" for an approval id."""
        with self._lock:
            record = self._approvals.get(approval_id)
            if record is None:
                return "unknown"
            return "used" if record["used"] else "unused"
