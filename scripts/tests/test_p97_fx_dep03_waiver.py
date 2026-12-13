"""deploy-check.py: a DEP-03 waiver hides only the finding it names.

A waiver written for the "no step below 100 percent" warning also hid the
DEP-03 failure "canary thresholds were registered after the deploy
started", so --strict exited 0. A waiver that matches more than one finding
of its id in the file must now name the finding with "finding" (text that
appears in the finding's message); otherwise it waives nothing.
"""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "deploy-check.py"


def record(registered="2026-12-13T07:00:00Z"):
    return {
        "version": "0.1.0",
        "rollback_plan": {"mechanism": "restart the previous release", "target_revision": "0.0.9"},
        "canary": {"steps": [100], "promote_error_rate": 0.001, "rollback_error_rate": 0.01,
                   "min_requests_per_step": 3000,
                   "thresholds_registered_at": registered,
                   "deploy_started_at": "2026-12-13T06:30:00Z"},
        "migration": {"has_migration": False},
        "flags": [],
        "freeze": {"in_freeze": False, "exception": None},
    }


def run(rec, waiver):
    with tempfile.TemporaryDirectory() as d:
        rpath, wpath = Path(d) / "release-record.json", Path(d) / "waivers.json"
        rpath.write_text(json.dumps(rec), encoding="utf-8")
        w = dict({"id": "DEP-03", "file": "release-record.json", "owner": "o",
                  "expires": "2099-01-01", "reason": "no traffic splitter"}, **waiver)
        wpath.write_text(json.dumps({"waivers": [w]}), encoding="utf-8")
        proc = subprocess.run([sys.executable, str(SCRIPT), str(rpath), "--strict", "--waivers", str(wpath)],
                              capture_output=True, text=True, encoding="utf-8")
        return proc.returncode, proc.stdout, proc.stderr


class Dep03WaiverScope(unittest.TestCase):
    def test_unnamed_waiver_does_not_hide_a_second_dep03_failure(self):
        rc, out, err = run(record(), {})
        self.assertEqual(rc, 1, out + err)
        self.assertIn("FAIL  DEP-03  release-record.json  canary thresholds were registered after", out)
        self.assertIn("finding", err)

    def test_named_waiver_hides_only_the_warning(self):
        rc, out, err = run(record(), {"finding": "no step below 100 percent"})
        self.assertEqual(rc, 1, out + err)
        self.assertIn("WAIVED  DEP-03  release-record.json  canary schedule has no step below 100", out)
        self.assertIn("FAIL  DEP-03  release-record.json  canary thresholds were registered after", out)
        self.assertIn("1 failed, 0 warnings, 1 waived.", out)

    def test_named_waiver_passes_when_the_warning_is_the_only_finding(self):
        rc, out, err = run(record("2026-12-13T06:00:00Z"), {"finding": "no step below 100 percent"})
        self.assertEqual(rc, 0, out + err)
        self.assertIn("0 failed, 0 warnings, 1 waived.", out)

    def test_unnamed_waiver_still_covers_a_single_finding(self):
        rc, out, err = run(record("2026-12-13T06:00:00Z"), {})
        self.assertEqual(rc, 0, out + err)
        self.assertIn("1 waived.", out)


if __name__ == "__main__":
    unittest.main()
