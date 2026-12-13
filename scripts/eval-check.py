#!/usr/bin/env python3
"""Compare two paired evaluation runs the way evals-and-testing says to.

This is the executable half of the evals-and-testing skill: the skill tells
you to compare changes on the same golden set and test significance before
claiming a win; this script does the comparison and the test, so a win is a
number, not a feeling. It reads per-row results committed as JSONL files,
the same format the skill asks you to commit in the repo.

Usage:
    python3 eval-check.py /path/to/eval-dir
        # expects baseline.jsonl and candidate.jsonl in the directory,
        # plus an optional golden.jsonl to check coverage against.
    python3 eval-check.py /path/to/eval-dir --baseline b.jsonl --candidate c.jsonl
    python3 eval-check.py --self-test
        # checks the skill's worked example figures (an example from one project).

Input format (one JSON object per line):
    {"id": "q-001", "correct": true}

Case ids may be strings or integers: a numeric id is a legitimate case
identifier, normalised to a string, so 7 and "7" name the same case.
A row whose id is missing, empty, or neither a string nor an integer
fails loudly — no case is ever dropped silently from the comparison.

The two files must cover the same items. Each row is one paired outcome:
baseline correct or not, candidate correct or not. The script computes
accuracy for each run, runs a McNemar test on the paired outcomes, and
reports a Newcombe (1998) method 10 confidence interval for the
accuracy difference.

Exit code 0 means no failing check; 1 means at least one check failed
(bad data, a significant regression, a candidate that regresses on
cases and improves on none, or a candidate whose regressions
outnumber its gains by at least 7 with at most one gain, or the same
file given as both runs). With --strict, warnings also fail the run.
Exit code 2 means the run could not start: the folder, the baseline
file or the candidate file is missing. Standard library only.

Files are read as UTF-8; a leading byte-order mark is accepted. A file
that is not UTF-8 text (UTF-16, a stray Latin-1 byte) is an EVAL-03
failure that names the file, and it is counted as "could not be read".

Statistics, kept honest and simple:
- Exact McNemar test on the discordant pairs: b = baseline wrong,
  candidate right; c = baseline right, candidate wrong. Under the
  null the gains are Binomial(b + c, 0.5), so the two-sided p-value
  is p = 2 * P(X <= min(b, c)), capped at 1.0 — computed exactly
  with integer binomial coefficients, no chi-square approximation
  and no continuity correction. A balanced case (b = 1, c = 1) gives
  p = 1.0, not the 0.48 the approximation returns. chi2 =
  (b - c)^2 / (b + c) is still reported for reference, but the
  significance decision uses the exact p-value. The printed p keeps
  three decimals, except where three decimals would read as the other
  side of 0.05 (0.0498 is printed as 0.0498, not 0.050) or as zero
  (1.7e-05 is printed as 1.7e-05, not 0.000).
- Power is about the ability to detect an effect, and the exact test
  is valid at any discordant count — there is no approximation to
  break down — so a significant result proves the test had enough
  power for the effect it found: b = 7, c = 0 on 25 questions gives
  exact p = 0.015625, and the improvement stands. The underpowered
  warning (EVAL-05) fires only when the result is NOT significant
  and fewer than 10 discordant pairs back it, where the non-result
  may be a power failure rather than a real absence. With fewer
  than 6 discordant pairs the exact test cannot reach p below 0.05
  at all (2 * 0.5^5 = 0.0625), so a non-significant result on that
  few pairs says nothing either way. 10 is a judgment threshold for
  trusting a non-result, not a validity threshold for the test.
- The confidence interval for the accuracy difference is Newcombe
  (1998) method 10 for paired proportions: the Wilson score interval
  of each marginal proportion, combined with the phi correction for
  the correlation between the paired outcomes. Unlike an interval
  that conditions on the discordant pairs, this one is non-degenerate
  when there are no discordant pairs: agreement on every sampled case
  still leaves a range of differences the sample cannot rule out, and
  the width shrinks as the sample grows, which is exactly what a small
  sample should say. The implementation was checked against the
  published Armitage and Berry (1994) example reproduced by
  StatsDirect: a=20, b=12, c=2, d=16 gives [0.0562, 0.3292].
  The interval is a score interval, not the inversion of the exact
  test, so the two can disagree near the edge: 0.900 against 0.825
  on 120 questions with b=14, c=5 gives exact p = 0.064 beside
  [+0.002, +0.151]. The verdict follows the exact p, and the
  evidence line says so.
- Verdicts use the skill's own language. "Improvement" only when the
  difference is significant (p < 0.05, candidate better, test powered).
  p > 0.05 means "not enough evidence" — never "no difference". A
  significant difference in the wrong direction is a regression. And
  a candidate that regresses on cases and improves on none is strictly
  worse on the sampled cases: it fails the run whatever the p-value
  says, because releasing it would be a decision made by silence —
  a human must decide explicitly whether the regressions are acceptable.
  The same applies to a lopsided candidate: regressions outnumbering
  gains by at least 7, with at most one gain (eight regressions
  against one gain, for example), fails the run the same way — nearly
  as bad as strictly worse is not a warning.

A passing run means only that the implemented checks passed. It is not
proof the system is good, and a non-significant result is not proof the
two versions are equal.
"""

import argparse
import json
import math
import os
import sys

Z_95 = 1.96
ALPHA = 0.05

CHECKS = {
    "EVAL-01": ("FAIL", "ID coverage mismatch"),
    "EVAL-02": ("WARN", "same IDs in a different order"),
    "EVAL-03": ("FAIL", "malformed row"),
    "EVAL-04": ("VARIES", "verdict"),  # PASS for improvement, WARN for not enough evidence, FAIL for regression
    "EVAL-05": ("WARN", "McNemar test underpowered"),
}


def chi2_to_p(chi2):
    """p-value for a chi-square statistic with 1 degree of freedom."""
    if chi2 <= 0:
        return 1.0
    return 1.0 - math.erf(math.sqrt(chi2 / 2.0))


def p_to_chi2(p, lo=0.0, hi=100.0):
    """Inverse of chi2_to_p by bisection. Used only by --self-test as the
    labelled fallback when no exact inversion exists (see
    feasible_n_range): the approximation is never used for a verdict,
    only for a bound that is labelled approximate with its reason."""
    for _ in range(100):
        mid = (lo + hi) / 2.0
        if chi2_to_p(mid) > p:
            lo = mid
        else:
            hi = mid
    return (lo + hi) / 2.0


def wilson_interval(p_hat, n, z=Z_95):
    """Wilson score interval for a proportion. Returns (lo, hi)."""
    if n <= 0:
        return (0.0, 0.0)
    denom = 1.0 + z * z / n
    centre = (p_hat + z * z / (2.0 * n)) / denom
    half = z * math.sqrt(p_hat * (1.0 - p_hat) / n + z * z / (4.0 * n * n)) / denom
    return (max(0.0, centre - half), min(1.0, centre + half))


def paired_difference_ci(a, b, c, d, z=Z_95):
    """Newcombe (1998) method 10: 95% CI for the paired difference.

    Robert G. Newcombe, "Improved confidence intervals for the difference
    between binomial proportions based on paired data", Statistics in
    Medicine 17(22):2635-2650 (1998), method 10, as implemented for
    paired proportions by StatsDirect and by statsmodels'
    confint_proportions_paired (method "newcomb"), and recommended for
    paired data by Fagerland, Lydersen and Laake, "The McNemar test for
    binary matched-pairs data: mid-p and asymptotic are better than
    exact conditional", BMC Medical Research Methodology 13:91 (2013).

    a = both right, b = baseline wrong / candidate right,
    c = baseline right / candidate wrong, d = both wrong, n = a+b+c+d.
    p1 = (a+b)/n is the candidate's accuracy, p2 = (a+c)/n the
    baseline's, and d = p1 - p2. Take the Wilson score intervals
    (l1, u1) for p1 and (l2, u2) for p2, and the corrected phi
    coefficient of the table (0 when any marginal count is zero; the
    numerator a*d - b*c is reduced by n/2 when positive, which is
    Newcombe's continuity correction). Then
        lo = d - sqrt((p1-l1)^2 - 2*phi*(p1-l1)*(u2-p2) + (u2-p2)^2)
        hi = d + sqrt((u1-p1)^2 - 2*phi*(u1-p1)*(p2-l2) + (p2-l2)^2)
    The phi term is what makes this a paired interval: the two runs
    judged the same items, so their outcomes are correlated, and the
    interval is narrower than the independent-proportions version by
    exactly that correlation. The interval always lies in [-1, 1] and
    has positive width even when all pairs are concordant (b + c = 0):
    with a=80, d=20 it is about [-0.029, +0.029], with a=8, d=2 about
    [-0.236, +0.236] — the sample size, not the agreement, sets the
    width. Checked against the published Armitage and Berry (1994,
    p. 138) example (a=20, b=12, c=2, d=16): [0.0562, 0.3292].
    """
    n = a + b + c + d
    if n == 0:
        return (0.0, 0.0)
    p1 = (a + b) / n
    p2 = (a + c) / n
    diff = p1 - p2
    l1, u1 = wilson_interval(p1, n, z)
    l2, u2 = wilson_interval(p2, n, z)
    if (a + b) * (c + d) * (a + c) * (b + d) == 0:
        phi = 0.0
    else:
        num = a * d - b * c
        if num > 0:
            num = max(num - n / 2.0, 0.0)
        phi = num / math.sqrt((a + b) * (c + d) * (a + c) * (b + d))
    dl1, du1 = p1 - l1, u1 - p1
    dl2, du2 = p2 - l2, u2 - p2
    lo = diff - math.sqrt(max(0.0, dl1 * dl1 - 2.0 * phi * dl1 * du2 + du2 * du2))
    hi = diff + math.sqrt(max(0.0, du1 * du1 - 2.0 * phi * du1 * dl2 + dl2 * dl2))
    return (max(-1.0, lo), min(1.0, hi))


def mcnemar(b, c):
    """Exact two-sided McNemar test on discordant counts.

    Returns (chi2, p, corrected). chi2 is the uncorrected statistic
    (b - c)^2 / (b + c), reported for reference only — the
    significance decision uses p, not chi2. p is EXACT: under the
    null the gains are Binomial(b + c, 0.5), so
    p = 2 * P(X <= min(b, c)), capped at 1.0. The tail probability
    is computed with exact integer binomial coefficients, so there
    is no chi-square approximation and no continuity correction to
    report: corrected is always False. A balanced case (b = 1, c = 1)
    gives p = 1.0; b = 0, c = 5 gives p = 0.0625.
    """
    m = b + c
    if m == 0:
        return (0.0, 1.0, False)
    chi2 = (b - c) ** 2 / m
    return (chi2, _exact_two_sided_p(m, min(b, c)), False)


def _exact_two_sided_p(m, k):
    """min(1, 2 * P(X <= k)) for X ~ Binomial(m, 0.5), with k <= m / 2.

    Exact integer arithmetic, one multiplication and one division per
    term (C(m, i) = C(m, i - 1) * (m - i + 1) / i), and the shorter of
    two equal sums: the two tails directly, or everything but the
    middle (2 * P(X <= k) = 1 - P(k < X < m - k) by symmetry). A set
    of 100,000 rows with 39,800 discordant pairs takes 199 terms that
    way, not 19,801 fresh coefficients.
    """
    gap = m - 2 * k
    if gap <= 1:
        # b == c, or they differ by one: twice the tail is at least 1.
        return 1.0
    if gap * gap > 1492 * m:
        # Hoeffding: P(X <= k) <= exp(-gap^2 / (2m)). Past 746 the
        # two-sided p is below 2^-1075, which rounds to 0.0 as a float,
        # so the exact sum would return the same 0.0 after a long wait.
        return 0.0
    total = 1 << m
    if k + 1 <= gap - 1:
        term = 1
        tail = 1
        for i in range(1, k + 1):
            term = term * (m - i + 1) // i
            tail += term
        return min(1.0, (2 * tail) / total)
    term = math.comb(m, k + 1)
    middle = term
    for i in range(k + 2, m - k):
        term = term * (m - i + 1) // i
        middle += term
    return min(1.0, (total - middle) / total)


def p_text(p):
    """A p-value as "p=..." text that cannot be misread.

    Three decimals, except in two places where three decimals lie: a
    value that would print as 0.050 without being 0.05 gets the digits
    that show which side of 0.05 it is on, and a value below 0.0005
    is printed in scientific form, not as 0.000.
    """
    if p <= 0.0:
        return "p<1e-300"
    if p < 0.0005:
        return f"p={p:.1e}"
    digits = 3
    text = f"{p:.3f}"
    while float(text) == ALPHA and p != ALPHA and digits < 17:
        digits += 1
        text = f"{p:.{digits}f}"
    return f"p={text}"


def feasible_n_range(acc_cand, acc_base, p_pub, n_cap=1782):
    """Exact binomial inversion of a published McNemar figure.

    The published accuracies and p-value are rounded to 3 decimals, so
    each true value lies within 0.0005 of the stated one (and the
    difference d within 0.001). A sample size n is feasible when some
    integer paired counts (b, c) reproduce them: b - c = k with
    |k/n - d| <= 0.001, b + c = m <= n, and the EXACT two-sided
    binomial p-value for (b, c) within 0.0005 of the published p.
    The search enumerates discordant totals m up to n_cap — the full
    set size, since the comparisons ran on a subset of it — and for
    each m computes the binomial distribution once, so every candidate
    pair is scored by the exact test. No chi-square approximation is
    used anywhere in the result. Returns (min_n, max_n, count) or
    None when no sample size is feasible.
    """
    d = acc_cand - acc_base
    feasible = set()
    for m in range(0, n_cap + 1):
        # Binomial(m, 0.5) probabilities by recurrence, then prefix
        # sums, so P(X <= j) is O(1) for every j.
        pmf = [0.0] * (m + 1)
        pmf[0] = 0.5 ** m
        for j in range(1, m + 1):
            pmf[j] = pmf[j - 1] * (m - j + 1) / j
        cum = []
        s = 0.0
        for v in pmf:
            s += v
            cum.append(s)
        # k = b - c has the same parity as m, and p falls as k rises,
        # so stop once p drops below the published value's rounding
        # band — no later k can come back into it.
        k = m % 2
        while k <= m:
            j = (m - k) // 2
            p = min(1.0, 2.0 * cum[j])
            if p < p_pub - 0.0005:
                break
            if abs(p - p_pub) <= 0.0005 and k > 0:
                if d > 0.001:
                    n_lo = max(m, math.ceil(k / (d + 0.001) - 1e-9))
                    n_hi = math.floor(k / (d - 0.001) + 1e-9)
                else:
                    n_lo, n_hi = m, n_cap
                for n in range(n_lo, min(n_hi, n_cap) + 1):
                    feasible.add(n)
            k += 2
    if not feasible:
        return None
    return min(feasible), max(feasible), len(feasible)


def read_jsonl(path):
    """Read a JSONL file. Returns (rows, problems).

    rows: list of (line_no, obj). problems: list of (line_no, message)
    for lines that are not valid JSON objects.
    """
    rows = []
    problems = []
    try:
        # utf-8-sig: a leading byte-order mark ("UTF-8 with BOM", what
        # several Windows editors write) is not part of the first row.
        with open(path, "r", encoding="utf-8-sig") as f:
            lines = f.readlines()
    except OSError as exc:
        return [], [(0, f"cannot read file: {exc}")]
    except UnicodeDecodeError as exc:
        return [], [(0, f"cannot read file: not UTF-8 text ({exc.reason} at byte {exc.start}); save it as UTF-8 and re-run")]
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
        except (json.JSONDecodeError, RecursionError) as exc:
            problems.append((i, f"not valid JSON: {exc}"))
            continue
        if not isinstance(obj, dict):
            problems.append((i, "row is not a JSON object"))
            continue
        if repeated:
            # JSON parsers keep the last value, so a row that says
            # "correct": false and then "correct": true would count as
            # right without anyone having decided that.
            problems.append((i, f"row gives the key {repeated[0]!r} more than once; one row is one outcome"))
            continue
        rows.append((i, obj))
    return rows, problems


def normalise_id(rid):
    """Normalise a case id to the string the comparison uses.

    String ids are used as-is; integer ids are converted, so 7 and
    "7" name the same case and a numeric id is a legitimate case
    identifier, never silently dropped. Anything else — a boolean, a
    float, a list — is not an id and returns None, so the caller fails
    the row loudly instead of losing it quietly.
    """
    if isinstance(rid, bool):
        return None
    if isinstance(rid, str):
        return rid
    if isinstance(rid, int):
        return str(rid)
    return None


def validate_rows(rows, filename, require_correct=True):
    """Check each row has an id and a boolean correct. Returns problems.

    Each problem is (line_no, message). Also flags duplicate ids.
    Ids are compared after normalisation, so 7 and "7" in the same
    file are the same case twice, not two different cases. Set
    require_correct=False for the golden set, whose rows carry ids
    only: the id and duplicate checks still apply, so a golden file
    gets the same validation as the two runs instead of silently
    dropping invalid ids and overwriting duplicates.
    """
    problems = []
    seen = {}
    for line_no, obj in rows:
        rid = obj.get("id")
        # An id of spaces only names no case, the same as an empty one.
        if rid is None or (isinstance(rid, str) and not rid.strip()):
            problems.append((line_no, "row has no id"))
            continue
        nid = normalise_id(rid)
        if nid is None:
            problems.append((line_no, f"row has an id that is not a string or an integer: {rid!r}"))
            continue
        if nid in seen:
            problems.append((line_no, f"duplicate id {nid!r} (first seen on line {seen[nid]})"))
            continue
        seen[nid] = line_no
        if require_correct:
            if "correct" not in obj:
                problems.append((line_no, f"row {nid!r} has no 'correct' field"))
            elif not isinstance(obj["correct"], bool):
                problems.append((line_no, f"row {nid!r} has a non-boolean 'correct' value: {obj['correct']!r}"))
    return problems


def load_run(path, label):
    """Load one run file. Returns (outcomes, problems).

    outcomes: dict id -> bool. problems: list of finding dicts.
    """
    rows, read_problems = read_jsonl(path)
    problems = [
        {
            "id": "EVAL-03",
            "severity": "FAIL",
            "file": os.path.basename(path),
            "line": line_no,
            "message": msg,
            "evidence": "",
            "remediation": f"Fix the malformed row in {label} and re-run.",
        }
        for line_no, msg in read_problems
    ]
    problems += [
        {
            "id": "EVAL-03",
            "severity": "FAIL",
            "file": os.path.basename(path),
            "line": line_no,
            "message": msg,
            "evidence": "",
            "remediation": f"Fix the row in {label} so every row has an id and a boolean 'correct'.",
        }
        for line_no, msg in validate_rows(rows, path)
    ]
    outcomes = {}
    for _, obj in rows:
        nid = normalise_id(obj.get("id"))
        if nid is not None and isinstance(obj.get("correct"), bool):
            outcomes[nid] = obj["correct"]
    return outcomes, problems


def compare(baseline, candidate, golden, base_name, cand_name, gold_name):
    """Compare two runs. Returns (findings, summary or None).

    findings: list of finding dicts. summary: dict of computed numbers,
    or None when the data is too broken to compare.
    """
    findings = []

    # EVAL-01: coverage. Against the golden set when one is given,
    # otherwise the two files must cover each other exactly.
    base_ids = set(baseline)
    cand_ids = set(candidate)
    if golden is not None:
        gold_ids = set(golden)
        for label, ids, name in (("baseline", base_ids, base_name), ("candidate", cand_ids, cand_name)):
            missing = sorted(gold_ids - ids)
            extra = sorted(ids - gold_ids)
            if missing or extra:
                detail = []
                if missing:
                    detail.append(f"missing {len(missing)} golden ids, e.g. {missing[:5]}")
                if extra:
                    detail.append(f"{len(extra)} ids not in the golden set, e.g. {extra[:5]}")
                findings.append({
                    "id": "EVAL-01",
                    "severity": "FAIL",
                    "file": name,
                    "line": 0,
                    "message": f"{label} does not cover exactly the golden ids: {'; '.join(detail)}",
                    "evidence": f"golden has {len(gold_ids)} ids, {label} has {len(ids)}",
                    "remediation": "Run both versions on the same frozen golden set, and commit the per-row files together.",
                })
    else:
        missing = sorted(base_ids - cand_ids)
        extra = sorted(cand_ids - base_ids)
        if missing or extra:
            detail = []
            if missing:
                detail.append(f"in baseline but not candidate, e.g. {missing[:5]}")
            if extra:
                detail.append(f"in candidate but not baseline, e.g. {extra[:5]}")
            findings.append({
                "id": "EVAL-01",
                "severity": "FAIL",
                "file": cand_name,
                "line": 0,
                "message": f"the two files do not cover the same ids: {'; '.join(detail)}",
                "evidence": f"baseline has {len(base_ids)} ids, candidate has {len(cand_ids)} ids",
                "remediation": "Run both versions on the same frozen golden set, and commit the per-row files together.",
            })

    if any(f["severity"] == "FAIL" for f in findings):
        return findings, None

    # EVAL-02: order. Comparison is by id, so a different order is a
    # warning, not a failure — but the skill says same inputs, same order.
    if list(baseline) != list(candidate):
        findings.append({
            "id": "EVAL-02",
            "severity": "WARN",
            "file": cand_name,
            "line": 0,
            "message": "same ids but in a different order — compared by id, not by position",
            "evidence": "",
            "remediation": "Write both files in the same order so a future reader can diff them line by line.",
        })

    ids = list(baseline)
    n = len(ids)
    if n == 0:
        findings.append({
            "id": "EVAL-01",
            "severity": "FAIL",
            "file": cand_name,
            "line": 0,
            "message": "no rows to compare — both files are empty",
            "evidence": "",
            "remediation": "Run the golden set on both versions and commit the per-row files.",
        })
        return findings, None
    a = sum(1 for i in ids if baseline[i] and candidate[i])
    b = sum(1 for i in ids if not baseline[i] and candidate[i])
    c = sum(1 for i in ids if baseline[i] and not candidate[i])
    d = sum(1 for i in ids if not baseline[i] and not candidate[i])
    acc_base = (a + c) / n
    acc_cand = (a + b) / n
    diff = acc_cand - acc_base
    chi2, p, corrected = mcnemar(b, c)
    ci_lo, ci_hi = paired_difference_ci(a, b, c, d)

    summary = {
        "n": n,
        "a_both_right": a,
        "b_base_wrong_cand_right": b,
        "c_base_right_cand_wrong": c,
        "d_both_wrong": d,
        "acc_baseline": acc_base,
        "acc_candidate": acc_cand,
        "diff": diff,
        "chi2": chi2,
        "p": p,
        "corrected": corrected,
        "ci_lo": ci_lo,
        "ci_hi": ci_hi,
    }

    # EVAL-05: power. The exact test is valid at any discordant
    # count, so a significant result proves the test had enough power
    # for the effect it found. The warning guards the opposite error:
    # a non-significant result on fewer than 10 discordant pairs,
    # where the non-result may be a power failure rather than a real
    # absence. With no discordant pairs at all there is no test to
    # warn about — identical outcomes are a fact about the sample,
    # and the confidence interval says how much it leaves open.
    if 0 < b + c < 10 and p >= ALPHA:
        findings.append({
            "id": "EVAL-05",
            "severity": "WARN",
            "file": "comparison",
            "line": 0,
            "message": f"McNemar test underpowered: only {b + c} discordant pairs out of {n} items",
            "evidence": f"b={b}, c={c}",
            "remediation": "Grow the golden set before claiming anything — the skill says to treat a small set as weak evidence and say how many cases the claim rests on.",
        })

    # The Newcombe interval is a score interval, not the inversion of
    # the exact test, so near the edge it can exclude zero while the
    # exact p stays at or above 0.05. Say which one decides.
    ci_note = ""
    if p >= ALPHA and (ci_lo > 0 or ci_hi < 0):
        ci_note = "; the interval excludes zero, but the verdict follows the exact p"

    # EVAL-04: the verdict, in the skill's own language.
    if b + c == 0:
        findings.append({
            "id": "EVAL-04",
            "severity": "PASS",
            "file": "comparison",
            "line": 0,
            "message": f"identical outcomes on all {n} items — no change observed",
            "evidence": f"baseline {acc_base:.3f}, candidate {acc_cand:.3f}, 95% CI [{ci_lo:+.3f}, {ci_hi:+.3f}] — agreement on this sample does not rule out a difference that large",
            "remediation": "No action. Identical outcomes are a fact about these rows, not a statistical claim — the interval says how much the sample still leaves open.",
        })
    elif b == 0 and c > 0:
        # Strictly worse: the candidate regresses on cases and improves
        # on none. That is a release decision being made by silence if
        # it only warns, so it fails the run whatever the p-value says
        # — even when the test is underpowered, a candidate that is
        # worse on every discordant case is not a candidate to ship
        # quietly. A human must decide explicitly whether these
        # regressions are acceptable.
        findings.append({
            "id": "EVAL-04",
            "severity": "FAIL",
            "file": "comparison",
            "line": 0,
            "message": f"strictly worse: the candidate regresses on {c} cases and improves on none — an explicit human release decision is required",
            "evidence": f"baseline {acc_base:.3f}, candidate {acc_cand:.3f}, diff {diff:+.3f}, b={b} improvements, c={c} regressions, 95% CI [{ci_lo:+.3f}, {ci_hi:+.3f}]",
            "remediation": "Do not merge or release on this evidence. A human must decide explicitly whether these regressions are acceptable — the checker will not pass a candidate that is worse on every discordant case.",
        })
    elif c - b >= 7 and b <= 1:
        # Lopsided: the candidate regresses far more often than it
        # improves. Eight regressions against one gain is nearly as
        # bad as strictly worse, and the small-sample rule must not
        # turn it into a warning. The threshold is stated plainly:
        # regressions outnumber gains by at least 7, with at most one
        # gain. A human must decide explicitly whether these
        # regressions are acceptable.
        findings.append({
            "id": "EVAL-04",
            "severity": "FAIL",
            "file": "comparison",
            "line": 0,
            "message": f"lopsided: the candidate regresses on {c} cases and improves on only {b} — an explicit human release decision is required",
            "evidence": f"baseline {acc_base:.3f}, candidate {acc_cand:.3f}, diff {diff:+.3f}, b={b} improvements, c={c} regressions, 95% CI [{ci_lo:+.3f}, {ci_hi:+.3f}]",
            "remediation": "Do not merge or release on this evidence. A human must decide explicitly whether these regressions are acceptable — the checker will not pass a candidate that regresses on nearly every discordant case.",
        })
    elif p < ALPHA and diff > 0:
        findings.append({
            "id": "EVAL-04",
            "severity": "PASS",
            "file": "comparison",
            "line": 0,
            "message": f"improvement: candidate is better and the difference is significant ({p_text(p)})",
            "evidence": f"baseline {acc_base:.3f}, candidate {acc_cand:.3f}, diff {diff:+.3f}, 95% CI [{ci_lo:+.3f}, {ci_hi:+.3f}]",
            "remediation": "Record the before and after rates with the run date and the commit, and keep the losing version in the record.",
        })
    elif p < ALPHA and diff < 0:
        findings.append({
            "id": "EVAL-04",
            "severity": "FAIL",
            "file": "comparison",
            "line": 0,
            "message": f"significant regression: candidate is worse and the difference is significant ({p_text(p)})",
            "evidence": f"baseline {acc_base:.3f}, candidate {acc_cand:.3f}, diff {diff:+.3f}, 95% CI [{ci_lo:+.3f}, {ci_hi:+.3f}]",
            "remediation": "Do not merge. Diagnose the failing stage first — check retrieval before ranking, ranking before generation — and fix the stage that failed.",
        })
    elif b + c < 10:
        # Non-significant on few discordant pairs: the non-result may
        # be a power failure, so no improvement is claimed. A
        # significant result never reaches this branch — it was
        # decided above, whatever the discordant count.
        findings.append({
            "id": "EVAL-04",
            "severity": "WARN",
            "file": "comparison",
            "line": 0,
            "message": "not enough evidence — the test is underpowered, so no improvement is claimed",
            "evidence": f"baseline {acc_base:.3f}, candidate {acc_cand:.3f}, diff {diff:+.3f}, {p_text(p)} on {b + c} discordant pairs{ci_note}",
            "remediation": "Grow the golden set and re-run; do not present the difference as a win.",
        })
    else:
        findings.append({
            "id": "EVAL-04",
            "severity": "WARN",
            "file": "comparison",
            "line": 0,
            "message": "not enough evidence — the difference is not significant, so no improvement is claimed",
            "evidence": f"baseline {acc_base:.3f}, candidate {acc_cand:.3f}, diff {diff:+.3f}, {p_text(p)}, 95% CI [{ci_lo:+.3f}, {ci_hi:+.3f}]{ci_note}",
            "remediation": "Say 'not enough evidence', never 'no difference'. Grow the set or accept that this change is unproven.",
        })

    return findings, summary


def skill_states_paired_counts(skill_paths):
    """Check the skill states the paired counts and set sizes for the
    numeric-match and citation comparisons. Returns (ok, detail):
    ok is True only when the skill text names b of 6 and c of 2 beside
    the numeric-match figures and b of 14 and c of 5 beside the
    citation figures, with the 80-question and 120-question set sizes.
    skill_paths is a list of candidate paths; the first one that
    opens is read. A missing or unreadable skill file counts
    as not stated."""
    text = None
    for skill_path in skill_paths:
        try:
            with open(skill_path, "r", encoding="utf-8") as f:
                text = f.read()
        except FileNotFoundError:
            continue
        except OSError:
            break
        break
    if text is None:
        return False, "the skill file could not be read"
    checks = (
        ("b of 6" in text and "c of 2" in text, "numeric match b of 6 and c of 2"),
        ("b of 14" in text and "c of 5" in text, "citation b of 14 and c of 5"),
        ("80 questions" in text, "80-question numeric-match set size"),
        ("120 questions" in text, "120-question citation set size"),
    )
    missing = [label for ok, label in checks if not ok]
    if missing:
        return False, "missing from the skill: " + "; ".join(missing)
    return True, "the skill states b of 6 and c of 2 on 80 questions for numeric match and b of 14 and c of 5 on 120 questions for citation"


def self_test():
    """Check the skill's worked example figures (an example from one project).

    The skill states, for the numeric-match comparison, 0.925 against
    0.875 with a McNemar p value of 0.289; for citation, 0.900 against
    0.825 with p 0.064; and for Recall at 5, 0.911 with the ticker filter
    against 0.868 without it, on 1782 questions. The skill does not state
    the sample size or the paired counts (b, c) for the numeric-match
    and citation comparisons, so this test checks internal consistency,
    not exact reproduction:
    - the stated interpretations must follow from the stated p-values;
    - there must exist a feasible sample size for each p-value, found
      by exact binomial inversion (see feasible_n_range), not by
      inverting a chi-square approximation;
    - the recall figures must match integer counts on 1782 questions.
    Returns (findings, failed, warned).
    """
    findings = []

    # EVAL-S1/S2: the interpretation follows from the p-value.
    for check_id, name, p in (("EVAL-S1", "numeric match", 0.289), ("EVAL-S2", "citation", 0.064)):
        if p > ALPHA:
            findings.append({
                "id": check_id,
                "severity": "PASS",
                "file": "self-test",
                "line": 0,
                "message": f"{name}: p={p} is above 0.05, so the skill is right not to present it as a win",
                "evidence": "the skill says 'not significant and must not be presented as a win'",
                "remediation": "No action.",
            })
        else:
            findings.append({
                "id": check_id,
                "severity": "FAIL",
                "file": "self-test",
                "line": 0,
                "message": f"{name}: p={p} is below 0.05, but the skill calls it not significant",
                "evidence": "",
                "remediation": "Correct the p-value or the interpretation in the skill.",
            })

    # EVAL-S3/S4: a feasible sample size must exist for each p-value.
    # The inversion is exact: feasible_n_range searches integer paired
    # counts (b, c) and sample sizes n, scoring every candidate pair
    # with the exact two-sided binomial p-value — the same exact test
    # the comparer uses — and a sample size counts as feasible only
    # when some (b, c) reproduces the stated accuracies and p-value
    # within their 3-decimal rounding. No chi-square approximation is
    # used anywhere in this verdict. If no exact inversion exists, the
    # published p-value is consistent only with the chi-square
    # approximation, so it was probably computed with one: the finding
    # warns instead of failing, and the bound it reports is labelled
    # APPROXIMATE, with the reason, rather than silently using the
    # approximation.
    maxima = {}
    for check_id, name, acc_cand, acc_base, p in (
        ("EVAL-S3", "numeric match", 0.925, 0.875, 0.289),
        ("EVAL-S4", "citation", 0.900, 0.825, 0.064),
    ):
        d = acc_cand - acc_base
        result = feasible_n_range(acc_cand, acc_base, p)
        if result is not None:
            lo_n, hi_n, count = result
            maxima[name] = hi_n
            findings.append({
                "id": check_id,
                "severity": "PASS",
                "file": "self-test",
                "line": 0,
                "message": f"{name}: the stated accuracies and p-value are feasible on a sample of roughly {lo_n} to {hi_n} items",
                "evidence": f"diff {d:.3f}, exact two-sided binomial p={p} reproduced by integer paired counts; {count} sample sizes in that range work",
                "remediation": "No action on the figures — but see EVAL-S6: the subset size should be recorded.",
            })
        else:
            chi2 = p_to_chi2(p)
            lo_n = chi2 / d
            hi_n = chi2 / (d * d)
            maxima[name] = int(hi_n)
            findings.append({
                "id": check_id,
                "severity": "WARN",
                "file": "self-test",
                "line": 0,
                "message": f"{name}: no sample size reproduces the stated accuracies and p-value exactly — the published p-value is consistent only with the chi-square approximation, so it was probably computed with one. The bound below is APPROXIMATE, not exact: roughly {max(1, int(lo_n))} to {int(hi_n)} items",
                "evidence": f"diff {d:.3f}, exact binomial inversion finds no (b, c) and n; chi2 {chi2:.2f} from p={p} by approximation",
                "remediation": "Recompute the p-value from the committed per-row files with the exact test and publish b and c beside it.",
            })

    # EVAL-S5: the recall figures must match integer counts on 1782.
    def count_for(value, n):
        best = None
        for k in range(n + 1):
            if round(k / n, 3) == value:
                if best is None or abs(k / n - value) < abs(best / n - value):
                    best = k
        return best

    k_with = count_for(0.911, 1782)
    k_without = count_for(0.868, 1782)
    if k_with is not None and k_without is not None:
        findings.append({
            "id": "EVAL-S5",
            "severity": "PASS",
            "file": "self-test",
            "line": 0,
            "message": "Recall at 5 figures match integer counts on 1782 questions",
            "evidence": f"0.911 is {k_with}/1782, 0.868 is {k_without}/1782",
            "remediation": "No action.",
        })
    else:
        findings.append({
            "id": "EVAL-S5",
            "severity": "FAIL",
            "file": "self-test",
            "line": 0,
            "message": "Recall at 5 figures do not match any integer count on 1782 questions",
            "evidence": "",
            "remediation": "Check the stated set size or the stated rates in the skill.",
        })

    # EVAL-S6: the subset sizes and the paired counts must be stated in
    # the skill, beside the p-values they belong to. The feasible ranges
    # above end at about {maxima} — both far below 1782 — so those two
    # comparisons cannot have run on the full 1782-question set. The
    # skill now publishes the exact counts from the committed per-row
    # file, so both p-values are recomputable from the numbers on the
    # page; this check reads the skill and passes only when they are
    # actually there.
    # Repo layout: scripts/ beside evals-and-testing/. Installed layout:
    # <skills>/evals-and-testing/scripts/eval-check.py.
    here = os.path.dirname(os.path.abspath(__file__))
    skill_paths = [
        os.path.join(here, "..", "evals-and-testing", "SKILL.md"),
        os.path.join(here, "..", "..", "evals-and-testing", "SKILL.md"),
    ]
    stated, detail = skill_states_paired_counts(skill_paths)
    if stated:
        findings.append({
            "id": "EVAL-S6",
            "severity": "PASS",
            "file": "self-test",
            "line": 0,
            "message": "the skill states the sample size and the paired counts (b, c) for the numeric-match and citation comparisons",
            "evidence": detail,
            "remediation": "No action.",
        })
    else:
        findings.append({
            "id": "EVAL-S6",
            "severity": "WARN",
            "file": "self-test",
            "line": 0,
            "message": f"the skill does not state the sample size or the paired counts (b, c) for the numeric-match and citation comparisons — the p-values were reported without them — and the stated p-values imply they ran on at most {maxima['numeric match']} and {maxima['citation']} items, not the full 1782-question set",
            "evidence": "feasible ranges end at the exact binomial inversion maxima above; " + detail,
            "remediation": "Publish the paired counts (b and c) and the set size beside the numeric-match and citation numbers in the skill, as the skill itself now requires. Until then the worked p-values are reported, not recomputable.",
        })

    # EVAL-S7/S8: the power rule. A significant exact result stands
    # whatever the discordant count — the test had enough power for
    # the effect it found — while a non-significant result on fewer
    # than 10 discordant pairs still warns that the non-result may
    # be a power failure. The Gemini build case is the pin: 25
    # questions, b=7, c=0, exact p=0.015625.
    def _outcomes(a, b, c, d):
        base, cand = {}, {}
        i = 0
        for count, base_ok, cand_ok in ((a, True, True), (b, False, True),
                                        (c, True, False), (d, False, False)):
            for _ in range(count):
                i += 1
                rid = f"q{i:03d}"
                base[rid] = base_ok
                cand[rid] = cand_ok
        return base, cand

    base, cand = _outcomes(18, 7, 0, 0)
    s7, _ = compare(base, cand, None, "baseline.jsonl", "candidate.jsonl", "")
    s7_verdict = [f for f in s7 if f["id"] == "EVAL-04"]
    s7_power = [f for f in s7 if f["id"] == "EVAL-05"]
    if s7_verdict and s7_verdict[0]["severity"] == "PASS" and not s7_power:
        findings.append({
            "id": "EVAL-S7",
            "severity": "PASS",
            "file": "self-test",
            "line": 0,
            "message": "a significant exact result stands on few discordant pairs: b=7, c=0 on 25 questions gives p=0.015625 and the improvement passes with no underpowered warning",
            "evidence": "EVAL-04 PASS improvement, no EVAL-05 finding",
            "remediation": "No action.",
        })
    else:
        findings.append({
            "id": "EVAL-S7",
            "severity": "FAIL",
            "file": "self-test",
            "line": 0,
            "message": "a significant exact result on few discordant pairs does not pass: b=7, c=0 on 25 questions must be an improvement, not an underpowered warning",
            "evidence": "",
            "remediation": "Fix the EVAL-04/EVAL-05 power rule: a significant result proves the test had enough power for the effect it found.",
        })

    base, cand = _outcomes(20, 2, 1, 2)
    s8, _ = compare(base, cand, None, "baseline.jsonl", "candidate.jsonl", "")
    s8_verdict = [f for f in s8 if f["id"] == "EVAL-04"]
    s8_power = [f for f in s8 if f["id"] == "EVAL-05"]
    if (s8_power and s8_power[0]["severity"] == "WARN"
            and s8_verdict and s8_verdict[0]["severity"] == "WARN"):
        findings.append({
            "id": "EVAL-S8",
            "severity": "PASS",
            "file": "self-test",
            "line": 0,
            "message": "a non-significant result on few discordant pairs still warns: b=2, c=1 on 25 questions gives p=1.000 and the underpowered warning fires",
            "evidence": "EVAL-05 WARN underpowered, EVAL-04 WARN not enough evidence",
            "remediation": "No action.",
        })
    else:
        findings.append({
            "id": "EVAL-S8",
            "severity": "FAIL",
            "file": "self-test",
            "line": 0,
            "message": "a non-significant result on few discordant pairs does not warn: b=2, c=1 on 25 questions must carry the underpowered warning",
            "evidence": "",
            "remediation": "Fix the EVAL-05 rule: it must fire when the result is not significant and fewer than 10 discordant pairs back it.",
        })

    failed = sum(1 for f in findings if f["severity"] == "FAIL")
    warned = sum(1 for f in findings if f["severity"] == "WARN")
    return findings, failed, warned


def print_text(findings, summary, scanned, unreadable):
    order = {"FAIL": 0, "WARN": 1, "PASS": 2}
    for f in sorted(findings, key=lambda x: (order[x["severity"]], x["id"])):
        loc = f["file"] if f["line"] == 0 else f"{f['file']}:{f['line']}"
        print(f"{f['severity']}  {f['id']}  {loc}  {f['message']}")
        if f["evidence"]:
            print(f"        {f['evidence'][:200]}")
    if summary is not None:
        print(
            f"\nbaseline {summary['acc_baseline']:.3f}, candidate {summary['acc_candidate']:.3f}, "
            f"diff {summary['diff']:+.3f} on n={summary['n']}"
        )
        print(
            f"discordant pairs: b={summary['b_base_wrong_cand_right']} (baseline wrong, candidate right), "
            f"c={summary['c_base_right_cand_wrong']} (baseline right, candidate wrong)"
        )
        print(
            f"McNemar exact {p_text(summary['p'])} (chi2={summary['chi2']:.3f} for reference), "
            f"95% CI for the difference [{summary['ci_lo']:+.3f}, {summary['ci_hi']:+.3f}]"
        )
    failed = sum(1 for f in findings if f["severity"] == "FAIL")
    warned = sum(1 for f in findings if f["severity"] == "WARN")
    print(f"\nScanned {scanned} files ({unreadable} could not be read).")
    print(f"{failed} failed, {warned} warnings.")
    print("Still needs a human: whether the golden set itself is fair, whether")
    print("the change under test is the only change, and whether a non-significant")
    print("result is worth pursuing with a bigger set — see evals-and-testing/SKILL.md.")
    print("A passing run means only that the implemented checks passed. It is not")
    print("proof the system is good, and a non-significant result is not proof")
    print("the two versions are equal.")


def main(argv=None):
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(encoding="utf-8", errors="backslashreplace")
            except (OSError, ValueError):
                pass
    parser = argparse.ArgumentParser(
        description="Compare two paired evaluation runs on the same golden set."
    )
    parser.add_argument("path", nargs="?", default=".", help="directory with baseline.jsonl and candidate.jsonl (default: current directory)")
    parser.add_argument("--baseline", help="baseline run file (default: baseline.jsonl in path)")
    parser.add_argument("--candidate", help="candidate run file (default: candidate.jsonl in path)")
    parser.add_argument("--golden", help="golden set file (default: golden.jsonl in path, if present)")
    parser.add_argument("--strict", action="store_true", help="warnings also fail the run")
    parser.add_argument("--json", action="store_true", help="print findings as JSON instead of text")
    parser.add_argument("--self-test", action="store_true", help="check the skill's worked example figures (an example from one project)")
    args = parser.parse_args(argv)

    if args.self_test:
        findings, failed, warned = self_test()
        if args.json:
            print(json.dumps({"findings": findings, "failed": failed, "warnings": warned}, indent=2))
        else:
            print_text(findings, None, 0, 0)
        return 1 if failed or (args.strict and warned) else 0

    root = os.path.abspath(args.path)
    if not os.path.isdir(root):
        print(f"not a directory: {root}", file=sys.stderr)
        return 2
    base_path = args.baseline or os.path.join(root, "baseline.jsonl")
    cand_path = args.candidate or os.path.join(root, "candidate.jsonl")
    gold_path = args.golden
    if gold_path is None:
        maybe = os.path.join(root, "golden.jsonl")
        gold_path = maybe if os.path.exists(maybe) else None
    for label, path in (("baseline", base_path), ("candidate", cand_path)):
        if not os.path.exists(path):
            print(f"missing {label} file: {path}", file=sys.stderr)
            print("Expected baseline.jsonl and candidate.jsonl in the directory,", file=sys.stderr)
            print("or pass --baseline and --candidate explicitly.", file=sys.stderr)
            return 2

    baseline, base_problems = load_run(base_path, "baseline")
    candidate, cand_problems = load_run(cand_path, "candidate")
    findings = base_problems + cand_problems
    scanned = 2
    try:
        same_file = os.path.samefile(base_path, cand_path)
    except OSError:
        same_file = False
    if same_file:
        # A job wired to compare a run with itself would report
        # "identical outcomes" and exit 0 with nothing compared.
        findings.append({
            "id": "EVAL-01",
            "severity": "FAIL",
            "file": os.path.basename(cand_path),
            "line": 0,
            "message": "baseline and candidate are the same file, so nothing was compared",
            "evidence": os.path.abspath(base_path),
            "remediation": "Pass the two runs as two files: the baseline run and the candidate run of the same golden set.",
        })
    golden = None
    if gold_path is not None:
        gold_rows, gold_read = read_jsonl(gold_path)
        scanned += 1
        if gold_read:
            findings.append({
                "id": "EVAL-03",
                "severity": "FAIL",
                "file": os.path.basename(gold_path),
                "line": gold_read[0][0],
                "message": gold_read[0][1],
                "evidence": "",
                "remediation": "Fix the malformed row in the golden set.",
            })
        golden = {}
        # The golden set gets the same validation as the two runs
        # (ids and duplicates), minus the 'correct' check its rows do
        # not carry. A golden row with an invalid id or a duplicate
        # normalised id fails loudly instead of being silently dropped
        # or overwriting the earlier row.
        for line_no, msg in validate_rows(gold_rows, gold_path, require_correct=False):
            findings.append({
                "id": "EVAL-03",
                "severity": "FAIL",
                "file": os.path.basename(gold_path),
                "line": line_no,
                "message": msg,
                "evidence": "",
                "remediation": "Fix the row in the golden set so every row has a valid id and no id repeats.",
            })
        for _, obj in gold_rows:
            nid = normalise_id(obj.get("id"))
            if nid is not None:
                golden[nid] = obj

    if not any(f["severity"] == "FAIL" for f in findings):
        more, summary = compare(
            baseline, candidate, golden,
            os.path.basename(base_path), os.path.basename(cand_path),
            os.path.basename(gold_path) if gold_path else "",
        )
        findings += more
    else:
        summary = None

    failed = sum(1 for f in findings if f["severity"] == "FAIL")
    warned = sum(1 for f in findings if f["severity"] == "WARN")
    unreadable = sum(1 for f in findings if f["message"].startswith("cannot read file"))

    if args.json:
        print(json.dumps({
            "root": root,
            "scanned_files": scanned,
            "unreadable_files": unreadable,
            "failed": failed,
            "warnings": warned,
            "summary": summary,
            "findings": findings,
        }, indent=2))
        return 1 if failed or (args.strict and warned) else 0

    print_text(findings, summary, scanned, unreadable)
    return 1 if failed or (args.strict and warned) else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as _exc:
        sys.stderr.write(f"internal error: {type(_exc).__name__}: {_exc}\n")
        raise SystemExit(3)
