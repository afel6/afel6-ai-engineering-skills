#!/usr/bin/env python3
"""Evaluate retrieval and citation mechanics the way rag-quality says to.

This is the executable half of the rag-quality skill: the skill tells you
to measure Recall at k, precision and citation accuracy on every run, and
to check that each citation actually supports the claim it is attached to.
This script computes the retrieval metrics and checks the citation
mechanics — whether citations point at documents that were actually
retrieved, and whether numeric claims carry a citation at all.

Usage:
    python rag-eval.py /path/to/eval.jsonl
    python rag-eval.py /path/to/eval.jsonl --min-recall5 0.85 --min-mrr 0.7
    python rag-eval.py --self-test
        # checks the skill's worked example figures (an example from one project).

Input format (one JSON object per line):
    {"query": "...",
     "retrieved": ["doc-1", "doc-2", ...],   # doc ids in rank order
     "relevant": ["doc-1", ...],             # relevant doc ids
     "answer": "...",
     "cited": ["doc-1", ...]}                # doc ids cited in the answer

    Optional, for the RAG-08 claim-support check:
    {"claims": [{"text": "Revenue was 5.2 billion.", "cited": ["doc-1"]}],
     "passages": {"doc-1": "Revenue in 2024 was 5.2 billion dollars."}}
    A claim may also be a plain string; then it is checked against
    the passages of every doc in "cited". Rows without "claims" are
    skipped by RAG-08, and the run says so instead of claiming the
    check passed.

Metrics (definitions are printed with every run, so two runs of the same
name always mean the same thing, as the skill requires):
- Recall@k: share of relevant docs appearing in the top k retrieved.
- MRR: mean of 1 / rank of the first relevant retrieved doc (0 if none).
- Precision@5: share of the top 5 retrieved docs that are relevant.
  The denominator is 5 even when fewer than 5 docs were retrieved,
  because a short list is itself a retrieval failure.
Rows with no relevant docs listed are skipped from the metric means and
reported separately — a golden set with no expected answer cannot be
scored, and silently scoring it as 0 would be dishonest.

Exit code 0 means no failing check; 1 means at least one check failed
(an ungrounded citation, a numeric claim without a citation, or a metric
below a threshold you set with --min-recall5 / --min-mrr). With --strict,
warnings also fail. Exit code 2 means the input could not be used: no
such file, not UTF-8 text, a file with no record in it (empty,
blank lines only, or []), so nothing was checked, or a threshold
that is not a number between 0 and 1; the run prints one line saying
so. A leading UTF-8 byte-order mark is accepted. Standard library only.

Doc ids are strings or whole numbers; 41 and "41" name one document.
RAG-01 covers both citation levels: the row's cited list and each
claim's own cited list must name retrieved docs. Numbers are compared
as numbers: a decimal comma equals a decimal point (5,2 is 5.2) and
5.20 equals 5.2, while a comma before exactly three digits stays a
thousands separator.

A minimum score is a release gate, and a gate needs evidence: it needs
at least one scored question. A run with zero scored questions and a
threshold set fails the gate instead of passing silently, because no
evidence cannot satisfy a minimum quality bar. The scored count is
printed beside every verdict, so a reader can see how many questions
the verdict rests on.

What this script does NOT do: it does not judge whether an answer is
correct, whether a retrieved passage is truly relevant, or whether a
citation supports the claim it is attached to — unless you give it
the claims and the passage text to check against. With RAG-08 it
checks claim support two ways, and labels each honestly. The
lexical claim-coverage proxy (always available, standard library
only) measures how many of a claim's content words appear in its
cited passage: a low score means the passage does not even mention
what the claim is about, but a high score does NOT prove the
passage supports the claim — shared words are not entailment. The
optional NLI hook (--nli-model) scores each claim against its cited
passage with a natural-language-inference model; when the model is
absent the hook is skipped cleanly and the run says so, instead of
pretending entailment was checked; under --strict that skip fails the
run (exit 1), because the check that was asked for did not run. A model whose config id2label
names no ENTAILMENT label is refused with exit code 2: the script
never guesses which unnamed label means entailment. Pass --judge-report with a
judge-eval.py calibration report and the hook trusts its verdicts
only when the report says the judge is calibrated; without a report,
or when the report says otherwise, NLI failures are warnings that
the verdict is untrusted and only the lexical proxy fails the run.
A report carries no judge model or prompt identity, so recalibrate
whenever either changes — staleness cannot be detected here.
A passing run means only that
the implemented checks passed. Citation accuracy in the skill's
full sense still needs a human to read the answer against the cited
passage, or an NLI model whose verdicts you have spot-checked.
"""

import argparse
import json
import os
import re
import sys
import unicodedata

# A run from an installed skill must leave the skill folder as it was
# installed. Python would write a __pycache__ folder beside the Python
# files this script loads, so bytecode writing is switched off first.
sys.dont_write_bytecode = True

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from unicode_tokens import word_tokens
except ModuleNotFoundError as exc:
    if exc.name != "unicode_tokens":
        raise
    sys.stderr.write(
        "rag-eval: unicode_tokens.py is missing; it must sit beside this script.\n"
    )
    sys.exit(2)

# U+066B is the Arabic decimal separator, U+066C the Arabic thousands
# separator and U+066A the Arabic percent sign: "٥٫٢" is 5.2 and
# "١٬٥٢٠" is 1520, the same numbers as their ASCII spellings.
# A leading-dot decimal (".5", "-.5") is a number too, but not when a letter, digit or dot comes before the dot.
NUMBER_RE = re.compile(r"\d[\d,\u066C]*(?:[.\u066B]\d+)?[%\u066A]?|(?<![\w.,\u066B])[.\u066B]\d+[%\u066A]?")
_ARABIC_NUMBER_MARKS = str.maketrans({"\u066B": ".", "\u066C": ",", "\u066A": "%"})

# Content words for the RAG-08 lexical proxy: a claim's words minus
# these are what the proxy counts. Numbers are content words — a
# claim about a number must find that number in the passage.
# Tokens come from scripts/unicode_tokens.py, shared with
# memory-eval.py: Latin plus the Arabic script range, so an Arabic
# claim yields Arabic content words instead of an empty set.
CLAIM_STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "what", "which",
    "who", "whom", "whose", "when", "where", "how", "does", "do",
    "did", "of", "in", "on", "at", "to", "for", "by", "with", "and",
    "or", "as", "it", "its", "this", "that", "be", "been", "has",
    "have", "had", "from", "than", "then",
    # Prepositions of time and place. "The warehouse closed after the
    # flood" is not about "after", and a passage about a dose "after
    # meals" does not mention it.
    "after", "before", "during", "between", "into", "about",
    # The same kinds of word in Arabic: prepositions (fi, min, ala,
    # ila, an, maa, baada, qabla, bayna, inda, hatta), pronouns and
    # demonstratives (huwa, hiya, hadha, hadhihi, dhalika, tilka),
    # relatives and question words (alladhi, allati, ma, madha, hal),
    # conjunctions (wa, aw, thumma, anna, inna) and kana / kanat.
    "\u0641\u064a", "\u0645\u0646", "\u0639\u0644\u0649", "\u0625\u0644\u0649",
    "\u0627\u0644\u0649", "\u0639\u0646", "\u0645\u0639", "\u0628\u0639\u062f",
    "\u0642\u0628\u0644", "\u0628\u064a\u0646", "\u0639\u0646\u062f", "\u062d\u062a\u0649",
    "\u0647\u0648", "\u0647\u064a", "\u0647\u0630\u0627", "\u0647\u0630\u0647",
    "\u0630\u0644\u0643", "\u062a\u0644\u0643", "\u0627\u0644\u0630\u064a",
    "\u0627\u0644\u062a\u064a", "\u0645\u0627", "\u0645\u0627\u0630\u0627", "\u0647\u0644",
    "\u0648", "\u0623\u0648", "\u0627\u0648", "\u062b\u0645", "\u0623\u0646", "\u0627\u0646",
    "\u0625\u0646", "\u0643\u0627\u0646", "\u0643\u0627\u0646\u062a",
}

CHECKS = {
    "RAG-01": ("FAIL", "citation to a doc never retrieved"),
    "RAG-02": ("FAIL", "numeric claim without any citation"),
    "RAG-03": ("WARN", "retrieval misses (Recall@5 = 0)"),
    "RAG-04": ("FAIL", "metric below threshold, or no questions scored"),
    "RAG-05": ("WARN", "rows with no relevant docs listed"),
    "RAG-06": ("WARN", "rows with nothing retrieved"),
    "RAG-07": ("PASS", "headline metrics"),
    "RAG-08": ("FAIL", "claim not supported by its cited passage"),
}


def claim_content_words(text):
    """The content words of a claim: lowercase alphanumeric tokens
    minus stopwords. Numbers stay in, because a claim about a number
    must find that number in the passage."""
    return {
        t for t in word_tokens(text)
        if t not in CLAIM_STOPWORDS
    }


def claim_coverage(claim_text, passage_text):
    """Lexical claim-coverage proxy: the share of the claim's content
    words that appear in the cited passage. Returns None when the
    claim has no content words (nothing to check), otherwise a
    float between 0 and 1. This is a PROXY, not semantic
    entailment: a passage can share every word with a claim and
    still not support it ("revenue rose" vs "revenue fell" share
    the words and say opposite things), and a paraphrase can
    support a claim while sharing few words. A low score is
    evidence of no support; a high score is not evidence of
    support. Never present this number as an entailment score.
    """
    claim_words = claim_content_words(claim_text)
    if not claim_words:
        return None
    passage_words = claim_content_words(passage_text)
    return len(claim_words & passage_words) / len(claim_words)


class NliLabelError(Exception):
    """The NLI model's config does not name exactly one ENTAILMENT label."""


def entailment_label(id2label):
    """The one id2label value that names ENTAILMENT (any case), or None.

    Unnamed labels (LABEL_0..LABEL_2) are never mapped by position:
    label orders differ between models (GLUE MNLI puts entailment at
    0 and contradiction at 2), so a guess can score a contradiction
    as support.
    """
    if not isinstance(id2label, dict):
        return None
    named = [v for v in id2label.values() if str(v).lower() == "entailment"]
    return str(named[0]) if len(named) == 1 else None


def load_nli(model_name):
    """Build the optional NLI hook for RAG-08.

    Returns a callable nli(premise, hypothesis) -> (entailed, score).
    The hook needs the transformers package and a model that
    classifies premise-hypothesis pairs (an MNLI model): the
    text-classification pipeline is called with text and text_pair,
    and the returned label counts as entailment only when it is the
    model config's id2label entry that names ENTAILMENT. A model whose
    id2label names no such entry (or more than one) raises
    NliLabelError — the caller refuses the run. Any failure to import
    the package, load the model, or run it raises RuntimeError with
    the reason — the caller turns that into a clean SKIP, never a
    crash and never a pretend pass.
    """
    try:
        from transformers import pipeline
    except ImportError as exc:
        raise RuntimeError(
            f"transformers is not installed ({exc}); install it and "
            "pass --nli-model again, or run without it for the "
            "lexical proxy only"
        )
    try:
        classifier = pipeline("text-classification", model=model_name)
    except Exception as exc:
        raise RuntimeError(f"could not load NLI model {model_name!r}: {exc}")
    config = getattr(getattr(classifier, "model", None), "config", None)
    id2label = getattr(config, "id2label", None)
    entail = entailment_label(id2label)
    if entail is None:
        labels = ", ".join(map(str, id2label.values())) if isinstance(id2label, dict) else "none"
        raise NliLabelError(
            f"NLI model {model_name!r} must name exactly one ENTAILMENT label "
            f"in its config id2label (it has: {labels}); use a model whose "
            "config id2label names ENTAILMENT"
        )

    def nli(premise, hypothesis):
        try:
            result = classifier(
                {"text": premise, "text_pair": hypothesis}
            )
        except Exception as exc:
            raise RuntimeError(f"NLI model failed on a claim: {exc}")
        if isinstance(result, list):
            result = result[0]
        label = str(result.get("label", ""))
        score = float(result.get("score", 0.0))
        return label == entail, score

    return nli


def read_jsonl(path):
    """Read a JSONL file. Returns (rows, problems).

    rows: list of (line_no, obj). problems: list of (line_no, message).
    """
    rows = []
    problems = []
    try:
        # utf-8-sig: a leading byte-order mark is not part of row 1.
        with open(path, "r", encoding="utf-8-sig") as f:
            lines = f.readlines()
    except OSError as exc:
        return [], [(0, f"cannot read file: {exc}")]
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
        if obj == []:
            continue  # an empty JSON array holds no record
        if not isinstance(obj, dict):
            problems.append((i, "row is not a JSON object"))
            continue
        if repeated:
            # JSON parsers keep the last value, so a row that cites a
            # doc that was never retrieved and then states "cited"
            # again would be read as the second list only.
            problems.append((i, f"row gives the key {repeated[0]!r} more than once; one row is one answer"))
            continue
        rows.append((i, obj))
    return rows, problems


def validate_row(obj):
    """Check a row has the fields rag-eval needs. Returns a list of problems."""
    problems = []
    for field in ("query", "retrieved", "relevant", "answer", "cited"):
        if field not in obj:
            problems.append(f"row has no '{field}' field")
    for field in ("retrieved", "relevant", "cited"):
        if field in obj and not isinstance(obj[field], list):
            problems.append(f"'{field}' is not a list")
        elif field in obj and not all(_is_doc_id(d) for d in obj[field]):
            problems.append(f"'{field}' must hold doc ids (strings or whole numbers), not objects, lists or null")
    for field in ("query", "answer"):
        if field in obj and not isinstance(obj[field], str):
            problems.append(f"'{field}' is not a string")
    claims = obj.get("claims")
    if isinstance(claims, list):
        for claim in claims:
            if (isinstance(claim, dict) and isinstance(claim.get("cited"), list)
                    and not all(_is_doc_id(d) for d in claim["cited"])):
                problems.append("a claim's 'cited' must hold doc ids (strings or whole numbers), not objects, lists or null")
                break
    return problems


def _is_doc_id(value):
    return isinstance(value, str) or (isinstance(value, int) and not isinstance(value, bool))


def _doc_ids(values):
    """Doc ids as strings, so 41 and "41" name one document. The keys
    of a JSON object are always strings, so the passage for doc 41
    can only sit under "41"."""
    return [str(v) for v in values]


def with_string_doc_ids(obj):
    """A copy of a validated row whose doc ids are all strings."""
    row = dict(obj)
    for field in ("retrieved", "relevant", "cited"):
        row[field] = _doc_ids(obj[field])
    claims = obj.get("claims")
    if isinstance(claims, list):
        row["claims"] = [
            dict(c, cited=_doc_ids(c["cited"]))
            if isinstance(c, dict) and isinstance(c.get("cited"), list) else c
            for c in claims
        ]
    return row


def recall_at_k(retrieved, relevant, k):
    if not relevant:
        return None
    top = set(retrieved[:k])
    return len(set(relevant) & top) / len(set(relevant))


def reciprocal_rank(retrieved, relevant):
    if not relevant:
        return None
    rel = set(relevant)
    for i, doc in enumerate(retrieved, 1):
        if doc in rel:
            return 1.0 / i
    return 0.0


def precision_at_k(retrieved, relevant, k):
    if not relevant:
        return None
    top = retrieved[:k]
    return len(set(relevant) & set(top)) / k


_GROUPING_COMMA_RE = re.compile(r",(?=\d{3}(?!\d))")
# What is left after the grouping commas are gone: one comma followed
# by one, two or more than three digits is a decimal comma (5,2).
_DECIMAL_COMMA_RE = re.compile(r"^(\d+),(\d{1,2}|\d{4,})$")


def normalize_number(token):
    """One spelling per number, so "2020," equals "2020", "20%" equals
    "20", "1,000" equals "1000" and Arabic-Indic digits equal ASCII
    digits. A decimal comma equals a decimal point ("5,2" is "5.2")
    and trailing decimal zeros do not make a new number ("5.20" is
    "5.2", "5.0" is "5"). A comma before exactly three digits stays a
    grouping comma, so "1,520" is 1520 and never 1.52. Whole tokens
    only: "20" never equals "2020"."""
    ascii_digits = "".join(
        str(unicodedata.digit(ch)) if ch.isdigit() and not ch.isascii() else ch
        for ch in token.translate(_ARABIC_NUMBER_MARKS))
    ascii_digits = ascii_digits.rstrip("%").rstrip(",")
    if ascii_digits.startswith("."):
        ascii_digits = "0" + ascii_digits
    number = _GROUPING_COMMA_RE.sub("", ascii_digits)
    decimal_comma = _DECIMAL_COMMA_RE.match(number)
    if decimal_comma:
        number = decimal_comma.group(1) + "." + decimal_comma.group(2)
    if "." in number:
        number = number.rstrip("0").rstrip(".")
    return number


_MINUS_SIGNS = ("-", "\u2212")


def number_is_negative(text, match):
    """True when a minus sign (ASCII hyphen-minus or U+2212) sits
    directly before the number's digits and is not itself joined to a
    letter or digit before it. "-3.1", "(-3.1)" and "\u22123.1" are
    negative; "10-20", "COVID-19" and "2024-05-01" are a range, a
    compound and a date, not negative numbers; a bullet dash followed
    by a space is not directly before the digits. "+" or no sign is
    positive."""
    start = match.start()
    if start == 0 or text[start - 1] not in _MINUS_SIGNS:
        return False
    return start < 2 or not text[start - 2].isalnum()


def signed_number(text, match):
    """normalize_number with the sign kept: "-3.1" and "3.1" differ,
    "+4.5" equals "4.5", and "-0" equals "0"."""
    number = normalize_number(match.group(0))
    if number_is_negative(text, match) and number.strip("0.") != "":
        return "-" + number
    return number


def numbers_missing_from(claim_text, passage_text):
    """Numbers stated in the claim that the passage never states
    (whole-number comparison after normalize_number, sign included:
    a claim of -3.1 is not supported by a passage that says 3.1)."""
    passage_text = passage_text or ""
    claim_text = claim_text or ""
    passage_nums = {signed_number(passage_text, m)
                    for m in NUMBER_RE.finditer(passage_text)}
    missing = []
    for m in NUMBER_RE.finditer(claim_text):
        if signed_number(claim_text, m) not in passage_nums:
            token = m.group(0).rstrip(",")
            missing.append(("-" + token) if number_is_negative(claim_text, m) else token)
    return missing


def numeric_claims(answer, query):
    """Numbers in the answer that do not also appear in the query.

    A number echoed from the question (for example the year the question
    asks about) is not a claim the answer has to source. Any other number
    is a numeric claim, and the skill says numbers must come from the
    retrieved snippets, so it needs a citation.
    """
    query_nums = {normalize_number(m.group(0))
                  for m in NUMBER_RE.finditer(query or "")}
    found = []
    for m in NUMBER_RE.finditer(answer or ""):
        token = m.group(0)
        if normalize_number(token) not in query_nums:
            found.append(token.rstrip(","))
    return found


def diagnose_row(recall5, retrieved, relevant):
    """Name the failing stage for a row with low Recall@5."""
    if not relevant:
        return "golden-set gap (no relevant docs listed)"
    if not retrieved:
        return "retrieval miss (nothing retrieved)"
    if recall5 == 1:
        return "full recall"
    if not set(relevant) & set(retrieved):
        return "retrieval miss (no relevant doc retrieved at all)"
    if recall5 == 0:
        return "ranking error (relevant doc retrieved, but below rank 5)"
    return "partial recall"


def normalize_claim(claim, row_cited):
    """A claim as (text, cited doc ids). A claim may be a plain
    string (checked against every doc the row cites) or an object
    with "text" and an optional "cited" list. Returns None when the
    claim has no usable text."""
    if isinstance(claim, str):
        text, cited = claim, list(row_cited or [])
    elif isinstance(claim, dict) and isinstance(claim.get("text"), str):
        text = claim["text"]
        cited = claim.get("cited")
        cited = list(cited) if isinstance(cited, list) else list(row_cited or [])
    else:
        return None
    if not text.strip():
        return None
    return text, cited


def load_judge_calibration(report_path):
    """Whether a judge-eval.py report vouches for the NLI model.

    Loads scripts/judge-eval.py (sitting beside this file) and asks
    its load_report / judge_is_calibrated. Exits with code 2 and one
    stderr line when the script is missing. Returns False when the
    report cannot be read or the report says the judge is not
    calibrated. A report carries no judge
    model or prompt identity, so staleness — the judge prompt or
    model changing since calibration — cannot be detected here;
    recalibrate with judge-eval.py whenever either changes.
    """
    import importlib.util
    here = os.path.dirname(os.path.abspath(__file__))
    spec = importlib.util.spec_from_file_location(
        "judge_eval", os.path.join(here, "judge-eval.py"))
    missing = False
    if spec is None or spec.loader is None:
        missing = True
    else:
        module = importlib.util.module_from_spec(spec)
        try:
            spec.loader.exec_module(module)
        except FileNotFoundError:
            missing = True
    if missing:
        sys.stderr.write(
            "rag-eval: judge-eval.py is missing; it must sit beside this script.\n"
        )
        sys.exit(2)
    report = module.load_report(report_path)
    if report is None:
        return False
    return module.judge_is_calibrated(report)


def check_claim_support(usable, nli=None, min_coverage=0.2,
                        min_entailment=0.5, judge_calibrated=True):
    """RAG-08: check each claim against its cited passage.

    usable: validated rows as (line_no, obj). nli: an optional
    callable from load_nli, or None for the lexical proxy only.
    min_coverage is the pre-registered floor for the lexical proxy
    (default 0.2: a claim sharing fewer than a fifth of its content
    words with its cited passage does not even mention what it
    claims); min_entailment is the pre-registered floor for the NLI
    entailment score (default 0.5). Both defaults are floors in
    this script, not measured optima — set them per corpus before
    the run and record them beside the result. judge_calibrated
    says whether a judge-eval.py calibration report vouches for
    the NLI model (default True keeps the old behaviour for
    direct callers; pass False when the report says the judge is
    not calibrated, or no report was given — NLI failures then
    become warnings that the verdict is untrusted, and the lexical
    proxy still fails on its own).

    Returns a list of findings, empty when no row carries claims
    (the caller then reports the check as skipped). One finding per
    failing claim, plus one PASS summary when claims were checked
    and all passed. A claim whose cited passages were not supplied
    cannot be checked: it is a WARN, not a pass and not a fail. A
    claim with no extractable content words is the same: a WARN,
    counted as skipped, never as checked and never as passing.
    Every proxy finding says it is a lexical proxy, never
    entailment; every NLI finding names the model only through the
    caller's message, and the proxy still runs alongside it so a
    model failure leaves the proxy result standing.
    """
    findings = []
    n_checked = 0
    n_proxy_failed = 0
    n_nli_failed = 0
    n_nli_untrusted = 0
    n_unchecked = 0
    n_skipped = 0
    method = "lexical claim-coverage proxy" + (
        " plus NLI hook" if nli is not None else ""
    ) + (
        " (judge uncalibrated — NLI verdicts untrusted)"
        if nli is not None and not judge_calibrated else ""
    )
    for line_no, obj in usable:
        claims = obj.get("claims")
        if not claims or not isinstance(claims, list):
            continue
        passages = obj.get("passages")
        if not isinstance(passages, dict):
            passages = {}
        for claim in claims:
            parsed = normalize_claim(claim, obj.get("cited"))
            if parsed is None:
                continue
            text, cited = parsed
            cited_texts = [
                passages[d] for d in cited
                if isinstance(passages.get(d), str)
            ]
            if not cited_texts:
                n_unchecked += 1
                findings.append({
                    "id": "RAG-08",
                    "severity": "WARN",
                    "file": "eval.jsonl",
                    "line": line_no,
                    "message": "claim cannot be checked: no passage text supplied for its cited docs",
                    "evidence": f"claim: {text[:120]}",
                    "remediation": "Add a 'passages' map from doc id to passage text for every cited doc, then re-run.",
                })
                continue
            passage = " ".join(cited_texts)
            coverage = claim_coverage(text, passage)
            if coverage is None:
                # No extractable content words: there is nothing to
                # check, so the claim is skipped and reported — it is
                # never counted as checked and never counted as
                # passing. Counting it would let an unsupported claim
                # pass by having no words to fail on.
                n_skipped += 1
                findings.append({
                    "id": "RAG-08",
                    "severity": "WARN",
                    "file": "eval.jsonl",
                    "line": line_no,
                    "message": "claim skipped: it has no extractable content words, so it cannot be checked and is not counted as passing",
                    "evidence": f"claim: {text[:120]}",
                    "remediation": "Rewrite the claim so it names something checkable, or drop it — a claim the proxy cannot read is not a supported claim.",
                })
                continue
            n_checked += 1
            if coverage < min_coverage:
                n_proxy_failed += 1
                findings.append({
                    "id": "RAG-08",
                    "severity": "FAIL",
                    "file": "eval.jsonl",
                    "line": line_no,
                    "message": f"lexical claim-coverage proxy {coverage:.2f} is below the pre-registered floor {min_coverage:.2f} — the cited passage does not even mention what the claim is about (proxy, not entailment)",
                    "evidence": f"claim: {text[:120]}",
                    "remediation": "Cite a passage that actually contains the claim, or drop the claim. A proxy failure is not proof the claim is false — only that the cited passage does not carry it.",
                })
            missing_numbers = numbers_missing_from(text, passage)
            if missing_numbers and coverage >= min_coverage:
                n_proxy_failed += 1
                findings.append({
                    "id": "RAG-08",
                    "severity": "FAIL",
                    "file": "eval.jsonl",
                    "line": line_no,
                    "message": f"claim states number(s) {missing_numbers[:3]} that do not appear in its cited passage (whole-number match, not a substring)",
                    "evidence": f"claim: {text[:120]}",
                    "remediation": "Quote the number exactly as the cited passage states it, cite the passage that carries it, or drop the claim.",
                })
            if nli is not None:
                try:
                    entailed, score = nli(passage, text)
                except RuntimeError as exc:
                    findings.append({
                        "id": "RAG-08",
                        "severity": "WARN",
                        "file": "eval.jsonl",
                        "line": line_no,
                        "message": f"NLI hook failed on this claim ({exc}); the lexical proxy result above stands",
                        "evidence": f"claim: {text[:120]}",
                        "remediation": "Fix the NLI model setup and re-run; do not treat the proxy result as an entailment verdict.",
                    })
                    continue
                if not entailed or score < min_entailment:
                    if judge_calibrated:
                        n_nli_failed += 1
                        findings.append({
                            "id": "RAG-08",
                            "severity": "FAIL",
                            "file": "eval.jsonl",
                            "line": line_no,
                            "message": f"NLI hook does not entail the claim (entailed={entailed}, score {score:.2f} below the pre-registered floor {min_entailment:.2f})",
                            "evidence": f"claim: {text[:120]}",
                            "remediation": "Cite a passage that supports the claim, or drop the claim. Spot-check NLI verdicts against a human reading before trusting them at scale.",
                        })
                    else:
                        n_nli_untrusted += 1
                        findings.append({
                            "id": "RAG-08",
                            "severity": "WARN",
                            "file": "eval.jsonl",
                            "line": line_no,
                            "message": f"NLI verdicts untrusted — judge not calibrated (NLI hook does not entail the claim: entailed={entailed}, score {score:.2f} below the pre-registered floor {min_entailment:.2f})",
                            "evidence": f"claim: {text[:120]}",
                            "remediation": "Calibrate the judge with judge-eval.py (bundled beside this script) on a 50-item human-labelled split and pass --judge-report with the report, then re-run; until then the lexical proxy result above is the only verdict that stands.",
                        })
    if n_checked == 0 and n_unchecked == 0 and n_skipped == 0:
        return []
    if n_checked > 0 and n_proxy_failed == 0 and n_nli_failed == 0 and n_unchecked == 0 and n_nli_untrusted == 0:
        findings.append({
            "id": "RAG-08",
            "severity": "PASS",
            "file": "eval.jsonl",
            "line": 0,
            "message": f"all {n_checked} checked claims passed by {method}",
            "evidence": f"min_coverage {min_coverage}, min_entailment {min_entailment}",
            "remediation": "No action. A proxy pass is not proof of support — only the NLI hook or a human reading proves that.",
        })
    return findings


def evaluate(rows, nli=None, min_coverage=0.2, min_entailment=0.5,
             judge_calibrated=True):
    """Run the metrics and checks over validated rows.

    Returns (findings, summary, worst_rows).
    summary is always a dict: n_rows and n_scored are always present,
    and the metric values are None when no row could be scored, so a
    caller can always see how many questions a verdict rests on.
    worst_rows is a list of dicts, lowest Recall@5 first.
    nli, min_coverage and min_entailment feed the RAG-08 claim-support
    check (see check_claim_support); rows without claims are skipped
    by that check, and the caller reports the skip. judge_calibrated
    passes through to that check: True trusts the NLI verdicts,
    False downgrades their failures to warnings that the verdict
    is untrusted.
    """
    findings = []
    usable = []  # (line_no, obj) rows with lists present and no validation problems
    skipped = 0
    for line_no, obj in rows:
        problems = validate_row(obj)
        if problems:
            for msg in problems:
                findings.append({
                    "id": "RAG-01",
                    "severity": "FAIL",
                    "file": "eval.jsonl",
                    "line": line_no,
                    "message": f"malformed row: {msg}",
                    "evidence": "",
                    "remediation": "Fix the row so it has query, retrieved, relevant, answer and cited, with lists where the format requires them.",
                })
            skipped += 1
            continue
        usable.append((line_no, with_string_doc_ids(obj)))

    if not usable:
        return findings, {
            "n_rows": 0,
            "n_scored": 0,
            "recall5": None,
            "recall10": None,
            "mrr": None,
            "precision5": None,
            "mean_retrieved": None,
        }, []

    # Per-row metrics and citation checks.
    per_row = []
    for line_no, obj in usable:
        retrieved = obj["retrieved"]
        relevant = obj["relevant"]
        answer = obj["answer"]
        cited = obj["cited"]
        query = obj["query"]
        r5 = recall_at_k(retrieved, relevant, 5)
        r10 = recall_at_k(retrieved, relevant, 10)
        rr = reciprocal_rank(retrieved, relevant)
        p5 = precision_at_k(retrieved, relevant, 5)
        per_row.append({
            "line": line_no, "query": query, "retrieved": retrieved,
            "relevant": relevant, "answer": answer, "cited": cited,
            "recall5": r5, "recall10": r10, "mrr": rr, "precision5": p5,
        })

        # RAG-01: every cited doc must have been retrieved in this row.
        retrieved_set = set(retrieved)
        for doc in cited:
            if doc not in retrieved_set:
                findings.append({
                    "id": "RAG-01",
                    "severity": "FAIL",
                    "file": "eval.jsonl",
                    "line": line_no,
                    "message": f"citation to doc {doc!r}, which was never retrieved for this query",
                    "evidence": f"query: {query[:100]}",
                    "remediation": "Cite only retrieved snippets, and refuse to answer from memory when the snippets do not contain it.",
                })
        # RAG-01 again, one level down: a claim may carry its own
        # cited list, and RAG-08 checks the claim against the passages
        # of those docs. A doc that was never retrieved must not be
        # able to support a claim just because its text was supplied.
        claim_docs = []
        for claim in obj.get("claims") if isinstance(obj.get("claims"), list) else []:
            if isinstance(claim, dict) and isinstance(claim.get("cited"), list):
                claim_docs.extend(claim["cited"])
        for doc in dict.fromkeys(claim_docs):
            if doc not in retrieved_set and doc not in cited:
                findings.append({
                    "id": "RAG-01",
                    "severity": "FAIL",
                    "file": "eval.jsonl",
                    "line": line_no,
                    "message": f"claim cites doc {doc!r}, which was never retrieved for this query",
                    "evidence": f"query: {query[:100]}",
                    "remediation": "A claim may cite only snippets retrieved for its query. Remove the claim, or fix retrieval so the doc is retrieved.",
                })
        # RAG-02: a numeric claim with no citation at all.
        claims = numeric_claims(answer, query)
        if claims and not cited:
            findings.append({
                "id": "RAG-02",
                "severity": "FAIL",
                "file": "eval.jsonl",
                "line": line_no,
                "message": f"numeric claim without any citation: {claims[:3]}",
                "evidence": f"answer: {answer[:160]}",
                "remediation": "Quote numbers exactly as they appear in a retrieved snippet, with a citation to that snippet.",
            })
        else:
            # RAG-02 for one claim: a claim object that holds a number
            # and states "cited": [] cites nothing, whatever the row
            # cites. A claim with no "cited" key still takes the row's
            # citations (see normalize_claim).
            row_claims = obj.get("claims")
            for claim in row_claims if isinstance(row_claims, list) else []:
                if not (isinstance(claim, dict) and isinstance(claim.get("text"), str)
                        and isinstance(claim.get("cited"), list) and not claim["cited"]):
                    continue
                numbers = numeric_claims(claim["text"], query)
                if numbers:
                    findings.append({
                        "id": "RAG-02",
                        "severity": "FAIL",
                        "file": "eval.jsonl",
                        "line": line_no,
                        "message": f"numeric claim without any citation: the claim states an empty cited list: {numbers[:3]}",
                        "evidence": f"claim: {claim['text'][:160]}",
                        "remediation": "Cite the retrieved snippet the number comes from in the claim's cited list, or leave the cited key out so the claim takes the row's citations.",
                    })

    scored = [r for r in per_row if r["recall5"] is not None]
    n_scored = len(scored)
    summary = {
        "n_rows": len(usable),
        "n_scored": n_scored,
        "recall5": sum(r["recall5"] for r in scored) / n_scored if n_scored else None,
        "recall10": sum(r["recall10"] for r in scored) / n_scored if n_scored else None,
        "mrr": sum(r["mrr"] for r in scored) / n_scored if n_scored else None,
        "precision5": sum(r["precision5"] for r in scored) / n_scored if n_scored else None,
        "mean_retrieved": sum(len(r["retrieved"]) for r in per_row) / len(per_row) if per_row else None,
    }

    # RAG-03: retrieval misses, as one summary finding with the worst rows.
    misses = [r for r in per_row if r["recall5"] == 0]
    if misses:
        worst = sorted(misses, key=lambda r: (len(r["retrieved"]), r["line"]))[:5]
        evidence = "; ".join(
            f"line {r['line']}: {diagnose_row(r['recall5'], r['retrieved'], r['relevant'])} — {r['query'][:80]}"
            for r in worst
        )
        findings.append({
            "id": "RAG-03",
            "severity": "WARN",
            "file": "eval.jsonl",
            "line": 0,
            "message": f"{len(misses)} of {len(per_row)} rows had Recall@5 = 0",
            "evidence": evidence,
            "remediation": "Fix the stage that failed: check retrieval first, then ranking — do not tune generation to cover a retrieval miss.",
        })

    # RAG-05: rows with no relevant docs listed (golden-set gap).
    no_relevant = [r for r in per_row if not r["relevant"]]
    if no_relevant:
        findings.append({
            "id": "RAG-05",
            "severity": "WARN",
            "file": "eval.jsonl",
            "line": 0,
            "message": f"{len(no_relevant)} rows list no relevant docs, so they were skipped from the metric means",
            "evidence": f"lines: {[r['line'] for r in no_relevant[:5]]}",
            "remediation": "Give every golden question an expected source, as the skill requires, or remove the row.",
        })

    # RAG-06: rows with nothing retrieved at all.
    no_retrieved = [r for r in per_row if not r["retrieved"]]
    if no_retrieved:
        findings.append({
            "id": "RAG-06",
            "severity": "WARN",
            "file": "eval.jsonl",
            "line": 0,
            "message": f"{len(no_retrieved)} rows retrieved nothing at all",
            "evidence": f"lines: {[r['line'] for r in no_retrieved[:5]]}",
            "remediation": "Check the retrieval path for these queries: index, filters and top-k.",
        })

    # RAG-07: the headline metrics, so the JSON output carries them.
    # Only when something was scored: with zero scored questions there
    # are no metrics to report, and the gate verdict carries the count.
    if summary["n_scored"]:
        findings.append({
            "id": "RAG-07",
            "severity": "PASS",
            "file": "eval.jsonl",
            "line": 0,
            "message": f"Recall@5 {summary['recall5']:.3f}, Recall@10 {summary['recall10']:.3f}, MRR {summary['mrr']:.3f}, Precision@5 {summary['precision5']:.3f} on {summary['n_scored']} scored rows",
            "evidence": f"mean retrieved per query: {summary['mean_retrieved']:.1f}",
            "remediation": "No action. Compare against the previous run on the same golden set before claiming an improvement.",
        })

    # RAG-08: claim support, for rows that carry claims and passage
    # text. Rows without claims are skipped by this check, and the
    # caller reports the skip — a run with no claims says nothing
    # about whether citations support their claims.
    findings += check_claim_support(
        usable, nli=nli, min_coverage=min_coverage,
        min_entailment=min_entailment, judge_calibrated=judge_calibrated,
    )

    # Worst rows: lowest Recall@5 first, so the user sees which stage failed.
    worst_rows = []
    for r in sorted(per_row, key=lambda r: (r["recall5"] if r["recall5"] is not None else 1.0, r["line"]))[:5]:
        worst_rows.append({
            "line": r["line"],
            "query": r["query"],
            "recall5": r["recall5"],
            "retrieved": len(r["retrieved"]),
            "relevant": len(r["relevant"]),
            "diagnosis": diagnose_row(r["recall5"], r["retrieved"], r["relevant"]),
        })

    return findings, summary, worst_rows


def apply_thresholds(findings, summary, min_recall5, min_mrr):
    """Add RAG-04 findings when a metric is below a user-set threshold.

    A threshold is a release gate, and a gate needs evidence: with zero
    scored questions no minimum score can be satisfied, so the gate
    fails instead of passing silently. A diagnostic run with no
    threshold set is unaffected — it reports its numbers honestly
    without claiming a pass it never asked for.
    """
    if min_recall5 is None and min_mrr is None:
        return
    n_scored = summary["n_scored"] if summary is not None else 0
    if n_scored == 0:
        findings.append({
            "id": "RAG-04",
            "severity": "FAIL",
            "file": "eval.jsonl",
            "line": 0,
            "message": "no questions were scored, so no minimum score can be satisfied",
            "evidence": "scored on 0 rows",
            "remediation": "Score at least one question: give the golden set rows with relevant docs listed, then re-run.",
        })
        return
    for name, value, threshold in (
        ("Recall@5", summary["recall5"], min_recall5),
        ("MRR", summary["mrr"], min_mrr),
    ):
        if threshold is not None and value < threshold:
            findings.append({
                "id": "RAG-04",
                "severity": "FAIL",
                "file": "eval.jsonl",
                "line": 0,
                "message": f"{name} {value:.3f} is below the threshold {threshold:.3f}",
                "evidence": f"scored on {summary['n_scored']} rows",
                "remediation": "Do not merge. Fix the failing stage and re-run on the same golden set.",
            })


def _recall_share_check():
    """RAG-S4: Recall@k is the share of a row's relevant docs in the
    top k, not a hit: one of two relevant docs retrieved is 0.5."""
    _, summary, _ = evaluate([(1, {
        "query": "q", "retrieved": ["doc-A", "doc-B"],
        "relevant": ["doc-A", "doc-C"], "answer": "No numbers here.",
        "cited": [],
    })])
    got = summary["recall5"] if summary else None
    return {
        "id": "RAG-S4",
        "severity": "PASS" if got == 0.5 else "FAIL",
        "file": "self-test",
        "line": 0,
        "message": f"Recall@5 with one of two relevant docs retrieved: got {got}, expected 0.5",
        "evidence": "relevant doc-A and doc-C; retrieved doc-A and doc-B",
        "remediation": "No action." if got == 0.5 else "Fix the Recall@5 computation in this script: it must count the share of relevant docs in the top 5, not a hit.",
    }


def self_test():
    """Check the skill's worked example figures (an example from one project).

    The skill states Recall at 5 of 0.911 with the ticker filter and
    0.868 without it, on the 1782 questions that name the company. This
    test builds synthetic rows consistent with those figures — 1623 of
    1782 questions with the relevant doc at rank 1, and 1547 of 1782
    without the filter — and checks that the metric code reproduces
    0.911 and 0.868. It verifies the arithmetic, not that the real
    system scored this: the numbers are the skill's illustrative
    example, and this test only proves the script computes Recall@5
    the way the skill defines it.
    Returns (findings, failed, warned).
    """
    findings = []

    def synthetic_rows(n_hit, n_total):
        rows = []
        for i in range(n_total):
            if i < n_hit:
                rows.append((i + 1, {
                    "query": f"q{i}", "retrieved": ["doc-A", "doc-B"],
                    "relevant": ["doc-A"], "answer": "No numbers here.",
                    "cited": ["doc-A"],
                }))
            else:
                rows.append((i + 1, {
                    "query": f"q{i}", "retrieved": ["doc-B", "doc-C"],
                    "relevant": ["doc-A"], "answer": "No numbers here.",
                    "cited": [],
                }))
        return rows

    cases = (
        ("RAG-S1", "with ticker filter", 1623, 0.911),
        ("RAG-S2", "without ticker filter", 1547, 0.868),
    )
    for check_id, name, n_hit, expected in cases:
        rows = synthetic_rows(n_hit, 1782)
        _, summary, _ = evaluate(rows)
        got = summary["recall5"] if summary else None
        if got is not None and round(got, 3) == expected:
            findings.append({
                "id": check_id,
                "severity": "PASS",
                "file": "self-test",
                "line": 0,
                "message": f"Recall@5 {name} reproduces the skill's figure: {got:.3f} rounds to {expected}",
                "evidence": f"{n_hit}/1782 questions with the relevant doc at rank 1",
                "remediation": "No action.",
            })
        else:
            findings.append({
                "id": check_id,
                "severity": "FAIL",
                "file": "self-test",
                "line": 0,
                "message": f"Recall@5 {name} does not reproduce the skill's figure: got {got}, expected {expected}",
                "evidence": "",
                "remediation": "Fix the Recall@5 computation in this script.",
            })

    findings.append(_recall_share_check())

    # RAG-S3: the improvement is 76 more questions with the filter.
    findings.append({
        "id": "RAG-S3",
        "severity": "PASS",
        "file": "self-test",
        "line": 0,
        "message": "the ticker filter's gain is 1623 - 1547 = 76 questions out of 1782 (0.911 - 0.868 = 0.043)",
        "evidence": "integer counts 1623/1782 = 0.911 and 1547/1782 = 0.868",
        "remediation": "No action. Note the skill gives no significance test for this recall gain — a paired test on the per-row outcomes would be needed before calling it a win.",
    })

    failed = sum(1 for f in findings if f["severity"] == "FAIL")
    warned = sum(1 for f in findings if f["severity"] == "WARN")
    return findings, failed, warned


def print_text(findings, summary, worst_rows, scanned, unreadable):
    order = {"FAIL": 0, "WARN": 1, "PASS": 2, "SKIP": 3}
    for f in sorted(findings, key=lambda x: (order[x["severity"]], x["id"], x["line"])):
        loc = f["file"] if f["line"] == 0 else f"{f['file']}:{f['line']}"
        print(f"{f['severity']}  {f['id']}  {loc}  {f['message']}")
        if f["evidence"]:
            print(f"        {f['evidence'][:200]}")
    if summary is not None:
        if summary["n_scored"]:
            print(
                f"\nRecall@5 {summary['recall5']:.3f}, Recall@10 {summary['recall10']:.3f}, "
                f"MRR {summary['mrr']:.3f}, Precision@5 {summary['precision5']:.3f} "
                f"on {summary['n_scored']} scored rows of {summary['n_rows']}"
            )
        else:
            print(
                f"\nNo questions were scored (0 scored rows of {summary['n_rows']}). "
                "No metric can be reported, and no minimum score can be satisfied."
            )
    if worst_rows:
        print("\nWorst rows by Recall@5 (lowest first):")
        for r in worst_rows:
            r5 = "n/a" if r["recall5"] is None else f"{r['recall5']:.2f}"
            print(f"  line {r['line']}: Recall@5 {r5} — {r['diagnosis']} — {r['query'][:100]}")
    failed = sum(1 for f in findings if f["severity"] == "FAIL")
    warned = sum(1 for f in findings if f["severity"] == "WARN")
    skipped = sum(1 for f in findings if f["severity"] == "SKIP")
    print(f"\nScanned {scanned} files ({unreadable} could not be read).")
    print(f"{failed} failed, {warned} warnings, {skipped} skipped.")
    print("Still needs a human: whether each citation actually supports the claim")
    print("it is attached to, whether the answers are correct, and whether the")
    print("relevant-doc lists in the golden set are complete — see rag-quality/SKILL.md.")
    print("A passing run means only that the implemented checks passed. It is not")
    print("proof the system is grounded or correct.")


def _rate(text):
    """argparse type for a threshold that is a rate. NaN compares
    false with everything, so "--min-recall5 nan" would be a gate that
    can never fail; 85 for 0.85 would be one that can never pass."""
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a number between 0 and 1")
    if not (0.0 <= value <= 1.0):
        raise argparse.ArgumentTypeError(f"{text!r} is not a number between 0 and 1 (write 0.85, not 85)")
    return value


def main(argv=None):
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(encoding="utf-8", errors="backslashreplace")
            except (OSError, ValueError):
                pass
    parser = argparse.ArgumentParser(
        description="Evaluate retrieval metrics and citation mechanics for a RAG run."
    )
    parser.add_argument("path", nargs="?", default=".", help="JSONL evaluation file, or a directory containing one .jsonl file (default: current directory)")
    parser.add_argument("--min-recall5", type=_rate, default=None, help="fail if Recall@5 is below this threshold")
    parser.add_argument("--min-mrr", type=_rate, default=None, help="fail if MRR is below this threshold")
    parser.add_argument("--nli-model", default=None, help="optional NLI model for the RAG-08 claim-support check (e.g. an MNLI model name); when the model cannot be loaded the hook is skipped cleanly and the lexical proxy runs alone; a model whose config id2label names no ENTAILMENT label is refused (exit 2)")
    parser.add_argument("--judge-report", default=None, help="judge-eval.py calibration report (JSON) for the NLI hook: NLI verdicts stand as FAIL/PASS only when the report says the judge is calibrated; without it, or when the report says otherwise, NLI failures are warnings and only the lexical proxy fails the run")
    parser.add_argument("--min-claim-coverage", type=_rate, default=0.2, help="pre-registered floor for the RAG-08 lexical claim-coverage proxy (default 0.2)")
    parser.add_argument("--min-entailment", type=_rate, default=0.5, help="pre-registered floor for the RAG-08 NLI entailment score (default 0.5)")
    parser.add_argument("--strict", action="store_true", help="warnings also fail the run, and so does an NLI hook that was asked for with --nli-model and skipped")
    parser.add_argument("--json", action="store_true", help="print findings as JSON instead of text")
    parser.add_argument("--self-test", action="store_true", help="check the skill's worked example figures (an example from one project)")
    args = parser.parse_args(argv)

    if args.self_test:
        findings, failed, warned = self_test()
        if args.json:
            print(json.dumps({"findings": findings, "failed": failed, "warnings": warned}, indent=2))
        else:
            print_text(findings, None, [], 0, 0)
        return 1 if failed or (args.strict and warned) else 0

    path = os.path.abspath(args.path)
    if os.path.isdir(path):
        candidates = sorted(f for f in os.listdir(path) if f.endswith(".jsonl"))
        if len(candidates) != 1:
            print(f"expected exactly one .jsonl file in {path}, found {len(candidates)}", file=sys.stderr)
            return 2
        eval_path = os.path.join(path, candidates[0])
    else:
        eval_path = path
    if not os.path.exists(eval_path):
        print(f"no such file: {eval_path}", file=sys.stderr)
        return 2

    try:
        rows, read_problems = read_jsonl(eval_path)
    except UnicodeDecodeError:
        print(f"rag-eval: {eval_path} is not UTF-8 text; save it as UTF-8 JSONL and re-run", file=sys.stderr)
        return 2
    if not rows and not read_problems:
        print(f"rag-eval: {eval_path} holds no evaluation record, so nothing was checked", file=sys.stderr)
        return 2
    findings = [
        {
            "id": "RAG-01",
            "severity": "FAIL",
            "file": os.path.basename(eval_path),
            "line": line_no,
            "message": msg,
            "evidence": "",
            "remediation": "Fix the malformed row in the evaluation file.",
        }
        for line_no, msg in read_problems
    ]
    scanned = 1
    unreadable = sum(1 for _, msg in read_problems if msg.startswith("cannot read file"))

    # The optional NLI hook: a model that cannot be loaded is a clean
    # skip, never a crash and never a pretend pass. The lexical proxy
    # still runs, and the run says the hook was skipped.
    report_calibrated = (
        load_judge_calibration(args.judge_report) if args.judge_report else False)
    nli = None
    # True when --nli-model was given and the hook could not run: the
    # check that was asked for did not happen, so --strict fails the run.
    nli_asked_and_skipped = False
    if args.nli_model:
        try:
            nli = load_nli(args.nli_model)
        except NliLabelError as exc:
            print(f"rag-eval: {exc}", file=sys.stderr)
            return 2
        except RuntimeError as exc:
            nli_asked_and_skipped = True
            findings.append({
                "id": "RAG-08",
                "severity": "SKIP",
                "file": os.path.basename(eval_path),
                "line": 0,
                "message": f"NLI hook skipped: {exc}",
                "evidence": "",
                "remediation": "Install the model dependencies and pass --nli-model again, or accept the lexical proxy only — and say which one the run used. Under --strict this skip fails the run.",
            })

    # The judge calibration report: NLI verdicts are trusted only
    # when a judge-eval.py report says the judge is calibrated.
    # Without a report, or when the report says otherwise, NLI
    # failures are warnings and only the proxy fails the run.
    # The report's verdict is used only when the NLI hook loaded —
    # a skipped hook has no verdicts to distrust.
    judge_calibrated = True
    if nli is not None:
        judge_calibrated = report_calibrated
        if not judge_calibrated:
            findings.append({
                "id": "RAG-08",
                "severity": "WARN",
                "file": os.path.basename(eval_path),
                "line": 0,
                "message": "NLI verdicts untrusted — judge not calibrated: no usable judge-eval.py report was given, or the report says the judge is not calibrated",
                "evidence": "",
                "remediation": "Calibrate the judge with judge-eval.py (bundled beside this script) on a 50-item human-labelled split and pass --judge-report with the report, then re-run.",
            })
    elif args.judge_report:
        findings.append({
            "id": "RAG-08",
            "severity": "WARN",
            "file": os.path.basename(eval_path),
            "line": 0,
            "message": ("judge report ignored: the NLI hook was skipped, so the report gates nothing and the lexical proxy runs uncalibrated"
                        if nli_asked_and_skipped else
                        "judge report ignored: no NLI hook runs without --nli-model, so the report gates nothing and the lexical proxy runs uncalibrated"),
            "evidence": "",
            "remediation": ("Make the NLI model loadable (see the skipped line) and run again; until then the lexical proxy is the only verdict and it is uncalibrated. Under --strict this warning fails the run."
                            if nli_asked_and_skipped else
                            "Pass --nli-model together with --judge-report to check claim support semantically; until then the lexical proxy is the only verdict and it is uncalibrated. Under --strict this warning fails the run."),
        })

    more, summary, worst_rows = evaluate(
        rows, nli=nli, min_coverage=args.min_claim_coverage,
        min_entailment=args.min_entailment,
        judge_calibrated=judge_calibrated,
    )
    findings += more
    if not any(f["id"] == "RAG-08" for f in more):
        findings.append({
            "id": "RAG-08",
            "severity": "SKIP",
            "file": os.path.basename(eval_path),
            "line": 0,
            "message": "claim support was not checked: no row carries claims and passage text",
            "evidence": "",
            "remediation": "Add 'claims' and a 'passages' map to the rows to check whether citations support their claims, then re-run. This run says nothing about claim support.",
        })
    apply_thresholds(findings, summary, args.min_recall5, args.min_mrr)

    failed = sum(1 for f in findings if f["severity"] == "FAIL")
    warned = sum(1 for f in findings if f["severity"] == "WARN")
    skipped = sum(1 for f in findings if f["severity"] == "SKIP")

    if args.json:
        print(json.dumps({
            "root": eval_path,
            "scanned_files": scanned,
            "unreadable_files": unreadable,
            "failed": failed,
            "warnings": warned,
            "skipped": skipped,
            "summary": summary,
            "worst_rows": worst_rows,
            "findings": findings,
        }, indent=2))
        return 1 if failed or (args.strict and (warned or nli_asked_and_skipped)) else 0

    print_text(findings, summary, worst_rows, scanned, unreadable)
    return 1 if failed or (args.strict and (warned or nli_asked_and_skipped)) else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as _exc:
        sys.stderr.write(f"internal error: {type(_exc).__name__}: {_exc}\n")
        raise SystemExit(3)
