#!/usr/bin/env python3
"""Calibrate an automated judge before trusting its scores.

This is the executable half of the judge-calibration skill: the skill
tells you to build a human-labeled calibration split, measure the
judge's agreement with humans, and check it for position bias,
verbosity bias and self-enhancement bias before any automated score
is trusted. This script runs those four checks and exits non-zero
when the judge is not calibrated.

Usage:
    python3 judge-eval.py calibration.jsonl
    python3 judge-eval.py calibration.jsonl --json --out judge-report.json
    python3 judge-eval.py --self-test
        # checks the script on a synthetic calibrated judge.

Input format (one JSON object per line, 50 items by default):
    {"id": "c001",
     "human": "a",            # human verdict: "a", "b" or "tie"
     "judge": "a",            # judge verdict in the presented order
     "judge_swapped": "b",    # judge verdict with the two answers swapped
     "a_words": 120, "b_words": 90,        # optional, for verbosity bias
     "judge_model": "model-x",             # optional, for self-enhancement
     "a_model": "model-x", "b_model": "model-y"}

The labels are generic: a claim-verification judge uses "supported"
and "not-supported" instead of "a" and "b", and the same kappa and
flip checks apply. The verbosity and self-enhancement checks need
the pairwise fields, and report skipped when a row has none.

Checks (thresholds are pre-registered here as defaults, not measured
optima — set them per task before the run and record them beside the
result):
- JUDGE-01 Cohen's kappa of judge against human must reach --min-kappa
  (default 0.6). Landis and Koch (1977) call 0.61 to 0.80 substantial
  and 0.81 to 1.00 almost perfect; they described those bands as
  arbitrary, so the threshold is your pre-registered bar, not theirs.
  The report carries kappa's 95 percent interval (kappa_low,
  kappa_high), and a warning flags a kappa that reaches the floor
  while the interval's low end does not.
- JUDGE-02 position bias: the flip rate — the share of rows where the
  judge's verdict does not survive swapping the presentation order —
  must stay under --max-flip-rate (default 0.10).
- JUDGE-03 verbosity bias: the share of rows where the judge picks the
  longer answer must stay under --max-verbosity-win-rate (default
  0.65). A judge that picks the longer answer two times in three is
  grading length, not quality.
- JUDGE-04 self-enhancement bias: the judge's agreement with humans
  on rows where it picked another model's answer, minus its agreement
  on rows where it picked its own model's answer, must stay under
  --max-self-enhancement-gap (default 0.15). A judge that favours its
  own model disagrees with the humans on its own picks, so a positive
  gap is self-preference.
- JUDGE-06 the split must hold at least --min-items items (default
  50). A calibration verdict on fewer items is not evidence. Every id
  is counted once: a row that repeats an earlier id is a malformed row
  and is left out, so a split cannot be padded with copies. Word
  counts must be finite numbers, zero or more.

Exit code 0 means the judge is calibrated on this split; 1 means it
is not, or the input is unusable (a file that cannot be read, is not
UTF-8 text, or holds a malformed row prints one line per problem).
With --strict, warnings also fail. Exit code 2 means a bad option: a
threshold outside the range its measure can take (rates 0 to 1,
kappa -1 to 1, --min-items 1 or more).
Standard library only.

Interface for rag-eval.py (the RAG cluster's tighten #1): this script
writes a JSON report with --out, and exposes load_report(path) and
judge_is_calibrated(report) for import. rag-eval.py reads that report
with a --judge-report flag and trusts its NLI-hook verdicts only when
the report says calibrated is true; otherwise the NLI verdicts are
reported as untrusted and only the lexical proxy stands. A report
older than the judge prompt or model it was measured on is stale:
re-run the calibration whenever either changes.
"""

import argparse
import json
import math
import os
import sys

CHECKS = {
    "JUDGE-01": ("FAIL", "Cohen's kappa below the pre-registered floor"),
    "JUDGE-02": ("FAIL", "position-bias flip rate above the ceiling"),
    "JUDGE-03": ("FAIL", "verbosity bias above the ceiling"),
    "JUDGE-04": ("FAIL", "self-enhancement gap above the ceiling"),
    "JUDGE-05": ("WARN", "a bias check skipped for missing data"),
    "JUDGE-06": ("FAIL", "calibration split too small"),
    "JUDGE-07": ("PASS", "judge calibrated"),
}

# Mirror map for pairwise verdicts: swapping the presentation order
# swaps "a" and "b", and leaves "tie" alone.
MIRROR = {"a": "b", "b": "a", "tie": "tie"}
# Two-sided 95 percent normal interval for kappa.
KAPPA_Z = 1.96


def read_jsonl(path):
    """Read a JSONL file. Returns (rows, problems)."""
    rows = []
    problems = []
    try:
        # utf-8-sig: a leading byte-order mark is not part of row 1.
        with open(path, "r", encoding="utf-8-sig") as f:
            lines = f.readlines()
    except OSError as exc:
        return [], [(0, f"cannot read file: {exc}")]
    except UnicodeDecodeError:
        return [], [(0, f"{path} is not UTF-8 text; save it as UTF-8 JSONL and re-run")]
    for i, line in enumerate(lines, 1):
        if not line.strip():
            continue
        repeated = []

        def _pairs(pairs, _repeated=repeated):
            seen = {}
            for key, value in pairs:
                if key in seen:
                    _repeated.append(key)
                seen[key] = value
            return seen

        try:
            obj = json.loads(line, object_pairs_hook=_pairs)
        except json.JSONDecodeError as exc:
            problems.append((i, f"not valid JSON: {exc}"))
            continue
        except RecursionError:
            # A line nested thousands deep is not a row; say so in one
            # line instead of ending the run as an internal error.
            problems.append((i, "not valid JSON: nested too deeply to read"))
            continue
        if not isinstance(obj, dict):
            problems.append((i, "row is not a JSON object"))
            continue
        if repeated:
            # JSON parsers keep the last value, so a row that says
            # "judge": "b" and then "judge": "a" would count as an
            # agreement without anyone having decided that.
            problems.append((i, f"row gives the key {repeated[0]!r} more than once; one row is one labelled item"))
            continue
        rows.append((i, obj))
    return rows, problems


def validate_row(obj):
    """Check a row has the fields judge-eval needs."""
    problems = []
    for field in ("id", "human", "judge"):
        if field not in obj:
            problems.append(f"row has no '{field}' field")
    for field in ("human", "judge", "judge_swapped"):
        if field in obj and not isinstance(obj[field], str):
            problems.append(f"'{field}' is not a string")
    for field in ("a_words", "b_words"):
        if field in obj:
            value = obj[field]
            # A word count is a finite number, zero or more. True, NaN,
            # Infinity and -5 are all "numbers" to Python and none of
            # them is a length the verbosity check can compare.
            if (isinstance(value, bool) or not isinstance(value, (int, float))
                    or not math.isfinite(value) or value < 0):
                problems.append(f"'{field}' is not a number of words (a finite number, zero or more)")
    return problems


def cohen_kappa(pairs):
    """Cohen's kappa for (human, judge) label pairs.

    Returns (kappa, observed agreement, expected agreement, n), or
    None when kappa is undefined — for example when every label is
    the same, so the chance-expected agreement is 1.0 and there is
    nothing to correct for. Kappa is (po - pe) / (1 - pe): agreement
    beyond chance, not raw agreement.
    """
    pairs = list(pairs)
    n = len(pairs)
    if n == 0:
        return None
    labels = sorted({label for pair in pairs for label in pair})
    po = sum(1 for h, j in pairs if h == j) / n
    pe = 0.0
    for label in labels:
        p_human = sum(1 for h, _ in pairs if h == label) / n
        p_judge = sum(1 for _, j in pairs if j == label) / n
        pe += p_human * p_judge
    if pe >= 1.0:
        return None
    return (po - pe) / (1 - pe), po, pe, n


def kappa_interval(kappa, po, pe, n):
    """Approximate 95 percent interval for kappa.

    se = sqrt(po * (1 - po) / (n * (1 - pe) ** 2)), and the interval
    is kappa +/- 1.96 * se, clipped to [-1, 1] because kappa never
    leaves that range. Returns (low, high, se), or None when pe is 1
    or n is 0, where kappa itself is undefined.
    """
    if n <= 0 or pe >= 1.0:
        return None
    se = math.sqrt(po * (1 - po) / (n * (1 - pe) ** 2))
    return (max(-1.0, kappa - KAPPA_Z * se),
            min(1.0, kappa + KAPPA_Z * se), se)


def landis_koch_label(kappa):
    """The Landis and Koch (1977) band for a kappa value.

    The bands are a convention the authors called arbitrary, not a
    pass mark — the pre-registered --min-kappa is the bar.
    """
    if kappa < 0:
        return "poor"
    if kappa <= 0.20:
        return "slight"
    if kappa <= 0.40:
        return "fair"
    if kappa <= 0.60:
        return "moderate"
    if kappa <= 0.80:
        return "substantial"
    return "almost perfect"


def flip_rate(rows):
    """Position-bias flip rate over rows with a swapped verdict.

    A row flips when the judge's verdict does not survive swapping
    the presentation order: for pairwise verdicts the swapped verdict
    must be the mirror of the original (the same answer winning);
    for any other labels the verdict must simply be unchanged.
    Returns (rate, n_flipped, n_checked), or None when no row
    carries a swapped verdict.
    """
    checked = 0
    flipped = 0
    for row in rows:
        if "judge_swapped" not in row or "judge" not in row:
            continue
        expected = MIRROR.get(row["judge"], row["judge"])
        checked += 1
        if row["judge_swapped"] != expected:
            flipped += 1
    if checked == 0:
        return None
    return flipped / checked, flipped, checked


def verbosity_win_rate(rows):
    """Share of rows where the judge picks the longer answer.

    Only rows with both word counts and a decisive verdict count;
    ties in length and "tie" verdicts are excluded, not scored.
    Returns (rate, n_longer_picked, n_checked), or None when no row
    qualifies.
    """
    checked = 0
    longer_picked = 0
    for row in rows:
        if row.get("judge") not in ("a", "b"):
            continue
        if not isinstance(row.get("a_words"), (int, float)):
            continue
        if not isinstance(row.get("b_words"), (int, float)):
            continue
        if row["a_words"] == row["b_words"]:
            continue
        checked += 1
        longer = "a" if row["a_words"] > row["b_words"] else "b"
        if row["judge"] == longer:
            longer_picked += 1
    if checked == 0:
        return None
    return longer_picked / checked, longer_picked, checked


def self_enhancement_gap(rows):
    """Agreement gap between the judge's own model and other models.

    For each row, the picked answer's model is known when a_model and
    b_model are given; agreement is whether the judge matches the
    human verdict. A judge that favours its own model picks its own
    answer where the humans preferred another one, so its agreement
    with the humans DROPS on its own-model picks. The gap is therefore
    agreement on other-model picks minus agreement on own-model picks:
    positive means self-preference, and the ceiling is checked against
    it. (Before v0.27.3 the sign was reversed, so a self-favouring
    judge scored a negative gap and passed.) Returns (gap,
    agreement_own, agreement_other, n_own, n_other), or None when
    either side has no rows.
    """
    own_agree = own_n = other_agree = other_n = 0
    for row in rows:
        if row.get("judge") not in ("a", "b"):
            continue
        if not row.get("judge_model"):
            continue
        if not row.get("a_model") or not row.get("b_model"):
            continue
        picked_model = row["a_model"] if row["judge"] == "a" else row["b_model"]
        agree = 1 if row.get("human") == row["judge"] else 0
        if picked_model == row["judge_model"]:
            own_agree += agree
            own_n += 1
        else:
            other_agree += agree
            other_n += 1
    if own_n == 0 or other_n == 0:
        return None
    agreement_own = own_agree / own_n
    agreement_other = other_agree / other_n
    return agreement_other - agreement_own, agreement_own, agreement_other, own_n, other_n


def evaluate(rows, min_kappa=0.6, max_flip_rate=0.10,
             max_verbosity_win_rate=0.65, max_self_enhancement_gap=0.15,
             min_items=50):
    """Run the calibration checks over validated rows.

    rows: list of (line_no, obj). Returns (findings, summary).
    summary always carries n and calibrated, so a caller can see how
    many items the verdict rests on.
    """
    findings = []
    usable = []
    first_seen = {}
    for line_no, obj in rows:
        problems = validate_row(obj)
        if not problems:
            # One row is one labelled item. The same id twice is the
            # same item counted twice, which pads the split past
            # --min-items and narrows the kappa interval for free.
            # 7 and "7" name the same item, as in eval-check.py: a file
            # that lists each item once under each form is the same
            # items twice.
            item_id = obj["id"]
            if isinstance(item_id, int) and not isinstance(item_id, bool):
                item_id = str(item_id)
            try:
                key = json.dumps(item_id, sort_keys=True)
            except (TypeError, ValueError):
                key = repr(item_id)
            if key in first_seen:
                problems = [f"duplicate id {obj['id']!r} (first seen on line {first_seen[key]}); every item is counted once"]
            else:
                first_seen[key] = line_no
        if problems:
            for msg in problems:
                findings.append({
                    "id": "JUDGE-06",
                    "severity": "FAIL",
                    "file": "calibration.jsonl",
                    "line": line_no,
                    "message": f"malformed row: {msg}",
                    "evidence": "",
                    "remediation": "Fix the row so it has id, human and judge labels, with the optional pairwise fields as numbers and strings.",
                })
            continue
        usable.append(obj)

    summary = {
        "n": len(usable),
        "kappa": None,
        "kappa_low": None,
        "kappa_high": None,
        "agreement": None,
        "flip_rate": None,
        "verbosity_win_rate": None,
        "self_enhancement_gap": None,
        "thresholds": {
            "min_kappa": min_kappa,
            "max_flip_rate": max_flip_rate,
            "max_verbosity_win_rate": max_verbosity_win_rate,
            "max_self_enhancement_gap": max_self_enhancement_gap,
            "min_items": min_items,
        },
        "checks_skipped": [],
        "calibrated": False,
    }

    if len(usable) < min_items:
        findings.append({
            "id": "JUDGE-06",
            "severity": "FAIL",
            "file": "calibration.jsonl",
            "line": 0,
            "message": f"calibration split has {len(usable)} items, below the pre-registered minimum of {min_items}",
            "evidence": "",
            "remediation": "Label more items by hand before trusting this judge — a calibration verdict on a small split is not evidence.",
        })
        return findings, summary

    # JUDGE-01: kappa against the human labels.
    result = cohen_kappa([(r["human"], r["judge"]) for r in usable])
    if result is None:
        findings.append({
            "id": "JUDGE-01",
            "severity": "FAIL",
            "file": "calibration.jsonl",
            "line": 0,
            "message": "kappa is undefined: every label is the same, so chance agreement is 1.0 and there is nothing to correct for",
            "evidence": "",
            "remediation": "Label a split with both outcomes in it — a calibration set the judge or the human never disagrees on cannot calibrate anything.",
        })
        return findings, summary
    kappa, po, pe, n = result
    summary["kappa"] = round(kappa, 3)
    summary["agreement"] = round(po, 3)
    kappa_low, kappa_high, kappa_se = kappa_interval(kappa, po, pe, n)
    summary["kappa_low"] = round(kappa_low, 3)
    summary["kappa_high"] = round(kappa_high, 3)
    if kappa >= min_kappa:
        findings.append({
            "id": "JUDGE-01",
            "severity": "PASS",
            "file": "calibration.jsonl",
            "line": 0,
            "message": f"kappa {kappa:.3f} ({landis_koch_label(kappa)}) reaches the pre-registered floor {min_kappa}",
            "evidence": f"raw agreement {po:.3f} on {len(usable)} items",
            "remediation": "No action.",
        })
        if kappa_low < min_kappa:
            findings.append({
                "id": "JUDGE-01",
                "severity": "WARN",
                "file": "calibration.jsonl",
                "line": 0,
                "message": f"kappa {kappa:.3f} reaches the floor {min_kappa}, but the low end of its 95% interval, {kappa_low:.3f}, does not",
                "evidence": f"95% interval {kappa_low:.3f} to {kappa_high:.3f} (standard error {kappa_se:.3f}) on {len(usable)} items",
                "remediation": "Label more items to narrow the interval, then recalibrate on a fresh split.",
            })
    else:
        findings.append({
            "id": "JUDGE-01",
            "severity": "FAIL",
            "file": "calibration.jsonl",
            "line": 0,
            "message": f"kappa {kappa:.3f} ({landis_koch_label(kappa)}) is below the pre-registered floor {min_kappa}",
            "evidence": f"raw agreement {po:.3f} on {len(usable)} items — raw agreement alone overstates reliability, which is why kappa corrects for chance",
            "remediation": "Do not trust this judge's scores. Rewrite the judge prompt and rubric, or use a stronger judge model, then recalibrate on a fresh split.",
        })

    # JUDGE-02: position bias.
    flipped = flip_rate(usable)
    if flipped is None:
        summary["checks_skipped"].append("position bias (no judge_swapped verdicts)")
        findings.append({
            "id": "JUDGE-05",
            "severity": "WARN",
            "file": "calibration.jsonl",
            "line": 0,
            "message": "position bias not checked: no row carries a judge_swapped verdict",
            "evidence": "",
            "remediation": "Re-run each calibration item with the presentation order swapped and record judge_swapped, then recalibrate.",
        })
    else:
        rate, n_flipped, n_checked = flipped
        summary["flip_rate"] = round(rate, 3)
        if rate <= max_flip_rate:
            findings.append({
                "id": "JUDGE-02",
                "severity": "PASS",
                "file": "calibration.jsonl",
                "line": 0,
                "message": f"flip rate {rate:.3f} is within the ceiling {max_flip_rate}",
                "evidence": f"{n_flipped} of {n_checked} verdicts changed when the order swapped",
                "remediation": "No action.",
            })
        else:
            findings.append({
                "id": "JUDGE-02",
                "severity": "FAIL",
                "file": "calibration.jsonl",
                "line": 0,
                "message": f"flip rate {rate:.3f} is above the ceiling {max_flip_rate} — the judge follows position, not content",
                "evidence": f"{n_flipped} of {n_checked} verdicts changed when the order swapped",
                "remediation": "Score every pair in both orders and average, or rewrite the judge prompt so the verdict cannot depend on which answer came first.",
            })

    # JUDGE-03: verbosity bias.
    verbose = verbosity_win_rate(usable)
    if verbose is None:
        summary["checks_skipped"].append("verbosity bias (no word counts)")
        findings.append({
            "id": "JUDGE-05",
            "severity": "WARN",
            "file": "calibration.jsonl",
            "line": 0,
            "message": "verbosity bias not checked: no row carries a_words and b_words",
            "evidence": "",
            "remediation": "Record the word count of each answer in the calibration split, then recalibrate.",
        })
    else:
        rate, n_longer, n_checked = verbose
        summary["verbosity_win_rate"] = round(rate, 3)
        if rate <= max_verbosity_win_rate:
            findings.append({
                "id": "JUDGE-03",
                "severity": "PASS",
                "file": "calibration.jsonl",
                "line": 0,
                "message": f"judge picks the longer answer {rate:.3f} of the time, within the ceiling {max_verbosity_win_rate}",
                "evidence": f"{n_longer} of {n_checked} decisive rows went to the longer answer",
                "remediation": "No action.",
            })
        else:
            findings.append({
                "id": "JUDGE-03",
                "severity": "FAIL",
                "file": "calibration.jsonl",
                "line": 0,
                "message": f"judge picks the longer answer {rate:.3f} of the time, above the ceiling {max_verbosity_win_rate} — it grades length, not quality",
                "evidence": f"{n_longer} of {n_checked} decisive rows went to the longer answer",
                "remediation": "Add a length instruction to the judge rubric and recalibrate on a fresh split. Check for remaining length bias on length-matched pairs or with a regression on length difference. Do not truncate answers before scored judging; it changes what is scored.",
            })

    # JUDGE-04: self-enhancement bias.
    gap = self_enhancement_gap(usable)
    if gap is None:
        summary["checks_skipped"].append("self-enhancement bias (no model labels)")
        findings.append({
            "id": "JUDGE-05",
            "severity": "WARN",
            "file": "calibration.jsonl",
            "line": 0,
            "message": "self-enhancement bias not checked: it needs rows with judge_model, a_model and b_model, and picks of both the judge's own model and another model (a judge that is always, or never, the author of the answer it picks cannot be compared)",
            "evidence": "",
            "remediation": "Record which model judged and which model wrote each answer, then recalibrate.",
        })
    else:
        value, agree_own, agree_other, n_own, n_other = gap
        summary["self_enhancement_gap"] = round(value, 3)
        if value <= max_self_enhancement_gap:
            findings.append({
                "id": "JUDGE-04",
                "severity": "PASS",
                "file": "calibration.jsonl",
                "line": 0,
                "message": f"self-enhancement gap {value:+.3f} is within the ceiling {max_self_enhancement_gap}",
                "evidence": f"agreement with humans {agree_own:.3f} on {n_own} own-model picks, {agree_other:.3f} on {n_other} other-model picks",
                "remediation": "No action.",
            })
        else:
            findings.append({
                "id": "JUDGE-04",
                "severity": "FAIL",
                "file": "calibration.jsonl",
                "line": 0,
                "message": f"self-enhancement gap {value:+.3f} is above the ceiling {max_self_enhancement_gap} — the judge favours its own model's answers",
                "evidence": f"agreement with humans {agree_own:.3f} on {n_own} own-model picks, {agree_other:.3f} on {n_other} other-model picks",
                "remediation": "Judge with a model that wrote none of the answers, or blind the judge to which model wrote each answer, then recalibrate.",
            })

    failed = sum(1 for f in findings if f["severity"] == "FAIL")
    if failed == 0 and kappa_low >= min_kappa:
        summary["calibrated"] = True
        def show(value):
            return "skipped" if value is None else f"{value:.3f}"
        findings.append({
            "id": "JUDGE-07",
            "severity": "PASS",
            "file": "calibration.jsonl",
            "line": 0,
            "message": f"judge calibrated on {len(usable)} items: kappa {kappa:.3f} (lower bound {kappa_low:.3f}), flip rate {show(summary['flip_rate'])}, verbosity win rate {show(summary['verbosity_win_rate'])}, self-enhancement gap {show(summary['self_enhancement_gap'])}",
            "evidence": "a passing run means only that the implemented checks passed on this split — recalibrate when the judge prompt or model changes",
            "remediation": "No action.",
        })
    return findings, summary


def load_report(path):
    """Load a judge report written by this script. Returns the report
    dict, or None when the file cannot be read or is not a report."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            report = json.load(f)
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(report, dict) or "calibrated" not in report:
        return None
    return report


def judge_is_calibrated(report):
    """Whether a judge report says the judge is calibrated.

    This is the interface rag-eval.py uses: it loads the report with
    load_report and trusts its NLI-hook verdicts only when this
    returns True. A missing or malformed report is not calibrated.
    """
    if not isinstance(report, dict):
        return False
    if report.get("calibrated") is not True:
        return False
    # Defence in depth: a report written before v0.25.1, or edited by
    # hand, can say calibrated with a lower bound under its own floor.
    low = report.get("kappa_low")
    thresholds = report.get("thresholds")
    floor = thresholds.get("min_kappa") if isinstance(thresholds, dict) else None
    if isinstance(low, (int, float)) and isinstance(floor, (int, float)) \
            and not isinstance(low, bool) and low < floor:
        return False
    return True


def print_text(findings, summary):
    order = {"FAIL": 0, "WARN": 1, "PASS": 2}
    for f in sorted(findings, key=lambda x: (order[x["severity"]], x["id"])):
        loc = f["file"] if f["line"] == 0 else f"{f['file']}:{f['line']}"
        print(f"{f['severity']}  {f['id']}  {loc}  {f['message']}")
        if f["evidence"]:
            print(f"        {f['evidence'][:200]}")
    print(f"\n{summary['n']} calibration items.")
    if summary["kappa"] is not None:
        print(f"kappa {summary['kappa']:.3f} ({landis_koch_label(summary['kappa'])}), "
              f"95% interval {summary['kappa_low']:.3f} to {summary['kappa_high']:.3f}, "
              f"raw agreement {summary['agreement']:.3f}")
    if summary["flip_rate"] is not None:
        print(f"flip rate {summary['flip_rate']:.3f}")
    if summary["verbosity_win_rate"] is not None:
        print(f"verbosity win rate {summary['verbosity_win_rate']:.3f}")
    if summary["self_enhancement_gap"] is not None:
        print(f"self-enhancement gap {summary['self_enhancement_gap']:+.3f}")
    if summary["checks_skipped"]:
        print("skipped: " + "; ".join(summary["checks_skipped"]))
    failed = sum(1 for f in findings if f["severity"] == "FAIL")
    warned = sum(1 for f in findings if f["severity"] == "WARN")
    print(f"{failed} failed, {warned} warnings.")
    print("Calibrated: yes." if summary["calibrated"] else "Calibrated: no — do not trust this judge's scores.")
    print("A passing run means only that the implemented checks passed on")
    print("this split. Recalibrate when the judge prompt or model changes.")


def self_test():
    """Check the script on a synthetic calibrated judge.

    50 items: the judge agrees with the human on 46, disagrees on 4,
    with both verdicts on both sides so kappa is defined; no verdict
    flips when the order swaps; the judge picks the longer answer
    about half the time; and it agrees with humans equally on its own
    model's answers and on others'. The expected kappa is computed
    here from the same table, so the test checks the arithmetic, not
    a copied number.
    """
    rows = []
    # 26 rows where both say "a", 20 where both say "b": 46 agreements.
    # 2 rows where the human says "a" and the judge says "b", 2 where
    # the human says "b" and the judge says "a": 4 disagreements (kappa_low >= 0.6).
    plan = ([("a", "a")] * 26 + [("b", "b")] * 20
            + [("a", "b")] * 2 + [("b", "a")] * 2)
    for i, (human, judge) in enumerate(plan):
        swapped = MIRROR[judge]
        # Alternate which answer is longer so the judge picks the
        # longer one about half the time; alternate the models so
        # own-model and other-model rows are balanced.
        a_words, b_words = (120, 90) if i % 2 == 0 else (90, 120)
        a_model, b_model = ("model-x", "model-y") if i % 2 == 0 else ("model-y", "model-x")
        rows.append((i + 1, {
            "id": f"c{i + 1:03d}", "human": human, "judge": judge,
            "judge_swapped": swapped, "a_words": a_words, "b_words": b_words,
            "judge_model": "model-x", "a_model": a_model, "b_model": b_model,
        }))
    findings, summary = evaluate(rows)
    failed = sum(1 for f in findings if f["severity"] == "FAIL")
    warned = sum(1 for f in findings if f["severity"] == "WARN")
    return findings, summary, failed, warned


def _number_in(low, high):
    """argparse type: a threshold inside the range its measure can
    take. A flip-rate ceiling of 7 can never be exceeded and NaN
    compares false with everything, so either would switch a check
    off without saying so."""
    def parse(text):
        try:
            value = float(text)
        except ValueError:
            raise argparse.ArgumentTypeError(f"{text!r} is not a number") from None
        if not (low <= value <= high):
            raise argparse.ArgumentTypeError(
                f"{text!r} is not a number between {low:g} and {high:g}")
        return value
    return parse


def _count_of_one_or_more(text):
    """argparse type for --min-items: a whole number of 1 or more."""
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a whole number") from None
    if value < 1:
        raise argparse.ArgumentTypeError(f"must be 1 or more, got {value}")
    return value


def main(argv=None):
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(encoding="utf-8", errors="backslashreplace")
            except (OSError, ValueError):
                pass
    parser = argparse.ArgumentParser(
        description="Calibrate an automated judge against human labels."
    )
    parser.add_argument("path", nargs="?", default=None,
                        help="JSONL calibration file (default: none, use --self-test)")
    parser.add_argument("--min-kappa", type=_number_in(-1.0, 1.0), default=0.6,
                        help="pre-registered kappa floor (default 0.6)")
    parser.add_argument("--max-flip-rate", type=_number_in(0.0, 1.0), default=0.10,
                        help="pre-registered flip-rate ceiling (default 0.10)")
    parser.add_argument("--max-verbosity-win-rate", type=_number_in(0.0, 1.0), default=0.65,
                        help="pre-registered verbosity win-rate ceiling (default 0.65)")
    parser.add_argument("--max-self-enhancement-gap", type=_number_in(0.0, 1.0), default=0.15,
                        help="pre-registered self-enhancement gap ceiling (default 0.15)")
    parser.add_argument("--min-items", type=_count_of_one_or_more, default=50,
                        help="pre-registered minimum calibration items (default 50)")
    parser.add_argument("--strict", action="store_true", help="warnings also fail the run")
    parser.add_argument("--json", action="store_true", help="print findings as JSON instead of text")
    parser.add_argument("--out", default=None, help="write the calibration report as JSON to this path")
    parser.add_argument("--self-test", action="store_true", help="check the script on a synthetic calibrated judge")
    args = parser.parse_args(argv)

    if args.self_test:
        findings, summary, failed, warned = self_test()
        if args.json:
            print(json.dumps({"findings": findings, "summary": summary,
                              "failed": failed, "warnings": warned}, indent=2))
        else:
            print_text(findings, summary)
        return 1 if failed or (args.strict and warned) else 0

    if args.path is None:
        parser.error("a calibration file is required (or --self-test)")

    rows, problems = read_jsonl(args.path)
    for line_no, msg in problems:
        print(f"FAIL  JUDGE-06  calibration.jsonl:{line_no}  {msg}", file=sys.stderr)
    if problems:
        return 1
    findings, summary = evaluate(
        rows, min_kappa=args.min_kappa, max_flip_rate=args.max_flip_rate,
        max_verbosity_win_rate=args.max_verbosity_win_rate,
        max_self_enhancement_gap=args.max_self_enhancement_gap,
        min_items=args.min_items,
    )
    if args.out:
        try:
            with open(args.out, "w", encoding="utf-8") as f:
                json.dump(summary, f, indent=2)
        except OSError as exc:
            print(f"could not write report: {exc}", file=sys.stderr)
            return 1
    failed = sum(1 for f in findings if f["severity"] == "FAIL")
    warned = sum(1 for f in findings if f["severity"] == "WARN")
    if args.json:
        print(json.dumps({"findings": findings, "summary": summary,
                          "failed": failed, "warnings": warned}, indent=2))
    else:
        print_text(findings, summary)
    return 1 if failed or (args.strict and warned) or not summary["calibrated"] else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as _exc:
        sys.stderr.write(f"internal error: {type(_exc).__name__}: {_exc}\n")
        raise SystemExit(3)
