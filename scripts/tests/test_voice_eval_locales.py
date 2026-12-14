"""Tests for the supported locales of scripts/voice-eval.py: the Arabic
profile and its normalisation steps, the generic profile for any other
language, and sets that mix languages (per-language rates, slices scoped
to one language, limits a language passes to its slices, and CER beside
WER for Arabic). English, the default, is in test_voice_eval.py.
"""

import os
import unittest

from test_voice_eval import Case, EN, ids, load_module, msgs, run_checker

AR_STD = {"nfkc": True, "strip_format_controls": True, "strip_diacritics": True, "strip_tatweel": True,
          "unify_alef": True, "alef_maqsura_to_ya": True, "ta_marbuta_to_ha": False, "hamza_carriers": False,
          "digits_to_western": True, "casefold": True, "split_digits": True, "strip_punctuation": True}
AR = {"default_lang": "ar", "normalisation": {"ar": "standard"}}
BOTH = {"normalisation": {"en": "standard", "ar": "standard"}}
EN_ROW = {"ref": "turn left now", "hyp": "turn right now", "lang": "en"}
AR_ROW = {"ref": "كتب الولد",
          "hyp": "كتب الوالد", "lang": "ar"}


class ArabicNormaliseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_module()

    def norm(self, text, **steps):
        return self.mod.normalise(text, steps)

    def test_diacritics_are_removed_not_turned_into_spaces(self):
        self.assertEqual(self.norm("كَتَبَ", strip_diacritics=True), "كتب")
        self.assertEqual(self.norm("مُدَرِّسٌ", strip_diacritics=True), "مدرس")
        self.assertEqual(self.norm("هٰذا", strip_diacritics=True), "هذا")

    def test_canonical_composition_always_applies(self):
        self.assertEqual(self.norm("أحمد"), "أحمد")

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

    def test_both_eastern_digit_sets_become_western_and_split(self):
        self.assertEqual(self.norm("٢٠٢٦ ۲۰۲۶", digits_to_western=True), "2026 2026")
        self.assertEqual(self.norm("٠٥٠", digits_to_western=True, split_digits=True), "0 5 0")

    def test_arabic_punctuation_becomes_a_word_break(self):
        self.assertEqual(self.norm("نعم،لا؟ هذا.", strip_punctuation=True), "نعم لا هذا")

    def test_format_controls_and_presentation_forms(self):
        text = "\u200fمرحبا\u2069\u061c"
        self.assertEqual(self.norm(text, strip_format_controls=True), "مرحبا")
        self.assertEqual(self.norm("ﻻ", nfkc=True), "لا")


class ArabicProfileTest(Case):
    def test_arabic_wer_and_cer_under_the_standard_preset(self):
        _, out = self.run_json([AR_ROW], AR)
        o = out["overall"]
        self.assertEqual((o["ref_words"], o["word_edits"], o["ref_chars"], o["char_edits"]), (2, 1, 9, 1))
        self.assertEqual(out["normalisation"]["ar"], {"profile": "ar", "steps": AR_STD})
        self.assertEqual(out["slices"]["lang=ar"]["utterances"], 1)

    def test_diacritics_and_spelling_variants_stop_counting_as_errors(self):
        rows = [{"ref": "كَتَبَ الوَلَدُ إلى المدرسة", "hyp": "كتب الولد الي المدرسة"}]
        _, on = self.run_json(rows, AR)
        self.assertEqual(on["overall"]["wer"], 0.0)
        _, off = self.run_json(rows, {"default_lang": "ar", "normalisation": {"ar": {k: False for k in AR_STD}}})
        self.assertAlmostEqual(off["overall"]["wer"], 3 / 4)

    def test_closest_reference_with_a_code_switched_word(self):
        _, out = self.run_json([{"ref": ["إيميل", "email"], "hyp": "Email"}], AR)
        self.assertEqual(out["overall"]["word_edits"], 0)

    def test_arabic_pairs_with_no_arabic_profile_fail_voi01(self):
        proc, out = self.run_json([dict(EN_ROW), dict(AR_ROW)], EN)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("language ar", msgs(out, "VOI-01"))
        self.assertNotIn("language en", msgs(out, "VOI-01"))

    def test_arabic_script_steps_are_in_every_profile_and_arabic_spelling_steps_only_in_arabic(self):
        folder = self.tmpdir()
        rows = self.pairs([AR_ROW], folder)
        for lang in ("en", "fr"):
            ok = self.config({"normalisation": {lang: {"unify_alef": True, "digits_to_western": True}}}, folder)
            self.assertIn(run_checker([rows, "--config", ok]).returncode, (0, 1), lang)
            bad = self.config({"normalisation": {lang: {"ta_marbuta_to_ha": True}}}, folder)
            self.assertEqual(run_checker([rows, "--config", bad]).returncode, 2, lang)
        _, out = self.run_json([AR_ROW], {"normalisation": {"ar": {"unify_alef": True}}})
        self.assertNotIn("VOI-01", ids(out))

    def test_arabic_words_and_digits_inside_english_speech_are_folded(self):
        rows = [{"ref": "send it to أحمد please", "hyp": "Send it to احمد please"},
                {"ref": "code 5 5", "hyp": "code ٥ ٥"}]
        proc, out = self.run_json(rows, EN)
        self.assertEqual(proc.returncode, 0, out["findings"])
        self.assertEqual(out["overall"]["word_edits"], 0)
        older = {s: True for s in ("nfkc", "strip_format_controls", "casefold", "drop_fillers",
                                   "expand_contractions", "numbers_to_digits", "split_digits", "strip_punctuation")}
        _, out = self.run_json(rows, {"normalisation": {"en": older}})
        self.assertEqual(out["overall"]["word_edits"], 3)
        self.assertIn("step unify_alef is not declared", msgs(out, "VOI-01"))
        self.assertIn("step digits_to_western is not declared", msgs(out, "VOI-01"))

    def test_arabic_file_name_and_text_on_a_cp1252_console(self):
        folder = self.tmpdir()
        p = self.pairs([dict(AR_ROW, slices={"dialect": "خليجي"})], folder, "تقييم.jsonl")
        cfg = self.config(dict(AR, required_slices={"dialect": ["خليجي", "مصري"]}), folder)
        env = dict(os.environ, PYTHONIOENCODING="cp1252")
        for extra in ([], ["--json"]):
            proc = run_checker([p, "--config", cfg, *extra], env=env)
            self.assertEqual(proc.returncode, 1, proc.stderr)
            self.assertNotIn("Traceback", proc.stderr)
            self.assertIn("VOI-04", proc.stdout)


class GenericProfileTest(Case):
    def test_any_other_language_gets_the_generic_profile(self):
        rows = [{"ref": "Bonjour, Madame", "hyp": "bonjour madame", "lang": "fr-CA"}]
        proc, out = self.run_json(rows, {"normalisation": {"fr": "standard"}})
        self.assertEqual(proc.returncode, 0, out["findings"])
        self.assertEqual(out["overall"]["wer"], 0.0)
        steps = {s: True for s in ("nfkc", "strip_format_controls", "digits_to_western", "casefold",
                                   "split_digits", "strip_punctuation")}
        steps.update(dict.fromkeys(("strip_diacritics", "strip_tatweel", "unify_alef", "alef_maqsura_to_ya"), False))
        self.assertEqual(out["normalisation"]["fr"], {"profile": "generic", "steps": steps})

    def test_default_language_from_the_config(self):
        _, out = self.run_json([{"ref": "Hola", "hyp": "hola"}], {"default_lang": "es", "normalisation": {"es": "standard"}})
        self.assertEqual(out["default_lang"], "es")
        self.assertEqual(out["slices"]["lang=es"]["wer"], 0.0)


class MixedLanguageTest(Case):
    def test_rates_per_language_and_per_language_slice(self):
        rows = [dict(EN_ROW, slices={"channel": "pstn"}), dict(AR_ROW, slices={"channel": "pstn"})]
        _, out = self.run_json(rows, BOTH)
        s = out["slices"]
        self.assertAlmostEqual(s["lang=en"]["wer"], 1 / 3)
        self.assertAlmostEqual(s["lang=ar"]["cer"], 1 / 9)
        self.assertAlmostEqual(out["overall"]["wer"], 2 / 5)
        self.assertAlmostEqual(out["overall"]["cer"], 5 / 22)
        self.assertAlmostEqual(s["channel=pstn"]["wer"], 2 / 5)
        self.assertAlmostEqual(s["lang=ar/channel=pstn"]["wer"], 1 / 2)
        self.assertEqual(s["channel=pstn"]["langs"], ["ar", "en"])

    def test_one_language_set_lists_no_scoped_slices(self):
        _, out = self.run_json([dict(EN_ROW, slices={"channel": "pstn"})], EN)
        self.assertFalse([k for k in out["slices"] if "/" in k])

    def test_scoped_required_slices_count_only_that_language(self):
        rows = [dict(EN_ROW), dict(AR_ROW, slices={"dialect": "gulf"})]
        cfg = dict(BOTH, required_slices={"lang=ar/dialect": ["gulf", "egyptian"]})
        _, out = self.run_json(rows, cfg)
        self.assertIn("lang=ar/dialect=egyptian", msgs(out, "VOI-04"))
        self.assertNotIn("lang=ar/dialect=gulf", msgs(out, "VOI-04"))
        self.assertNotIn("VOI-04", ids(out, "WARN"))
        _, out = self.run_json(rows, dict(BOTH, required_slices={"dialect": ["gulf"]}))
        self.assertIn("VOI-04", ids(out, "WARN"))

    def test_a_language_limit_applies_to_its_scoped_slices(self):
        rows = [dict(EN_ROW, ref="go home", hyp="go home"), dict(AR_ROW, slices={"dialect": "gulf"})]
        base = dict(BOTH, required_slices={"lang=ar/dialect": ["gulf"]}, limits={"max_wer": 0.3})
        _, out = self.run_json(rows, base)
        self.assertIn("lang=ar/dialect=gulf", msgs(out, "VOI-05"))
        proc, out = self.run_json(rows, dict(base, slice_limits={"lang=ar": {"max_wer": 0.6}}))
        self.assertEqual(proc.returncode, 0, out["findings"])
        tighter = {"lang=ar": {"max_wer": 0.6}, "lang=ar/dialect=gulf": {"max_wer": 0.4}}
        _, out = self.run_json(rows, dict(base, slice_limits=tighter))
        self.assertIn("lang=ar/dialect=gulf", msgs(out, "VOI-05"))

    def test_voi02_wer_without_cer_is_warned_only_where_arabic_is_scored(self):
        def claim(slice_, metric, value):
            return {"slice": slice_, "metric": metric, "value": value, "normalisation": "standard"}
        rows = [dict(EN_ROW), dict(AR_ROW)]
        _, out = self.run_json(rows, dict(BOTH, reported=[claim("lang=en", "wer", 1 / 3)]))
        self.assertEqual(out["findings"], [])
        _, out = self.run_json(rows, dict(BOTH, reported=[claim("lang=ar", "wer", 0.5), claim("overall", "wer", 0.4)]))
        self.assertIn("lang=ar", msgs(out, "VOI-02"))
        self.assertIn("overall", msgs(out, "VOI-02"))
        self.assertEqual(ids(out, "WARN"), {"VOI-02"})
        claims = [claim("lang=ar", "wer", 0.5), claim("lang=ar", "cer", 1 / 9)]
        _, out = self.run_json(rows, dict(BOTH, reported=claims))
        self.assertEqual(out["findings"], [])

    def test_text_output_names_each_language_profile(self):
        folder = self.tmpdir()
        p = self.pairs([EN_ROW, AR_ROW], folder)
        proc = run_checker([p, "--config", self.config(BOTH, folder)])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertRegex(proc.stdout, r"normalisation ar .*unify_alef")
        self.assertRegex(proc.stdout, r"normalisation en .*expand_contractions")


if __name__ == "__main__":
    unittest.main()
