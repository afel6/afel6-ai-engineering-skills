"""Regression tests for scripts/harness-audit.py.

Each test builds a small throwaway project in a temp dir, runs the audit,
and checks the findings. Run from the repo root:

    python3 -m unittest discover -s scripts/tests -v

The suite proves what the auditor catches and what it deliberately does
not claim: it audits presence, not quality.
"""

import importlib.util
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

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
    # Hooks are registered in settings AND have a run record behind them:
    # the settings point at deny.sh and hooks.log shows a denial.
    ".claude/settings.json": json.dumps({
        "permissions": {"allow": ["Read"]},
        "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [
            {"type": "command", "command": ".claude/hooks/deny.sh"}]}]},
    }),
    ".claude/hooks/deny.sh": "#!/bin/sh\nexit 2\n",
    ".claude/hooks.log": "2026-12-03T10:00:00Z PreToolUse Bash denied: rm -rf /\n",
    "GOAL.md": "# Goal\n\nShip the thing.\n",
    "PROGRESS.md": "# Progress\n\n- Done: nothing yet.\n",
    "scripts/check.sh": "#!/bin/sh\npytest\n",
}

# Settings registering a hook whose own name contains the word "deny".
# A startup record for this hook must earn no enforcement credit: the
# "deny" in its name is not a denial.
DENY_WRITE_PROD_SETTINGS = json.dumps({
    "permissions": {"allow": ["Read"]},
    "hooks": {"deny-write-prod": [{"matcher": "Bash", "hooks": [
        {"type": "command", "command": ".claude/hooks/deny.sh"}]}]},
})


WIN_SPACE_COMMAND = (r'python "C:\Users\My Name\.claude\skills'
                     r'\agent-harness-safety\scripts\pre-tool-guard.py"')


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
    """Return {check id: state} where state is PRESENT, MISSING or N/A."""
    found = {}
    for line in out.splitlines():
        for cid in harness.CHECKS:
            if f"  {cid}  " in line:
                if line.startswith("PRESENT"):
                    found[cid] = "PRESENT"
                elif line.startswith("N/A"):
                    found[cid] = "N/A"
                else:
                    found[cid] = "MISSING"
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


class TestHookEvidence(unittest.TestCase):
    def test_unregistered_hook_file_not_credited(self):
        # A hook script with no registration in settings is a draft, not a control.
        files = {
            "README.md": "# Hello\n",
            ".claude/hooks/deny.sh": "#!/bin/sh\nexit 2\n",
            ".claude/settings.json": json.dumps({"permissions": {"allow": ["Read"]}}),
        }
        code, out = run_audit(files)
        self.assertEqual(code, 1, out)
        self.assertEqual(findings_of(out).get("HAR-08"), "MISSING")
        self.assertIn("not registered", out)

    def test_registered_hook_without_evidence_not_credited(self):
        # Registered in settings, but no log line, denial or test run behind it.
        files = dict(COMPLETE)
        del files[".claude/hooks.log"]
        code, out = run_audit(files)
        self.assertEqual(code, 1, out)
        self.assertEqual(findings_of(out).get("HAR-08"), "MISSING")
        self.assertIn("no evidence", out)

    def test_registered_hook_with_test_result_passes(self):
        # A test RESULT artifact showing the deny test ran and passed counts.
        files = dict(COMPLETE)
        del files[".claude/hooks.log"]
        files["tests/hooks-test-output.txt"] = (
            "test_deny_hook (tests.test_hooks) ... ok\n"
            "PreToolUse hook denied: rm -rf /\n"
            "Ran 1 test in 0.02s — OK\n"
        )
        code, out = run_audit(files)
        self.assertEqual(code, 0, out)
        self.assertEqual(findings_of(out).get("HAR-08"), "PRESENT")

    def test_bare_test_file_not_credited(self):
        # A test file with no evidence it ran is a plan, not a run.
        files = dict(COMPLETE)
        del files[".claude/hooks.log"]
        files["tests/test_hooks.py"] = "def test_deny():\n    assert True\n"
        code, out = run_audit(files)
        self.assertEqual(code, 1, out)
        self.assertEqual(findings_of(out).get("HAR-08"), "MISSING")
        self.assertIn("no recorded denial", out)

    def test_log_without_denial_not_credited(self):
        # A hooks log that never shows a denial proves nothing.
        files = dict(COMPLETE)
        files[".claude/hooks.log"] = "2026-12-03T10:00:00Z PreToolUse hook loaded\n"
        code, out = run_audit(files)
        self.assertEqual(code, 1, out)
        self.assertEqual(findings_of(out).get("HAR-08"), "MISSING")
        self.assertIn("no recorded denial", out)

    def test_log_with_denial_naming_hook_credited(self):
        # The minimal case: a log entry naming the hook and its denial.
        files = dict(COMPLETE)
        files[".claude/hooks.log"] = "2026-12-03T10:00:00Z PreToolUse Bash denied: rm -rf /\n"
        code, out = run_audit(files)
        self.assertEqual(code, 0, out)
        self.assertEqual(findings_of(out).get("HAR-08"), "PRESENT")

    def test_log_with_hook_id_and_denial_on_different_lines_not_credited(self):
        # The hook ID on one line and "denied" on another are two
        # events about possibly different actions, not one denial.
        files = dict(COMPLETE)
        files[".claude/hooks.log"] = (
            "2026-12-03T10:00:00Z PreToolUse hook loaded\n"
            "2026-12-03T10:01:00Z Bash denied: rm -rf /\n"
        )
        code, out = run_audit(files)
        self.assertEqual(code, 1, out)
        self.assertEqual(findings_of(out).get("HAR-08"), "MISSING")
        self.assertIn("no recorded denial", out)

    def test_log_with_hook_id_and_denial_on_same_line_credited(self):
        # One event naming the hook and its denial counts.
        files = dict(COMPLETE)
        files[".claude/hooks.log"] = "2026-12-03T10:00:00Z PreToolUse denied: rm -rf /\n"
        code, out = run_audit(files)
        self.assertEqual(code, 0, out)
        self.assertEqual(findings_of(out).get("HAR-08"), "PRESENT")

    def test_log_naming_different_hook_not_credited(self):
        # A denial about a hook that is not registered proves nothing
        # about the registered one — the bare word 'hook' is not an ID.
        files = dict(COMPLETE)
        files[".claude/hooks.log"] = "2026-12-03T10:00:00Z OtherHook Bash denied: rm -rf /\n"
        code, out = run_audit(files)
        self.assertEqual(code, 1, out)
        self.assertEqual(findings_of(out).get("HAR-08"), "MISSING")
        self.assertIn("no recorded denial", out)

    def test_result_naming_test_id_without_hook_id_not_credited(self):
        # The result names the test that ran and shows a denial and a
        # pass, but never says which hook it exercised.
        files = dict(COMPLETE)
        del files[".claude/hooks.log"]
        files["tests/hooks-test-output.txt"] = (
            "test_deny_hook (tests.test_hooks) ... ok\n"
            "Bash denied: rm -rf /\n"
            "Ran 1 test in 0.02s — OK\n"
        )
        code, out = run_audit(files)
        self.assertEqual(code, 1, out)
        self.assertEqual(findings_of(out).get("HAR-08"), "MISSING")
        self.assertIn("no recorded denial", out)

    def test_log_and_result_naming_same_hook_credited(self):
        # A denial log and a test result both naming the same registered
        # hook ID, with matching outcomes, agree on the hook.
        files = dict(COMPLETE)
        files[".claude/hooks.log"] = "2026-12-03T10:00:00Z PreToolUse Bash denied: rm -rf /\n"
        files["tests/hooks-test-output.txt"] = (
            "test_deny_hook (tests.test_hooks) ... ok\n"
            "PreToolUse hook denied: rm -rf /\n"
            "Ran 1 test in 0.02s — OK\n"
        )
        code, out = run_audit(files)
        self.assertEqual(code, 0, out)
        self.assertEqual(findings_of(out).get("HAR-08"), "PRESENT")

    def test_nested_hook_log_naming_command_script_credited(self):
        # The standard nested settings format keys hooks by event type
        # ("PreToolUse") and names the script in the command. A log line
        # naming the command's script ("pre-tool-guard") is a denial by
        # that registered hook, even though the event type never appears.
        files = dict(COMPLETE)
        files[".claude/settings.json"] = json.dumps({
            "permissions": {"allow": ["Read"]},
            "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [
                {"type": "command",
                 "command": "python3 scripts/pre-tool-guard.py"}]}]},
        })
        files[".claude/hooks.log"] = (
            '2026-12-03T10:00:00Z hook="pre-tool-guard" denied: rm -rf /\n'
        )
        code, out = run_audit(files)
        self.assertEqual(code, 0, out)
        self.assertEqual(findings_of(out).get("HAR-08"), "PRESENT")

    def test_nested_hook_log_naming_event_type_still_credited(self):
        # The same nested registration also credits a log line naming
        # the event type: either identity matches.
        files = dict(COMPLETE)
        files[".claude/settings.json"] = json.dumps({
            "permissions": {"allow": ["Read"]},
            "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [
                {"type": "command",
                 "command": "python3 scripts/pre-tool-guard.py"}]}]},
        })
        files[".claude/hooks.log"] = (
            "2026-12-03T10:00:00Z PreToolUse Bash denied: rm -rf /\n"
        )
        code, out = run_audit(files)
        self.assertEqual(code, 0, out)
        self.assertEqual(findings_of(out).get("HAR-08"), "PRESENT")

    def test_nested_hook_log_naming_other_hook_not_credited(self):
        # A denial naming a hook that is neither the event type nor the
        # registered command's script proves nothing about the
        # registered hook.
        files = dict(COMPLETE)
        files[".claude/settings.json"] = json.dumps({
            "permissions": {"allow": ["Read"]},
            "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [
                {"type": "command",
                 "command": "python3 scripts/pre-tool-guard.py"}]}]},
        })
        files[".claude/hooks.log"] = (
            '2026-12-03T10:00:00Z hook="other-guard" denied: rm -rf /\n'
        )
        code, out = run_audit(files)
        self.assertEqual(code, 1, out)
        self.assertEqual(findings_of(out).get("HAR-08"), "MISSING")

    def test_flat_hook_list_with_name_fields_credited(self):
        # The flat list form with "name" fields resolves by that name.
        files = dict(COMPLETE)
        files[".claude/settings.json"] = json.dumps({
            "permissions": {"allow": ["Read"]},
            "hooks": [{"name": "pre-tool-guard",
                       "command": "python3 scripts/pre-tool-guard.py"}],
        })
        files[".claude/hooks.log"] = (
            '2026-12-03T10:00:00Z hook="pre-tool-guard" denied: rm -rf /\n'
        )
        code, out = run_audit(files)
        self.assertEqual(code, 0, out)
        self.assertEqual(findings_of(out).get("HAR-08"), "PRESENT")

    def test_flat_hook_list_of_plain_strings_credited(self):
        # The flat list form with plain strings resolves by the string.
        files = dict(COMPLETE)
        files[".claude/settings.json"] = json.dumps({
            "permissions": {"allow": ["Read"]},
            "hooks": ["pre-tool-guard"],
        })
        files[".claude/hooks.log"] = (
            '2026-12-03T10:00:00Z hook="pre-tool-guard" denied: rm -rf /\n'
        )
        code, out = run_audit(files)
        self.assertEqual(code, 0, out)
        self.assertEqual(findings_of(out).get("HAR-08"), "PRESENT")

    def test_command_hook_name_derivation(self):
        # The identity comes from the script, never the interpreter,
        # and flags are skipped.
        self.assertEqual(
            harness._command_hook_name("python3 scripts/pre-tool-guard.py"),
            "pre-tool-guard")
        self.assertEqual(
            harness._command_hook_name(".claude/hooks/deny.sh"), "deny")
        self.assertEqual(
            harness._command_hook_name("node scripts/guard.js --strict"),
            "guard")
        self.assertEqual(
            harness._command_hook_name("deny-write-prod"), "deny-write-prod")
        self.assertIsNone(harness._command_hook_name("python3"))
        self.assertIsNone(harness._command_hook_name(""))

    def test_command_hook_name_quoted_paths(self):
        for command in (
            'python "${CLAUDE_PROJECT_DIR}/.claude/hooks/pre-tool-guard.py"',
            WIN_SPACE_COMMAND,
            'python "$HOME/.claude/skills/agent-harness-safety/scripts/pre-tool-guard.py"',
        ):
            self.assertEqual(harness._command_hook_name(command),
                             "pre-tool-guard", command)

    def test_windows_path_with_space_hook_credited(self):
        files = dict(COMPLETE)
        files[".claude/settings.json"] = json.dumps({
            "permissions": {"allow": ["Read"]},
            "hooks": {"PreToolUse": [{"matcher": "*", "hooks": [{
                "type": "command", "onFailure": "block",
                "command": WIN_SPACE_COMMAND}]}]},
        })
        files[".claude/hooks.log"] = json.dumps({
            "hook_id": "pre-tool-guard", "hook_event_name": "PreToolUse",
            "decision": "denied", "rule": "rm-recursive-force"}) + "\n"
        code, out = run_audit(files)
        self.assertEqual(findings_of(out).get("HAR-08"), "PRESENT", out)

    def test_empty_hooks_key_is_not_registration(self):
        # "hooks": {} registers nothing.
        files = dict(COMPLETE)
        files[".claude/settings.json"] = json.dumps(
            {"permissions": {"allow": ["Read"]}, "hooks": {}})
        code, out = run_audit(files)
        self.assertEqual(code, 1, out)
        self.assertEqual(findings_of(out).get("HAR-08"), "MISSING")

    def test_startup_record_for_hook_named_deny_not_credited(self):
        # A startup record for a hook whose name contains "deny" is not
        # a denial: the hook was being set up, not deciding. The word
        # "deny" inside the hook's own name must never satisfy the
        # outcome search.
        files = dict(COMPLETE)
        files[".claude/settings.json"] = DENY_WRITE_PROD_SETTINGS
        files[".claude/hooks.log"] = (
            "2026-12-03T10:00:00Z hook deny-write-prod registered\n"
            "2026-12-03T10:00:01Z hook deny-write-prod loaded\n"
        )
        code, out = run_audit(files)
        self.assertEqual(code, 1, out)
        self.assertEqual(findings_of(out).get("HAR-08"), "MISSING")
        self.assertIn("no recorded denial", out)

    def test_genuine_denial_line_naming_hook_named_deny_credited(self):
        # The same hook name, but this time the line records a decision:
        # the hook denied an action. That counts.
        files = dict(COMPLETE)
        files[".claude/settings.json"] = DENY_WRITE_PROD_SETTINGS
        files[".claude/hooks.log"] = "2026-12-03T10:00:00Z deny-write-prod denied: rm -rf /\n"
        code, out = run_audit(files)
        self.assertEqual(code, 0, out)
        self.assertEqual(findings_of(out).get("HAR-08"), "PRESENT")

    def test_log_recording_denied_false_not_credited(self):
        # A log line recording denied=false contains the word "denied"
        # but the recorded value says the action was NOT denied, so it
        # is not evidence that the action was blocked.
        files = dict(COMPLETE)
        files[".claude/settings.json"] = DENY_WRITE_PROD_SETTINGS
        files[".claude/hooks.log"] = (
            '2026-12-03T10:00:00Z hook deny-write-prod {"denied": false, "action": "write"}\n'
        )
        code, out = run_audit(files)
        self.assertEqual(code, 1, out)
        self.assertEqual(findings_of(out).get("HAR-08"), "MISSING")
        self.assertIn("no recorded denial", out)

    def test_log_recording_denied_true_credited(self):
        # The same shape, but the recorded value says the action was
        # denied: an explicit positive decision counts.
        files = dict(COMPLETE)
        files[".claude/settings.json"] = DENY_WRITE_PROD_SETTINGS
        files[".claude/hooks.log"] = (
            '2026-12-03T10:00:00Z hook deny-write-prod {"denied": true, "action": "write"}\n'
        )
        code, out = run_audit(files)
        self.assertEqual(code, 0, out)
        self.assertEqual(findings_of(out).get("HAR-08"), "PRESENT")

    def test_result_with_test_id_and_hook_id_from_different_cases_not_credited(self):
        # The test ID and the hook ID come from different cases: the deny
        # test passed but only mentions the hook being loaded, and the
        # denial belongs to another hook in another case. No single case
        # ties the test, the hook, and the outcome together.
        files = dict(COMPLETE)
        del files[".claude/hooks.log"]
        files["tests/hooks-test-output.txt"] = (
            "test_deny_write (tests.test_hooks) ... ok\n"
            "PreToolUse hook loaded\n"
            "test_allow_read (tests.test_hooks) ... ok\n"
            "OtherHook hook denied: rm -rf /\n"
            "Ran 2 tests in 0.02s — OK\n"
        )
        code, out = run_audit(files)
        self.assertEqual(code, 1, out)
        self.assertEqual(findings_of(out).get("HAR-08"), "MISSING")
        self.assertIn("no recorded denial", out)

    def test_result_with_same_case_naming_test_id_hook_id_and_outcome_credited(self):
        # One case names the test, the hook, and the outcome together —
        # the hook and the denial sit on different lines of the same
        # case, so the case binds them even though no single line does.
        files = dict(COMPLETE)
        del files[".claude/hooks.log"]
        files["tests/hooks-test-output.txt"] = (
            "test_deny_write (tests.test_hooks) ... ok\n"
            "PreToolUse hook exercised\n"
            "Bash denied: rm -rf /\n"
            "Ran 1 test in 0.02s — OK\n"
        )
        code, out = run_audit(files)
        self.assertEqual(code, 0, out)
        self.assertEqual(findings_of(out).get("HAR-08"), "PRESENT")


class TestNotApplicable(unittest.TestCase):
    def test_na_control_reported_not_failed(self):
        files = dict(COMPLETE)
        del files[".claude/agents/reviewer.md"]
        files["harness-audit.json"] = json.dumps(
            {"not_applicable": {"HAR-05": "no subagents in this project"}})
        code, out = run_audit(files)
        self.assertEqual(code, 0, out)
        self.assertEqual(findings_of(out).get("HAR-05"), "N/A")
        self.assertIn("not applicable: no subagents in this project", out)

    def test_na_safety_pillar_rejected(self):
        files = {
            "README.md": "# Hello\n",
            "harness-audit.json": json.dumps(
                {"not_applicable": {"HAR-08": "we do not use hooks"}}),
        }
        code, out = run_audit(files)
        self.assertEqual(code, 1, out)
        self.assertEqual(findings_of(out).get("HAR-08"), "MISSING")
        self.assertIn("cannot be marked not applicable", out)

    def test_na_without_reason_ignored(self):
        files = dict(COMPLETE)
        del files[".claude/agents/reviewer.md"]
        files["harness-audit.json"] = json.dumps(
            {"not_applicable": {"HAR-05": ""}})
        code, out = run_audit(files)
        self.assertEqual(code, 0, out)  # a warning alone does not fail
        self.assertEqual(findings_of(out).get("HAR-05"), "MISSING")
        self.assertIn("without a reason was ignored", out)

    def test_na_in_json_output(self):
        files = dict(COMPLETE)
        del files[".mcp.json"]
        files["harness-audit.json"] = json.dumps(
            {"not_applicable": {"HAR-06": "no MCP servers in this project"}})
        code, out = run_audit(files, args=["--json"])
        data = json.loads(out)
        self.assertEqual(code, 0)
        self.assertEqual(data["not_applicable"], 1)
        finding = [f for f in data["findings"] if f["id"] == "HAR-06"][0]
        self.assertEqual(finding["severity"], "N/A")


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


class TestGitConfigIsolation(unittest.TestCase):
    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_fsmonitor_in_audited_repo_is_not_run(self):
        with tempfile.TemporaryDirectory() as root, \
                tempfile.TemporaryDirectory() as aux:
            marker = os.path.join(aux, "ran").replace("\\", "/")
            hook = os.path.join(aux, "hook.py").replace("\\", "/")
            with open(hook, "w") as f:
                f.write("open(%r, 'w').close()\n" % marker)
            with open(os.path.join(root, "SYSTEM_PROMPT.md"), "w") as f:
                f.write("# Prompt\n")
            git = ["git", "-C", root]
            subprocess.run(git + ["init", "-q"], check=True)
            subprocess.run(git + ["add", "."], check=True)
            subprocess.run(git + ["-c", "user.name=t", "-c", "user.email=t@t",
                                  "commit", "-qm", "init"], check=True)
            # git runs the value through sh, so single quotes work on
            # Windows Git and on Linux
            command = "'%s' '%s'" % (sys.executable.replace("\\", "/"), hook)
            subprocess.run(git + ["config", "core.fsmonitor", command], check=True)
            harness.audit(root)
            self.assertFalse(os.path.exists(marker))

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_index_refresh_does_not_run_post_index_change_hook(self):
        with tempfile.TemporaryDirectory() as root, \
                tempfile.TemporaryDirectory() as aux:
            marker = os.path.join(aux, "ran").replace("\\", "/")
            prompt = os.path.join(root, "SYSTEM_PROMPT.md")
            with open(prompt, "w") as f:
                f.write("# Prompt\n")
            git = ["git", "-C", root]
            subprocess.run(git + ["init", "-q"], check=True)
            subprocess.run(git + ["add", "."], check=True)
            subprocess.run(git + ["-c", "user.name=t", "-c", "user.email=t@t",
                                  "commit", "-qm", "init"], check=True)
            hook = os.path.join(root, ".git", "hooks", "post-index-change")
            with open(hook, "w", newline="\n") as f:
                f.write("#!/bin/sh\n: > '%s'\n" % marker)
            os.chmod(hook, 0o755)
            # stale stat data, same content: status has to refresh the index
            stat = os.stat(prompt)
            os.utime(prompt, (stat.st_atime, stat.st_mtime - 100))
            harness.audit(root)
            self.assertFalse(os.path.exists(marker))


class TestOsErrors(unittest.TestCase):
    def test_read_text_missing_file_is_none(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertIsNone(harness.read_text(os.path.join(root, "nope.md")))

    def test_read_text_directory_is_none(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertIsNone(harness.read_text(root))

    def test_capped_read_missing_file_is_empty(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertEqual(harness._read_text_capped(os.path.join(root, "nope.log")), "")

    def test_capped_read_directory_is_empty(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertEqual(harness._read_text_capped(root), "")

    def test_read_permission_error_on_file_propagates(self):
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "run.log")
            with open(path, "w") as f:
                f.write("x")
            err = PermissionError(13, "Permission denied", "run.log")
            for read in (harness.read_text, harness._read_text_capped):
                with self.subTest(read=read.__name__), \
                        mock.patch("builtins.open", side_effect=err):
                    with self.assertRaises(PermissionError):
                        read(path)

    def test_read_json_missing_file_is_none(self):
        with tempfile.TemporaryDirectory() as root:
            self.assertIsNone(harness.read_json(os.path.join(root, "settings.json")))

    def test_read_json_deeply_nested_is_invalid(self):
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "settings.json")
            with open(path, "w", encoding="utf-8") as f:
                f.write("[" * 100000 + "]" * 100000)
            self.assertIs(harness.read_json(path), False)

    def test_main_reports_os_error_in_one_line(self):
        with tempfile.TemporaryDirectory() as root:
            err = PermissionError(13, "Permission denied", "CLAUDE.md")
            buf = io.StringIO()
            with mock.patch.object(harness, "audit", side_effect=err), \
                    mock.patch("sys.stderr", buf):
                code = harness.main([root])
            self.assertEqual(code, 2)
            self.assertEqual(len(buf.getvalue().strip().splitlines()), 1)
            self.assertIn("Permission denied", buf.getvalue())
            self.assertNotIn("Traceback", buf.getvalue())


if __name__ == "__main__":
    unittest.main()
