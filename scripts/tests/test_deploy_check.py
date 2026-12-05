"""Regression tests for scripts/deploy-check.py.

Each test builds its inputs in a temp dir and runs the script. Run from
the repo root:

    python3 -m unittest discover -s scripts/tests -v

The suite proves what the checker catches and what it deliberately does
not judge — a checker that cannot tell a complete release record from an
empty one cannot be trusted as a CI gate.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "deploy-check.py")
SCRIPT = os.path.normpath(SCRIPT)


def good_record():
    """A complete release record, the same shape as the skill's example."""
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
                   "owner": "Raouf", "expires": "2027-01-31",
                   "kill_switch": True}],
        "freeze": {"in_freeze": False, "exception": None},
    }


def run_deploy(files, args=None):
    """Create a dir from {relative path: content}, run the script,
    return (returncode, stdout, stderr)."""
    with tempfile.TemporaryDirectory() as root:
        for rel, content in files.items():
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write(content)
        cmd = [sys.executable, SCRIPT, root] + (args or [])
        proc = subprocess.run(cmd, capture_output=True, text=True)
        return proc.returncode, proc.stdout, proc.stderr


def run_deploy_record(record, args=None):
    return run_deploy({"release.json": json.dumps(record)}, args=args)


def findings_of(out):
    return json.loads(out)["findings"]


def docstring_example():
    """The release record printed in the script's docstring, found by
    brace matching from its opening brace so the test runs the
    documented example rather than a copy of it."""
    with open(SCRIPT, encoding="utf-8") as f:
        source = f.read()
    start = source.index('{"version": "1.4.2",')
    depth = 0
    for i in range(start, len(source)):
        if source[i] == "{":
            depth += 1
        elif source[i] == "}":
            depth -= 1
            if depth == 0:
                return json.loads(source[start:i + 1])
    raise ValueError("docstring example is not balanced JSON")


class TestDeployCheck(unittest.TestCase):
    def test_good_record_passes(self):
        rc, out, _ = run_deploy_record(good_record())
        self.assertEqual(rc, 0, out)
        self.assertIn("0 failed", out)
        self.assertIn("Checked 21 required fields", out)

    def test_good_record_json_output_has_shared_format(self):
        rc, out, _ = run_deploy_record(good_record(), args=["--json"])
        self.assertEqual(rc, 0, out)
        data = json.loads(out)
        self.assertEqual(data["failed"], 0)
        self.assertEqual(data["summary"]["n_sections"], 6)
        for f in data["findings"]:
            self.assertEqual(
                set(f.keys()),
                {"id", "severity", "file", "line", "message", "evidence", "remediation"},
            )

    def test_empty_record_fails(self):
        rc, out, _ = run_deploy({"release.json": ""})
        self.assertEqual(rc, 1, out)
        self.assertIn("DEP-01", out)
        self.assertIn("record is empty", out)

    def test_invalid_json_fails(self):
        rc, out, _ = run_deploy({"release.json": "{not json"})
        self.assertEqual(rc, 1, out)
        self.assertIn("DEP-01", out)

    def test_missing_version_fails(self):
        record = good_record()
        del record["version"]
        rc, out, _ = run_deploy_record(record)
        self.assertEqual(rc, 1, out)
        self.assertIn("DEP-01", out)

    def test_missing_section_fails(self):
        for section in ("rollback_plan", "canary", "migration", "flags", "freeze"):
            with self.subTest(section=section):
                record = good_record()
                del record[section]
                rc, out, _ = run_deploy_record(record)
                self.assertEqual(rc, 1, out)
                self.assertIn("DEP-01", out)

    def test_missing_rollback_mechanism_fails(self):
        record = good_record()
        record["rollback_plan"] = {"target_revision": "42"}
        rc, out, _ = run_deploy_record(record)
        self.assertEqual(rc, 1, out)
        self.assertIn("DEP-02", out)

    def test_missing_rollback_target_fails(self):
        record = good_record()
        record["rollback_plan"] = {"mechanism": "kubectl rollout undo"}
        rc, out, _ = run_deploy_record(record)
        self.assertEqual(rc, 1, out)
        self.assertIn("DEP-02", out)

    def test_missing_canary_threshold_fails(self):
        record = good_record()
        del record["canary"]["rollback_error_rate"]
        rc, out, _ = run_deploy_record(record)
        self.assertEqual(rc, 1, out)
        self.assertIn("DEP-03", out)

    def test_thresholds_registered_after_deploy_start_fails(self):
        record = good_record()
        record["canary"]["thresholds_registered_at"] = "2026-12-04T10:06:00Z"
        rc, out, _ = run_deploy_record(record)
        self.assertEqual(rc, 1, out)
        self.assertIn("DEP-03", out)
        self.assertIn("after the deploy started", out)

    def test_thresholds_registered_before_deploy_start_pass(self):
        record = good_record()
        record["canary"]["thresholds_registered_at"] = "2026-12-04T09:00:00Z"
        rc, out, _ = run_deploy_record(record)
        self.assertEqual(rc, 0, out)

    def test_destructive_migration_same_release_fails(self):
        record = good_record()
        record["migration"] = {"has_migration": True, "destructive": True,
                               "backward_compatible": False,
                               "same_release_as_dependent_code": True,
                               "old_code_retired": False}
        rc, out, _ = run_deploy_record(record)
        self.assertEqual(rc, 1, out)
        self.assertIn("DEP-04", out)

    def test_destructive_migration_with_old_code_running_fails(self):
        record = good_record()
        record["migration"] = {"has_migration": True, "destructive": True,
                               "backward_compatible": False,
                               "same_release_as_dependent_code": False,
                               "old_code_retired": False}
        rc, out, _ = run_deploy_record(record)
        self.assertEqual(rc, 1, out)
        self.assertIn("DEP-04", out)

    def test_contract_step_after_old_code_retired_passes(self):
        record = good_record()
        record["migration"] = {"has_migration": True, "destructive": True,
                               "backward_compatible": False,
                               "same_release_as_dependent_code": False,
                               "old_code_retired": True}
        rc, out, _ = run_deploy_record(record)
        self.assertEqual(rc, 0, out)

    def test_no_migration_passes(self):
        record = good_record()
        record["migration"] = {"has_migration": False}
        rc, out, _ = run_deploy_record(record)
        self.assertEqual(rc, 0, out)

    def test_missing_migration_attestation_fails(self):
        record = good_record()
        record["migration"] = {"destructive": False}
        rc, out, _ = run_deploy_record(record)
        self.assertEqual(rc, 1, out)
        self.assertIn("DEP-04", out)

    def test_flag_without_owner_fails(self):
        record = good_record()
        record["flags"] = [{"key": "new-checkout", "type": "temporary",
                            "expires": "2027-01-31"}]
        rc, out, _ = run_deploy_record(record)
        self.assertEqual(rc, 1, out)
        self.assertIn("DEP-05", out)

    def test_temporary_flag_without_expiry_fails(self):
        record = good_record()
        record["flags"] = [{"key": "new-checkout", "type": "temporary",
                            "owner": "Raouf"}]
        rc, out, _ = run_deploy_record(record)
        self.assertEqual(rc, 1, out)
        self.assertIn("DEP-05", out)

    def test_permanent_flag_without_expiry_passes(self):
        record = good_record()
        record["flags"] = [{"key": "kill-switch", "type": "permanent",
                            "owner": "Raouf"}]
        rc, out, _ = run_deploy_record(record)
        self.assertEqual(rc, 0, out)

    def test_empty_flag_inventory_passes(self):
        record = good_record()
        record["flags"] = []
        rc, out, _ = run_deploy_record(record)
        self.assertEqual(rc, 0, out)

    def test_flag_without_type_warns_but_passes(self):
        record = good_record()
        record["flags"] = [{"key": "new-checkout", "owner": "Raouf",
                            "expires": "2027-01-31"}]
        rc, out, _ = run_deploy_record(record)
        self.assertEqual(rc, 0, out)
        self.assertIn("DEP-05", out)
        self.assertIn("1 warnings", out)

    def test_flag_without_type_fails_with_strict(self):
        record = good_record()
        record["flags"] = [{"key": "new-checkout", "owner": "Raouf",
                            "expires": "2027-01-31"}]
        rc, out, _ = run_deploy_record(record, args=["--strict"])
        self.assertEqual(rc, 1, out)

    def test_deploy_in_freeze_without_exception_fails(self):
        record = good_record()
        record["freeze"] = {"in_freeze": True, "exception": None}
        rc, out, _ = run_deploy_record(record)
        self.assertEqual(rc, 1, out)
        self.assertIn("DEP-06", out)

    def test_deploy_in_freeze_with_exception_passes(self):
        record = good_record()
        record["freeze"] = {"in_freeze": True,
                            "exception": {"reason": "security fix",
                                          "approver": "Raouf"}}
        rc, out, _ = run_deploy_record(record)
        self.assertEqual(rc, 0, out)

    def test_self_test_passes(self):
        proc = subprocess.run(
            [sys.executable, SCRIPT, "--self-test"],
            capture_output=True, text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertIn("DEP-S1", proc.stdout)
        self.assertIn("DEP-S2", proc.stdout)

    def test_docstring_example_passes_strict(self):
        # The release record printed in the script's own docstring,
        # extracted by brace matching so the test runs the documented
        # example rather than a copy of it: the example once ended
        # its canary steps at 50, which DEP-03 warns about and
        # --strict fails.
        record = docstring_example()
        self.assertEqual(record["canary"]["steps"][-1], 100)
        rc, out, _ = run_deploy_record(record, args=["--strict"])
        self.assertEqual(rc, 0, out)
        self.assertIn("0 failed, 0 warnings", out)

    def test_unreadable_waiver_file_exits_2(self):
        record = good_record()
        rc, out, err = run_deploy_record(record, args=["--waivers", "no-such-waivers.json"])
        self.assertEqual(rc, 2)
        self.assertIn("cannot read waivers file", err)

    def test_waiver_file_applies_when_path_is_right(self):
        with tempfile.TemporaryDirectory() as root:
            record = good_record()
            record["flags"] = [{"key": "new-checkout", "type": "temporary",
                                "owner": "Raouf"}]
            with open(os.path.join(root, "release.json"), "w") as f:
                json.dump(record, f)
            waivers = {"waivers": [{"id": "DEP-05", "file": "release.json",
                                    "reason": "expiry to be set after launch",
                                    "owner": "Raouf", "expires": "2027-06-30"}]}
            with open(os.path.join(root, "waivers.json"), "w") as f:
                json.dump(waivers, f)
            proc = subprocess.run(
                [sys.executable, SCRIPT, os.path.join(root, "release.json"),
                 "--waivers", os.path.join(root, "waivers.json")],
                capture_output=True, text=True,
            )
            self.assertEqual(proc.returncode, 0, proc.stdout)
            self.assertIn("WAIVED", proc.stdout)
            self.assertIn("1 waived", proc.stdout)


if __name__ == "__main__":
    unittest.main()
