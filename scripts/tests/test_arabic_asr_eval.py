"""Tests for scripts/arabic-asr-eval.py: normalisation, WER and CER,
ARV-01 to ARV-05, input handling, and the arabic-voice-interfaces docs.

The display checks ARV-06 to ARV-08 are in test_arabic_asr_eval_bidi.py.
Every expected value below is worked out by hand from the rule in the
script's docstring and references/eval-set-and-checker.md.
"""

import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from script_runs import RUN_TIMEOUT_SECONDS, stderr_lines

REPO_ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", ".."))
CHECKER = os.path.join(REPO_ROOT, "scripts", "arabic-asr-eval.py")
SKILL_DIR = os.path.join(REPO_ROOT, "arabic-voice-interfaces")
FORMAT_DOC = os.path.join(SKILL_DIR, "references", "eval-set-and-checker.md")

STD_NORM = {
    "nfkc": True, "strip_format_controls": True, "strip_diacritics": True,
    "strip_tatweel": True, "unify_alef": True, "alef_maqsura_to_ya": True,
    "ta_marbuta_to_ha": False, "hamza_carriers": False, "digits_to_western": True,
    "casefold": True, "strip_punctuation": True,
}
ALL_OFF = {k: False for k in STD_NORM}


def load_module():
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("arabic_asr_eval", CHECKER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def run_checker(args, env=None):
    return subprocess.run(
        [sys.executable, CHECKER] + args, capture_output=True, encoding="utf-8",
        errors="replace", timeout=RUN_TIMEOUT_SECONDS, cwd=tempfile.gettempdir(), env=env,
    )


class Case(unittest.TestCase):
    def tmpdir(self):
        d = tempfile.mkdtemp(prefix="arv-test-")
        self.addCleanup(shutil.rmtree, d, True)
        return d

    def write(self, name, content, folder=None):
        path = os.path.join(folder or self.tmpdir(), name)
        data = content if isinstance(content, bytes) else content.encode("utf-8")
        with open(path, "wb") as fh:
            fh.write(data)
        return path

    def pairs(self, rows, folder=None, name="pairs.jsonl"):
        text = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
        return self.write(name, text, folder)

    def config(self, cfg, folder=None):
        return self.write("config.json", json.dumps(cfg, ensure_ascii=False), folder)

    def run_json(self, rows, cfg=None, extra=()):
        folder = self.tmpdir()
        args = [self.pairs(rows, folder), "--json", *extra]
        if cfg is not None:
            args += ["--config", self.config(cfg, folder)]
        proc = run_checker(args)
        self.assertIn(proc.returncode, (0, 1), proc.stderr)
        return proc, json.loads(proc.stdout)

    def assert_exit2(self, args):
        proc = run_checker(args)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertEqual(len(stderr_lines(proc)), 1, proc.stderr)
        return proc


def ids(out, severity="FAIL"):
    return {f["id"] for f in out["findings"] if f["severity"] == severity}


def msgs(out, cid):
    return " | ".join(f["message"] for f in out["findings"] if f["id"] == cid)


class NormaliseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_module()

    def norm(self, text, **steps):
        return self.mod.normalise(text, steps)

    def test_diacritics_are_removed_not_turned_into_spaces(self):
        # A normaliser that replaces combining marks with a space splits the word into letters.
        self.assertEqual(self.norm("كَتَبَ", strip_diacritics=True), "كتب")
        self.assertEqual(self.norm("مُدَرِّسٌ", strip_diacritics=True), "مدرس")
        self.assertEqual(self.norm("هٰذا", strip_diacritics=True), "هذا")

    def test_canonical_composition_always_applies(self):
        decomposed = "\u0627\u0654\u062d\u0645\u062f"
        self.assertEqual(self.norm(decomposed), self.norm("أحمد"))
        self.assertEqual(self.norm(decomposed), "أحمد")

    def test_tatweel(self):
        self.assertEqual(self.norm("كـــتب", strip_tatweel=True), "كتب")
        self.assertEqual(self.norm("كـــتب"), "كـــتب")

    def test_unify_alef_maps_the_four_variants_only(self):
        self.assertEqual(self.norm("أ إ آ ٱ", unify_alef=True), "ا ا ا ا")
        self.assertEqual(self.norm("سؤال مسائل", unify_alef=True), "سؤال مسائل")

    def test_alef_maqsura_ta_marbuta_and_hamza_carriers(self):
        self.assertEqual(self.norm("على", alef_maqsura_to_ya=True), "علي")
        self.assertEqual(self.norm("مدرسة", ta_marbuta_to_ha=True), "مدرسه")
        self.assertEqual(self.norm("سؤال مسائل", hamza_carriers=True), "سوال مسايل")
        self.assertEqual(self.norm("مدرسة على"), "مدرسة على")

    def test_both_eastern_digit_sets_become_western(self):
        self.assertEqual(self.norm("٢٠٢٦ ۲۰۲۶", digits_to_western=True), "2026 2026")

    def test_arabic_punctuation_becomes_a_word_break(self):
        self.assertEqual(self.norm("نعم،لا؟ هذا.", strip_punctuation=True), "نعم لا هذا")

    def test_format_controls_and_presentation_forms(self):
        self.assertEqual(self.norm("\u200f\u0645\u0631\u062d\u0628\u0627\u2069\u061c", strip_format_controls=True), "\u0645\u0631\u062d\u0628\u0627")
        self.assertEqual(self.norm("ﻻ", nfkc=True), "لا")

    def test_casefold_and_whitespace(self):
        self.assertEqual(self.norm("  Email   OK ", casefold=True), "email ok")


class MetricTest(Case):
    def test_wer_and_cer_of_one_pair(self):
        _, out = self.run_json([{"ref": "كتب الولد", "hyp": "كتب الوالد"}], {"normalisation": STD_NORM})
        o = out["overall"]
        self.assertEqual((o["utterances"], o["ref_words"], o["word_edits"]), (1, 2, 1))
        self.assertAlmostEqual(o["wer"], 0.5)
        self.assertEqual((o["ref_chars"], o["char_edits"]), (9, 1))
        self.assertAlmostEqual(o["cer"], 1 / 9)

    def test_rates_are_pooled_over_the_set_not_averaged_per_pair(self):
        rows = [
            {"ref": "كتب الولد", "hyp": "كتب الوالد"},
            {"ref": "ذهب الولد للبيت اليوم", "hyp": "ذهب الولد للبيت اليوم"},
        ]
        _, out = self.run_json(rows, {"normalisation": STD_NORM})
        self.assertAlmostEqual(out["overall"]["wer"], 1 / 6)
        self.assertAlmostEqual(out["overall"]["cer"], 1 / 30)

    def test_normalisation_changes_the_score(self):
        rows = [{"ref": "كَتَبَ الوَلَدُ", "hyp": "كتب الولد"}]
        _, on = self.run_json(rows, {"normalisation": STD_NORM})
        self.assertEqual(on["overall"]["wer"], 0.0)
        _, off = self.run_json(rows, {"normalisation": ALL_OFF})
        self.assertAlmostEqual(off["overall"]["wer"], 1.0)
        self.assertAlmostEqual(off["overall"]["cer"], 6 / 15)
        self.assertFalse(any(off["normalisation"].values()))

    def test_closest_reference_is_scored(self):
        rows = [{"ref": ["إيميل", "email"], "hyp": "Email"},
                {"ref": ["كتب الولد الدرس", "كتب"], "hyp": "كتب"}]
        _, out = self.run_json(rows, {"normalisation": STD_NORM})
        o = out["overall"]
        self.assertEqual((o["word_edits"], o["ref_words"]), (0, 2))
        self.assertEqual(o["char_edits"], 0)

    def test_empty_hypothesis_and_empty_reference(self):
        _, out = self.run_json([{"ref": "كتب الولد", "hyp": ""}], {"normalisation": STD_NORM})
        self.assertAlmostEqual(out["overall"]["wer"], 1.0)
        self.assertAlmostEqual(out["overall"]["cer"], 1.0)
        rows = [{"ref": "", "hyp": "نعم"}, {"ref": "كتب الولد", "hyp": "كتب الولد"}]
        _, out = self.run_json(rows, {"normalisation": STD_NORM})
        self.assertAlmostEqual(out["overall"]["wer"], 1 / 2)
        self.assertAlmostEqual(out["overall"]["cer"], 3 / 9)

    def test_reference_with_no_words_gives_no_rate(self):
        _, out = self.run_json([{"ref": "،", "hyp": ""}], {"normalisation": STD_NORM})
        self.assertIsNone(out["overall"]["wer"])
        self.assertIsNone(out["overall"]["cer"])

    def test_each_slice_is_scored_on_its_own(self):
        rows = [
            {"ref": "كتب الولد", "hyp": "كتب الوالد", "slices": {"dialect": "gulf", "gender": "f"}},
            {"ref": "ذهب الولد للبيت اليوم", "hyp": "ذهب الولد للبيت اليوم",
             "slices": {"dialect": "egyptian", "gender": "f"}},
        ]
        _, out = self.run_json(rows, {"normalisation": STD_NORM})
        s = out["slices"]
        self.assertAlmostEqual(s["dialect=gulf"]["wer"], 0.5)
        self.assertEqual(s["dialect=egyptian"]["wer"], 0.0)
        self.assertEqual(s["gender=f"]["utterances"], 2)
        self.assertAlmostEqual(s["gender=f"]["wer"], 1 / 6)


class Arv01Test(Case):
    ROW = [{"ref": "كتب الولد", "hyp": "كتب الولد"}]

    def test_no_declared_normalisation_fails_and_still_reports_scores(self):
        proc, out = self.run_json(self.ROW)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("ARV-01", ids(out))
        self.assertIsNone(out["normalisation"])
        self.assertEqual(out["overall"]["wer"], 0.0)
        _, out = self.run_json(self.ROW, {"required_slices": {}})
        self.assertIn("ARV-01", ids(out))

    def test_all_steps_off_is_a_warning_that_strict_fails(self):
        proc, out = self.run_json(self.ROW, {"normalisation": ALL_OFF})
        self.assertEqual(proc.returncode, 0)
        self.assertIn("ARV-01", ids(out, "WARN"))
        proc, _ = self.run_json(self.ROW, {"normalisation": ALL_OFF}, ["--strict"])
        self.assertEqual(proc.returncode, 1)

    def test_undeclared_step_that_would_change_text_is_warned(self):
        rows = [{"ref": "كـتب الولد", "hyp": "كتب الولد"}]
        partial = {k: v for k, v in STD_NORM.items() if k != "strip_tatweel"}
        _, out = self.run_json(rows, {"normalisation": partial})
        self.assertIn("strip_tatweel", msgs(out, "ARV-01"))
        declared_off = dict(STD_NORM, strip_tatweel=False)
        _, out = self.run_json(rows, {"normalisation": declared_off})
        self.assertNotIn("strip_tatweel", msgs(out, "ARV-01"))

    def test_full_declaration_passes(self):
        proc, out = self.run_json(self.ROW, {"normalisation": STD_NORM})
        self.assertEqual(proc.returncode, 0, out["findings"])
        self.assertNotIn("ARV-01", ids(out) | ids(out, "WARN"))


class ReportedTest(Case):
    ROWS = [{"ref": "كتب الولد", "hyp": "كتب الوالد", "slices": {"dialect": "gulf"}}]

    def cfg(self, *claims, **extra):
        return dict({"normalisation": STD_NORM, "reported": list(claims)}, **extra)

    def test_arv02_claim_without_normalisation_fails(self):
        for norm in (None, "", "  ", "none", "Raw"):
            claim = {"slice": "overall", "metric": "wer", "value": 0.5}
            if norm is not None:
                claim["normalisation"] = norm
            _, out = self.run_json(self.ROWS, self.cfg(claim, {"slice": "overall", "metric": "cer",
                                                                "value": 1 / 9, "normalisation": "x"}))
            self.assertIn("ARV-02", ids(out), norm)

    def test_arv02_wer_without_cer_is_warned(self):
        claim = {"slice": "overall", "metric": "wer", "value": 0.5, "normalisation": "config v1"}
        proc, out = self.run_json(self.ROWS, self.cfg(claim))
        self.assertEqual(proc.returncode, 0)
        self.assertIn("ARV-02", ids(out, "WARN"))
        cer = {"slice": "overall", "metric": "cer", "value": 1 / 9, "normalisation": "config v1"}
        proc, out = self.run_json(self.ROWS, self.cfg(claim, cer))
        self.assertEqual(proc.returncode, 0, out["findings"])
        self.assertNotIn("ARV-02", ids(out) | ids(out, "WARN"))

    def test_arv03_claim_is_recomputed(self):
        good = {"slice": "dialect=gulf", "metric": "wer", "value": 0.503, "normalisation": "v1"}
        cer = {"slice": "dialect=gulf", "metric": "cer", "value": 0.111, "normalisation": "v1"}
        _, out = self.run_json(self.ROWS, self.cfg(good, cer))
        self.assertNotIn("ARV-03", ids(out))
        bad = dict(good, value=0.4)
        _, out = self.run_json(self.ROWS, self.cfg(bad, cer))
        self.assertIn("ARV-03", ids(out))
        _, out = self.run_json(self.ROWS, self.cfg(dict(good, value=0.52), cer, tolerance=0.05))
        self.assertNotIn("ARV-03", ids(out))

    def test_arv03_percent_written_as_fraction_is_named(self):
        claim = {"slice": "overall", "metric": "wer", "value": 50, "normalisation": "v1"}
        _, out = self.run_json(self.ROWS, self.cfg(claim))
        self.assertIn("ARV-03", ids(out))
        self.assertIn("fraction", msgs(out, "ARV-03"))

    def test_arv03_claim_for_a_slice_with_no_data_fails(self):
        claim = {"slice": "dialect=iraqi", "metric": "wer", "value": 0.2, "normalisation": "v1"}
        _, out = self.run_json(self.ROWS, self.cfg(claim))
        self.assertIn("ARV-03", ids(out))
        self.assertIn("dialect=iraqi", msgs(out, "ARV-03"))


class SliceTest(Case):
    def rows(self, *dialects):
        return [{"ref": "كتب الولد", "hyp": "كتب الولد", "slices": {"dialect": d}} for d in dialects]

    def test_arv04_missing_required_slice_fails(self):
        cfg = {"normalisation": STD_NORM, "required_slices": {"dialect": ["gulf", "maghrebi"]}}
        _, out = self.run_json(self.rows("gulf"), cfg)
        self.assertIn("ARV-04", ids(out))
        self.assertIn("dialect=maghrebi", msgs(out, "ARV-04"))
        proc, out = self.run_json(self.rows("gulf", "maghrebi"), cfg)
        self.assertEqual(proc.returncode, 0, out["findings"])

    def test_arv04_min_utterances(self):
        cfg = {"normalisation": STD_NORM, "required_slices": {"dialect": ["gulf"]}, "min_utterances": 3}
        _, out = self.run_json(self.rows("gulf", "gulf"), cfg)
        self.assertIn("ARV-04", ids(out))
        _, out = self.run_json(self.rows("gulf", "gulf", "gulf"), cfg)
        self.assertNotIn("ARV-04", ids(out))
        cfg["min_utterances"] = 10 ** 40
        _, out = self.run_json(self.rows("gulf"), cfg)
        self.assertIn("ARV-04", ids(out))

    def test_arv04_record_without_the_required_tag_is_warned(self):
        rows = self.rows("gulf") + [{"ref": "نعم", "hyp": "نعم"}]
        cfg = {"normalisation": STD_NORM, "required_slices": {"dialect": ["gulf"]}}
        proc, out = self.run_json(rows, cfg)
        self.assertEqual(proc.returncode, 0)
        self.assertIn("ARV-04", ids(out, "WARN"))

    def test_arv05_limit_boundary_and_override(self):
        rows = [{"ref": "كتب الولد", "hyp": "كتب الوالد", "slices": {"dialect": "gulf"}},
                {"ref": "كتب الولد", "hyp": "كتب الولد", "slices": {"dialect": "egyptian"}}]
        base = {"normalisation": STD_NORM, "required_slices": {"dialect": ["gulf", "egyptian"]}}
        _, out = self.run_json(rows, dict(base, limits={"max_wer": 0.4}))
        self.assertIn("ARV-05", ids(out))
        self.assertIn("dialect=gulf", msgs(out, "ARV-05"))
        self.assertNotIn("dialect=egyptian", msgs(out, "ARV-05"))
        proc, out = self.run_json(rows, dict(base, limits={"max_wer": 0.5}))
        self.assertEqual(proc.returncode, 0, out["findings"])
        cfg = dict(base, limits={"max_wer": 0.4}, slice_limits={"dialect=gulf": {"max_wer": 0.6}})
        _, out = self.run_json(rows, cfg)
        self.assertNotIn("ARV-05", ids(out))
        _, out = self.run_json(rows, dict(base, limits={"max_cer": 0.05}))
        self.assertIn("ARV-05", ids(out))

    def test_arv05_limited_slice_with_no_data_fails(self):
        cfg = {"normalisation": STD_NORM, "slice_limits": {"dialect=iraqi": {"max_wer": 0.3}}}
        _, out = self.run_json(self.rows("gulf"), cfg)
        self.assertIn("ARV-05", ids(out))

    def test_arv05_no_reference_words_cannot_meet_a_limit(self):
        cfg = {"normalisation": STD_NORM, "limits": {"max_wer": 0.3}}
        _, out = self.run_json([{"ref": "،", "hyp": ""}], cfg)
        self.assertIn("ARV-05", ids(out))


class InputTest(Case):
    def test_usage_and_missing_paths(self):
        self.assert_exit2([])
        self.assert_exit2([os.path.join(tempfile.gettempdir(), "no-such-arv-file.jsonl")])
        self.assert_exit2([self.tmpdir()])
        good = self.pairs([{"ref": "a", "hyp": "a"}])
        self.assert_exit2([good, "--config", os.path.join(self.tmpdir(), "missing.json")])
        self.assert_exit2([good, "--max-chars", "0"])

    def test_empty_blank_and_undecodable_files(self):
        self.assert_exit2([self.write("empty.jsonl", "")])
        self.assert_exit2([self.write("blank.jsonl", "\n  \n\n")])
        self.assert_exit2([self.write("bytes.jsonl", b'{"ref": "\xff\xfe", "hyp": ""}\n')])

    def test_byte_order_mark_is_accepted(self):
        folder = self.tmpdir()
        p = self.write("bom.jsonl", "\ufeff" + json.dumps({"ref": "\u0646\u0639\u0645", "hyp": "\u0646\u0639\u0645"}) + "\n", folder)
        proc = run_checker([p, "--config", self.config({"normalisation": STD_NORM}, folder)])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_malformed_lines_name_their_line(self):
        p = self.write("bad.jsonl", '{"ref": "a", "hyp": "a"}\n{not json\n')
        self.assertIn("line 2", self.assert_exit2([p]).stderr)
        self.assert_exit2([self.write("deep.jsonl", "[" * 100000 + "]" * 100000 + "\n")])
        self.assert_exit2([self.write("dup.jsonl", '{"ref": "a", "ref": "b", "hyp": "a"}\n')])
        self.assert_exit2([self.write("nan.jsonl", '{"ref": "a", "hyp": "a", "id": NaN}\n')])

    def test_wrong_types_and_missing_fields(self):
        bad_rows = [
            {"hyp": "a"}, {"ref": "a"}, {"ref": 5, "hyp": "a"}, {"ref": [], "hyp": "a"},
            {"ref": ["a", 3], "hyp": "a"}, {"ref": "a", "hyp": None}, {"ref": "a", "hyp": "a", "slices": ["x"]},
            {"ref": "a", "hyp": "a", "slices": {"dialect": 1}}, {"ref": "a", "hyp": "a", "slices": {"dialect": ""}},
            {"ref": "a", "hyp": "a", "slices": {"a=b": "x"}}, {"ref": "a", "hyp": "a", "id": True},
            {"ref": "a", "hyp": "a", "display": 7}, {"ref": "a", "hyp": "a", "display": "a", "display_dir": "up"},
            ["ref", "hyp"],
        ]
        for row in bad_rows:
            with self.subTest(row=row):
                self.assert_exit2([self.pairs([row])])

    def test_huge_integer_id_is_read(self):
        proc, out = self.run_json([{"id": 10 ** 40, "ref": "نعم", "hyp": "لا"}], {"normalisation": STD_NORM})
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(out["overall"]["word_edits"], 1)

    def test_bad_config_values(self):
        rows = [{"ref": "a", "hyp": "a"}]
        bad_configs = [
            [], {"normalisation": STD_NORM, "limit": {"max_wer": 0.3}},
            {"normalisation": dict(STD_NORM, stem=True)}, {"normalisation": dict(STD_NORM, casefold="yes")},
            {"normalisation": "standard"}, {"normalisation": STD_NORM, "limits": {"max_wer": True}},
            {"normalisation": STD_NORM, "limits": {"max_wer": -0.1}},
            {"normalisation": STD_NORM, "limits": {"max_ser": 0.1}},
            {"normalisation": STD_NORM, "slice_limits": {"gulf": {"max_wer": 0.3}}},
            {"normalisation": STD_NORM, "required_slices": {"dialect": []}},
            {"normalisation": STD_NORM, "required_slices": {"dialect": "gulf"}},
            {"normalisation": STD_NORM, "min_utterances": 0},
            {"normalisation": STD_NORM, "min_utterances": 2.5},
            {"normalisation": STD_NORM, "tolerance": -1},
            {"normalisation": STD_NORM, "reported": [{"slice": "overall", "metric": "ser", "value": 0.1,
                                                       "normalisation": "v1"}]},
            {"normalisation": STD_NORM, "reported": [{"slice": "overall", "metric": "wer", "value": "0.1",
                                                       "normalisation": "v1"}]},
            {"normalisation": STD_NORM, "reported": [{"slice": "overall", "metric": "wer", "value": 0.1,
                                                       "normalisation": 5}]},
        ]
        for cfg in bad_configs:
            with self.subTest(cfg=cfg):
                folder = self.tmpdir()
                self.assert_exit2([self.pairs(rows, folder), "--config", self.config(cfg, folder)])

    def test_numbers_a_float_cannot_hold_are_refused(self):
        folder = self.tmpdir()
        p = self.pairs([{"ref": "a", "hyp": "a"}], folder)
        for text in ('{"normalisation": {}, "limits": {"max_wer": 1e400}}',
                     '{"normalisation": {}, "limits": {"max_wer": Infinity}}',
                     '{"normalisation": {}, "reported": [{"slice": "overall", "metric": "wer", '
                     '"value": 1' + "0" * 400 + ', "normalisation": "v1"}]}'):
            with self.subTest(text=text[:60]):
                self.assert_exit2([p, "--config", self.write("c.json", text, folder)])

    def test_text_over_max_chars_is_refused(self):
        p = self.pairs([{"ref": "ب" * 60, "hyp": "ب"}])
        self.assertIn("--max-chars", self.assert_exit2([p, "--max-chars", "50"]).stderr)

    def test_arabic_file_name_and_text_on_a_cp1252_console(self):
        folder = self.tmpdir()
        p = self.pairs([{"ref": "كتب الولد", "hyp": "كتب", "slices": {"dialect": "خليجي"}}], folder, "تقييم.jsonl")
        cfg = self.config({"normalisation": STD_NORM, "required_slices": {"dialect": ["خليجي", "مصري"]}}, folder)
        env = dict(os.environ, PYTHONIOENCODING="cp1252")
        for extra in ([], ["--json"]):
            proc = run_checker([p, "--config", cfg, *extra], env=env)
            self.assertEqual(proc.returncode, 1, proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)
            self.assertIn("ARV-04", proc.stdout)

    def test_text_output_and_json_paths(self):
        folder = self.tmpdir()
        p = self.pairs([{"ref": "كتب الولد", "hyp": "كتب الوالد", "slices": {"dialect": "gulf"}}], folder)
        cfg = self.config({"normalisation": STD_NORM}, folder)
        proc = run_checker([p, "--config", cfg])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("WER 0.5000", proc.stdout)
        self.assertIn("dialect=gulf", proc.stdout)
        self.assertIn("arabic-asr-eval OK", proc.stdout)
        out = json.loads(run_checker([p, "--config", cfg, "--json"]).stdout)
        self.assertNotIn("\\", out["file"])
        self.assertIn("ARV-02", " ".join(out["not_run"]))
        finding = json.loads(run_checker([p, "--json"]).stdout)["findings"][0]
        self.assertEqual(set(finding), {"id", "severity", "file", "line", "message", "evidence", "remediation"})

    def test_self_test_is_one_counted_line(self):
        proc = run_checker(["--self-test"])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
        self.assertEqual(len(lines), 1, proc.stdout)
        m = re.search(r"(\d+)/(\d+)", lines[0])
        self.assertIsNotNone(m)
        self.assertEqual(m.group(1), m.group(2))
        self.assertGreaterEqual(int(m.group(1)), 10)


class DocsTest(unittest.TestCase):
    def read(self, *parts):
        with open(os.path.join(SKILL_DIR, *parts), encoding="utf-8") as fh:
            return fh.read()

    def test_skill_md_and_skill_yaml_agree(self):
        md = self.read("SKILL.md")
        yml = self.read("skill.yaml")
        name = re.search(r"^name: (.+)$", md, re.M).group(1).strip()
        desc = re.search(r'^description: "(.+)"$', md, re.M).group(1)
        self.assertEqual(name, "arabic-voice-interfaces")
        self.assertIn('name: "arabic-voice-interfaces"', yml)
        self.assertIn(f'description: "{desc}"', yml)
        self.assertLessEqual(len(desc), 400)
        self.assertTrue(desc.startswith("Use when"))
        self.assertIn("Not for", desc)
        self.assertIn('category: "Work and knowledge"', yml)
        self.assertIn("include_in_prompt: true", yml)

    def test_docs_name_exactly_the_scripts_check_ids(self):
        with open(CHECKER, encoding="utf-8") as fh:
            script_ids = set(re.findall(r"ARV-\d\d", fh.read()))
        self.assertGreaterEqual(len(script_ids), 8)
        with open(FORMAT_DOC, encoding="utf-8") as fh:
            doc_ids = set(re.findall(r"ARV-\d\d", fh.read()))
        self.assertEqual(doc_ids, script_ids)
        self.assertLessEqual(set(re.findall(r"ARV-\d\d", self.read("SKILL.md"))), script_ids)

    def test_skill_runs_the_script_from_the_skill_dir(self):
        md = self.read("SKILL.md")
        self.assertIn('python "${CLAUDE_SKILL_DIR}/scripts/arabic-asr-eval.py"', md)
        self.assertNotRegex(md, r"(?<!/)scripts/arabic-asr-eval\.py")


if __name__ == "__main__":
    unittest.main()
