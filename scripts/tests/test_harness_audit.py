"""Regression tests for scripts/harness-audit.py.

Each test builds a small throwaway project in a temp dir, runs the audit,
and checks the findings. Run from the repo root:

    python3 -m unittest discover -s scripts/tests -v

The suite proves what the auditor catches and what it deliberately does
not claim: it audits presence, not quality.
"""

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "harness-audit.py")
SCRIPT = os.path.normpath(SCRIPT)

spec = importlib.util.spec_from_file_location("harness_audit", SCRIPT)
harness = importlib.util.module_from_spec(spec)
spec.loader.exec_module(harness)

COMPLETE = {
    "CLAUDE.md": "# Project\n\n## Rules\n\n- Never delete data.\n",
    "AGENTS.md": "# Rules\n\n- Test before you commit.\n",
    "skills/rag-quality/SKILL.md": "# RAG Quality\n",
    ".claude/commands/review.md": "# Review\n",
    ".claude/agents/reviewer.md": "# Reviewer\n",
    ".mcp.json": json.dumps({"mcpServers": {"qdrant": {"command": "qdrant-mcp"}}}),
    ".claude/settings.json": json.dumps({"permissions": {"allow": ["Read"]}, "hooks": {"PreToolUse": []}}),
    "GOAL.md": "# Goal\n\nShip the thing.\n",
    "PROGRESS.md": "# Progress\n\n- Done: nothing yet.\n",
    "scripts/check.sh": "#!/bin/sh\npytest\n",
}


def run_audit(files, args=None):
    """Create a project from {relative path: content}, run the audit, return (code, out)."""
    with tempfile.TemporaryDirectory() as root:
        for rel, content in files.items():
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write(content)
        cmd = [sys.executable, SCRIPT, root] + (args or [])
        proc = subprocess.run(cmd, capture_output=True, text=True)
        return proc.returncode, proc.stdout


def findings_of(out):
    """Return {check id: state} where state is PRESENT or MISSING."""
    found = {}
    for line in out.splitlines():
        for cid in harness.CHECKS:
            if f"  {cid}  " in line:
                found[cid] = "PRESENT" if line.startswith("PRESENT") else "MISSING"
    return found


class TestPillars(unittest.TestCase):
    def test_empty_project_fails_on_safety_pillars(self):
        code, out = run_audit({"README.md": "# Hello\n"})
        self.assertEqual(code, 1, out)
        found = findings_of(out)
        self.assertEqual(found.get("HAR-07"), "MISSING")
        self.assertEqual(found.get("HAR-08"), "MISSING")

    def test_complete_project_passes(self):
        code, out = run_audit(COMPLETE)
        self.assertEqual(code, 0, out)
        found = findings_of(out)
        for cid in ("HAR-01", "HAR-02", "HAR-03", "HAR-04", "HAR-05",
                    "HAR-06", "HAR-07", "HAR-08", "HAR-09", "HAR-10", "HAR-11"):
            self.assertEqual(found.get(cid), "PRESENT", f"{cid} should be present: {out}")

    def test_missing_hooks_only_fails(self):
        files = dict(COMPLETE)
        files[".claude/settings.json"] = json.dumps({"permissions": {"allow": ["Read"]}})
        code, out = run_audit(files)
        self.assertEqual(code, 1, out)
        found = findings_of(out)
        self.assertEqual(found.get("HAR-08"), "MISSING")
        self.assertEqual(found.get("HAR-07"), "PRESENT")

    def test_missing_non_safety_pillars_only_warn(self):
        files = dict(COMPLETE)
        del files[".claude/commands/review.md"]
        del files[".claude/agents/reviewer.md"]
        del files[".mcp.json"]
        code, out = run_audit(files)
        self.assertEqual(code, 0, out)  # warnings alone do not fail
        found = findings_of(out)
        self.assertEqual(found.get("HAR-04"), "MISSING")
        self.assertEqual(found.get("HAR-05"), "MISSING")
        self.assertEqual(found.get("HAR-06"), "MISSING")

    def test_missing_goal_and_progress_only_warn(self):
        files = dict(COMPLETE)
        del files["GOAL.md"]
        del files["PROGRESS.md"]
        code, out = run_audit(files)
        self.assertEqual(code, 0, out)
        found = findings_of(out)
        self.assertEqual(found.get("HAR-09"), "MISSING")
        self.assertEqual(found.get("HAR-10"), "MISSING")

    def test_skills_count_nested_skill_files(self):
        files = dict(COMPLETE)
        files["skills/agent-control/SKILL.md"] = "# Agent Control\n"
        files["skills/vibecode-security/SKILL.md"] = "# Vibecode Security\n"
        code, out = run_audit(files)
        self.assertEqual(code, 0, out)
        self.assertIn("3 SKILL.md", out)


class TestPromptAsCode(unittest.TestCase):
    def test_unversioned_prompt_file_warns(self):
        # Temp dirs are not git repos, so the prompt cannot be versioned.
        files = dict(COMPLETE)
        files["SYSTEM_PROMPT.md"] = "You are a helpful assistant.\n"
        code, out = run_audit(files)
        self.assertEqual(code, 0, out)  # HAR-12 never fails
        found = findings_of(out)
        self.assertEqual(found.get("HAR-12"), "MISSING")

    def test_no_prompt_file_means_no_har12(self):
        code, out = run_audit(COMPLETE)
        self.assertNotIn("HAR-12", findings_of(out))


class TestOutput(unittest.TestCase):
    def test_crosswalk_prints_the_mapping(self):
        proc = subprocess.run([sys.executable, SCRIPT, "--crosswalk"],
                              capture_output=True, text=True)
        self.assertEqual(proc.returncode, 0)
        self.assertIn("Language model integration", proc.stdout)
        self.assertIn("Settings", proc.stdout)
        self.assertIn("Safety", proc.stdout)
        self.assertIn("Hooks, Rules", proc.stdout)
        self.assertIn("cross-cutting", proc.stdout)

    def test_json_output_has_shared_format(self):
        code, out = run_audit({"README.md": "# Hello\n"}, args=["--json"])
        data = json.loads(out)
        self.assertEqual(data["failed"], 2)  # HAR-07 and HAR-08
        finding = [f for f in data["findings"] if f["id"] == "HAR-08"][0]
        for key in ("id", "severity", "file", "line", "message", "evidence", "remediation"):
            self.assertIn(key, finding)
        self.assertEqual(finding["severity"], "FAIL")
        self.assertEqual(code, 1)

    def test_footer_says_presence_not_quality(self):
        code, out = run_audit(COMPLETE)
        self.assertIn("PRESENCE, not quality", out)


if __name__ == "__main__":
    unittest.main()
