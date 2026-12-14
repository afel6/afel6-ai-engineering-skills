#!/usr/bin/env python3
"""Run the RAG-baseline half of the memory-vs-rag-research comparison.

This script measures the baseline only. It does NOT implement a memory
model, and it does not pretend to. The point of the baseline is to set the
bar a memory model must beat: if the memory model cannot beat a keyword
retrieval baseline on the same questions, with the same scoring, it has
not earned its place.

Input: a JSONL fact set, one object per line:
    {"question": "...", "answer": "...", "facts": ["...", "..."],
     "split": "train" | "held_out"}

A question may instead list facts from two documents:
    {"question": "...", "answer": "...",
     "documents": [{"doc": "prescriptions", "facts": ["..."]},
                   {"doc": "clinics", "facts": ["...", "..."]}],
     "split": "train" | "held_out"}

"split" is optional and is "train" or "held_out"; any other value
stops the run with its line number, because it would be read as train
and never scored. Items without it are split deterministically: every
5th item (index 4, 9, 14, ...) is held out, the rest are train. A run
with no held-out question scores nothing: it prints one line and exits
with code 1, never a report of "n/a" beside exit code 0. An empty
question or answer, and the same question twice with two different
answers, stop the run the same way. The file is read as UTF-8, with or
without a byte-order mark. Each
single-document question's answer must appear verbatim in one of its
facts. Each multi-document question's answer must appear in NO single
fact, only in the combination of facts from two documents — otherwise a
retriever can pass it without combining anything. A non-numeric answer
the tokeniser drops letters or digits from ("café", "北京"; only ASCII
a-z, 0-9 and Arabic U+0600-U+06FF are kept) stops the run with its line
number, because what is left of it would match outputs that never gave it.

Method: for each held-out question, rank every fact in the file by Jaccard
similarity between the question tokens and the fact tokens (lowercase
alphanumeric words, stopwords dropped), and take the top-k facts. The
baseline's output is those top-k facts joined together. One shared rule
scores the final answer for both systems (see answer_matches): the
expected answer, normalised, appears verbatim in the output — with
numbers matched as numbers with their sign and unit, not substrings,
and negated answers scored as wrong. Top-1 accuracy scores the same rule against the top
fact alone, so a multi-document question fails at top-1 by construction.

The same rule decides which fact carries an answer when the fact set is
loaded (the single- and multi-document placement checks above), so a
question the loader accepts can be scored right by retrieving its fact.

Limits of the negation rule. An answer counts as negated only when a
negation word (not, no, never, neither, nor, cannot, n't, and the Arabic
la, laysa, laysat, lastu, lam, lan, ghayr) stands BEFORE it in the same
clause with at most two words between them and no "but" (Arabic bal) in
between; clauses end at . ! ? ; : a line break and a comma. One form
after the answer also counts, a denial of the answer itself: the
answer, then is / was / are / were, then not or never (or isn't,
wasn't, aren't, weren't), then the, a, an, it, that, this, what, one,
correct, right, true or a possessive, or the end of the clause — "10 mg
is not the dose", "Tripoli isn't the capital" (Arabic: the answer, then
laysa or laysat, then a word with the definite article). It is skipped
when the question itself holds a negation word, so "Mars is not a gas
giant" carries the answer to "Which planet is not a gas giant?". It is
a word-distance heuristic, not a parse of the sentence, so it is wrong
in both directions:
- Negations it does not see, so a wrong answer or a non-carrier fact is
  accepted: any other negation after the answer ("10 mg is no longer
  the dose", "Tripoli has never been the capital", "10 mg is not
  enough"); a negation more than two words before
  it ("not the same as 10 mg", "did not prescribe the drug Cardionex");
  a negation in an earlier clause ("It is not true: the dose is
  10 mg" reads as stating 10 mg); negation without a listed word
  ("hardly", "nobody", "anything but", "it is false that", "isnt"
  with no apostrophe); a negation word glued to another word (Arabic
  wa-laysat written as one word); any other language (French pas,
  German nicht, Turkish degil, Arabic ma and dialect mish).
- Negations it sees that do not negate the answer, so a right answer or
  an honest fact is refused: a negation word that is close before the
  answer but belongs to other words ("no later than 10 mg", "does not
  exceed 10 mg", "no doubt Cardionex"); a fact that says what the
  answer is not, under a question with no negation word ("Cardionex is
  not a blood thinner" as the only fact carrying "Cardionex").
When an honest fact is refused, reword it so the negation word is not
within two words before the answer and no "is not the" follows it.

One scoring rule, three results, for BOTH systems. Every question,
single- or multi-document, is scored on the same three results with
the same definitions: (a) answer correctness — the shared verbatim
rule holds on the output; (b) source coverage — for a multi-document
question, both supporting documents are retrieved (baseline) or cited
(memory model); for a single-document question that names its one
supporting document, that document is retrieved or cited (a flat
facts list names no document, so coverage is not defined for it);
(c) joint success — answer correctness AND source coverage together.
A correct answer missing one source receives the same scores in both
arms: answer correctness 1, source coverage 0, joint success 0. The
baseline's multi-document number used to fold answer and both-docs
into one figure; it no longer does. A joined string that happens to
contain the answer with only one supporting document retrieved earns
answer credit but no coverage and no joint success, because adjoining
strings are not evidence that either document supports the answer.

The report gives the three results separately, each with its own
denominator, for single- and multi-document questions separately —
never one pooled figure. Pooling them would let multi-document
questions that fail at top-1 drag the single-document figure down, so
the reported score would describe neither kind of question. Source
coverage is reported per system: the baseline's coverage comes from
its retrieved documents; a memory model's coverage comes from the
documents it cites with its answer (see score_generated_answer),
reported in the same shape. This runner measures the baseline only —
source_coverage.memory_model is null until a memory-model run fills
it in. A system that answers well without covering both sources has
not demonstrated the advantage it claims, and the separate numbers
show that instead of hiding it. The adoption bar is joint success:
the memory model must beat the baseline's joint success on both
axes, not merely its answer accuracy.

The script scores the frozen set exactly as given. It never selects or
filters questions by baseline performance: a question the baseline fails
stays in the set and counts against it, and no question is admitted
because the baseline passes it.

Usage:
    python3 scripts/memory-eval.py facts.jsonl
    python3 scripts/memory-eval.py facts.jsonl --top-k 3
    python3 scripts/memory-eval.py facts.jsonl --json

There is no --strict flag: this script is a baseline runner, not a
checker. It reports numbers and gives no pass/fail verdict, so a flag
that makes warnings fail would be dishonest. --json prints the same
report as JSON instead of text.

Standard library only. No model calls, no network.
"""

import argparse
import json
import os
import re
import sys

# A run from an installed skill must leave the skill folder as it was
# installed. Python would write a __pycache__ folder beside the Python
# files this script loads, so bytecode writing is switched off first.
sys.dont_write_bytecode = True

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from unicode_tokens import TOKEN_RE, word_tokens
except ModuleNotFoundError as exc:
    if exc.name != "unicode_tokens":
        raise
    sys.stderr.write(
        "memory-eval: unicode_tokens.py is missing; it must sit beside this script.\n"
    )
    sys.exit(2)

STOPWORDS = {
    "a", "an", "the", "is", "are", "was", "were", "what", "which", "who",
    "whom", "whose", "when", "where", "how", "does", "do", "did", "of",
    "in", "on", "at", "to", "for", "by", "with", "and", "or", "as",
}

# Tokens come from scripts/unicode_tokens.py, shared with
# rag-eval.py: Latin plus the Arabic script range, so an Arabic
# answer normalises to its own words instead of the empty string.


def tokenize(text):
    return {
        t for t in word_tokens(text) if t not in STOPWORDS
    }


def normalize(text):
    return " ".join(word_tokens(text))


# Numbers in text: a number next to a digit is part of a longer number,
# and a number followed by a comma and a digit is the head of a
# thousands-separated number — "10" inside "10,000" is not the number
# 10, and "100" is the number 100, not a "10" with a spare digit. A
# comma followed by a space is prose punctuation, not a separator:
# "10, not 20" still contains the number 10. Thousands separators
# ARE understood, on both sides of the comparison: "10,000" parses
# as the number 10000, in the expected answer and in the output, so
# "10,000 mg" earns credit for "10 g" as the skill says it does.
#
# A number carries a sign and a unit. The sign is an explicit + or -
# before the number (a bare number has no sign). The unit is a $ before
# the number, or the word after it — "10 mg", "10%", "$10". Only the
# units in the closed lists below are recognised as units: a word the
# scorer does not know ("patients", "tablets") is prose, not a unit,
# so a number followed by it is a bare number — except when the
# expected answer itself names that word, when it must match
# literally (see _number_matches).
UNIT_FACTORS = {
    # dimension: {unit: value of one unit in the dimension's base unit}
    "mass": {"mg": 0.001, "g": 1.0, "kg": 1000.0},
    "length": {"mm": 0.001, "cm": 0.01, "m": 1.0, "km": 1000.0},
    "volume": {"ml": 0.001, "l": 1.0},
}
UNIT_TO_DIMENSION = {
    unit: dimension
    for dimension, units in UNIT_FACTORS.items()
    for unit in units
}
# Units the scorer recognises but never converts: a value must match
# in the same unit, and $ never converts to anything else.
UNCONVERTIBLE_UNITS = {"%", "$"}
KNOWN_UNITS = set(UNIT_TO_DIMENSION) | UNCONVERTIBLE_UNITS
# A number in output text: optional $ prefix, optional sign, the
# number itself (a leading-dot decimal such as ".5" is 0.5, but only
# when no word character or dot comes before the dot), and the word after it (its candidate unit). The
# number may carry thousands separators — "10,000" is the number
# 10000, not the number 10 followed by ",000". The grouped form
# comes first in the alternation so the lookahead that rejects a
# number followed by a comma and a digit does not cut a grouped
# number short; a comma followed by a space is prose punctuation,
# so "10, not 20" still yields the number 10.
OUTPUT_NUMBER_RE = re.compile(
    r"(?<![\d,])([$])?\s*([+-]?)\s*(\d{1,3}(?:,\d{3})+(?:\.\d+)?|\d+(?:\.\d+)?|(?<![\w.,])\.\d+)(?!\d)(?!,[\d])(?:\s*([a-z%]+))?",
    re.IGNORECASE,
)
# A numeric expected answer: one number with an optional $ prefix,
# an optional sign, and an optional unit after it — "10", "-10",
# "+10", "10 mg", "10.5", "$10", "10%", "10,000 mg". Two numbers, a
# range, or a sentence is not numeric, and the substring rule
# applies to it instead. Thousands separators are stripped before
# matching (see _parse_expected_number), so "10,000" is the number
# 10000 here.
NUMERIC_ANSWER_RE = re.compile(
    r"^\s*([$])?\s*([+-])?\s*(\d+(?:\.\d+)?|\.\d+)\s*([a-z%]+)?\s*$",
    re.IGNORECASE,
)
NEGATION_WORDS = {
    "not", "no", "never", "neither", "nor", "cannot",
    # Arabic: la, laysa (and its feminine and first-person forms),
    # lam, lan, ghayr.
    "\u0644\u0627", "\u0644\u064a\u0633", "\u0644\u064a\u0633\u062a",
    "\u0644\u0633\u062a", "\u0644\u0645", "\u0644\u0646",
    "\u063a\u064a\u0631",
}
# A negation word negates the answer only when it stands before the
# answer, in the same clause, with at most this many words between
# them: "not 10 mg", "did not prescribe Cardionex", "is not exactly
# 10 mg". A negation after the answer, or further before it, belongs
# to another part of the sentence ("Cardionex has no known
# interaction with warfarin").
NEGATION_REACH = 2
# A contrast word between the negation and the answer ends the
# negation: "not Benghazi but Tripoli" states Tripoli. Arabic: bal.
CONTRAST_WORDS = {"but", "\u0628\u0644"}
# A denial straight after the answer: "10 mg is not the dose",
# "Tripoli isn't the capital", "Cardionex was never the drug". The
# answer, then a form of "to be", then not/never (or the n't form),
# then one of the words below or the end of the clause. The last
# word is what separates denying the answer from saying something
# else about it: "Cardionex is not recommended with warfarin" still
# states Cardionex. Arabic: the answer, then laysa or laysat, then a
# word with the definite article (al-) or huwa / hiya.
DENIAL_COPULAS = {"is", "was", "are", "were"}
DENIAL_CONTRACTIONS = {"isn", "wasn", "aren", "weren"}
DENIAL_NEGATIONS = {"not", "never"}
DENIAL_NEXT_WORDS = {
    "the", "a", "an", "it", "that", "this", "what", "one",
    "correct", "right", "true", "our", "their", "its", "his", "her",
    "my", "your",
}
ARABIC_DENIALS = {"\u0644\u064a\u0633", "\u0644\u064a\u0633\u062a"}
ARABIC_DENIAL_NEXT = {"\u0647\u0648", "\u0647\u064a"}
COMPOUND_UNIT_RE = re.compile(r"\s*/\s*([a-z]+)", re.IGNORECASE)
# Numerals and separators written the Arabic or the European way,
# rewritten to the one spelling the number patterns below read.
# U+2212 MINUS SIGN is the sign typesetting and many model outputs
# use: "−10" is the negative number, never a bare 10.
_NUMERAL_TABLE = {0x066B: ".", 0x066C: ",", 0x066A: "%", 0x2019: "'", 0x2212: "-"}
_NUMERAL_TABLE.update({0x0660 + i: str(i) for i in range(10)})
_NUMERAL_TABLE.update({0x06F0 + i: str(i) for i in range(10)})
# A comma between digits that is followed by one or two digits only
# is a decimal comma ("3,5"); a comma followed by exactly three
# digits stays a thousands separator ("10,000").
_DECIMAL_COMMA_RE = re.compile(r"(?<=\d),(?=\d{1,2}(?!\d))")


def normalize_numerals(text):
    """One spelling for numbers: ASCII digits, "." for decimals."""
    return _DECIMAL_COMMA_RE.sub(".", text.translate(_NUMERAL_TABLE))
# Clause boundaries for the negation check: sentence ends, and
# commas — except a comma between two digits, which is a
# thousands separator inside one number, not a boundary. "10,000"
# stays one clause so the number survives the split; "10, not 20"
# still splits, so the negation belongs to the 20, not the 10.
CLAUSE_SPLIT_RE = re.compile(r"[.!?;\n:\u061f\u061b\u06d4]+|(?<!\d)[,\u060c]|[,\u060c](?!\d)")


def _parse_expected_number(text):
    """(value, sign, unit) for a numeric expected answer, or None.

    "10" is (10.0, None, None); "-10" is (10.0, "-", None);
    "+10" is (10.0, "+", None); "10 mg" is (10.0, None, "mg");
    "$10" is (10.0, None, "$"); "10,000 mg" is (10000.0, None,
    "mg"). Thousands separators are stripped before matching: a
    comma between two digits is a group separator, so "10,000"
    parses as the number 10000. A comma followed by a space is
    prose punctuation, not a separator, and is left alone — an
    expected answer of "10, not 20" is not one number. An answer
    written out as words ("ten") is not numeric either. A trailing
    word the scorer does not know ("tablets") is kept as a literal
    unit: it must match exactly, it never converts. A $ prefix is
    the unit; a word after a $ number is ignored.
    """
    text = re.sub(r"(?<=\d),(?=\d)", "", normalize_numerals(text))
    match = NUMERIC_ANSWER_RE.match(text)
    if not match:
        return None
    prefix, sign, digits, word = match.groups()
    unit = prefix or (word.lower() if word else None)
    return {"value": float(digits), "sign": sign or None, "unit": unit}


def _extract_numbers(text):
    """Every number in the text, as (value, sign, unit, start) dicts.

    Sign is "-", "+", or None; unit is the $ prefix, the word after
    the number, or None. A word the scorer does not know is still
    returned as the unit — _number_matches decides whether it counts.
    start is the offset of the number's first digit in the text.
    """
    found = []
    for match in OUTPUT_NUMBER_RE.finditer(text):
        prefix, sign, digits, word = match.groups()
        unit = prefix or (word.lower() if word else None)
        base_unit = None
        end = match.end()
        if word and not prefix:
            # "10 mg/dL" and "40 km/h" carry a compound unit: a
            # concentration is not a mass and a speed is not a length.
            compound = COMPOUND_UNIT_RE.match(text, match.end())
            if compound:
                base_unit = unit
                unit = f"{unit}/{compound.group(1).lower()}"
                end = compound.end()
        found.append(
            {"value": float(digits.replace(",", "")), "sign": sign or None,
             "unit": unit, "base_unit": base_unit, "start": match.start(3),
             # Where the number ends, and where its trailing word ends:
             # the word is the unit only when the caller knows it is.
             "end_digits": match.end(3), "end": end,
             "word_unit": bool(word and not prefix)}
        )
    return found


def _numbers_equal(found, expected):
    """Integers must be exactly equal. Decimals agree when they are
    within 1% of the expected value — close enough to allow rounding
    in how an answer is written, tight enough that a different dose
    does not pass."""
    if float(found).is_integer() and float(expected).is_integer():
        return found == expected
    if expected == 0:
        return found == 0
    return abs(found - expected) <= 0.01 * abs(expected)


def _number_matches(found, expected):
    """True when one output number matches the expected number.

    Sign first: an expected negative matches only a negative number;
    an expected positive or bare number never matches a negative one.
    A bare expected number matches the same value with no sign or an
    explicit +.

    Then the unit. A bare expected number matches only a number
    carrying no recognised unit — an unknown word after the number
    is prose, not a unit, so "10 patients" still matches "10".
    A compound unit ("mg/dL", "km/h", "mg/day") is its own unit: it
    never matches its first part, so "10 mg/dL" is not "10 mg", and
    a bare "10" does not match it either.
    A unit the scorer knows converts only inside its own dimension:
    "10000 mg" matches "10 g", "10 g" does not match "10 mg".
    "%" and "$" never convert and must match exactly. A unit the
    scorer does not know must match word for word. The value is
    compared by _numbers_equal after any conversion (rounded to 9
    decimals first, so float noise from the conversion cannot fail
    an exact integer).
    """
    if expected["sign"] == "-":
        if found["sign"] != "-":
            return False
    elif found["sign"] == "-":
        return False
    expected_unit = expected["unit"]
    found_unit = found["unit"]
    if expected_unit is None:
        if found_unit in KNOWN_UNITS or found.get("base_unit") in KNOWN_UNITS:
            return False
        return _numbers_equal(found["value"], expected["value"])
    if found_unit is None:
        return False
    expected_dim = UNIT_TO_DIMENSION.get(expected_unit)
    found_dim = UNIT_TO_DIMENSION.get(found_unit)
    if expected_dim is not None and found_dim is not None:
        if expected_dim != found_dim:
            return False
        converted = (
            found["value"]
            * UNIT_FACTORS[found_dim][found_unit]
            / UNIT_FACTORS[expected_dim][expected_unit]
        )
        return _numbers_equal(round(converted, 9), expected["value"])
    if expected_unit != found_unit:
        return False
    return _numbers_equal(found["value"], expected["value"])


def _match_spans(text, expected_answer, expected):
    """(start, end) offsets in text (already lower-case) of each
    match: from the first digit of a number matching the expected one
    (sign, unit, and value — see _number_matches) to the end of the
    number and its unit, or from the first to the last word of the
    expected answer where its words appear in order as whole words
    (substring rule)."""
    if expected is not None:
        spans = []
        for n in _extract_numbers(text):
            if not _number_matches(n, expected):
                continue
            # The word after the number belongs to the match only when
            # it is its unit; in "10 is not the dose" it is prose.
            is_unit = n["word_unit"] and (
                n["unit"] == expected["unit"] or n["unit"] in KNOWN_UNITS
                or n["base_unit"] is not None)
            spans.append((n["start"], n["end"] if is_unit else n["end_digits"]))
        return spans
    wanted = word_tokens(expected_answer)
    tokens = list(TOKEN_RE.finditer(text))
    words = [t.group() for t in tokens]
    return [
        (tokens[i].start(), tokens[i + len(wanted) - 1].end())
        for i in range(len(words) - len(wanted) + 1)
        if wanted and words[i:i + len(wanted)] == wanted
    ]


def _denied_after(text, end):
    """True when the words straight after a match deny it as the
    answer: "is not the", "was never a", "isn't the", or the end of
    the clause after the negation ("Tripoli is not."); in Arabic,
    laysa / laysat followed by a definite noun. See DENIAL_NEXT_WORDS
    for why "is not recommended" is not a denial."""
    words = [t.group() for t in TOKEN_RE.finditer(text, end)][:3]
    if not words:
        return False
    if words[0] in ARABIC_DENIALS:
        rest = words[1:]
        return not rest or rest[0].startswith("\u0627\u0644") or rest[0] in ARABIC_DENIAL_NEXT
    if len(words) < 2:
        return False
    if words[0] in DENIAL_COPULAS and words[1] in DENIAL_NEGATIONS:
        rest = words[2:]
    elif words[0] in DENIAL_CONTRACTIONS and words[1] == "t":
        rest = words[2:]
    else:
        return False
    return not rest or rest[0] in DENIAL_NEXT_WORDS


def _has_negation(text):
    """True when the text holds a negation word or an n't form."""
    lowered = (text or "").lower()
    return "n't" in lowered or bool(NEGATION_WORDS & set(TOKEN_RE.findall(lowered)))


def _negated_at(text, start, words, check_contraction):
    """True when a negation governs the match that begins at start:
    a negation word (or a contraction ending in n't) stands before
    it in text, with at most NEGATION_REACH words between the two
    and no contrast word among them."""
    before = [t for t in TOKEN_RE.finditer(text, 0, start)]
    for token in reversed(before[-(NEGATION_REACH + 1):]):
        word = token.group()
        if word in CONTRAST_WORDS:
            return False
        if word in words:
            return True
        if (check_contraction and word == "t"
                and text[max(0, token.start() - 2):token.start()] == "n'"):
            return True
    return False


def _is_negated(output, expected_answer, expected, check_denial=True):
    """True when the match is negated: every place the output states
    the answer has a negation word (see NEGATION_WORDS, or n't)
    before it in the same clause, at most NEGATION_REACH words away,
    with no contrast word (but, bal) in between, or is denied
    straight after it ("10 mg is not the dose", see _denied_after;
    skipped when check_denial is False). "The dose is not
    10 mg", "did not prescribe Cardionex" and "never prescribed" are
    negated. A negation after the answer, or further before it, is
    about something else: "Cardionex has no known interaction with
    warfarin" states Cardionex, and "10 mg and not 20 mg" states
    10 mg. A match in a clean clause passes even when another clause
    negates the same words — "It is not 10. The dose is 10." states
    the answer correctly once. Negation words the expected answer
    itself contains do not count against it: an expected answer of
    "not applicable" must be able to match. When the match spans a
    clause boundary, the whole output is read as one clause.
    Splitting clauses on commas keeps the check short, so "The
    answer is 10, not 20" passes — the negation belongs to the 20,
    not the 10.

    This is a heuristic on word distance, not a scope analysis. The
    module docstring lists what it gets wrong ("Limits of the
    negation rule")."""
    words = NEGATION_WORDS - set(TOKEN_RE.findall(expected_answer.lower()))
    check_contraction = "n't" not in expected_answer.lower()
    hits = []
    for clause in CLAUSE_SPLIT_RE.split(output):
        text = clause.lower()
        hits.extend((text, span) for span in _match_spans(text, expected_answer, expected))
    if not hits:
        text = output.lower()
        hits = [(text, span) for span in _match_spans(text, expected_answer, expected)]
    return bool(hits) and all(
        _negated_at(text, start, words, check_contraction)
        or (check_denial and _denied_after(text, end))
        for text, (start, end) in hits
    )


KEPT_CHARACTERS = "only ASCII a-z, 0-9 and Arabic U+0600-U+06FF are kept"


def _unscorable(answer):
    """True when the tokeniser drops letters or digits of a non-numeric
    expected answer ("北京", "café"): what is left of it would match
    outputs that never gave it, so it cannot be scored. A numeric
    answer ("10%") is matched as a number and stays scorable."""
    if _parse_expected_number(answer) is not None:
        return False
    kept = sum(ch.isalnum() for ch in normalize(answer))
    return kept < sum(ch.isalnum() for ch in answer)


def _unscorable_reason(answer):
    """The message naming an unscorable answer and what to do about it."""
    return (
        f"answer '{answer}' uses characters the scorer drops "
        f"({KEPT_CHARACTERS}); rewrite it or widen scripts/unicode_tokens.py"
    )


def jaccard(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def answer_matches(output, expected_answer, question=None):
    """The shared final-answer rule for BOTH systems in the comparison.

    Three tightenings on the old verbatim rule, applied identically to
    both arms — the memory model is never scored by a looser rule
    than the baseline, and the baseline is never scored by a looser
    rule than the memory model:

    - Numbers match as numbers, not substrings. When the expected
      answer is one number with optional sign and unit ("10",
      "-10", "10 mg", "$10", "10%"), the output must contain a
      number equal to it: integers exactly, decimals within 1%.
      An output of "100" does not match an expected "10", and a
      "10" inside "10,000" is not a match at all. Non-numeric
      answers keep the substring rule: the expected answer,
      normalised, appears verbatim in the output.
    - The sign is part of the number. An expected "-10" matches
      only a negative number; "+10" does not earn credit for "-10",
      and a bare "10" never matches "-10". A bare expected number
      matches the same value with no sign or an explicit "+".
    - The unit is part of the number. The output's number must
      carry the same unit, or an equivalent under a defined
      conversion. The closed conversion list is: mass in mg, g, kg;
      length in mm, cm, m, km; volume in ml, l — each converting
      by the factors in UNIT_FACTORS (1000 within mass and volume;
      10, 100, and 1000 within length). "%" and "$" never convert
      and must match exactly. A unit outside that list must match
      word for word, and a number with no unit matches only a
      number with no recognised unit: "10 g" does not match
      "10 mg", "10 mg" does not match "10 g", and "10" does not
      match "10 mg". A compound unit ("mg/dL", "km/h", "mg/day")
      is its own unit and never matches its first part: "10 mg/dL"
      does not match "10 mg". The scorer does not understand
      numbers written as words ("ten"), does not convert compound
      units, and does not know units outside the list.
    - A negated answer is not a match. When every place the output
      states the match has a negation word (not, no, never, n't, and
      the rest of NEGATION_WORDS) close before it in the same
      clause, the answer is incorrect even though the expected text
      appears: "not 10" does not match "10", and "it is not
      Cardionex" does not match "Cardionex". A negation that stands
      after the match, or more than NEGATION_REACH words before it,
      does not count: "Cardionex has no known interaction with
      warfarin" matches "Cardionex". One negation after the match
      does count: a denial of the answer itself, "10 mg is not the
      dose" or "Tripoli isn't the capital" (see _denied_after). Pass
      the question when you have it: when the question itself holds
      a negation ("Which planet is not a gas giant?"), "Mars is not
      a gas giant" states the answer, so the denial rule is skipped.
      The check is a heuristic — see _is_negated — not a scope
      analysis.

    Answer correctness and source coverage are separate numbers:
    this function says only whether the answer matches, never
    whether the sources were shown.

    An expected answer the tokeniser drops letters or digits from
    (see _unscorable) raises ValueError instead of being scored.
    """
    if _unscorable(expected_answer):
        raise ValueError(f"expected {_unscorable_reason(expected_answer)}")
    output = normalize_numerals(output)
    expected_answer = normalize_numerals(expected_answer)
    expected = _parse_expected_number(expected_answer)
    if expected is not None:
        matched = any(
            _number_matches(n, expected) for n in _extract_numbers(output)
        )
    else:
        # Whole tokens, not characters: "Ali" is not in "quality".
        matched = f" {normalize(expected_answer)} " in f" {normalize(output)} "
    if not matched:
        return False
    return not _is_negated(output, expected_answer, expected,
                           check_denial=not _has_negation(question))


def score_generated_answer(answer, item, docs_cited):
    """The specified scorer for the memory-model half of the comparison.

    answer: the model's generated answer (a string).
    item: the fact-set item, with "answer" and, for a multi-document
    question, "documents" listing the supporting documents.
    docs_cited: the document names the model cited alongside its answer
    (a list, possibly empty).

    Returns {"answer_correct": bool, "source_covered": bool|None,
    "joint_success": bool} — the same three results, with the same
    definitions, as the baseline's per-question scoring in
    run_baseline. answer_correct uses answer_matches — the same
    shared rule the baseline's joined output is scored by: numbers
    as numbers with sign and unit, negated answers as wrong.
    source_covered is True only when every supporting document named
    by the item is among docs_cited (both documents for a
    multi-document question, the one document for a single-document
    question that names one). It is None when the item names no
    document, as with a flat facts list: there is no source to cover,
    so coverage is not defined for that question. joint_success is
    answer_correct AND source_covered, with an undefined coverage
    treated as satisfied — a question with no named source cannot fail
    joint success for missing one. A correct answer with no citations,
    or with only one of two supporting documents cited, scores
    answer_correct 1, source_covered 0, joint_success 0 — identically
    in both arms of the comparison. A verbatim match is not evidence
    that both sources support the answer, because a model can repeat
    a composite answer it memorised without combining anything.

    This runner does not call this function: there is no memory model
    here. Any memory-model run must score its answers with this rule
    and fill source_coverage.memory_model with the same shape as the
    baseline's — n, both_docs_cited, coverage — so the two systems are
    compared on the same axes.
    """
    answer_correct = answer_matches(answer, item["answer"], question=item.get("question"))
    supporting = {d["doc"] for d in item.get("documents") or []}
    if not supporting:
        source_covered = None
    else:
        source_covered = supporting <= set(docs_cited)
    joint_success = answer_correct and (
        source_covered if source_covered is not None else True
    )
    return {
        "answer_correct": answer_correct,
        "source_covered": source_covered,
        "joint_success": joint_success,
    }


def load_factset(path):
    """Read a JSONL fact set. Returns a list of item dicts.

    Each item keeps its file line number so bad lines fail loudly.
    A file that cannot be opened or decoded fails with one line.
    """
    try:
        return _read_factset(path)
    except FileNotFoundError:
        raise SystemExit(f"{path}: file not found") from None
    except UnicodeDecodeError:
        raise SystemExit(f"{path}: cannot read file: not valid UTF-8") from None
    except OSError as exc:
        raise SystemExit(f"{path}: cannot read file: {exc.strerror}") from None


def _item_problem(obj):
    """Why a parsed fact-set line is not a scorable item, or None."""
    if not isinstance(obj, dict):
        return "each line must be a JSON object"
    for field in ("question", "answer"):
        if field not in obj:
            return f"missing field {field!r}"
    for field in ("question", "answer"):
        if not isinstance(obj[field], str):
            return f"{field!r} must be a string"
    if not obj["question"].strip():
        return "'question' is empty"
    if not any(ch.isalnum() for ch in obj["answer"]):
        return "'answer' is empty (it holds no letter or digit), so every output would match it or none would"
    if obj.get("split") not in (None, "train", "held_out"):
        return (f"'split' must be \"train\" or \"held_out\", got {obj['split']!r}; "
                f"any other value would be read as train and never scored")
    if _unscorable(obj["answer"]):
        return _unscorable_reason(obj["answer"])
    if "documents" in obj:
        return _documents_problem(obj["documents"])
    if "facts" not in obj:
        return "missing field 'facts' (or 'documents')"
    return _facts_problem(obj["facts"], "'facts' must be a non-empty list")


def _facts_problem(facts, empty_reason):
    """Why a facts value is not a non-empty list of strings, or None."""
    if not isinstance(facts, list) or not facts:
        return empty_reason
    if not all(isinstance(fact, str) for fact in facts):
        return "each fact must be a string"
    return None


def _documents_problem(docs):
    """Why a documents value is not a non-empty list of named fact
    lists, or None."""
    if not isinstance(docs, list) or not docs:
        return "'documents' must be a non-empty list"
    for d in docs:
        if not isinstance(d, dict) or "doc" not in d or "facts" not in d:
            return "each document needs 'doc' and 'facts'"
        if not isinstance(d["doc"], str):
            return "'doc' must be a string"
        problem = _facts_problem(d["facts"], f"document {d['doc']!r} has no facts")
        if problem:
            return problem
    return None


def _answer_placement_problem(obj):
    """Why the answer sits in the wrong place for the kind of
    question, or None. A multi-document question whose answer one
    fact carries whole is a single-document question: a retriever
    passes it without combining anything. A single-document question
    whose answer no fact carries scores 0 whatever is retrieved.

    Both checks use one carrier rule, and it is the scoring rule: a
    fact carries the answer when answer_matches() would credit that
    fact as an output. So a fact the loader accepts as the carrier
    is a fact the scorer credits, and a fact the scorer would credit
    cannot hide from the multi-document check behind a negation word
    that is about something else."""
    carriers = [f for f in obj["facts"] if answer_matches(f, obj["answer"], question=obj["question"])]
    if is_multi_doc(obj):
        if carriers:
            return (
                f"multi-document question, but one fact alone carries the "
                f"answer {obj['answer']!r}: {carriers[0][:80]!r}; rewrite the "
                f"facts so only the combination gives the answer, or list "
                f"it as a single-document question"
            )
    elif not carriers:
        return (
            f"single-document question, but no fact carries the answer "
            f"{obj['answer']!r}; the answer must appear in one of its facts "
            f"(with its unit, and not negated)"
        )
    return None


def _read_factset(path):
    items = []
    asked = {}  # question, spaces and case folded -> (line, answer)
    # utf-8-sig: a leading byte-order mark is not part of line 1.
    with open(path, "r", encoding="utf-8-sig") as f:
        for line_no, line in enumerate(f, 1):
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError as exc:
                raise SystemExit(f"{path}:{line_no}: invalid JSON: {exc}")
            except RecursionError:
                raise SystemExit(f"{path}:{line_no}: invalid JSON: nested too deeply to read")
            problem = _item_problem(obj)
            if problem:
                raise SystemExit(f"{path}:{line_no}: {problem}")
            key = " ".join(obj["question"].lower().split())
            answer = " ".join(obj["answer"].lower().split())
            if key in asked and asked[key][1] != answer:
                raise SystemExit(
                    f"{path}:{line_no}: same question as line {asked[key][0]} with a "
                    f"different answer; one question has one expected answer")
            asked.setdefault(key, (line_no, answer))
            if "documents" in obj:
                obj["facts"] = [fact for d in obj["documents"] for fact in d["facts"]]
            problem = _answer_placement_problem(obj)
            if problem:
                raise SystemExit(f"{path}:{line_no}: {problem}")
            obj["_line"] = line_no
            items.append(obj)
    if not items:
        raise SystemExit(f"{path}: no items found")
    return items


def is_multi_doc(item):
    """True when the item lists facts from two or more documents."""
    docs = item.get("documents")
    return isinstance(docs, list) and len({d["doc"] for d in docs}) >= 2


def fact_docs(item):
    """Map each fact of the item to the documents carrying it, in the
    order the documents are listed. The same fact text can appear in
    two documents of one item: the mapping keeps BOTH associations —
    deduplicating the fact must never silently drop one of its
    sources, or source coverage could never be satisfied for that
    item. A flat facts list names no document, so its facts map to
    an empty list."""
    mapping = {}
    for d in item.get("documents") or []:
        for fact in d["facts"]:
            docs = mapping.setdefault(fact, [])
            if d["doc"] not in docs:
                docs.append(d["doc"])
    return mapping


def split_items(items, held_out_every=5):
    """Return (train, held_out). Explicit 'split' wins; otherwise every
    Nth item (index N-1, 2N-1, ...) is held out, deterministically."""
    if held_out_every < 1:
        raise ValueError(f"held_out_every must be 1 or more, got {held_out_every}")
    train, held_out = [], []
    for i, item in enumerate(items):
        split = item.get("split")
        if split == "held_out" or (split is None and (i + 1) % held_out_every == 0):
            held_out.append(item)
        else:
            train.append(item)
    return train, held_out


def retrieve(question, corpus, top_k):
    """Rank corpus facts by Jaccard similarity with the question.

    Corpus entries are (fact_text, fact_tokens, doc_names) — doc_names
    is the list of documents carrying that fact, in first-seen order,
    and empty for a flat facts list. Stable order: ties keep the
    earlier fact first, so results are reproducible. Returns the
    top-k entries, not just their text, so the caller can report
    which documents the retrieved facts came from.
    """
    q_tokens = tokenize(question)
    scored = sorted(
        ((jaccard(q_tokens, entry[1]), idx, entry) for idx, entry in enumerate(corpus)),
        key=lambda s: (-s[0], s[1]),
    )
    return [entry for _, _, entry in scored[:top_k]]


def run_baseline(items, top_k=3, held_out_every=5):
    """Score the keyword baseline on the held-out split.

    The baseline's output is its top-k retrieved facts joined together.
    Every question is scored on the same three results as the memory
    model (see score_generated_answer): answer correctness — the shared
    rule on the joined output; source coverage — every supporting
    document named by the item retrieved; joint success —
    both together. A correct answer missing one source scores (1, 0, 0)
    in both arms. Top-1 accuracy scores the same rule against the top
    fact alone. The frozen set is scored exactly as given: the script
    never drops a question the baseline fails, and never admits one
    because the baseline passes it. Returns the three results, each
    with its own denominator, for single- and multi-document questions
    separately, plus per-question results. There is deliberately no
    pooled accuracy: a pooled figure would let multi-document
    questions that fail at top-1 drag the single-document figure down.
    """
    _, held_out = split_items(items, held_out_every)
    # One corpus entry per distinct fact text. A fact carried by two
    # documents keeps BOTH associations: the entry's document list is
    # the union of every document carrying that fact anywhere in the
    # file, in first-seen order, so retrieving the fact credits every
    # document it comes from. The old code kept one document per fact
    # — the last one in fact_docs, the first one in the corpus — and
    # a question whose only link to a document was a shared fact
    # could never satisfy coverage for it.
    corpus = []
    docs_by_fact = {}
    for item in items:
        docs = fact_docs(item)
        for fact in item["facts"]:
            if fact in docs_by_fact:
                for doc in docs.get(fact, []):
                    if doc not in docs_by_fact[fact]:
                        docs_by_fact[fact].append(doc)
            else:
                docs_by_fact[fact] = list(docs.get(fact, []))
                corpus.append((fact, tokenize(fact), docs_by_fact[fact]))
    results = []
    for item in held_out:
        top = retrieve(item["question"], corpus, top_k)
        top1_ok = bool(top) and answer_matches(top[0][0], item["answer"], question=item["question"])
        output = " ".join(text for text, _, _ in top)
        docs = []
        for _, _, doc_list in top:
            for doc in doc_list:
                if doc not in docs:
                    docs.append(doc)
        multi = is_multi_doc(item)
        if multi:
            supporting = sorted({d["doc"] for d in item["documents"]})
            both_retrieved = set(supporting) <= set(docs)
            topk_ok = both_retrieved and answer_matches(output, item["answer"], question=item["question"])
        else:
            supporting = []
            both_retrieved = None
            topk_ok = answer_matches(output, item["answer"], question=item["question"])
        # The one scoring rule, three results, identical in both arms:
        # answer correctness is the shared rule on the joined output;
        # source coverage is every supporting document named by
        # the item retrieved (both documents for a multi-document
        # question, the one document for a single-document question
        # that names one — None when the item names no document, as
        # with a flat facts list); joint success is both together. A
        # correct answer missing one source scores (1, 0, 0) here and
        # in score_generated_answer alike.
        answer_correct = answer_matches(output, item["answer"], question=item["question"])
        named = {d["doc"] for d in item.get("documents") or []}
        if not named:
            source_covered = None
        elif multi:
            source_covered = both_retrieved
        else:
            source_covered = named <= set(docs)
        joint_success = answer_correct and (
            source_covered if source_covered is not None else True
        )
        results.append({
            "question": item["question"],
            "answer": item["answer"],
            "multi_doc": multi,
            "supporting_docs": supporting,
            "both_docs_retrieved": both_retrieved,
            "top1_fact": top[0][0] if top else "",
            "output": output,
            "docs": docs,
            "top1_correct": top1_ok,
            "topk_correct": topk_ok,
            "answer_correct": answer_correct,
            "source_covered": source_covered,
            "joint_success": joint_success,
        })
    n = len(results)
    single = [r for r in results if not r["multi_doc"]]
    multi = [r for r in results if r["multi_doc"]]

    def _accuracy(rows, key):
        return (sum(r[key] for r in rows) / len(rows)) if rows else None

    def _block(rows):
        covered_rows = [r for r in rows if r["source_covered"] is not None]
        return {
            "n": len(rows),
            "top1_correct": sum(r["top1_correct"] for r in rows),
            "top1_accuracy": _accuracy(rows, "top1_correct"),
            "topk_correct": sum(r["topk_correct"] for r in rows),
            "topk_accuracy": _accuracy(rows, "topk_correct"),
            # The one scoring rule, three results: answer correctness,
            # source coverage, joint success — each with its own
            # denominator. Coverage counts only questions that name a
            # supporting document; flat single-document questions name
            # none, so their coverage is missing, not zero.
            "answer_correct": sum(r["answer_correct"] for r in rows),
            "answer_accuracy": _accuracy(rows, "answer_correct"),
            "covered": sum(1 for r in covered_rows if r["source_covered"]),
            "coverage_n": len(covered_rows),
            "coverage": (
                sum(1 for r in covered_rows if r["source_covered"])
                / len(covered_rows)
                if covered_rows
                else None
            ),
            "joint_success": sum(r["joint_success"] for r in rows),
            "joint_accuracy": _accuracy(rows, "joint_success"),
        }

    covered = sum(1 for r in multi if r["both_docs_retrieved"])
    return {
        "total_questions": len(items),
        "held_out": n,
        "corpus_facts": len(corpus),
        "top_k": top_k,
        "single_doc": _block(single),
        "multi_doc": _block(multi),
        "source_coverage": {
            "baseline": {
                "n": len(multi),
                "both_docs_retrieved": covered,
                "coverage": (covered / len(multi)) if multi else None,
            },
            # The memory-model half is specified, not implemented: this
            # runner has no model, so there is nothing to fill in. A
            # memory-model run fills this with the same shape — n,
            # both_docs_cited, coverage — scored with
            # score_generated_answer.
            "memory_model": None,
        },
        "multi_doc_held_out": len(multi),
        "multi_doc_topk_accuracy": _accuracy(multi, "topk_correct"),
        "results": results,
    }


def held_out_every_value(text):
    """argparse type for --held-out-every: a whole number of 1 or more."""
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"must be a whole number, got {text!r}") from None
    if value < 1:
        raise argparse.ArgumentTypeError(f"must be 1 or more, got {value}")
    return value


def top_k_value(text):
    """argparse type for --top-k: a whole number of 1 or more. 0 would
    score every question against nothing, and -1 would drop a fact."""
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"must be a whole number, got {text!r}") from None
    if value < 1:
        raise argparse.ArgumentTypeError(f"must be 1 or more, got {value}")
    return value


def show_misses_value(text):
    """argparse type for --show-misses: a whole number of 0 or more.
    -1 would list every miss but the last one."""
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"must be a whole number, got {text!r}") from None
    if value < 0:
        raise argparse.ArgumentTypeError(f"must be 0 or more, got {value}")
    return value


def main(argv=None):
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(encoding="utf-8", errors="backslashreplace")
            except (OSError, ValueError):
                pass
    parser = argparse.ArgumentParser(
        description="Run the keyword-retrieval baseline for the memory-vs-rag-research comparison."
    )
    parser.add_argument("facts", help="JSONL fact set: {question, answer, facts, split?}")
    parser.add_argument("--top-k", type=top_k_value, default=3, help="how many retrieved facts count for top-k accuracy (default: 3)")
    parser.add_argument("--held-out-every", type=held_out_every_value, default=5, help="without an explicit split, every Nth item is held out (default: 5)")
    parser.add_argument("--show-misses", type=show_misses_value, default=5, help="how many missed questions to list, 0 or more (default: 5)")
    parser.add_argument("--json", action="store_true", help="print the report as JSON instead of text (no --strict: this runner gives no pass/fail verdict)")
    args = parser.parse_args(argv)

    items = load_factset(args.facts)
    if not split_items(items, args.held_out_every)[1]:
        # A baseline measured on no question is not a baseline: fail
        # closed instead of printing "n/a" beside exit code 0.
        raise SystemExit(
            f"{args.facts}: no held-out questions among {len(items)} items, so "
            f"nothing was scored; mark questions with \"split\": \"held_out\", or "
            f"leave split out and give at least {args.held_out_every} items")
    report = run_baseline(items, top_k=args.top_k, held_out_every=args.held_out_every)

    if args.json:
        print(json.dumps(report, indent=2))
        return 0

    print(f"memory-eval baseline — {args.facts}")
    print(f"total questions: {report['total_questions']}")
    print(f"held-out questions: {report['held_out']}")
    print(f"corpus facts: {report['corpus_facts']}")
    single = report["single_doc"]
    multi = report["multi_doc"]
    print(
        f"baseline single-document: answer accuracy "
        f"{_fmt(single['answer_accuracy'])} "
        f"({single['answer_correct']}/{single['n']}), "
        f"source coverage {_fmt(single['coverage'])} "
        f"({single['covered']}/{single['coverage_n']}), "
        f"joint success {_fmt(single['joint_accuracy'])} "
        f"({single['joint_success']}/{single['n']})"
    )
    print(
        f"baseline multi-document: answer accuracy "
        f"{_fmt(multi['answer_accuracy'])} "
        f"({multi['answer_correct']}/{multi['n']}), "
        f"source coverage {_fmt(multi['coverage'])} "
        f"({multi['covered']}/{multi['coverage_n']}), "
        f"joint success {_fmt(multi['joint_accuracy'])} "
        f"({multi['joint_success']}/{multi['n']})"
    )
    misses = [r for r in report["results"] if not r["top1_correct"]]
    if misses:
        print(f"\nmisses (top-1), showing {min(args.show_misses, len(misses))} of {len(misses)}:")
        for r in misses[: args.show_misses]:
            print(f"  Q: {r['question']}")
            print(f"     gold: {r['answer']} | retrieved: {r['top1_fact']}")
    print("\nProtocol for the memory-model comparison (see memory-vs-rag-research):")
    print("  Run the memory-model variant on the same file and the same")
    print("  held-out split. Score every question on the same three")
    print("  results as the baseline, with the same definitions: answer")
    print("  correctness (the shared rule on the answer: numbers match")
    print("  as numbers, a negated answer does not match), source")
    print("  coverage (every supporting document named by the question")
    print("  is cited), and joint success (both together). A correct")
    print("  answer missing one source scores (1, 0, 0) in both arms —")
    print("  see score_generated_answer. The memory model must beat the")
    print("  baseline's joint success above on both axes, and report all")
    print("  three numbers with their denominators, the set size and the")
    print("  commit, side by side. A model that answers well while")
    print("  covering fewer sources has not demonstrated the advantage")
    print("  it claims. The set is frozen and scored as given — a")
    print("  question the baseline fails stays in and counts against")
    print("  it. This baseline is the bar — it is not the result.")
    return 0


def _fmt(value):
    """Format an accuracy or coverage for text output; None means the
    denominator was zero, which is a missing number, not a zero."""
    return f"{value:.3f}" if value is not None else "n/a (no questions)"


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as _exc:
        sys.stderr.write(f"internal error: {type(_exc).__name__}: {_exc}\n")
        raise SystemExit(3)
