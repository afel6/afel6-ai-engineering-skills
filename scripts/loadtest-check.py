#!/usr/bin/env python3
"""Validate a load-test result file the way load-testing says to.

This is the executable half of the load-testing skill: the skill tells
you to pre-register thresholds before the run, to read p99 instead of a
mean, and to print the request count beside every verdict. This script
checks the result file for exactly those things.

Usage:
    python3 loadtest-check.py results.json
    python3 loadtest-check.py results.json --json
    python3 loadtest-check.py --self-test
        # checks the skill's own illustrative example figures.

Input format (flat JSON, one object):
    {"tool": "k6",
     "duration_s": 600,
     "requests": 120000,
     "errors": 45,
     "p50_ms": 180,
     "p99_ms": 950,
     "p999_ms": 2100,
     "mean_ms": 210,
     "thresholds": {"p99_ms_max": 1000, "max_error_rate": 0.01}}

A k6 summary is also accepted, in either shape k6 writes. In the
handleSummary data object (JSON.stringify(data)),
metrics.http_req_duration.values carry avg, p(50), p(99) and p(99.9),
metrics.http_req_failed.values carry rate and passes (k6 counts a
Rate's true values as passes, and http_req_failed is true for a
failed request, so passes are the errors), metrics.http_reqs.values
carry count, and state.testRunDurationMs carries the duration in
milliseconds. A k6 run --summary-export file puts each metric's
values on the metric itself, names the rate "value" and has no state,
so its duration comes from a top-level duration_s or is reported
missing. Either format must carry a
top-level "thresholds" object with p99_ms_max and max_error_rate,
declared before the run — thresholds passed on the command line would
let someone pick a passing threshold after seeing the results, which
is exactly what the skill forbids.

Checks:
- LOAD-01 FAIL: zero requests recorded (the empty-evaluation lesson),
  a request count that is not a whole number, or a file that cannot
  be read.
- LOAD-02 FAIL: p99 absent, so only a mean is reported at best; or a
  negative latency, a p99 of 0, or percentiles out of order
  (p50 above p99, p99 above p99.9).
- LOAD-03 FAIL: declared thresholds missing or incomplete, a
  p99_ms_max that is not above 0, or a max_error_rate outside 0 to
  below 1 (5 written for 5 percent can never fire).
- LOAD-04 FAIL: error rate above the declared maximum, or the error
  count missing so the rate cannot be computed; or error figures that
  cannot be true: a negative or fractional count, more errors than
  requests, a rate outside 0 to 1, or a count and a rate that
  disagree by more than 0.0005 and 5 percent of the larger.
- LOAD-05 FAIL: p99 above the declared maximum.
- LOAD-06 WARN: p99.9 absent, so the tail beyond p99 is unmeasured.
- LOAD-07 WARN: duration missing, so the run length is unknown;
  FAIL when the duration is zero or negative.
- LOAD-08 PASS or INFO: headline summary, with the request count beside
  it. It is printed as PASS when no check failed on the file, and as
  INFO when one did: the figures of a failed run are never labelled
  PASS.

Exit code 0 means no failing check; 1 means at least one check
failed, which includes a result file that cannot be read (LOAD-01).
2 means no result file was given or the path does not exist. 3 means
the script itself crashed. With --strict, warnings also fail.
Standard library only.

A gate needs evidence: a run with zero requests and a threshold set
fails the gate instead of passing silently, because no evidence cannot
satisfy a minimum quality bar. The request count is printed beside
every verdict, so a reader can see how many requests the verdict
rests on.

What this script does NOT do: it does not judge whether the load was
realistic, whether the environment was production-like, whether the
thresholds were the right ones, or whether the system would survive
real traffic, a deploy, or a dependency outage. A passing run means
only that the implemented checks passed.
"""

import argparse
import json
import math
import os
import sys

CHECKS = {
    "LOAD-01": ("FAIL", "zero requests recorded"),
    "LOAD-02": ("FAIL", "p99 absent, only a mean reported"),
    "LOAD-03": ("FAIL", "declared thresholds missing or incomplete"),
    "LOAD-04": ("FAIL", "error rate above declared maximum"),
    "LOAD-05": ("FAIL", "p99 above declared maximum"),
    "LOAD-06": ("WARN", "p99.9 absent"),
    "LOAD-07": ("WARN", "duration missing"),
    "LOAD-08": ("PASS", "headline summary"),
}


def _number(value):
    """Return value as a float when it is a real number, else None."""
    if isinstance(value, bool):
        return None
    try:
        if isinstance(value, (int, float)) and math.isfinite(value):
            return float(value)
    except OverflowError:  # an integer too large for a float
        return None
    return None


def _k6_values(metrics, name):
    """One k6 metric's values. The handleSummary data object nests them
    under "values"; a --summary-export file puts them on the metric
    itself and names a Rate's rate "value". Anything else reads as no
    values."""
    metric = metrics.get(name)
    if not isinstance(metric, dict):
        return {}
    values = metric.get("values", metric)
    return values if isinstance(values, dict) else {}


def parse_result(obj):
    """Normalise a flat or k6-native result object.

    Returns (data, problems). data has keys: requests, errors,
    error_rate, p50_ms, p99_ms, p999_ms, mean_ms, duration_s,
    thresholds. problems is a list of messages about fields that
    could not be read at all.
    """
    data = {
        "requests": None, "errors": None, "error_rate": None,
        "p50_ms": None, "p99_ms": None, "p999_ms": None,
        "mean_ms": None, "duration_s": None, "thresholds": None,
        "error_rate_stated": None,
    }
    problems = []
    if not isinstance(obj, dict):
        return data, ["result file is not a JSON object"]

    metrics = obj.get("metrics") if isinstance(obj.get("metrics"), dict) else None
    if metrics is not None:
        values = _k6_values(metrics, "http_req_duration")
        data["mean_ms"] = _number(values.get("avg"))
        data["p50_ms"] = _number(values.get("p(50)"))
        data["p99_ms"] = _number(values.get("p(99)"))
        data["p999_ms"] = _number(values.get("p(99.9)"))
        # http_req_failed is a Rate that is true for a failed request.
        # k6 counts a Rate's true values as passes and its false values
        # as fails, so the error count is passes, not fails.
        failed_values = _k6_values(metrics, "http_req_failed")
        rate = _number(failed_values.get("rate"))
        data["error_rate"] = rate if rate is not None else _number(failed_values.get("value"))
        data["errors"] = _number(failed_values.get("passes"))
        data["requests"] = _number(_k6_values(metrics, "http_reqs").get("count"))
        if data["requests"] is None:
            problems.append("k6 summary has no http_reqs count")
        state = obj.get("state") if isinstance(obj.get("state"), dict) else None
        if state is not None:
            data["duration_s"] = _number(state.get("testRunDurationMs"))
            if data["duration_s"] is not None:
                data["duration_s"] = data["duration_s"] / 1000.0
    else:
        data["requests"] = _number(obj.get("requests"))
        data["errors"] = _number(obj.get("errors"))
        data["error_rate"] = _number(obj.get("error_rate"))
        data["p50_ms"] = _number(obj.get("p50_ms"))
        data["p99_ms"] = _number(obj.get("p99_ms"))
        data["p999_ms"] = _number(obj.get("p999_ms"))
        data["mean_ms"] = _number(obj.get("mean_ms"))
        data["duration_s"] = _number(obj.get("duration_s"))

    if data["duration_s"] is None:
        data["duration_s"] = _number(obj.get("duration_s"))
    data["error_rate_stated"] = data["error_rate"]
    if data["error_rate"] is None and data["requests"] and data["errors"] is not None:
        data["error_rate"] = data["errors"] / data["requests"]

    thresholds = obj.get("thresholds")
    if isinstance(thresholds, dict):
        data["thresholds"] = thresholds
    elif thresholds is not None:
        problems.append("'thresholds' is not an object")
    return data, problems


def evaluate(data, filename):
    """Run the checks over a parsed result. Returns (findings, summary)."""
    findings = []
    n_requests = data["requests"]
    n_scored = int(n_requests) if n_requests else 0

    # LOAD-01: zero requests recorded — the empty-evaluation lesson.
    if n_requests is None or n_requests <= 0:
        findings.append({
            "id": "LOAD-01",
            "severity": "FAIL",
            "file": filename,
            "line": 0,
            "message": "zero requests recorded, so no verdict can rest on this run",
            "evidence": f"requests: {n_requests}",
            "remediation": "Record at least one request: check the load generator actually sent traffic, and that the result file is the run you meant to check.",
        })
        return findings, {
            "n_requests": 0,
            "error_rate": None,
            "p99_ms": data["p99_ms"],
            "thresholds": data["thresholds"],
        }
    if n_requests != int(n_requests):
        findings.append({
            "id": "LOAD-01",
            "severity": "FAIL",
            "file": filename,
            "line": 0,
            "message": f"request count {n_requests:g} is not a whole number, so no verdict can rest on this run",
            "evidence": f"requests: {n_requests:g}",
            "remediation": "Record the number of requests the run sent, a whole number. A rate or a share pasted into the count field is not a count.",
        })
        return findings, {
            "n_requests": 0,
            "error_rate": None,
            "p99_ms": data["p99_ms"],
            "thresholds": data["thresholds"],
        }

    # LOAD-02: p99 absent — a mean hides the tail.
    if data["p99_ms"] is None:
        if data["mean_ms"] is not None:
            evidence = f"mean_ms: {data['mean_ms']:.1f}, p99_ms: absent"
        else:
            evidence = "no latency percentile reported at all"
        findings.append({
            "id": "LOAD-02",
            "severity": "FAIL",
            "file": filename,
            "line": 0,
            "message": "p99 is absent, so only a mean is reported at best, and a mean hides the tail",
            "evidence": evidence,
            "remediation": "Report p50, p99 and p99.9 from the load tool output, and never report a mean alone.",
        })

    latencies = [(name, data[key]) for name, key in
                 (("p50", "p50_ms"), ("mean", "mean_ms"), ("p99", "p99_ms"), ("p99.9", "p999_ms"))
                 if data[key] is not None]
    negative = [f"{name} {value:g}" for name, value in latencies if value < 0]
    if negative:
        findings.append({
            "id": "LOAD-02",
            "severity": "FAIL",
            "file": filename,
            "line": 0,
            "message": f"negative latency recorded: {', '.join(negative)} ms",
            "evidence": f"scored on {n_scored} requests",
            "remediation": "A request cannot take less than no time: check the result file against the load tool's own output.",
        })
    elif data["p99_ms"] == 0:
        findings.append({
            "id": "LOAD-02",
            "severity": "FAIL",
            "file": filename,
            "line": 0,
            "message": f"p99 is 0 ms on {n_scored} requests, so nothing was timed",
            "evidence": f"p50: {data['p50_ms']}, p99: {data['p99_ms']}, p99.9: {data['p999_ms']}",
            "remediation": "Check the load tool recorded response times, and that the percentiles were copied from its output.",
        })
    else:
        ordered = [(name, data[key]) for name, key in
                   (("p50", "p50_ms"), ("p99", "p99_ms"), ("p99.9", "p999_ms")) if data[key] is not None]
        wrong = [f"{a} {av:g} is above {b} {bv:g}" for (a, av), (b, bv) in zip(ordered, ordered[1:]) if av > bv]
        if wrong:
            findings.append({
                "id": "LOAD-02",
                "severity": "FAIL",
                "file": filename,
                "line": 0,
                "message": f"latency percentiles are out of order: {'; '.join(wrong)} ms",
                "evidence": f"scored on {n_scored} requests",
                "remediation": "A higher percentile cannot be faster than a lower one: check the fields were not swapped or taken from different runs.",
            })

    # LOAD-03: thresholds missing or incomplete — pre-registration.
    thresholds = data["thresholds"]
    p99_max = _number(thresholds.get("p99_ms_max")) if isinstance(thresholds, dict) else None
    err_max = _number(thresholds.get("max_error_rate")) if isinstance(thresholds, dict) else None
    if thresholds is None:
        findings.append({
            "id": "LOAD-03",
            "severity": "FAIL",
            "file": filename,
            "line": 0,
            "message": "no thresholds declared in the result file, so the pass bar was never pre-registered",
            "evidence": f"scored on {n_scored} requests",
            "remediation": "Write p99_ms_max and max_error_rate into the thresholds object before the run, and commit the file next to the test script.",
        })
    elif p99_max is None or err_max is None:
        missing = []
        if p99_max is None:
            missing.append("p99_ms_max")
        if err_max is None:
            missing.append("max_error_rate")
        findings.append({
            "id": "LOAD-03",
            "severity": "FAIL",
            "file": filename,
            "line": 0,
            "message": f"thresholds incomplete, missing: {', '.join(missing)}",
            "evidence": f"thresholds: {thresholds}",
            "remediation": "Declare both p99_ms_max and max_error_rate before the run; a half-declared gate is no gate.",
        })

    if p99_max is not None and p99_max <= 0:
        findings.append({
            "id": "LOAD-03",
            "severity": "FAIL",
            "file": filename,
            "line": 0,
            "message": f"threshold p99_ms_max is {p99_max:g}, not a latency above 0 ms",
            "evidence": f"thresholds: {thresholds}",
            "remediation": "Declare p99_ms_max as the slowest acceptable p99 in milliseconds.",
        })
        p99_max = None
    if err_max is not None and not 0 <= err_max < 1:
        findings.append({
            "id": "LOAD-03",
            "severity": "FAIL",
            "file": filename,
            "line": 0,
            "message": f"threshold max_error_rate is {err_max:g}, not a rate from 0 to below 1, so the error gate can never fire",
            "evidence": f"thresholds: {thresholds}",
            "remediation": "Declare max_error_rate as a fraction of requests: 0.05 is 5 percent, 0.001 is 0.1 percent.",
        })
        err_max = None

    # LOAD-04: the error figures must be possible and must agree with
    # each other before they are compared with the declared maximum.
    errors, stated = data["errors"], data["error_rate_stated"]
    error_problems = []
    if errors is not None and errors < 0:
        error_problems.append(f"error count {errors:g} is negative")
    elif errors is not None and errors != int(errors):
        error_problems.append(f"error count {errors:g} is not a whole number")
    elif errors is not None and errors > n_requests:
        error_problems.append(f"more errors than requests: {errors:g} errors on {n_scored} requests")
    if stated is not None and not 0 <= stated <= 1:
        error_problems.append(f"error rate {stated:g} is not a fraction from 0 to 1 (0.009 is 0.9 percent)")
    if not error_problems and errors is not None and stated is not None:
        computed = errors / n_requests
        # Gate on the worse of the two figures even when they agree
        # within the band below: at a strict maximum the band is as wide
        # as the maximum itself, so the stated rate alone could hide a
        # count that is over it.
        data["error_rate"] = max(computed, stated)
        if abs(computed - stated) > max(0.0005, 0.05 * max(computed, stated)):
            error_problems.append(
                f"error count and error rate disagree: {errors:g} errors on {n_scored} requests "
                f"is {computed:.4f}, but the stated rate is {stated:.4f}")
            # Judge the gate on the worse of the two figures.
            data["error_rate"] = max(computed, stated)
    for problem in error_problems:
        findings.append({
            "id": "LOAD-04",
            "severity": "FAIL",
            "file": filename,
            "line": 0,
            "message": problem,
            "evidence": f"errors: {errors}, error_rate: {stated}, requests: {n_scored}",
            "remediation": "Copy the error count and the error rate from the load tool's own output; they must describe the same run.",
        })

    # LOAD-04: error rate above the declared maximum, or uncomputable.
    if data["errors"] is None and data["error_rate"] is None:
        findings.append({
            "id": "LOAD-04",
            "severity": "FAIL",
            "file": filename,
            "line": 0,
            "message": "error count missing, so the error rate cannot be computed",
            "evidence": f"scored on {n_scored} requests",
            "remediation": "Record the error count in the result file, so the error rate is a number, not a guess.",
        })
    elif err_max is not None and data["error_rate"] is not None and data["error_rate"] > err_max:
        findings.append({
            "id": "LOAD-04",
            "severity": "FAIL",
            "file": filename,
            "line": 0,
            "message": f"error rate {data['error_rate']:.4f} exceeds the declared maximum {err_max:.4f}",
            "evidence": f"errors: {int(data['errors']) if data['errors'] is not None else 'unknown'} of {n_scored} requests",
            "remediation": "Do not ship. Find which requests failed, by endpoint and status code, and fix the failing path before re-running.",
        })

    # LOAD-05: p99 above the declared maximum.
    if p99_max is not None and data["p99_ms"] is not None and data["p99_ms"] > p99_max:
        findings.append({
            "id": "LOAD-05",
            "severity": "FAIL",
            "file": filename,
            "line": 0,
            "message": f"p99 {data['p99_ms']:.1f} ms exceeds the declared maximum {p99_max:.1f} ms",
            "evidence": f"p50: {data['p50_ms']}, mean: {data['mean_ms']}, scored on {n_scored} requests",
            "remediation": "Find the scarcest resource at the breaking step, fix it, and re-run; do not raise the threshold to fit the result.",
        })

    # LOAD-06: p99.9 absent — the tail beyond p99 is unmeasured.
    if data["p999_ms"] is None:
        findings.append({
            "id": "LOAD-06",
            "severity": "WARN",
            "file": filename,
            "line": 0,
            "message": "p99.9 is absent, so the tail beyond p99 is unmeasured",
            "evidence": f"p99: {data['p99_ms']}",
            "remediation": "Report p99.9 as well: timeouts, retries and cascading failures live in the slowest 1 in 1,000 requests.",
        })

    # LOAD-07: duration missing — the run length is unknown.
    if data["duration_s"] is None:
        findings.append({
            "id": "LOAD-07",
            "severity": "WARN",
            "file": filename,
            "line": 0,
            "message": "duration is missing, so the run length is unknown",
            "evidence": f"scored on {n_scored} requests",
            "remediation": "Record duration_s in the result file, so a 60-second burst cannot be mistaken for a 60-minute load test.",
        })

    elif data["duration_s"] <= 0:
        findings.append({
            "id": "LOAD-07",
            "severity": "FAIL",
            "file": filename,
            "line": 0,
            "message": f"duration is {data['duration_s']:g} seconds, which is not a run length",
            "evidence": f"scored on {n_scored} requests",
            "remediation": "Record how long the run lasted, in seconds, from the load tool's output.",
        })

    summary = {
        "n_requests": n_scored,
        "error_rate": data["error_rate"],
        "p99_ms": data["p99_ms"],
        "thresholds": data["thresholds"],
    }

    # LOAD-08: the headline summary, with the request count beside it.
    # On a file with a failed check the line is INFO, never PASS: a line
    # reading "PASS ... p99 12639.7 ms" beside a failed p99 threshold
    # would be read as a pass.
    if data["p99_ms"] is not None and data["error_rate"] is not None:
        run_failed = any(f["severity"] == "FAIL" for f in findings)
        findings.append({
            "id": "LOAD-08",
            "severity": "INFO" if run_failed else "PASS",
            "file": filename,
            "line": 0,
            "message": f"p99 {data['p99_ms']:.1f} ms, error rate {data['error_rate']:.4f} on {n_scored} requests",
            "evidence": f"p50: {data['p50_ms']}, p99.9: {data['p999_ms']}, mean: {data['mean_ms']}",
            "remediation": ("These are the figures of a run that failed a check above. Fix the failing check first."
                            if run_failed else
                            "No action. Compare against the previous run on the same load shape before claiming an improvement."),
        })
    return findings, summary


def self_test():
    """Check the skill's own illustrative example figures.

    The skill's worked example is illustrative, not measured: 120,000
    requests over 600 seconds, 45 errors, p50 180 ms, p99 950 ms,
    p99.9 2,100 ms, mean 210 ms, thresholds p99 max 1,000 ms and max
    error rate 0.01. This test checks the script computes the error
    rate (45 / 120,000 = 0.000375) and passes the thresholds on those
    numbers, and that the same numbers with p99 1,400 ms fail LOAD-05.
    It verifies the arithmetic, not that any real system ran: the
    numbers are the skill's illustrative example.
    Returns (findings, failed, warned).
    """
    findings = []

    base = {
        "tool": "k6", "duration_s": 600, "requests": 120000,
        "errors": 45, "p50_ms": 180, "p99_ms": 950,
        "p999_ms": 2100, "mean_ms": 210,
        "thresholds": {"p99_ms_max": 1000, "max_error_rate": 0.01},
    }
    data, _ = parse_result(base)
    found, summary = evaluate(data, "self-test")
    rate = summary["error_rate"]
    if rate is not None and abs(rate - 0.000375) < 1e-9:
        findings.append({
            "id": "LOAD-S1", "severity": "PASS", "file": "self-test", "line": 0,
            "message": "error rate reproduces the skill's figure: 45 / 120000 = 0.000375",
            "evidence": f"computed {rate}",
            "remediation": "No action.",
        })
    else:
        findings.append({
            "id": "LOAD-S1", "severity": "FAIL", "file": "self-test", "line": 0,
            "message": f"error rate does not reproduce the skill's figure: got {rate}, expected 0.000375",
            "evidence": "",
            "remediation": "Fix the error-rate computation in this script.",
        })
    if not any(f["severity"] == "FAIL" for f in found):
        findings.append({
            "id": "LOAD-S2", "severity": "PASS", "file": "self-test", "line": 0,
            "message": "the illustrative run passes: p99 950 ms under the 1000 ms maximum, error rate 0.000375 under the 0.01 maximum",
            "evidence": f"scored on {summary['n_requests']} requests",
            "remediation": "No action.",
        })
    else:
        findings.append({
            "id": "LOAD-S2", "severity": "FAIL", "file": "self-test", "line": 0,
            "message": "the illustrative run should pass its thresholds but did not",
            "evidence": f"{[f['id'] for f in found if f['severity'] == 'FAIL']}",
            "remediation": "Fix the threshold checks in this script.",
        })

    # LOAD-S3: the same run with p99 1,400 ms must fail LOAD-05.
    slow = dict(base, p99_ms=1400)
    data, _ = parse_result(slow)
    found, _ = evaluate(data, "self-test")
    if any(f["id"] == "LOAD-05" and f["severity"] == "FAIL" for f in found):
        findings.append({
            "id": "LOAD-S3", "severity": "PASS", "file": "self-test", "line": 0,
            "message": "p99 1400 ms against a 1000 ms maximum fails LOAD-05 as it must",
            "evidence": "p99 1400 ms > p99_ms_max 1000 ms",
            "remediation": "No action.",
        })
    else:
        findings.append({
            "id": "LOAD-S3", "severity": "FAIL", "file": "self-test", "line": 0,
            "message": "p99 1400 ms against a 1000 ms maximum did not fail LOAD-05",
            "evidence": "",
            "remediation": "Fix the p99 threshold check in this script.",
        })

    failed = sum(1 for f in findings if f["severity"] == "FAIL")
    warned = sum(1 for f in findings if f["severity"] == "WARN")
    return findings, failed, warned


def print_text(findings, summary, scanned, unreadable):
    order = {"FAIL": 0, "WARN": 1, "PASS": 2, "INFO": 2}
    for f in sorted(findings, key=lambda x: (order[x["severity"]], x["id"], x["line"])):
        loc = f["file"] if f["line"] == 0 else f"{f['file']}:{f['line']}"
        print(f"{f['severity']}  {f['id']}  {loc}  {f['message']}")
        if f["evidence"]:
            print(f"        {f['evidence'][:200]}")
    if summary is not None:
        if summary["n_requests"]:
            rate = summary["error_rate"]
            rate_str = "unknown" if rate is None else f"{rate:.4f}"
            p99 = summary["p99_ms"]
            p99_str = "unknown" if p99 is None else f"{p99:.1f} ms"
            print(f"\n{summary['n_requests']} requests, p99 {p99_str}, error rate {rate_str}.")
        else:
            print("\nZero requests were recorded (0 requests). "
                  "No metric can be reported, and no threshold can be satisfied.")
    failed = sum(1 for f in findings if f["severity"] == "FAIL")
    warned = sum(1 for f in findings if f["severity"] == "WARN")
    print(f"\nScanned {scanned} files ({unreadable} could not be read).")
    print(f"{failed} failed, {warned} warnings.")
    print("Still needs a human: whether the load was realistic, whether")
    print("the environment was production-like, whether the thresholds")
    print("were the right ones, and whether the system would survive real")
    print("traffic, a deploy, or a dependency outage — see load-testing/SKILL.md.")
    print("A passing run means only that the implemented checks passed. It is not")
    print("proof the system holds up under real traffic.")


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


def main(argv=None):
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(encoding="utf-8", errors="backslashreplace")
            except (OSError, ValueError):
                pass
    parser = argparse.ArgumentParser(
        description="Validate a load-test result file against its pre-registered thresholds."
    )
    parser.add_argument("path", nargs="?", default=None, help="JSON result file from a load-test run")
    parser.add_argument("--strict", action="store_true", help="warnings also fail the run")
    parser.add_argument("--json", action="store_true", help="print findings as JSON instead of text")
    parser.add_argument("--self-test", action="store_true", help="check the skill's own illustrative example figures")
    args = parser.parse_args(argv)

    if args.self_test:
        findings, failed, warned = self_test()
        if args.json:
            print(json.dumps({"findings": findings, "failed": failed, "warnings": warned}, indent=2))
        else:
            print_text(findings, None, 0, 0)
        return 1 if failed or (args.strict and warned) else 0

    if args.path is None:
        print("no result file given: python3 scripts/loadtest-check.py results.json", file=sys.stderr)
        return 2
    path = os.path.abspath(args.path)
    if not os.path.exists(path):
        print(f"no such file: {path}", file=sys.stderr)
        return 2

    filename = os.path.basename(path)
    try:
        with open(path, "r", encoding="utf-8-sig") as f:
            obj = json.load(f, object_pairs_hook=unique_keys)
    except (OSError, ValueError, RecursionError) as exc:  # ValueError: bad UTF-8, bad JSON, duplicate key
        if isinstance(exc, RecursionError):
            exc = "the JSON is nested too deeply"
        findings = [{
            "id": "LOAD-01",
            "severity": "FAIL",
            "file": filename,
            "line": 0,
            "message": f"cannot read result file: {exc}",
            "evidence": "",
            "remediation": "Give the checker a valid JSON result file from a load-test run.",
        }]
        failed, warned = 1, 0
        if args.json:
            print(json.dumps({
                "root": path, "scanned_files": 1, "unreadable_files": 1,
                "failed": failed, "warnings": warned,
                "summary": {"n_requests": 0, "error_rate": None, "p99_ms": None, "thresholds": None},
                "findings": findings,
            }, indent=2))
        else:
            print_text(findings, {"n_requests": 0, "error_rate": None, "p99_ms": None, "thresholds": None}, 1, 1)
        return 1

    data, problems = parse_result(obj)
    findings = [
        {
            "id": "LOAD-01",
            "severity": "FAIL",
            "file": filename,
            "line": 0,
            "message": msg,
            "evidence": "",
            "remediation": "Fix the result file so it carries the fields the format requires.",
        }
        for msg in problems
    ]
    more, summary = evaluate(data, filename)
    findings += more

    failed = sum(1 for f in findings if f["severity"] == "FAIL")
    warned = sum(1 for f in findings if f["severity"] == "WARN")

    if args.json:
        print(json.dumps({
            "root": path,
            "scanned_files": 1,
            "unreadable_files": 0,
            "failed": failed,
            "warnings": warned,
            "summary": summary,
            "findings": findings,
        }, indent=2))
        return 1 if failed or (args.strict and warned) else 0

    print_text(findings, summary, 1, 0)
    return 1 if failed or (args.strict and warned) else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as _exc:
        sys.stderr.write(f"internal error: {type(_exc).__name__}: {_exc}\n")
        raise SystemExit(3)
