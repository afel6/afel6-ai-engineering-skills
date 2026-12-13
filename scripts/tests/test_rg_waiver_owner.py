"""Regrade fixes B2 and B3: a waiver needs a reason and an owner.

The waiver templates and safe-deployment/SKILL.md say a real waiver
needs a reason, an owner and an expiry date. db-check.py and
deploy-check.py refuse a waiver whose owner or reason is missing,
not text, blank, or only spaces and invisible characters, the same
way they refuse a waiver with no expiry date: a warning on stderr,
and the waiver waives nothing.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.normpath(os.path.join(HERE, "..", "db-check.py"))
DEPLOY = os.path.normpath(os.path.join(HERE, "..", "deploy-check.py"))

INDEX_SQL = "BEGIN;\nCREATE INDEX idx_o ON orders(status);\nCOMMIT;\n"
DROP_SQL = "BEGIN;\nALTER TABLE orders DROP COLUMN legacy;\nCOMMIT;\n"

GOOD = {"reason": "reviewed with the on-call lead", "owner": "ops-lead"}
BAD = [
    ("no owner", {"reason": "reviewed"}),
    ("no reason", {"owner": "ops-lead"}),
    ("neither", {}),
    ("blank owner", {"reason": "reviewed", "owner": ""}),
    ("spaces owner", {"reason": "reviewed", "owner": "   "}),
    ("invisible owner", {"reason": "reviewed", "owner": "​﻿"}),
    ("invisible reason", {"reason": " ​ ", "owner": "ops-lead"}),
    ("non-text owner", {"reason": "reviewed", "owner": 7}),
    ("null reason", {"reason": None, "owner": "ops-lead"}),
]


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="") as f:
        f.write(text)


def run_db(sql, waiver_extra, strict=False):
    with tempfile.TemporaryDirectory() as root:
        mig = os.path.join(root, "migrations")
        os.makedirs(mig)
        write(os.path.join(mig, "0001.sql"), sql)
        wpath = os.path.join(root, "waivers.json")
        check_id = "DB-02" if "INDEX" in sql else "DB-01"
        waiver = dict({"id": check_id, "file": "0001.sql", "expires": "2999-01-31"}, **waiver_extra)
        write(wpath, json.dumps({"waivers": [waiver]}))
        args = [sys.executable, DB, mig, "--json", "--waivers", wpath] + (["--strict"] if strict else [])
        proc = subprocess.run(args, capture_output=True, text=True)
        return proc, json.loads(proc.stdout)


def good_record():
    return {
        "version": "1.4.2",
        "rollback_plan": {"mechanism": "kubectl rollout undo", "target_revision": "42"},
        "canary": {"steps": [1, 5, 25, 50, 100],
                   "promote_error_rate": 0.002,
                   "rollback_error_rate": 0.005,
                   "min_requests_per_step": 30000,
                   "thresholds_registered_at": "2026-12-04T10:00:00Z",
                   "deploy_started_at": "2026-12-04T10:05:00Z"},
        "migration": {"has_migration": True, "destructive": False,
                      "backward_compatible": True,
                      "same_release_as_dependent_code": False,
                      "old_code_retired": False},
        "flags": [{"key": "new-checkout", "type": "temporary",
                   "owner": "", "expires": "2999-01-31", "kill_switch": True}],
        "freeze": {"in_freeze": False, "exception": None},
    }


def run_deploy(waiver_extra):
    with tempfile.TemporaryDirectory() as root:
        rpath = os.path.join(root, "release.json")
        write(rpath, json.dumps(good_record()))
        wpath = os.path.join(root, "waivers.json")
        waiver = dict({"id": "DEP-05", "file": "release.json", "expires": "2999-01-31"}, **waiver_extra)
        write(wpath, json.dumps({"waivers": [waiver]}))
        return subprocess.run([sys.executable, DEPLOY, rpath, "--waivers", wpath],
                              capture_output=True, text=True)


class DbWaiverOwnerReasonTest(unittest.TestCase):
    def test_complete_waiver_still_waives(self):
        proc, data = run_db(DROP_SQL, GOOD)
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertEqual(data["waived"], 1)

    def test_waiver_without_owner_or_reason_waives_nothing(self):
        for label, extra in BAD:
            with self.subTest(label):
                proc, data = run_db(DROP_SQL, extra)
                self.assertEqual(proc.returncode, 1, label)
                self.assertEqual(data["waived"], 0)
                self.assertIn("warning: skipping waiver without", proc.stderr)
                self.assertIn("owner", proc.stderr)

    def test_strict_warning_waiver_without_owner_is_refused(self):
        proc, data = run_db(INDEX_SQL, {"reason": "reviewed"}, strict=True)
        self.assertEqual(proc.returncode, 1, proc.stdout)
        self.assertEqual(data["waived"], 0)


class DeployWaiverOwnerReasonTest(unittest.TestCase):
    def test_complete_waiver_still_waives(self):
        proc = run_deploy(GOOD)
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertIn("WAIVED", proc.stdout)

    def test_waiver_without_owner_or_reason_waives_nothing(self):
        for label, extra in BAD:
            with self.subTest(label):
                proc = run_deploy(extra)
                self.assertEqual(proc.returncode, 1, label)
                self.assertNotIn("WAIVED", proc.stdout)
                self.assertIn("warning: skipping waiver without", proc.stderr)
                self.assertIn("owner", proc.stderr)


if __name__ == "__main__":
    unittest.main()
