#!/usr/bin/env python3
"""Run the four required concurrency and crash tests for the
deterministic-agent-harness atomic commit.

This is the executable half of the deterministic-agent-harness skill.
The skill requires the atomic commit to survive four tests, and the
harness must expose a way to stop at the exact point for each one,
because timing a kill by hand is not reproducible. The reference
implementation in examples/deterministic-agent-harness/atomic_commit.py
exposes crash hooks (crash_after="reservation" or "live") and a claim
barrier for exactly that, and this runner executes the four tests
against it in throwaway directories:

    PHC-01  Sequential double-approval: approve the same staged
            session twice, or approve two sessions built on the same
            base version, one after the other. The first commits; the
            second must fail the claim step. Exactly one accepted
            change, live at the new version, one new snapshot, one
            history entry, no second change, no duplicate snapshot, no
            pending record left behind, and a failed claim that does
            not name the loser as the winner.
    PHC-02  Barrier-synchronised parallel approval: two writers
            paused at the claim step and released together. Exactly
            one acquires the version; the other must fail the claim
            step, and the loser's attempt is recorded as a failed claim
            naming the base version and the winner (not the loser
            itself). The live state shows the winner's change and no
            pending record is left behind.
    PHC-03  Mid-persistence kill roll-forward: stop the commit between
            the live-state change and the snapshot write, restart, and
            verify the roll-forward policy: one accepted change, live
            at the new version with the change in the live state,
            snapshot and history entry present, no pending record left
            behind.
    PHC-04  Crash immediately after the reservation, double restart:
            stop the moment the pending record is durable, while the
            live version is still at the base version, then restart
            twice. The first restart rolls forward and finishes the
            approved commit; the second restart changes nothing. One
            live change (present in the live state after each restart),
            one snapshot, one history entry, no pending record left
            behind.

Usage:
    python3 patch-harness-check.py
    python3 patch-harness-check.py --json
    python3 patch-harness-check.py --path path/to/your/store.py

Pass --path to run the four tests against your own module instead of
the reference implementation: the module must expose AtomicStore with
the same stage, approve, recover, live_version, live_state,
snapshot_versions, changelog and has_pending surface, plus the
VersionClaimError, SimulatedCrash and NeedsHuman exceptions. A module
that lacks one of those four names fails all four checks with "not
run: the module does not expose ...". The module may import other
files of its own folder by name. Without
--path the runner checks the reference in
examples/deterministic-agent-harness/atomic_commit.py.

Exit code 0 means all four tests passed; 1 means at least one failed;
2 means the module to check could not be loaded (no such file, not a
Python module, not UTF-8 text, a syntax error, an error raised while
it was imported, or a call to sys.exit() while it was imported), so
nothing was checked; 3 means this script itself crashed. A check
during which the module under test raises, or calls sys.exit(), is a
failed check, whatever exit code the module asked for. A module that
ends the process with os._exit() cannot be caught: the run then ends
with that module's exit code and no summary line, so a run without
the "N passed, N failed." line (or without the JSON object) is not a
pass. Standard library only.

What this proves: the reference protocol holds when the crash is
injected at an exact point and the restart is a fresh load of the
same directory. What it does not prove: survival of a real power cut
or a real SIGKILL mid-write (the crash hook raises an exception
instead of killing the process), or safety under two processes
writing the same directory at once (the claim lock is in-process).
A production store needs the same protocol against durable storage
with real transactions.
"""

import argparse
import importlib.util
import json
import os
import sys
import tempfile
import threading

# A run from an installed skill must leave the skill folder as it was
# installed. Python would write a __pycache__ folder beside the Python
# files this script loads, so bytecode writing is switched off first.
sys.dont_write_bytecode = True

HERE = os.path.dirname(os.path.abspath(__file__))
REF_PATH = os.path.normpath(os.path.join(
    HERE, "..", "examples", "deterministic-agent-harness", "atomic_commit.py"))


def load_reference(path=REF_PATH):
    """Import the module to check. Raises OSError or ImportError when
    it cannot be loaded; main() turns either into exit code 2. An
    error raised by the module's own top-level code, a syntax error,
    bytes that are not UTF-8 source and a sys.exit() call during the
    import all count as "cannot be loaded": the four checks never ran,
    so the run must not end with exit code 0."""
    if not os.path.isfile(path):
        raise FileNotFoundError("no such module: %s" % path)
    spec = importlib.util.spec_from_file_location("atomic_commit_ref", path)
    if spec is None or spec.loader is None:
        raise OSError("not a Python module: %s" % path)
    mod = importlib.util.module_from_spec(spec)
    # A store split over files in one folder imports its siblings by
    # name, as it does when run as a script. The folder goes last on the
    # import path, so a sibling can never stand in for a standard module.
    folder = os.path.dirname(os.path.abspath(path))
    if folder not in sys.path:
        sys.path.append(folder)
    try:
        spec.loader.exec_module(mod)
    except SystemExit as err:
        raise ImportError("%s called sys.exit(%s) while it was imported (SystemExit), "
                          "so nothing was checked" % (path, _one_line(err.code)))
    except (SyntaxError, ValueError) as err:
        # ValueError covers "source code string cannot contain null
        # bytes"; SyntaxError covers bytes that are not UTF-8 source.
        raise ImportError("%s is not Python source this interpreter can read as UTF-8 text: %s: %s"
                          % (path, type(err).__name__, _one_line(err)))
    except Exception as err:  # noqa: BLE001 - the module's own top-level code failed
        raise ImportError("%s raised %s while it was imported: %s"
                          % (path, type(err).__name__, _one_line(err)))
    return mod


def _one_line(value, limit=200):
    """Text of an error on one ASCII-safe line."""
    text = " ".join(str(value).split())
    if len(text) > limit:
        text = text[:limit] + "..."
    return text.encode("ascii", "backslashreplace").decode("ascii")


# The surface a module must expose to be checked (see the docstring).
REQUIRED_NAMES = ("AtomicStore", "VersionClaimError", "SimulatedCrash", "NeedsHuman")

CHECKS = {
    "PHC-01": "sequential double-approval fails the claim step",
    "PHC-02": "barrier-synchronised parallel approval admits exactly one writer",
    "PHC-03": "mid-persistence kill rolls forward on restart",
    "PHC-04": "crash after reservation finishes on first restart, second restart is a no-op",
}


def _commit_entries(store):
    return [e for e in store.changelog() if e.get("event") == "commit"]


def _failed_claims(store):
    return [e for e in store.changelog() if e.get("event") == "failed_claim"]


def check_sequential_double_approval(ref):
    """PHC-01: approve two sessions built on the same base version,
    one after the other. The first commits; the second must fail."""
    with tempfile.TemporaryDirectory() as root:
        store = ref.AtomicStore(root)
        first = store.stage([{"path": "/price", "value": 58.5}], 1, "writer-a", "first change")
        second = store.stage([{"path": "/price", "value": 52.2}], 1, "writer-b", "second change")
        store.approve(first)
        try:
            store.approve(second)
        except ref.VersionClaimError as err:
            if err.base != 1:
                return False, "second approval failed but named base %s, not 1" % err.base
        else:
            return False, "second approval committed instead of failing the claim step"
        if store.live_version() != 2:
            return False, "live version is %d, expected 2" % store.live_version()
        if store.live_state().get("price") != 58.5:
            return False, "live state shows the second change, not the first"
        if store.snapshot_versions() != [1, 2]:
            return False, "snapshots are %s, expected [1, 2]" % store.snapshot_versions()
        if len(_commit_entries(store)) != 1:
            return False, "%d commit entries, expected 1" % len(_commit_entries(store))
        if len(_failed_claims(store)) != 1:
            return False, "%d failed claims recorded, expected 1" % len(_failed_claims(store))
        if _failed_claims(store)[0].get("winner") in (second, "writer-b"):
            return False, "the failed claim names the loser as the winner"
        if store.has_pending():
            return False, "a pending record is left behind after a commit that finished"
        return True, "one accepted change, live v2, one snapshot, one history entry, loser recorded"


def check_barrier_parallel_approval(ref):
    """PHC-02: two writers paused at the claim step, released
    together. Exactly one wins; the loser fails the claim step and
    is recorded as a failed claim naming the base and the winner."""
    with tempfile.TemporaryDirectory() as root:
        store = ref.AtomicStore(root)
        first = store.stage([{"path": "/price", "value": 58.5}], 1, "writer-a", "first change")
        second = store.stage([{"path": "/price", "value": 52.2}], 1, "writer-b", "second change")
        barrier = threading.Barrier(2)
        results = {}

        claim_error = ref.VersionClaimError

        def run(session, key):
            # Nothing may escape a writer thread: an escaped error would
            # print a traceback and leave no result for this writer.
            try:
                results[key] = ("committed", store.approve(session, claim_barrier=barrier))
            except claim_error as err:
                results[key] = ("failed_claim", getattr(err, "base", None), getattr(err, "winner", None))
            except BaseException as err:  # noqa: BLE001 - record any other failure, sys.exit() included
                results[key] = ("error", type(err).__name__, str(err))

        threads = [threading.Thread(target=run, args=(first, "a")),
                   threading.Thread(target=run, args=(second, "b"))]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=60)
        if any(t.is_alive() for t in threads):
            return False, "a writer thread did not finish"
        committed = [k for k, v in results.items() if v[0] == "committed"]
        failed = [k for k, v in results.items() if v[0] == "failed_claim"]
        if len(committed) != 1 or len(failed) != 1:
            return False, "results were %s, expected exactly one commit and one failed claim" % results
        if results[failed[0]][1] != 1:
            return False, ("the loser's claim error named base %s, not 1 (the error must carry "
                           "the base version in its base attribute)" % (results[failed[0]][1],))
        if store.live_version() != 2:
            return False, "live version is %d, expected 2" % store.live_version()
        if store.snapshot_versions() != [1, 2]:
            return False, "snapshots are %s, expected [1, 2]" % store.snapshot_versions()
        if len(_commit_entries(store)) != 1:
            return False, "%d commit entries, expected 1" % len(_commit_entries(store))
        claims = _failed_claims(store)
        if len(claims) != 1 or claims[0].get("base") != 1 or not claims[0].get("winner"):
            return False, "failed claim record is %s, expected base 1 with a named winner" % claims
        loser_session, loser_owner = (first, "writer-a") if failed[0] == "a" else (second, "writer-b")
        if claims[0].get("winner") in (loser_session, loser_owner):
            return False, "the failed claim names the loser as the winner"
        expected_price = 58.5 if committed[0] == "a" else 52.2
        if store.live_state().get("price") != expected_price:
            return False, "live state does not show the winner's change"
        if store.has_pending():
            return False, "a pending record is left behind after a commit that finished"
        return True, "one winner (%s), loser failed the claim step and was recorded" % committed[0]


def check_mid_persistence_kill(ref):
    """PHC-03: stop the commit between the live-state change and the
    snapshot write, restart, verify the roll-forward."""
    with tempfile.TemporaryDirectory() as root:
        store = ref.AtomicStore(root)
        session = store.stage([{"path": "/price", "value": 58.5}], 1, "writer-a", "change")
        try:
            store.approve(session, crash_after="live")
        except ref.SimulatedCrash:
            pass
        else:
            return False, "the crash hook did not fire between live change and snapshot"
        if store.live_version() != 2:
            return False, "live version is %d after the kill, expected 2" % store.live_version()
        if store.snapshot_versions() != [1]:
            return False, "snapshot v2 already exists before restart: %s" % store.snapshot_versions()
        if not store.has_pending():
            return False, "no pending record survived the kill"
        # Restart: a fresh load of the same directory.
        restarted = ref.AtomicStore(root)
        outcome = restarted.recover()
        if outcome != "recovered":
            return False, "restart reported %s, expected recovered" % outcome
        if restarted.live_version() != 2:
            return False, "live version is %d after recovery, expected 2" % restarted.live_version()
        if restarted.live_state().get("price") != 58.5:
            return False, "live state after recovery does not show the change that was being committed"
        if restarted.snapshot_versions() != [1, 2]:
            return False, "snapshots are %s after recovery, expected [1, 2]" % restarted.snapshot_versions()
        if len(_commit_entries(restarted)) != 1:
            return False, "%d commit entries after recovery, expected 1" % len(_commit_entries(restarted))
        if restarted.has_pending():
            return False, "pending record left behind after recovery"
        return True, "restart rolled forward: one change, live v2, snapshot and history present"


def check_post_reservation_double_restart(ref):
    """PHC-04: crash the moment the pending record is durable, live
    still at the base version, then restart twice."""
    with tempfile.TemporaryDirectory() as root:
        store = ref.AtomicStore(root)
        session = store.stage([{"path": "/price", "value": 58.5}], 1, "writer-a", "change")
        try:
            store.approve(session, crash_after="reservation")
        except ref.SimulatedCrash:
            pass
        else:
            return False, "the crash hook did not fire right after the reservation"
        if store.live_version() != 1:
            return False, "live version is %d after the crash, expected 1 (still at base)" % store.live_version()
        if not store.has_pending():
            return False, "no pending record survived the crash"
        first = ref.AtomicStore(root)
        if first.recover() != "recovered":
            return False, "first restart did not recover the pending commit"
        if first.live_version() != 2:
            return False, "live version is %d after first restart, expected 2" % first.live_version()
        if first.live_state().get("price") != 58.5:
            return False, "live state after first restart does not show the change that was being committed"
        if first.snapshot_versions() != [1, 2]:
            return False, "snapshots are %s after first restart, expected [1, 2]" % first.snapshot_versions()
        if len(_commit_entries(first)) != 1:
            return False, "%d commit entries after first restart, expected 1" % len(_commit_entries(first))
        if first.has_pending():
            return False, "pending record left behind after first restart"
        before = (first.live_version(), first.snapshot_versions(), len(_commit_entries(first)))
        second = ref.AtomicStore(root)
        if second.recover() != "nothing":
            return False, "second restart reported work to do, expected nothing"
        after = (second.live_version(), second.snapshot_versions(), len(_commit_entries(second)))
        if second.live_state().get("price") != 58.5:
            return False, "second restart changed the live state"
        if before != after:
            return False, "second restart changed the store: %s became %s" % (before, after)
        return True, "first restart finished the commit, second restart changed nothing"


def run_all(ref_path=REF_PATH):
    ref = load_reference(ref_path)
    checks = [
        ("PHC-01", check_sequential_double_approval),
        ("PHC-02", check_barrier_parallel_approval),
        ("PHC-03", check_mid_persistence_kill),
        ("PHC-04", check_post_reservation_double_restart),
    ]
    findings = []
    missing = [name for name in REQUIRED_NAMES if not hasattr(ref, name)]
    for cid, fn in checks:
        if missing:
            # Without the documented surface no check can run as written.
            findings.append({"id": cid, "passed": False, "check": CHECKS[cid],
                             "message": "not run: the module does not expose %s" % ", ".join(missing)})
            continue
        try:
            passed, message = fn(ref)
        except Exception as err:  # noqa: BLE001 - a crashing check is a failed check
            passed, message = False, "%s: %s" % (type(err).__name__, err)
        except SystemExit as err:
            # The module under test asked the process to exit. Whatever
            # code it asked for, the check did not finish: a failed check.
            passed, message = False, ("SystemExit: the module under test called sys.exit(%s) "
                                      "during this check" % _one_line(err.code))
        findings.append({"id": cid, "passed": passed,
                         "check": CHECKS[cid], "message": message})
    return findings


def main(argv=None):
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(encoding="utf-8", errors="backslashreplace")
            except (OSError, ValueError):
                pass
    parser = argparse.ArgumentParser(
        description="Run the four required concurrency and crash tests for the deterministic-agent-harness atomic commit.")
    parser.add_argument("--json", action="store_true", help="print findings as JSON instead of text")
    parser.add_argument("--path", default=REF_PATH,
                        help="module to check instead of the reference implementation "
                             "(default: %(default)s)")
    args = parser.parse_args(argv)

    try:
        findings = run_all(args.path)
    except (OSError, ImportError) as err:
        print("cannot load module to check: %s" % err, file=sys.stderr)
        return 2
    failed = sum(1 for f in findings if not f["passed"])
    if args.json:
        print(json.dumps({"reference": os.path.abspath(args.path),
                          "failed": failed, "findings": findings}, indent=2))
        return 1 if failed else 0
    print("checking %s" % os.path.abspath(args.path))
    for f in findings:
        state = "PASS" if f["passed"] else "FAIL"
        print("%s  %s  %s - %s" % (state, f["id"], f["check"], f["message"]))
    print("\n%d passed, %d failed." % (len(findings) - failed, failed))
    if failed:
        print("A failing check means the atomic commit does not hold: do not ship the harness.")
    return 1 if failed else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as _exc:
        sys.stderr.write(f"internal error: {type(_exc).__name__}: {_exc}\n")
        raise SystemExit(3)
