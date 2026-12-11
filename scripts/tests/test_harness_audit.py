"""Regression tests for scripts/harness-audit.py.

Each test builds a small throwaway project in a temp dir, runs the audit,
and checks the findings. Run from the repo root:

    python3 -m unittest discover -s scripts/tests -v

The suite proves what the auditor catches and what it deliberately does
not claim: it audits presence, not quality.
"""

import hashlib
import importlib.util
import io
import json
import os
import pathlib
import shutil
import stat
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
        write_bytes(root, {rel: content.encode("utf-8") for rel, content in files.items()})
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


def write_bytes(root, files):
    """Write {relative path: bytes} under root."""
    for rel, content in files.items():
        path = os.path.join(root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(content)


def git_repo(root, files, init=(), config=()):
    """Commit {relative path: bytes} to a new repo at root; return the git command prefix.

    config holds key=value pairs set in the repo before the commit."""
    write_bytes(root, files)
    git = ["git", "-C", root]
    subprocess.run(git + ["init", "-q", *init], check=True)
    for pair in config:
        subprocess.run(git + ["config", *pair.split("=", 1)], check=True)
    subprocess.run(git + ["add", "."], check=True, capture_output=True)
    subprocess.run(git + ["-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false",
                          "commit", "-qm", "init"], check=True, capture_output=True)
    return git


def marker_command(aux):
    """Write a script under aux that appends its first argument to a marker file and
    passes stdin through for a filter; return (marker, a sh-quoted command that runs it)."""
    marker, script = os.path.join(aux, "ran"), os.path.join(aux, "mark.py")
    with open(script, "w") as f:
        f.write("import sys\n"
                "with open(%r, 'a') as f:\n"
                "    f.write(sys.argv[1] + ' ')\n"
                "if sys.argv[1].startswith('filter.'):\n"
                "    sys.stdout.buffer.write(sys.stdin.buffer.read())\n" % marker)
    # git runs these values through sh, so single quotes work on Windows Git and on Linux
    return marker, "'%s' '%s'" % (sys.executable.replace("\\", "/"), script.replace("\\", "/"))


def har12(root):
    """Return {file: (severity, message)} of the HAR-12 findings for root."""
    return {f["file"]: (f["severity"], f["message"]) for f in harness.audit(root) if f["id"] == "HAR-12"}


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

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_crlf_checkout_of_lf_blob_is_clean(self):
        # core.autocrlf stores LF and leaves CRLF in the work tree: no change
        with tempfile.TemporaryDirectory() as root:
            git = git_repo(root, {"SYSTEM_PROMPT.md": b"one\r\ntwo\r\n"}, config=("core.autocrlf=true",))
            blob = subprocess.run(git + ["cat-file", "blob", "HEAD:SYSTEM_PROMPT.md"],
                                  check=True, capture_output=True).stdout
            self.assertEqual(blob, b"one\ntwo\n")
            self.assertEqual(har12(root)["SYSTEM_PROMPT.md"][0], "PASS")

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_sha256_repo_reads_clean_and_modified_files(self):
        with tempfile.TemporaryDirectory() as root:
            git_repo(root, {"SYSTEM_PROMPT.md": b"same\n", "prompts/edit.md": b"old\n"},
                     init=("--object-format=sha256",))
            write_bytes(root, {"prompts/edit.md": b"new\n"})
            found = har12(root)
            self.assertEqual(found["SYSTEM_PROMPT.md"][0], "PASS")
            self.assertIn("(git status: M prompts/edit.md)", found[os.path.join("prompts", "edit.md")][1])

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_file_staged_before_first_commit_reads_added(self):
        with tempfile.TemporaryDirectory() as root:
            write_bytes(root, {"SYSTEM_PROMPT.md": b"new\n"})
            subprocess.run(["git", "-C", root, "init", "-q"], check=True)
            subprocess.run(["git", "-C", root, "add", "."], check=True, capture_output=True)
            severity, message = har12(root)["SYSTEM_PROMPT.md"]
            self.assertEqual(severity, "WARN")
            self.assertIn("(git status: A  SYSTEM_PROMPT.md)", message)

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_prompt_removed_from_the_index_reads_deleted(self):
        # git rm --cached keeps the file: status lists it as D, and as ?? too unless an ignore rule matches it
        with tempfile.TemporaryDirectory() as root:
            git = git_repo(root, {"SYSTEM_PROMPT.md": b"x\n", "prompts/gone.md": b"y\n"})
            write_bytes(root, {".gitignore": b"prompts/\n"})
            subprocess.run(git + ["rm", "-q", "--cached", "SYSTEM_PROMPT.md", "prompts/gone.md"], check=True)
            found = har12(root)
            for rel, records in (("SYSTEM_PROMPT.md", "D  SYSTEM_PROMPT.md, ?? SYSTEM_PROMPT.md"),
                                 ("prompts/gone.md", "D  prompts/gone.md")):
                with self.subTest(rel):
                    severity, message = found[os.path.normpath(rel)]
                    self.assertEqual(severity, "WARN")
                    self.assertIn("(git status: %s)" % records, message)

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_merge_conflict_reads_unmerged(self):
        with tempfile.TemporaryDirectory() as root:
            git = git_repo(root, {"SYSTEM_PROMPT.md": b"base\n"},
                           config=("user.name=t", "user.email=t@t", "commit.gpgsign=false"))
            commit = git + ["commit", "-qam", "edit"]
            subprocess.run(git + ["checkout", "-qb", "other"], check=True, capture_output=True)
            write_bytes(root, {"SYSTEM_PROMPT.md": b"theirs\n"})
            subprocess.run(commit, check=True, capture_output=True)
            subprocess.run(git + ["checkout", "-q", "-"], check=True, capture_output=True)
            write_bytes(root, {"SYSTEM_PROMPT.md": b"ours\n"})
            subprocess.run(commit, check=True, capture_output=True)
            merge = subprocess.run(git + ["merge", "-q", "other"], capture_output=True)
            self.assertNotEqual(merge.returncode, 0, "the merge was meant to stop on a conflict")
            severity, message = har12(root)["SYSTEM_PROMPT.md"]
            self.assertEqual(severity, "WARN")
            self.assertIn("(git status: UU SYSTEM_PROMPT.md)", message)

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_subfolder_of_a_repo_reads_paths_from_the_audit_root(self):
        with tempfile.TemporaryDirectory() as root:
            git_repo(root, {"app/prompts/clean.md": b"same\n", "app/prompts/edit.md": b"old\n"})
            write_bytes(root, {"app/prompts/edit.md": b"new\n"})
            found = har12(os.path.join(root, "app"))
            self.assertEqual(found[os.path.join("prompts", "clean.md")][0], "PASS")
            severity, message = found[os.path.join("prompts", "edit.md")]
            self.assertEqual(severity, "WARN")
            self.assertIn("(git status: M prompts/edit.md)", message)

    def test_worktree_compare_reads_link_text_and_never_opens_special_files(self):
        link_id = hashlib.sha1(b"blob 9\0target.md").hexdigest()
        link = os.stat_result((stat.S_IFLNK | 0o777,) + (0,) * 9)
        fifo = os.stat_result((stat.S_IFIFO | 0o644,) + (0,) * 9)
        with mock.patch("builtins.open", side_effect=AssertionError("opened")):
            with mock.patch.object(harness.os, "lstat", return_value=link), \
                    mock.patch.object(harness.os, "readlink", return_value="target.md"):
                self.assertTrue(harness._worktree_matches("p.md", link_id))
            with mock.patch.object(harness.os, "lstat", return_value=fifo):
                self.assertFalse(harness._worktree_matches("p.md", link_id))

    def test_worktree_compare_hashes_any_size_in_chunks(self):
        def check(data):
            with tempfile.TemporaryDirectory() as root:
                write_bytes(root, {"p.md": data})
                for content, same in ((data, True), (data.replace(b"\r\n", b"\n"), True), (data + b"!", False)):
                    blob_id = hashlib.sha1(b"blob %d\0" % len(content) + content).hexdigest()
                    self.assertIs(harness._worktree_matches(os.path.join(root, "p.md"), blob_id), same)

        check(b"x" * (16 * 1024 * 1024) + b"\r\n")  # a file over 16 MiB
        with mock.patch.object(harness, "HASH_CHUNK_BYTES", 4):
            # CRLF split across a chunk end, CR CR LF, and a lone CR at the end
            check(b"abc\r\n\r\r\nxyz\r")

    @unittest.skipIf(os.name == "nt", "Windows files carry no exec bit for git to compare")
    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_mode_only_change_reads_modified_while_core_filemode_is_true(self):
        with tempfile.TemporaryDirectory() as root:
            git = git_repo(root, {"SYSTEM_PROMPT.md": b"x\n", "prompts/run.md": b"y\n"})
            os.chmod(os.path.join(root, "SYSTEM_PROMPT.md"), 0o755)
            subprocess.run(git + ["update-index", "--chmod=+x", "prompts/run.md"], check=True)
            run = os.path.join("prompts", "run.md")
            for setting in (["core.filemode", "true"], ["--unset", "core.filemode"]):  # unset reads as true
                subprocess.run(git + ["config", *setting], check=True)
                found = har12(root)
                self.assertIn("(git status: M SYSTEM_PROMPT.md)", found["SYSTEM_PROMPT.md"][1], setting)
                self.assertIn("(git status: MM prompts/run.md)", found[run][1], setting)
            subprocess.run(git + ["config", "core.filemode", "false"], check=True)
            found = har12(root)
            self.assertEqual(found["SYSTEM_PROMPT.md"][0], "PASS")
            self.assertIn("(git status: M  prompts/run.md)", found[run][1])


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
    def test_programs_set_in_audited_repo_config_do_not_run(self):
        with tempfile.TemporaryDirectory() as root, \
                tempfile.TemporaryDirectory() as aux:
            marker, run = marker_command(aux)
            git = git_repo(root, {
                ".gitattributes": b"*.md filter=evil diff=evil\n",
                "SYSTEM_PROMPT.md": b"old\n",
                "prompts/clean.md": b"same\n",
                "prompts/staged.md": b"old\n",
            })
            write_bytes(root, {"prompts/staged.md": b"new\n"})
            subprocess.run(git + ["add", "prompts/staged.md"], check=True, capture_output=True)
            # git ignores every untracked prompts/*.md but new.md, which the "!" line takes back
            write_bytes(root, {"SYSTEM_PROMPT.md": b"new\n", "prompts/new.md": b"new\n",
                               "prompts/ignored.md": b"new\n", ".gitignore": b"prompts/*.md\n!prompts/new.md\n"})
            clean = os.path.join(root, "prompts", "clean.md")
            st = os.stat(clean)
            # stale stat data, same content: git status re-hashes it through the clean filter
            os.utime(clean, (st.st_atime, st.st_mtime - 100))
            hook = os.path.join(aux, "hooks", "post-index-change")
            os.mkdir(os.path.dirname(hook))
            with open(hook, "w", newline="\n") as f:
                f.write("#!/bin/sh\n%s core.hooksPath\n" % run)
            os.chmod(hook, 0o755)
            for key in ("filter.evil.clean", "filter.evil.smudge", "core.fsmonitor",
                        "core.pager", "diff.external", "diff.evil.textconv"):
                subprocess.run(git + ["config", key, "%s %s" % (run, key)], check=True)
            subprocess.run(git + ["config", "core.hooksPath",
                                  os.path.dirname(hook).replace("\\", "/")], check=True)
            self.assertFalse(os.path.exists(marker))
            calls, real_run = [], subprocess.run

            def record(cmd, **kwargs):
                calls.append((cmd, kwargs["env"]))
                return real_run(cmd, **kwargs)

            with mock.patch.object(harness.subprocess, "run", side_effect=record):
                found = har12(root)
            if os.path.exists(marker):
                with open(marker) as f:
                    self.fail("the audited repo's config ran: " + f.read())
            for rel in ("prompts/clean.md", "prompts/ignored.md"):
                self.assertEqual(found[os.path.normpath(rel)][0], "PASS", rel)
            for rel, letters in (("SYSTEM_PROMPT.md", "M SYSTEM_PROMPT.md"),
                                 ("prompts/staged.md", "M  prompts/staged.md"),
                                 ("prompts/new.md", "?? prompts/new.md")):
                severity, message = found[os.path.normpath(rel)]
                self.assertEqual(severity, "WARN", rel)
                self.assertIn("(git status: %s)" % letters, message)
            # each git call only reads, with the repo's programs, system config and fetches off
            read_only = {"rev-parse", "ls-files", "ls-tree", "config"}
            for cmd, env in calls:
                at = cmd.index("-C")
                self.assertTrue(os.path.isabs(cmd[0]), cmd)
                self.assertEqual(cmd[1:at], ["--no-optional-locks", "--no-pager", "--literal-pathspecs",
                                             "-c", "core.fsmonitor=false", "-c", "core.hooksPath=" + os.devnull])
                self.assertIn(cmd[at + 2], read_only, cmd)
                fence = ("GIT_CONFIG_NOSYSTEM", "GIT_NO_LAZY_FETCH", "GIT_ALLOW_PROTOCOL")
                self.assertEqual([env.get(k) for k in fence], ["1", "1", ""])
            self.assertEqual({cmd[cmd.index("-C") + 2] for cmd, _ in calls}, read_only)

    def plant_git_and_run(self, path_entries):
        """Plant a git in a new current folder and run _git with PATH set to path_entries;
        return (that folder, the programs started, what _git returned)."""
        with tempfile.TemporaryDirectory() as root:
            name = "git.exe" if os.name == "nt" else "git"
            write_bytes(root, {name: b"#!/bin/sh\n"})
            os.chmod(os.path.join(root, name), 0o755)
            env = {k: v for k, v in os.environ.items() if k != "NoDefaultCurrentDirectoryInExePath"}
            env["PATH"] = os.pathsep.join(path_entries)
            started = []

            def record(cmd, **kwargs):
                started.append(cmd[0])
                return subprocess.CompletedProcess(cmd, 0, b"", b"")

            here = os.getcwd()
            try:
                os.chdir(root)
                with mock.patch.dict(os.environ, env, clear=True), \
                        mock.patch.object(harness.subprocess, "run", side_effect=record):
                    result = harness._git(root, "--version")
            finally:
                os.chdir(here)
        return root, started, result

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_git_in_the_current_folder_is_never_run(self):
        # Windows starts a bare "git" from the current folder before PATH unless
        # NoDefaultCurrentDirectoryInExePath is set; a "." PATH entry does the same
        root, started, _ = self.plant_git_and_run([".", "", os.environ.get("PATH", "")])
        self.assertEqual(len(started), 1)
        self.assertTrue(os.path.isabs(started[0]), started)
        self.assertNotEqual(os.path.dirname(started[0]), root)

    def test_no_git_in_an_absolute_path_folder_reads_as_git_missing(self):
        _, started, result = self.plant_git_and_run([".", ""])
        self.assertEqual(started, [])
        self.assertIsNone(result)

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_missing_head_tree_is_not_fetched(self):
        # a partial clone fetches a missing object on demand, and the fetch
        # runs the audited repo's remote.origin.uploadpack
        with tempfile.TemporaryDirectory() as src, \
                tempfile.TemporaryDirectory() as aux:
            git_repo(src, {"SYSTEM_PROMPT.md": b"x\n"}, config=("uploadpack.allowFilter=true",))
            blob = subprocess.run(["git", "-C", src, "rev-parse", "HEAD:SYSTEM_PROMPT.md"],
                                  check=True, capture_output=True, text=True).stdout.strip()
            dst = os.path.join(aux, "dst")
            subprocess.run(["git", "clone", "-q", "--no-checkout", "--filter=tree:0",
                            pathlib.Path(src).as_uri(), dst], check=True, capture_output=True)
            git = ["git", "-C", dst]
            subprocess.run(git + ["update-index", "--add", "--cacheinfo", "100644,%s,SYSTEM_PROMPT.md" % blob],
                           check=True)
            write_bytes(dst, {"SYSTEM_PROMPT.md": b"x\n"})
            marker, run = marker_command(aux)
            subprocess.run(git + ["config", "remote.origin.uploadpack", run], check=True)
            self.assertIn("HAR-12", [f["id"] for f in harness.audit(dst)])
            self.assertFalse(os.path.exists(marker))

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_index_refresh_does_not_run_post_index_change_hook(self):
        with tempfile.TemporaryDirectory() as root, \
                tempfile.TemporaryDirectory() as aux:
            marker = os.path.join(aux, "ran").replace("\\", "/")
            prompt = os.path.join(root, "SYSTEM_PROMPT.md")
            with open(prompt, "w") as f:
                f.write("# Prompt\n")
            git_repo(root, {})
            hook = os.path.join(root, ".git", "hooks", "post-index-change")
            with open(hook, "w", newline="\n") as f:
                f.write("#!/bin/sh\n: > '%s'\n" % marker)
            os.chmod(hook, 0o755)
            # stale stat data, same content: status has to refresh the index
            st = os.stat(prompt)
            os.utime(prompt, (st.st_atime, st.st_mtime - 100))
            harness.audit(root)
            self.assertFalse(os.path.exists(marker))

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_repo_planted_in_the_prompt_folder_does_not_judge_it(self):
        # the repo that holds the audited folder judges every prompt file in it
        for bare in (True, False):
            with self.subTest(bare=bare), tempfile.TemporaryDirectory() as root:
                git = git_repo(root, {"prompts/x.md": b"v1\n", "prompts/y.md": b"y\n"})
                write_bytes(root, {"prompts/x.md": b"v1\nmodified\n", "prompts/z.md": b"z\n"})
                subprocess.run(git + ["add", "prompts/z.md"], check=True, capture_output=True)
                inner = os.path.join(root, "prompts")
                subprocess.run(["git", "init", "-q", *(["--bare"] if bare else []), inner], check=True)
                plant = ["git", "--git-dir=" + inner, "--work-tree=" + inner] if bare else ["git", "-C", inner]
                subprocess.run(plant + ["add", "x.md"], check=True, capture_output=True)
                subprocess.run(plant + ["-c", "user.name=t", "-c", "user.email=t@t", "-c", "commit.gpgsign=false",
                                        "commit", "-qm", "plant"], check=True, capture_output=True)
                found = har12(root)
                self.assertEqual(found[os.path.join("prompts", "y.md")][0], "PASS")
                for name, letters in (("x.md", "M prompts/x.md"), ("z.md", "A  prompts/z.md")):
                    severity, message = found[os.path.join("prompts", name)]
                    self.assertEqual(severity, "WARN", name)
                    self.assertIn("(git status: %s)" % letters, message)

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_bare_or_moved_work_tree_reads_status_unknown(self):
        # git cannot read the audited folder as a work tree: no file is judged
        # against the index, so none passes and none gets another path's letters
        for extra in ("[core]\n\tbare = true\n", "[core]\n\tworktree = %s\n"):
            with self.subTest(extra=extra), tempfile.TemporaryDirectory() as root, \
                    tempfile.TemporaryDirectory() as elsewhere:
                git_repo(root, {"prompt.md": b"same\n", "a/b/c/prompt.md": b"c\n"})
                write_bytes(root, {"sub1/prompt.md": b"same\n"})
                with open(os.path.join(root, ".git", "config"), "a") as f:
                    f.write(extra.replace("%s", elsewhere.replace("\\", "/")))
                found = har12(root)
                self.assertEqual(len(found), 3)
                for rel, (severity, message) in found.items():
                    self.assertEqual(severity, "WARN", rel)
                    self.assertIn("status is unknown", message, rel)

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_config_git_refuses_reads_status_unknown(self):
        for extra in ("[core\n\tbroken\n", "[include]\n\tpath = bad.inc\n",
                      "[core]\n\trepositoryformatversion = 1\n[extensions]\n\tbogusext = 1\n"):
            with self.subTest(extra=extra), tempfile.TemporaryDirectory() as root:
                git = git_repo(root, {"prompts/x.md": b"x\n", "prompts/y.md": b"y\n"})
                write_bytes(root, {"prompts/x.md": b"x2\n", "prompts/z.md": b"z\n"})
                subprocess.run(git + ["add", "prompts/z.md"], check=True, capture_output=True)
                write_bytes(root, {"prompts/u.md": b"u\n", ".git/bad.inc": b"[core\n\tbroken\n"})
                with open(os.path.join(root, ".git", "config"), "a") as f:
                    f.write(extra)
                found = har12(root)
                self.assertEqual(len(found), 4)
                for rel, (severity, message) in found.items():
                    self.assertEqual(severity, "WARN", rel)
                    self.assertIn("status is unknown", message, rel)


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

    @unittest.skipUnless(shutil.which("git"), "git is not installed")
    def test_unreadable_prompt_file_reports_one_line(self):
        with tempfile.TemporaryDirectory() as root:
            git_repo(root, {"SYSTEM_PROMPT.md": b"x\n"})
            real_open = open

            def deny_prompt(path, mode="r", *args, **kwargs):
                if str(path).endswith("SYSTEM_PROMPT.md") and "b" in mode:
                    raise PermissionError(13, "Permission denied", path)
                return real_open(path, mode, *args, **kwargs)

            buf = io.StringIO()
            with mock.patch("builtins.open", side_effect=deny_prompt), \
                    mock.patch("sys.stderr", buf):
                code = harness.main([root])
            self.assertEqual(code, 2)
            self.assertEqual(len(buf.getvalue().strip().splitlines()), 1)
            self.assertIn("SYSTEM_PROMPT.md: Permission denied", buf.getvalue())
            self.assertNotIn("Traceback", buf.getvalue())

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


class TestVendoredAndBypass(unittest.TestCase):
    """HAR-10 and HAR-11 look at the project's own files only, and
    HAR-07 does not pass a settings file that turns the prompts off."""

    def test_check_script_inside_a_virtualenv_or_node_modules_does_not_count(self):
        for vendored in (".venv/lib/python3.12/site-packages/pip/_internal/operations/check.py",
                         "node_modules/eslint/bin/check-something.js", "venv/bin/check.sh"):
            with self.subTest(path=vendored):
                files = dict(COMPLETE)
                del files["scripts/check.sh"]
                files[vendored] = "print('not ours')\n"
                code, out = run_audit(files)
                self.assertEqual(findings_of(out).get("HAR-11"), "MISSING", out)
                self.assertNotIn(vendored.split("/")[0] + "/", out)

    def test_progress_file_inside_node_modules_does_not_count(self):
        files = dict(COMPLETE)
        del files["PROGRESS.md"]
        files["node_modules/some-lib/PROGRESS.md"] = "# not ours\n"
        code, out = run_audit(files)
        self.assertEqual(findings_of(out).get("HAR-10"), "MISSING", out)

    def test_own_check_script_still_counts(self):
        files = dict(COMPLETE)
        files[".venv/lib/check.py"] = "x = 1\n"
        code, out = run_audit(files)
        self.assertEqual(code, 0, out)
        self.assertIn("scripts/check.sh".replace("/", os.sep), out)

    def test_bypass_permissions_fails_har07(self):
        for mode in ("bypassPermissions", "BypassPermissions "):
            with self.subTest(mode=mode):
                files = dict(COMPLETE)
                settings = json.loads(files[".claude/settings.json"])
                settings["permissions"]["defaultMode"] = mode
                files[".claude/settings.json"] = json.dumps(settings)
                code, out = run_audit(files)
                self.assertEqual(code, 1, out)
                self.assertEqual(findings_of(out).get("HAR-07"), "MISSING", out)
                self.assertIn("bypassPermissions", out)

    def test_other_permission_modes_still_pass_har07(self):
        for mode in ("default", "acceptEdits", "plan"):
            with self.subTest(mode=mode):
                files = dict(COMPLETE)
                settings = json.loads(files[".claude/settings.json"])
                settings["permissions"]["defaultMode"] = mode
                files[".claude/settings.json"] = json.dumps(settings)
                code, out = run_audit(files)
                self.assertEqual(code, 0, out)
                self.assertEqual(findings_of(out).get("HAR-07"), "PRESENT", out)


if __name__ == "__main__":
    unittest.main()
