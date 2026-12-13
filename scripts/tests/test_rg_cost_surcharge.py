"""COST-06 judges the cache-write SURCHARGE, not the whole write cost.

A cache write replaces a plain-input read of the same tokens, so the
extra money caching costs is written tokens times (cache_write rate
minus the plain input rate, floored at 0). token-economics-and-caching
/references/pricing.md says a 5-minute write (1.25x) pays for itself
after one read and a 1-hour write (2x) after two: only the surcharge
rule gives those counts. Run from the repo root:

    python3 -m unittest discover -s scripts/tests -p "test_rg_cost_surcharge.py"
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "cost-check.py"))


def run_cost(files, args):
    with tempfile.TemporaryDirectory() as root:
        for rel, content in files.items():
            with open(os.path.join(root, rel), "w", encoding="utf-8") as f:
                f.write(json.dumps(content))
        proc = subprocess.run([sys.executable, SCRIPT] + args,
                              capture_output=True, text=True, cwd=root)
        return proc.returncode, proc.stdout + proc.stderr


def fail_ids(out):
    return [line.split()[1] for line in out.splitlines()
            if line.strip().startswith("FAIL") and len(line.split()) > 1]


def warn_ids(out):
    return [line.split()[1] for line in out.splitlines()
            if line.strip().startswith("WARN") and len(line.split()) > 1]


def row(prices, cached=0, written=0, model="m", inp=2000, out=500):
    cost = ((inp - cached - written) * prices["input_per_1k"]
            + cached * prices.get("cached_input_per_1k", 0.0)
            + written * prices.get("cache_write_per_1k", 0.0)
            + out * prices["output_per_1k"]) / 1000.0
    return {"task": "t", "model": model, "input_tokens": inp, "output_tokens": out,
            "cached_input_tokens": cached, "cache_write_tokens": written, "cost": cost}


DEFAULT = {"input_per_1k": 1.0, "output_per_1k": 3.0,
           "cached_input_per_1k": 0.0, "cache_write_per_1k": 1.25}
FIVE_MIN = {"input_per_1k": 3.0, "output_per_1k": 15.0,
            "cached_input_per_1k": 0.3, "cache_write_per_1k": 3.75}
ONE_HOUR = {"input_per_1k": 3.0, "output_per_1k": 15.0,
            "cached_input_per_1k": 0.3, "cache_write_per_1k": 6.0}


def compare(prices, after, before=None, method="cache", extra=()):
    before = before or [row(prices) for _ in after]
    args = ["--before", "b.json", "--after", "a.json", "--prices-file", "p.json"]
    if method:
        args += ["--method", method]
    return run_cost({"b.json": before, "a.json": after, "p.json": prices},
                    args + list(extra))


class TestSurchargeRule(unittest.TestCase):

    def test_one_write_one_read_that_lowers_the_bill_passes_cache(self):
        # Probe COST-P01: 7.00 -> 6.25; surcharge 0.25 vs read saving 1.00.
        code, out = compare(DEFAULT, [row(DEFAULT, written=1000), row(DEFAULT, cached=1000)])
        self.assertEqual(code, 0, out)
        self.assertNotIn("COST-06", fail_ids(out) + warn_ids(out))

    def test_five_minute_write_pays_after_one_read(self):
        # pricing.md: 1.25x write pays for itself after one read.
        code, out = compare(FIVE_MIN, [row(FIVE_MIN, written=1000), row(FIVE_MIN, cached=1000)])
        self.assertEqual(code, 0, out)
        self.assertNotIn("COST-06", fail_ids(out) + warn_ids(out))

    def test_one_hour_write_needs_two_reads(self):
        # pricing.md: 2x write pays for itself after two reads, not one.
        one = [row(ONE_HOUR, written=1000), row(ONE_HOUR, cached=1000)]
        code, out = compare(ONE_HOUR, one)
        self.assertEqual(code, 1, out)
        self.assertIn("COST-06", fail_ids(out))
        two = [row(ONE_HOUR, written=1000), row(ONE_HOUR, cached=1000),
               row(ONE_HOUR, cached=1000)]
        code, out = compare(ONE_HOUR, two)
        self.assertEqual(code, 0, out)
        self.assertNotIn("COST-06", fail_ids(out) + warn_ids(out))

    def test_prefix_written_and_rarely_read_still_fails(self):
        # Surcharge 0.25 per write, reads save 0.10: caching lost money.
        after = [row(DEFAULT, written=1000, cached=100) for _ in range(4)]
        code, out = compare(DEFAULT, after)
        self.assertEqual(code, 1, out)
        self.assertIn("COST-06", fail_ids(out))
        self.assertIn("surcharge", out)

    def test_write_never_read_still_fails(self):
        after = [row(DEFAULT, written=1000), row(DEFAULT)]
        code, out = compare(DEFAULT, after)
        self.assertEqual(code, 1, out)
        self.assertIn("COST-06", fail_ids(out))

    def test_write_rate_at_or_below_input_has_no_surcharge(self):
        for cw in (1.0, 0.8):
            prices = dict(DEFAULT, cache_write_per_1k=cw)
            after = [row(prices, written=1000), row(prices)]
            code, out = compare(prices, after, method=None)
            self.assertNotIn("COST-06", fail_ids(out) + warn_ids(out), (cw, out))

    def test_free_model_has_no_surcharge(self):
        after = [row(DEFAULT, written=1000, model="local-x"), row(DEFAULT, model="local-x")]
        free = [{**r, "cost": 0.0} for r in after]
        before = [{**row(DEFAULT, model="local-x"), "cost": 0.0} for _ in after]
        code, out = compare(DEFAULT, free, before=before, method=None,
                            extra=["--free-models", "local-x"])
        self.assertNotIn("COST-06", fail_ids(out) + warn_ids(out), out)

    def test_single_log_judges_the_surcharge(self):
        rows = [row(DEFAULT, written=1000), row(DEFAULT, cached=1000)]
        code, out = run_cost({"c.json": rows, "p.json": DEFAULT},
                             ["c.json", "--prices-file", "p.json"])
        self.assertEqual(code, 0, out)
        self.assertNotIn("COST-06", warn_ids(out), out)
        rows = [row(DEFAULT, written=1000, cached=100)]
        code, out = run_cost({"c.json": rows, "p.json": DEFAULT},
                             ["c.json", "--prices-file", "p.json"])
        self.assertIn("COST-06", warn_ids(out), out)


class TestSurchargeReported(unittest.TestCase):

    def test_json_keeps_whole_write_cost_and_adds_surcharge(self):
        rows = [row(DEFAULT, written=1000), row(DEFAULT, cached=1000)]
        code, out = run_cost({"c.json": rows, "p.json": DEFAULT},
                             ["c.json", "--prices-file", "p.json", "--json"])
        data = json.loads(out)
        self.assertAlmostEqual(data["cache_write_cost"], 1.25)
        self.assertAlmostEqual(data["cache_write_surcharge"], 0.25)
        self.assertAlmostEqual(data["cache_read_saving"], 1.0)
        self.assertAlmostEqual(data["cache_net"], 0.75)

    def test_json_savings_carries_the_surcharge_balance(self):
        code, out = compare(DEFAULT, [row(DEFAULT, written=1000), row(DEFAULT, cached=1000)],
                            extra=["--json"])
        s = json.loads(out)["savings"]
        self.assertAlmostEqual(s["cache_write_cost_after"], 1.25)
        self.assertAlmostEqual(s["cache_write_surcharge_after"], 0.25)
        self.assertAlmostEqual(s["cache_net_after"], 0.75)

    def test_text_lines_show_the_surcharge_beside_the_write_cost(self):
        rows = [row(DEFAULT, written=1000), row(DEFAULT, cached=1000)]
        code, out = run_cost({"c.json": rows, "p.json": DEFAULT},
                             ["c.json", "--prices-file", "p.json"])
        self.assertIn("Cache-write cost: 1.25", out)
        self.assertIn("surcharge 0.25", out)
        code, out = compare(DEFAULT, [row(DEFAULT, written=1000), row(DEFAULT, cached=1000)])
        self.assertIn("surcharge 0.25", out)


if __name__ == "__main__":
    unittest.main()
