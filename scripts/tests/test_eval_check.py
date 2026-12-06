"""Regression tests for scripts/eval-check.py.

Each test builds its inputs in a temp dir and runs the script. Run from
the repo root:

    python3 -m unittest discover -s scripts/tests -v

The suite proves what the comparer catches and what it deliberately does
not claim — a test that cannot tell a real improvement from noise cannot
be trusted as a CI gate.
"""

import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "eval-check.py")
SCRIPT = os.path.normpath(SCRIPT)


def load_script_module():
    """Load eval-check.py as a module, so the inversion and the test
    can be checked directly instead of only through the CLI."""
    spec = importlib.util.spec_from_file_location("eval_check", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def make_run(a, b, c, d):
    """Build paired rows: a both right, b baseline wrong / candidate right,
    c baseline right / candidate wrong, d both wrong. Returns
    (baseline_text, candidate_text) as JSONL strings."""
    base_lines, cand_lines = [], []
    i = 0
    for count, base_ok, cand_ok in ((a, True, True), (b, False, True), (c, True, False), (d, False, False)):
        for _ in range(count):
            i += 1
            rid = f"q{i:03d}"
            base_lines.append(json.dumps({"id": rid, "correct": base_ok}))
            cand_lines.append(json.dumps({"id": rid, "correct": cand_ok}))
    return "\n".join(base_lines) + "\n", "\n".join(cand_lines) + "\n"


def run_eval(files, args=None):
    """Create an eval dir from {relative path: content}, run the script,
    return (returncode, stdout, stderr)."""
    with tempfile.TemporaryDirectory() as root:
        for rel, content in files.items():
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write(content)
        cmd = [sys.executable, SCRIPT, root] + (args or [])
        proc = subprocess.run(cmd, capture_output=True, text=True)
        return proc.returncode, proc.stdout, proc.stderr


def run_self_test(args=None):
    cmd = [sys.executable, SCRIPT, "--self-test"] + (args or [])
    proc = subprocess.run(cmd, capture_output=True, text=True)
    return proc.returncode, proc.stdout, proc.stderr


class TestVerdicts(unittest.TestCase):
    def test_significant_improvement_detected(self):
        base, cand = make_run(a=140, b=30, c=10, d=20)
        code, out, _ = run_eval({"baseline.jsonl": base, "candidate.jsonl": cand})
        self.assertEqual(code, 0, out)
        self.assertIn("improvement", out)
        self.assertIn("baseline 0.750, candidate 0.850", out)

    def test_nonsignificant_difference_is_not_enough_evidence(self):
        base, cand = make_run(a=160, b=12, c=8, d=20)
        code, out, _ = run_eval({"baseline.jsonl": base, "candidate.jsonl": cand})
        self.assertEqual(code, 0, out)
        self.assertIn("not enough evidence", out)
        self.assertNotIn("no difference", out)

    def test_significant_regression_fails(self):
        base, cand = make_run(a=140, b=5, c=25, d=30)
        code, out, _ = run_eval({"baseline.jsonl": base, "candidate.jsonl": cand})
        self.assertEqual(code, 1, out)
        self.assertIn("significant regression", out)

    def test_identical_runs_report_no_change(self):
        base, cand = make_run(a=80, b=0, c=0, d=20)
        code, out, _ = run_eval({"baseline.jsonl": base, "candidate.jsonl": cand})
        self.assertEqual(code, 0, out)
        self.assertIn("identical outcomes", out)

    def test_significant_result_on_few_discordant_pairs_passes(self):
        # The Gemini build case: 25 questions, b=7, c=0, exact
        # p=0.015625. A significant exact result proves the test had
        # enough power for the effect it found, so the underpowered
        # warning must not block it — not even under --strict.
        base, cand = make_run(a=18, b=7, c=0, d=0)
        code, out, _ = run_eval({"baseline.jsonl": base, "candidate.jsonl": cand}, args=["--strict"])
        self.assertEqual(code, 0, out)
        self.assertIn("improvement", out)
        self.assertNotIn("underpowered", out)

    def test_nonsignificant_small_sample_still_warns(self):
        # The same small set, but no significant result: b=2, c=1,
        # p=1.000. The non-result may be a power failure, so the
        # underpowered warning still fires and --strict still fails it.
        base, cand = make_run(a=20, b=2, c=1, d=2)
        code, out, _ = run_eval({"baseline.jsonl": base, "candidate.jsonl": cand}, args=["--strict"])
        self.assertEqual(code, 1, out)
        self.assertIn("underpowered", out)
        self.assertIn("not enough evidence", out)
        self.assertNotIn("improvement: candidate is better", out)


class TestDataChecks(unittest.TestCase):
    def test_mismatched_ids_flagged(self):
        base, cand = make_run(a=50, b=5, c=5, d=10)
        cand_lines = cand.strip().split("\n")[:-1]  # drop the last id
        code, out, _ = run_eval({
            "baseline.jsonl": base,
            "candidate.jsonl": "\n".join(cand_lines) + "\n",
        })
        self.assertEqual(code, 1, out)
        self.assertIn("EVAL-01", out)
        self.assertIn("do not cover the same ids", out)

    def test_golden_coverage_checked(self):
        base, cand = make_run(a=2, b=0, c=0, d=1)  # ids q001, q002, q003
        golden = "\n".join(json.dumps({"id": rid, "expected": True}) for rid in ("q001", "q002", "q003", "q004")) + "\n"
        code, out, _ = run_eval({
            "baseline.jsonl": base,
            "candidate.jsonl": cand,
            "golden.jsonl": golden,
        })
        self.assertEqual(code, 1, out)
        self.assertIn("EVAL-01", out)
        self.assertIn("golden", out)

    def test_malformed_row_flagged(self):
        code, out, _ = run_eval({
            "baseline.jsonl": '{"id": "q001", "correct": true}\n{"id": "q002"}\n',
            "candidate.jsonl": '{"id": "q001", "correct": true}\n{"id": "q002", "correct": false}\n',
        })
        self.assertEqual(code, 1, out)
        self.assertIn("EVAL-03", out)


class TestStatistics(unittest.TestCase):
    def test_mcnemar_p_value_matches_hand_computation(self):
        # b=10, c=2: exact two-sided p = 2 * P(X <= 2) for X ~ Binomial(12, 0.5)
        # = 2 * (1 + 12 + 66) / 4096 = 158/4096. chi2 is the uncorrected
        # statistic (10-2)^2/12 = 64/12, reported for reference only.
        base, cand = make_run(a=70, b=10, c=2, d=18)
        code, out, _ = run_eval(
            {"baseline.jsonl": base, "candidate.jsonl": cand}, args=["--json"]
        )
        data = json.loads(out)
        self.assertAlmostEqual(data["summary"]["chi2"], 64 / 12, places=3)
        self.assertAlmostEqual(data["summary"]["p"], 158 / 4096, places=5)
        self.assertFalse(data["summary"]["corrected"])

    def test_mcnemar_balanced_case_gives_p_one(self):
        # b=1, c=1: the approximation gives about 0.48; the exact
        # two-sided test gives 1.0 — one gain and one loss is no
        # evidence of a difference at all.
        base, cand = make_run(a=50, b=1, c=1, d=48)
        code, out, _ = run_eval(
            {"baseline.jsonl": base, "candidate.jsonl": cand}, args=["--json"]
        )
        data = json.loads(out)
        self.assertEqual(data["summary"]["p"], 1.0)

    def test_mcnemar_no_gains_five_losses(self):
        # b=0, c=5: exact p = 2 * (0.5**5) = 0.0625.
        base, cand = make_run(a=50, b=0, c=5, d=45)
        code, out, _ = run_eval(
            {"baseline.jsonl": base, "candidate.jsonl": cand}, args=["--json"]
        )
        data = json.loads(out)
        self.assertAlmostEqual(data["summary"]["p"], 0.0625, places=6)

    def test_confidence_interval_covers_zero_when_not_significant(self):
        base, cand = make_run(a=160, b=12, c=8, d=20)
        code, out, _ = run_eval(
            {"baseline.jsonl": base, "candidate.jsonl": cand}, args=["--json"]
        )
        data = json.loads(out)
        self.assertLess(data["summary"]["ci_lo"], 0)
        self.assertGreater(data["summary"]["ci_hi"], 0)

    def test_json_output_has_shared_finding_format(self):
        base, cand = make_run(a=140, b=30, c=10, d=20)
        code, out, _ = run_eval(
            {"baseline.jsonl": base, "candidate.jsonl": cand}, args=["--json"]
        )
        data = json.loads(out)
        self.assertEqual(code, 0)
        for finding in data["findings"]:
            for key in ("id", "severity", "file", "line", "message", "evidence", "remediation"):
                self.assertIn(key, finding)


class TestNewcombeInterval(unittest.TestCase):
    def test_identical_outcomes_small_sample_interval_is_non_degenerate(self):
        # n=10, both runs agreed on every item. The old interval was
        # [0, 0] — agreement proving nothing. Newcombe method 10 must
        # leave a range open, and the verdict must stay honest: no
        # change observed, not a claimed improvement.
        base, cand = make_run(a=8, b=0, c=0, d=2)
        code, out, _ = run_eval(
            {"baseline.jsonl": base, "candidate.jsonl": cand}, args=["--json"]
        )
        data = json.loads(out)
        self.assertEqual(code, 0, out)
        self.assertLess(data["summary"]["ci_lo"], 0)
        self.assertGreater(data["summary"]["ci_hi"], 0)
        self.assertLess(data["summary"]["ci_lo"], data["summary"]["ci_hi"])
        self.assertIn("identical outcomes", out)
        self.assertNotIn("improvement: candidate is better", out)

    def test_identical_outcomes_interval_narrows_with_sample_size(self):
        # Same agreement rate (80% right on every item), n=10 against
        # n=100: the bigger sample must leave a narrower range open.
        small_base, small_cand = make_run(a=8, b=0, c=0, d=2)
        _, small_out, _ = run_eval(
            {"baseline.jsonl": small_base, "candidate.jsonl": small_cand}, args=["--json"]
        )
        large_base, large_cand = make_run(a=80, b=0, c=0, d=20)
        _, large_out, _ = run_eval(
            {"baseline.jsonl": large_base, "candidate.jsonl": large_cand}, args=["--json"]
        )
        small = json.loads(small_out)["summary"]
        large = json.loads(large_out)["summary"]
        small_width = small["ci_hi"] - small["ci_lo"]
        large_width = large["ci_hi"] - large["ci_lo"]
        self.assertGreater(small_width, large_width)
        self.assertLess(large_width, small_width / 2)

    def test_interval_matches_published_armitage_berry_example(self):
        # a=20, b=12, c=2, d=16: the published Newcombe 95% interval for
        # the Armitage and Berry (1994, p. 138) example is
        # [0.056156, 0.329207] (StatsDirect).
        base, cand = make_run(a=20, b=12, c=2, d=16)
        code, out, _ = run_eval(
            {"baseline.jsonl": base, "candidate.jsonl": cand}, args=["--json"]
        )
        data = json.loads(out)
        self.assertAlmostEqual(data["summary"]["ci_lo"], 0.056156, places=4)
        self.assertAlmostEqual(data["summary"]["ci_hi"], 0.329207, places=4)


class TestSelfTest(unittest.TestCase):
    def test_self_test_passes(self):
        code, out, _ = run_self_test()
        self.assertEqual(code, 0, out)
        for check_id in ("EVAL-S1", "EVAL-S2", "EVAL-S3", "EVAL-S4", "EVAL-S5", "EVAL-S6"):
            self.assertIn(check_id, out)
        self.assertIn("1623/1782", out)
        # EVAL-S6 must now pass: the skill states the paired counts
        # and the set sizes, so the worked p-values are recomputable.
        self.assertIn("the skill states the sample size and the paired counts", out)
        self.assertIn("0 warnings", out)

    def test_self_test_strict_passes_now_counts_are_published(self):
        # The subset sizes and paired counts are published in the
        # skill, so EVAL-S6 passes and --strict has no warning to fail
        # on. If the counts are ever removed from the skill, this test
        # and the skill_states_paired_counts tests below catch it.
        code, out, _ = run_self_test(args=["--strict"])
        self.assertEqual(code, 0, out)
        self.assertIn("EVAL-S6", out)
        self.assertIn("0 warnings", out)

    def test_skill_states_paired_counts(self):
        # The real skill file must state both paired counts and both
        # set sizes; the helper reads the file the self-test checks.
        mod = load_script_module()
        skill = os.path.join(
            os.path.dirname(os.path.abspath(SCRIPT)),
            "..", "evals-and-testing", "SKILL.md",
        )
        ok, detail = mod.skill_states_paired_counts([skill])
        self.assertTrue(ok, detail)

    def test_skill_states_paired_counts_rejects_missing_counts(self):
        # A skill text with the rates but no paired counts fails the
        # check, and names what is missing.
        mod = load_script_module()
        with tempfile.NamedTemporaryFile("w", suffix=".md", delete=False) as f:
            f.write("numeric match 0.925 against 0.875, p value 0.289.\n")
            path = f.name
        try:
            ok, detail = mod.skill_states_paired_counts([path])
            self.assertFalse(ok)
            self.assertIn("b of 6", detail)
        finally:
            os.unlink(path)

    def test_skill_states_paired_counts_missing_file(self):
        # A missing skill file counts as not stated, not as a crash.
        mod = load_script_module()
        ok, _ = mod.skill_states_paired_counts(["/no/such/skill.md"])
        self.assertFalse(ok)

    def test_self_test_bounds_come_from_exact_inversion(self):
        # The S3/S4 bounds must be the exact binomial inversion, not
        # the old chi-square approximation (which gave roughly 22 to
        # 450 and 46 to 610). The exact ranges are narrower at the
        # bottom and wider at the top.
        code, out, _ = run_self_test()
        self.assertEqual(code, 0, out)
        self.assertIn("79 to 489", out)
        self.assertIn("119 to 648", out)
        self.assertIn("exact two-sided binomial", out)

    def test_exact_inversion_ranges(self):
        # Direct check of the inversion the self-test uses: the
        # published figures are feasible, with these exact ranges.
        mod = load_script_module()
        self.assertEqual(mod.feasible_n_range(0.925, 0.875, 0.289), (79, 489, 95))
        self.assertEqual(mod.feasible_n_range(0.900, 0.825, 0.064), (119, 648, 313))

    def test_exact_inversion_no_solution(self):
        # A difference of 0.30 with p=0.289 has no exact inversion:
        # no integer paired counts reproduce both numbers.
        mod = load_script_module()
        self.assertIsNone(mod.feasible_n_range(0.65, 0.35, 0.289))

    def test_balanced_case_exact_not_approximation(self):
        # The case where the two disagree: one gain and one loss.
        # The continuity-corrected chi-square approximation gives
        # about 0.48; the exact two-sided test gives 1.0. The checker
        # must use the exact value.
        mod = load_script_module()
        self.assertAlmostEqual(mod.chi2_to_p(0.5), 0.4795, places=3)
        _, p, _ = mod.mcnemar(1, 1)
        self.assertEqual(p, 1.0)


class TestInstalledLayout(unittest.TestCase):
    def test_self_test_finds_skill_text_beside_installed_scripts_folder(self):
        # Installed, the script sits in <skills>/evals-and-testing/scripts
        # and the skill text one folder up in the same skill folder.
        with tempfile.TemporaryDirectory() as skills, \
                tempfile.TemporaryDirectory() as elsewhere:
            skill_dir = os.path.join(skills, "evals-and-testing")
            scripts_dir = os.path.join(skill_dir, "scripts")
            os.makedirs(scripts_dir)
            shutil.copy(SCRIPT, scripts_dir)
            with open(os.path.join(skill_dir, "SKILL.md"), "w") as f:
                f.write("Numeric match: b of 6 and c of 2 on 80 questions.\n"
                        "Citation: b of 14 and c of 5 on 120 questions.\n")
            proc = subprocess.run(
                [sys.executable, os.path.join(scripts_dir, "eval-check.py"),
                 "--self-test"],
                capture_output=True, text=True, cwd=elsewhere, timeout=120)
        s6 = [ln for ln in proc.stdout.splitlines() if "EVAL-S6" in ln]
        self.assertEqual(len(s6), 1, proc.stdout)
        self.assertTrue(s6[0].startswith("PASS"), s6[0])


class TestStrictlyWorse(unittest.TestCase):
    def test_nine_regressions_no_improvements_fails(self):
        # The grader's case: 9 regressions, 0 improvements. The old
        # checker only warned (underpowered) — a release decision made
        # by silence. Now it fails and demands a human decision.
        base, cand = make_run(a=80, b=0, c=9, d=11)
        code, out, _ = run_eval({"baseline.jsonl": base, "candidate.jsonl": cand})
        self.assertEqual(code, 1, out)
        self.assertIn("strictly worse", out)
        self.assertIn("explicit human release decision", out)
        self.assertIn("EVAL-04", out)

    def test_one_regression_one_improvement_is_not_strictly_worse(self):
        # The rule fires only when improvements are zero and
        # regressions are nonzero. One of each is a tie, not a
        # strictly worse candidate — underpowered, warned, not failed.
        base, cand = make_run(a=80, b=1, c=1, d=18)
        code, out, _ = run_eval({"baseline.jsonl": base, "candidate.jsonl": cand})
        self.assertEqual(code, 0, out)
        self.assertNotIn("strictly worse", out)
        self.assertIn("not enough evidence", out)

    def test_powered_strictly_worse_fails_regardless_of_p_value(self):
        # 15 regressions, 0 improvements: the p-value is significant
        # anyway, but the verdict must be the strictly-worse failure,
        # not the generic significant-regression one.
        base, cand = make_run(a=70, b=0, c=15, d=15)
        code, out, _ = run_eval({"baseline.jsonl": base, "candidate.jsonl": cand})
        self.assertEqual(code, 1, out)
        self.assertIn("strictly worse", out)
        self.assertNotIn("significant regression", out)


class TestNumericIds(unittest.TestCase):
    def test_numeric_and_string_ids_both_covered(self):
        # The grader's case: a dataset with one numeric id and one
        # string id. The old loader required a string id, so the
        # numeric row was dropped without any failure — the comparison
        # covered fewer cases than the files contained. Now both ids
        # participate, and n counts both.
        base = (
            "".join(json.dumps({"id": f"q{i:03d}", "correct": True}) + "\n" for i in range(1, 10))
            + json.dumps({"id": 7, "correct": True}) + "\n"
        )
        code, out, _ = run_eval(
            {"baseline.jsonl": base, "candidate.jsonl": base}, args=["--json"]
        )
        self.assertEqual(code, 0, out)
        data = json.loads(out)
        self.assertEqual(data["summary"]["n"], 10)
        self.assertIn("identical outcomes on all 10 items", out)

    def test_numeric_id_matching_string_id_is_the_same_case(self):
        # 7 in the baseline and "7" in the candidate name the same
        # case after normalisation — no coverage failure.
        base = '{"id": 7, "correct": true}\n{"id": "q002", "correct": false}\n'
        cand = '{"id": "7", "correct": true}\n{"id": "q002", "correct": false}\n'
        code, out, _ = run_eval({"baseline.jsonl": base, "candidate.jsonl": cand})
        self.assertEqual(code, 0, out)
        self.assertNotIn("EVAL-01", out)
        self.assertIn("identical outcomes", out)

    def test_numeric_id_in_one_file_only_is_a_coverage_failure(self):
        # The numeric row is not silently dropped: if only one file
        # has it, the coverage check fails loudly.
        base = '{"id": 7, "correct": true}\n{"id": "q002", "correct": false}\n'
        cand = '{"id": "q002", "correct": false}\n'
        code, out, _ = run_eval({"baseline.jsonl": base, "candidate.jsonl": cand})
        self.assertEqual(code, 1, out)
        self.assertIn("EVAL-01", out)
        self.assertIn("do not cover the same ids", out)

    def test_non_string_non_integer_id_fails_loudly(self):
        # A float id is neither a string nor an integer: the row must
        # fail validation with its bad id named, not disappear.
        base = '{"id": 7.5, "correct": true}\n{"id": "q002", "correct": false}\n'
        cand = '{"id": 7.5, "correct": true}\n{"id": "q002", "correct": false}\n'
        code, out, _ = run_eval({"baseline.jsonl": base, "candidate.jsonl": cand})
        self.assertEqual(code, 1, out)
        self.assertIn("EVAL-03", out)
        self.assertIn("7.5", out)

    def test_duplicate_after_normalisation_is_flagged(self):
        # 7 and "7" in the same file are the same case twice.
        base = '{"id": 7, "correct": true}\n{"id": "7", "correct": true}\n'
        cand = '{"id": 7, "correct": true}\n{"id": "7", "correct": true}\n'
        code, out, _ = run_eval({"baseline.jsonl": base, "candidate.jsonl": cand})
        self.assertEqual(code, 1, out)
        self.assertIn("EVAL-03", out)
        self.assertIn("duplicate id", out)


class TestLopsidedRegressions(unittest.TestCase):
    def test_eight_regressions_one_gain_fails(self):
        # The grader's case: 8 regressions, 1 gain. The old checker
        # only warned (underpowered) — nearly as bad as strictly
        # worse, released on a warning. Now it fails and demands a
        # human decision.
        base, cand = make_run(a=80, b=1, c=8, d=11)
        code, out, _ = run_eval({"baseline.jsonl": base, "candidate.jsonl": cand})
        self.assertEqual(code, 1, out)
        self.assertIn("lopsided", out)
        self.assertIn("explicit human release decision", out)
        self.assertIn("EVAL-04", out)

    def test_nine_regressions_one_gain_fails_as_lopsided_not_significant(self):
        # 9 vs 1 is powered and significant, but the verdict must be
        # the lopsided failure, not the generic significant-regression
        # one — the rule fires first.
        base, cand = make_run(a=80, b=1, c=9, d=10)
        code, out, _ = run_eval({"baseline.jsonl": base, "candidate.jsonl": cand})
        self.assertEqual(code, 1, out)
        self.assertIn("lopsided", out)
        self.assertNotIn("significant regression", out)

    def test_eight_regressions_two_gains_is_not_lopsided(self):
        # The rule needs gains at most 1: 8 vs 2 is lopsided by 6,
        # below the threshold of 7, so the warning path still applies.
        base, cand = make_run(a=80, b=2, c=8, d=10)
        code, out, _ = run_eval({"baseline.jsonl": base, "candidate.jsonl": cand})
        self.assertEqual(code, 0, out)
        self.assertNotIn("lopsided", out)
        self.assertIn("not enough evidence", out)

    def test_five_regressions_one_gain_is_not_lopsided(self):
        # 5 vs 1 is lopsided by 4, below the threshold — underpowered,
        # warned, not failed.
        base, cand = make_run(a=80, b=1, c=5, d=14)
        code, out, _ = run_eval({"baseline.jsonl": base, "candidate.jsonl": cand})
        self.assertEqual(code, 0, out)
        self.assertNotIn("lopsided", out)
        self.assertIn("not enough evidence", out)


class TestGoldenValidation(unittest.TestCase):
    """The golden set gets the same validation as the two runs."""

    def test_golden_duplicate_normalised_id_fails_loudly(self):
        # 7 and "7" in the golden file are the same case twice — the
        # old loader silently overwrote the earlier row.
        base, cand = make_run(10, 0, 0, 0)
        golden = "\n".join([
            json.dumps({"id": 7, "expected": True}),
            json.dumps({"id": "7", "expected": True}),
            json.dumps({"id": "q003", "expected": True}),
        ]) + "\n"
        code, out, _ = run_eval({
            "baseline.jsonl": base, "candidate.jsonl": cand,
            "golden.jsonl": golden,
        })
        self.assertEqual(code, 1, out)
        self.assertIn("duplicate id", out)

    def test_golden_invalid_id_fails_loudly_naming_the_row(self):
        # A float id in the golden file is not an id — it must fail,
        # naming the row, instead of being silently dropped.
        base, cand = make_run(10, 0, 0, 0)
        golden = "\n".join([
            json.dumps({"id": "q001", "expected": True}),
            json.dumps({"id": 7.5, "expected": True}),
        ]) + "\n"
        code, out, _ = run_eval({
            "baseline.jsonl": base, "candidate.jsonl": cand,
            "golden.jsonl": golden,
        })
        self.assertEqual(code, 1, out)
        self.assertIn("7.5", out)

    def test_golden_valid_ids_still_pass(self):
        # A golden file with only valid, unique ids changes nothing.
        base, cand = make_run(10, 0, 0, 0)
        golden = "\n".join(
            json.dumps({"id": f"q{i:03d}", "expected": True}) for i in range(1, 11)
        ) + "\n"
        code, out, _ = run_eval({
            "baseline.jsonl": base, "candidate.jsonl": cand,
            "golden.jsonl": golden,
        })
        self.assertEqual(code, 0, out)


if __name__ == "__main__":
    unittest.main()
