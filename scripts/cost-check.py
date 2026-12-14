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
    python3 cost-check.py --before before.json --after after.json --method cache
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
     "cached_input_tokens": N, "cache_write_tokens": N, "cost": C, "completed": true}
input_tokens is the WHOLE input; cached_input_tokens and cache_write_tokens
are parts of it. Anthropic's usage reports them apart (its input_tokens is
the uncached part only), so log input_tokens + cache_read_input_tokens +
cache_creation_input_tokens as input_tokens. OpenAI's prompt_tokens already
includes cached_tokens.
cached_input_tokens is optional and defaults to 0. "completed" is
optional and defaults to true: it says whether the invocation finished
the task, and it must be a boolean — null, the string "false", or a
number is invalid and the row cannot be verified. A row that failed
still cost money, so cost per completed task divides the total cost of
every row by the number of completed rows. cache_write_tokens is
optional and defaults to 0: the tokens this invocation wrote to the
provider's prompt cache. A cache write costs MORE than plain input —
1.25x the base input rate for a short-lived cache on Anthropic and
OpenAI, 2x for Anthropic's 1-hour cache, 2.5x for OpenAI's 12-hour
cache (vendor pricing pages, read 2026-12-05) — so a row that reads
from cache without recording what it paid to write the cache
understates its bill, and a caching saving judged without the write
cost is not a saving. Prices are per 1,000 tokens; the default prices are the skill's
worked-example rates (1 unit per 1k input, 3 per 1k output, cached
input free, cache write 1.25 per 1k — the short-lived write premium),
and the output always states which prices were used —
never quote a cost without its prices. --prices and --prices-file take
a JSON object with any of six keys: input_per_1k, output_per_1k,
cached_input_per_1k, cache_write_per_1k, local_input_per_1k,
local_output_per_1k. A key left out keeps its default. Any other key,
a negative price, or a value that is not a number is refused with
exit 2 ("bad prices: ..."), so a misspelt key is never ignored. A long-lived cache needs its
own write price passed in: 2 per 1k for Anthropic's 1-hour cache,
2.5 per 1k for OpenAI's 12-hour cache, at the default input rate of 1.

Exit code 0 means no failing check; 1 means at least one check failed
(a log with no rows, a row that could not be verified, and a log that
cannot be read all fail: a run that checked nothing, or only part of a
log, is not a pass). 2 means the input could not be used: no log at
that path, bad prices, or --before without --after. 3 means the script
itself crashed. With --strict, any warning also fails the run.
Standard library only.

A model is priced at the local rate when a whole part of its name is
local, localhost, localai or ollama, or it matches --free-models. A
name that only contains those letters inside a longer word
("acme-localization-v2") is a hosted model. The report lists the
models it priced at the local rate.

Checks:
    COST-01  FAIL  a row's stated cost does not match the recomputation;
                   a mismatch in either savings log blocks the savings
                   verdict entirely — no verdict is issued
    COST-02  FAIL  the worked-example self-test does not come out at 1,748.25
    COST-03  WARN  a single task's total cost exceeds --budget
    COST-04  FAIL  cost per completed task rose — no saving, whatever the
                   cache share did; or a claimed saving method (--method)
                   is not supported by the data; or either log failed
                   verification, so no savings verdict is issued at all;
                   or either log has unverifiable rows, so coverage is
                   incomplete and the verdict is withheld; or either
                   log has no rows;
                   WARN when a saving exists but no step's inputs changed,
                   so it cannot be attributed
    COST-05  WARN  a row cannot be verified (missing fields, negative
                   tokens, cached tokens above input tokens, invalid
                   'completed' value, a token or cost value that is not
                   a finite number, a row that is not an object) — the
                   row is skipped and reported;
             FAIL  a single-log audit skipped at least one row
                   ("incomplete coverage: N of M rows"), a log has no
                   rows at all, or a log cannot be read; in a savings
                   comparison a skipped row blocks the verdict
                   (see COST-04)
    COST-06  FAIL  a claimed caching saving whose write surcharge
                   exceeds its read saving — caching lost money, so
                   the saving cannot be attributed to caching;
                   WARN when caching is net-negative but no method
                   was claimed, or when a log shows cached reads but
                   records no cache-write tokens at all, so the write
                   premium is unaccounted for

A passing run means only that the arithmetic in these logs checks out
against these prices. It does not prove the system is cheap, the saving
is real, or the prices are right. Verify the prices against the bill.
"""

import argparse
import json
import math
import os
import re
import sys

DEFAULT_PRICES = {"input_per_1k": 1.0, "output_per_1k": 3.0, "cached_input_per_1k": 0.0,
                  "cache_write_per_1k": 1.25,
                  # A local model costs its amortised GPU time; 0 until
                  # the caller passes that rate in --prices.
                  "local_input_per_1k": 0.0, "local_output_per_1k": 0.0}

CHECKS = {
    "COST-01": ("FAIL", "row cost does not match recomputation"),
    "COST-02": ("FAIL", "worked-example self-test"),
    "COST-03": ("WARN", "task exceeds budget"),
    "COST-04": ("FAIL", "saving method not supported by the data"),
    "COST-05": ("WARN", "row cannot be verified"),
    "COST-06": ("FAIL", "cache write surcharge exceeds read saving"),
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
    "cache_read_multiplier": 0.1,    # a cache read costs 0.1x the input price
    "cache_write_multiplier": 1.25,  # a cache write costs 1.25x the input price
    "routing_share": 0.30,   # 30 percent of calls move to a free local model
    "filter_cut": 0.25,      # filtering cuts input tokens by a quarter
    "expected": {"baseline": 3500.0, "after_cache": 2830.0,
                 "after_routing": 1981.0, "after_filtering": 1748.25},
}

NOT_FINITE_VALUE = "token or cost value is not a finite number"


def unique_keys(pairs):
    """object_pairs_hook for json: refuse the same key twice in one object.

    A JSON reader keeps the last of two equal keys without a word, so a
    file could state a failing value first and a passing value second
    and be judged on the second alone.
    """
    obj = {}
    for key, value in pairs:
        if key in obj:
            raise ValueError(f"duplicate key {key!r} in one JSON object: the file states it twice, keep one")
        obj[key] = value
    return obj


def price_number(key, value):
    """The price as a finite float of zero or more, or ValueError naming its key.

    A key outside DEFAULT_PRICES is refused: a misspelt key
    (input_per_1K) would otherwise be dropped and the default price
    used in its place without a word.
    """
    if key not in DEFAULT_PRICES:
        raise ValueError(f"unknown price key {key!r}; the price keys are " + ", ".join(DEFAULT_PRICES))
    try:
        number = math.nan if isinstance(value, bool) else float(value)
    except (TypeError, ValueError, OverflowError):
        number = math.nan
    if not math.isfinite(number):
        raise ValueError(f"{key} must be a number")
    if number < 0:
        raise ValueError(f"{key} must not be negative, got {value!r}")
    return number


def load_prices(args):
    prices = dict(DEFAULT_PRICES)
    if args.prices_file:
        with open(args.prices_file, "r", encoding="utf-8-sig") as f:
            try:
                data = json.load(f, object_pairs_hook=unique_keys)
            except RecursionError:
                raise ValueError("prices file is nested too deeply to read")
        if not isinstance(data, dict):
            raise ValueError("prices file must hold a JSON object")
        prices.update({k: price_number(k, v) for k, v in data.items()})
    if args.prices:
        try:
            data = json.loads(args.prices, object_pairs_hook=unique_keys)
        except RecursionError:
            raise ValueError("--prices is nested too deeply to read")
        if not isinstance(data, dict):
            raise ValueError("--prices must be a JSON object")
        prices.update({k: price_number(k, v) for k, v in data.items()})
    return prices


def local_rate_text(prices):
    """The local-model rate for the prices header line."""
    local_in = prices.get("local_input_per_1k", 0.0)
    local_out = prices.get("local_output_per_1k", 0.0)
    free = " (assumed free)" if local_in == 0 and local_out == 0 else ""
    return f"local {local_in} / {local_out} per 1k{free}"


def load_log(path):
    """Return (rows, error). Accepts a JSON list or {"rows": [...]}."""
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            data = json.load(f, object_pairs_hook=unique_keys)
    except (OSError, ValueError) as e:
        return None, f"cannot read {path}: {e}"
    except RecursionError:
        return None, f"cannot read {path}: the JSON is nested too deeply"
    if isinstance(data, dict) and isinstance(data.get("rows"), list):
        return data["rows"], None
    if isinstance(data, list):
        return data, None
    return None, f"{path} is not a list of rows or {{\"rows\": [...]}}"


LOCAL_NAME_PARTS = {"local", "localhost", "localai", "ollama"}


def is_free_model(model, free_models):
    """True when the model is priced at the local rate.

    A model counts as local when one whole part of its name (the runs of
    letters between digits and punctuation) is local, localhost, localai
    or ollama: "ollama/llama3.3", "llama3:local", "LOCAL_gpu-1". A name
    that only contains those letters inside a longer word
    ("acme-localization-v2", "glocal-large") is a hosted model and is
    priced as one. Fragments given with --free-models still match
    anywhere in the name, because the user chose them.
    """
    low = str(model or "").lower()
    if LOCAL_NAME_PARTS.intersection(re.findall(r"[a-z]+", low)):
        return True
    return any(frag.lower() in low for frag in free_models)


def local_rate_models(rows, free_models):
    """The model names in these rows that are priced at the local rate."""
    names = set()
    for row in rows or []:
        if isinstance(row, dict) and isinstance(row.get("model"), str) \
                and is_free_model(row["model"], free_models):
            names.add(row["model"])
    return sorted(names)


def recompute(row, prices, free_models):
    """Expected cost for one row. Returns (expected, problems)."""
    if not isinstance(row, dict):
        return None, ["row is not a JSON object"]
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
        written = float(row.get("cache_write_tokens") or 0)
        stated = float(row["cost"])
    except (TypeError, ValueError):
        return None, ["non-numeric token or cost value"]
    except OverflowError:
        return None, [NOT_FINITE_VALUE]
    if not all(math.isfinite(v) for v in (inp, out, cached, written, stated)):
        return None, [NOT_FINITE_VALUE]
    if inp < 0 or out < 0 or cached < 0 or written < 0:
        problems.append("negative token count")
    if cached > inp:
        problems.append("cached_input_tokens above input_tokens")
    if written > inp:
        problems.append("cache_write_tokens above input_tokens")
    if cached + written > inp:
        problems.append("cached plus cache-write tokens above input_tokens")
    if problems:
        return None, problems
    if is_free_model(row.get("model"), free_models):
        return (inp * prices.get("local_input_per_1k", 0.0)
                + out * prices.get("local_output_per_1k", 0.0)) / 1000.0, []
    # Cached reads and cache writes are both priced out of the input
    # tokens: a token is billed once, at exactly one of the plain,
    # cached-read, or cache-write rates. The write rate is a premium
    # over plain input (1.25x short-lived on Anthropic and OpenAI),
    # so leaving it out understates the bill of the call that filled
    # the cache — the call that pays before any saving exists.
    uncached = max(inp - cached - written, 0.0)
    expected = (
        uncached * prices["input_per_1k"] / 1000.0
        + cached * prices.get("cached_input_per_1k", 0.0) / 1000.0
        + written * prices.get("cache_write_per_1k", 0.0) / 1000.0
        + out * prices["output_per_1k"] / 1000.0
    )
    return expected, []


def cache_write_cost(row, prices, free_models=()):
    """What one row paid to write the cache. Returns 0.0 when the row
    records no write tokens or the model is free."""
    if is_free_model(row.get("model"), free_models):
        return 0.0
    try:
        written = float(row.get("cache_write_tokens") or 0)
    except (TypeError, ValueError):
        return 0.0
    return written * prices.get("cache_write_per_1k", 0.0) / 1000.0


def cache_write_surcharge(row, prices, free_models=()):
    """What one row paid to write the cache ABOVE what the same tokens
    would have cost as plain input: written tokens times (cache_write
    rate minus input rate, floored at 0). This is the extra money that
    caching cost, and the figure COST-06 weighs against the read saving.
    Zero for a free model or when writes cost no more than plain input."""
    if is_free_model(row.get("model"), free_models):
        return 0.0
    try:
        written = float(row.get("cache_write_tokens") or 0)
    except (TypeError, ValueError):
        return 0.0
    premium = max(0.0, prices.get("cache_write_per_1k", 0.0) - prices["input_per_1k"])
    return written * premium / 1000.0


def cache_read_saving(row, prices, free_models=()):
    """What one row saved by reading from cache instead of paying
    plain input price for those tokens. Zero when nothing was read."""
    if is_free_model(row.get("model"), free_models):
        return 0.0
    try:
        cached = float(row.get("cached_input_tokens") or 0)
    except (TypeError, ValueError):
        return 0.0
    return cached * (prices["input_per_1k"]
                     - prices.get("cached_input_per_1k", 0.0)) / 1000.0


def cache_economics(rows, prices, free_models):
    """The caching balance of a log: what its writes cost above plain
    input (the write surcharge) against what its reads saved; "net" is
    that balance, and the whole write cost is kept beside it as
    "write_cost". Returns a dict with write/read totals and
    the reads-per-write ratio (None when nothing was written). A
    cache that is written once and read rarely loses money: the write
    surcharge exceeds the read saving, and the ratio shows it."""
    write_cost = write_surcharge = read_saving = 0.0
    write_tokens = cached_tokens = 0.0
    for row in rows:
        if recompute(row, prices, free_models)[0] is None:
            continue
        write_cost += cache_write_cost(row, prices, free_models)
        write_surcharge += cache_write_surcharge(row, prices, free_models)
        read_saving += cache_read_saving(row, prices, free_models)
        write_tokens += float(row.get("cache_write_tokens") or 0)
        cached_tokens += float(row.get("cached_input_tokens") or 0)
    return {
        "write_cost": write_cost,
        "write_surcharge": write_surcharge,
        "read_saving": read_saving,
        "write_tokens": write_tokens,
        "cached_tokens": cached_tokens,
        "net": read_saving - write_surcharge,
        "reads_per_write": (cached_tokens / write_tokens) if write_tokens else None,
    }


REL_TOLERANCE = 0.005   # 0.5 percent, per row and for the log total


def close_enough(expected, stated, cost_decimals=None):
    # Relative tolerance (0.5%) with a tiny float-rounding floor so sub-cent
    # rows cannot be under-reported by 40% and still pass. A log that
    # rounds each cost to N decimals (--cost-decimals N) is allowed half
    # a unit of the last decimal per row; the log total is still held
    # to 0.5% (see total_mismatch), so rounding cannot hide a drift.
    allowed = max(1e-6, abs(expected) * REL_TOLERANCE)
    if cost_decimals is not None:
        allowed = max(allowed, 0.5 * 10 ** (-cost_decimals) + 1e-12)
    return math.isfinite(expected) and abs(expected - stated) <= allowed


def total_mismatch(expected_total, stated_total):
    """True when the stated log total is more than 0.5% from the recomputed one."""
    return abs(expected_total - stated_total) > max(1e-6, abs(expected_total) * REL_TOLERANCE)


def total_finding(source, stated_total, recomputed_total, checked, cost_decimals=None):
    """The COST-01 finding for a log whose stated total drifts from the recomputed one."""
    pct = (stated_total - recomputed_total) / recomputed_total * 100 if recomputed_total else 0.0
    if cost_decimals is not None:
        fix = (f"rounding each cost to {cost_decimals} decimals moved the total by more than 0.5 percent: "
               "log each cost with more decimals (or unrounded), or fix the prices")
    else:
        fix = "log each cost unrounded, or fix the prices; rows inside the per-row tolerance can still drift the total"
    return {
        "id": "COST-01", "severity": "FAIL", "file": source, "line": 0,
        "message": f"log total: stated costs sum to {stated_total:.6g} but the rows recompute to {recomputed_total:.6g} "
                   f"({pct:+.2f}%, allowed 0.5%)",
        "evidence": f"{checked} rows checked",
        "remediation": fix,
    }


def fmt_cost(value):
    """Two decimals for amounts of 1 or more, four significant digits below."""
    if value == 0 or abs(value) >= 1:
        return f"{value:.2f}"
    return f"{value:.4g}"


def check_rows(rows, source, prices, free_models, verbose, cost_decimals=None):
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
                f"cached={row.get('cached_input_tokens') or 0} "
                f"write={row.get('cache_write_tokens') or 0} out={row['output_tokens']} "
                f"-> expected {expected:.4f} (stated {stated:.4f}, diff {stated - expected:+.4f}, "
                f"cache-write cost {cache_write_cost(row, prices, free_models):.4f})"
            )
        if not close_enough(expected, stated, cost_decimals):
            findings.append({
                "id": "COST-01", "severity": "FAIL", "file": source, "line": n,
                "message": f"row {n} ({task}/{model}): stated cost {stated} does not match recomputation {expected:.6g}",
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
    # Caching: every call carries a shared prefix (cache_share of its
    # input). The cache_calls share of calls reads the prefix at the
    # cache-read multiplier; each call that misses writes it once at
    # the cache-write multiplier. The rest of the input is uncached.
    prefix_tokens = total_in * s["cache_share"]
    read_tokens = prefix_tokens * s["cache_calls"]
    write_tokens = prefix_tokens - read_tokens
    uncached_tokens = total_in - prefix_tokens
    input_rate = s["input_per_1k"] / 1000.0
    input_cost = (uncached_tokens * input_rate
                  + read_tokens * input_rate * s["cache_read_multiplier"]
                  + write_tokens * input_rate * s["cache_write_multiplier"])
    output_cost = total_out * s["output_per_1k"] / 1000.0
    after_cache = input_cost + output_cost
    # Routing moves routing_share of calls to a free local model. A
    # moved call costs nothing at all, input included, so the hosted
    # share (70%) of both the input cost and the output cost remains.
    # Filtering then cuts the remaining hosted input cost by filter_cut.
    hosted = 1.0 - s["routing_share"]
    after_routing = (input_cost + output_cost) * hosted
    after_filtering = (input_cost * hosted * (1 - s["filter_cut"])
                       + output_cost * hosted)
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
            "message": f"worked example {name}: computed {value:.2f}, expected {expected:.2f}",
            "evidence": "1,000 invocations, 2,000 in / 500 out tokens, 1 per 1k in, 3 per 1k out, cache reads 0.1x and cache writes 1.25x the input price",
            "remediation": "" if ok else "fix the arithmetic in the skill's worked example",
        })
    total_ok = abs(after_filtering - s["expected"]["after_filtering"]) < 0.01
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
    total_in = total_cached = total_out = total_written = 0.0
    total_write_cost = total_write_surcharge = total_read_saving = 0.0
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
        total_written += float(row.get("cache_write_tokens") or 0)
        total_write_cost += cache_write_cost(row, prices, free_models)
        total_write_surcharge += cache_write_surcharge(row, prices, free_models)
        total_read_saving += cache_read_saving(row, prices, free_models)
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
        "cache_write_tokens": total_written,
        "cache_write_cost": total_write_cost,
        "cache_write_surcharge": total_write_surcharge,
        "cache_read_saving": total_read_saving,
        "cache_net": total_read_saving - total_write_surcharge,
        "output_tokens": total_out,
        "avg_input": total_in / rows_ok,
        "cache_share": (total_cached / total_in) if total_in else 0.0,
        "avg_output": total_out / rows_ok,
    }


def savings_check(before_rows, after_rows, prices, free_models, method, before_path, after_path,
                  cost_decimals=None):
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
        f, by_task, _, checked, skipped = check_rows(rows, path, prices, free_models, False, cost_decimals)
        verify_findings.extend(f)
        # The same total rule as a single-log audit: rows that each sit
        # inside their own tolerance (half a unit of the last decimal
        # with --cost-decimals) must still add up to within 0.5 percent.
        if checked and not skipped and not f:
            stated_total = sum(v["cost"] for v in by_task.values())
            recomputed = aggregate(rows, prices, free_models)
            if recomputed is not None and total_mismatch(recomputed["cost"], stated_total):
                verify_findings.append(total_finding(path, stated_total, recomputed["cost"], checked, cost_decimals))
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
        empty = [os.path.basename(p) for rows, p in ((before_rows, before_path), (after_rows, after_path)) if not rows]
        findings.append({
            "id": "COST-04", "severity": "FAIL", "file": after_path, "line": 0,
            "message": "no savings verdict: a log has no rows, so there is nothing to compare"
                       + (f" ({', '.join(empty)})" if empty else ""),
            "evidence": f"before {len(before_rows)} rows, after {len(after_rows)} rows",
            "remediation": "give two logs that each hold at least one row with task, model, input_tokens, output_tokens and cost",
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
    # The caching balance of each log, on its own line: what the cache
    # writes cost against what the cached reads saved. A caching claim
    # that ignores the write premium is judged here, not on the totals.
    econ_before = cache_economics(before_rows, prices, free_models)
    econ_after = cache_economics(after_rows, prices, free_models)
    summary["cache_write_cost_before"] = econ_before["write_cost"]
    summary["cache_write_cost_after"] = econ_after["write_cost"]
    summary["cache_write_surcharge_before"] = econ_before["write_surcharge"]
    summary["cache_write_surcharge_after"] = econ_after["write_surcharge"]
    summary["cache_read_saving_before"] = econ_before["read_saving"]
    summary["cache_read_saving_after"] = econ_after["read_saving"]
    summary["cache_net_after"] = econ_after["net"]
    summary["cache_reads_per_write_after"] = econ_after["reads_per_write"]

    # The write-premium gate, before any method attribution: caching
    # that costs more to write than it saves on reads has lost money,
    # however the totals moved. A claimed caching saving in that case
    # fails outright, because the saving it claims ignores the premium
    # that produced it. With no method claimed the same finding is a
    # warning — something else may have saved the money, but caching
    # did not. And a log that shows cached reads while recording no
    # cache-write tokens at all cannot prove the premium was ever
    # paid: warn, so the reader knows the write cost is unaccounted
    # for rather than zero.
    if econ_after["cached_tokens"] > 0 and econ_after["write_tokens"] == 0 \
            and prices.get("cache_write_per_1k", 0.0) > prices["input_per_1k"]:
        findings.append({
            "id": "COST-06", "severity": "WARN", "file": after_path, "line": 0,
            "message": f"cached reads present ({econ_after['cached_tokens']:.0f} tokens) but no cache-write tokens recorded — the write premium ({prices.get('cache_write_per_1k', 0.0)} per 1k, above the plain input rate {prices['input_per_1k']}) is unaccounted for, so any caching saving is overstated",
            "evidence": f"cache_write_tokens is 0 on every row of {os.path.basename(after_path)}",
            "remediation": "log cache_write_tokens per invocation (Anthropic reports cache_creation_input_tokens, OpenAI reports the write in its usage), or set cache_write_per_1k to the input rate if writes are genuinely free on your provider",
        })
    if econ_after["write_surcharge"] > econ_after["read_saving"] + 1e-9:
        detail = (f"cache writes cost {econ_after['write_cost']:.2f} "
                  f"({econ_after['write_tokens']:.0f} tokens at "
                  f"{prices.get('cache_write_per_1k', 0.0)} per 1k), a write surcharge "
                  f"{econ_after['write_surcharge']:.2f} over the plain input rate "
                  f"{prices['input_per_1k']}, but cached reads "
                  f"saved only {econ_after['read_saving']:.2f} "
                  f"({econ_after['cached_tokens']:.0f} tokens) — net "
                  f"{econ_after['net']:+.2f}")
        if econ_after["reads_per_write"] is not None:
            detail += f", {econ_after['reads_per_write']:.2f} reads per write"
        if method == "cache":
            findings.append({
                "id": "COST-06", "severity": "FAIL", "file": after_path, "line": 0,
                "message": f"claimed saving method 'cache' is not a saving: {detail}",
                "evidence": "the write surcharge exceeds the read saving, so caching lost money",
                "remediation": "raise the hit rate so each write is read more than once, shorten the cached prefix to what is actually reused, or drop caching for this task — do not claim the write premium away",
            })
            return findings, summary
        findings.append({
            "id": "COST-06", "severity": "WARN", "file": after_path, "line": 0,
            "message": f"caching lost money net of the write premium: {detail}",
            "evidence": "the write surcharge exceeds the read saving",
            "remediation": "the saving, if any, came from another step — do not attribute it to caching until the write surcharge is covered by reads",
        })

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
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(encoding="utf-8", errors="backslashreplace")
            except (OSError, ValueError):
                pass
    parser = argparse.ArgumentParser(
        description="Verify cost arithmetic: recompute logged costs from tokens and prices."
    )
    parser.add_argument("path", nargs="?", default=".", help="cost log JSON file, or a directory of them (default: current directory)")
    parser.add_argument("--prices", default=None, help='JSON prices, e.g. {"input_per_1k": 1, "output_per_1k": 3}')
    parser.add_argument("--prices-file", default=None, help="JSON file with prices")
    parser.add_argument("--free-models", default="", help="comma-separated model name fragments treated as local models (names containing local/ollama always are); they are priced at local_input_per_1k / local_output_per_1k, default 0; pass your amortised GPU rate in --prices")
    parser.add_argument("--budget", type=float, default=None, help="warn when one task's total cost exceeds this")
    parser.add_argument("--before", default=None, help="before log for a savings comparison")
    parser.add_argument("--after", default=None, help="after log for a savings comparison")
    parser.add_argument("--method", choices=["cache", "routing", "filtering"], default=None,
                        help="the saving method being claimed; the script refuses the claim if its inputs did not change")
    parser.add_argument("--self-test", action="store_true", help="recompute the skill's worked example and assert 1,748.25")
    parser.add_argument("--verbose", action="store_true", help="print the recomputation for each row")
    parser.add_argument("--cost-decimals", type=int, default=None, metavar="N",
                        help="the log rounds each cost to N decimals: allow half a unit of the last decimal per row (the log total must still be within 0.5 percent)")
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
            print(f"\nFinal total: {detail['after_filtering']['computed']:.2f} units "
                  f"(expected {SELF_TEST['expected']['after_filtering']:.2f}).")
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
                "id": "COST-05", "severity": "FAIL", "file": source, "line": 0,
                "message": err, "evidence": "",
                "remediation": "fix the log file so it holds a JSON list of rows",
            })
            continue
        if not rows:
            # Fail closed: a log with no rows verified nothing.
            findings.append({
                "id": "COST-05", "severity": "FAIL", "file": source, "line": 0,
                "message": "the log has no rows: nothing was checked",
                "evidence": "",
                "remediation": "point the check at the log that holds the invocations (a JSON list of rows, or {\"rows\": [...]})",
            })
            continue
        all_rows.extend(rows)
        f, t, m, c, s = check_rows(rows, source, prices, free_models, args.verbose, args.cost_decimals)
        findings.extend(f)
        if s:
            # Fail closed: totals over part of a log are not an audit of it.
            findings.append({
                "id": "COST-05", "severity": "FAIL", "file": source, "line": 0,
                "message": f"incomplete coverage: {s} of {len(rows)} rows could not be verified, "
                           "so the totals below cover only the rest",
                "evidence": "each skipped row is listed as a COST-05 warning above",
                "remediation": "fix the skipped rows (task, model, input_tokens, output_tokens, cost as plain numbers) and re-run",
            })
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
    compared_rows = []
    if args.before and args.after:
        before_rows, err1 = load_log(args.before)
        after_rows, err2 = load_log(args.after)
        if err1 or err2:
            print(err1 or err2, file=sys.stderr)
            return 2
        compared_rows = before_rows + after_rows
        f, savings = savings_check(before_rows, after_rows, prices, free_models,
                                   args.method, args.before, args.after, args.cost_decimals)
        findings.extend(f)

    # Totals for the single-log scan, so the cost-per-success figure
    # carries its denominator: measured completions (explicit boolean
    # true) and assumed completions (field missing, counted as successes
    # only by the backwards-compatibility rule) are printed separately,
    # never folded into one number.
    totals = aggregate(all_rows, prices, free_models) if all_rows else None

    # Single-log cache check (not a savings comparison, which runs its
    # own COST-06 gate inside savings_check): flag a log whose cache
    # write surcharge (above plain input) exceeds what its cached reads saved. That is the
    # low-hit-rate case — each write is read too rarely to cover its
    # 1.25x premium — and it is a warning here, because a single log
    # makes no saving claim to fail.
    if totals is not None and not (args.before and args.after):
        if totals["cached_tokens"] > 0 and totals["cache_write_tokens"] == 0 \
                and prices.get("cache_write_per_1k", 0.0) > prices["input_per_1k"]:
            findings.append({
                "id": "COST-06", "severity": "WARN",
                "file": sources[0] if sources else ".", "line": 0,
                "message": f"cached reads present ({totals['cached_tokens']:.0f} tokens) but no cache-write tokens recorded — the write premium ({prices.get('cache_write_per_1k', 0.0)} per 1k, above the plain input rate {prices['input_per_1k']}) is unaccounted for",
                "evidence": f"cache_write_tokens is 0 across {totals['rows']} rows",
                "remediation": "log cache_write_tokens per invocation or set cache_write_per_1k to the input rate if writes are free",
            })
        if totals["cache_write_surcharge"] > totals["cache_read_saving"] + 1e-9:
            findings.append({
                "id": "COST-06", "severity": "WARN",
                "file": sources[0] if sources else ".", "line": 0,
                "message": f"caching lost money net of the write premium: writes cost {totals['cache_write_cost']:.2f} "
                           f"({totals['cache_write_tokens']:.0f} tokens at {prices.get('cache_write_per_1k', 0.0)} per 1k), "
                           f"a write surcharge {totals['cache_write_surcharge']:.2f} over the plain input rate {prices['input_per_1k']}, "
                           f"but cached reads saved only {totals['cache_read_saving']:.2f} "
                           f"(net {totals['cache_net']:+.2f})",
                "evidence": f"{totals['cached_tokens']:.0f} cached tokens read",
                "remediation": "raise the hit rate so each write is read more than once, or drop caching for this task — the write premium is real money, not an accounting detail",
            })

    total_cost = sum(v["cost"] for v in by_task.values())
    recomputed_total = totals["cost"] if totals else 0.0
    # Only when every row passed on its own: a row that already failed
    # COST-01 explains the gap, and one finding per cause is enough.
    row_failed = any(f["id"] == "COST-01" for f in findings)
    if totals is not None and not (args.before and args.after) and not row_failed \
            and total_mismatch(recomputed_total, total_cost):
        findings.append(total_finding(sources[0] if sources else ".", total_cost, recomputed_total,
                                      checked, args.cost_decimals))
    failed = sum(1 for f in findings if f["severity"] == "FAIL")
    warned = sum(1 for f in findings if f["severity"] == "WARN")
    local_models = local_rate_models(all_rows + compared_rows, free_models)
    top_drivers = sorted(by_task.items(), key=lambda kv: kv[1]["cost"], reverse=True)[:5]

    if args.json:
        out = {
            "prices": prices,
            "rows_checked": checked,
            "rows_skipped": skipped,
            "total_cost": total_cost,
            "recomputed_total_cost": recomputed_total,
            "completed": totals["completed"] if totals else 0,
            "completed_measured": totals["completed_measured"] if totals else 0,
            "completed_assumed": totals["completed_assumed"] if totals else 0,
            "cost_per_completed": totals["cost_per_completed"] if totals else None,
            "cache_write_tokens": totals["cache_write_tokens"] if totals else 0,
            "cache_write_cost": totals["cache_write_cost"] if totals else 0.0,
            "cache_write_surcharge": totals["cache_write_surcharge"] if totals else 0.0,
            "cache_read_saving": totals["cache_read_saving"] if totals else 0.0,
            "cache_net": totals["cache_net"] if totals else 0.0,
            "by_task": by_task,
            "by_model": by_model,
            "local_rate_models": local_models,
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
          f"cached {prices.get('cached_input_per_1k', 0.0)} / 1k, "
          f"cache-write {prices.get('cache_write_per_1k', 0.0)} / 1k, "
          f"{local_rate_text(prices)}\n")
    for f in findings:
        loc = f"{f['file']}:{f['line']}" if f["line"] else f["file"]
        print(f"{f['severity']}  {f['id']}  {loc}  {f['message']}")
        if f["evidence"]:
            print(f"        {f['evidence'][:160]}")
        if f["remediation"]:
            print(f"        fix: {f['remediation']}")
    if local_models:
        shown = ", ".join(local_models[:8]) + (f" and {len(local_models) - 8} more" if len(local_models) > 8 else "")
        print(f"\nPriced at the local rate ({local_rate_text(prices)}): {shown}")
        print("  A model is treated as local when a whole part of its name is local, localhost,")
        print("  localai or ollama, or it matches --free-models. Check that each one really is.")
    if top_drivers:
        print("\nTop cost drivers (by task):")
        for task, agg in top_drivers:
            print(f"  {task}: {fmt_cost(agg['cost'])} over {agg['rows']} rows")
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
        print(f"Cache writes: {savings['cache_write_cost_after']:.2f} paid after, "
              f"surcharge {savings['cache_write_surcharge_after']:.2f} over plain input "
              f"({savings['cache_write_cost_before']:.2f} paid, surcharge "
              f"{savings['cache_write_surcharge_before']:.2f} before); cached reads saved "
              f"{savings['cache_read_saving_after']:.2f} "
              f"({savings['cache_read_saving_before']:.2f} before); net after "
              f"{savings['cache_net_after']:+.2f}")
    if totals is not None:
        cpc = totals["cost_per_completed"]
        cpc_text = fmt_cost(cpc) if cpc is not None else "cannot be computed (no completed tasks)"
        print(f"Cost per completed task: {cpc_text} "
              f"(completed: {totals['completed_measured']} measured + "
              f"{totals['completed_assumed']} assumed (missing field))")
        if totals["cache_write_tokens"] or totals["cached_tokens"]:
            print(f"Cache-write cost: {totals['cache_write_cost']:.2f} "
                  f"({totals['cache_write_tokens']:.0f} tokens written, surcharge "
                  f"{totals['cache_write_surcharge']:.2f} over plain input); "
                  f"cached reads saved {totals['cache_read_saving']:.2f} "
                  f"(net {totals['cache_net']:+.2f})")
    print(f"\nChecked {checked} rows ({skipped} skipped), total cost {fmt_cost(total_cost)} stated, "
          f"{fmt_cost(recomputed_total)} recomputed.")
    print(f"{failed} failed, {warned} warnings.")
    print("A passing run means only that the arithmetic in these logs checks out")
    print("against these prices. It does not prove the system is cheap, the")
    print("saving is real, or the prices are right — verify prices against the bill.")
    if failed or (args.strict and warned):
        return 1
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as _exc:
        sys.stderr.write(f"internal error: {type(_exc).__name__}: {_exc}\n")
        raise SystemExit(3)
