"""launch-gate-check.py: a waived privacy-policy item can pass the gate.

SKILL.md lets every mandatory item be waived (reason, risk, approver,
expiry). The privacy-policy item could be waived, but LGC-08 still demanded
launch_night.privacy_policy_live = true, so the waiver could never pass.
The skill's waiver rule is the intended one: privacy_policy_live is required
unless the privacy-policy item carries a waiver; then the waiver covers it.
"""

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "launch-gate-check.py"
spec = importlib.util.spec_from_file_location("launch_gate_check_fx08", SCRIPT)
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)

WAIVER = {"reason": "Internal staff tool with no public users yet.",
          "risk": "Staff are not told how their data is kept.",
          "approver": "Product owner", "expires": "2099-03-31"}


def minimal_gate(privacy_status="passed", live=True):
    items = []
    for item_id, surface in gate.ITEMS.items():
        if surface is not None:
            items.append({"id": item_id, "status": "inapplicable", "reason": f"the product has no {surface}"})
        elif item_id == "privacy-policy" and privacy_status == "waived":
            items.append({"id": item_id, "status": "waived", "waiver": dict(WAIVER)})
        else:
            items.append({"id": item_id, "status": "passed"})
    return {
        "product": "Example App", "version": "1.0.0", "date": "2026-12-05",
        "surfaces": {key: False for key in gate.SURFACES},
        "items": items,
        "launch_night": {"build_frozen": True, "rollback_ready": True, "privacy_policy_live": live},
    }


def run(record):
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "launch-gate.json"
        path.write_text(json.dumps(record), encoding="utf-8")
        proc = subprocess.run([sys.executable, str(SCRIPT), str(path), "--strict"],
                              capture_output=True, text=True, encoding="utf-8")
        return proc.returncode, proc.stdout + proc.stderr


class PrivacyPolicyWaiver(unittest.TestCase):
    def test_waived_privacy_policy_passes_without_a_live_policy(self):
        code, out = run(minimal_gate("waived", live=False))
        self.assertEqual(code, 0, out)
        self.assertNotIn("FAIL  LGC-08", out)

    def test_passed_privacy_policy_still_needs_the_live_policy(self):
        code, out = run(minimal_gate("passed", live=False))
        self.assertEqual(code, 1, out)
        self.assertIn("launch_night.privacy_policy_live", out)

    def test_waiver_does_not_excuse_the_other_launch_night_fields(self):
        rec = minimal_gate("waived", live=False)
        rec["launch_night"]["build_frozen"] = False
        code, out = run(rec)
        self.assertEqual(code, 1, out)
        self.assertIn("launch_night.build_frozen", out)
        self.assertNotIn("launch_night.privacy_policy_live", out)

    def test_an_expired_waiver_still_fails(self):
        rec = minimal_gate("waived", live=False)
        for item in rec["items"]:
            if item["id"] == "privacy-policy":
                item["waiver"]["expires"] = "2020-01-01"
        code, out = run(rec)
        self.assertEqual(code, 1, out)


if __name__ == "__main__":
    unittest.main()
