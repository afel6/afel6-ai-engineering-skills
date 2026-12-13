"""launch-gate-check.py: an unknown item whose status says it failed fails the gate.

An item the catalogue does not define was only warned about (LGC-09), so a
record with {"id": "write-path-role-test", "status": "failed"} passed the
gate without --strict. A status outside passed, waived and inapplicable is
an LGC-04 failure whatever the item id.
"""

import importlib.util
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "launch-gate-check.py"
spec = importlib.util.spec_from_file_location("launch_gate_check_fx09", SCRIPT)
gate = importlib.util.module_from_spec(spec)
spec.loader.exec_module(gate)


def minimal_gate():
    return {
        "product": "Example App", "version": "1.0.0", "date": "2026-12-05",
        "surfaces": {key: False for key in gate.SURFACES},
        "items": [{"id": item_id, "status": "passed"} if surface is None else
                  {"id": item_id, "status": "inapplicable", "reason": f"the product has no {surface}"}
                  for item_id, surface in gate.ITEMS.items()],
        "launch_night": {"build_frozen": True, "rollback_ready": True, "privacy_policy_live": True},
    }


def run(record):
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "launch-gate.json"
        path.write_text(json.dumps(record), encoding="utf-8")
        proc = subprocess.run([sys.executable, str(SCRIPT), str(path)],
                              capture_output=True, text=True, encoding="utf-8")
        return proc.returncode, proc.stdout + proc.stderr


class UnknownItemStatus(unittest.TestCase):
    def test_baseline_passes(self):
        code, out = run(minimal_gate())
        self.assertEqual(code, 0, out)

    def test_unknown_item_with_failed_status_fails_without_strict(self):
        rec = minimal_gate()
        rec["items"].append({"id": "write-path-role-test", "status": "failed",
                             "evidence": "viewer got 201 on POST /api/notes"})
        code, out = run(rec)
        self.assertEqual(code, 1, out)
        self.assertRegex(out, r"FAIL  LGC-04 .*items\[\d+\]\.status")
        self.assertIn("LGC-09", out)

    def test_unknown_item_that_passed_is_still_only_a_warning(self):
        rec = minimal_gate()
        rec["items"].append({"id": "write-path-role-test", "status": "passed"})
        code, out = run(rec)
        self.assertEqual(code, 0, out)
        self.assertNotIn("FAIL  LGC-04", out)


if __name__ == "__main__":
    unittest.main()
