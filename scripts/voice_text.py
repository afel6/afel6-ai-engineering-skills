"""Text handling shared by voice-eval.py: per-language normalisation
profiles, and the display checks for right-to-left text (VOI-06 to VOI-08).

Normalisation applies Unicode NFC, then every step that is on, in the fixed
STEPS order, then joins the words with one space. A language uses the steps
of its profile: "en" (English, the default language), "ar" (Arabic), or
"generic" for every other language. The "standard" preset of a profile turns
on all of its steps except, for Arabic, ta_marbuta_to_ha and hamza_carriers,
and for the generic profile the Arabic-script letter folds; that is a house
default, not a measured setting.

The display checks follow the Unicode Bidirectional Algorithm (UAX #9): rules
P2-P3 (paragraph direction), W2, W4 and W7 (digits after letters, one
separator between numbers), N0 and BD16 (bracket pairs), N1 (spaces between
numbers), X6 and X10 (overrides, the run after an embedding) and X8 (a
paragraph end closes every control). WER is word edits over reference words, CER
character edits over reference characters; with several references each
metric uses the closest one. Standard library only.
"""

from __future__ import annotations

import re
import unicodedata
from typing import Any, Callable, Iterator

STEPS = ("nfkc", "strip_format_controls", "strip_diacritics", "strip_tatweel", "unify_alef",
         "alef_maqsura_to_ya", "ta_marbuta_to_ha", "hamza_carriers", "digits_to_western", "casefold",
         "drop_fillers", "expand_contractions", "numbers_to_digits", "split_digits", "strip_punctuation")
# Steps that change Arabic-script code points only, so Arabic words and digits inside speech in another
# language (a name, a code) are folded as in Arabic; they leave Latin text as it is.
ARABIC_SCRIPT = ("strip_diacritics", "strip_tatweel", "unify_alef", "alef_maqsura_to_ya")
PROFILE_STEPS = {
    "en": ("nfkc", "strip_format_controls", *ARABIC_SCRIPT, "digits_to_western", "casefold", "drop_fillers",
           "expand_contractions", "numbers_to_digits", "split_digits", "strip_punctuation"),
    "ar": ("nfkc", "strip_format_controls", "strip_diacritics", "strip_tatweel", "unify_alef",
           "alef_maqsura_to_ya", "ta_marbuta_to_ha", "hamza_carriers", "digits_to_western", "casefold",
           "split_digits", "strip_punctuation"),
    "generic": ("nfkc", "strip_format_controls", *ARABIC_SCRIPT, "digits_to_western", "casefold", "split_digits",
                "strip_punctuation"),
}
# Generic covers languages written in Arabic script (Persian, Urdu), whose letters these folds can merge.
STANDARD_OFF = {"ar": frozenset(("ta_marbuta_to_ha", "hamza_carriers")), "generic": frozenset(ARABIC_SCRIPT)}

ARABIC_MARKS = (0x0600, 0x08FF)  # nonspacing marks in the Arabic blocks count as diacritics
TATWEEL = "\u0640"
ALEF_MAP = str.maketrans({"\u0622": "\u0627", "\u0623": "\u0627", "\u0625": "\u0627", "\u0671": "\u0627"})
MAQSURA_MAP = str.maketrans({"\u0649": "\u064a"})
TA_MARBUTA_MAP = str.maketrans({"\u0629": "\u0647"})
HAMZA_MAP = str.maketrans({"\u0624": "\u0648", "\u0626": "\u064a"})
DIGIT_MAP = str.maketrans({**{0x0660 + d: str(d) for d in range(10)}, **{0x06F0 + d: str(d) for d in range(10)}})

# English: Whisper's filler list and contraction table, applied in this order.
FILLERS = re.compile(r"\b(?:hmm|mm|mhm|mmm|uh|um)\b", re.IGNORECASE)
_APOS = "['\u2019]"
CONTRACTIONS = tuple((re.compile(pattern, re.IGNORECASE), spoken) for pattern, spoken in (
    (rf"\bwon{_APOS}t\b", "will not"), (rf"\bcan{_APOS}t\b", "can not"), (rf"\blet{_APOS}s\b", "let us"),
    (rf"n{_APOS}t\b", " not"), (rf"{_APOS}re\b", " are"), (rf"{_APOS}s\b", " is"), (rf"{_APOS}d\b", " would"),
    (rf"{_APOS}ll\b", " will"), (rf"{_APOS}t\b", " not"), (rf"{_APOS}ve\b", " have"), (rf"{_APOS}m\b", " am")))
SMALL = {w: n for n, w in enumerate(("zero one two three four five six seven eight nine ten eleven twelve "
                                     "thirteen fourteen fifteen sixteen seventeen eighteen nineteen").split())}
TENS = {w: 10 * n for n, w in enumerate("twenty thirty forty fifty sixty seventy eighty ninety".split(), 2)}
SCALES = {"thousand": 10 ** 3, "million": 10 ** 6, "billion": 10 ** 9}
_WORD = "|".join(sorted([*SMALL, *TENS, "hundred", *SCALES], key=len, reverse=True))
# (?ai:...) matches a number word in ASCII letters of either case only: Unicode case matching would also read
# dotless ı, long ſ and dotted İ as i and s, and the word would then not be in the tables above.
NUMBER_RUN = re.compile(rf"\b(?ai:{_WORD})\b(?:(?:[\s-]+(?ai:and))?[\s-]+(?ai:{_WORD})\b)*")
DIGIT_COMMA = re.compile(r"(?<=\d),(?=\d)")
DIGIT_PAIR = re.compile(r"(?<=\d)(?=\d)")


def profile_of(lang: str) -> str:
    """The profile a language key uses."""
    return lang if lang in ("en", "ar") else "generic"


def standard(profile: str) -> dict[str, bool]:
    off = STANDARD_OFF.get(profile, frozenset())
    return {step: step not in off for step in PROFILE_STEPS[profile]}


# ---------------------------------------------------------------- English numbers
def _joins(word: str, last: str | None, current: int, scale: int | None) -> bool:
    """Whether a number word continues the number built so far."""
    if last is None:
        return True
    if word in SMALL:
        value = SMALL[word]
        return value > 0 and (last in ("hundred", "scale") or (last == "tens" and value < 10))
    if word in TENS:
        return last in ("hundred", "scale")
    if word == "hundred":
        return last in ("small", "tens") and 0 < current < 100
    return last in ("small", "tens", "hundred") and (scale is None or SCALES[word] < scale)


def _add(word: str, total: int, current: int, scale: int | None) -> tuple[int, int, int | None, str]:
    if word in SMALL:
        return total, current + SMALL[word], scale, "small"
    if word in TENS:
        return total, current + TENS[word], scale, "tens"
    if word == "hundred":
        return total, (current or 1) * 100, scale, "hundred"
    return total + (current or 1) * SCALES[word], 0, SCALES[word], "scale"


def _spell_to_digits(match: re.Match[str]) -> str:
    words = re.split(r"[\s-]+", match.group(0).lower())
    out: list[str] = []
    total, current, scale, last = 0, 0, None, None
    for i, word in enumerate(words):
        if word == "and":
            following = words[i + 1]
            if last in ("hundred", "scale") and (following in TENS or SMALL.get(following, 0) > 0):
                continue
            out += [str(total + current), "and"]
            total, current, scale, last = 0, 0, None, None
            continue
        if not _joins(word, last, current, scale):
            if word in SCALES and last in ("small", "tens", "hundred"):
                out.append(str(total))  # a scale not below the last one starts a number with the words before it
                total, scale = 0, None
            else:
                out.append(str(total + current))
                total, current, scale, last = 0, 0, None, None
        total, current, scale, last = _add(word, total, current, scale)
    out.append(str(total + current))
    return " ".join(out)


def _expand_contractions(text: str) -> str:
    for pattern, spoken in CONTRACTIONS:
        text = pattern.sub(spoken, text)
    return text


def _strip_marks(text: str) -> str:
    lo, hi = ARABIC_MARKS
    return "".join(c for c in text if not (unicodedata.category(c) == "Mn" and lo <= ord(c) <= hi))


STEP_FUNCS: dict[str, Callable[[str], str]] = {
    "nfkc": lambda t: unicodedata.normalize("NFKC", t),
    "strip_format_controls": lambda t: "".join(c for c in t if unicodedata.category(c) != "Cf"),
    "strip_diacritics": _strip_marks,
    "strip_tatweel": lambda t: t.replace(TATWEEL, ""),
    "unify_alef": lambda t: t.translate(ALEF_MAP),
    "alef_maqsura_to_ya": lambda t: t.translate(MAQSURA_MAP),
    "ta_marbuta_to_ha": lambda t: t.translate(TA_MARBUTA_MAP),
    "hamza_carriers": lambda t: t.translate(HAMZA_MAP),
    "digits_to_western": lambda t: t.translate(DIGIT_MAP),
    "casefold": str.casefold,
    "drop_fillers": lambda t: FILLERS.sub(" ", t),
    "expand_contractions": _expand_contractions,
    "numbers_to_digits": lambda t: NUMBER_RUN.sub(_spell_to_digits, DIGIT_COMMA.sub("", t)),
    "split_digits": lambda t: DIGIT_PAIR.sub(" ", t),
    "strip_punctuation": lambda t: "".join(" " if unicodedata.category(c).startswith("P") else c for c in t),
}


def normalise(text: str, steps: dict[str, bool]) -> str:
    """NFC, then every step that is on, in the fixed STEPS order; words joined by one space."""
    out = unicodedata.normalize("NFC", text)
    for name in STEPS:
        if steps.get(name):
            out = STEP_FUNCS[name](out)
    return " ".join(out.split())


# ---------------------------------------------------------------- WER and CER
def edit_distance(a: Any, b: Any) -> int:
    """Levenshtein distance between two sequences (words or characters)."""
    if len(a) < len(b):
        a, b = b, a
    previous = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        current = [i]
        for j, y in enumerate(b, 1):
            current.append(min(previous[j] + 1, current[j - 1] + 1, previous[j - 1] + (x != y)))
        previous = current
    return previous[-1]


def score_pair(refs: tuple[str, ...], hyp: str) -> dict[str, int]:
    hyp_words = hyp.split()
    words = min(((edit_distance(r.split(), hyp_words), len(r.split())) for r in refs), key=lambda e: e[0])
    chars = min(((edit_distance(r, hyp), len(r)) for r in refs), key=lambda e: e[0])
    return {"word_edits": words[0], "ref_words": words[1], "char_edits": chars[0], "ref_chars": chars[1]}


# ---------------------------------------------------------------- right-to-left display checks
ISOLATE_OPEN = frozenset(("LRI", "RLI", "FSI"))
EMBED_OPEN = frozenset(("LRE", "RLE", "LRO", "RLO"))
BRACKET_STACK = 63  # UAX #9 BD16: the bracket stack holds 63 entries
EVIDENCE_CHARS = 40  # longest excerpt of a display line in a finding, before controls are drawn as <U+XXXX>
LISTED_PROBLEMS = 3  # control problems a VOI-06 failure names; it counts the rest
RLO = "\u202e"  # RIGHT-TO-LEFT OVERRIDE
Found = tuple[str, str, str, str]


def has_rtl(text: str) -> bool:
    """True when the text holds a right-to-left letter (bidi class R or AL)."""
    return any(unicodedata.bidirectional(c) in ("R", "AL") for c in text)


def reads_display(display: str | None, lang: str, direction: str) -> bool:
    """Whether the display checks read a line: one of an Arabic pair, shown right-to-left, holding
    right-to-left text, or holding an RLO override, which draws even Latin letters and digits right to left."""
    return display is not None and (lang == "ar" or direction == "rtl" or has_rtl(display) or RLO in display)


def visible(text: str) -> str:
    """Show format controls as <U+XXXX> so evidence lines reveal them."""
    return "".join(f"<U+{ord(c):04X}>" if unicodedata.category(c) == "Cf" else c for c in text)


def excerpt(text: str, start: int, end: int) -> str:
    """text[start:end] as evidence: past EVIDENCE_CHARS characters its middle is cut to ' ... ', so a finding
    stays short however long the line is."""
    start, end, half = max(start, 0), min(end, len(text)), EVIDENCE_CHARS // 2
    if end - start <= EVIDENCE_CHARS:
        return visible(text[start:end])
    return visible(text[start:start + half]) + " ... " + visible(text[end - half:end])


def _around(text: str, at: int) -> str:
    return excerpt(text, at - EVIDENCE_CHARS // 2, at + EVIDENCE_CHARS // 2)


def _paragraphs(text: str) -> list[tuple[int, str]]:
    """Split at paragraph separators (bidi class B); UAX #9 X8 closes every control there."""
    out, start = [], 0
    for i, ch in enumerate(text):
        if unicodedata.bidirectional(ch) == "B":
            out.append((start, text[start:i]))
            start = i + 1
    out.append((start, text[start:]))
    return out


def _control_problems(para: str, offset: int) -> tuple[list[tuple[int, str]], int | None, int | None]:
    """(index, description) of every unbalanced control, the index of the first embedding or override, and
    the index of the first digit inside an RLO override."""
    problems: list[tuple[int, str]] = []
    stack: list[tuple[str, str, int]] = []  # (kind, control, index)
    isolates = 0  # isolates on the stack, so a PDI need not search it
    embedded_at = rlo_digit_at = None
    for i, ch in enumerate(para):
        cls, pos = unicodedata.bidirectional(ch), offset + i + 1
        if cls in ("EN", "AN") and rlo_digit_at is None and stack and stack[-1][1] == "RLO":
            rlo_digit_at = i
        if cls in ISOLATE_OPEN:
            stack.append(("isolate", cls, i))
            isolates += 1
        elif cls in EMBED_OPEN:
            stack.append(("embedding", cls, i))
            embedded_at = i if embedded_at is None else embedded_at
        elif cls == "PDI":
            if not isolates:
                problems.append((i, f"PDI at character {pos} closes no isolate"))
                continue
            while stack[-1][0] != "isolate":
                _, name, at = stack.pop()
                problems.append((at, f"{name} at character {offset + at + 1} is still open at the PDI at character {pos}"))
            stack.pop()
            isolates -= 1
        elif cls == "PDF":
            if stack and stack[-1][0] == "embedding":
                stack.pop()
            else:
                what = "a PDF cannot close an isolate (use PDI)" if stack else "it closes no embedding"
                problems.append((i, f"PDF at character {pos}: {what}"))
    problems += [(at, f"{name} at character {offset + at + 1} is never closed before the end of its paragraph")
                 for _, name, at in stack]
    return sorted(problems), embedded_at, rlo_digit_at


def _control_findings(para: str, offset: int) -> list[Found]:
    """At most one finding of each kind per paragraph, so a line full of controls gives a short report."""
    problems, embedded_at, rlo_digit_at = _control_problems(para, offset)
    found: list[Found] = []
    if rlo_digit_at is not None:  # X6: every character inside RLO becomes R, so its digits are drawn in reverse
        found.append(("VOI-07", "FAIL", f"digits at character {offset + rlo_digit_at + 1} sit inside an RLO "
                      "override and are drawn in reverse order; use an isolate instead of the override",
                      _around(para, rlo_digit_at)))
    if problems:
        more = len(problems) - LISTED_PROBLEMS
        message = "; ".join(text for _, text in problems[:LISTED_PROBLEMS])
        found.append(("VOI-06", "FAIL", message + (f"; and {more} more control problems in this paragraph"
                                                    if more > 0 else ""), _around(para, problems[0][0])))
    if embedded_at is not None:
        found.append(("VOI-06", "WARN", "embedding or override controls used; isolates (LRI, RLI, FSI "
                      "closed by PDI) are preferred by UAX #9 and the W3C", _around(para, embedded_at)))
    return found


def _outside(para: str) -> list[tuple[int, str]]:
    """(index, bidi class) of characters outside isolates and embeddings. An isolate span is one 'ISO'; an
    embedding or override span is one strong character of its direction, because the text after it starts
    at the span's level when that level is the higher one (UAX #9 X10)."""
    seq, depth = [], 0
    for i, ch in enumerate(para):
        cls = unicodedata.bidirectional(ch)
        if cls in ISOLATE_OPEN or cls in EMBED_OPEN:
            if depth == 0:
                seq.append((i, "ISO" if cls in ISOLATE_OPEN else cls[0]))
            depth += 1
        elif cls in ("PDI", "PDF"):
            depth = max(0, depth - 1)
        elif depth == 0:
            seq.append((i, cls))
    return seq


def _strong(para: str) -> Iterator[str]:
    """Bidi class of each L, R or AL character, skipping text from an isolate initiator to its PDI (UAX #9 P2);
    embedding and override initiators are ignored and the text inside them is read at its own class."""
    isolates = 0
    for ch in para:
        cls = unicodedata.bidirectional(ch)
        if cls in ISOLATE_OPEN:
            isolates += 1
        elif cls == "PDI":
            isolates = max(0, isolates - 1)
        elif not isolates and cls in ("L", "R", "AL"):
            yield cls


def _base(para: str, direction: str) -> str:
    """The paragraph direction. Under auto it is that of the first strong character (UAX #9 P2-P3)."""
    if direction in ("rtl", "ltr"):
        return "R" if direction == "rtl" else "L"
    return next(("L" if cls == "L" else "R" for cls in _strong(para)), "L")


def _closer(ch: str) -> str | None:
    """The closing bracket of an opening one. The standard library has no Bidi_Paired_Bracket property, so
    the pair is found by name (LEFT/RIGHT, OPENING/CLOSING); that covers (), [], {} and their variants."""
    name = unicodedata.name(ch, "")
    for opening, closing in (("LEFT", "RIGHT"), ("OPENING", "CLOSING")):
        if opening in name:
            try:
                return unicodedata.lookup(name.replace(opening, closing))
            except KeyError:
                return None
    return None


def _ltr_brackets(para: str, seq: list[tuple[int, str]]) -> set[int]:
    """Opening brackets of pairs (BD16) that hold a left-to-right letter. N0 gives such a pair the direction
    of a left-to-right line; a pair with none takes the direction of the text before it."""
    pairs, stack = [], []
    for k, (i, cls) in enumerate(seq):
        category = unicodedata.category(para[i]) if cls == "ON" else ""
        closer = _closer(para[i]) if category == "Ps" else None
        if closer:
            if len(stack) == BRACKET_STACK:
                return set()  # BD16: on overflow the paragraph has no bracket pairs
            stack.append((closer, k))
        elif category == "Pe":
            depth = next((d for d in range(len(stack) - 1, -1, -1) if stack[d][0] == para[i]), None)
            if depth is not None:
                pairs.append((stack[depth][1], k))
                del stack[depth:]
    return {seq[a][0] for a, b in pairs if any(cls == "L" for _, cls in seq[a + 1:b])}


def _spillover(para: str, seq: list[tuple[int, str]]) -> list[Found]:
    """Left-to-right line: digits after right-to-left text, before the next L letter or a bracket pair
    that holds one, join that text."""
    found, run_start, last_digit, ltr_brackets = [], None, None, _ltr_brackets(para, seq)

    def emit() -> None:
        found.append(("VOI-07", "FAIL", "a number after right-to-left text in a left-to-right line is "
                      "drawn on that text's left; isolate the right-to-left text or add LRM after it",
                      excerpt(para, run_start, last_digit + 1)))

    for i, cls in seq:
        if cls in ("R", "AL"):
            run_start = i if run_start is None else run_start
            last_digit = None
        elif cls == "L" or cls == "ISO" or i in ltr_brackets:
            if run_start is not None and last_digit is not None:
                emit()
            run_start, last_digit = None, None
        elif cls in ("EN", "AN") and run_start is not None:
            last_digit = i
    if run_start is not None and last_digit is not None:
        emit()
    return found


def _joined(gap: list[str], first: str, second: str, prev: str) -> bool:
    """UAX #9 W4: one common separator keeps two numbers one number; one European separator does so
    only for European digits that W2 left European (no Arabic letter before them)."""
    if len(gap) != 1:
        return False
    return gap[0] == "CS" or (gap[0] == "ES" and first == second == "EN" and prev != "AL")


def _reversed_groups(para: str, seq: list[tuple[int, str]], base: str) -> list[Found]:
    """Digit groups that resolve right-to-left (W2, N1) and are not joined show in reverse order."""
    found: list[Found] = []
    prev = base                      # start of paragraph counts as the paragraph direction (sos)
    groups: list[list[Any]] = []     # [start, end, bidi class, resolves right-to-left]
    gaps: list[list[str]] = []       # gaps[k] holds the classes between groups[k] and groups[k + 1]
    gap: list[str] = []

    def close() -> None:
        pairs = zip(groups, gaps, groups[1:])
        if any(a[3] and b[3] and not _joined(g, a[2], b[2], prev) for a, g, b in pairs):
            found.append(("VOI-07", "FAIL", "digit groups after right-to-left text are shown in reverse "
                          "order; wrap the number in LRI and PDI (or a <bdi dir=\"ltr\">)",
                          excerpt(para, groups[0][0], groups[-1][1] + 1)))

    for i, cls in seq:
        if cls in ("L", "R", "AL", "ISO"):
            if len(groups) > 1:
                close()
            groups, gaps, gap = [], [], []
            prev = prev if cls == "ISO" else cls
        elif cls in ("EN", "AN"):
            if groups and not gap and groups[-1][1] == i - 1:
                groups[-1][1] = i
                continue
            if groups:
                gaps.append(gap)
            groups.append([i, i, cls, cls == "AN" or prev in ("R", "AL")])
            gap = []
        elif groups:
            gap.append(cls)
    if len(groups) > 1:
        close()
    return found


def _direction_finding(para: str, base: str, direction: str) -> list[Found]:
    classes = list(_strong(para))
    ltr = classes.count("L")
    rtl = len(classes) - ltr
    against = rtl if base == "L" else ltr
    if against <= (ltr if base == "L" else rtl):
        return []
    laid = "left-to-right" if base == "L" else "right-to-left"
    why = f"display_dir is {direction}" if direction in ("rtl", "ltr") else "dir=auto takes the first strong character"
    return [("VOI-08", "WARN", f"line is laid out {laid} ({why}) but {against} of its {ltr + rtl} strong "
             "characters run the other way; set the direction from the line's language",
             f"{ltr} left-to-right, {rtl} right-to-left")]


def check_display(text: str, direction: str = "auto") -> list[Found]:
    """VOI-06..VOI-08 findings (id, severity, message, evidence) for one display string."""
    found: list[Found] = []
    for offset, para in _paragraphs(text):
        controls = _control_findings(para, offset)
        found += controls
        if any(cid == "VOI-06" and sev == "FAIL" for cid, sev, _, _ in controls):
            continue
        seq = _outside(para)
        base = _base(para, direction)
        if base == "L":
            found += _spillover(para, seq)
        found += _reversed_groups(para, seq, base)
        found += _direction_finding(para, base, direction)
    return found
