"""Regression tests for scripts/harness-prompt-lint.py.

Each test builds checks.md and progress.md fixtures in a temp dir
and runs the linter through its CLI. Run from the repo root:

    python3 -m unittest discover -s scripts/tests -v

The suite proves what the linter catches and what it deliberately
does not claim: the required table shape, the verdict vocabulary,
evidence on passes, the handoff sections, and the pasted-log bloat
rule. It does not prove the checks were actually run or the evidence
points at a real output.
"""

import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "harness-prompt-lint.py"))

GOOD_CHECKS = """# Checks

| step | requirement | verdict | evidence |
| --- | --- | --- | --- |
| 1 | output exists at the stated path | pass | output/report.md opened |
| 2 | golden tests pass | fail | test run in logs/run-1.txt, 2 failures |
| 3 | CLAUDE.md updated | unresolved | |
"""

GOOD_PROGRESS = """# Progress

## Plan
Build the report in three steps.

## Steps done, running and blocked
Done: step 1. Running: step 2. Blocked: none.

## Outputs
- output/report.md, saved 2026-12-04

## Decisions
- Chose the shorter outline; see session notes.

## Open issues
- Golden test 2 fails; see logs/run-1.txt.

## Next action
Run step 2 against the saved output.
"""


def run_cli(files):
    with tempfile.TemporaryDirectory() as root:
        for name, content in files.items():
            path = os.path.join(root, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(content)
        proc = subprocess.run(
            [sys.executable, SCRIPT, root],
            capture_output=True, text=True, timeout=60,
        )
        return proc.returncode, proc.stdout


class PromptLintTest(unittest.TestCase):
    def test_good_files_pass(self):
        code, out = run_cli({"checks.md": GOOD_CHECKS, "progress.md": GOOD_PROGRESS})
        self.assertEqual(code, 0, out)
        # The table holds a fail and an unresolved row, so the line says
        # the format is OK and counts the rows; it no longer says "all
        # checks passed" (max test, gD).
        self.assertIn("format OK", out)
        self.assertIn("1 pass, 1 fail, 1 unresolved", out)

    def test_missing_checks_table_header_fails_hpl01(self):
        bad = "# Checks\n\nNo table here, just prose.\n"
        code, out = run_cli({"checks.md": bad, "progress.md": GOOD_PROGRESS})
        self.assertEqual(code, 1, out)
        self.assertIn("HPL-01", out)

    def test_bad_verdict_fails_hpl02(self):
        bad = GOOD_CHECKS.replace("pass", "mostly-ok", 1)
        code, out = run_cli({"checks.md": bad, "progress.md": GOOD_PROGRESS})
        self.assertEqual(code, 1, out)
        self.assertIn("HPL-02", out)
        self.assertIn("checks.md:5", out)

    def test_pass_without_evidence_fails_hpl03(self):
        bad = GOOD_CHECKS.replace("output/report.md opened", "", 1)
        code, out = run_cli({"checks.md": bad, "progress.md": GOOD_PROGRESS})
        self.assertEqual(code, 1, out)
        self.assertIn("HPL-03", out)

    def test_unresolved_without_evidence_is_allowed(self):
        # Missing evidence stays visible on unresolved rows instead of
        # being filled with a guess; the linter must not fail it.
        code, out = run_cli({"checks.md": GOOD_CHECKS, "progress.md": GOOD_PROGRESS})
        self.assertEqual(code, 0, out)

    def test_missing_progress_section_fails_hpl04(self):
        bad = GOOD_PROGRESS.replace("## Decisions\n- Chose the shorter outline; see session notes.\n\n", "")
        code, out = run_cli({"checks.md": GOOD_CHECKS, "progress.md": bad})
        self.assertEqual(code, 1, out)
        self.assertIn("HPL-04", out)
        self.assertIn("decisions", out)

    def test_missing_next_action_fails_hpl05(self):
        bad = GOOD_PROGRESS.replace("## Next action\nRun step 2 against the saved output.\n", "")
        code, out = run_cli({"checks.md": GOOD_CHECKS, "progress.md": bad})
        self.assertEqual(code, 1, out)
        self.assertIn("HPL-05", out)

    def test_pasted_log_over_fifty_lines_fails_hpl05(self):
        long_block = "```\n" + "".join("log line %d\n" % i for i in range(60)) + "```\n"
        bad = GOOD_PROGRESS + "\n## Raw log\n" + long_block
        code, out = run_cli({"checks.md": GOOD_CHECKS, "progress.md": bad})
        self.assertEqual(code, 1, out)
        self.assertIn("HPL-05", out)
        self.assertIn("60 lines", out)

    def test_short_code_block_is_allowed(self):
        short_block = "```\n" + "".join("log line %d\n" % i for i in range(10)) + "```\n"
        good = GOOD_PROGRESS + "\n## Raw log\n" + short_block
        code, out = run_cli({"checks.md": GOOD_CHECKS, "progress.md": good})
        self.assertEqual(code, 0, out)

    def test_review_scope_counts_as_plan(self):
        review = GOOD_PROGRESS.replace("## Plan\nBuild the report in three steps.\n",
                                       "## Review scope\nReview the report for correctness.\n")
        code, out = run_cli({"checks.md": GOOD_CHECKS, "progress.md": review})
        self.assertEqual(code, 0, out)

    def test_missing_files_fail(self):
        code, out = run_cli({})
        self.assertEqual(code, 1, out)
        self.assertIn("HPL-01", out)
        self.assertIn("HPL-04", out)


class PlaceholderTest(unittest.TestCase):
    """A placeholder stays a placeholder when it is decorated, and a
    real entry is not mistaken for one."""

    NEXT = "## Next action\nRun step 2 against the saved output.\n"

    def test_decorated_placeholder_evidence_fails_hpl03(self):
        for ev in ("TBD", "tbd.", "TBD - later", "to be done", "see above", "(pending)", "N/A",
                   "`TBD`", "**TBD**", "pending review", "n/a (trivial)", "ok", "done", "passed"):
            with self.subTest(evidence=ev):
                bad = GOOD_CHECKS.replace("output/report.md opened", ev)
                code, out = run_cli({"checks.md": bad, "progress.md": GOOD_PROGRESS})
                self.assertEqual(code, 1, out)
                self.assertIn("HPL-03", out)

    def test_real_evidence_that_starts_like_a_placeholder_passes(self):
        for ev in ("okta login returned 200, logs/run-2.txt:14", "pending-jobs table has 0 rows (db/dump.sql:9)",
                   "donefile out/.done exists", "todo-app e2e run green, logs/e2e.txt:88"):
            with self.subTest(evidence=ev):
                good = GOOD_CHECKS.replace("output/report.md opened", ev)
                code, out = run_cli({"checks.md": good, "progress.md": GOOD_PROGRESS})
                self.assertEqual(code, 0, out)

    def test_placeholder_next_action_fails_hpl05(self):
        for body in ("TBD.\n", "TBD - decide later\n", "**TBD**\n", "<!-- fill in -->\n", "- TBD\n",
                     "\nAppendix\n========\nnotes\n", "\n## Appendix\nnotes\n"):
            with self.subTest(body=body):
                bad = GOOD_PROGRESS.replace(self.NEXT, "## Next action\n" + body)
                code, out = run_cli({"checks.md": GOOD_CHECKS, "progress.md": bad})
                self.assertEqual(code, 1, out)
                self.assertIn("HPL-05", out)

    def test_prose_mention_does_not_count_as_next_action(self):
        bad = GOOD_PROGRESS.replace("Build the report in three steps.",
                                    "The next action will be decided in the plan review.")
        bad = bad.replace(self.NEXT, "## Next action\n")
        code, out = run_cli({"checks.md": GOOD_CHECKS, "progress.md": bad})
        self.assertEqual(code, 1, out)
        self.assertIn("HPL-05", out)

    def test_real_next_action_forms_pass(self):
        for body in ("- Run step 2 retry test\n", "1. Run step 2 retry test\n", "- [ ] Run step 2 retry test\n"):
            with self.subTest(body=body):
                good = GOOD_PROGRESS.replace(self.NEXT, "## Next action\n" + body)
                code, out = run_cli({"checks.md": GOOD_CHECKS, "progress.md": good})
                self.assertEqual(code, 0, out)
        inline = GOOD_PROGRESS.replace(self.NEXT, "## Next action: run step 2 against the saved output\n")
        code, out = run_cli({"checks.md": GOOD_CHECKS, "progress.md": inline})
        self.assertEqual(code, 0, out)


if __name__ == "__main__":
    unittest.main()
