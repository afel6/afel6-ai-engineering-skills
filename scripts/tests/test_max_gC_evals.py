"""Max-test regression tests, group gC, part 1: eval-check.py,
judge-eval.py, rag-eval.py and rag-quality/scripts/verify_claims.py.

Every test here failed on the tree before the fix it names, unless its
docstring says "guard". Each test builds its input in a temp folder and
runs the script as a subprocess with PYTHONIOENCODING=utf-8. Run from
the repo root:

    python3 -m unittest scripts.tests.test_max_gC_evals -v
"""

import importlib.util
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from fractions import Fraction
from math import comb

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.normpath(os.path.join(HERE, ".."))
REPO = os.path.normpath(os.path.join(SCRIPTS, ".."))
EVAL_CHECK = os.path.join(SCRIPTS, "eval-check.py")
JUDGE_EVAL = os.path.join(SCRIPTS, "judge-eval.py")
RAG_EVAL = os.path.join(SCRIPTS, "rag-eval.py")
VERIFY_CLAIMS = os.path.join(REPO, "rag-quality", "scripts", "verify_claims.py")
BOM = b"\xef\xbb\xbf"


def run(script, argv, timeout=120):
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    proc = subprocess.run([sys.executable, script] + list(argv), capture_output=True,
                          env=env, timeout=timeout)
    return (proc.returncode, proc.stdout.decode("utf-8", "replace"),
            proc.stderr.decode("utf-8", "replace"))


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if isinstance(data, str):
        data = data.encode("utf-8")
    with open(path, "wb") as f:
        f.write(data)
    return path


def jsonl(rows):
    return "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)


def load(script, name):
    spec = importlib.util.spec_from_file_location(name, script)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def paired(a, b, c, d):
    """a both right, b candidate only, c baseline only, d both wrong."""
    base, cand = [], []
    i = 0
    for count, bo, co in ((a, True, True), (b, False, True), (c, True, False), (d, False, False)):
        for _ in range(count):
            i += 1
            base.append({"id": f"q{i:05d}", "correct": bo})
            cand.append({"id": f"q{i:05d}", "correct": co})
    return base, cand


class EvalDir:
    """A temp folder with baseline.jsonl and candidate.jsonl."""

    def __init__(self, base, cand, golden=None):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name
        write(os.path.join(self.root, "baseline.jsonl"), base if isinstance(base, (bytes, str)) else jsonl(base))
        write(os.path.join(self.root, "candidate.jsonl"), cand if isinstance(cand, (bytes, str)) else jsonl(cand))
        if golden is not None:
            write(os.path.join(self.root, "golden.jsonl"), golden if isinstance(golden, (bytes, str)) else jsonl(golden))

    def __enter__(self):
        return self.root

    def __exit__(self, *exc):
        self.tmp.cleanup()


def exact_p(b, c):
    m = b + c
    k = min(b, c)
    return float(min(Fraction(1), 2 * Fraction(sum(comb(m, i) for i in range(k + 1)), 2 ** m)))


# --------------------------------------------------------------------------
# eval-check.py
# --------------------------------------------------------------------------
class EvalCheckByteOrderMark(unittest.TestCase):
    def test_utf8_byte_order_mark_is_read_as_utf8(self):
        """E1: a file saved as "UTF-8 with BOM" (the Windows default of
        several editors and of PowerShell 5 -Encoding utf8) is the same
        data and must compare, not fail its first row."""
        base, cand = paired(30, 12, 2, 6)
        with EvalDir(BOM + jsonl(base).encode(), BOM + jsonl(cand).encode(),
                     golden=BOM + jsonl([{"id": r["id"]} for r in base]).encode()) as root:
            rc, out, err = run(EVAL_CHECK, [root])
        self.assertEqual(rc, 0, out + err)
        self.assertIn("improvement", out)
        self.assertNotIn("EVAL-03", out)


class EvalCheckUnreadableBytes(unittest.TestCase):
    def check(self, files):
        base, cand = paired(30, 12, 2, 6)
        data = {"baseline": jsonl(base).encode(), "candidate": jsonl(cand).encode(), "golden": None}
        data.update(files)
        with EvalDir(data["baseline"], data["candidate"], golden=data["golden"]) as root:
            rc, out, err = run(EVAL_CHECK, [root])
        self.assertEqual(rc, 1, out + err)
        self.assertNotIn("internal error", err)
        self.assertNotIn("Traceback", err)
        self.assertIn("EVAL-03", out)
        self.assertIn("not UTF-8 text", out)
        return out

    def test_utf16_candidate_is_a_failed_row_not_a_crash(self):
        """E2: was exit 3 "internal error: UnicodeDecodeError"."""
        _, cand = paired(30, 12, 2, 6)
        out = self.check({"candidate": jsonl(cand).encode("utf-16")})
        self.assertIn("(1 could not be read)", out)

    def test_invalid_utf8_baseline_is_a_failed_row_not_a_crash(self):
        """E2: one bad byte in the baseline."""
        base, _ = paired(30, 12, 2, 6)
        self.check({"baseline": jsonl(base).encode() + b'{"id": "caf\xe9", "correct": true}\n'})

    def test_unreadable_golden_set_is_a_failed_row_not_a_crash(self):
        """E2: the golden set gets the same treatment as the two runs."""
        self.check({"golden": b"\xff\xfe\x00{\n"})


class EvalCheckLargeSets(unittest.TestCase):
    def test_exact_test_on_39800_discordant_pairs_finishes(self):
        """E3: the exact tail was summed with one fresh binomial
        coefficient per term, which took over two minutes on 39,800
        discordant pairs (100,000 rows). It must finish in seconds and
        still be exact."""
        base, cand = paired(50000, 20000, 19800, 10200)
        with EvalDir(base, cand) as root:
            try:
                rc, out, err = run(EVAL_CHECK, [root, "--json"], timeout=30)
            except subprocess.TimeoutExpired:
                self.fail("eval-check.py did not finish in 30 seconds on 100,000 rows")
        self.assertEqual(rc, 0, err)
        p = json.loads(out)["summary"]["p"]
        # Reference: 2 * P(X <= 19800), X ~ Binomial(39800, 0.5), by the
        # symmetric middle sum, exact integers.
        m, k = 39800, 19800
        middle = sum(comb(m, i) for i in range(k + 1, m - k))
        want = float(Fraction(2 ** m - middle, 2 ** m))
        self.assertEqual(p, want)

    def test_exact_p_matches_hand_computation_on_small_tables(self):
        """Guard: the rewritten tail sum gives the same exact p as the
        definition on every (b, c) up to 40 discordant pairs."""
        mod = load(EVAL_CHECK, "eval_check_max_gc")
        for m in range(0, 41):
            for b in range(0, m + 1):
                c = m - b
                _chi2, p, _ = mod.mcnemar(b, c)
                want = 1.0 if m == 0 else exact_p(b, c)
                self.assertEqual(p, want, (b, c))

    def test_p_that_underflows_is_zero_without_a_long_sum(self):
        """E3: a one-sided result on a huge set has p below the smallest
        float; it must return 0.0 at once, not sum 100,001 coefficients
        of a million-bit binomial."""
        code = ("import importlib.util, sys\n"
                "spec = importlib.util.spec_from_file_location('ec', sys.argv[1])\n"
                "mod = importlib.util.module_from_spec(spec)\n"
                "spec.loader.exec_module(mod)\n"
                "print(repr(mod.mcnemar(900000, 100000)[1]))\n")
        try:
            proc = subprocess.run([sys.executable, "-c", code, EVAL_CHECK], capture_output=True, timeout=20)
        except subprocess.TimeoutExpired:
            self.fail("mcnemar(900000, 100000) did not return in 20 seconds")
        self.assertEqual(proc.stdout.decode().strip(), "0.0", proc.stderr.decode())


class EvalCheckPrintedP(unittest.TestCase):
    def printed(self, a, b, c, d):
        with EvalDir(*paired(a, b, c, d)) as root:
            rc, out, err = run(EVAL_CHECK, [root])
        return rc, out

    def test_significant_p_is_not_printed_as_0_050(self):
        """E4: b=42, c=25 has exact p = 0.0498, a significant
        improvement, and it was printed as "significant (p=0.050)"."""
        rc, out = self.printed(300, 42, 25, 33)
        self.assertEqual(rc, 0, out)
        self.assertIn("improvement", out)
        self.assertNotIn("p=0.050)", out)
        self.assertNotIn("p=0.050 ", out)
        for shown in re.findall(r"p=([0-9.e-]+)", out):
            self.assertLess(float(shown.rstrip(".")), 0.05, out)

    def test_non_significant_p_just_above_0_05_is_not_printed_as_0_050(self):
        """E4: b=22, c=10 has exact p = 0.0501: not significant. The
        printed value must read as above 0.05."""
        rc, out = self.printed(0, 22, 10, 0)
        self.assertIn("not enough evidence", out)
        shown = re.findall(r"McNemar exact p=([0-9.e-]+)", out)
        self.assertTrue(shown, out)
        self.assertGreater(float(shown[0]), 0.05, out)

    def test_tiny_p_is_not_printed_as_zero(self):
        """E4: b=60, c=21 has exact p = 1.7e-05 and was printed as
        "p=0.000"; a p-value is never zero."""
        rc, out = self.printed(500, 60, 21, 419)
        self.assertNotIn("p=0.000", out)
        shown = re.findall(r"McNemar exact p=([0-9.e-]+)", out)
        self.assertTrue(shown, out)
        self.assertAlmostEqual(float(shown[0]), exact_p(60, 21), delta=0.05 * exact_p(60, 21))

    def test_ordinary_p_keeps_three_decimals(self):
        """Guard: the worked example still prints p=0.289."""
        rc, out = self.printed(68, 6, 2, 4)
        self.assertIn("McNemar exact p=0.289 ", out)


class EvalCheckSameFile(unittest.TestCase):
    def test_baseline_file_passed_as_the_candidate_fails(self):
        """E5: a CI job wired to compare a run with itself reported
        "identical outcomes" and exit 0; nothing was compared."""
        base, cand = paired(30, 12, 2, 6)
        with EvalDir(base, cand) as root:
            rc, out, err = run(EVAL_CHECK, [root, "--candidate", os.path.join(root, "baseline.jsonl")])
        self.assertEqual(rc, 1, out + err)
        self.assertIn("EVAL-01", out)
        self.assertIn("same file", out)

    def test_two_files_with_equal_content_still_compare(self):
        """Guard: equal outcomes in two different files stay a pass."""
        base, _ = paired(30, 0, 0, 6)
        with EvalDir(base, base) as root:
            rc, out, err = run(EVAL_CHECK, [root])
        self.assertEqual(rc, 0, out + err)
        self.assertIn("identical outcomes", out)


class EvalCheckDuplicateKey(unittest.TestCase):
    def test_row_that_states_correct_twice_fails(self):
        """E6: {"id": "q1", "correct": false, "correct": true} was read
        as true: the last value won silently."""
        base, cand = paired(30, 12, 2, 6)
        text = jsonl(cand).replace('"correct": false}', '"correct": false, "correct": true}', 1)
        with EvalDir(base, text) as root:
            rc, out, err = run(EVAL_CHECK, [root])
        self.assertEqual(rc, 1, out + err)
        self.assertIn("EVAL-03", out)
        self.assertIn("more than once", out)


class EvalCheckIntervalNote(unittest.TestCase):
    def test_interval_excluding_zero_with_p_above_alpha_is_explained(self):
        """E7: the skill's own citation example (b=14, c=5 on 120) prints
        p = 0.064 beside an interval of [+0.002, +0.151]. The run must
        say which of the two the verdict follows."""
        with EvalDir(*paired(94, 14, 5, 7)) as root:
            rc, out, err = run(EVAL_CHECK, [root])
        self.assertEqual(rc, 0, out + err)
        self.assertIn("[+0.002, +0.151]", out)
        self.assertIn("interval excludes zero", out)
        self.assertIn("verdict follows the exact p", out)


class EvalCheckDocs(unittest.TestCase):
    def test_skill_and_docstring_name_exit_code_2(self):
        """E8: the script returns 2 for a missing folder or run file,
        and neither SKILL.md nor the script header said so."""
        with open(os.path.join(REPO, "evals-and-testing", "SKILL.md"), encoding="utf-8") as f:
            skill = f.read()
        self.assertRegex(skill, r"Exit code 2 means")
        mod = load(EVAL_CHECK, "eval_check_max_gc3")
        self.assertRegex(mod.__doc__, r"Exit code 2 means|2 means")
        with tempfile.TemporaryDirectory() as d:
            rc, out, err = run(EVAL_CHECK, [os.path.join(d, "nope")])
        self.assertEqual(rc, 2)

    def test_skill_states_the_interval_caveat(self):
        """E7 (doc): the skill says the interval and the exact test can
        disagree, and which one decides."""
        with open(os.path.join(REPO, "evals-and-testing", "SKILL.md"), encoding="utf-8") as f:
            skill = f.read()
        self.assertIn("[+0.002, +0.151]", skill)


# --------------------------------------------------------------------------
# judge-eval.py
# --------------------------------------------------------------------------
def calibration(n_aa=26, n_bb=20, n_ab=2, n_ba=2):
    plan = [("a", "a")] * n_aa + [("b", "b")] * n_bb + [("a", "b")] * n_ab + [("b", "a")] * n_ba
    rows = []
    for i, (human, judge) in enumerate(plan):
        rows.append({
            "id": f"c{i + 1:03d}", "human": human, "judge": judge,
            "judge_swapped": {"a": "b", "b": "a"}[judge],
            "a_words": 120 if i % 2 == 0 else 90, "b_words": 90 if i % 2 == 0 else 120,
            "judge_model": "model-x",
            "a_model": "model-x" if i % 2 == 0 else "model-y",
            "b_model": "model-y" if i % 2 == 0 else "model-x",
        })
    return rows


def run_judge(data, *args):
    with tempfile.TemporaryDirectory() as d:
        path = write(os.path.join(d, "calibration.jsonl"), data if isinstance(data, (bytes, str)) else jsonl(data))
        return run(JUDGE_EVAL, [path] + list(args))


class JudgeEval(unittest.TestCase):
    def test_utf8_byte_order_mark_is_read_as_utf8(self):
        """J1: was "FAIL JUDGE-06 calibration.jsonl:1 not valid JSON"."""
        rc, out, err = run_judge(BOM + jsonl(calibration()).encode())
        self.assertEqual(rc, 0, out + err)
        self.assertIn("Calibrated: yes.", out)

    def test_split_padded_with_repeated_items_fails(self):
        """J2: 25 labelled items listed twice passed as a 50-item split."""
        rows = calibration(13, 10, 1, 1)
        rc, out, err = run_judge(rows * 2)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("JUDGE-06", out)
        self.assertIn("duplicate id", out)
        self.assertIn("Calibrated: no", out)

    def test_same_id_on_every_row_fails(self):
        """J2: ids must name distinct items."""
        rc, out, err = run_judge([dict(r, id="c001") for r in calibration()])
        self.assertEqual(rc, 1, out + err)
        self.assertIn("duplicate id", out)

    def test_negative_word_count_is_a_malformed_row(self):
        """J3: a_words of -5 was accepted and fed the length check."""
        rc, out, err = run_judge([dict(r, a_words=-5) for r in calibration()])
        self.assertEqual(rc, 1, out + err)
        self.assertIn("'a_words' is not a number of words", out)

    def test_nan_word_count_is_a_malformed_row(self):
        """J3: NaN word counts were accepted."""
        text = jsonl(calibration()).replace('"a_words": 120', '"a_words": NaN')
        rc, out, err = run_judge(text)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("'a_words' is not a number of words", out)

    def test_threshold_outside_its_range_is_refused(self):
        """J4: --max-flip-rate 7 switched the position check off and
        --min-items 0 the size check; a threshold outside the range the
        measure can take is a typing error, not a threshold."""
        biased = [dict(r, judge_swapped=r["judge"]) for r in calibration()]
        for flag, value in (("--max-flip-rate", "7"), ("--max-flip-rate", "nan"),
                            ("--max-verbosity-win-rate", "1.5"), ("--max-self-enhancement-gap", "-1"),
                            ("--min-kappa", "2"), ("--min-kappa", "nan"),
                            ("--min-items", "0"), ("--min-items", "-5")):
            with self.subTest(flag=flag, value=value):
                rc, out, err = run_judge(biased, flag, value)
                self.assertEqual(rc, 2, out + err)
                self.assertIn("argument " + flag, err)

    def test_thresholds_inside_their_range_still_work(self):
        """Guard for J4."""
        rc, out, err = run_judge(calibration(), "--min-kappa", "0.5", "--max-flip-rate", "1",
                                 "--max-verbosity-win-rate", "0.7", "--max-self-enhancement-gap", "0",
                                 "--min-items", "1")
        self.assertIn(rc, (0, 1), out + err)
        self.assertNotIn("argument", err)

    def test_distinct_ids_and_plain_counts_still_pass(self):
        """Guard: the honest split is unchanged."""
        rc, out, err = run_judge(calibration())
        self.assertEqual(rc, 0, out + err)


# --------------------------------------------------------------------------
# rag-eval.py
# --------------------------------------------------------------------------
PASSAGE = ("Total revenue for fiscal 2024 was 5.2 billion dollars, up 8% from "
           "4.8 billion dollars in fiscal 2023.")


def rag_row(**changes):
    row = {
        "query": "What was total revenue in fiscal 2024?",
        "retrieved": ["10k-2024-p41", "10k-2024-p44"],
        "relevant": ["10k-2024-p41"],
        "answer": "Total revenue was 5.2 billion dollars [10k-2024-p41].",
        "cited": ["10k-2024-p41"],
        "claims": [{"text": "Total revenue for fiscal 2024 was 5.2 billion dollars.", "cited": ["10k-2024-p41"]}],
        "passages": {"10k-2024-p41": PASSAGE},
    }
    row.update(changes)
    return row


def run_rag(data, *args):
    with tempfile.TemporaryDirectory() as d:
        path = write(os.path.join(d, "eval.jsonl"), data if isinstance(data, (bytes, str)) else jsonl(data))
        return run(RAG_EVAL, [path] + list(args))


class RagEval(unittest.TestCase):
    def test_utf8_byte_order_mark_is_read_as_utf8(self):
        """R1: was "FAIL RAG-01 eval.jsonl:1 not valid JSON"."""
        rc, out, err = run_rag(BOM + jsonl([rag_row()]).encode())
        self.assertEqual(rc, 0, out + err)
        self.assertIn("all 1 checked claims passed", out)

    def test_claim_citing_a_doc_never_retrieved_fails(self):
        """R2: RAG-01 looked at the row's cited list only. A claim that
        cites a document outside the retrieved list, with a passage
        supplied for it, passed RAG-01 and RAG-08."""
        row = rag_row(
            claims=[{"text": "Total revenue for fiscal 2024 was 5.2 billion dollars.", "cited": ["10k-2023-p12"]}],
            passages={"10k-2023-p12": PASSAGE})
        rc, out, err = run_rag([row])
        self.assertEqual(rc, 1, out + err)
        self.assertIn("RAG-01", out)
        self.assertIn("claim cites doc '10k-2023-p12', which was never retrieved", out)

    def test_decimal_comma_equals_decimal_point(self):
        """R3: an answer that writes 5,2 for a passage that writes 5.2
        states the same number."""
        row = rag_row(claims=[{"text": "Total revenue was 5,2 billion dollars.", "cited": ["10k-2024-p41"]}])
        rc, out, err = run_rag([row])
        self.assertEqual(rc, 0, out + err)

    def test_trailing_decimal_zero_is_the_same_number(self):
        """R3: 5.20 and 5.2 are one number."""
        row = rag_row(claims=[{"text": "Total revenue was 5.20 billion dollars.", "cited": ["10k-2024-p41"]}])
        rc, out, err = run_rag([row])
        self.assertEqual(rc, 0, out + err)

    def test_different_decimal_still_fails(self):
        """Guard: 5,9 is not 5.2, and 1,520 is not 1,250."""
        row = rag_row(claims=[{"text": "Total revenue was 5,9 billion dollars.", "cited": ["10k-2024-p41"]}])
        rc, out, err = run_rag([row])
        self.assertEqual(rc, 1, out + err)
        self.assertIn("5,9", out)
        mod = load(RAG_EVAL, "rag_eval_max_gc")
        self.assertEqual(mod.numbers_missing_from("cash was 1,520 million", "cash was 1,250 million"), ["1,520"])
        self.assertEqual(mod.numbers_missing_from("in 2020, revenue grew 20%", "revenue grew 20 percent in 2020"), [])
        self.assertEqual(mod.numbers_missing_from("it was 20", "it was 2020"), ["20"])

    def test_retrieved_given_as_objects_is_a_malformed_row(self):
        """R4: retrieved as [{"id": ..., "score": ...}] ended with exit 3
        "internal error: TypeError: unhashable type"."""
        row = rag_row(retrieved=[{"id": "10k-2024-p41", "score": 0.91}])
        rc, out, err = run_rag([row])
        self.assertEqual(rc, 1, out + err)
        self.assertNotIn("internal error", err)
        self.assertIn("malformed row: 'retrieved' must hold doc ids (strings or whole numbers)", out)

    def test_cited_relevant_and_claim_cited_objects_are_malformed_rows(self):
        """R4: the same crash for cited, relevant and a claim's cited."""
        for changes, field in (
                ({"cited": [{"id": "10k-2024-p41"}]}, "'cited'"),
                ({"relevant": [["10k-2024-p41"]]}, "'relevant'"),
                ({"claims": [{"text": "Revenue was 5.2 billion dollars.", "cited": [{"doc": "10k-2024-p41"}]}]}, "a claim's 'cited'")):
            with self.subTest(field=field):
                rc, out, err = run_rag([rag_row(**changes)])
                self.assertEqual(rc, 1, out + err)
                self.assertNotIn("internal error", err)
                self.assertIn(f"malformed row: {field} must hold doc ids", out)

    def test_whole_number_doc_ids_find_their_passages(self):
        """R6: doc ids written as whole numbers could never be checked,
        because a JSON object's keys are strings: the passage for doc 41
        sits under "41" and was reported as "no passage text supplied"."""
        row = rag_row(retrieved=[41, 44], relevant=[41], cited=[41],
                      answer="Total revenue was 5.2 billion dollars [41].",
                      claims=[{"text": "Total revenue for fiscal 2024 was 5.2 billion dollars.", "cited": [41]}],
                      passages={"41": PASSAGE})
        rc, out, err = run_rag([row], "--strict")
        self.assertEqual(rc, 0, out + err)
        self.assertIn("all 1 checked claims passed", out)
        mixed = rag_row(retrieved=["41", "44"], relevant=[41], cited=[41], claims=[], passages={})
        rc, out, err = run_rag([mixed])
        self.assertEqual(rc, 0, out + err)
        self.assertNotIn("never retrieved", out)

    def test_claim_sharing_only_a_function_word_is_not_supported(self):
        """R7: "The warehouse closed after the flood" cited to a passage
        about a dose "after meals" shares one word in four, "after",
        which cleared the 0.2 floor. The Arabic form of the same pair
        shares only the word for "after". A preposition is not what a
        claim is about."""
        english = rag_row(
            claims=[{"text": "The warehouse closed after the flood.", "cited": ["10k-2024-p41"]}],
            passages={"10k-2024-p41": "The recommended dose is 10 mg daily after meals."})
        arabic = rag_row(
            claims=[{"text": "\u0623\u063a\u0644\u0642 \u0627\u0644\u0645\u0633\u062a\u0648\u062f\u0639 \u0628\u0639\u062f \u0627\u0644\u0641\u064a\u0636\u0627\u0646", "cited": ["10k-2024-p41"]}],
            passages={"10k-2024-p41": "\u0627\u0644\u062c\u0631\u0639\u0629 \u0627\u0644\u0645\u0648\u0635\u0649 \u0628\u0647\u0627 \u0647\u064a \u0661\u0660 \u0645\u0644\u063a \u064a\u0648\u0645\u064a\u0627 \u0628\u0639\u062f \u0627\u0644\u0637\u0639\u0627\u0645."})
        for name, row in (("english", english), ("arabic", arabic)):
            with self.subTest(language=name):
                rc, out, err = run_rag([row])
                self.assertEqual(rc, 1, out + err)
                self.assertIn("RAG-08", out)
                self.assertIn("claim-coverage proxy 0.00", out)

    def test_arabic_claim_its_passage_states_still_passes(self):
        """Guard for R7: an Arabic claim that repeats its passage
        passes, function words or not."""
        row = rag_row(
            claims=[{"text": "\u0627\u0644\u062c\u0631\u0639\u0629 \u0627\u0644\u0645\u0648\u0635\u0649 \u0628\u0647\u0627 \u0647\u064a \u0661\u0660 \u0645\u0644\u063a \u064a\u0648\u0645\u064a\u0627", "cited": ["10k-2024-p41"]}],
            passages={"10k-2024-p41": "\u0627\u0644\u062c\u0631\u0639\u0629 \u0627\u0644\u0645\u0648\u0635\u0649 \u0628\u0647\u0627 \u0647\u064a \u0661\u0660 \u0645\u0644\u063a \u064a\u0648\u0645\u064a\u0627 \u0628\u0639\u062f \u0627\u0644\u0637\u0639\u0627\u0645."})
        rc, out, err = run_rag([row])
        self.assertEqual(rc, 0, out + err)
        self.assertIn("all 1 checked claims passed", out)

    def test_gate_value_that_is_not_a_rate_is_refused(self):
        """R5: --min-recall5 nan made the gate unable to fail."""
        miss = rag_row(retrieved=["x"], cited=[], answer="The sources do not say.", claims=[], passages={})
        for flag in ("--min-recall5", "--min-mrr"):
            for value in ("nan", "inf", "-0.1", "85"):
                with self.subTest(flag=flag, value=value):
                    rc, out, err = run_rag([miss], flag, value)
                    self.assertEqual(rc, 2, out + err)
                    self.assertIn("between 0 and 1", err)

    def test_gate_values_inside_the_range_still_work(self):
        """Guard: 0, 1 and 0.85 are accepted."""
        for value in ("0", "1", "0.85"):
            rc, out, err = run_rag([rag_row()], "--min-recall5", value)
            self.assertEqual(rc, 0, out + err)


# --------------------------------------------------------------------------
# verify_claims.py
# --------------------------------------------------------------------------
ROWS_CSV = "question_id,hit_at_5,citation_ok\n" + "".join(
    f"q{i:03d},{1 if i < 91 else 0},{1 if i < 85 else 0}\n" for i in range(100))


def run_verify(claims, rows):
    with tempfile.TemporaryDirectory() as d:
        c = write(os.path.join(d, "claims.json"), claims if isinstance(claims, (bytes, str)) else json.dumps(claims))
        r = write(os.path.join(d, "rows.csv"), rows)
        return run(VERIFY_CLAIMS, ["--claims", c, "--rows", r])


class VerifyClaims(unittest.TestCase):
    def test_csv_saved_with_a_byte_order_mark_keeps_its_first_column(self):
        """V1: Excel's "CSV UTF-8" starts with a byte-order mark, which
        was glued to the first column name, so a claim on that column
        failed with "column missing from per-row file"."""
        rows = ROWS_CSV.replace("question_id,hit_at_5", "hit_at_5,question_id", 1)
        rows = "\n".join([rows.splitlines()[0]] + [
            ",".join([ln.split(",")[1], ln.split(",")[0], ln.split(",")[2]]) for ln in rows.splitlines()[1:]]) + "\n"
        rc, out, err = run_verify([{"name": "hit_at_5", "expected": 0.91}], BOM + rows.encode())
        self.assertEqual(rc, 0, out + err)
        self.assertIn("1/1 claims pass", out)

    def test_claims_file_with_a_byte_order_mark_is_read(self):
        """V1: was exit 2 "is not valid: Unexpected UTF-8 BOM"."""
        rc, out, err = run_verify(BOM + json.dumps([{"name": "hit_at_5", "expected": 0.91}]).encode(), ROWS_CSV)
        self.assertEqual(rc, 0, out + err)

    def test_infinite_tolerance_fails_the_claim(self):
        """V2: a tolerance of Infinity passed a claim of 0.2 against
        rows that give 0.91."""
        rc, out, err = run_verify('[{"name": "hit_at_5", "expected": 0.2, "tolerance": Infinity}]', ROWS_CSV)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("FAIL: hit_at_5: tolerance must be a finite number, zero or more", out)

    def test_negative_tolerance_is_named(self):
        """V2: a negative tolerance failed with a line that blamed the
        recomputed value, not the tolerance."""
        rc, out, err = run_verify([{"name": "hit_at_5", "expected": 0.91, "tolerance": -1}], ROWS_CSV)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("tolerance must be a finite number, zero or more", out)

    def test_rows_file_with_nul_bytes_is_bad_input(self):
        """V3: NUL bytes at the head of the CSV were read into the first
        column name and the run passed on the other columns."""
        rc, out, err = run_verify([{"name": "hit_at_5", "expected": 0.91}], b"\x00\x00" + ROWS_CSV.encode())
        self.assertEqual(rc, 2, out + err)
        self.assertIn("NUL", err)

    def test_pass_line_shows_the_tolerance_used(self):
        """V4: a wide tolerance is the claim author's number, so it
        cannot be refused, but the line must show it."""
        rc, out, err = run_verify([{"name": "hit_at_5", "expected": 0.5, "tolerance": 1.0}], ROWS_CSV)
        self.assertEqual(rc, 0, out + err)
        self.assertIn("tolerance 1.0", out)

    def test_honest_claims_still_pass(self):
        """Guard."""
        rc, out, err = run_verify([{"name": "hit_at_5", "expected": 0.91, "tolerance": 0.001},
                                   {"name": "citation_ok", "expected": 0.85}], ROWS_CSV.replace("\n", "\r\n"))
        self.assertEqual(rc, 0, out + err)
        self.assertIn("2/2 claims pass", out)


if __name__ == "__main__":
    unittest.main()
