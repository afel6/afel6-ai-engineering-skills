"""Standalone reference implementation of the atomic commit from the
deterministic-agent-harness skill, with the four crash and concurrency
barriers the skill requires.

No imports from the skills repo: standard library only, so this file
runs on its own. The runner scripts/patch-harness-check.py executes
the four required tests against this implementation; the same protocol
is ported to TypeScript in atomic_commit.ts beside this file.

The protocol, from the skill:
- A proposal carries the base version it was built against. Staging
  fails if the live state has moved past it, and the commit checks
  again at commit time.
- The version check and the reservation are one indivisible step: the
  writer claims the base version with an atomic compare-and-swap on
  the version record, and the claim succeeds only if the live version
  still equals the base version. Exactly one writer can hold a claim
  on a given base version.
- A pending-commit record is written and made durable before the live
  state is touched. Only then does the commit touch the live state,
  then the snapshot, then the history entry. Only after all four are
  durable is the pending record cleared.
- Recovery rolls forward, never back. A crash before the reservation
  is durable leaves nothing behind. Once the reservation is durable,
  a restart finishes the commit: if the live version still equals the
  base version, apply the live change, then the snapshot and the
  history entry; if it already equals the new version, write only the
  missing snapshot and history entry; if it equals anything else,
  stop and require a human. A second restart changes nothing.
- Patches are standard RFC 6902 operations: add, replace, and remove.
  Paths walk dict keys and list indices, so /products/0/price reaches
  the first product's price, and add to /products/- appends to the
  list. One deviation from RFC 6902: a replace on a dict key that does
  not exist yet sets it (the RFC says the target must exist), because
  the checks stage against an empty store; a replace on a list index
  still needs the index; tighten it in your own store if you need the
  strict rule. A patch with no "op" is a replace, for the callers
  that only ever replace. Multi-item removals from one array run in descending
  index order, so removing one item never shifts the index of the
  next. rollback(target) is a deterministic command, not a patch: it
  restores the live state from that version's snapshot, leaves the
  snapshot on disk, keeps the high-water mark so the next commit
  still takes the next version past it, and records the rollback in
  the changelog with the target version and the time.

Layout inside the store directory:
    live.json       {"version": int, "state": {...}, "high_water": int}
    pending.json    the pending-commit record, present only mid-commit
    snapshots/v{n}.json   one immutable snapshot per committed version
    changelog.jsonl one JSON object per line: commits, rollbacks, failed claims

Crash hooks: pass crash_after="reservation" or crash_after="live" to
approve() to raise SimulatedCrash at that point, so a test can stop
the commit exactly there without timing a kill by hand. Pass a
threading.Barrier as claim_barrier to pause two writers at the claim
step and release them together.

What this proves: the protocol holds for one store on one machine with
one process at a time. What it does not prove: durability against a
real power cut (durability here is a file write plus flush and fsync;
a production store needs the same protocol against a real database
with real transactions), or safety under two processes writing the
same directory at once (the claim lock is in-process only).
"""

import json
import os
import threading
from datetime import datetime, timezone


class SimulatedCrash(Exception):
    """Raised by a crash hook to stop a commit at an exact point."""


class VersionClaimError(Exception):
    """The base version was already claimed or has moved.

    Attributes: base (the version claimed), winner (the session that
    holds the claim, or the live version that moved past it).
    """

    def __init__(self, base, winner):
        super().__init__(
            "version claim failed: base version %s already claimed by %s" % (base, winner))
        self.base = base
        self.winner = winner


class NeedsHuman(Exception):
    """Recovery found a live version it cannot reconcile with the
    pending record. The pending record is left in place and a human
    must decide; the store refuses to guess."""

    def __init__(self, live_version, base, new):
        super().__init__(
            "live version %s matches neither base %s nor new %s; "
            "human decision required" % (live_version, base, new))
        self.live_version = live_version
        self.base = base
        self.new = new


def _write_durable(path, text):
    """Write a file and flush it to disk before returning, so a crash
    after this call cannot lose it."""
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())


def _read_json(path):
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


NON_NEGATIVE_KEYS = frozenset(("price", "unitprice", "amount", "quantity", "stock", "inventory", "fee", "total"))


def validate_non_negative(state, _where=""):
    """Default whole-state validator: every value under a key in
    NON_NEGATIVE_KEYS, at any depth, must be a finite number >= 0 (a
    bool, a string such as "-5", None and NaN are refused). Raises
    ValueError naming the path."""
    if isinstance(state, dict):
        for key, value in state.items():
            here = "%s/%s" % (_where, key)
            if str(key).lower() in NON_NEGATIVE_KEYS and not isinstance(value, (dict, list)):
                ok = isinstance(value, (int, float)) and not isinstance(value, bool) and value == value and 0 <= value != float("inf")
                if not ok:
                    raise ValueError("invalid value %r at %s: expected a finite number >= 0" % (value, here))
            validate_non_negative(value, here)
    elif isinstance(state, list):
        for index, item in enumerate(state):
            validate_non_negative(item, "%s/%d" % (_where, index))


class AtomicStore:
    """A versioned store with atomic, recoverable commits."""

    def __init__(self, root):
        self.root = root
        self._lock = threading.Lock()
        self._sessions = {}  # session id -> dict(base, patches, owner, explanation)
        self._claimed_by = {}  # base version -> winning session id
        self._counter = 0
        os.makedirs(os.path.join(root, "snapshots"), exist_ok=True)
        if not os.path.exists(os.path.join(root, "live.json")):
            _write_durable(os.path.join(root, "live.json"),
                           json.dumps({"version": 1, "state": {}, "high_water": 1}))
            _write_durable(os.path.join(root, "snapshots", "v1.json"),
                           json.dumps({"version": 1, "state": {}}))
            with open(os.path.join(root, "changelog.jsonl"), "w", encoding="utf-8") as f:
                f.write(json.dumps({"event": "init", "version": 1}) + "\n")

    # -- paths ---------------------------------------------------------

    def _live_path(self):
        return os.path.join(self.root, "live.json")

    def _pending_path(self):
        return os.path.join(self.root, "pending.json")

    def _snapshot_path(self, version):
        return os.path.join(self.root, "snapshots", "v%d.json" % version)

    def _changelog_path(self):
        return os.path.join(self.root, "changelog.jsonl")

    # -- reads ---------------------------------------------------------

    def live_version(self):
        return _read_json(self._live_path())["version"]

    def live_state(self):
        return _read_json(self._live_path())["state"]

    def high_water(self):
        return _read_json(self._live_path())["high_water"]

    def snapshot_versions(self):
        out = []
        for name in os.listdir(os.path.join(self.root, "snapshots")):
            if name.startswith("v") and name.endswith(".json"):
                try:
                    out.append(int(name[1:-5]))
                except ValueError:
                    pass
        return sorted(out)

    def changelog(self):
        entries = []
        path = self._changelog_path()
        if os.path.exists(path):
            with open(path, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line:
                        entries.append(json.loads(line))
        return entries

    def has_pending(self):
        return os.path.exists(self._pending_path())

    # -- staging -------------------------------------------------------

    def stage(self, patches, base_version, owner, explanation, validator=None):
        """Stage a proposal against a base version.

        Patches are RFC 6902 operations — {"op": "add"|"replace"|
        "remove", "path": "/a/0/b", "value": ...}. Every proposal is
        applied to a clone of the live state before it is staged, so a
        patch that is not an object, names an unsupported op or a path
        that does not exist is refused here, not after the human has
        approved. The WHOLE resulting state is then validated:
        validator(new_state) must raise ValueError to refuse it. With
        validator=None the built-in validate_non_negative runs: every
        value under a key in NON_NEGATIVE_KEYS (any case, anywhere in
        the state) must be a finite number >= 0. That default is a
        demo schema for a shop, not a general one: pass your own
        validator for your own schema, or validator=False for none.
        The store keeps its own copy of the patches, so a change the
        caller makes to its list after stage() returns is not
        committed; a value JSON cannot hold (a set, NaN, infinity) is
        refused with ValueError.
        Returns a session id. Raises VersionClaimError when the live
        state has moved past the base version, or ValueError when a
        patch or the resulting state is invalid.
        """
        with self._lock:
            live = _read_json(self._live_path())
            if live["version"] != base_version:
                winner = self._claimed_by.get(base_version, "live v%d" % live["version"])
                raise VersionClaimError(base_version, winner)
            if not isinstance(patches, list) or not all(
                    isinstance(p, dict) and isinstance(p.get("path"), str) for p in patches):
                raise ValueError("patches must be a list of objects, each with a string path")
            # Stage a private copy, made by a JSON round trip. The
            # caller keeps its own list: a patch it adds or changes
            # after this call is not part of the proposal, so approve()
            # commits exactly what was validated here. The round trip
            # also refuses, now and not after the human has approved, a
            # value the store could not write as JSON (a set, NaN).
            try:
                patches = json.loads(json.dumps(patches, allow_nan=False))
            except (TypeError, ValueError) as exc:
                raise ValueError("patches must hold JSON values only: %s" % (exc,)) from exc
            try:
                new_state = self._apply(live["state"], patches)
            except (KeyError, IndexError, TypeError) as exc:
                raise ValueError("patch does not apply to the live state: %s" % (exc,)) from exc
            if validator is None:
                validator = validate_non_negative
            if validator:
                validator(new_state)
            self._counter += 1
            session = "sess-%d" % self._counter
            self._sessions[session] = {
                "base": base_version,
                "patches": patches,
                "owner": owner,
                "explanation": explanation,
            }
            return session

    # -- commit --------------------------------------------------------

    def approve(self, session, crash_after=None, claim_barrier=None):
        """Commit a staged session atomically. Returns the new version.

        The claim, the live change, the snapshot and the history entry
        either all land, or the commit fails before the reservation is
        durable and the system is left exactly as it was. Raises
        VersionClaimError when another writer already claimed the base
        version; the failed attempt is recorded in the changelog.
        Raises SimulatedCrash when a crash hook fires.
        """
        # The barrier is waited on BEFORE the lock is taken: both
        # writers pause here and are released together, then race for
        # the claim. Waiting while holding the lock would deadlock,
        # because the second writer could never reach the barrier.
        if claim_barrier is not None:
            claim_barrier.wait(timeout=30)
        with self._lock:
            staged = self._sessions.get(session)
            if staged is None:
                raise KeyError("unknown session %s" % session)
            base = staged["base"]
            live = _read_json(self._live_path())
            if live["version"] != base:
                winner = self._claimed_by.get(base, "live v%d" % live["version"])
                self._record_failed_claim(base, session, winner)
                raise VersionClaimError(base, winner)
            new_version = live["high_water"] + 1
            new_state = self._apply(live["state"], staged["patches"])
            pending = {
                "new_version": new_version,
                "base": base,
                "session": session,
                "owner": staged["owner"],
                "patches": staged["patches"],
                "explanation": staged["explanation"],
                "state": new_state,
            }
            # The reservation: durable before anything else is touched.
            _write_durable(self._pending_path(), json.dumps(pending))
            self._claimed_by[base] = session
            if crash_after == "reservation":
                raise SimulatedCrash("crashed after reservation, live still at base v%d" % base)
            self._finish_commit(pending, crash_after=crash_after)
            del self._sessions[session]
            return new_version

    def _finish_commit(self, pending, crash_after=None):
        """Land the live change, snapshot and history entry for a
        durable pending record, then clear the pending record. Safe to
        call twice: a second call finds the live version already at
        the new version and writes only what is still missing."""
        live = _read_json(self._live_path())
        if live["version"] == pending["base"]:
            _write_durable(self._live_path(), json.dumps({
                "version": pending["new_version"],
                "state": pending["state"],
                "high_water": pending["new_version"],
            }))
            if crash_after == "live":
                raise SimulatedCrash("crashed after live change, before snapshot")
        elif live["version"] != pending["new_version"]:
            raise NeedsHuman(live["version"], pending["base"], pending["new_version"])
        if not os.path.exists(self._snapshot_path(pending["new_version"])):
            _write_durable(self._snapshot_path(pending["new_version"]),
                           json.dumps({"version": pending["new_version"],
                                       "state": pending["state"]}))
        if not any(e.get("event") == "commit"
                   and e.get("version") == pending["new_version"]
                   for e in self.changelog()):
            entry = {
                "event": "commit",
                "version": pending["new_version"],
                "base": pending["base"],
                "owner": pending["owner"],
                "explanation": pending["explanation"],
                "patches": pending["patches"],
            }
            if pending["base"] < pending["new_version"] - 1:
                # The live version sat below the high-water mark when
                # this commit was built, so the store had been rolled
                # back: note that in the history entry.
                entry["based_on_rollback"] = True
            with open(self._changelog_path(), "a", encoding="utf-8") as f:
                f.write(json.dumps(entry) + "\n")
                f.flush()
                os.fsync(f.fileno())
        if os.path.exists(self._pending_path()):
            os.remove(self._pending_path())

    def _record_failed_claim(self, base, session, winner):
        with open(self._changelog_path(), "a", encoding="utf-8") as f:
            f.write(json.dumps({
                "event": "failed_claim",
                "base": base,
                "session": session,
                "winner": winner,
            }) + "\n")
            f.flush()
            os.fsync(f.fileno())

    @staticmethod
    def _split_path(path):
        """Split an RFC 6902 path into its parts, unescaping ~1 to /
        and ~0 to ~. Raises ValueError when the path does not start
        with /."""
        if not isinstance(path, str) or not path.startswith("/"):
            raise ValueError("patch path must start with /: %r" % (path,))
        return [part.replace("~1", "/").replace("~0", "~")
                for part in path.split("/")[1:]]

    @staticmethod
    def _list_index(part, length, allow_end=False):
        """Parse a path part as a list index. Raises ValueError for a
        part that is not a number or is out of range; allow_end also
        accepts the index one past the last item, for add."""
        try:
            idx = int(part)
        except (TypeError, ValueError):
            raise ValueError("array index must be a number: %r" % (part,))
        limit = length if allow_end else length - 1
        if idx < 0 or idx > limit:
            raise ValueError("array index %d out of range for length %d" % (idx, length))
        return idx

    @classmethod
    def _resolve_parent(cls, state, parts):
        """Return (parent, last_part) for a path's parent node, so the
        final step can read or write it. Intermediate dict keys and
        list indices must already exist; a missing step raises
        KeyError or ValueError instead of inventing state."""
        node = state
        for part in parts[:-1]:
            if isinstance(node, list):
                node = node[cls._list_index(part, len(node))]
            elif isinstance(node, dict):
                if part not in node:
                    raise KeyError("no such key in patch path: %r" % (part,))
                node = node[part]
            else:
                raise ValueError("patch path crosses a scalar value at %r" % (part,))
        return node, parts[-1]

    @classmethod
    def _apply_one(cls, state, patch):
        """Apply one RFC 6902 patch to the state in place. A patch
        with no "op" is a replace."""
        op = patch.get("op", "replace")
        if op not in ("add", "replace", "remove"):
            raise ValueError("unsupported patch op %r — only add, replace and remove" % (op,))
        parts = cls._split_path(patch["path"])
        parent, last = cls._resolve_parent(state, parts)
        if op == "replace":
            if isinstance(parent, list):
                parent[cls._list_index(last, len(parent))] = patch["value"]
            elif isinstance(parent, dict):
                # A replace on a dict key sets it whether or not it
                # already exists: the PHC checks stage /price against
                # an empty store, so a strict replace that required
                # the key would fail every first commit. A replace on
                # a list index still requires the index to exist.
                parent[last] = patch["value"]
            else:
                raise ValueError("cannot replace a field of a scalar value")
        elif op == "add":
            if isinstance(parent, list):
                if last == "-":
                    parent.append(patch["value"])
                else:
                    parent.insert(cls._list_index(last, len(parent), allow_end=True),
                                  patch["value"])
            elif isinstance(parent, dict):
                parent[last] = patch["value"]
            else:
                raise ValueError("cannot add a field to a scalar value")
        else:  # remove
            if isinstance(parent, list):
                del parent[cls._list_index(last, len(parent))]
            elif isinstance(parent, dict):
                if last not in parent:
                    raise KeyError("cannot remove missing key: %r" % (last,))
                del parent[last]
            else:
                raise ValueError("cannot remove a field of a scalar value")

    @classmethod
    def _order_removals(cls, patches):
        """Return the patches with remove operations reordered so
        removals from the same parent array run in descending index
        order. The positions of the remove patches stay where they
        were — only which remove runs at each remove position changes
        — so every other patch keeps its place in the order, and
        removing one item never shifts the index of the next."""
        removals = [p for p in patches if p.get("op", "replace") == "remove"]
        if len(removals) < 2:
            return list(patches)

        def sort_key(patch):
            parts = cls._split_path(patch["path"])
            try:
                idx = int(parts[-1])
            except ValueError:
                idx = None
            return (tuple(parts[:-1]), -idx if idx is not None else 0)

        ordered = sorted(removals, key=sort_key)
        it = iter(ordered)
        return [next(it) if p.get("op", "replace") == "remove" else p
                for p in patches]

    @classmethod
    def _apply(cls, state, patches):
        """Apply RFC 6902 patches to a copy of the state, one at a
        time, in order, with multi-item removals from one array sorted
        into descending index order first. Paths walk dict keys and
        list indices, for example /products/0/price; add to
        /products/- appends to the list. Raises ValueError or KeyError
        on a bad op or a path that does not exist, and leaves the
        caller's state untouched because the work happens on a copy."""
        new = json.loads(json.dumps(state))
        for patch in cls._order_removals(patches):
            cls._apply_one(new, patch)
        return new

    # -- rollback ------------------------------------------------------

    def rollback(self, target_version):
        """Restore the live state from the snapshot of target_version.

        A deterministic command, not a patch: the live state returns
        to the snapshot's state, the snapshot stays on disk, and the
        high-water mark is untouched, so the next commit still takes
        the next version past the highest version ever created. The
        rollback is recorded in the changelog with the target version
        and the time. Returns the target version. Raises ValueError
        when no snapshot exists for the target, and refuses while a
        commit is pending, so a rollback can never swallow an approved
        commit mid-flight."""
        with self._lock:
            if os.path.exists(self._pending_path()):
                raise RuntimeError(
                    "cannot roll back while a commit is pending — "
                    "recover the pending commit first")
            snapshot_path = self._snapshot_path(target_version)
            if not os.path.exists(snapshot_path):
                raise ValueError("no snapshot for version %s" % (target_version,))
            live = _read_json(self._live_path())
            snapshot = _read_json(snapshot_path)
            _write_durable(self._live_path(), json.dumps({
                "version": target_version,
                "state": snapshot["state"],
                "high_water": live["high_water"],
            }))
            with open(self._changelog_path(), "a", encoding="utf-8") as f:
                f.write(json.dumps({
                    "event": "rollback",
                    "version": target_version,
                    "from": live["version"],
                    "time": datetime.now(timezone.utc).isoformat(),
                }) + "\n")
                f.flush()
                os.fsync(f.fileno())
            return target_version

    # -- recovery ------------------------------------------------------

    def recover(self):
        """Roll forward after a crash. Returns "recovered" when a
        durable pending record was finished, "nothing" when there was
        no pending record. Never discards a durable pending record.
        Raises NeedsHuman when the live version matches neither the
        base nor the new version."""
        with self._lock:
            if not os.path.exists(self._pending_path()):
                return "nothing"
            pending = _read_json(self._pending_path())
            self._finish_commit(pending)
            return "recovered"
