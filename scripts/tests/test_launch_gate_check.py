"""Regression tests for scripts/launch-gate-check.py.

Each test builds a launch-gate.json record in a temp dir, runs the
validator, and checks the findings. Run from the repo root:

    python3 -m unittest discover -s scripts/tests -v

The suite proves what the validator accepts and what it blocks — a
launch gate that cannot show its own false positives and false
negatives cannot be trusted to block a launch.
"""

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "launch-gate-check.py")
SCRIPT = os.path.normpath(SCRIPT)

spec = importlib.util.spec_from_file_location("launch_gate_check", SCRIPT)
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


MANDATORY_CHECKLIST_IDS = (
    "login-rate-limit",
    "dependency-audit",
    "least-access",
    "encryption-at-rest",
    "backup-restore-test",
    "security-headers",
)
REMOVED_IDS = ("proof-of-authorship", "dated-records", "monitor-clones")


def full_gate(**overrides):
    """A valid gate for a product with every surface, plus overrides."""
    record = {
        "product": "Example App",
        "version": "1.0.0",
        "date": "2026-12-05",
        "surfaces": {
            "public_signup": True,
            "user_sessions": True,
            "redirects": True,
            "uploads": True,
            "storage_buckets": True,
            "payments": True,
            "custom_domain": True,
            "passwords": True,
        },
        "items": [
            {"id": item_id, "status": "passed"}
            for item_id in gate.ITEMS
        ],
        "two_tenant_test": {
            "steps": [
                {"id": step_id, "expected": expected, "observed": expected, "passed": True}
                for step_id, expected in gate.TWO_TENANT_STEPS
            ],
        },
        "launch_night": {
            "build_frozen": True,
            "rollback_ready": True,
            "privacy_policy_live": True,
            "session_test_passed": True,
            "payment_test_passed": True,
            "refusal_tests_passed": True,
        },
    }
    record.update(overrides)
    return record


def minimal_gate():
    """A valid gate for a product with no conditional surface at all:
    every conditional item is inapplicable with a reason, and only the
    mandatory items pass."""
    record = full_gate()
    record["surfaces"] = {key: False for key in gate.SURFACES}
    record["items"] = [
        {"id": item_id, "status": "passed"} if surface is None else
        {"id": item_id, "status": "inapplicable",
         "reason": f"the product has no {surface}"}
        for item_id, surface in gate.ITEMS.items()
    ]
    del record["two_tenant_test"]
    record["launch_night"] = {
        "build_frozen": True,
        "rollback_ready": True,
        "privacy_policy_live": True,
    }
    return record


def run_gate(record, args=None, raw=None):
    """Write a record (or raw text) to a temp file, run the validator,
    return (code, out)."""
    with tempfile.TemporaryDirectory() as root:
        path = os.path.join(root, "launch-gate.json")
        with open(path, "w") as f:
            f.write(raw if raw is not None else json.dumps(record))
        cmd = [sys.executable, SCRIPT, path] + (args or [])
        proc = subprocess.run(cmd, capture_output=True, text=True)
        return proc.returncode, proc.stdout + proc.stderr


def finding_ids(out):
    """Return the set of check IDs present as FAIL/WARN findings in text output."""
    found = set()
    for line in out.splitlines():
        if not line.startswith(("FAIL", "WARN")):
            continue
        for cid in gate.CHECKS:
            if f"  {cid}  " in line:
                found.add(cid)
    return found


class TestValidGates(unittest.TestCase):
    def test_full_gate_passes(self):
        code, out = run_gate(full_gate())
        self.assertEqual(code, 0, out)
        self.assertEqual(finding_ids(out), set())

    def test_minimal_gate_passes(self):
        # No surface at all: every conditional item inapplicable with a
        # reason, no two-tenant test, no surface launch-night fields.
        code, out = run_gate(minimal_gate())
        self.assertEqual(code, 0, out)
        self.assertEqual(finding_ids(out), set())

    def test_waiver_with_all_fields_passes(self):
        record = full_gate()
        record["items"] = [
            {"id": "payment-fraud-checks", "status": "waived",
             "waiver": {"reason": "provider checks start next week",
                        "risk": "one week of transactions without provider checks",
                        "approver": "Raouf",
                        "expires": "2999-01-31"}}
            if item["id"] == "payment-fraud-checks" else item
            for item in record["items"]
        ]
        code, out = run_gate(record)
        self.assertEqual(code, 0, out)
        self.assertEqual(finding_ids(out), set())

    def test_json_output_parses(self):
        code, out = run_gate(full_gate(), args=["--json"])
        data = json.loads(out)
        self.assertEqual(data["failed"], 0)
        self.assertEqual(data["warnings"], 0)
        self.assertEqual(data["findings"], [])
        self.assertEqual(code, 0)


class TestWaivers(unittest.TestCase):
    def test_expired_waiver_fails(self):
        record = full_gate()
        record["items"] = [
            {"id": "captcha-signup", "status": "waived",
             "waiver": {"reason": "signup is invite-only this week",
                        "risk": "bots could flood signup",
                        "approver": "Raouf",
                        "expires": "2020-01-31"}}
            if item["id"] == "captcha-signup" else item
            for item in record["items"]
        ]
        code, out = run_gate(record)
        self.assertEqual(code, 1, out)
        self.assertIn("LGC-05", finding_ids(out))
        self.assertIn("items[3].waiver.expires", out)

    def test_waiver_missing_approver_fails(self):
        record = full_gate()
        record["items"] = [
            {"id": "captcha-signup", "status": "waived",
             "waiver": {"reason": "signup is invite-only this week",
                        "risk": "bots could flood signup",
                        "expires": "2999-01-31"}}
            if item["id"] == "captcha-signup" else item
            for item in record["items"]
        ]
        code, out = run_gate(record)
        self.assertEqual(code, 1, out)
        self.assertIn("LGC-05", finding_ids(out))
        self.assertIn("items[3].waiver.approver", out)

    def test_waiver_without_expiry_fails(self):
        record = full_gate()
        record["items"] = [
            {"id": "captcha-signup", "status": "waived",
             "waiver": {"reason": "signup is invite-only this week",
                        "risk": "bots could flood signup",
                        "approver": "Raouf"}}
            if item["id"] == "captcha-signup" else item
            for item in record["items"]
        ]
        code, out = run_gate(record)
        self.assertEqual(code, 1, out)
        self.assertIn("LGC-05", finding_ids(out))


class TestSurfaces(unittest.TestCase):
    def test_absent_surface_waived_as_a_risk_fails(self):
        # Skipping a surface is not waiving it: no payments means the
        # payment item is inapplicable, not a waived risk.
        record = full_gate()
        record["surfaces"]["payments"] = False
        record["items"] = [
            {"id": "payment-fraud-checks", "status": "waived",
             "waiver": {"reason": "no payments yet",
                        "risk": "none",
                        "approver": "Raouf",
                        "expires": "2999-01-31"}}
            if item["id"] == "payment-fraud-checks" else item
            for item in record["items"]
        ]
        code, out = run_gate(record)
        self.assertEqual(code, 1, out)
        self.assertIn("LGC-04", finding_ids(out))

    def test_absent_surface_marked_passed_fails(self):
        record = full_gate()
        record["surfaces"]["payments"] = False
        code, out = run_gate(record)
        self.assertEqual(code, 1, out)
        self.assertIn("LGC-04", finding_ids(out))

    def test_present_surface_marked_inapplicable_fails(self):
        record = full_gate()
        record["items"] = [
            {"id": "payment-fraud-checks", "status": "inapplicable",
             "reason": "we do not take payments"}
            if item["id"] == "payment-fraud-checks" else item
            for item in record["items"]
        ]
        code, out = run_gate(record)
        self.assertEqual(code, 1, out)
        self.assertIn("LGC-04", finding_ids(out))

    def test_mandatory_item_marked_inapplicable_fails(self):
        record = full_gate()
        record["items"] = [
            {"id": "privacy-policy", "status": "inapplicable",
             "reason": "no users yet"}
            if item["id"] == "privacy-policy" else item
            for item in record["items"]
        ]
        code, out = run_gate(record)
        self.assertEqual(code, 1, out)
        self.assertIn("LGC-04", finding_ids(out))

    def test_inapplicable_without_reason_fails(self):
        record = minimal_gate()
        record["items"] = [
            {"id": item["id"], "status": item["status"]}
            if item["id"] == "payment-fraud-checks" else item
            for item in record["items"]
        ]
        code, out = run_gate(record)
        self.assertEqual(code, 1, out)
        self.assertIn("LGC-06", finding_ids(out))

    def test_missing_surface_key_fails(self):
        record = full_gate()
        del record["surfaces"]["payments"]
        code, out = run_gate(record)
        self.assertEqual(code, 1, out)
        self.assertIn("LGC-02", finding_ids(out))
        self.assertIn("surfaces.payments", out)


class TestCatalogue(unittest.TestCase):
    def test_missing_item_fails(self):
        record = full_gate()
        record["items"] = [i for i in record["items"] if i["id"] != "key-list"]
        code, out = run_gate(record)
        self.assertEqual(code, 1, out)
        self.assertIn("LGC-03", finding_ids(out))
        self.assertIn("key-list", out)

    def test_checklist_items_are_mandatory_and_pass(self):
        record = full_gate()
        record["items"] = [
            i for i in record["items"] if i["id"] not in MANDATORY_CHECKLIST_IDS
        ] + [{"id": i, "status": "passed"} for i in MANDATORY_CHECKLIST_IDS]
        code, out = run_gate(record)
        self.assertEqual(code, 0, out)
        self.assertEqual(finding_ids(out), set())
        for item_id in MANDATORY_CHECKLIST_IDS:
            self.assertIn(item_id, gate.ITEMS)
            self.assertIsNone(gate.ITEMS[item_id])

    def test_removed_item_ids_are_unknown(self):
        for item_id in REMOVED_IDS:
            with self.subTest(item_id=item_id):
                self.assertNotIn(item_id, gate.ITEMS)
                record = full_gate()
                record["items"].append({"id": item_id, "status": "passed"})
                code, out = run_gate(record, args=["--strict"])
                self.assertEqual(code, 1, out)
                self.assertIn("LGC-09", finding_ids(out))
                self.assertIn(item_id, out)

    def test_missing_checklist_item_fails(self):
        for item_id in MANDATORY_CHECKLIST_IDS:
            with self.subTest(item_id=item_id):
                record = full_gate()
                record["items"] = [i for i in record["items"] if i["id"] != item_id]
                code, out = run_gate(record)
                self.assertEqual(code, 1, out)
                self.assertIn("LGC-03", finding_ids(out))
                self.assertIn(item_id, out)

    def test_checklist_item_cannot_be_inapplicable(self):
        for item_id in MANDATORY_CHECKLIST_IDS:
            with self.subTest(item_id=item_id):
                record = full_gate()
                record["items"] = [
                    {"id": item_id, "status": "inapplicable", "reason": "not used"}
                    if i["id"] == item_id else i
                    for i in record["items"]
                ]
                code, out = run_gate(record)
                self.assertEqual(code, 1, out)
                self.assertIn("LGC-04", finding_ids(out))

    def test_duplicate_item_fails(self):
        record = full_gate()
        record["items"].append({"id": "key-list", "status": "passed"})
        code, out = run_gate(record)
        self.assertEqual(code, 1, out)
        self.assertIn("LGC-03", finding_ids(out))

    def test_empty_items_fails(self):
        record = full_gate(items=[])
        code, out = run_gate(record)
        self.assertEqual(code, 1, out)
        self.assertIn("LGC-01", finding_ids(out))

    def test_unknown_item_is_a_warning(self):
        record = full_gate()
        record["items"].append({"id": "quantum-proof", "status": "passed"})
        code, out = run_gate(record)
        self.assertIn("LGC-09", finding_ids(out))
        self.assertEqual(code, 0, out)  # a warning alone does not fail

    def test_unknown_item_fails_strict(self):
        record = full_gate()
        record["items"].append({"id": "quantum-proof", "status": "passed"})
        code, out = run_gate(record, args=["--strict"])
        self.assertEqual(code, 1, out)
        self.assertIn("LGC-09", finding_ids(out))

    def test_invalid_status_fails(self):
        record = full_gate()
        record["items"] = [
            {"id": "key-list", "status": "done"}
            if item["id"] == "key-list" else item
            for item in record["items"]
        ]
        code, out = run_gate(record)
        self.assertEqual(code, 1, out)
        self.assertIn("LGC-04", finding_ids(out))


class TestTwoTenant(unittest.TestCase):
    def test_missing_two_tenant_test_fails_when_storage_present(self):
        record = full_gate()
        del record["two_tenant_test"]
        code, out = run_gate(record)
        self.assertEqual(code, 1, out)
        self.assertIn("LGC-07", finding_ids(out))

    def test_missing_denied_write_step_fails(self):
        record = full_gate()
        record["two_tenant_test"]["steps"] = [
            s for s in record["two_tenant_test"]["steps"]
            if s["id"] != "user_b_write_other_denied"
        ]
        code, out = run_gate(record)
        self.assertEqual(code, 1, out)
        self.assertIn("LGC-07", finding_ids(out))
        self.assertIn("user_b_write_other_denied", out)

    def test_step_claiming_pass_with_wrong_observed_result_fails(self):
        # The record contradicts itself: passed is true, but the denied
        # read came back allowed.
        record = full_gate()
        for step in record["two_tenant_test"]["steps"]:
            if step["id"] == "user_b_read_other_denied":
                step["observed"] = "allowed"
        code, out = run_gate(record)
        self.assertEqual(code, 1, out)
        self.assertIn("LGC-07", finding_ids(out))
        self.assertIn("two_tenant_test.steps[1].observed", out)

    def test_step_not_marked_passed_fails(self):
        record = full_gate()
        record["two_tenant_test"]["steps"][0]["passed"] = False
        code, out = run_gate(record)
        self.assertEqual(code, 1, out)
        self.assertIn("LGC-07", finding_ids(out))


class TestLaunchNight(unittest.TestCase):
    def test_rollback_not_ready_fails(self):
        record = full_gate()
        record["launch_night"]["rollback_ready"] = False
        code, out = run_gate(record)
        self.assertEqual(code, 1, out)
        self.assertIn("LGC-08", finding_ids(out))
        self.assertIn("launch_night.rollback_ready", out)

    def test_session_test_not_required_without_sessions(self):
        record = minimal_gate()
        code, out = run_gate(record)
        self.assertEqual(code, 0, out)
        self.assertNotIn("LGC-08", finding_ids(out))


class TestFileErrors(unittest.TestCase):
    def test_malformed_json_exits_2_with_line(self):
        code, out = run_gate(None, raw='{"product": "Example App",\n"version": }')
        self.assertEqual(code, 2)
        self.assertIn("line 2", out)

    def test_missing_file_exits_2(self):
        proc = subprocess.run(
            [sys.executable, SCRIPT, "/tmp/does-not-exist-launch-gate.json"],
            capture_output=True, text=True,
        )
        self.assertEqual(proc.returncode, 2)

    def test_top_level_array_fails(self):
        code, out = run_gate(None, raw='[{"id": "key-list"}]')
        self.assertEqual(code, 1, out)
        self.assertIn("LGC-01", finding_ids(out))

    def test_json_output_has_field_paths(self):
        record = full_gate()
        del record["two_tenant_test"]
        code, out = run_gate(record, args=["--json"])
        data = json.loads(out)
        self.assertEqual(code, 1)
        finding = [f for f in data["findings"] if f["id"] == "LGC-07"][0]
        for key in ("id", "severity", "file", "field", "message", "remediation"):
            self.assertIn(key, finding)
        self.assertEqual(finding["field"], "two_tenant_test")


if __name__ == "__main__":
    unittest.main()
