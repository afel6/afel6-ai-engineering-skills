"""Tests for scripts/voice-eval.py: the English profile (the default),
WER and CER, VOI-01 to VOI-05, input handling, and the voice-interfaces docs.

Other locales (Arabic, the generic profile, mixed-language sets) are in
test_voice_eval_locales.py, the display checks VOI-06 to VOI-08 in
test_voice_eval_bidi.py and the latency budget VOI-09 in
test_voice_eval_latency.py. Every expected value below is worked out by
hand from the rules in the skill's references/eval-set-and-checker.md
and references/asr-and-normalisation.md.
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

from script_runs import RUN_TIMEOUT_SECONDS, run_alone, stderr_lines

REPO_ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", ".."))
CHECKER = os.path.join(REPO_ROOT, "scripts", "voice-eval.py")
TEXT_MODULE = os.path.join(REPO_ROOT, "scripts", "voice_text.py")
SKILL_DIR = os.path.join(REPO_ROOT, "voice-interfaces")
FORMAT_DOC = os.path.join(SKILL_DIR, "references", "eval-set-and-checker.md")

EN_STEPS = ("nfkc", "strip_format_controls", "strip_diacritics", "strip_tatweel", "unify_alef",
            "alef_maqsura_to_ya", "digits_to_western", "casefold", "drop_fillers", "expand_contractions",
            "numbers_to_digits", "split_digits", "strip_punctuation")
EN = {"normalisation": {"en": "standard"}}
EN_OFF = {"normalisation": {"en": {s: False for s in EN_STEPS}}}


def load_module():
    sys.dont_write_bytecode = True
    spec = importlib.util.spec_from_file_location("voice_eval", CHECKER)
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
        d = tempfile.mkdtemp(prefix="voi-test-")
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


class EnglishNormaliseTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_module()

    def norm(self, text, *steps):
        return self.mod.normalise(text, {s: True for s in steps})

    def std(self, text):
        return self.norm(text, *EN_STEPS)

    def test_casefold_punctuation_and_whitespace(self):
        self.assertEqual(self.norm("  Hello,   World! ", "casefold", "strip_punctuation"), "hello world")
        self.assertEqual(self.norm("Hello, World!"), "Hello, World!")

    def test_contractions_follow_the_declared_table(self):
        text = "I can't, won't; you're it's let's we'd they'll I've I'm don't"
        self.assertEqual(self.norm(text, "casefold", "expand_contractions", "strip_punctuation"),
                         "i can not will not you are it is let us we would they will i have i am do not")
        self.assertEqual(self.norm("don’t", "expand_contractions"), "do not")

    def test_spelled_numbers_become_digits(self):
        cases = {"twenty-five": "25", "one hundred and five": "105", "two thousand twenty six": "2026",
                 "1,000 people": "1000 people", "one two three": "1 2 3", "nineteen eighty four": "19 84",
                 "twenty five hundred": "2500", "one and two": "1 and 2", "a thousand": "a 1000",
                 "three million four hundred thousand": "3400000", "someone often": "someone often",
                 "two thousand five million": "2000 5000000", "one thousand two thousand": "1000 2000"}
        for text, want in cases.items():
            with self.subTest(text=text):
                self.assertEqual(self.norm(text, "casefold", "numbers_to_digits", "strip_punctuation"), want)
        self.assertEqual(self.norm("Twenty Five", "numbers_to_digits"), "25")

    def test_number_words_are_matched_in_ascii_letters_only(self):
        # Unicode case matching would read dotless ı, long ſ and dotted İ as i, s and i
        self.assertEqual(self.norm("sıx ſix", "numbers_to_digits"), "sıx ſix")
        self.assertEqual(self.norm("six sıx fİve ſeven", "numbers_to_digits"), "6 sıx fİve ſeven")

    def test_digits_are_split_so_every_number_format_compares_digit_by_digit(self):
        self.assertEqual(self.norm("555-1212", "split_digits", "strip_punctuation"), "5 5 5 1 2 1 2")
        self.assertEqual(self.std("five five five one two one two"), "5 5 5 1 2 1 2")
        self.assertEqual(self.std("twenty twenty six"), self.std("2026"))
        self.assertEqual(self.std("2026"), "2 0 2 6")

    def test_fillers_are_whole_words_only(self):
        self.assertEqual(self.std("Um, I uh want hmm that umbrella"), "i want that umbrella")

    def test_standard_english_profile_end_to_end(self):
        self.assertEqual(self.std("Um, I'd like Twenty-Five apples."), "i would like 2 5 apples")


class EnglishMetricTest(Case):
    def test_wer_and_cer_of_one_pair(self):
        _, out = self.run_json([{"ref": "turn left now", "hyp": "turn right now"}], EN)
        o = out["overall"]
        self.assertEqual((o["utterances"], o["ref_words"], o["word_edits"]), (1, 3, 1))
        self.assertAlmostEqual(o["wer"], 1 / 3)
        self.assertEqual((o["ref_chars"], o["char_edits"]), (13, 4))
        self.assertAlmostEqual(o["cer"], 4 / 13)

    def test_a_look_alike_letter_in_a_number_word_is_one_word_edit(self):
        proc, out = self.run_json([{"ref": "six apples", "hyp": "sıx apples"}], EN)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(out["overall"]["word_edits"], 1)

    def test_rates_are_pooled_over_the_set_not_averaged_per_pair(self):
        rows = [{"ref": "turn left now", "hyp": "turn right now"}, {"ref": "go home", "hyp": "go home"}]
        _, out = self.run_json(rows, EN)
        self.assertAlmostEqual(out["overall"]["wer"], 1 / 5)
        self.assertAlmostEqual(out["overall"]["cer"], 4 / 20)

    def test_the_english_normaliser_changes_the_score(self):
        rows = [{"ref": "I can't pay twenty-five dollars.", "hyp": "I can not pay 25 dollars"}]
        _, on = self.run_json(rows, EN)
        self.assertEqual(on["overall"]["wer"], 0.0)
        self.assertEqual(on["normalisation"]["en"]["profile"], "en")
        self.assertEqual(on["normalisation"]["en"]["steps"], {s: True for s in EN_STEPS})
        _, off = self.run_json(rows, EN_OFF)
        self.assertAlmostEqual(off["overall"]["wer"], 4 / 5)

    def test_language_defaults_to_english(self):
        _, out = self.run_json([{"ref": "yes", "hyp": "yes"}], EN)
        self.assertEqual(out["default_lang"], "en")
        self.assertEqual(out["slices"]["lang=en"]["utterances"], 1)

    def test_closest_reference_is_scored(self):
        rows = [{"ref": ["email me", "e-mail me"], "hyp": "Email me"}]
        _, out = self.run_json(rows, EN)
        self.assertEqual((out["overall"]["word_edits"], out["overall"]["char_edits"]), (0, 0))

    def test_empty_hypothesis_and_empty_reference(self):
        _, out = self.run_json([{"ref": "go home", "hyp": ""}], EN)
        self.assertAlmostEqual(out["overall"]["wer"], 1.0)
        self.assertAlmostEqual(out["overall"]["cer"], 1.0)
        _, out = self.run_json([{"ref": "", "hyp": "yes"}, {"ref": "go home", "hyp": "go home"}], EN)
        self.assertAlmostEqual(out["overall"]["wer"], 1 / 2)
        self.assertAlmostEqual(out["overall"]["cer"], 3 / 7)

    def test_reference_with_no_words_gives_no_rate(self):
        _, out = self.run_json([{"ref": "um...", "hyp": ""}], EN)
        self.assertIsNone(out["overall"]["wer"])
        self.assertIsNone(out["overall"]["cer"])

    def test_each_slice_is_scored_on_its_own(self):
        rows = [{"ref": "turn left now", "hyp": "turn right now", "slices": {"accent": "indian", "channel": "pstn"}},
                {"ref": "go home", "hyp": "go home", "slices": {"accent": "scottish", "channel": "pstn"}}]
        _, out = self.run_json(rows, EN)
        s = out["slices"]
        self.assertAlmostEqual(s["accent=indian"]["wer"], 1 / 3)
        self.assertEqual(s["accent=scottish"]["wer"], 0.0)
        self.assertEqual(s["channel=pstn"]["utterances"], 2)
        self.assertAlmostEqual(s["channel=pstn"]["wer"], 1 / 5)


class Voi01Test(Case):
    ROW = [{"ref": "Hello there", "hyp": "hello there"}]

    def test_no_declared_normalisation_fails_and_still_reports_raw_scores(self):
        proc, out = self.run_json(self.ROW)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("VOI-01", ids(out))
        self.assertIsNone(out["normalisation"])
        self.assertAlmostEqual(out["overall"]["wer"], 1 / 2)
        _, out = self.run_json(self.ROW, {"required_slices": {}})
        self.assertIn("VOI-01", ids(out))

    def test_all_steps_off_is_a_warning_that_strict_fails(self):
        proc, out = self.run_json(self.ROW, EN_OFF)
        self.assertEqual(proc.returncode, 0)
        self.assertIn("VOI-01", ids(out, "WARN"))
        proc, out = self.run_json(self.ROW, EN_OFF, ["--strict"])
        self.assertEqual(proc.returncode, 1)
        self.assertEqual((out["failed"], out["warnings"]), (0, 1))

    def test_undeclared_step_that_would_change_text_is_warned(self):
        _, out = self.run_json(self.ROW, {"normalisation": {"en": {"nfkc": True}}})
        self.assertIn("casefold", msgs(out, "VOI-01"))
        self.assertNotIn("split_digits", msgs(out, "VOI-01"))
        _, out = self.run_json(self.ROW, {"normalisation": {"en": {"nfkc": True, "casefold": False}}})
        self.assertNotIn("casefold", msgs(out, "VOI-01"))

    def test_a_tagged_language_with_no_profile_fails(self):
        rows = self.ROW + [{"ref": "Bonjour", "hyp": "bonjour", "lang": "fr"}]
        proc, out = self.run_json(rows, EN)
        self.assertEqual(proc.returncode, 1)
        self.assertIn("VOI-01", ids(out))
        self.assertIn("language fr", msgs(out, "VOI-01"))
        self.assertEqual(out["slices"]["lang=fr"]["word_edits"], 1)

    def test_standard_english_declaration_passes(self):
        proc, out = self.run_json(self.ROW, EN)
        self.assertEqual(proc.returncode, 0, out["findings"])
        self.assertEqual(out["findings"], [])


class ReportedTest(Case):
    ROWS = [{"ref": "turn left now", "hyp": "turn right now", "slices": {"accent": "indian"}}]

    def cfg(self, *claims, **extra):
        return dict(EN, reported=list(claims), **extra)

    def test_voi02_claim_without_normalisation_fails(self):
        for norm in (None, "", "  ", "none", "Raw"):
            claim = {"slice": "overall", "metric": "wer", "value": 1 / 3}
            if norm is not None:
                claim["normalisation"] = norm
            _, out = self.run_json(self.ROWS, self.cfg(claim))
            self.assertIn("VOI-02", ids(out), norm)

    def test_voi02_english_wer_needs_no_cer_beside_it(self):
        claim = {"slice": "overall", "metric": "wer", "value": 1 / 3, "normalisation": "en standard"}
        proc, out = self.run_json(self.ROWS, self.cfg(claim))
        self.assertEqual(proc.returncode, 0, out["findings"])
        self.assertEqual(out["findings"], [])

    def test_voi03_claim_is_recomputed(self):
        good = {"slice": "accent=indian", "metric": "wer", "value": 0.336, "normalisation": "v1"}
        _, out = self.run_json(self.ROWS, self.cfg(good))
        self.assertNotIn("VOI-03", ids(out))
        _, out = self.run_json(self.ROWS, self.cfg(dict(good, value=0.25)))
        self.assertIn("VOI-03", ids(out))
        _, out = self.run_json(self.ROWS, self.cfg(dict(good, value=0.36), tolerance=0.05))
        self.assertNotIn("VOI-03", ids(out))

    def test_voi03_percent_written_as_fraction_is_named(self):
        claim = {"slice": "overall", "metric": "cer", "value": 400 / 13, "normalisation": "v1"}
        _, out = self.run_json(self.ROWS, self.cfg(claim))
        self.assertIn("VOI-03", ids(out))
        self.assertIn("fraction", msgs(out, "VOI-03"))

    def test_voi03_claim_for_a_slice_with_no_data_fails(self):
        claim = {"slice": "accent=welsh", "metric": "wer", "value": 0.2, "normalisation": "v1"}
        _, out = self.run_json(self.ROWS, self.cfg(claim))
        self.assertIn("accent=welsh", msgs(out, "VOI-03"))


class SliceTest(Case):
    def rows(self, *accents):
        return [{"ref": "go home", "hyp": "go home", "slices": {"accent": a}} for a in accents]

    def test_voi04_missing_required_slice_fails(self):
        cfg = dict(EN, required_slices={"accent": ["us", "nigerian"]})
        _, out = self.run_json(self.rows("us"), cfg)
        self.assertIn("accent=nigerian", msgs(out, "VOI-04"))
        proc, out = self.run_json(self.rows("us", "nigerian"), cfg)
        self.assertEqual(proc.returncode, 0, out["findings"])

    def test_voi04_min_utterances(self):
        cfg = dict(EN, required_slices={"accent": ["us"]}, min_utterances=3)
        _, out = self.run_json(self.rows("us", "us"), cfg)
        self.assertIn("VOI-04", ids(out))
        _, out = self.run_json(self.rows("us", "us", "us"), cfg)
        self.assertNotIn("VOI-04", ids(out))
        _, out = self.run_json(self.rows("us"), dict(cfg, min_utterances=10 ** 40))
        self.assertIn("VOI-04", ids(out))

    def test_voi04_pair_without_the_required_tag_is_warned(self):
        rows = self.rows("us") + [{"ref": "yes", "hyp": "yes"}]
        proc, out = self.run_json(rows, dict(EN, required_slices={"accent": ["us"]}))
        self.assertEqual(proc.returncode, 0)
        self.assertIn("VOI-04", ids(out, "WARN"))

    def test_voi04_language_is_a_required_dimension(self):
        _, out = self.run_json(self.rows("us"), dict(EN, required_slices={"lang": ["en", "es"]}))
        self.assertIn("lang=es", msgs(out, "VOI-04"))
        self.assertNotIn("VOI-04", ids(out, "WARN"))

    def test_voi05_limit_boundary_and_override(self):
        rows = [{"ref": "turn left now", "hyp": "turn right now", "slices": {"channel": "pstn"}},
                {"ref": "go home", "hyp": "go home", "slices": {"channel": "app"}}]
        base = dict(EN, required_slices={"channel": ["pstn", "app"]})
        _, out = self.run_json(rows, dict(base, limits={"max_wer": 0.3}))
        self.assertIn("channel=pstn", msgs(out, "VOI-05"))
        self.assertNotIn("channel=app", msgs(out, "VOI-05"))
        proc, out = self.run_json(rows, dict(base, limits={"max_wer": 1 / 3}))
        self.assertEqual(proc.returncode, 0, out["findings"])
        _, out = self.run_json(rows, dict(base, limits={"max_wer": 0.3}, slice_limits={"channel=pstn": {"max_wer": 0.4}}))
        self.assertNotIn("VOI-05", ids(out))
        _, out = self.run_json(rows, dict(base, limits={"max_cer": 0.1}))
        self.assertIn("VOI-05", ids(out))

    def test_voi05_limited_slice_with_no_data_fails(self):
        _, out = self.run_json(self.rows("us"), dict(EN, slice_limits={"accent=welsh": {"max_wer": 0.3}}))
        self.assertIn("VOI-05", ids(out))

    def test_voi05_no_reference_words_cannot_meet_a_limit(self):
        _, out = self.run_json([{"ref": "...", "hyp": ""}], dict(EN, limits={"max_wer": 0.3}))
        self.assertIn("VOI-05", ids(out))


class InputTest(Case):
    def test_usage_and_missing_paths(self):
        self.assert_exit2([])
        self.assert_exit2([os.path.join(tempfile.gettempdir(), "no-such-voi-file.jsonl")])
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
        p = self.write("bom.jsonl", "\ufeff" + json.dumps({"ref": "yes", "hyp": "yes"}) + "\n", folder)
        proc = run_checker([p, "--config", self.config(EN, folder)])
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
            {"ref": "a", "hyp": "a", "slices": {"accent": 1}}, {"ref": "a", "hyp": "a", "slices": {"accent": ""}},
            {"ref": "a", "hyp": "a", "slices": {"a=b": "x"}}, {"ref": "a", "hyp": "a", "slices": {"a/b": "x"}},
            {"ref": "a", "hyp": "a", "slices": {"lang": "en"}}, {"ref": "a", "hyp": "a", "id": True},
            {"ref": "a", "hyp": "a", "lang": 5}, {"ref": "a", "hyp": "a", "lang": ""},
            {"ref": "a", "hyp": "a", "lang": "e"}, {"ref": "a", "hyp": "a", "lang": "en_US"},
            {"ref": "a", "hyp": "a", "lang": "english!"}, {"ref": "a", "hyp": "a", "display": 7},
            {"ref": "a", "hyp": "a", "display": "a", "display_dir": "up"}, ["ref", "hyp"],
        ]
        for row in bad_rows:
            with self.subTest(row=row):
                self.assert_exit2([self.pairs([row])])

    def test_huge_integer_id_and_region_subtag_are_read(self):
        proc, out = self.run_json([{"id": 10 ** 40, "ref": "yes", "hyp": "no", "lang": "en-GB"}], EN)
        self.assertEqual(proc.returncode, 0, out["findings"])
        self.assertEqual(out["slices"]["lang=en"]["word_edits"], 1)

    def test_bad_config_values(self):
        rows = [{"ref": "a", "hyp": "a"}]
        bad_configs = [
            [], dict(EN, limit={"max_wer": 0.3}), {"normalisation": "standard"}, {"normalisation": {"en": "fancy"}},
            {"normalisation": {"en": []}}, {"normalisation": {"EN": "standard"}}, {"normalisation": {"en-GB": "standard"}},
            {"normalisation": {"en": {"ta_marbuta_to_ha": True}}}, {"normalisation": {"fr": {"expand_contractions": True}}},
            {"normalisation": {"en": {"casefold": "yes"}}}, dict(EN, default_lang=5), dict(EN, default_lang="e"),
            dict(EN, limits={"max_wer": True}), dict(EN, limits={"max_wer": -0.1}), dict(EN, limits={"max_ser": 0.1}),
            dict(EN, slice_limits={"us": {"max_wer": 0.3}}), dict(EN, slice_limits={"lang=en/accent": {"max_wer": 0.3}}),
            dict(EN, required_slices={"accent": []}), dict(EN, required_slices={"accent": "us"}),
            dict(EN, required_slices={"lang=en/lang": ["en"]}), dict(EN, required_slices={"a/b": ["x"]}),
            dict(EN, required_slices={"lang=EN/accent": ["us"]}), dict(EN, min_utterances=0), dict(EN, min_utterances=2.5),
            dict(EN, tolerance=-1), dict(EN, reported=[{"slice": "overall", "metric": "ser", "value": 0.1, "normalisation": "v1"}]),
            dict(EN, reported=[{"slice": "overall", "metric": "wer", "value": "0.1", "normalisation": "v1"}]),
            dict(EN, reported=[{"slice": "overall", "metric": "wer", "value": 0.1, "normalisation": 5}]),
            dict(EN, required_slices={"lang": ["EN"]}), dict(EN, required_slices={"lang": ["en-GB"]}),
            dict(EN, slice_limits={"lang=EN": {"max_wer": 0.3}}),
            dict(EN, reported=[{"slice": "lang=en-GB", "metric": "wer", "value": 0.1, "normalisation": "v1"}]),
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
        p = self.pairs([{"ref": "b" * 60, "hyp": "b"}])
        self.assertIn("--max-chars", self.assert_exit2([p, "--max-chars", "50"]).stderr)

    def test_text_output_and_json_paths(self):
        folder = self.tmpdir()
        p = self.pairs([{"ref": "turn left now", "hyp": "turn right now", "slices": {"accent": "us"}}], folder)
        cfg = self.config(EN, folder)
        proc = run_checker([p, "--config", cfg])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("WER 0.3333", proc.stdout)
        self.assertIn("accent=us", proc.stdout)
        self.assertRegex(proc.stdout, r"normalisation en .*expand_contractions")
        self.assertIn("voice-eval OK", proc.stdout)
        out = json.loads(run_checker([p, "--config", cfg, "--json"]).stdout)
        self.assertNotIn("\\", out["file"])
        self.assertIn("VOI-02", " ".join(out["not_run"]))
        finding = json.loads(run_checker([p, "--json"]).stdout)["findings"][0]
        self.assertEqual(set(finding), {"id", "severity", "file", "line", "message", "evidence", "remediation"})

    def test_fail_verdict_counts_fails_apart_from_warnings_and_names_checks_not_run(self):
        folder = self.tmpdir()
        p = self.pairs([{"ref": "turn left now", "hyp": "turn right now"}], folder)
        last = run_checker([p, "--config", self.config(dict(EN, limits={"max_wer": 0.1}), folder)]).stdout.splitlines()[-1]
        self.assertRegex(last, r"^voice-eval FAIL - .*: 1 failing, 0 warnings")
        self.assertIn("not run: VOI-02, VOI-03", last)
        proc = run_checker([p, "--config", self.config(EN_OFF, folder), "--strict"])
        self.assertEqual(proc.returncode, 1)
        self.assertIn(": 0 failing, 1 warnings", proc.stdout.splitlines()[-1])

    def test_format_controls_in_printed_names_are_shown_as_code_points(self):
        rlo = chr(0x202E)
        folder = self.tmpdir()
        p = self.pairs([{"ref": "a", "hyp": "a", "slices": {"accent": "us" + rlo + "x"}}], folder)
        proc = run_checker([p, "--config", self.config(EN, folder)])
        self.assertNotIn(rlo, proc.stdout)
        self.assertIn("accent=us<U+202E>x", proc.stdout)
        proc = self.assert_exit2([os.path.join(folder, "missing" + rlo + ".jsonl")])
        self.assertNotIn(rlo, proc.stderr)
        self.assertIn("missing<U+202E>.jsonl", proc.stderr)

    def test_self_test_is_one_counted_line(self):
        proc = run_checker(["--self-test"])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
        self.assertEqual(len(lines), 1, proc.stdout)
        m = re.search(r"(\d+)/(\d+)", lines[0])
        self.assertEqual(m.group(1), m.group(2))
        self.assertGreaterEqual(int(m.group(1)), 10)

    def test_missing_text_module_is_one_line_and_exit_2(self):
        proc = run_alone(CHECKER, ["--self-test"])
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertEqual(len(stderr_lines(proc)), 1, proc.stderr)
        self.assertIn("voice_text.py", proc.stderr)
        self.assertEqual(run_alone(CHECKER, ["--self-test"], siblings=("voice_text.py",)).returncode, 0)


class DocsTest(unittest.TestCase):
    def read(self, *parts):
        with open(os.path.join(SKILL_DIR, *parts), encoding="utf-8") as fh:
            return fh.read()

    def test_skill_md_and_skill_yaml_agree_and_put_english_first(self):
        md, yml = self.read("SKILL.md"), self.read("skill.yaml")
        self.assertEqual(re.search(r"^name: (.+)$", md, re.M).group(1).strip(), "voice-interfaces")
        desc = re.search(r'^description: "(.+)"$', md, re.M).group(1)
        self.assertIn('name: "voice-interfaces"', yml)
        self.assertIn(f'description: "{desc}"', yml)
        self.assertLessEqual(len(desc), 400)
        self.assertTrue(desc.startswith("Use when"))
        self.assertIn("Not for", desc)
        self.assertLess(desc.index("English"), desc.index("Arabic"))
        self.assertIn("include_in_prompt: true", yml)

    def test_arabic_script_sits_in_the_references_not_in_skill_md(self):
        self.assertIsNone(re.search(r"[\u0600-\u06ff]", self.read("SKILL.md")))
        arabic = self.read("references", "arabic.md")
        for step in ("strip_diacritics", "unify_alef", "ta_marbuta_to_ha", "digits_to_western"):
            self.assertIn(step, arabic)

    def test_docs_name_exactly_the_scripts_check_ids(self):
        script_ids = set()
        for path in (CHECKER, TEXT_MODULE):
            with open(path, encoding="utf-8") as fh:
                script_ids |= set(re.findall(r"VOI-\d\d", fh.read()))
        self.assertGreaterEqual(len(script_ids), 9)
        with open(FORMAT_DOC, encoding="utf-8") as fh:
            self.assertEqual(set(re.findall(r"VOI-\d\d", fh.read())), script_ids)
        self.assertLessEqual(set(re.findall(r"VOI-\d\d", self.read("SKILL.md"))), script_ids)

    def test_skill_runs_the_script_from_the_skill_dir(self):
        md = self.read("SKILL.md")
        self.assertIn('python "${CLAUDE_SKILL_DIR}/scripts/voice-eval.py"', md)
        self.assertNotRegex(md, r"(?<!/)scripts/voice-eval\.py")


if __name__ == "__main__":
    unittest.main()
