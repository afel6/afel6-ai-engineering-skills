"""G4 p97: workload-authorization-grants states the Managed Agents clock skew where the time check needs it (WG-04)."""
import re
import unittest
from pathlib import Path

SKILL = (Path(__file__).resolve().parents[2] / "workload-authorization-grants" / "SKILL.md").read_text(encoding="utf-8")


class ManagedAgentsSkew(unittest.TestCase):
    def test_time_check_names_its_own_skew(self):
        managed = SKILL.split("## Accept grants from Claude Managed Agents")[1].split("## Set up the `wag` credential")[0]
        time_check = next(line for line in managed.splitlines() if "5. Time:" in line)
        self.assertNotIn("see the limits below", time_check)
        self.assertRegex(time_check, r"skew[^.]*\b(few|\d+)\s*seconds")

    def test_guard_claude_tag_skew_unchanged(self):
        self.assertIn("allow up to 60 seconds of clock skew on `exp`", SKILL)


if __name__ == "__main__":
    unittest.main()
