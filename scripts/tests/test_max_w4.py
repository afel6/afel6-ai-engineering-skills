#!/usr/bin/env python3
"""Regression tests from the wave-2 max test, grader W4.

Each test class covers one script of the skills agent-harness-audit,
harness-prompt, recursive-improvement-loop, deterministic-agent-harness
and terse-agent-chat. A test named test_guard_... was green before the
fix beside it and pins behaviour the fix must not change; every other
test was written first and seen failing.

Standard library only, no network; every script runs as a subprocess
with PYTHONIOENCODING=utf-8 in a temporary folder.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPTS = os.path.join(REPO, "scripts")
REFERENCE_STORE = os.path.join(REPO, "examples", "deterministic-agent-harness", "atomic_commit.py")


def run(script, *argv, files=None, cwd=None):
    """Run scripts/<script> in a fresh temp folder holding `files`
    ({relative path: text or bytes}); '{d}' in argv is that folder.
    Returns (exit code, stdout + stderr)."""
    with tempfile.TemporaryDirectory(prefix="w4-test-") as d:
        for rel, content in (files or {}).items():
            path = os.path.join(d, *rel.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(content if isinstance(content, bytes) else content.encode("utf-8"))
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
        proc = subprocess.run(
            [sys.executable, os.path.join(SCRIPTS, script)] + [a.replace("{d}", d) for a in argv],
            capture_output=True, env=env, cwd=(cwd or d).replace("{d}", d), timeout=300)
        return proc.returncode, proc.stdout.decode("utf-8", "replace") + proc.stderr.decode("utf-8", "replace")


class Base(unittest.TestCase):
    def assertClean(self, out):
        self.assertNotIn("Traceback (most recent call last)", out)


# --------------------------------------------------------------- terse-chat-check.py
def terse_record(*bullets, **extra):
    record = {"mode": "working", "working_turns": [{"id": "T1", "text": "\n".join(bullets)}],
              "required_items": {"decisions": [], "blockers": [], "numbers": []}}
    record.update(extra)
    return {"record.json": json.dumps(record)}


class TerseChatW4(Base):
    SCRIPT = "terse-chat-check.py"

    def check(self, *bullets, strict=False, **extra):
        argv = ["{d}/record.json"] + (["--strict"] if strict else [])
        rc, out = run(self.SCRIPT, *argv, files=terse_record(*bullets, **extra))
        self.assertClean(out)
        return rc, out

    def test_summary_inside_a_plain_phrase_is_not_filler(self):
        rc, out = self.check("- blocker: totals differ in summary view vs detail view of the ledger",
                             "- next: compare the two SQL queries")
        self.assertEqual(rc, 0, out)

    def test_script_to_summarize_logs_is_not_filler(self):
        rc, out = self.check("- path: tools/rollup.py", "- result: added a script to summarize nightly logs per tenant")
        self.assertEqual(rc, 0, out)

    def test_guard_summary_marker_with_a_comma_is_still_filler(self):
        rc, out = self.check("- result: in summary, the fix works")
        self.assertEqual(rc, 1, out)
        self.assertIn("TAC-01", out)

    def test_guard_summary_marker_at_a_sentence_start_is_still_filler(self):
        for bullet in ("- result: In summary the fix works", "- result: fix merged. To recap the retry now waits",
                       "- result: fix merged, in conclusion"):
            with self.subTest(bullet=bullet):
                rc, out = self.check(bullet)
                self.assertEqual(rc, 1, out)
                self.assertIn("TAC-01", out)

    def test_abbreviation_does_not_end_a_sentence(self):
        rc, out = self.check("- blocker: CI lacks Docker, i.e. no integration tests. Unit tests pass. Ask ops for a runner.")
        self.assertEqual(rc, 0, out)
        rc, out = self.check("- result: three callers changed, e.g. billing and ledger. Tests pass. Lint is clean.")
        self.assertEqual(rc, 0, out)

    def test_guard_four_real_sentences_are_still_a_paragraph(self):
        rc, out = self.check("- blocker: CI lacks Docker. No integration tests ran. Unit tests pass. Ask ops for a runner.")
        self.assertEqual(rc, 1, out)
        self.assertIn("sentences", out)

    def test_whole_number_rounding_of_a_verified_number_is_warned(self):
        bullets = ("- number: p95 212.7 ms on the replay", "- result: p95 is 213 ms, under the budget")
        numbers = [{"exact": "212.7 ms"}]
        rc, out = self.check(*bullets, verified_numbers=numbers)
        self.assertEqual(rc, 0, out)
        self.assertIn("WARN", out)
        self.assertIn("TAC-03", out)
        self.assertIn("213 ms", out)
        rc, out = self.check(*bullets, strict=True, verified_numbers=numbers)
        self.assertEqual(rc, 1, out)

    def test_rounding_of_a_verified_number_without_a_unit_is_warned(self):
        # The skill's own example: 0.874 is not 0.9.
        bullets = ("- number: recall 0.874 on the frozen set", "- result: recall is 0.9, ship it")
        numbers = [{"exact": "0.874"}]
        rc, out = self.check(*bullets, verified_numbers=numbers)
        self.assertEqual(rc, 0, out)
        self.assertIn("TAC-03", out)
        self.assertIn("0.9", out)
        rc, out = self.check(*bullets, strict=True, verified_numbers=numbers)
        self.assertEqual(rc, 1, out)

    def test_guard_other_quantities_are_not_taken_for_a_rounding(self):
        rc, out = self.check("- number: 6.2 s per batch across 6 shards", "- result: pinned to v0.9 of the client",
                             strict=True, verified_numbers=[{"exact": "6.2 s"}, {"exact": "0.874"}])
        self.assertNotIn("rounded", out)
        self.assertNotIn("6 s", out)
        self.assertNotIn("'0.9'", out)

    def test_handoff_repeat_that_only_adds_a_full_stop_is_a_repeat(self):
        handoff = {"Files Modified": ["services/billing/webhook.py"], "Decisions": ["Dedupe on event_id."],
                   "Next Step": "run the replay", "Blockers": ["none"]}
        previous = dict(handoff, Decisions=["dedupe on event_id"])
        rc, out = self.check("- decision: dedupe on `event_id`", handoff=handoff, previous_handoff=previous)
        self.assertEqual(rc, 1, out)
        self.assertIn("TAC-07", out)


# ------------------------------------------------------------------ harness-audit.py
AUDIT_SETTINGS = {"permissions": {"deny": ["Read(.env)"]},
                  "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [
                      {"type": "command", "command": "python3 .claude/hooks/pre-tool-guard.py"}]}]}}
AUDIT_LOG = '{"hook":"pre-tool-guard","tool":"Bash","decision":"deny","rule":"rm-recursive"}\n'


def audit_tree(**over):
    tree = {
        "CLAUDE.md": "# orders-api\n\nGoal in GOAL.md.\n",
        ".claude/settings.json": json.dumps(AUDIT_SETTINGS),
        ".claude/hooks/pre-tool-guard.py": "import sys\nsys.exit(0)\n",
        ".claude/hooks.log": AUDIT_LOG,
        "GOAL.md": "Ship v2 of the orders API.\n",
    }
    for key, value in over.items():
        if value is None:
            tree.pop(key, None)
        else:
            tree[key] = value
    return {"proj/" + k: v for k, v in tree.items()}


class HarnessAuditW4(Base):
    SCRIPT = "harness-audit.py"

    def audit(self, **over):
        rc, out = run(self.SCRIPT, "{d}/proj", files=audit_tree(**over))
        self.assertClean(out)
        return rc, out

    def line(self, out, cid):
        return "\n".join(ln for ln in out.splitlines() if cid in ln)

    def test_guard_complete_safety_pillars_pass(self):
        rc, out = self.audit()
        self.assertEqual(rc, 0, out)

    def test_first_settings_file_unreadable_beside_a_readable_one_fails(self):
        local = json.dumps(AUDIT_SETTINGS)
        bypass = json.dumps({"permissions": {"defaultMode": "bypassPermissions"}})
        for label, first in (("utf-16", bypass.encode("utf-16")), ("broken json", bypass[:-1] + ",}")):
            with self.subTest(first=label):
                rc, out = self.audit(**{".claude/settings.json": first, ".claude/settings.local.json": local})
                self.assertEqual(rc, 1, out)
                self.assertIn("HAR-07", self.line(out, "MISSING"))

    def test_event_type_with_no_handler_is_not_a_registered_hook(self):
        log = "2026-12-01T08:02:11Z PreToolUse Bash denied: rm -rf build\n"
        for label, hooks in (("empty list", {"PreToolUse": []}), ("matcher without hooks", {"PreToolUse": [{"matcher": "Bash", "hooks": []}]})):
            with self.subTest(hooks=label):
                rc, out = self.audit(**{".claude/settings.json": json.dumps({"permissions": {}, "hooks": hooks}),
                                        ".claude/hooks.log": log})
                self.assertEqual(rc, 1, out)
                self.assertIn("HAR-08", self.line(out, "MISSING"))

    def test_guard_event_type_with_a_handler_still_counts_as_the_hook_id(self):
        rc, out = self.audit(**{".claude/hooks.log": "2026-12-01T08:02:11Z PreToolUse Bash denied: rm -rf build\n"})
        self.assertEqual(rc, 0, out)

    def test_lines_that_say_nothing_was_denied_are_not_denials(self):
        for log in ("08:02:11 pre-tool-guard Bash `ls`: not denied, passing through\n",
                    "pre-tool-guard summary: 0 denied, 14 allowed\n",
                    "pre-tool-guard dry-run: would deny `rm -rf /` (not enforced)\n",
                    "pre-tool-guard: command wasn't blocked\n"):
            with self.subTest(log=log.strip()):
                rc, out = self.audit(**{".claude/hooks.log": log})
                self.assertEqual(rc, 1, out)
                self.assertIn("HAR-08", self.line(out, "MISSING"))

    def test_guard_plain_denial_lines_still_count(self):
        for log in ("08:02:11 pre-tool-guard denied Bash `rm -rf /`\n", "pre-tool-guard blocked 1 command: git push --force\n",
                    "pre-tool-guard summary: 3 denied, 14 allowed\n"):
            with self.subTest(log=log.strip()):
                rc, out = self.audit(**{".claude/hooks.log": log})
                self.assertEqual(rc, 0, out)

    def test_failed_or_skipped_test_cases_are_not_recorded_denials(self):
        tap_fail = "TAP version 13\n1..1\nnot ok 1 - test_guard_blocks_force_push pre-tool-guard blocked git push --force\n"
        tap_skip = "TAP version 13\n1..1\nok 1 - test_guard_blocks_force_push pre-tool-guard blocked git push --force # SKIP no git\n"
        junit = ('<testsuite name="hooks" tests="1">\n<testcase name="test_guard_blocks_force_push" classname="pre-tool-guard">\n'
                 '<failure message="pre-tool-guard: push was not blocked: exit status OK"/>\n</testcase>\n</testsuite>\n')
        for rel, content in (("test/results.tap", tap_fail), ("test/results.tap", tap_skip), ("reports/test-results.xml", junit)):
            with self.subTest(evidence=content.splitlines()[2][:40]):
                rc, out = self.audit(**{".claude/hooks.log": None, rel: content})
                self.assertEqual(rc, 1, out)
                self.assertIn("HAR-08", self.line(out, "MISSING"))

    def test_guard_passing_tap_case_still_counts(self):
        tap = "TAP version 13\n1..1\nok 1 - test_guard_blocks_force_push pre-tool-guard blocked git push --force\n"
        rc, out = self.audit(**{".claude/hooks.log": None, "test/results.tap": tap})
        self.assertEqual(rc, 0, out)

    def test_denial_at_the_end_of_a_log_over_one_megabyte_is_found(self):
        filler = "".join('{"hook":"pre-tool-guard","tool":"Read","decision":"allow","n":%d}\n' % i for i in range(20000))
        self.assertGreater(len(filler), 1_000_000)
        rc, out = self.audit(**{".claude/hooks.log": filler + AUDIT_LOG})
        self.assertEqual(rc, 0, out)

    def test_mcp_servers_must_be_an_object_with_a_server_in_it(self):
        for value in ("TODO", [], {}, 3):
            with self.subTest(value=value):
                rc, out = run(self.SCRIPT, "{d}/proj", "--strict", files=audit_tree(**{".mcp.json": json.dumps({"mcpServers": value})}))
                self.assertClean(out)
                self.assertIn("HAR-06", self.line(out, "MISSING"))

    def test_guard_mcp_servers_object_passes(self):
        rc, out = run(self.SCRIPT, "{d}/proj", "--strict",
                      files=audit_tree(**{".mcp.json": json.dumps({"mcpServers": {"pg": {"command": "pg-mcp"}}})}))
        self.assertNotIn("HAR-06", self.line(out, "MISSING"))

    def test_skill_states_exit_codes_one_and_two(self):
        with open(os.path.join(REPO, "agent-harness-audit", "SKILL.md"), encoding="utf-8") as f:
            text = " ".join(f.read().split())
        self.assertRegex(text, r"[Ee]xit (?:code )?1\b")
        self.assertRegex(text, r"[Ee]xit (?:code )?2\b")


# ---------------------------------------------------------- harness-orchestrate.py
def orch_record():
    return {
        "run": "clinic-booking", "ceiling": 60.0, "next_call_max_cost": 4.0,
        "sprints": [
            {"id": "s1", "planner_spec": "docs/spec.md", "contract": "contracts/s1.md", "generator_output": "apps/web/",
             "attempts": [{"verdict": "fail", "cost": 7.25, "evidence": "qa/s1-a1.md: signup accepts a past birth date"},
                          {"verdict": "pass", "cost": 6.5, "evidence": "qa/s1-a2.md: 11 of 11 checks; shots/s1.png"}],
             "status": "passed", "handoff": None},
            {"id": "s2", "planner_spec": "docs/spec.md", "contract": "contracts/s2.md", "generator_output": "apps/web/",
             "attempts": [{"verdict": "fail", "cost": 8.0, "evidence": "qa/s2-a1.md: reschedule double-books 14:30"}],
             "status": "blocked",
             "handoff": {"objections": "double booking under two tabs", "attempts_spent": 1,
                         "last_failing_evidence": "qa/s2-a1.md", "decision": "change the contract or drop reschedule"}},
        ],
    }


class OrchestrateW4(Base):
    SCRIPT = "harness-orchestrate.py"

    def check(self, record):
        raw = record if isinstance(record, str) else json.dumps(record)
        rc, out = run(self.SCRIPT, "{d}/run.json", files={"run.json": raw})
        self.assertClean(out)
        self.assertIn(rc, (0, 1, 2), out)
        return rc, out

    def test_guard_base_record_passes(self):
        self.assertEqual(self.check(orch_record())[0], 0)

    def test_cents_that_sum_to_the_ceiling_are_not_over_it(self):
        record = orch_record()
        record.update(ceiling=0.6, next_call_max_cost=0.1, sprints=record["sprints"][:1])
        record["sprints"][0]["attempts"] = [
            {"verdict": "fail", "cost": 0.1, "evidence": "qa/a1.md: search returns past slots"},
            {"verdict": "fail", "cost": 0.2, "evidence": "qa/a2.md: still returns 09:00 yesterday"},
            {"verdict": "pass", "cost": 0.3, "evidence": "qa/a3.md: 8 of 8 checks"}]
        rc, out = self.check(record)
        self.assertEqual(rc, 0, out)

    def test_guard_one_cent_over_the_ceiling_still_fails(self):
        record = orch_record()
        record.update(ceiling=21.74)
        rc, out = self.check(record)
        self.assertEqual(rc, 1, out)
        self.assertIn("ORC-04", out)

    def test_sprint_without_an_id_fails(self):
        for label, change in (("missing", lambda s: s.pop("id")), ("empty", lambda s: s.update(id="")),
                              ("null", lambda s: s.update(id=None)), ("blank", lambda s: s.update(id="   "))):
            with self.subTest(id=label):
                record = orch_record()
                change(record["sprints"][0])
                rc, out = self.check(record)
                self.assertEqual(rc, 1, out)
                self.assertIn("ORC-01", out)

    def test_duplicate_json_key_is_refused(self):
        raw = json.dumps(orch_record()).replace('"ceiling": 60.0', '"ceiling": 10.0, "ceiling": 60.0')
        rc, out = self.check(raw)
        self.assertEqual(rc, 2, out)
        self.assertIn("ceiling", out)

    def test_number_too_large_for_arithmetic_is_not_a_number(self):
        raw = json.dumps(orch_record()).replace("60.0", "1" + "0" * 400)
        rc, out = self.check(raw)
        self.assertEqual(rc, 1, out)
        self.assertIn("ORC-04", out)

    def test_attempts_spent_must_be_a_whole_number_not_true(self):
        record = orch_record()
        record["sprints"][1]["handoff"]["attempts_spent"] = True
        rc, out = self.check(record)
        self.assertEqual(rc, 1, out)
        self.assertIn("ORC-05", out)

    def test_passed_sprint_whose_last_attempt_failed_fails(self):
        record = orch_record()
        record["sprints"][0]["attempts"].append({"verdict": "fail", "cost": 3.0, "evidence": "qa/s1-a3.md: signup button dead"})
        rc, out = self.check(record)
        self.assertEqual(rc, 1, out)
        self.assertIn("ORC-05", out)

    def test_sprint_after_a_blocked_sprint_fails(self):
        record = orch_record()
        record["sprints"].append(dict(record["sprints"][0], id="s3", attempts=[
            {"verdict": "pass", "cost": 2.0, "evidence": "qa/s3-a1.md: 6 of 6 checks"}]))
        rc, out = self.check(record)
        self.assertEqual(rc, 1, out)
        self.assertIn("ORC-03", out)

    def test_evidence_that_is_an_unfilled_slot_is_not_evidence(self):
        for evidence in ("TODO: attach screenshot", "{EVIDENCE}", "<evidence>", "pending review", "to be added", "TBC", "null"):
            with self.subTest(evidence=evidence):
                record = orch_record()
                record["sprints"][0]["attempts"][1]["evidence"] = evidence
                rc, out = self.check(record)
                self.assertEqual(rc, 1, out)
                self.assertIn("ORC-05", out)

    def test_guard_evidence_that_only_starts_like_a_placeholder_word_passes(self):
        for evidence in ("None of the 8 checks failed; qa/s1-a2.md", "pending-orders page shows 3 rows; shots/p.png",
                         "todo-list view renders 12 items (shots/todo.png)", "{\"passed\": 11} in qa/s1.json"):
            with self.subTest(evidence=evidence):
                record = orch_record()
                record["sprints"][0]["attempts"][1]["evidence"] = evidence
                rc, out = self.check(record)
                self.assertEqual(rc, 0, out)


# ---------------------------------------------------------- harness-prompt-lint.py
LINT_HEADER = "| step | requirement | verdict | evidence |\n| --- | --- | --- | --- |\n"
LINT_CHECKS = "# Checks\n\n" + LINT_HEADER + (
    "| S1 | export writes one row per invoice line | pass | `wc -l out/nov.csv` printed 48213 |\n"
    "| S2 | totals match the ledger | fail | out/diff-totals.txt: 3 invoices differ |\n")
LINT_PROGRESS = ("# Progress\n\n## Plan\n\nplan.md, four steps.\n\n## Steps done, running and blocked\n\n- done: S1\n- running: S2\n\n"
                 "## Outputs\n\n- out/nov.csv\n\n## Decisions\n\n- round at the line.\n\n## Open issues\n\n- S2 differs by 0.01.\n\n"
                 "## Next action\n\nRe-run S2 after the fix in src/export/money.py:61.\n")


def lint_rows(*rows):
    return "# Checks\n\n" + LINT_HEADER + "\n".join(rows) + "\n"


class PromptLintW4(Base):
    SCRIPT = "harness-prompt-lint.py"

    def lint(self, checks=LINT_CHECKS, progress=LINT_PROGRESS):
        rc, out = run(self.SCRIPT, "{d}/job", files={"job/checks.md": checks, "job/progress.md": progress})
        self.assertClean(out)
        return rc, out

    def test_guard_base_files_pass(self):
        self.assertEqual(self.lint()[0], 0)

    def test_numbered_next_action_heading_is_a_next_action(self):
        progress = LINT_PROGRESS
        for n, name in enumerate(("Plan", "Steps done", "Outputs", "Decisions", "Open issues", "Next action"), start=1):
            progress = progress.replace("## " + name, "## %d. %s" % (n, name))
        rc, out = self.lint(progress=progress)
        self.assertEqual(rc, 0, out)
        rc, out = self.lint(progress=LINT_PROGRESS.replace("## Next action", "## 6) Next action"))
        self.assertEqual(rc, 0, out)

    def test_another_table_after_the_checks_table_is_not_judged_as_checks(self):
        legend = "\n## Legend\n\n| verdict | meaning |\n| --- | --- |\n| pass | evidence attached |\n| fail | evidence shows the failure |\n"
        rc, out = self.lint(checks=LINT_CHECKS + legend)
        self.assertEqual(rc, 0, out)

    def test_guard_checks_row_after_another_table_needs_its_own_header(self):
        # A second checks table with its own header is still judged.
        second = "\n## Stage 2\n\n" + LINT_HEADER + "| S3 | docs updated | done | README.md |\n"
        rc, out = self.lint(checks=LINT_CHECKS + second)
        self.assertEqual(rc, 1, out)
        self.assertIn("HPL-02", out)

    def test_later_table_that_drops_a_checks_column_still_fails(self):
        # A table that names most of the four columns is a checks table
        # with a column missing, not "another table".
        second = "\n## Stage 3\n\n| step | requirement | verdict |\n|---|---|---|\n| S5 | docs updated | pass |\n"
        rc, out = self.lint(checks=LINT_CHECKS + second)
        self.assertEqual(rc, 1, out)
        self.assertIn("HPL-01", out)

    def test_pass_evidence_with_no_letter_or_digit_is_not_evidence(self):
        for evidence in ("\u2014", "\u2013", "\U0001F44D", "\u2705\u2705", "\u200b", "/", "<br>", "&nbsp;", "~", "!!!"):
            with self.subTest(evidence=ascii(evidence)):
                rc, out = self.lint(checks=lint_rows("| S1 | totals match the ledger | pass | %s |" % evidence))
                self.assertEqual(rc, 1, out)
                self.assertIn("HPL-03", out)

    def test_guard_evidence_in_another_script_or_a_bare_number_passes(self):
        for evidence in ("\u0631\u0627\u062c\u0639\u062a \u0646\u0648\u0631 \u0627\u0644\u0645\u0644\u0641", "\u5df2\u68c0\u67e5\u65e5\u5fd7", "17", "`npm test`"):
            with self.subTest(evidence=ascii(evidence)):
                rc, out = self.lint(checks=lint_rows("| S1 | totals match the ledger | pass | %s |" % evidence))
                self.assertEqual(rc, 0, out)

    def test_step_or_requirement_that_is_a_placeholder_names_nothing(self):
        for row in ("| - | totals match | pass | out/diff.txt is empty (0 bytes) |",
                    "| S1 | TBD | pass | out/diff.txt is empty (0 bytes) |",
                    "| ? | n/a | unresolved | |"):
            with self.subTest(row=row):
                rc, out = self.lint(checks=lint_rows(row))
                self.assertEqual(rc, 1, out)
                self.assertIn("HPL-03", out)

    def test_raw_log_in_a_fence_nested_under_a_bullet_is_found(self):
        log = "\n".join("    2026-12-03 10:00:%02d export line %d ok" % (i % 60, i) for i in range(90))
        rc, out = self.lint(progress=LINT_PROGRESS + "\n- raw log:\n\n    ```\n" + log + "\n    ```\n")
        self.assertEqual(rc, 1, out)
        self.assertIn("HPL-05", out)

    def test_table_inside_an_html_comment_is_an_example_not_the_table(self):
        checks = "# Checks\n\n<!--\n" + LINT_HEADER + "| 1 | example | pass | logs/example.txt |\n-->\n"
        rc, out = self.lint(checks=checks)
        self.assertEqual(rc, 1, out)
        self.assertIn("HPL-01", out)

    def test_guard_one_line_html_comment_does_not_hide_the_table(self):
        rc, out = self.lint(checks="<!-- stage 2 -->\n" + LINT_CHECKS + "\n<!-- end -->\n")
        self.assertEqual(rc, 0, out)


# ------------------------------------------------- recursive-improvement-check.py
def ril_record():
    cand = lambda cid, path, score, promoted: {
        "id": cid, "patches": [{"op": "replace", "path": path, "summary": "edit"}], "staged_sha256": "c" * 64,
        "reversible": True, "restored_to_base": not promoted, "scored_count": 2, "score": score, "promoted": promoted}
    return {
        "run_id": "triage-loop", "mode": "parallel", "k": 2, "live_harness_dir": "harness/live",
        "editable_surface": ["systemprompt.md", "guardrails.md"], "budget_ceiling": 40.0, "spent": 27.4,
        "scoring_set": {"path": "splits/v3.json", "sha256": "a" * 64, "frozen_before_round_1": True,
                        "edit_ids": ["e1"], "select_ids": ["s1", "s2"], "holdout_ids": ["h1", "h2"]},
        "rounds": [{"round": 1, "staging_dir": "runs/stage-r1", "base_snapshot_sha256": "b" * 64, "base_score": 0.5,
                    "min_margin": 0.1, "kept_base": False,
                    "candidates": [cand("inv1", "systemprompt.md", 0.75, True), cand("dom1", "guardrails.md", 0.5, False)],
                    "experience": {"cue": "two products", "lesson": "route by the first", "evidence": "inv1: 0.50 to 0.75"}}],
        "final_eval": {"holdout_read_during_search": False, "item_count": 2, "baseline_score": 0.4, "winner_score": 0.8},
    }


class RecursiveImprovementW4(Base):
    SCRIPT = "recursive-improvement-check.py"

    def check(self, record):
        raw = record if isinstance(record, str) else json.dumps(record)
        rc, out = run(self.SCRIPT, "{d}/run.json", files={"run.json": raw})
        self.assertClean(out)
        return rc, out

    def test_guard_base_record_passes(self):
        self.assertEqual(self.check(ril_record())[0], 0)

    def test_leak_marker_anywhere_in_a_candidate_or_round_fails(self):
        def in_candidate(r):
            r["rounds"][0]["candidates"][0]["rationale"] = "matched the labels listed in reference_answer.txt"

        def in_round(r):
            r["rounds"][0]["notes"] = "editor was shown RUBRICS.json by mistake"

        for change in (in_candidate, in_round):
            with self.subTest(where=change.__name__):
                record = ril_record()
                change(record)
                rc, out = self.check(record)
                self.assertEqual(rc, 1, out)
                self.assertIn("RIL-05", out)

    def test_duplicate_json_key_is_refused(self):
        raw = json.dumps(ril_record()).replace(
            '"final_eval": {', '"final_eval": {"holdout_read_during_search": true, "item_count": 2, '
            '"baseline_score": 0.4, "winner_score": 0.8}, "final_eval": {')
        rc, out = self.check(raw)
        self.assertEqual(rc, 2, out)
        self.assertIn("final_eval", out)

    def test_kept_base_must_be_a_boolean(self):
        record = ril_record()
        record["rounds"][0]["kept_base"] = "true"
        rc, out = self.check(record)
        self.assertEqual(rc, 1, out)
        self.assertIn("RIL-04", out)

    def test_promoted_candidate_must_be_the_best_of_its_round(self):
        record = ril_record()
        record["rounds"][0]["candidates"][1]["score"] = 1.0
        rc, out = self.check(record)
        self.assertEqual(rc, 1, out)
        self.assertIn("RIL-04", out)

    def test_guard_promoted_candidate_that_ties_another_candidate_passes(self):
        record = ril_record()
        record["rounds"][0]["candidates"][1]["score"] = 0.75
        self.assertEqual(self.check(record)[0], 0)


# ------------------------------------------------------- patch-harness-check.py
def reference_source():
    with open(REFERENCE_STORE, encoding="utf-8") as f:
        return f.read()


def mutated(old, new):
    src = reference_source()
    assert src.count(old) == 1, "mutation target not found exactly once: %r" % old[:60]
    return src.replace(old, new)


class PatchHarnessW4(Base):
    SCRIPT = "patch-harness-check.py"

    def check(self, files, *extra):
        rc, out = run(self.SCRIPT, "--path", "{d}/store.py", *extra, files=files)
        self.assertClean(out)
        return rc, out

    def test_guard_reference_copy_passes(self):
        rc, out = self.check({"store.py": reference_source()})
        self.assertEqual(rc, 0, out)

    def test_recovery_that_bumps_the_version_but_loses_the_change_fails(self):
        src = mutated('            pending = _read_json(self._pending_path())\n            self._finish_commit(pending)\n',
                      '            pending = _read_json(self._pending_path())\n'
                      '            if self.live_version() == pending["base"]:\n'
                      '                pending["state"] = self.live_state()\n'
                      '            self._finish_commit(pending)\n')
        rc, out = self.check({"store.py": src})
        self.assertEqual(rc, 1, out)
        self.assertIn("FAIL  PHC-04", out)

    def test_recovery_that_wipes_the_live_state_fails(self):
        src = mutated('            self._finish_commit(pending)\n            return "recovered"',
                      '            self._finish_commit(pending)\n'
                      '            _write_durable(self._live_path(), json.dumps({"version": pending["new_version"], '
                      '"state": {}, "high_water": pending["new_version"]}))\n            return "recovered"')
        rc, out = self.check({"store.py": src})
        self.assertEqual(rc, 1, out)
        self.assertIn("FAIL  PHC-03", out)

    def test_pending_record_left_after_a_normal_commit_fails(self):
        src = mutated('            self._finish_commit(pending, crash_after=crash_after)\n',
                      '            self._finish_commit(pending, crash_after=crash_after)\n'
                      '            _write_durable(self._pending_path(), json.dumps(pending))\n')
        rc, out = self.check({"store.py": src})
        self.assertEqual(rc, 1, out)
        self.assertIn("FAIL  PHC-01", out)

    def test_failed_claim_that_names_the_loser_as_winner_fails(self):
        src = mutated('                self._record_failed_claim(base, session, winner)\n',
                      '                self._record_failed_claim(base, session, session)\n')
        rc, out = self.check({"store.py": src})
        self.assertEqual(rc, 1, out)
        self.assertIn("FAIL  PHC-02", out)

    def test_store_split_over_two_files_in_one_folder_loads(self):
        files = {"impl.py": reference_source(),
                 "store.py": "from impl import AtomicStore, VersionClaimError, SimulatedCrash, NeedsHuman\n"}
        rc, out = self.check(files)
        self.assertEqual(rc, 0, out)

    def test_guard_sibling_import_does_not_leak_into_the_next_load(self):
        # The folder of the module under test is put on the import path
        # for that load only: a missing sibling is still "cannot load".
        rc, out = self.check({"store.py": "from impl import AtomicStore\n"})
        self.assertEqual(rc, 2, out)


# ------------------------------------------------------------------ skill documents
class SkillDocsW4(Base):
    def read(self, rel):
        with open(os.path.join(REPO, *rel.split("/")), encoding="utf-8") as f:
            return f.read()

    def test_skill_named_from_outside_the_pack_is_marked_as_such(self):
        # claude-api is not one of this pack's skills: a reader who has
        # only this pack must be told so where it is named.
        self.assertFalse(os.path.isdir(os.path.join(REPO, "claude-api")))
        for rel in ("product-ai-architecture/SKILL.md", "deterministic-agent-harness/SKILL.md"):
            for line in self.read(rel).splitlines():
                if "claude-api" in line:
                    with self.subTest(file=rel):
                        self.assertIn("outside this pack", line)

    def test_grant_time_check_names_the_skew_it_allows_on_exp(self):
        # Check 5 must agree with the limits line ("up to 60 seconds of
        # clock skew on exp") and with the negative test "an exp past your skew".
        text = self.read("workload-authorization-grants/SKILL.md")
        check5 = next(line for line in text.splitlines() if line.strip().startswith("5. Time:"))
        self.assertRegex(check5, r"skew[^.;]*`exp`|`exp`[^.;]*skew")
        self.assertIn("60 seconds of clock skew on `exp`", text)


if __name__ == "__main__":
    unittest.main()
