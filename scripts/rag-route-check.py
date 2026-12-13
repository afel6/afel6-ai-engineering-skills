#!/usr/bin/env python3
"""Validate a routing decision record the way rag-patterns says to.

This is the executable half of the rag-patterns skill: the skill tells
you to start from a keyword baseline for exact identifiers, to move up
only on a measured failure, and to decide on a more complex pattern
with a worked comparison — the same questions, quality, latency and
cost per query for the simple pattern and the complex one, with
thresholds pre-registered before the run. This script checks that a
routing decision record actually contains those things, so an upgrade
to Graph RAG, Agentic RAG or Cache-Augmented Generation cannot be
adopted on a feeling.

Usage:
    python3 rag-route-check.py /path/to/route.json
    python3 rag-route-check.py /path/to/route.json --json
    python3 rag-route-check.py --self-test
        # checks the skill's own illustrative comparison figures.

Input format (one JSON object):
    {"question_set": "golden-100",
     "n_questions": 100,
     "current_pattern": "keyword",
     "candidate_pattern": "agentic",
     "baseline": {"pattern": "keyword", "correct": 78,
                  "n_questions": 100, "latency_p50_ms": 420,
                  "cost_per_query_usd": 0.004},
     "candidate": {"pattern": "agentic", "correct": 86,
                   "n_questions": 100, "latency_p50_ms": 2100,
                   "cost_per_query_usd": 0.031},
     "thresholds": {"min_quality_gain": 5,
                    "max_latency_p50_ms": 3000,
                    "max_cost_per_query_usd": 0.05,
                    "pre_registered": true},
     "decision": "adopt",
     "run_id": "run-2026-12-05-a"}

The baseline and the candidate must be measured on the same question
set: their n_questions must agree with each other and with the
record's n_questions, and both must carry a correct count, a p50
latency in milliseconds and a cost per query in dollars. The
thresholds must be pre-registered: the record must say so
("pre_registered": true) and carry a numeric value for every
threshold the decision depends on. A threshold written after the
numbers are known is not pre-registered, and this script cannot tell
when a threshold was written — it checks that the record claims
pre-registration and carries the values; the team must be honest
about the timing, and the run id is what lets anyone re-check it.
A record with no run_id or no question_set is a warning (ROUTE-06).

A threshold is a number of zero or more. A negative one fails
(ROUTE-04): a negative minimum gain would adopt a pattern that loses
answers. min_quality_gain is a count of correct answers on this
question set, so a value between 0 and 1 fails as a rate written by
mistake. The two arms must be two patterns, and candidate_pattern
must name the pattern the candidate arm measured (ROUTE-03). An
adoption that gains no correct answers and is neither faster nor
cheaper than the baseline fails (ROUTE-05). The file is read as
UTF-8, with or without a byte-order mark. A key stated twice in one
object makes the record unreadable (ROUTE-01), because a JSON reader
would keep only the last value.

Exit code 0 means no failing check; 1 means at least one check failed
(no keyword baseline, no paired cost and latency table, thresholds
not pre-registered, or an adoption the measured gain does not
support). With --strict, warnings also fail the run. Standard
library only.

A check never passes on zero items: a baseline or candidate with
zero scored questions fails the gate, because a quality gain over
no questions is not evidence of anything.

What this script does NOT do: it does not judge whether the
patterns were implemented well, whether the questions are
representative, or whether the thresholds are the right ones. A
passing run means only that the record is complete and the measured
gain clears the thresholds the team set. The decision itself is
still the team's, made with the numbers in front of them.
"""

import argparse
import json
import math
import os
import sys

CHECKS = {
    "ROUTE-01": ("FAIL", "record missing, unreadable, or empty"),
    "ROUTE-02": ("FAIL", "no keyword baseline measured"),
    "ROUTE-03": ("FAIL", "no paired cost and latency table"),
    "ROUTE-04": ("FAIL", "thresholds not pre-registered"),
    "ROUTE-05": ("FAIL", "adoption decision not supported by the numbers"),
    "ROUTE-06": ("PASS", "routing decision record"),
}

REQUIRED_THRESHOLDS = (
    "min_quality_gain",
    "max_latency_p50_ms",
    "max_cost_per_query_usd",
)


def finding(check_id, severity, message, evidence="", remediation=""):
    return {
        "id": check_id,
        "severity": severity,
        "file": "route.json",
        "line": 0,
        "message": message,
        "evidence": evidence,
        "remediation": remediation,
    }


def _is_number(value):
    # NaN and Infinity parse as floats in Python's json module, but no
    # comparison against them is meaningful: they are not numbers here.
    return isinstance(value, (int, float)) and not isinstance(value, bool) \
        and math.isfinite(value)


def _refuse_repeated_keys(pairs):
    """object_pairs_hook for the record: a key stated twice is refused.

    A JSON reader keeps the last value, so a record that says
    "pre_registered": false and then "pre_registered": true would be
    checked on a value a reader of the file may never notice. The same
    rule as eval-check.py, judge-eval.py and rag-eval.py: the record is
    unreadable (ROUTE-01) until each key is stated once."""
    seen = {}
    for key, value in pairs:
        if key in seen:
            raise ValueError(f"the key {key!r} is stated more than once in one object")
        seen[key] = value
    return seen


def _arm_numbers(arm):
    """The measured numbers of one arm (baseline or candidate), or a
    list of what is missing. A number must be present, numeric, and
    non-negative; a correct count must be a whole number no larger
    than n_questions."""
    missing = []
    if not isinstance(arm, dict):
        return ["arm is not an object"]
    for field in ("correct", "n_questions", "latency_p50_ms",
                  "cost_per_query_usd"):
        if field not in arm:
            missing.append(f"no '{field}'")
        elif not _is_number(arm[field]):
            missing.append(f"'{field}' is not a number")
        elif arm[field] < 0:
            missing.append(f"'{field}' is negative")
    pattern = arm.get("pattern")
    if not isinstance(pattern, str) or not pattern.strip():
        missing.append("no 'pattern' name (a non-empty string)")
    if not missing:
        if arm["correct"] != int(arm["correct"]):
            missing.append("'correct' is not a whole number")
        elif arm["n_questions"] != int(arm["n_questions"]):
            missing.append("'n_questions' is not a whole number")
        elif arm["correct"] > arm["n_questions"]:
            missing.append(
                "'correct' is larger than 'n_questions'"
            )
    return missing


def validate(record):
    """Run the checks over a parsed routing decision record.

    Returns a list of findings. An empty record, a record that is
    not an object, or a record missing its arms fails loudly — no
    routing decision is ever validated by silence.
    """
    findings = []
    if not isinstance(record, dict) or not record:
        findings.append(finding(
            "ROUTE-01", "FAIL",
            "routing record is empty or not a JSON object",
            "",
            "Write one JSON object with question_set, baseline, "
            "candidate, thresholds and decision, then re-run.",
        ))
        return findings

    n_questions = record.get("n_questions")
    arms = {}
    for name in ("baseline", "candidate"):
        arm = record.get(name)
        missing = _arm_numbers(arm)
        if missing:
            findings.append(finding(
                "ROUTE-02" if name == "baseline" else "ROUTE-03",
                "FAIL",
                f"{name} arm is not measured: {'; '.join(missing)}",
                f"{name}: {arm!r}"[:200],
                "Measure the arm on the golden question set and "
                "record pattern, correct, n_questions, latency_p50_ms "
                "and cost_per_query_usd.",
            ))
        else:
            arms[name] = arm

    # ROUTE-02: the keyword baseline. The skill demands a keyword
    # baseline first when exact identifiers matter; a record whose
    # baseline is not the keyword pattern must say why, and a
    # baseline with zero scored questions is no baseline at all.
    baseline = record.get("baseline")
    if isinstance(baseline, dict):
        if isinstance(baseline.get("pattern"), str) \
                and baseline["pattern"].strip().lower() != "keyword":
            findings.append(finding(
                "ROUTE-02", "WARN",
                f"baseline pattern is {baseline.get('pattern')!r}, not 'keyword'",
                "The skill demands a keyword baseline first when "
                "exact identifiers matter.",
                "Run the keyword baseline and record it, or write "
                "down why the questions carry no exact identifiers "
                "and the keyword baseline does not apply.",
            ))
        if _is_number(baseline.get("n_questions")) and baseline["n_questions"] == 0:
            findings.append(finding(
                "ROUTE-02", "FAIL",
                "baseline scored zero questions, so no quality gain can be measured",
                "baseline n_questions is 0",
                "Score the baseline on at least one question: a "
                "gate with no evidence cannot pass.",
            ))

    # ROUTE-03: the paired cost and latency table. Both arms must
    # be measured on the same question set, with the same count.
    if "baseline" in arms and "candidate" in arms:
        b, c = arms["baseline"], arms["candidate"]
        if b["n_questions"] != c["n_questions"]:
            findings.append(finding(
                "ROUTE-03", "FAIL",
                f"baseline and candidate were not measured on the same question set: {b['n_questions']} vs {c['n_questions']} questions",
                "",
                "Measure both patterns on the same frozen question "
                "set, with the same count, then re-run.",
            ))
        if n_questions is not None and not _is_number(n_questions):
            findings.append(finding(
                "ROUTE-03", "FAIL",
                f"record n_questions is not a number: {n_questions!r}",
                "",
                "Write the record's n_questions as a number, so it can "
                "be checked against the count both arms scored.",
            ))
        b_name = b["pattern"].strip().lower()
        c_name = c["pattern"].strip().lower()
        if b_name == c_name:
            findings.append(finding(
                "ROUTE-03", "FAIL",
                f"baseline and candidate are the same pattern {c['pattern']!r}, so nothing was compared",
                "",
                "Measure the simple pattern and the complex one as two "
                "arms; a pattern compared with itself decides nothing.",
            ))
        declared = record.get("candidate_pattern")
        if isinstance(declared, str) and declared.strip().lower() != c_name:
            findings.append(finding(
                "ROUTE-03", "FAIL",
                f"candidate_pattern is {declared!r} but the candidate arm measured {c['pattern']!r}",
                "",
                "The numbers must belong to the pattern the decision is "
                "about: fix candidate_pattern or measure that pattern.",
            ))
        if _is_number(n_questions) and b["n_questions"] != n_questions:
            findings.append(finding(
                "ROUTE-03", "FAIL",
                f"record says {n_questions} questions but the arms scored {b['n_questions']}",
                "",
                "Fix the record's n_questions to the count both "
                "arms actually scored.",
            ))
        if c["n_questions"] == 0:
            findings.append(finding(
                "ROUTE-03", "FAIL",
                "candidate scored zero questions, so no quality gain can be measured",
                "candidate n_questions is 0",
                "Score the candidate on at least one question: a "
                "gate with no evidence cannot pass.",
            ))

    # ROUTE-04: thresholds pre-registered before the run.
    thresholds = record.get("thresholds")
    if not isinstance(thresholds, dict) or not thresholds:
        findings.append(finding(
            "ROUTE-04", "FAIL",
            "no thresholds recorded",
            "",
            "Write the thresholds down before the run: "
            "min_quality_gain, max_latency_p50_ms and "
            "max_cost_per_query_usd, with pre_registered true.",
        ))
    else:
        missing = [t for t in REQUIRED_THRESHOLDS if not _is_number(thresholds.get(t))]
        if missing:
            findings.append(finding(
                "ROUTE-04", "FAIL",
                f"thresholds missing numeric values: {', '.join(missing)}",
                "",
                "Give every threshold a number before the run; a "
                "threshold without a value cannot gate anything.",
            ))
        for name in REQUIRED_THRESHOLDS:
            if _is_number(thresholds.get(name)) and thresholds[name] < 0:
                why = (
                    "a negative minimum gain would adopt a pattern that "
                    "loses answers" if name == "min_quality_gain"
                    else "no measured value can be under a negative maximum"
                )
                findings.append(finding(
                    "ROUTE-04", "FAIL",
                    f"threshold '{name}' is negative: {why}",
                    f"{name}: {thresholds[name]}",
                    "Write the threshold as a number of zero or more. "
                    "Accepting a pattern that loses answers is a human "
                    "decision to record in words, not a threshold.",
                ))
        gain_floor = thresholds.get("min_quality_gain")
        if _is_number(gain_floor) and 0 < gain_floor < 1:
            findings.append(finding(
                "ROUTE-04", "FAIL",
                f"min_quality_gain {gain_floor} looks like a rate, but it is a count of correct answers",
                "the gain is the candidate's correct count minus the baseline's",
                "Write the minimum gain as a count on this question "
                "set: 5 points on 100 questions is 5, not 0.05.",
            ))
        if thresholds.get("pre_registered") is not True:
            findings.append(finding(
                "ROUTE-04", "FAIL",
                "thresholds are not marked pre-registered",
                f"pre_registered is {thresholds.get('pre_registered')!r}",
                "Set 'pre_registered' to true only when the "
                "thresholds were written before the run. A "
                "threshold written after seeing the numbers is "
                "not pre-registered.",
            ))

    # ROUTE-05: the adoption decision, checked against the numbers.
    decision = record.get("decision")
    if decision not in ("adopt", "keep"):
        findings.append(finding(
            "ROUTE-05", "FAIL",
            f"no decision recorded (decision is {decision!r})",
            "",
            "Record the decision as 'adopt' or 'keep', with the "
            "numbers beside it.",
        ))
    elif decision == "adopt" and "baseline" in arms and "candidate" in arms \
            and isinstance(thresholds, dict):
        b, c = arms["baseline"], arms["candidate"]
        gain = c["correct"] - b["correct"]
        problems = []
        if _is_number(thresholds.get("min_quality_gain")) \
                and gain < thresholds["min_quality_gain"]:
            problems.append(
                f"quality gain {gain} is below the pre-registered "
                f"minimum {thresholds['min_quality_gain']}"
            )
        if _is_number(thresholds.get("max_latency_p50_ms")) \
                and c["latency_p50_ms"] > thresholds["max_latency_p50_ms"]:
            problems.append(
                f"candidate latency p50 {c['latency_p50_ms']} ms is "
                f"above the pre-registered maximum "
                f"{thresholds['max_latency_p50_ms']} ms"
            )
        if _is_number(thresholds.get("max_cost_per_query_usd")) \
                and c["cost_per_query_usd"] > thresholds["max_cost_per_query_usd"]:
            problems.append(
                f"candidate cost ${c['cost_per_query_usd']} per query "
                f"is above the pre-registered maximum "
                f"${thresholds['max_cost_per_query_usd']}"
            )
        if gain == 0 and not problems \
                and c["latency_p50_ms"] >= b["latency_p50_ms"] \
                and c["cost_per_query_usd"] >= b["cost_per_query_usd"]:
            problems.append(
                "the candidate gains no correct answers and is neither "
                "faster nor cheaper than the baseline"
            )
        if problems:
            findings.append(finding(
                "ROUTE-05", "FAIL",
                "adoption is not supported by the measured numbers: "
                + "; ".join(problems),
                f"baseline {b['correct']}/{b['n_questions']} correct, "
                f"candidate {c['correct']}/{c['n_questions']} correct",
                "Keep the simpler pattern, or change the thresholds "
                "before the next run and say why — never after "
                "seeing the numbers.",
            ))

    # ROUTE-06: what lets anyone re-check the record. A record with
    # no run id or no question set name is complete in its numbers
    # and still cannot be traced to the run it describes.
    for name in ("run_id", "question_set"):
        value = record.get(name)
        if not isinstance(value, str) or not value.strip():
            findings.append(finding(
                "ROUTE-06", "WARN",
                f"record has no '{name}', so the run cannot be re-checked",
                "",
                f"Record '{name}' as a non-empty string beside the numbers.",
            ))

    # ROUTE-06: the summary, so the JSON output carries the numbers.
    if "baseline" in arms and "candidate" in arms \
            and not any(f["severity"] == "FAIL" for f in findings):
        b, c = arms["baseline"], arms["candidate"]
        gain = c["correct"] - b["correct"]
        findings.append(finding(
            "ROUTE-06", "PASS",
            f"routing record is complete: baseline {b.get('pattern', '(unnamed)')} "
            f"{b['correct']}/{b['n_questions']} correct at "
            f"{b['latency_p50_ms']} ms p50 and "
            f"${b['cost_per_query_usd']} per query; candidate "
            f"{c.get('pattern', '(unnamed)')} {c['correct']}/{c['n_questions']} "
            f"correct at {c['latency_p50_ms']} ms p50 and "
            f"${c['cost_per_query_usd']} per query; gain {gain} "
            f"correct answers; decision '{decision}'",
            f"run id: {record.get('run_id', 'not recorded')}",
            "No action. Keep the record beside the run it describes.",
        ))
    return findings


def self_test():
    """Check the skill's own illustrative comparison figures.

    The skill illustrates the comparison with plain RAG at 78 of 100
    correct, 420 ms p50 and $0.004 per query, against Agentic RAG at
    86 of 100, 2100 ms p50 and $0.031 per query. This test builds a
    record from those figures with thresholds the gain clears, and
    checks the script accepts it — and that the same record with a
    higher minimum gain fails. The figures are the skill's
    ILLUSTRATION, not results from a run in this repo, and this test
    only proves the script reads a record the way the skill defines
    it. Returns (findings, failed, warned).
    """
    findings = []

    def illustrative_record(min_gain):
        return {
            "question_set": "illustrative-100",
            "n_questions": 100,
            "current_pattern": "keyword",
            "candidate_pattern": "agentic",
            "baseline": {
                "pattern": "keyword", "correct": 78,
                "n_questions": 100, "latency_p50_ms": 420,
                "cost_per_query_usd": 0.004,
            },
            "candidate": {
                "pattern": "agentic", "correct": 86,
                "n_questions": 100, "latency_p50_ms": 2100,
                "cost_per_query_usd": 0.031,
            },
            "thresholds": {
                "min_quality_gain": min_gain,
                "max_latency_p50_ms": 3000,
                "max_cost_per_query_usd": 0.05,
                "pre_registered": True,
            },
            "decision": "adopt",
            "run_id": "illustrative",
        }

    # ROUTE-S1: the illustrated gain of 8 clears a minimum of 5.
    result = validate(illustrative_record(5))
    if not any(f["severity"] == "FAIL" for f in result) and any(
        f["id"] == "ROUTE-06" for f in result
    ):
        findings.append(finding(
            "ROUTE-S1", "PASS",
            "illustrative record accepted: gain 86 - 78 = 8 clears the minimum of 5",
            "plain RAG 78/100 at 420 ms and $0.004; Agentic RAG 86/100 at 2100 ms and $0.031",
            "No action.",
        ))
    else:
        findings.append(finding(
            "ROUTE-S1", "FAIL",
            "illustrative record was rejected, but its gain clears the thresholds",
            "",
            "Fix the record validation in this script.",
        ))

    # ROUTE-S2: the same gain of 8 does not clear a minimum of 10.
    result = validate(illustrative_record(10))
    if any(f["id"] == "ROUTE-05" and f["severity"] == "FAIL" for f in result):
        findings.append(finding(
            "ROUTE-S2", "PASS",
            "illustrative record rejected when the minimum gain is 10: gain 8 is below it",
            "",
            "No action.",
        ))
    else:
        findings.append(finding(
            "ROUTE-S2", "FAIL",
            "illustrative record was accepted although its gain of 8 is below the minimum of 10",
            "",
            "Fix the adoption check in this script.",
        ))

    failed = sum(1 for f in findings if f["severity"] == "FAIL")
    warned = sum(1 for f in findings if f["severity"] == "WARN")
    return findings, failed, warned


def print_text(findings, scanned, unreadable):
    order = {"FAIL": 0, "WARN": 1, "PASS": 2, "SKIP": 3}
    for f in sorted(findings, key=lambda x: (order[x["severity"]], x["id"], x["line"])):
        loc = f["file"] if f["line"] == 0 else f"{f['file']}:{f['line']}"
        print(f"{f['severity']}  {f['id']}  {loc}  {f['message']}")
        if f["evidence"]:
            print(f"        {f['evidence'][:200]}")
    failed = sum(1 for f in findings if f["severity"] == "FAIL")
    warned = sum(1 for f in findings if f["severity"] == "WARN")
    skipped = sum(1 for f in findings if f["severity"] == "SKIP")
    print(f"\nScanned {scanned} files ({unreadable} could not be read).")
    print(f"{failed} failed, {warned} warnings, {skipped} skipped.")
    print("Still needs a human: whether the patterns were implemented")
    print("well, whether the questions are representative, and whether")
    print("the thresholds are the right ones — see rag-patterns/SKILL.md.")
    print("A passing run means only that the record is complete and the")
    print("measured gain clears the thresholds the team set.")


def main(argv=None):
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(encoding="utf-8", errors="backslashreplace")
            except (OSError, ValueError):
                pass
    parser = argparse.ArgumentParser(
        description="Validate a RAG routing decision record against the rag-patterns skill."
    )
    parser.add_argument("path", nargs="?", default=".", help="JSON routing decision record (default: current directory)")
    parser.add_argument("--strict", action="store_true", help="warnings also fail the run")
    parser.add_argument("--json", action="store_true", help="print findings as JSON instead of text")
    parser.add_argument("--self-test", action="store_true", help="check the skill's own illustrative comparison figures")
    args = parser.parse_args(argv)

    if args.self_test:
        findings, failed, warned = self_test()
        if args.json:
            print(json.dumps({"findings": findings, "failed": failed, "warnings": warned}, indent=2))
        else:
            print_text(findings, 0, 0)
        return 1 if failed or (args.strict and warned) else 0

    path = os.path.abspath(args.path)
    if os.path.isdir(path):
        candidates = sorted(f for f in os.listdir(path) if f.endswith(".json"))
        if len(candidates) != 1:
            print(f"expected exactly one .json file in {path}, found {len(candidates)}", file=sys.stderr)
            return 2
        record_path = os.path.join(path, candidates[0])
    else:
        record_path = path
    if not os.path.exists(record_path):
        print(f"no such file: {record_path}", file=sys.stderr)
        return 2

    try:
        # utf-8-sig: a leading byte-order mark is not part of the JSON.
        with open(record_path, "r", encoding="utf-8-sig") as f:
            record = json.load(f, object_pairs_hook=_refuse_repeated_keys)
    except (OSError, ValueError, RecursionError) as exc:
        # ValueError covers JSONDecodeError and UnicodeDecodeError.
        record = None
        findings = [finding(
            "ROUTE-01", "FAIL",
            f"routing record could not be read: {exc}",
            "",
            "Fix the file so it is one valid JSON object, then re-run.",
        )]
        scanned, unreadable = 1, 1
    else:
        findings = validate(record)
        scanned, unreadable = 1, 0

    failed = sum(1 for f in findings if f["severity"] == "FAIL")
    warned = sum(1 for f in findings if f["severity"] == "WARN")
    skipped = sum(1 for f in findings if f["severity"] == "SKIP")

    if args.json:
        print(json.dumps({
            "root": record_path,
            "scanned_files": scanned,
            "unreadable_files": unreadable,
            "failed": failed,
            "warnings": warned,
            "skipped": skipped,
            "findings": findings,
        }, indent=2))
        return 1 if failed or (args.strict and warned) else 0

    print_text(findings, scanned, unreadable)
    return 1 if failed or (args.strict and warned) else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as _exc:
        sys.stderr.write(f"internal error: {type(_exc).__name__}: {_exc}\n")
        raise SystemExit(3)
