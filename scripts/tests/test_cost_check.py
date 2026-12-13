"""Regression tests for scripts/cost-check.py.

Each test builds small throwaway cost logs in a temp dir, runs the check,
and checks the findings. Run from the repo root:

    python3 -m unittest discover -s scripts/tests -v

The suite proves what the verifier catches and what it deliberately does
not claim: a passing run means the arithmetic checks out against the
given prices, not that the system is cheap or the prices are right.
"""

import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "cost-check.py")
SCRIPT = os.path.normpath(SCRIPT)

spec = importlib.util.spec_from_file_location("cost_check", SCRIPT)
cost = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cost)

# Default prices: 1 per 1k input, 3 per 1k output, cached input free.
# A row of 2,000 in / 500 out with no cache costs 2*1 + 0.5*3 = 3.5.
GOOD_ROWS = [
    {"task": "qa", "model": "hosted-big", "input_tokens": 2000,
     "output_tokens": 500, "cached_input_tokens": 0, "cost": 3.5},
    {"task": "qa", "model": "hosted-big", "input_tokens": 2000,
     "output_tokens": 500, "cached_input_tokens": 1000, "cost": 2.5},
    {"task": "summarise", "model": "hosted-big", "input_tokens": 4000,
     "output_tokens": 1000, "cached_input_tokens": 0, "cost": 7.0},
]


def run_cost(files, args=None, with_stderr=False):
    """Create logs from {relative path: content}, run the check, return
    (code, out), or (code, out, err) with with_stderr."""
    with tempfile.TemporaryDirectory() as root:
        for rel, content in files.items():
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(content if isinstance(content, str) else json.dumps(content))
        cmd = [sys.executable, SCRIPT] + (args or [])
        proc = subprocess.run(cmd, capture_output=True, text=True, cwd=root)
        if with_stderr:
            return proc.returncode, proc.stdout, proc.stderr
        return proc.returncode, proc.stdout


def findings_of(out):
    """Return the set of check IDs present as FAIL/WARN findings in text output."""
    found = set()
    for line in out.splitlines():
        if not line.startswith(("FAIL", "WARN")):
            continue
        for cid in cost.CHECKS:
            if f"  {cid}  " in line:
                found.add(cid)
    return found


class TestRowVerification(unittest.TestCase):
    def test_correct_log_passes(self):
        code, out = run_cost({"costs.json": GOOD_ROWS}, args=["costs.json"])
        self.assertEqual(code, 0, out)
        self.assertNotIn("COST-01", findings_of(out))

    def test_wrong_stated_cost_is_caught(self):
        rows = [dict(GOOD_ROWS[0], cost=2.0)]  # recomputation says 3.5
        code, out = run_cost({"costs.json": rows}, args=["costs.json"])
        self.assertEqual(code, 1, out)
        self.assertIn("COST-01", findings_of(out))

    def test_verbose_prints_the_recomputation(self):
        code, out = run_cost({"costs.json": GOOD_ROWS}, args=["costs.json", "--verbose"])
        self.assertEqual(code, 0, out)
        self.assertIn("expected 3.5000 (stated 3.5000", out)

    def test_missing_field_row_is_warned_and_skipped(self):
        rows = [dict(GOOD_ROWS[0]), {"task": "qa", "model": "hosted-big"}]
        code, out = run_cost({"costs.json": rows}, args=["costs.json"])
        self.assertIn("COST-05", findings_of(out))
        self.assertIn("Checked 1 rows (1 skipped)", out)
        # Changed in the max test (gB): a skipped row is still listed as a
        # warning, but the run now fails closed with 'incomplete coverage'.
        self.assertEqual(code, 1, out)
        self.assertIn("incomplete coverage", out)

    def test_json_output_has_shared_format(self):
        rows = [dict(GOOD_ROWS[0], cost=2.0)]
        code, out = run_cost({"costs.json": rows}, args=["costs.json", "--json"])
        data = json.loads(out)
        self.assertEqual(data["failed"], 1)
        finding = [f for f in data["findings"] if f["id"] == "COST-01"][0]
        for key in ("id", "severity", "file", "line", "message", "evidence", "remediation"):
            self.assertIn(key, finding)
        self.assertEqual(code, 1)

    def test_row_value_that_is_not_a_finite_number_is_warned_and_skipped(self):
        # 10**400 is read as an int that float() cannot hold; Infinity
        # and NaN are what json reads for those literals.
        fields = ("input_tokens", "output_tokens", "cached_input_tokens",
                  "cache_write_tokens", "cost")
        for field in fields:
            for value in (10 ** 400, float("inf"), float("nan")):
                with self.subTest(field=field, value=str(value)[:8]):
                    rows = [dict(GOOD_ROWS[0]), dict(GOOD_ROWS[0], **{field: value})]
                    code, out, err = run_cost({"costs.json": rows}, args=["costs.json"],
                                              with_stderr=True)
                    self.assertEqual(err, "")
                    # Changed in the max test (gB): a skipped row is still listed as a
                    # warning, but the run now fails closed with 'incomplete coverage'.
                    self.assertEqual(code, 1, out)
                    self.assertIn("incomplete coverage", out)
                    self.assertIn("COST-05", findings_of(out))
                    self.assertNotIn("COST-01", findings_of(out))
                    self.assertIn("row 2 cannot be verified: token or cost value "
                                  "is not a finite number", out)
                    self.assertIn("Checked 1 rows (1 skipped)", out)

    def test_json_reports_a_row_value_too_large_for_a_float_as_skipped(self):
        rows = [dict(GOOD_ROWS[0]), dict(GOOD_ROWS[0], input_tokens=10 ** 400)]
        code, out, err = run_cost({"costs.json": rows}, args=["costs.json", "--json"],
                                  with_stderr=True)
        self.assertEqual(err, "")
        # Changed in the max test (gB): a skipped row is still listed as a
        # warning, but the run now fails closed with 'incomplete coverage'.
        self.assertEqual(code, 1, out)
        self.assertIn("incomplete coverage", out)
        data = json.loads(out)
        self.assertEqual((data["rows_checked"], data["rows_skipped"]), (1, 1))
        finding = [f for f in data["findings"] if f["id"] == "COST-05"][0]
        self.assertIn("not a finite number", finding["message"])

    def test_row_that_is_not_an_object_is_warned_and_skipped(self):
        rows = [dict(GOOD_ROWS[0]), None, 5]
        code, out, err = run_cost({"costs.json": rows}, args=["costs.json"],
                                  with_stderr=True)
        self.assertEqual(err, "")
        # Changed in the max test (gB): a skipped row is still listed as a
        # warning, but the run now fails closed with 'incomplete coverage'.
        self.assertEqual(code, 1, out)
        self.assertIn("incomplete coverage", out)
        self.assertIn("row 2 cannot be verified: row is not a JSON object", out)
        self.assertIn("Checked 1 rows (2 skipped)", out)

    def test_model_that_is_not_a_string_is_priced_as_hosted(self):
        # 2,000 in / 500 out at the default hosted rates is 3.5.
        rows = [dict(GOOD_ROWS[0], model=5), dict(GOOD_ROWS[0], model=True)]
        code, out, err = run_cost({"costs.json": rows}, args=["costs.json"],
                                  with_stderr=True)
        self.assertEqual(err, "")
        self.assertEqual(code, 0, out)
        self.assertIn("Checked 2 rows (0 skipped)", out)

    def test_recomputation_too_large_for_a_float_fails_the_row(self):
        # Finite prices whose product with the tokens passes the float
        # range: the recomputation is inf, which no stated cost matches.
        prices = '{"input_per_1k": 1e308, "output_per_1k": 1e308}'
        code, out = run_cost({"costs.json": [dict(GOOD_ROWS[0], cost=1)]},
                             args=["costs.json", "--prices", prices])
        self.assertEqual(code, 1, out)
        self.assertIn("COST-01", findings_of(out))


class TestLocalModelPricing(unittest.TestCase):
    # A local model is not free by construction: 2,000 in / 500 out at
    # 0.08 / 0.48 per 1k costs 0.16 + 0.24 = 0.40.
    LOCAL_ROW = {"task": "qa", "model": "ollama-llama3", "input_tokens": 2000,
                 "output_tokens": 500, "cached_input_tokens": 0, "cost": 0.4}
    LOCAL_PRICES = '{"local_input_per_1k": 0.08, "local_output_per_1k": 0.48}'

    def test_local_row_is_priced_at_the_local_rates(self):
        code, out = run_cost({"costs.json": [self.LOCAL_ROW]},
                             args=["costs.json", "--prices", self.LOCAL_PRICES])
        self.assertEqual(code, 0, out)
        self.assertNotIn("COST-01", findings_of(out))
        self.assertIn("local 0.08 / 0.48 per 1k", out)
        self.assertNotIn("assumed free", out)

    def test_local_rates_default_to_zero(self):
        row = dict(self.LOCAL_ROW, cost=0.0)
        code, out = run_cost({"costs.json": [row]}, args=["costs.json"])
        self.assertEqual(code, 0, out)
        self.assertIn("local 0.0 / 0.0 per 1k (assumed free)", out)

    def test_free_models_fragment_is_priced_at_the_local_rates(self):
        # No local/ollama in the name: only --free-models makes it local.
        row = dict(self.LOCAL_ROW, model="gpu-box-7b")
        code, out = run_cost({"costs.json": [row]},
                             args=["costs.json", "--free-models", "gpu-box",
                                   "--prices", self.LOCAL_PRICES])
        self.assertEqual(code, 0, out)
        self.assertNotIn("COST-01", findings_of(out))

    def test_help_states_the_free_models_sentence(self):
        code, out = run_cost({}, args=["--help"])
        self.assertEqual(code, 0, out)
        self.assertIn(
            "comma-separated model name fragments treated as local models "
            "(names containing local/ollama always are); they are priced at "
            "local_input_per_1k / local_output_per_1k, default 0; pass your "
            "amortised GPU rate in --prices", " ".join(out.split()))

    def test_price_that_is_not_a_number_is_a_one_line_error(self):
        for value in ("null", "[1]", '{"a": 1}', '"abc"'):
            with self.subTest(value=value):
                prices = '{"local_input_per_1k": %s}' % value
                code, out, err = run_cost({}, args=["--prices", prices],
                                          with_stderr=True)
                self.assertEqual(code, 2, out + err)
                self.assertEqual(
                    err, "bad prices: local_input_per_1k must be a number\n")
        code, out, err = run_cost({"prices.json": {"input_per_1k": None}},
                                  args=["--prices-file", "prices.json"],
                                  with_stderr=True)
        self.assertEqual(code, 2, out + err)
        self.assertEqual(err, "bad prices: input_per_1k must be a number\n")

    def test_price_too_large_for_a_float_is_a_one_line_error(self):
        # 401 digits: json reads it as an int, float() overflows on it.
        prices = '{"input_per_1k": 1%s}' % ("0" * 400)
        for files, args in (({}, ["--prices", prices]),
                            ({"prices.json": prices}, ["--prices-file", "prices.json"])):
            with self.subTest(option=args[0]):
                code, out, err = run_cost(files, args=args, with_stderr=True)
                self.assertEqual(code, 2, out + err)
                self.assertEqual(err, "bad prices: input_per_1k must be a number\n")

    def test_price_that_is_not_finite_is_a_one_line_error(self):
        # json reads 1e400 as inf; Infinity, -Infinity and NaN are its
        # literals for the others; "inf" and "nan" are numeric strings.
        for value in ("1e400", "Infinity", "-Infinity", "NaN", '"inf"', '"nan"'):
            prices = '{"input_per_1k": %s, "output_per_1k": 3}' % value
            for files, args in (({}, ["--prices", prices]),
                                ({"prices.json": prices}, ["--prices-file", "prices.json"])):
                with self.subTest(value=value, option=args[0]):
                    code, out, err = run_cost(files, args=args, with_stderr=True)
                    self.assertEqual(code, 2, out + err)
                    self.assertEqual(err, "bad prices: input_per_1k must be a number\n")


class TestCompletionSplit(unittest.TestCase):
    """The cost-per-success figure must carry its denominator: measured
    completions (explicit boolean true) and assumed completions (field
    missing) are printed separately, in text and JSON, never folded
    into one unexplained number."""

    def _rows(self):
        base = {"task": "qa", "model": "hosted-big", "input_tokens": 2000,
                "output_tokens": 500, "cached_input_tokens": 0, "cost": 3.5}
        measured = [dict(base, completed=True), dict(base, completed=True)]
        assumed = [dict(base)]  # no completed field
        return measured + assumed

    def test_text_report_prints_measured_and_assumed_separately(self):
        code, out = run_cost({"costs.json": self._rows()}, args=["costs.json"])
        self.assertEqual(code, 0, out)
        self.assertIn("completed: 2 measured + 1 assumed (missing field)", out)
        self.assertIn("Cost per completed task: 3.50", out)

    def test_json_report_carries_measured_and_assumed_under_own_keys(self):
        code, out = run_cost({"costs.json": self._rows()},
                             args=["costs.json", "--json"])
        data = json.loads(out)
        self.assertEqual(data["completed_measured"], 2)
        self.assertEqual(data["completed_assumed"], 1)
        self.assertEqual(data["completed"], 3)
        self.assertAlmostEqual(data["cost_per_completed"], 3.5)

    def test_no_missing_field_rows_still_prints_assumed_zero(self):
        rows = [dict(r, completed=True) for r in self._rows()[:2]]
        code, out = run_cost({"costs.json": rows}, args=["costs.json"])
        self.assertEqual(code, 0, out)
        self.assertIn("completed: 2 measured + 0 assumed (missing field)", out)
        code, out = run_cost({"costs.json": rows}, args=["costs.json", "--json"])
        data = json.loads(out)
        self.assertEqual(data["completed_assumed"], 0)
        self.assertEqual(data["completed_measured"], 2)

    def test_savings_summary_carries_the_split_for_both_logs(self):
        # Before: 2 measured + 1 assumed. After: same rows, same
        # prices, so no saving — but the split must still be reported.
        code, out = run_cost(
            {"before.json": self._rows(), "after.json": self._rows()},
            args=["--before", "before.json", "--after", "after.json", "--json"],
        )
        data = json.loads(out)
        savings = data["savings"]
        self.assertEqual(savings["before_completed_measured"], 2)
        self.assertEqual(savings["before_completed_assumed"], 1)
        self.assertEqual(savings["after_completed_measured"], 2)
        self.assertEqual(savings["after_completed_assumed"], 1)


class TestSelfTest(unittest.TestCase):
    def test_self_test_worked_example_totals(self):
        # The worked example: cache reads cost 0.1x the input price and
        # cache writes 1.25x. Each call has a 1,000-token shared prefix
        # (half of its 2,000 input tokens); 800 of 1,000 calls read it
        # and the 200 that miss each write it once. Cached input is
        # 1,000 uncached + 80 reads + 250 writes = 1,330, plus 1,500
        # output = 2,830. Routing 70% of calls to the hosted model
        # leaves 931 input + 1,050 output = 1,981. Filtering cuts the
        # input by 25% (698.25) and keeps 1,050 output = 1,748.25.
        code, out = run_cost({}, args=["--self-test"])
        self.assertEqual(code, 0, out)
        self.assertIn("after_filtering: computed 1748.25, expected 1748.25", out)
        self.assertIn("Cost per completed task: 3.50 before -> 1.75 after", out)
        self.assertNotIn("1680", out)

    def test_self_test_steps_are_all_present(self):
        code, out = run_cost({}, args=["--self-test"])
        for step in ("baseline: computed 3500.00", "after_cache: computed 2830.00",
                     "after_routing: computed 1981.00"):
            self.assertIn(step, out)


class TestBudgetAndDrivers(unittest.TestCase):
    def test_task_over_budget_warns(self):
        code, out = run_cost({"costs.json": GOOD_ROWS},
                             args=["costs.json", "--budget", "5"])
        self.assertIn("COST-03", findings_of(out))
        self.assertIn("summarise", out)
        self.assertEqual(code, 0, out)  # a warning alone does not fail

    def test_task_over_budget_fails_with_strict(self):
        code, out = run_cost({"costs.json": GOOD_ROWS},
                             args=["costs.json", "--budget", "5", "--strict"])
        self.assertEqual(code, 1, out)

    def test_top_drivers_reported(self):
        code, out = run_cost({"costs.json": GOOD_ROWS}, args=["costs.json"])
        self.assertIn("Top cost drivers", out)
        self.assertIn("summarise: 7.00", out)


class TestSavings(unittest.TestCase):
    BEFORE = [
        {"task": "summarise", "model": "hosted-big", "input_tokens": 2000,
         "output_tokens": 500, "cached_input_tokens": 0, "cost": 3.5}
        for _ in range(10)
    ]

    def test_caching_claim_supported_when_cache_share_rises(self):
        after = [
            {"task": "summarise", "model": "hosted-big", "input_tokens": 2000,
             "output_tokens": 500, "cached_input_tokens": 1000, "cost": 2.5}
            for _ in range(10)
        ]
        code, out = run_cost(
            {"before.json": self.BEFORE, "after.json": after},
            args=["--before", "before.json", "--after", "after.json", "--method", "cache"],
        )
        self.assertEqual(code, 0, out)
        self.assertIn("saving", out.lower())
        self.assertNotIn("COST-04", findings_of(out))

    def test_false_routing_claim_is_refused(self):
        after = [dict(r) for r in self.BEFORE]
        code, out = run_cost(
            {"before.json": self.BEFORE, "after.json": after},
            args=["--before", "before.json", "--after", "after.json", "--method", "routing"],
        )
        self.assertEqual(code, 1, out)
        self.assertIn("COST-04", findings_of(out))

    def test_unattributable_saving_is_warned(self):
        # Fewer rows, same per-row inputs: the total falls, but no step changed.
        after = [dict(r) for r in self.BEFORE[:5]]
        code, out = run_cost(
            {"before.json": self.BEFORE, "after.json": after},
            args=["--before", "before.json", "--after", "after.json"],
        )
        self.assertIn("COST-04", findings_of(out))
        self.assertEqual(code, 0, out)

    def test_routing_claim_supported_when_output_moves_to_local(self):
        after = [
            {"task": "summarise", "model": "ollama-local", "input_tokens": 2000,
             "output_tokens": 500, "cached_input_tokens": 0, "cost": 0.0}
            for _ in range(10)
        ]
        code, out = run_cost(
            {"before.json": self.BEFORE, "after.json": after},
            args=["--before", "before.json", "--after", "after.json", "--method", "routing"],
        )
        self.assertEqual(code, 0, out)
        self.assertNotIn("COST-04", findings_of(out))


class TestSavingsPerCompletedTask(unittest.TestCase):
    """The saving is judged on cost per successfully completed task,
    not on the raw totals. These are the cases the old checker got
    wrong: it passed a cache claim when the bill rose, and it treated
    a volume change as a saving."""

    BEFORE = [
        {"task": "summarise", "model": "hosted-big", "input_tokens": 2000,
         "output_tokens": 500, "cached_input_tokens": 0, "cost": 3.5}
        for _ in range(10)
    ]

    def test_cache_share_up_but_bill_up_is_not_a_saving(self):
        # Cache share rises 0% -> 50%, but every task costs more
        # (3.50 -> 5.00). A higher cache share does not make a higher
        # bill a saving.
        after = [
            {"task": "summarise", "model": "hosted-big", "input_tokens": 4000,
             "output_tokens": 1000, "cached_input_tokens": 2000, "cost": 5.0}
            for _ in range(10)
        ]
        code, out = run_cost(
            {"before.json": self.BEFORE, "after.json": after},
            args=["--before", "before.json", "--after", "after.json", "--method", "cache"],
        )
        self.assertEqual(code, 1, out)
        self.assertIn("COST-04", findings_of(out))
        self.assertIn("cost per completed task rose from 3.50 to 5.00", out)

    def test_bill_up_fails_even_without_a_method_claim(self):
        after = [
            {"task": "summarise", "model": "hosted-big", "input_tokens": 4000,
             "output_tokens": 1000, "cached_input_tokens": 2000, "cost": 5.0}
            for _ in range(10)
        ]
        code, out = run_cost(
            {"before.json": self.BEFORE, "after.json": after},
            args=["--before", "before.json", "--after", "after.json"],
        )
        self.assertEqual(code, 1, out)
        self.assertIn("COST-04", findings_of(out))
        self.assertIn("no saving", out)

    def test_more_work_cheaper_per_task_is_a_saving(self):
        # The total rises (35 -> 50) only because twice the work ran.
        # Each completed task is cheaper (3.50 -> 2.50), so this is a
        # saving, not a failure.
        after = [
            {"task": "summarise", "model": "hosted-big", "input_tokens": 2000,
             "output_tokens": 500, "cached_input_tokens": 1000, "cost": 2.5}
            for _ in range(20)
        ]
        code, out = run_cost(
            {"before.json": self.BEFORE, "after.json": after},
            args=["--before", "before.json", "--after", "after.json", "--method", "cache"],
        )
        self.assertEqual(code, 0, out)
        self.assertNotIn("COST-04", findings_of(out))
        self.assertIn("Cost per completed task: 3.50 -> 2.50", out)

    def test_less_work_dearer_per_task_is_not_a_saving(self):
        # The total falls (35 -> 25) only because half the work ran.
        # Each completed task costs more (3.50 -> 5.00), so this is not
        # a saving however the total moved.
        after = [
            {"task": "summarise", "model": "hosted-big", "input_tokens": 2000,
             "output_tokens": 1000, "cached_input_tokens": 0, "cost": 5.0}
            for _ in range(5)
        ]
        code, out = run_cost(
            {"before.json": self.BEFORE, "after.json": after},
            args=["--before", "before.json", "--after", "after.json"],
        )
        self.assertEqual(code, 1, out)
        self.assertIn("COST-04", findings_of(out))
        self.assertIn("cost per completed task rose from 3.50 to 5.00", out)

    def test_failed_invocations_count_toward_cost_per_task(self):
        # Two of ten invocations failed. The money was still spent, so
        # cost per completed task is 35/8 = 4.38, not 35/10 = 3.50.
        after = ([dict(r, completed=False) for r in self.BEFORE[:2]]
                 + [dict(r) for r in self.BEFORE[2:]])
        code, out = run_cost(
            {"before.json": self.BEFORE, "after.json": after},
            args=["--before", "before.json", "--after", "after.json"],
        )
        self.assertEqual(code, 1, out)
        self.assertIn("COST-04", findings_of(out))
        self.assertIn("cost per completed task rose from 3.50 to 4.38", out)


class TestSavingsLogVerification(unittest.TestCase):
    """Both logs must verify against their token counts and prices
    before any savings verdict is issued. The old comparison summed
    the costs the logs reported, so a log that under-reported its bill
    passed as a saving."""

    BEFORE = [
        {"task": "summarise", "model": "hosted-big", "input_tokens": 2000,
         "output_tokens": 500, "cached_input_tokens": 0, "cost": 3.5}
        for _ in range(10)
    ]

    def test_same_usage_lower_reported_bill_is_flagged_not_a_saving(self):
        # Identical usage and prices, but the after log reports 2.0
        # per row where the recomputation says 3.5. The bill cannot
        # fall when nothing that determines it changed.
        after = [dict(r, cost=2.0) for r in self.BEFORE]
        code, out = run_cost(
            {"before.json": self.BEFORE, "after.json": after},
            args=["--before", "before.json", "--after", "after.json"],
        )
        self.assertEqual(code, 1, out)
        self.assertIn("COST-01", findings_of(out))
        self.assertIn("no savings verdict", out)
        self.assertNotIn("Savings: before", out)

    def test_wrong_cost_in_after_log_blocks_a_real_looking_saving(self):
        # Nine rows show a real caching saving (3.5 -> 2.5), but one
        # row reports 0.5 where the recomputation says 2.5. The totals
        # still look like a saving — the run must fail anyway.
        after = [
            {"task": "summarise", "model": "hosted-big", "input_tokens": 2000,
             "output_tokens": 500, "cached_input_tokens": 1000, "cost": 2.5}
            for _ in range(9)
        ] + [
            {"task": "summarise", "model": "hosted-big", "input_tokens": 2000,
             "output_tokens": 500, "cached_input_tokens": 1000, "cost": 0.5}
        ]
        code, out = run_cost(
            {"before.json": self.BEFORE, "after.json": after},
            args=["--before", "before.json", "--after", "after.json", "--method", "cache"],
        )
        self.assertEqual(code, 1, out)
        self.assertIn("COST-01", findings_of(out))
        self.assertIn("no savings verdict", out)
        self.assertNotIn("Savings: before", out)

    def test_wrong_cost_in_before_log_blocks_the_verdict_too(self):
        before = [dict(r, cost=2.0) for r in self.BEFORE]  # recomputation says 3.5
        after = [
            {"task": "summarise", "model": "hosted-big", "input_tokens": 2000,
             "output_tokens": 500, "cached_input_tokens": 1000, "cost": 2.5}
            for _ in range(10)
        ]
        code, out = run_cost(
            {"before.json": before, "after.json": after},
            args=["--before", "before.json", "--after", "after.json", "--method", "cache"],
        )
        self.assertEqual(code, 1, out)
        self.assertIn("COST-01", findings_of(out))
        self.assertIn("no savings verdict", out)
        self.assertNotIn("Savings: before", out)

    def test_verified_logs_still_get_a_verdict(self):
        # Guard against the gate blocking honest logs: both logs verify,
        # so the comparison proceeds and the real saving passes.
        after = [
            {"task": "summarise", "model": "hosted-big", "input_tokens": 2000,
             "output_tokens": 500, "cached_input_tokens": 1000, "cost": 2.5}
            for _ in range(10)
        ]
        code, out = run_cost(
            {"before.json": self.BEFORE, "after.json": after},
            args=["--before", "before.json", "--after", "after.json", "--method", "cache"],
        )
        self.assertEqual(code, 0, out)
        self.assertIn("Savings: before", out)

    def test_unverifiable_row_in_after_log_withholds_the_verdict(self):
        # Nine rows show a real caching saving, but the tenth row is
        # missing its cost, so it cannot be verified. The old checker
        # skipped it and issued the verdict on the other nine. Now the
        # run reports incomplete coverage and withholds the verdict.
        after = [
            {"task": "summarise", "model": "hosted-big", "input_tokens": 2000,
             "output_tokens": 500, "cached_input_tokens": 1000, "cost": 2.5}
            for _ in range(9)
        ] + [
            {"task": "summarise", "model": "hosted-big", "input_tokens": 2000,
             "output_tokens": 500, "cached_input_tokens": 1000}
        ]
        code, out = run_cost(
            {"before.json": self.BEFORE, "after.json": after},
            args=["--before", "before.json", "--after", "after.json", "--method", "cache"],
        )
        self.assertEqual(code, 1, out)
        self.assertIn("COST-05", findings_of(out))
        self.assertIn("COST-04", findings_of(out))
        self.assertIn("incomplete coverage", out)
        self.assertIn("no savings verdict", out)
        self.assertNotIn("Savings: before", out)

    def test_unverifiable_row_in_before_log_withholds_the_verdict_too(self):
        # A negative token count in the before log cannot be verified
        # either — the block applies to both logs, not just the after.
        before = list(self.BEFORE[:9]) + [
            {"task": "summarise", "model": "hosted-big", "input_tokens": -2000,
             "output_tokens": 500, "cached_input_tokens": 0, "cost": 3.5}
        ]
        after = [
            {"task": "summarise", "model": "hosted-big", "input_tokens": 2000,
             "output_tokens": 500, "cached_input_tokens": 1000, "cost": 2.5}
            for _ in range(10)
        ]
        code, out = run_cost(
            {"before.json": before, "after.json": after},
            args=["--before", "before.json", "--after", "after.json", "--method", "cache"],
        )
        self.assertEqual(code, 1, out)
        self.assertIn("COST-05", findings_of(out))
        self.assertIn("incomplete coverage", out)
        self.assertIn("no savings verdict", out)
        self.assertNotIn("Savings: before", out)

    def test_skipped_row_count_is_reported(self):
        # The verdict message must say how many rows were skipped and
        # in which log, so the reader knows what is missing.
        after = [
            {"task": "summarise", "model": "hosted-big", "input_tokens": 2000,
             "output_tokens": 500, "cached_input_tokens": 1000, "cost": 2.5}
            for _ in range(8)
        ] + [
            {"task": "summarise", "model": "hosted-big", "input_tokens": 2000,
             "output_tokens": 500, "cached_input_tokens": 1000},
            {"task": "summarise", "model": "hosted-big", "input_tokens": 2000,
             "output_tokens": 500, "cached_input_tokens": 1000},
        ]
        code, out = run_cost(
            {"before.json": self.BEFORE, "after.json": after},
            args=["--before", "before.json", "--after", "after.json"],
        )
        self.assertEqual(code, 1, out)
        self.assertIn("2 row(s) could not be verified", out)
        self.assertIn("after.json", out)

    def test_row_value_too_large_for_a_float_withholds_the_verdict(self):
        after = [
            {"task": "summarise", "model": "hosted-big", "input_tokens": 2000,
             "output_tokens": 500, "cached_input_tokens": 1000, "cost": 2.5}
            for _ in range(9)
        ] + [
            {"task": "summarise", "model": "hosted-big", "input_tokens": 2000,
             "output_tokens": 500, "cached_input_tokens": 1000, "cost": 10 ** 400}
        ]
        code, out, err = run_cost(
            {"before.json": self.BEFORE, "after.json": after},
            args=["--before", "before.json", "--after", "after.json", "--method", "cache"],
            with_stderr=True,
        )
        self.assertEqual(err, "")
        self.assertEqual(code, 1, out)
        self.assertIn("COST-05", findings_of(out))
        self.assertIn("COST-04", findings_of(out))
        self.assertIn("incomplete coverage", out)
        self.assertNotIn("Savings: before", out)


class TestCompletedValidation(unittest.TestCase):
    """Only a boolean true counts as completed. A missing field also
    counts, as in older logs — but null, the string "false", or a
    number is not a completion status: the row cannot be verified, so
    it is skipped and the savings verdict is withheld."""

    BEFORE = [
        {"task": "summarise", "model": "hosted-big", "input_tokens": 2000,
         "output_tokens": 500, "cached_input_tokens": 0, "cost": 3.5}
        for _ in range(10)
    ]

    def _after_with_completed(self, value, present=True):
        after = []
        for r in self.BEFORE:
            row = dict(r)
            if present:
                row["completed"] = value
            after.append(row)
        return after

    def _run_pair(self, after):
        return run_cost(
            {"before.json": self.BEFORE, "after.json": after},
            args=["--before", "before.json", "--after", "after.json"],
        )

    def test_completed_null_is_skipped_and_withholds_the_verdict(self):
        code, out = self._run_pair(self._after_with_completed(None))
        self.assertEqual(code, 1, out)
        self.assertIn("invalid 'completed' value", out)
        self.assertIn("incomplete coverage", out)
        self.assertIn("no savings verdict", out)
        self.assertNotIn("Savings: before", out)

    def test_completed_string_false_is_skipped_and_withholds_the_verdict(self):
        code, out = self._run_pair(self._after_with_completed("false"))
        self.assertEqual(code, 1, out)
        self.assertIn("invalid 'completed' value", out)
        self.assertIn("no savings verdict", out)
        self.assertNotIn("Savings: before", out)

    def test_completed_true_and_missing_field_both_count_as_completed(self):
        # Nine rows say completed=true, one omits the field (older log
        # shape). Both count, the denominator is 10, and the identical
        # logs produce a verdict instead of a withheld one.
        after = self._after_with_completed(True)[:9]
        after.append(dict(self.BEFORE[0]))
        code, out = self._run_pair(after)
        self.assertEqual(code, 0, out)
        self.assertIn("10 completed", out)


class TestCacheWritePricing(unittest.TestCase):
    """A cache write costs more than plain input — 1.25x the base rate
    for a short-lived cache on Anthropic and OpenAI, 2x for Anthropic's
    1-hour cache, 2.5x for OpenAI's 12-hour cache (vendor pricing
    pages, read 2026-12-04). The recomputation must price the write
    on its own line, and a log that ignores it must not verify."""

    def test_write_tokens_priced_at_1_25x_by_default(self):
        # 2,000 in, 1,000 of them a cache write, 500 out:
        # 1,000 plain at 1 + 1,000 written at 1.25 + 500 out at 3
        # = 1.00 + 1.25 + 1.50 = 3.75.
        rows = [{"task": "qa", "model": "hosted-big", "input_tokens": 2000,
                 "output_tokens": 500, "cached_input_tokens": 0,
                 "cache_write_tokens": 1000, "cost": 3.75}]
        code, out = run_cost({"costs.json": rows}, args=["costs.json"])
        self.assertEqual(code, 0, out)
        self.assertNotIn("COST-01", findings_of(out))

    def test_stated_cost_that_ignores_the_write_is_caught(self):
        # Same row, but the log charges only the plain input and the
        # output (1.00 + 1.50 = 2.50) and pretends the write was free.
        rows = [{"task": "qa", "model": "hosted-big", "input_tokens": 2000,
                 "output_tokens": 500, "cached_input_tokens": 0,
                 "cache_write_tokens": 1000, "cost": 2.5}]
        code, out = run_cost({"costs.json": rows}, args=["costs.json"])
        self.assertEqual(code, 1, out)
        self.assertIn("COST-01", findings_of(out))

    def test_long_lived_write_price_is_settable(self):
        # Anthropic's 1-hour write is 2x the input rate: 1,000 written
        # tokens cost 2.00, so the row costs 1.00 + 2.00 + 1.50 = 4.50.
        rows = [{"task": "qa", "model": "hosted-big", "input_tokens": 2000,
                 "output_tokens": 500, "cached_input_tokens": 0,
                 "cache_write_tokens": 1000, "cost": 4.5}]
        code, out = run_cost(
            {"costs.json": rows},
            args=["costs.json", "--prices", '{"cache_write_per_1k": 2}'])
        self.assertEqual(code, 0, out)
        self.assertNotIn("COST-01", findings_of(out))

    def test_write_tokens_above_input_are_unverifiable(self):
        rows = [dict(GOOD_ROWS[0], cache_write_tokens=3000, cost=3.5)]
        code, out = run_cost({"costs.json": rows}, args=["costs.json"])
        self.assertIn("COST-05", findings_of(out))
        self.assertIn("cache_write_tokens above input_tokens", out)

    def test_cached_plus_write_above_input_are_unverifiable(self):
        rows = [dict(GOOD_ROWS[1], cache_write_tokens=1500, cost=2.5)]
        code, out = run_cost({"costs.json": rows}, args=["costs.json"])
        self.assertIn("COST-05", findings_of(out))
        self.assertIn("cached plus cache-write tokens above input_tokens", out)

    def test_verbose_prints_the_write_cost_on_its_own(self):
        rows = [{"task": "qa", "model": "hosted-big", "input_tokens": 2000,
                 "output_tokens": 500, "cached_input_tokens": 0,
                 "cache_write_tokens": 1000, "cost": 3.75}]
        code, out = run_cost({"costs.json": rows},
                             args=["costs.json", "--verbose"])
        self.assertEqual(code, 0, out)
        self.assertIn("write=1000", out)
        self.assertIn("cache-write cost 1.2500", out)

    def test_json_carries_cache_write_cost_as_its_own_field(self):
        rows = [{"task": "qa", "model": "hosted-big", "input_tokens": 2000,
                 "output_tokens": 500, "cached_input_tokens": 0,
                 "cache_write_tokens": 1000, "cost": 3.75}]
        code, out = run_cost({"costs.json": rows},
                             args=["costs.json", "--json"])
        data = json.loads(out)
        self.assertEqual(code, 0, out)
        self.assertEqual(data["cache_write_tokens"], 1000)
        self.assertAlmostEqual(data["cache_write_cost"], 1.25)
        self.assertAlmostEqual(data["cache_read_saving"], 0.0)
        # COST-06 judges the write surcharge (1000 x (1.25 - 1.0) / 1k),
        # not the whole write cost: the net is the balance judged.
        self.assertAlmostEqual(data["cache_write_surcharge"], 0.25)
        self.assertAlmostEqual(data["cache_net"], -0.25)

    def test_text_report_prints_the_write_cost_line(self):
        rows = [{"task": "qa", "model": "hosted-big", "input_tokens": 2000,
                 "output_tokens": 500, "cached_input_tokens": 1000,
                 "cache_write_tokens": 100, "cost": 2.525}]
        code, out = run_cost({"costs.json": rows}, args=["costs.json"])
        self.assertEqual(code, 0, out)
        self.assertIn("Cache-write cost: 0.12", out)


class TestCacheWriteEconomics(unittest.TestCase):
    """Gap 6: flag low-hit-rate caching when the write surcharge
    exceeds the read saving. Each write is read too rarely to cover
    its 1.25x premium, so caching loses money even when the totals
    look like a saving."""

    BEFORE = [
        {"task": "summarise", "model": "hosted-big", "input_tokens": 2000,
         "output_tokens": 500, "cached_input_tokens": 0, "cost": 3.5}
        for _ in range(10)
    ]

    def _after(self, cached, written):
        # Uncached input is 2000 - cached - written; cached reads are
        # free at the default prices, writes cost 1.25 per 1k.
        cost = ((2000 - cached - written) * 1.0 + written * 1.25
                + 500 * 3.0) / 1000.0
        return [
            {"task": "summarise", "model": "hosted-big", "input_tokens": 2000,
             "output_tokens": 500, "cached_input_tokens": cached,
             "cache_write_tokens": written, "cost": cost}
            for _ in range(10)
        ]

    def test_cache_claim_fails_when_writes_cost_more_than_reads_save(self):
        # Every call writes 1,000 tokens (1.25, a surcharge of 0.25 over
        # plain input) and reads only 100 back (saving 0.10): caching
        # loses 0.15 per call. The claimed saving ignores the premium
        # that produced it, so the cache claim must fail.
        code, out = run_cost(
            {"before.json": self.BEFORE, "after.json": self._after(100, 1000)},
            args=["--before", "before.json", "--after", "after.json",
                  "--method", "cache"],
        )
        self.assertEqual(code, 1, out)
        self.assertIn("COST-06", findings_of(out))
        self.assertIn("cache writes cost 12.50", out)
        self.assertIn("write surcharge 2.50", out)
        self.assertIn("saved only 1.00", out)

    def test_cache_claim_passes_when_reads_cover_the_writes(self):
        # Each call writes 100 tokens (0.125) and reads 1,000 back
        # (saving 1.00): ten reads per write, caching is well ahead.
        code, out = run_cost(
            {"before.json": self.BEFORE, "after.json": self._after(1000, 100)},
            args=["--before", "before.json", "--after", "after.json",
                  "--method", "cache"],
        )
        self.assertEqual(code, 0, out)
        self.assertNotIn("COST-06", findings_of(out))

    def test_net_negative_caching_warns_when_no_method_claimed(self):
        # Caching loses 0.15 per call (surcharge 0.25, reads save 0.10)
        # while shorter outputs (500 -> 400 tokens) cut cost per task:
        # something else saved the money, caching did not.
        after = [dict(r, output_tokens=400, cost=r["cost"] - 0.3)
                 for r in self._after(100, 1000)]
        code, out = run_cost(
            {"before.json": self.BEFORE, "after.json": after},
            args=["--before", "before.json", "--after", "after.json"],
        )
        self.assertEqual(code, 0, out)
        self.assertIn("COST-06", findings_of(out))
        self.assertIn("caching lost money net of the write premium", out)

    def test_cached_reads_with_no_write_tokens_recorded_warn(self):
        # The after log shows 1,000 cached tokens per row but records
        # no writes at all: the premium is unaccounted for, not zero.
        after = [
            {"task": "summarise", "model": "hosted-big", "input_tokens": 2000,
             "output_tokens": 500, "cached_input_tokens": 1000, "cost": 2.5}
            for _ in range(10)
        ]
        code, out = run_cost(
            {"before.json": self.BEFORE, "after.json": after},
            args=["--before", "before.json", "--after", "after.json",
                  "--method", "cache"],
        )
        self.assertEqual(code, 0, out)
        self.assertIn("COST-06", findings_of(out))
        self.assertIn("no cache-write tokens recorded", out)

    def test_single_log_with_net_negative_caching_warns(self):
        code, out = run_cost(
            {"costs.json": self._after(100, 1000)}, args=["costs.json"])
        self.assertEqual(code, 0, out)
        self.assertIn("COST-06", findings_of(out))
        self.assertIn("caching lost money net of the write premium", out)

    def test_json_savings_carries_the_cache_balance(self):
        code, out = run_cost(
            {"before.json": self.BEFORE, "after.json": self._after(1000, 100)},
            args=["--before", "before.json", "--after", "after.json",
                  "--method", "cache", "--json"],
        )
        data = json.loads(out)
        self.assertEqual(code, 0, out)
        savings = data["savings"]
        self.assertAlmostEqual(savings["cache_write_cost_after"], 1.25)
        self.assertAlmostEqual(savings["cache_read_saving_after"], 10.0)
        self.assertAlmostEqual(savings["cache_write_surcharge_after"], 0.25)
        self.assertAlmostEqual(savings["cache_net_after"], 9.75)
        self.assertAlmostEqual(savings["cache_reads_per_write_after"], 10.0)


class TestDocumentedInvocation(unittest.TestCase):
    """The invocation the skill documents must be the one the script
    accepts. A positional before/after pair used to exit 2, and the
    script's own docstring once said --method caching, which argparse
    rejects. The documented command is read out of the docstring and
    run, so it cannot drift again without this test failing."""

    BEFORE = [
        {"task": "summarise", "model": "hosted-big", "input_tokens": 2000,
         "output_tokens": 500, "cached_input_tokens": 0, "cost": 3.5}
        for _ in range(10)
    ]
    AFTER = [
        {"task": "summarise", "model": "hosted-big", "input_tokens": 2000,
         "output_tokens": 500, "cached_input_tokens": 1000,
         "cache_write_tokens": 100, "cost": 2.525}
        for _ in range(10)
    ]

    def test_documented_before_after_invocation_runs(self):
        with open(SCRIPT, encoding="utf-8") as f:
            source = f.read()
        match = re.search(
            r"python3 cost-check\.py (--before before\.json --after after\.json --method \S+)",
            source,
        )
        self.assertIsNotNone(match, "docstring has no documented before/after invocation")
        args = match.group(1).split()
        method = args[args.index("--method") + 1]
        self.assertIn(method, ("cache", "routing", "filtering"))
        code, out = run_cost(
            {"before.json": self.BEFORE, "after.json": self.AFTER}, args=args)
        self.assertEqual(code, 0, out)
        self.assertIn("saving", out.lower())

    def test_positional_before_after_pair_is_rejected(self):
        code, out = run_cost(
            {"before.json": self.BEFORE, "after.json": self.AFTER},
            args=["before.json", "after.json", "--method", "cache"],
        )
        self.assertEqual(code, 2, out)


class TestRelativeTolerance(unittest.TestCase):
    """Round 3: a sub-cent row cannot hide inside an absolute tolerance."""

    PRICES = '{"input_per_1k": 0.003, "output_per_1k": 0.015, "cache_write_per_1k": 0.00375, "cached_input_per_1k": 0.0003}'

    def rows(self, factor, n=20):
        true = (1000 * 0.003 + 100 * 0.015) / 1000  # 0.0045 per call
        return [{"task": "triage", "model": "hosted-big", "input_tokens": 1000,
                 "output_tokens": 100, "cost": true * factor} for _ in range(n)]

    def run_rows(self, rows, extra=None):
        return run_cost({"costs.json": rows},
                        args=["costs.json", "--prices", self.PRICES] + (extra or []))

    def test_sub_cent_rows_under_reported_40_percent_fail(self):
        code, out = self.run_rows(self.rows(0.6))
        self.assertEqual(code, 1, out)
        self.assertIn("COST-01", findings_of(out))

    def test_row_off_by_0_4_percent_passes_and_0_6_fails(self):
        code, out = self.run_rows(self.rows(0.996))
        self.assertEqual(code, 0, out)
        code, out = self.run_rows(self.rows(0.994))
        self.assertEqual(code, 1, out)

    def test_rounded_log_passes_rows_but_total_is_still_held(self):
        rounded = [dict(r, cost=round(r["cost"], 3)) for r in self.rows(1.0)]  # 0.0045 -> 0.004
        code, out = self.run_rows(rounded)
        self.assertEqual(code, 1, out)          # 11% off per row, no rounding declared
        code, out = self.run_rows(rounded, ["--cost-decimals", "3"])
        self.assertEqual(code, 1, out)          # rows pass, the total does not
        self.assertIn("log total", out)
        ok = [dict(r, cost=round(r["cost"], 4)) for r in self.rows(1.0)]
        code, out = self.run_rows(ok, ["--cost-decimals", "4"])
        self.assertEqual(code, 0, out)

    def test_single_log_cached_reads_without_writes_warns(self):
        rows = [{"task": "qa", "model": "hosted-big", "input_tokens": 1000, "output_tokens": 100,
                 "cached_input_tokens": 400,
                 "cost": (600 * 0.003 + 400 * 0.0003 + 100 * 0.015) / 1000} for _ in range(5)]
        code, out = self.run_rows(rows)
        self.assertEqual(code, 0, out)
        self.assertIn("COST-06", findings_of(out))
        self.assertIn("no cache-write tokens recorded", out)

    def test_log_with_utf8_bom_is_read_and_unreadable_log_fails(self):
        good = "\ufeff" + json.dumps(self.rows(1.0))
        code, out = run_cost({"costs.json": good}, args=["costs.json", "--prices", self.PRICES])
        self.assertEqual(code, 0, out)
        code, out = run_cost({"costs.json": "{not json"}, args=["costs.json", "--prices", self.PRICES])
        self.assertEqual(code, 1, out)


if __name__ == "__main__":
    unittest.main()
