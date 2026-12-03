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


def run_cost(files, args=None):
    """Create logs from {relative path: content}, run the check, return (code, out)."""
    with tempfile.TemporaryDirectory() as root:
        for rel, content in files.items():
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write(content if isinstance(content, str) else json.dumps(content))
        cmd = [sys.executable, SCRIPT] + (args or [])
        proc = subprocess.run(cmd, capture_output=True, text=True, cwd=root)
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
        self.assertEqual(code, 0, out)

    def test_json_output_has_shared_format(self):
        rows = [dict(GOOD_ROWS[0], cost=2.0)]
        code, out = run_cost({"costs.json": rows}, args=["costs.json", "--json"])
        data = json.loads(out)
        self.assertEqual(data["failed"], 1)
        finding = [f for f in data["findings"] if f["id"] == "COST-01"][0]
        for key in ("id", "severity", "file", "line", "message", "evidence", "remediation"):
            self.assertIn(key, finding)
        self.assertEqual(code, 1)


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
    def test_self_test_asserts_1680(self):
        # The worked example used to assert 1,950. That figure was
        # wrong: it removed only the output cost of the 30% of calls
        # moved to a free local model and kept charging their input.
        # A moved call costs nothing at all, so the correct total is
        # 3,500 -> 2,700 -> 1,890 -> 1,680 (630 input + 1,050 output).
        code, out = run_cost({}, args=["--self-test"])
        self.assertEqual(code, 0, out)
        self.assertIn("1680.0", out)
        self.assertIn("after_filtering: computed 1680.0, expected 1680.0", out)
        self.assertIn("Cost per completed task: 3.50 before -> 1.68 after", out)
        self.assertNotIn("1950.0", out)

    def test_self_test_steps_are_all_present(self):
        code, out = run_cost({}, args=["--self-test"])
        for step in ("baseline: computed 3500.0", "after_cache: computed 2700.0",
                     "after_routing: computed 1890.0"):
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


if __name__ == "__main__":
    unittest.main()
