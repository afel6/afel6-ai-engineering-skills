"""Regression tests for scripts/judge-eval.py.

Each test builds its inputs in a temp dir and runs the script, or loads
the script as a module and checks the pure functions directly. Run from
the repo root:

    python3 -m unittest discover -s scripts/tests -v

The suite proves the calibration gate catches an uncalibrated judge and
passes a calibrated one — a judge that grades length or its own model
must not be trusted with RAGAS scores.
"""

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "judge-eval.py")
SCRIPT = os.path.normpath(SCRIPT)


def load_script_module():
    """Load judge-eval.py as a module, so the statistics can be checked
    directly instead of only through the CLI."""
    spec = importlib.util.spec_from_file_location("judge_eval", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def make_rows(n_agree_a=26, n_agree_b=20, n_disagree=4, flip=0,
              longer_picked=25, longer_mode="alternate"):
    """Build a 50-row calibration split.

    Agreements and disagreements are balanced across verdicts so kappa
    is defined. flip rows have judge_swapped equal to judge (a position
    flip). longer_picked rows carry decisive word counts: with
    longer_mode "alternate" the longer side alternates, so the judge
    picks the longer answer about half the time; with "aligned" the
    longer side is always the judge's pick, so the judge grades length.
    Returns a JSONL string.
    """
    rows = []
    i = 0

    def add(human, judge, swapped=None, a_words=90, b_words=90,
            judge_model="model-x", a_model="model-x", b_model="model-y"):
        nonlocal i
        i += 1
        rows.append({
            "id": f"c{i:03d}", "human": human, "judge": judge,
            "judge_swapped": swapped if swapped is not None
            else {"a": "b", "b": "a", "tie": "tie"}[judge],
            "a_words": a_words, "b_words": b_words,
            "judge_model": judge_model, "a_model": a_model, "b_model": b_model,
        })

    # Agreements: judge matches the human.
    for _ in range(n_agree_a):
        add("a", "a")
    for _ in range(n_agree_b):
        add("b", "b")
    # Disagreements: half each way.
    for _ in range(n_disagree // 2):
        add("a", "b")
    for _ in range(n_disagree - n_disagree // 2):
        add("b", "a")
    # Position flips: the swapped verdict repeats the original instead
    # of mirroring it.
    for k in range(flip):
        rows[k]["judge_swapped"] = rows[k]["judge"]
    # Verbosity: give the first longer_picked rows decisive word counts.
    picked = 0
    for idx, row in enumerate(rows):
        if picked >= longer_picked:
            break
        if longer_mode == "aligned":
            longer = row["judge"]
        else:
            longer = "a" if idx % 2 == 0 else "b"
        if longer == "a":
            row["a_words"], row["b_words"] = 120, 90
        else:
            row["a_words"], row["b_words"] = 90, 120
        picked += 1
    return "\n".join(json.dumps(r) for r in rows) + "\n"


def run_judge(files, args=None):
    """Create a dir from {relative path: content}, run the script,
    return (returncode, stdout, stderr)."""
    with tempfile.TemporaryDirectory() as root:
        for rel, content in files.items():
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write(content)
        cmd = [sys.executable, SCRIPT, os.path.join(root, "calibration.jsonl")] + (args or [])
        proc = subprocess.run(cmd, capture_output=True, text=True)
        return proc.returncode, proc.stdout, proc.stderr


class TestKappa(unittest.TestCase):
    def test_kappa_matches_hand_computation(self):
        # 44 agreements of 50, margins 28/22 each side:
        # po 0.88, pe 0.5072, kappa 0.756.
        mod = load_script_module()
        pairs = ([("a", "a")] * 25 + [("b", "b")] * 19
                 + [("a", "b")] * 3 + [("b", "a")] * 3)
        kappa, po, pe, n = mod.cohen_kappa(pairs)
        self.assertAlmostEqual(po, 0.88)
        self.assertAlmostEqual(pe, 0.5072, places=4)
        self.assertAlmostEqual(kappa, 0.756, places=3)
        self.assertEqual(n, 50)

    def test_kappa_is_zero_at_chance_agreement(self):
        # Judge guesses "a" half the time, human says "a" half the
        # time, independently: kappa 0 even though raw agreement is 0.5.
        mod = load_script_module()
        pairs = ([("a", "a")] * 25 + [("a", "b")] * 25
                 + [("b", "a")] * 25 + [("b", "b")] * 25)
        kappa, po, _pe, _n = mod.cohen_kappa(pairs)
        self.assertAlmostEqual(po, 0.5)
        self.assertAlmostEqual(kappa, 0.0)

    def test_kappa_undefined_when_every_label_is_the_same(self):
        # Chance agreement is 1.0, so there is nothing to correct for.
        mod = load_script_module()
        self.assertIsNone(mod.cohen_kappa([("a", "a")] * 50))

    def test_kappa_interval_matches_hand_computation(self):
        # The 2x2 table [[20, 5], [5, 20]]: po 0.8, pe 0.5, kappa 0.6,
        # se = sqrt(0.8 * 0.2 / (50 * 0.5 ** 2)) = 0.113, and
        # kappa +/- 1.96 * se = 0.378 to 0.822.
        mod = load_script_module()
        pairs = ([("a", "a")] * 20 + [("a", "b")] * 5
                 + [("b", "a")] * 5 + [("b", "b")] * 20)
        kappa, po, pe, n = mod.cohen_kappa(pairs)
        low, high, se = mod.kappa_interval(kappa, po, pe, n)
        self.assertEqual(round(se, 3), 0.113)
        self.assertEqual(round(low, 3), 0.378)
        self.assertEqual(round(high, 3), 0.822)

    def test_kappa_interval_is_clipped_to_the_kappa_range(self):
        # kappa 0.96 with se 0.040 would reach 1.04; -0.96 would reach
        # -1.04. Kappa never leaves [-1, 1], so neither does its interval.
        mod = load_script_module()
        _low, high, _se = mod.kappa_interval(0.96, 0.98, 0.5, 50)
        self.assertEqual(high, 1.0)
        low, _high, _se = mod.kappa_interval(-0.96, 0.02, 0.5, 50)
        self.assertEqual(low, -1.0)

    def test_kappa_interval_undefined_when_chance_agreement_is_one(self):
        mod = load_script_module()
        self.assertIsNone(mod.kappa_interval(0.0, 1.0, 1.0, 50))

    def test_landis_koch_bands(self):
        mod = load_script_module()
        self.assertEqual(mod.landis_koch_label(0.756), "substantial")
        self.assertEqual(mod.landis_koch_label(0.9), "almost perfect")
        self.assertEqual(mod.landis_koch_label(0.3), "fair")
        self.assertEqual(mod.landis_koch_label(-0.1), "poor")


class TestBiases(unittest.TestCase):
    def test_flip_rate_counts_position_flips(self):
        mod = load_script_module()
        rows = [
            {"judge": "a", "judge_swapped": "b"},  # consistent
            {"judge": "a", "judge_swapped": "a"},  # flipped
            {"judge": "b", "judge_swapped": "a"},  # consistent
        ]
        rate, flipped, checked = mod.flip_rate(rows)
        self.assertEqual((flipped, checked), (1, 3))
        self.assertAlmostEqual(rate, 1 / 3)

    def test_flip_rate_skips_rows_without_a_swapped_verdict(self):
        mod = load_script_module()
        self.assertIsNone(mod.flip_rate([{"judge": "a"}]))

    def test_verbosity_win_rate_ignores_length_ties(self):
        mod = load_script_module()
        rows = [
            {"judge": "a", "a_words": 120, "b_words": 90},  # longer picked
            {"judge": "b", "a_words": 120, "b_words": 90},  # shorter picked
            {"judge": "a", "a_words": 100, "b_words": 100},  # tie, excluded
            {"judge": "tie", "a_words": 120, "b_words": 90},  # tie, excluded
        ]
        rate, longer, checked = mod.verbosity_win_rate(rows)
        self.assertEqual((longer, checked), (1, 2))
        self.assertAlmostEqual(rate, 0.5)

    def test_self_enhancement_gap(self):
        mod = load_script_module()
        rows = [
            # Own-model picks: judge agrees both times.
            {"human": "a", "judge": "a", "judge_model": "m1", "a_model": "m1", "b_model": "m2"},
            {"human": "b", "judge": "b", "judge_model": "m1", "a_model": "m2", "b_model": "m1"},
            # Other-model picks: judge agrees once of twice.
            {"human": "a", "judge": "a", "judge_model": "m1", "a_model": "m2", "b_model": "m3"},
            {"human": "a", "judge": "b", "judge_model": "m1", "a_model": "m2", "b_model": "m3"},
        ]
        gap, own, other, n_own, n_other = mod.self_enhancement_gap(rows)
        self.assertEqual((n_own, n_other), (2, 2))
        self.assertAlmostEqual(own, 1.0)
        self.assertAlmostEqual(other, 0.5)
        # g3 p97: the gap is other-pick agreement minus own-pick
        # agreement, so this judge (better on its own picks) is -0.5.
        # The old expectation of +0.5 pinned the reversed sign that let
        # a self-favouring judge pass JUDGE-04.
        self.assertAlmostEqual(gap, -0.5)

    def test_self_enhancement_gap_skips_without_model_labels(self):
        mod = load_script_module()
        self.assertIsNone(mod.self_enhancement_gap([{"human": "a", "judge": "a"}]))


class TestCalibrationGate(unittest.TestCase):
    def test_self_test_passes(self):
        code, out, _ = run_judge({}, args=["--self-test"])
        self.assertEqual(code, 0, out)
        self.assertIn("JUDGE-07", out)
        self.assertIn("kappa 0.838", out)
        self.assertIn("Calibrated: yes", out)

    def test_calibrated_split_passes(self):
        code, out, _ = run_judge({"calibration.jsonl": make_rows()})
        self.assertEqual(code, 0, out)
        self.assertIn("Calibrated: yes", out)

    def test_low_kappa_fails(self):
        # Judge agrees on only 26 of 50, with balanced margins:
        # kappa near zero, far below the 0.6 floor.
        rows = make_rows(n_agree_a=13, n_agree_b=13, n_disagree=24)
        code, out, _ = run_judge({"calibration.jsonl": rows})
        self.assertEqual(code, 1, out)
        self.assertIn("JUDGE-01", out)
        self.assertNotIn("WARN  JUDGE-01", out)
        self.assertIn("Calibrated: no", out)

    def test_same_label_everywhere_is_a_friendly_failure(self):
        # Every human and judge label is "a": chance agreement is 1.
        rows = make_rows(n_agree_a=50, n_agree_b=0, n_disagree=0)
        code, out, err = run_judge({"calibration.jsonl": rows})
        self.assertEqual(code, 1, out)
        self.assertIn("kappa is undefined", out)
        self.assertNotIn("Traceback", out + err)
        code, out, err = run_judge({"calibration.jsonl": rows}, args=["--json"])
        self.assertEqual(code, 1, out)
        self.assertNotIn("Traceback", out + err)
        summary = json.loads(out)["summary"]
        self.assertIsNone(summary["kappa_low"])
        self.assertIsNone(summary["kappa_high"])

    def test_position_bias_fails(self):
        # 10 of 50 verdicts flip when the order swaps: 0.20 over the
        # 0.10 ceiling. Kappa stays high, so only JUDGE-02 fails.
        rows = make_rows(flip=10)
        code, out, _ = run_judge({"calibration.jsonl": rows})
        self.assertEqual(code, 1, out)
        self.assertIn("JUDGE-02", out)

    def test_verbosity_bias_fails(self):
        # Judge picks the longer answer on 40 of 40 decisive rows.
        rows = make_rows(longer_picked=40, longer_mode="aligned")
        code, out, _ = run_judge({"calibration.jsonl": rows})
        self.assertEqual(code, 1, out)
        self.assertIn("JUDGE-03", out)

    def test_small_split_fails(self):
        # 10 items cannot calibrate a judge, however well they agree.
        rows = make_rows(n_agree_a=5, n_agree_b=5, n_disagree=0)
        code, out, _ = run_judge({"calibration.jsonl": rows})
        self.assertEqual(code, 1, out)
        self.assertIn("JUDGE-06", out)

    def test_missing_bias_fields_warn_but_do_not_fail(self):
        # Rows with no swapped verdicts and no word counts: kappa
        # passes, the bias checks warn, and the run still passes
        # without --strict — but the report says what was skipped.
        rows = []
        for i in range(50):
            human = "a" if i < 28 else "b"
            judge = human if i % 10 else ("b" if human == "a" else "a")
            rows.append({"id": f"c{i:03d}", "human": human, "judge": judge})
        content = "\n".join(json.dumps(r) for r in rows) + "\n"
        code, out, _ = run_judge({"calibration.jsonl": content})
        self.assertEqual(code, 0, out)
        self.assertIn("JUDGE-05", out)
        self.assertIn("skipped", out)

    def test_report_carries_the_kappa_interval(self):
        # [[20, 5], [5, 20]]: kappa 0.6, interval 0.378 to 0.822.
        rows = make_rows(n_agree_a=20, n_agree_b=20, n_disagree=10)
        code, out, _ = run_judge({"calibration.jsonl": rows},
                                 args=["--json", "--min-kappa", "0.3"])
        self.assertEqual(code, 0, out)
        summary = json.loads(out)["summary"]
        self.assertEqual(summary["kappa_low"], 0.378)
        self.assertEqual(summary["kappa_high"], 0.822)
        code, out, _ = run_judge({"calibration.jsonl": rows},
                                 args=["--min-kappa", "0.3"])
        self.assertIn("0.378 to 0.822", out)
        self.assertNotIn("WARN  JUDGE-01", out)

    def test_interval_below_the_floor_warns_and_fails_under_strict(self):
        # kappa 0.6 reaches a 0.5 floor, but the interval's low end
        # 0.378 does not: the split is too small to be sure.
        rows = make_rows(n_agree_a=20, n_agree_b=20, n_disagree=10)
        code, out, _ = run_judge({"calibration.jsonl": rows},
                                 args=["--min-kappa", "0.5"])
        self.assertEqual(code, 1, out)
        self.assertIn("WARN  JUDGE-01", out)
        self.assertIn("Calibrated: no", out)
        self.assertNotIn("JUDGE-07", out)
        code, out, _ = run_judge({"calibration.jsonl": rows},
                                 args=["--min-kappa", "0.5", "--json"])
        self.assertEqual(code, 1, out)
        self.assertIs(json.loads(out)["summary"]["calibrated"], False)
        code, out, _ = run_judge({"calibration.jsonl": rows},
                                 args=["--min-kappa", "0.5", "--strict"])
        self.assertEqual(code, 1, out)
        self.assertIn("WARN  JUDGE-01", out)

    def test_verbosity_remediation_keeps_answers_whole(self):
        rows = make_rows(longer_picked=40, longer_mode="aligned")
        code, out, _ = run_judge({"calibration.jsonl": rows}, args=["--json"])
        self.assertEqual(code, 1, out)
        finding = [f for f in json.loads(out)["findings"]
                   if f["id"] == "JUDGE-03"][0]
        self.assertEqual(
            finding["remediation"],
            "Add a length instruction to the judge rubric and recalibrate "
            "on a fresh split. Check for remaining length bias on "
            "length-matched pairs or with a regression on length "
            "difference. Do not truncate answers before scored judging; "
            "it changes what is scored.")

    def test_json_report_marks_calibrated(self):
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "calibration.jsonl")
            report = os.path.join(root, "judge-report.json")
            with open(path, "w") as f:
                f.write(make_rows())
            proc = subprocess.run(
                [sys.executable, SCRIPT, path, "--json", "--out", report],
                capture_output=True, text=True)
            self.assertEqual(proc.returncode, 0, proc.stdout)
            mod = load_script_module()
            loaded = mod.load_report(report)
            self.assertTrue(mod.judge_is_calibrated(loaded))
            self.assertEqual(loaded["n"], 50)
            self.assertAlmostEqual(loaded["kappa"], 0.838, places=3)

    def test_unjudged_report_is_not_calibrated(self):
        mod = load_script_module()
        self.assertFalse(mod.judge_is_calibrated(None))
        self.assertFalse(mod.judge_is_calibrated({"calibrated": False}))
        self.assertFalse(mod.judge_is_calibrated({"n": 50}))
        # A pre-0.25.1 or hand-edited report: calibrated true, but the
        # lower bound is under the report's own floor.
        self.assertFalse(mod.judge_is_calibrated(
            {"calibrated": True, "kappa_low": 0.561,
             "thresholds": {"min_kappa": 0.6}}))
        self.assertTrue(mod.judge_is_calibrated(
            {"calibrated": True, "kappa_low": 0.814,
             "thresholds": {"min_kappa": 0.6}}))
        self.assertIsNone(mod.load_report("/no/such/report.json"))


if __name__ == "__main__":
    unittest.main()
