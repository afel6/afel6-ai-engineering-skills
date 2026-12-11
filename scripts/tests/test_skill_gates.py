"""Tests for the quality-gate comparison used by .github/workflows/skill-quality-gates.yml.

The workflow runs three outside tools over the installed skills. agnix blocks
a merge on any error. SkillEvaluator and SkillSpector block on change only:
.github/skill-gates-known-failures.txt lists the skills that did not pass when
the gates were switched on, and .github/skill-gates-compare.py fails the step
when a skill outside that list fails or a skill on the list passes.

These tests run the comparison script and read the workflow and the list as
text. They do not run the three tools or GitHub Actions.
"""

import os
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", ".."))
COMPARE = os.path.join(REPO_ROOT, ".github", "skill-gates-compare.py")
KNOWN = os.path.join(REPO_ROOT, ".github", "skill-gates-known-failures.txt")
WORKFLOW = os.path.join(REPO_ROOT, ".github", "workflows", "skill-quality-gates.yml")
GATES = ("skillevaluator", "skillspector")


def run_compare(args, cwd=None):
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    return subprocess.run([sys.executable, COMPARE] + list(args), capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=60, cwd=cwd, env=env)


def read_known(path=KNOWN):
    rows = []
    with open(path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#"):
                rows.append(tuple(line.split()))
    return rows


class CompareTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.known = os.path.join(self.tmp.name, "known.txt")
        with open(self.known, "w", encoding="utf-8") as f:
            f.write("# a comment\n\nskillevaluator alpha\nskillevaluator beta\nskillspector alpha\n")

    def test_the_known_failures_and_nothing_else_pass_the_step(self):
        proc = run_compare(["skillevaluator", "beta", "alpha", "--known", self.known])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("2 known", proc.stdout)

    def test_a_new_failure_fails_the_step_and_is_named(self):
        proc = run_compare(["skillevaluator", "alpha", "beta", "gamma", "--known", self.known])
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("NEW failure: gamma", proc.stdout)
        self.assertNotIn("NEW failure: alpha", proc.stdout)

    def test_a_known_failure_that_now_passes_fails_the_step_until_its_line_is_removed(self):
        proc = run_compare(["skillevaluator", "alpha", "--known", self.known])
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("now passes: beta", proc.stdout)
        self.assertIn("skillevaluator beta", proc.stdout)

    def test_each_gate_has_its_own_list(self):
        self.assertEqual(run_compare(["skillspector", "alpha", "--known", self.known]).returncode, 0)
        proc = run_compare(["skillspector", "alpha", "beta", "--known", self.known])
        self.assertEqual(proc.returncode, 1)
        self.assertIn("NEW failure: beta", proc.stdout)

    def test_no_failures_at_all_passes_only_when_the_list_is_empty_for_that_gate(self):
        with open(self.known, "w", encoding="utf-8") as f:
            f.write("skillevaluator alpha\n")
        self.assertEqual(run_compare(["skillspector", "--known", self.known]).returncode, 0)
        self.assertEqual(run_compare(["skillevaluator", "--known", self.known]).returncode, 1)

    def test_the_log_of_a_new_failure_is_printed(self):
        with open(os.path.join(self.tmp.name, "se-gamma.txt"), "w", encoding="utf-8") as f:
            f.write("why gamma failed\n")
        with open(os.path.join(self.tmp.name, "se-alpha.txt"), "w", encoding="utf-8") as f:
            f.write("why alpha failed\n")
        proc = run_compare(["skillevaluator", "alpha", "beta", "gamma", "--known", self.known,
                            "--log", "se-{name}.txt"], cwd=self.tmp.name)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("why gamma failed", proc.stdout)
        self.assertNotIn("why alpha failed", proc.stdout)

    def test_unusable_input_exits_2(self):
        def unusable(args):
            proc = run_compare(args)
            self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
            self.assertIn("input unusable:", proc.stderr)

        unusable(["skillevaluator", "alpha", "--known", os.path.join(self.tmp.name, "nope.txt")])
        unusable(["othergate", "alpha", "--known", self.known])
        with open(self.known, "w", encoding="utf-8") as f:
            f.write("skillevaluator alpha extra-word\n")
        unusable(["skillevaluator", "alpha", "--known", self.known])
        with open(self.known, "w", encoding="utf-8") as f:
            f.write("skillevaluator alpha\nskillevaluator alpha\n")
        unusable(["skillevaluator", "alpha", "--known", self.known])


class CommittedListTest(unittest.TestCase):
    def test_every_row_names_a_gate_and_a_skill_folder_once_and_in_order(self):
        rows = read_known()
        self.assertTrue(rows, "the known-failures list has no rows")
        for row in rows:
            self.assertEqual(len(row), 2, "row is not 'gate skill': %r" % (row,))
            self.assertIn(row[0], GATES)
            self.assertTrue(os.path.isfile(os.path.join(REPO_ROOT, row[1], "SKILL.md")),
                            "%s is on the list but is not a skill folder" % row[1])
        self.assertEqual(len(rows), len(set(rows)), "a row appears twice")
        self.assertEqual(rows, sorted(rows), "rows are not sorted")


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        with open(WORKFLOW, "r", encoding="utf-8") as f:
            self.text = f.read()

    def test_no_gate_step_is_report_only(self):
        active = [line for line in self.text.splitlines() if not line.lstrip().startswith("#")]
        self.assertEqual([line for line in active if "continue-on-error" in line], [])

    def test_both_listed_gates_go_through_the_comparison_and_agnix_runs_alone(self):
        for gate in GATES:
            self.assertIn("python .github/skill-gates-compare.py %s" % gate, self.text)
        self.assertIn('run: agnix "$RUNNER_TEMP/skills"', self.text)


if __name__ == "__main__":
    unittest.main()
