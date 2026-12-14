"""Tests for VOI-09 of scripts/voice-eval.py: per-stage and end-to-end
latency percentiles from per-turn timing marks, checked against the
budget the config's "latency" object states.

A stage is the time from one mark to the next in the declared order;
"total" runs from the first mark to the last. Percentiles are
nearest-rank: the value at rank ceil(p / 100 * n) of the sorted times.
Expected values are worked out by hand from those rules.
"""

import json

from test_voice_eval import EN, Case, ids, msgs, run_checker

MARKS = ["speech_end", "endpoint", "asr_final", "first_audio"]


def turn(speech_end, endpoint, asr_final, first_audio, **extra):
    return dict({"marks": {"speech_end": speech_end, "endpoint": endpoint, "asr_final": asr_final,
                           "first_audio": first_audio}}, **extra)


def cfg(budget=None, marks=MARKS):
    return {"latency": {"marks": marks, "budget_ms": budget or {}}}


class LatencyCase(Case):
    def run_turns(self, turns, config, extra=()):
        folder = self.tmpdir()
        args = ["--turns", self.pairs(turns, folder, "turns.jsonl"), "--config", self.config(config, folder),
                "--json", *extra]
        proc = run_checker(args)
        self.assertIn(proc.returncode, (0, 1), proc.stderr)
        return proc, json.loads(proc.stdout)

    def exit2(self, turns, config):
        folder = self.tmpdir()
        self.assert_exit2(["--turns", self.pairs(turns, folder, "turns.jsonl"), "--config", self.config(config, folder)])


class StageTest(LatencyCase):
    def test_stages_are_differences_between_consecutive_marks(self):
        _, out = self.run_turns([turn(1000, 1400, 1500, 2100)], cfg())
        stages = out["latency"]["stages"]
        self.assertEqual(list(stages), ["endpoint", "asr_final", "first_audio", "total"])
        got = {name: s["percentiles"]["p50"] for name, s in stages.items()}
        self.assertEqual(got, {"endpoint": 400, "asr_final": 100, "first_audio": 600, "total": 1100})
        self.assertEqual(out["latency"]["turns"], 1)

    def test_percentiles_are_nearest_rank(self):
        turns = [turn(0, d, d, d) for d in range(20, 0, -1)]
        budget = {"endpoint": {"p90": 18, "p99": 20}}
        proc, out = self.run_turns(turns, cfg(budget))
        self.assertEqual(proc.returncode, 0, out["findings"])
        p = out["latency"]["stages"]["endpoint"]["percentiles"]
        self.assertEqual(p, {"p50": 10, "p90": 18, "p95": 19, "p99": 20})
        self.assertEqual(out["latency"]["stages"]["total"]["turns"], 20)

    def test_rank_of_a_percentile_that_is_not_a_whole_fraction_of_n(self):
        # ceil(7 / 100 * 100) is rank 7; the same sum in floats gives 7.000000000000001 and rank 8
        proc, out = self.run_turns([turn(0, d, d, d) for d in range(1, 101)], cfg({"total": {"p7": 7}}))
        self.assertEqual(proc.returncode, 0, out["findings"])
        self.assertEqual(out["latency"]["stages"]["total"]["percentiles"]["p7"], 7)

    def test_rank_of_a_fractional_percentile(self):
        # ceil(99.9 / 100 * 1000) is rank 999; in floats it is 999.0000000000001 and rank 1000
        _, out = self.run_turns([turn(0, d, d, d) for d in range(1, 1001)], cfg({"total": {"p99.9": 1000}}))
        self.assertEqual(out["latency"]["stages"]["total"]["percentiles"]["p99.9"], 999)

    def test_budget_boundary(self):
        turns = [turn(0, d, d, d) for d in range(1, 21)]
        proc, _ = self.run_turns(turns, cfg({"endpoint": {"p95": 19}, "total": {"p50": 10}}))
        self.assertEqual(proc.returncode, 0)
        proc, out = self.run_turns(turns, cfg({"endpoint": {"p95": 18.5}}))
        self.assertEqual(proc.returncode, 1)
        self.assertIn("endpoint", msgs(out, "VOI-09"))
        self.assertIn("p95", msgs(out, "VOI-09"))

    def test_a_turn_missing_a_mark_is_left_out_and_warned(self):
        turns = [turn(0, 300, 400, 900), {"marks": {"speech_end": 0, "endpoint": 5000}}]
        proc, out = self.run_turns(turns, cfg({"total": {"p95": 1000}}))
        self.assertEqual(proc.returncode, 0, out["findings"])
        stages = out["latency"]["stages"]
        self.assertEqual((stages["endpoint"]["turns"], stages["endpoint"]["missing"]), (2, 0))
        self.assertEqual((stages["total"]["turns"], stages["total"]["missing"]), (1, 1))
        self.assertEqual(stages["endpoint"]["percentiles"]["p95"], 5000)
        self.assertIn("VOI-09", ids(out, "WARN"))
        proc, _ = self.run_turns(turns, cfg({"total": {"p95": 1000}}), ["--strict"])
        self.assertEqual(proc.returncode, 1)

    def test_a_stage_that_runs_backwards_fails(self):
        proc, out = self.run_turns([turn(0, 300, 250, 900)], cfg())
        self.assertEqual(proc.returncode, 1)
        self.assertIn("asr_final", msgs(out, "VOI-09"))
        self.assertEqual(out["latency"]["stages"]["asr_final"]["backwards"], 1)

    def test_a_budgeted_stage_with_no_complete_turn_fails(self):
        _, out = self.run_turns([{"marks": {"speech_end": 0, "endpoint": 300}}], cfg({"first_audio": {"p50": 900}}))
        self.assertIn("first_audio", msgs(out, "VOI-09"))
        self.assertIn("VOI-09", ids(out))


class CommandLineTest(LatencyCase):
    def test_turns_alone_run_only_the_latency_check(self):
        folder = self.tmpdir()
        args = ["--turns", self.pairs([turn(0, 300, 400, 900)], folder, "turns.jsonl"),
                "--config", self.config(cfg({"total": {"p95": 1000}}), folder)]
        proc = run_checker(args)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("latency total: 1 turns", proc.stdout)
        self.assertIn("voice-eval OK", proc.stdout)

    def test_pairs_with_a_latency_budget_but_no_turns_file_leave_voi09_not_run(self):
        proc, out = self.run_json([{"ref": "yes", "hyp": "yes"}], dict(EN, **cfg({"total": {"p95": 1000}})))
        self.assertEqual(proc.returncode, 0, out["findings"])
        self.assertIn("VOI-09", " ".join(out["not_run"]))
        self.assertIsNone(out["latency"])

    def test_bad_latency_config_and_turns(self):
        good = [turn(0, 1, 2, 3)]
        bad_configs = [
            {}, {"latency": []}, cfg(marks=["speech_end"]), cfg(marks=["a", "a"]), cfg(marks=["a", "total"]),
            cfg(marks=["a", ""]), cfg(marks=["a", 5]), cfg({"nope": {"p50": 1}}), cfg({"speech_end": {"p50": 1}}),
            cfg({"total": {"p0": 1}}), cfg({"total": {"p101": 1}}), cfg({"total": {"q95": 1}}), cfg({"total": {"p": 1}}),
            cfg({"total": {}}), cfg({"total": {"p95": -1}}), cfg({"total": {"p95": True}}), cfg({"total": {"p95": "9"}}),
            {"latency": {"marks": MARKS, "budget": {}}},
        ]
        for config in bad_configs:
            with self.subTest(config=config):
                self.exit2(good, config)
        bad_turns = [[{}], [{"marks": []}], [{"marks": {"endpoint": "1"}}], [{"marks": {"endpoint": True}}],
                     [{"marks": {}, "id": False}], [["marks"]]]
        for turns in bad_turns:
            with self.subTest(turns=turns):
                self.exit2(turns, cfg())

    def test_a_percentile_key_longer_than_the_int_string_limit_is_read_as_its_number(self):
        # Python refuses to turn more than 4,300 digits into an int; the key is still "p" and a number
        folder = self.tmpdir()
        turns = self.pairs([turn(0, 1, 2, 3)], folder, "turns.jsonl")
        too_big = self.config(cfg({"total": {"p" + "9" * 5000: 1}}), folder)
        proc = self.assert_exit2(["--turns", turns, "--config", too_big])
        self.assertIn("percentile", proc.stderr)
        self.assertNotIn("internal error", proc.stderr)
        fifty = "p" + "0" * 5000 + "50"
        proc, out = self.run_turns([turn(0, 1, 2, 3), turn(0, 1, 2, 5)], cfg({"total": {fifty: 3}}))
        self.assertEqual(proc.returncode, 0, out["findings"])
        self.assertEqual(out["latency"]["stages"]["total"]["percentiles"][fifty], 3)

    def test_numbers_json_cannot_hold_as_a_float_are_refused(self):
        folder = self.tmpdir()
        config = self.config(cfg(), folder)
        for text in ('{"marks": {"endpoint": NaN}}', '{"marks": {"endpoint": 1e400}}'):
            with self.subTest(text=text):
                self.assert_exit2(["--turns", self.write("t.jsonl", text + "\n", folder), "--config", config])
        budget = self.write("b.json", '{"latency": {"marks": ["a", "b"], "budget_ms": {"b": {"p50": Infinity}}}}', folder)
        self.assert_exit2(["--turns", self.write("t2.jsonl", '{"marks": {"a": 0, "b": 1}}\n', folder), "--config", budget])
        far = self.write("t3.jsonl", '{"marks": {"a": 0, "b": 1}}\n{"marks": {"a": -1e308, "b": 1e308}}\n', folder)
        proc = self.assert_exit2(["--turns", far, "--config", self.config(cfg(marks=["a", "b"]), folder), "--json"])
        self.assertIn("turns line 2", proc.stderr)
        self.assertEqual(proc.stdout, "")

    def test_empty_turns_file_and_missing_config(self):
        folder = self.tmpdir()
        empty = self.write("t.jsonl", "", folder)
        self.assert_exit2(["--turns", empty, "--config", self.config(cfg(), folder)])
        self.assert_exit2(["--turns", self.pairs([turn(0, 1, 2, 3)], folder, "t2.jsonl")])


if __name__ == "__main__":
    import unittest

    unittest.main()
