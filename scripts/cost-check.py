#!/usr/bin/env python3
"""Verify cost arithmetic: recompute every logged cost from its tokens.

This is the executable half of the token-economics-and-caching skill.
The skill says to treat cost per invocation as the unit that matters, to
log tokens, cache hits, cost and latency for every invocation, to measure
per task and rank tasks by total cost — and never to promise a saving
you have not measured. This script checks the arithmetic: it recomputes
each row's cost from its token counts and prices, aggregates cost by
task and model, and checks any claimed saving against the inputs that
actually changed — and against cost per successfully completed task,
so a cheaper total that completes fewer tasks is never called a saving.

Usage:
    python3 cost-check.py costs.json
    python3 cost-check.py costs.json --prices '{"input_per_1k": 1, "output_per_1k": 3}'
    python3 cost-check.py costs.json --prices-file prices.json --budget 500
    python3 cost-check.py --before before.json --after after.json --method caching
    python3 cost-check.py --self-test
    python3 cost-check.py costs.json --verbose   # print every recomputation
    python3 cost-check.py costs.json --json
    python3 cost-check.py costs.json --strict    # warnings also fail

Before any savings verdict the script verifies BOTH logs row by row:
it recomputes every row's cost from its token counts and prices in the
before log and in the after log, and if any row's reported cost differs
from its recomputation it fails the run and issues no savings verdict at
all — a log that under-reports its bill cannot pass as a saving. A row
that cannot be verified at all — missing fields, non-numeric values,
negative tokens — blocks the verdict the same way: the run reports
incomplete coverage (how many rows were skipped and why) and withholds
the savings verdict, because a saving judged on partial data is not a
saving. The verdict itself is computed from recomputed costs, never
from the costs the logs report.

Log format: a JSON list of rows, or {"rows": [...]}. Each row:
    {"task": ..., "model": ..., "input_tokens": N, "output_tokens": N,
     "cached_input_tokens": N, "cost": C, "completed": true}
cached_input_tokens is optional and defaults to 0. "completed" is
optional and defaults to true: it says whether the invocation finished
the task, and it must be a boolean — null, the string "false", or a
number is invalid and the row cannot be verified. A row that failed
still cost money, so cost per completed task divides the total cost of
every row by the number of completed rows. Prices are per 1,000 tokens; the default prices are the skill's
worked-example rates (1 unit per 1k input, 3 per 1k output, cached
input free), and the output always states which prices were used —
never quote a cost without its prices.

Exit code 0 means no failing check; 1 means at least one check failed.
With --strict, any warning also fails the run. Standard library only.

Checks:
    COST-01  FAIL  a row's stated cost does not match the recomputation;
                   a mismatch in either savings log blocks the savings
                   verdict entirely — no verdict is issued
    COST-02  FAIL  the worked-example self-test does not come out at 1,680
    COST-03  WARN  a single task's total cost exceeds --budget
    COST-04  FAIL  cost per completed task rose — no saving, whatever the
                   cache share did; or a claimed saving method (--method)
                   is not supported by the data; or either log failed
                   verification, so no savings verdict is issued at all;
                   or either log has unverifiable rows, so coverage is
                   incomplete and the verdict is withheld;
                   WARN when a saving exists but no step's inputs changed,
                   so it cannot be attributed
    COST-05  WARN  a row cannot be verified (missing fields, negative
                   tokens, cached tokens above input tokens, invalid
                   'completed' value) — in a single-log audit the row
                   is skipped and reported; in a savings comparison
                   the skipped row blocks the verdict (see COST-04)

A passing run means only that the arithmetic in these logs checks out
against these prices. It does not prove the system is cheap, the saving
is real, or the prices are right. Verify the prices against the bill.
"""

import argparse
import json
import os
import sys

DEFAULT_PRICES = {"input_per_1k": 1.0, "output_per_1k": 3.0, "cached_input_per_1k": 0.0}

CHECKS = {
    "COST-01": ("FAIL", "row cost does not match recomputation"),
    "COST-02": ("FAIL", "worked-example self-test"),
    "COST-03": ("WARN", "task exceeds budget"),
    "COST-04": ("FAIL", "saving method not supported by the data"),
    "COST-05": ("WARN", "row cannot be verified"),
}

# The skill's worked example, with its stated assumptions:
# 1,000 invocations, 2,000 input and 500 output tokens each,
# 1 unit per 1k input, 3 per 1k output.
SELF_TEST = {
    "invocations": 1000,
    "input_per_call": 2000,
    "output_per_call": 500,
    "input_per_1k": 1.0,
    "output_per_1k": 3.0,
    "cache_share": 0.5,      # half the input tokens cached...
    "cache_calls": 0.8,      # ...on 80 percent of calls
    "routing_share": 0.30,   # 30 percent of output moves to a free local model
    "filter_cut": 0.25,      # filtering cuts input tokens by a quarter
    "expected": {"baseline": 3500.0, "after_cache": 2700.0,
                 "after_routing": 1890.0, "after_filtering": 1680.0},
}


def load_prices(args):
    prices = dict(DEFAULT_PRICES)
    if args.prices_file:
        with open(args.prices_file, "r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            raise ValueError("prices file must hold a JSON object")
        prices.update({k: float(v) for k, v in data.items()})
    if args.prices:
        data = json.loads(args.prices)
        if not isinstance(data, dict):
            raise ValueError("--prices must be a JSON object")
        prices.update({k: float(v) for k, v in data.items()})
    return prices


def load_log(path):
    """Return (rows, error). Accepts a JSON list or {"rows": [...]}."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError) as e:
        return None, f"cannot read {path}: {e}"
    if isinstance(data, dict) and isinstance(data.get("rows"), list):
        return data["rows"], None
    if isinstance(data, list):
        return data, None
    return None, f"{path} is not a list of rows or {{\"rows\": [...]}}"


def is_free_model(model, free_models):
    low = (model or "").lower()
    if "local" in low or "ollama" in low:
        return True
    return any(frag.lower() in low for frag in free_models)


def recompute(row, prices, free_models):
    """Expected cost for one row. Returns (expected, problems)."""
    problems = []
    for field in ("task", "model", "input_tokens", "output_tokens", "cost"):
        if field not in row:
            problems.append(f"missing {field}")
    if problems:
        return None, problems
    # Only a boolean true counts as completed. A missing field counts
    # as completed, as in older logs — but null, the string "false" or
    # "true", or a number is not a completion status at all: the row
    # cannot be verified, so it is skipped and (in a comparison) blocks
    # the savings verdict. Counting null or "false" as completed would
    # inflate the denominator and fake a saving.
    if "completed" in row and not isinstance(row["completed"], bool):
        problems.append(f"invalid 'completed' value: {row['completed']!r} (must be true or false)")
    if problems:
        return None, problems
    try:
        inp = float(row["input_tokens"])
        out = float(row["output_tokens"])
        cached = float(row.get("cached_input_tokens") or 0)
        stated = float(row["cost"])
    except (TypeError, ValueError):
        return None, ["non-numeric token or cost value"]
    if inp < 0 or out < 0 or cached < 0:
        problems.append("negative token count")
    if cached > inp:
        problems.append("cached_input_tokens above input_tokens")
    if problems:
        return None, problems
    if is_free_model(row.get("model"), free_models):
        return 0.0, []
    uncached = max(inp - cached, 0.0)
    expected = (
        uncached * prices["input_per_1k"] / 1000.0
        + cached * prices.get("cached_input_per_1k", 0.0) / 1000.0
        + out * prices["output_per_1k"] / 1000.0
    )
    return expected, []


def close_enough(expected, stated):
    return abs(expected - stated) <= max(0.01, abs(expected) * 0.001)


def check_rows(rows, source, prices, free_models, verbose):
    """Return (findings, totals, by_task, by_model, checked, skipped)."""
    findings = []
    by_task = {}
    by_model = {}
    checked = 0
    skipped = 0
    for n, row in enumerate(rows, 1):
        expected, problems = recompute(row, prices, free_models)
        if expected is None:
            skipped += 1
            findings.append({
                "id": "COST-05", "severity": "WARN", "file": source, "line": n,
                "message": f"row {n} cannot be verified: {'; '.join(problems)}",
                "evidence": json.dumps(row)[:160],
                "remediation": "fix the row (task, model, input_tokens, output_tokens, cost) and re-run",
            })
            continue
        checked += 1
        stated = float(row["cost"])
        task = str(row.get("task", "?"))
        model = str(row.get("model", "?"))
        by_task.setdefault(task, {"rows": 0, "cost": 0.0, "input": 0.0, "output": 0.0})
        by_model.setdefault(model, {"rows": 0, "cost": 0.0, "input": 0.0, "output": 0.0})
        by_task[task]["rows"] += 1
        by_task[task]["cost"] += stated
        by_task[task]["input"] += float(row["input_tokens"])
        by_task[task]["output"] += float(row["output_tokens"])
        by_model[model]["rows"] += 1
        by_model[model]["cost"] += stated
        by_model[model]["input"] += float(row["input_tokens"])
        by_model[model]["output"] += float(row["output_tokens"])
        if verbose:
            print(
                f"row {n} {task}/{model} in={row['input_tokens']} "
                f"cached={row.get('cached_input_tokens') or 0} out={row['output_tokens']} "
                f"-> expected {expected:.4f} (stated {stated:.4f}, diff {stated - expected:+.4f})"
            )
        if not close_enough(expected, stated):
            findings.append({
                "id": "COST-01", "severity": "FAIL", "file": source, "line": n,
                "message": f"row {n} ({task}/{model}): stated cost {stated} does not match recomputation {expected:.4f}",
                "evidence": json.dumps(row)[:160],
                "remediation": "fix the logged cost or the token counts; re-run with --verbose to see the arithmetic",
            })
    return findings, by_task, by_model, checked, skipped


def self_test():
    """Recompute the skill's worked example step by step. Returns findings."""
    s = SELF_TEST
    inv = s["invocations"]
    total_in = inv * s["input_per_call"]
    total_out = inv * s["output_per_call"]
    baseline = (total_in * s["input_per_1k"] + total_out * s["output_per_1k"]) / 1000.0
    cached_tokens = total_in * s["cache_share"] * s["cache_calls"]
    after_cache = ((total_in - cached_tokens) * s["input_per_1k"]
                   + total_out * s["output_per_1k"]) / 1000.0
    # Routing moves 30% of calls to a free local model. A moved call
    # costs nothing at all — its input is free too, not just its
    # output. The old self-test removed only 30% of the output cost
    # and kept charging input for the moved calls, which is how the
    # worked example landed on 1,950 instead of 1,680. Price complete
    # calls: the hosted share is 70% of the input cost and 70% of the
    # output cost. Filtering then cuts the remaining hosted input by a
    # quarter (the moved calls cost nothing either way, so filtering
    # them changes nothing).
    hosted = 1.0 - s["routing_share"]
    after_routing = ((total_in - cached_tokens) * hosted * s["input_per_1k"]
                     + total_out * hosted * s["output_per_1k"]) / 1000.0
    after_filtering = ((total_in - cached_tokens) * hosted * (1 - s["filter_cut"]) * s["input_per_1k"]
                       + total_out * hosted * s["output_per_1k"]) / 1000.0
    steps = [
        ("baseline", baseline),
        ("after_cache", after_cache),
        ("after_routing", after_routing),
        ("after_filtering", after_filtering),
    ]
    findings = []
    detail = {}
    for name, value in steps:
        expected = s["expected"][name]
        ok = abs(value - expected) < 0.01
        detail[name] = {"computed": value, "expected": expected, "ok": ok}
        findings.append({
            "id": "COST-02", "severity": "PASS" if ok else "FAIL",
            "file": "token-economics-and-caching/SKILL.md", "line": 0,
            "message": f"worked example {name}: computed {value:.1f}, expected {expected:.1f}",
            "evidence": f"1,000 invocations, 2,000 in / 500 out tokens, 1 per 1k in, 3 per 1k out",
            "remediation": "" if ok else "fix the arithmetic in the skill's worked example",
        })
    total_ok = abs(after_filtering - 1680.0) < 0.01
    detail["total_ok"] = total_ok
    return findings, detail


def aggregate(rows, prices, free_models):
    """Totals and per-row averages used for savings attribution.

    "completed" counts the rows where the invocation finished the task
    (a missing "completed" field counts as completed, as in older logs).
    Only a boolean true counts: null, the string "false", or a number is
    invalid and the row is skipped before it reaches this count (see
    recompute), so the denominator can never be inflated by rows whose
    completion status is not actually recorded. The count is split so
    the report can show it honestly: "completed_measured" counts rows
    with an explicit boolean true, "completed_assumed" counts rows with
    the field missing, counted as successes only by the
    backwards-compatibility rule. Cost per completed task divides the
    total cost of EVERY row — a failed invocation still cost money — by
    the number of completed rows. That is the number a saving is judged
    on: a cheaper total that completes fewer tasks is not a saving.

    Totals here are RECOMPUTED costs, not the costs the log reports:
    total_cost sums what each row should have cost from its token
    counts and prices. savings_check verifies both logs row by row
    before calling this, so a mismatch has already failed the run by
    the time these totals are used — but even if it had not, the
    verdict would rest on recomputed numbers, never on supplied ones.
    """
    total_cost = 0.0
    total_in = total_cached = total_out = 0.0
    rows_ok = 0
    completed = 0
    completed_measured = 0
    completed_assumed = 0
    for row in rows:
        expected, problems = recompute(row, prices, free_models)
        if expected is None:
            continue
        rows_ok += 1
        if row.get("completed", True) is True:
            completed += 1
            if "completed" in row:
                completed_measured += 1
            else:
                completed_assumed += 1
        total_cost += expected
        total_in += float(row["input_tokens"])
        total_cached += float(row.get("cached_input_tokens") or 0)
        total_out += float(row["output_tokens"])
    if rows_ok == 0:
        return None
    return {
        "rows": rows_ok,
        "completed": completed,
        "completed_measured": completed_measured,
        "completed_assumed": completed_assumed,
        "cost": total_cost,
        "cost_per_completed": (total_cost / completed) if completed else None,
        "input_tokens": total_in,
        "cached_tokens": total_cached,
        "output_tokens": total_out,
        "avg_input": total_in / rows_ok,
        "cache_share": (total_cached / total_in) if total_in else 0.0,
        "avg_output": total_out / rows_ok,
    }


def savings_check(before_rows, after_rows, prices, free_models, method, before_path, after_path):
    """Compare a before/after pair. Returns (findings, summary).

    Before any verdict, BOTH logs are verified row by row: every row's
    reported cost is recomputed from its token counts and prices, and
    if any row in either log disagrees with its recomputation the run
    FAILS and no savings verdict is issued at all. A second log that
    reports a lower bill on the same usage and the same prices is a
    discrepancy to flag, not a saving — the bill cannot fall when
    nothing that determines it changed. A row that cannot be verified
    at all blocks the verdict the same way: the run reports incomplete
    coverage and withholds the verdict, because a saving judged on
    partial data is not a saving. The verdict below is then computed
    from recomputed costs (see aggregate), never from the costs the
    logs report.

    The saving is judged on cost per successfully completed task, not
    on the raw totals. Two logs rarely cover the same volume of work,
    so the totals are normalised first: a total that fell only because
    fewer tasks ran is not a saving, and a total that rose while the
    per-task cost fell is not a failure. What fails the run is spending
    more per completed task — even when the cache share rose, even when
    the total fell. Only once a real per-task saving exists does the
    method attribution run: a claimed method must have moved its own
    inputs in the claimed direction.
    """
    findings = []
    # Verify both logs first. check_rows recomputes every row and
    # flags COST-01 on any row whose stated cost is wrong; those
    # findings are returned as-is, so the discrepancy is visible with
    # its file and row. A row that cannot be verified at all — missing
    # fields, non-numeric values, negative tokens — is reported as
    # COST-05, and it blocks the verdict too: a saving judged on
    # partial data is not a saving, so incomplete coverage means no
    # savings verdict, whatever the remaining rows say.
    verify_findings = []
    skipped_total = 0
    skipped_detail = []
    for rows, path in ((before_rows, before_path), (after_rows, after_path)):
        f, _, _, _, skipped = check_rows(rows, path, prices, free_models, False)
        verify_findings.extend(f)
        skipped_total += skipped
        if skipped:
            skipped_detail.append(f"{skipped} in {os.path.basename(path)}")
    findings.extend(verify_findings)
    if skipped_total:
        findings.append({
            "id": "COST-04", "severity": "FAIL", "file": after_path, "line": 0,
            "message": f"no savings verdict: incomplete coverage — {skipped_total} row(s) could not be verified ({'; '.join(skipped_detail)})",
            "evidence": "the skipped rows are reported as COST-05 above",
            "remediation": "fix the unverifiable rows (missing fields, non-numeric values, negative tokens) and re-run — a saving judged on partial data is not a saving",
        })
        return findings, None
    if any(f["severity"] == "FAIL" for f in verify_findings):
        findings.append({
            "id": "COST-04", "severity": "FAIL", "file": after_path, "line": 0,
            "message": "no savings verdict: one of the two logs does not verify against its token counts and prices — fix the reported costs and re-run",
            "evidence": f"{sum(1 for f in verify_findings if f['severity'] == 'FAIL')} row(s) disagree with their recomputation",
            "remediation": "a lower reported bill on unchanged usage and prices is a discrepancy, not a saving — recompute the logs from tokens and prices before judging anything",
        })
        return findings, None
    before = aggregate(before_rows, prices, free_models)
    after = aggregate(after_rows, prices, free_models)
    if before is None or after is None:
        findings.append({
            "id": "COST-04", "severity": "WARN", "file": after_path, "line": 0,
            "message": "cannot compare before/after: one log has no verifiable rows",
            "evidence": "",
            "remediation": "fix the logs so every row has task, model, input_tokens, output_tokens and cost",
        })
        return findings, None
    if before["completed"] == 0 or after["completed"] == 0:
        findings.append({
            "id": "COST-04", "severity": "FAIL", "file": after_path, "line": 0,
            "message": "cost per completed task cannot be computed: "
                       f"{before['completed']} completed tasks before, {after['completed']} after",
            "evidence": f"before {before['rows']} rows, after {after['rows']} rows",
            "remediation": "log whether each invocation completed, and do not claim a saving from a run that completed nothing",
        })
        return findings, None
    cpc_before = before["cost_per_completed"]
    cpc_after = after["cost_per_completed"]
    saving_per_task = cpc_before - cpc_after
    saving = before["cost"] - after["cost"]
    summary = {
        "before_cost": before["cost"], "after_cost": after["cost"],
        "saving": saving,
        "saving_pct": (saving / before["cost"] * 100.0) if before["cost"] else 0.0,
        "before_completed": before["completed"], "after_completed": after["completed"],
        "before_completed_measured": before["completed_measured"],
        "before_completed_assumed": before["completed_assumed"],
        "after_completed_measured": after["completed_measured"],
        "after_completed_assumed": after["completed_assumed"],
        "cost_per_completed_before": cpc_before,
        "cost_per_completed_after": cpc_after,
        "saving_per_completed_task": saving_per_task,
    }
    # Which steps' inputs actually changed?
    cache_changed = after["cache_share"] > before["cache_share"] + 1e-9
    filtering_changed = after["avg_input"] < before["avg_input"] - 1e-9
    # Routing: did output move to a free model? Compare the share of
    # output tokens priced at zero between the two logs.
    def free_out(rows):
        total = priced = 0.0
        for row in rows:
            if is_free_model(row.get("model"), free_models):
                total += float(row.get("output_tokens") or 0)
            priced += float(row.get("output_tokens") or 0)
        return (total / priced) if priced else 0.0
    routing_changed = free_out(after_rows) > free_out(before_rows) + 1e-9
    changed = {
        "cache": cache_changed,
        "filtering": filtering_changed,
        "routing": routing_changed,
    }
    summary["changed"] = changed
    summary["cache_share_before"] = before["cache_share"]
    summary["cache_share_after"] = after["cache_share"]
    summary["avg_input_before"] = before["avg_input"]
    summary["avg_input_after"] = after["avg_input"]

    # The saving test, in order: first, did spending per completed task
    # actually fall? If it rose, there is no saving to attribute — the
    # claim fails whatever the cache share did. Second, if a method was
    # claimed, did that method's inputs actually change? A claimed
    # method that never happened fails even when nothing was saved.
    # Only then: a real per-task saving with a supported method passes.
    if saving_per_task < -1e-9:
        detail = (f"cost per completed task rose from {cpc_before:.2f} to {cpc_after:.2f} "
                  f"(totals {before['cost']:.2f} -> {after['cost']:.2f} over "
                  f"{before['completed']} -> {after['completed']} completed tasks)")
        if method:
            detail += f"; cache share moved {before['cache_share']:.0%} -> {after['cache_share']:.0%} in the meantime"
            findings.append({
                "id": "COST-04", "severity": "FAIL", "file": after_path, "line": 0,
                "message": f"claimed saving method '{method}' is not a saving: {detail}",
                "evidence": f"cache share {before['cache_share']:.2%} -> {after['cache_share']:.2%}, "
                            f"avg input {before['avg_input']:.0f} -> {after['avg_input']:.0f}",
                "remediation": "a higher cache share does not make a higher bill a saving — find why each task costs more before claiming anything",
            })
        else:
            findings.append({
                "id": "COST-04", "severity": "FAIL", "file": after_path, "line": 0,
                "message": f"no saving: {detail}",
                "evidence": f"cache share {before['cache_share']:.2%} -> {after['cache_share']:.2%}",
                "remediation": "compare cost per completed task, not raw totals, and find why each task costs more",
            })
        return findings, summary
    if method and not changed.get(method, False):
        reasons = {
            "cache": f"cached share did not rise ({before['cache_share']:.2%} -> {after['cache_share']:.2%})",
            "filtering": f"average input tokens per row did not fall ({before['avg_input']:.0f} -> {after['avg_input']:.0f})",
            "routing": "output did not move to a free/cheaper model",
        }
        findings.append({
            "id": "COST-04", "severity": "FAIL", "file": after_path, "line": 0,
            "message": f"claimed saving method '{method}' is not supported by the data: {reasons[method]}",
            "evidence": f"saving per completed task {saving_per_task:.2f} units, but the {method} inputs did not change",
            "remediation": "do not attribute the saving to that method; find which step's inputs actually changed",
        })
        return findings, summary
    if saving_per_task <= 1e-9:
        findings.append({
            "id": "COST-04", "severity": "WARN", "file": after_path, "line": 0,
            "message": f"no saving per completed task: cost per task is unchanged at {cpc_before:.2f} "
                       f"— the total moved {before['cost']:.2f} -> {after['cost']:.2f} only because "
                       f"the volume of completed work changed ({before['completed']} -> {after['completed']} tasks)",
            "evidence": f"cache share {before['cache_share']:.2%} -> {after['cache_share']:.2%}, "
                        f"avg input {before['avg_input']:.0f} -> {after['avg_input']:.0f}",
            "remediation": "do not present a volume change as a saving; judge the change on cost per completed task",
        })
        return findings, summary

    # A real per-task saving exists, and a claimed method (if any) moved
    # its inputs in the claimed direction.
    if method:
        findings.append({
            "id": "COST-04", "severity": "PASS", "file": after_path, "line": 0,
            "message": f"claimed saving method '{method}' is supported by the data",
            "evidence": f"saving per completed task {saving_per_task:.2f} units; {method} inputs changed in the claimed direction",
            "remediation": "",
        })
    elif not any(changed.values()):
        findings.append({
            "id": "COST-04", "severity": "WARN", "file": after_path, "line": 0,
            "message": f"saving of {saving_per_task:.2f} units per completed task cannot be attributed to cache, routing or filtering — no step's inputs changed",
            "evidence": f"cache share {before['cache_share']:.2%} -> {after['cache_share']:.2%}, avg input {before['avg_input']:.0f} -> {after['avg_input']:.0f}",
            "remediation": "do not claim a method caused the saving; check whether prices, models or the workload changed instead",
        })
    return findings, summary


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Verify cost arithmetic: recompute logged costs from tokens and prices."
    )
    parser.add_argument("path", nargs="?", default=".", help="cost log JSON file, or a directory of them (default: current directory)")
    parser.add_argument("--prices", default=None, help='JSON prices, e.g. {"input_per_1k": 1, "output_per_1k": 3}')
    parser.add_argument("--prices-file", default=None, help="JSON file with prices")
    parser.add_argument("--free-models", default="", help="comma-separated model name fragments priced at 0 (local/ollama models are always free)")
    parser.add_argument("--budget", type=float, default=None, help="warn when one task's total cost exceeds this")
    parser.add_argument("--before", default=None, help="before log for a savings comparison")
    parser.add_argument("--after", default=None, help="after log for a savings comparison")
    parser.add_argument("--method", choices=["cache", "routing", "filtering"], default=None,
                        help="the saving method being claimed; the script refuses the claim if its inputs did not change")
    parser.add_argument("--self-test", action="store_true", help="recompute the skill's worked example and assert 1,680")
    parser.add_argument("--verbose", action="store_true", help="print the recomputation for each row")
    parser.add_argument("--strict", action="store_true", help="warnings also fail the run")
    parser.add_argument("--json", action="store_true", help="print findings as JSON instead of text")
    args = parser.parse_args(argv)

    try:
        prices = load_prices(args)
    except (ValueError, OSError) as e:
        print(f"bad prices: {e}", file=sys.stderr)
        return 2
    free_models = [f.strip() for f in args.free_models.split(",") if f.strip()]

    if args.self_test:
        findings, detail = self_test()
        failed = sum(1 for f in findings if f["severity"] == "FAIL")
        if args.json:
            print(json.dumps({"self_test": detail, "failed": failed,
                              "findings": findings}, indent=2))
        else:
            print("worked-example self-test — token-economics-and-caching/SKILL.md\n")
            for f in findings:
                print(f"{f['severity']}  {f['id']}  {f['message']}")
            print(f"\nFinal total: {detail['after_filtering']['computed']:.1f} units "
                  f"(expected 1,680 — the old 1,950 figure was wrong: it kept "
                  f"charging input for calls moved to the free local model).")
            print(f"Cost per completed task: {detail['baseline']['computed'] / 1000:.2f} "
                  f"before -> {detail['after_filtering']['computed'] / 1000:.2f} after "
                  f"(all 1,000 invocations complete).")
            print("A passing self-test means only that this arithmetic checks out.")
        return 1 if failed else 0

    if bool(args.before) != bool(args.after):
        print("--before and --after must be given together", file=sys.stderr)
        return 2

    # Resolve the log(s) to check. With --before/--after, only an
    # explicitly given log file is also checked; a directory is not
    # scanned, so the comparison stays the whole run.
    sources = []
    path = os.path.abspath(args.path)
    if args.before and args.after and not os.path.isfile(path):
        sources = []
    elif os.path.isdir(path):
        for name in sorted(os.listdir(path)):
            if name.endswith(".json"):
                sources.append(os.path.join(path, name))
        if not sources:
            print(f"no .json logs in {path}", file=sys.stderr)
            return 2
    elif os.path.isfile(path):
        sources = [path]
    else:
        print(f"not a file or directory: {path}", file=sys.stderr)
        return 2

    findings = []
    by_task, by_model = {}, {}
    checked = skipped = 0
    all_rows = []
    # When a savings comparison runs, savings_check verifies both logs
    # row by row itself. A log file given both as the positional path
    # and as --before/--after must not be checked twice, so it is
    # excluded from the single-log scan here.
    if args.before and args.after:
        compared = {os.path.abspath(p) for p in (args.before, args.after)}
        sources = [s for s in sources if os.path.abspath(s) not in compared]
    for source in sources:
        rows, err = load_log(source)
        if err:
            findings.append({
                "id": "COST-05", "severity": "WARN", "file": source, "line": 0,
                "message": err, "evidence": "",
                "remediation": "fix the log file so it holds a JSON list of rows",
            })
            continue
        all_rows.extend(rows)
        f, t, m, c, s = check_rows(rows, source, prices, free_models, args.verbose)
        findings.extend(f)
        checked += c
        skipped += s
        for k, v in t.items():
            by_task.setdefault(k, {"rows": 0, "cost": 0.0, "input": 0.0, "output": 0.0})
            for field in ("rows", "cost", "input", "output"):
                by_task[k][field] += v[field]
        for k, v in m.items():
            by_model.setdefault(k, {"rows": 0, "cost": 0.0, "input": 0.0, "output": 0.0})
            for field in ("rows", "cost", "input", "output"):
                by_model[k][field] += v[field]

    if args.budget is not None:
        for task, agg in by_task.items():
            if agg["cost"] > args.budget:
                findings.append({
                    "id": "COST-03", "severity": "WARN", "file": sources[0], "line": 0,
                    "message": f"task '{task}' total cost {agg['cost']:.2f} exceeds budget {args.budget:.2f}",
                    "evidence": f"{agg['rows']} rows",
                    "remediation": "work on this task first — the skill says rank tasks by total cost, not unit cost",
                })

    savings = None
    if args.before and args.after:
        before_rows, err1 = load_log(args.before)
        after_rows, err2 = load_log(args.after)
        if err1 or err2:
            print(err1 or err2, file=sys.stderr)
            return 2
        f, savings = savings_check(before_rows, after_rows, prices, free_models,
                                   args.method, args.before, args.after)
        findings.extend(f)

    # Totals for the single-log scan, so the cost-per-success figure
    # carries its denominator: measured completions (explicit boolean
    # true) and assumed completions (field missing, counted as successes
    # only by the backwards-compatibility rule) are printed separately,
    # never folded into one number.
    totals = aggregate(all_rows, prices, free_models) if all_rows else None

    failed = sum(1 for f in findings if f["severity"] == "FAIL")
    warned = sum(1 for f in findings if f["severity"] == "WARN")
    total_cost = sum(v["cost"] for v in by_task.values())
    top_drivers = sorted(by_task.items(), key=lambda kv: kv[1]["cost"], reverse=True)[:5]

    if args.json:
        out = {
            "prices": prices,
            "rows_checked": checked,
            "rows_skipped": skipped,
            "total_cost": total_cost,
            "completed": totals["completed"] if totals else 0,
            "completed_measured": totals["completed_measured"] if totals else 0,
            "completed_assumed": totals["completed_assumed"] if totals else 0,
            "cost_per_completed": totals["cost_per_completed"] if totals else None,
            "by_task": by_task,
            "by_model": by_model,
            "top_drivers": [{"task": k, **v} for k, v in top_drivers],
            "savings": savings,
            "failed": failed,
            "warnings": warned,
            "findings": findings,
        }
        print(json.dumps(out, indent=2))
        return 1 if failed or (args.strict and warned) else 0

    print(f"cost check — prices: input {prices['input_per_1k']} / 1k, "
          f"output {prices['output_per_1k']} / 1k, "
          f"cached {prices.get('cached_input_per_1k', 0.0)} / 1k\n")
    for f in findings:
        loc = f"{f['file']}:{f['line']}" if f["line"] else f["file"]
        print(f"{f['severity']}  {f['id']}  {loc}  {f['message']}")
        if f["evidence"]:
            print(f"        {f['evidence'][:160]}")
        if f["remediation"]:
            print(f"        fix: {f['remediation']}")
    if top_drivers:
        print("\nTop cost drivers (by task):")
        for task, agg in top_drivers:
            print(f"  {task}: {agg['cost']:.2f} over {agg['rows']} rows")
    if savings is not None:
        print(f"\nSavings: before {savings['before_cost']:.2f} -> after {savings['after_cost']:.2f} "
              f"({savings['saving']:+.2f}, {savings['saving_pct']:+.1f}%)")
        print(f"Cost per completed task: {savings['cost_per_completed_before']:.2f} -> "
              f"{savings['cost_per_completed_after']:.2f} "
              f"({savings['saving_per_completed_task']:+.2f} per task, "
              f"{savings['before_completed']} -> {savings['after_completed']} completed tasks)")
        print(f"Completed tasks: before {savings['before_completed_measured']} measured + "
              f"{savings['before_completed_assumed']} assumed, after "
              f"{savings['after_completed_measured']} measured + "
              f"{savings['after_completed_assumed']} assumed (missing field)")
        changed = [k for k, v in savings["changed"].items() if v]
        print("Steps whose inputs changed: " + (", ".join(changed) if changed else "none"))
    if totals is not None:
        cpc = totals["cost_per_completed"]
        cpc_text = f"{cpc:.2f}" if cpc is not None else "cannot be computed (no completed tasks)"
        print(f"Cost per completed task: {cpc_text} "
              f"(completed: {totals['completed_measured']} measured + "
              f"{totals['completed_assumed']} assumed (missing field))")
    print(f"\nChecked {checked} rows ({skipped} skipped), total cost {total_cost:.2f}.")
    print(f"{failed} failed, {warned} warnings.")
    print("A passing run means only that the arithmetic in these logs checks out")
    print("against these prices. It does not prove the system is cheap, the")
    print("saving is real, or the prices are right — verify prices against the bill.")
    if failed or (args.strict and warned):
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
