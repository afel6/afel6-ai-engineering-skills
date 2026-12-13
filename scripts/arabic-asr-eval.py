#!/usr/bin/env python3
"""Arabic ASR evaluation checker for the arabic-voice-interfaces skill.

Reads reference/hypothesis pairs (JSON Lines), applies the Arabic
normalisation a JSON config declares, prints WER and CER overall and per
slice tag, and runs these checks (input format and details: the skill's
references/eval-set-and-checker.md):

  ARV-01  A normalisation is declared. Every step off, or a step left out
          that would change some reference or hypothesis, is a warning.
  ARV-02  Every reported figure names its normalisation (missing, empty,
          "none" or "raw" fails). A WER with no CER for its slice warns.
  ARV-03  Every reported figure equals the recomputed rate within the
          tolerance; a slice with no pairs or no reference text fails.
  ARV-04  Every required slice holds at least min_utterances pairs. Pairs
          with no tag for a required dimension are a warning.
  ARV-05  Overall, required and slice_limits slices are within max_wer
          and max_cer.
  ARV-06  Isolates (LRI, RLI, FSI ... PDI) and embeddings (LRE, RLE, LRO,
          RLO ... PDF) in display strings balance in each paragraph.
          Embeddings are a warning.
  ARV-07  Outside isolates, no number in a display string is moved by the
          Unicode Bidirectional Algorithm (UAX #9): digits after
          right-to-left text in a left-to-right line, or digit groups that
          resolve right-to-left and would show in reverse order.
  ARV-08  (warning) A display line's direction is that of most of its
          strong characters.

WER is word edits over reference words; CER is character edits over
reference characters, one space between words. Both are pooled over a
slice. With several references, each metric uses the closest one.

Usage:
    python arabic-asr-eval.py <pairs.jsonl> --config <config.json> [--json] [--strict]
    python arabic-asr-eval.py --self-test

Exit codes: 0 no failing check (--strict fails warnings too); 1 a check
failed; 2 bad usage, a missing, unreadable, non-UTF-8 or malformed file,
a text over --max-chars, or an internal error: one line on stderr, never
a traceback. Standard library only; a UTF-8 byte-order mark is accepted.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import math
import sys
import unicodedata
from pathlib import Path
from typing import Any, Callable, NamedTuple

EXIT_OK, EXIT_FAIL, EXIT_ERROR = 0, 1, 2
TOOL = "arabic-asr-eval"
CHECK_RANGE = "ARV-01..ARV-08"

# House defaults, changeable per run; none of them is a measured value.
DEFAULT_MAX_CHARS = 5000      # longest normalised text scored; edit distance is quadratic in length
DEFAULT_TOLERANCE = 0.005     # absolute gap allowed between a reported and a recomputed rate
DEFAULT_MIN_UTTERANCES = 1    # pairs a required slice needs; 1 means only "present"
FLOAT_SLACK = 1e-9            # float rounding only, far below any rate a report prints

STEPS = ("nfkc", "strip_format_controls", "strip_diacritics", "strip_tatweel", "unify_alef",
         "alef_maqsura_to_ya", "ta_marbuta_to_ha", "hamza_carriers", "digits_to_western",
         "casefold", "strip_punctuation")
ARABIC_MARKS = (0x0600, 0x08FF)  # nonspacing marks in the Arabic blocks count as diacritics
TATWEEL = "\u0640"
ALEF_MAP = str.maketrans({"\u0622": "\u0627", "\u0623": "\u0627", "\u0625": "\u0627", "\u0671": "\u0627"})
MAQSURA_MAP = str.maketrans({"\u0649": "\u064a"})
TA_MARBUTA_MAP = str.maketrans({"\u0629": "\u0647"})
HAMZA_MAP = str.maketrans({"\u0624": "\u0648", "\u0626": "\u064a"})
DIGIT_MAP = str.maketrans({**{0x0660 + d: str(d) for d in range(10)}, **{0x06F0 + d: str(d) for d in range(10)}})
UNIT_FIELDS = {"wer": ("word_edits", "ref_words"), "cer": ("char_edits", "ref_chars")}
NO_NORMALISATION = frozenset(("none", "raw", "no", "off", "unnormalised", "unnormalized"))

CONFIG_KEYS = frozenset(("normalisation", "required_slices", "min_utterances", "limits",
                         "slice_limits", "reported", "tolerance"))
LIMIT_KEYS = ("max_wer", "max_cer")
CLAIM_KEYS = frozenset(("slice", "metric", "value", "normalisation"))
DISPLAY_DIRS = ("rtl", "ltr", "auto")
ISOLATE_OPEN = frozenset(("LRI", "RLI", "FSI"))
EMBED_OPEN = frozenset(("LRE", "RLE", "LRO", "RLO"))


class InputError(Exception):
    """Bad usage or an unusable file: one line, exit 2."""


Pair = NamedTuple("Pair", [("line", int), ("refs", tuple[str, ...]), ("hyp", str), ("slices", dict[str, str]),
                           ("display", "str | None"), ("display_dir", str)])
Config = NamedTuple("Config", [("normalisation", "dict[str, bool] | None"), ("required", dict[str, tuple[str, ...]]),
                               ("min_utterances", int), ("limits", dict[str, float]),
                               ("slice_limits", dict[str, dict[str, float]]),
                               ("reported", tuple[dict[str, Any], ...]), ("tolerance", float)])


EMPTY_CONFIG = Config(None, {}, DEFAULT_MIN_UTTERANCES, {}, {}, (), DEFAULT_TOLERANCE)


# ---------------------------------------------------------------- normalisation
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
    "strip_punctuation": lambda t: "".join(" " if unicodedata.category(c).startswith("P") else c for c in t),
}


def normalise(text: str, steps: dict[str, bool]) -> str:
    """NFC, then every step that is on, in the fixed STEPS order; words joined by one space."""
    out = unicodedata.normalize("NFC", text)
    for name in STEPS:
        if steps.get(name):
            out = STEP_FUNCS[name](out)
    return " ".join(out.split())


# ---------------------------------------------------------------- metrics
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


def summarise(scored: list[tuple[Pair, dict[str, int]]]) -> dict[str, dict[str, Any]]:
    """Pooled totals for "overall" and for every "dimension=value" tag."""
    totals: dict[str, dict[str, int]] = {}
    for pair, score in scored:
        keys = ["overall"] + [f"{dim}={val}" for dim, val in pair.slices.items()]
        for key in keys:
            t = totals.setdefault(key, {"utterances": 0, "ref_words": 0, "word_edits": 0,
                                        "ref_chars": 0, "char_edits": 0})
            t["utterances"] += 1
            for field, value in score.items():
                t[field] += value
    return {key: {**t, "wer": t["word_edits"] / t["ref_words"] if t["ref_words"] else None,
                  "cer": t["char_edits"] / t["ref_chars"] if t["ref_chars"] else None}
            for key, t in totals.items()}


# ---------------------------------------------------------------- bidi display checks
def _paragraphs(text: str) -> list[tuple[int, str]]:
    """Split at paragraph separators (bidi class B); UAX #9 X8 closes every control there."""
    out, start = [], 0
    for i, ch in enumerate(text):
        if unicodedata.bidirectional(ch) == "B":
            out.append((start, text[start:i]))
            start = i + 1
    out.append((start, text[start:]))
    return out


def visible(text: str) -> str:
    """Show format controls as <U+XXXX> so evidence lines reveal them."""
    return "".join(f"<U+{ord(c):04X}>" if unicodedata.category(c) == "Cf" else c for c in text)


def _control_findings(para: str, offset: int) -> list[tuple[str, str, str, str]]:
    found, stack, embedded = [], [], False
    for i, ch in enumerate(para):
        cls, pos = unicodedata.bidirectional(ch), offset + i + 1
        if cls in ISOLATE_OPEN:
            stack.append(("isolate", cls, pos))
        elif cls in EMBED_OPEN:
            stack.append(("embedding", cls, pos))
            embedded = True
        elif cls == "PDI":
            if not any(kind == "isolate" for kind, _, _ in stack):
                found.append(("ARV-06", "FAIL", f"PDI at character {pos} closes no isolate", visible(para)))
                continue
            while stack[-1][0] != "isolate":
                _, name, at = stack.pop()
                found.append(("ARV-06", "FAIL", f"{name} at character {at} is still open at the PDI at "
                              f"character {pos}", visible(para)))
            stack.pop()
        elif cls == "PDF":
            if stack and stack[-1][0] == "embedding":
                stack.pop()
            else:
                what = "a PDF cannot close an isolate (use PDI)" if stack else "it closes no embedding"
                found.append(("ARV-06", "FAIL", f"PDF at character {pos}: {what}", visible(para)))
    found += [("ARV-06", "FAIL", f"{name} at character {at} is never closed before the end of its "
               "paragraph", visible(para)) for _, name, at in stack]
    if embedded:
        found.append(("ARV-06", "WARN", "embedding or override controls used; isolates (LRI, RLI, FSI "
                      "closed by PDI) are preferred by UAX #9 and the W3C", visible(para)))
    return found


def _outside(para: str) -> list[tuple[int, str]]:
    """(index, bidi class) of characters outside isolates and embeddings; each control span is one 'ISO'."""
    seq, depth = [], 0
    for i, ch in enumerate(para):
        cls = unicodedata.bidirectional(ch)
        if cls in ISOLATE_OPEN or cls in EMBED_OPEN:
            if depth == 0:
                seq.append((i, "ISO"))
            depth += 1
        elif cls in ("PDI", "PDF"):
            depth = max(0, depth - 1)
        elif depth == 0:
            seq.append((i, cls))
    return seq


def _base(seq: list[tuple[int, str]], direction: str) -> str:
    if direction in ("rtl", "ltr"):
        return "R" if direction == "rtl" else "L"
    first = next((cls for _, cls in seq if cls in ("L", "R", "AL")), "L")
    return "L" if first == "L" else "R"


def _spillover(para: str, seq: list[tuple[int, str]]) -> list[tuple[str, str, str, str]]:
    """Left-to-right line: digits after right-to-left text, before the next L letter, join that text."""
    found, run_start, last_digit = [], None, None

    def emit() -> None:
        found.append(("ARV-07", "FAIL", "a number after right-to-left text in a left-to-right line is "
                      "drawn on that text's left; isolate the right-to-left text or add LRM after it",
                      visible(para[run_start:last_digit + 1])))

    for i, cls in seq:
        if cls in ("R", "AL"):
            run_start = i if run_start is None else run_start
            last_digit = None
        elif cls == "L" or cls == "ISO" or unicodedata.category(para[i]) == "Ps":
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


def _reversed_groups(para: str, seq: list[tuple[int, str]], base: str) -> list[tuple[str, str, str, str]]:
    """Digit groups that resolve right-to-left (W2, N1) and are not joined show in reverse order."""
    found: list[tuple[str, str, str, str]] = []
    prev = base                      # start of paragraph counts as the paragraph direction (sos)
    groups: list[list[Any]] = []     # [start, end, bidi class, resolves right-to-left]
    gaps: list[list[str]] = []       # gaps[k] holds the classes between groups[k] and groups[k + 1]
    gap: list[str] = []

    def close() -> None:
        pairs = zip(groups, gaps, groups[1:])
        if any(a[3] and b[3] and not _joined(g, a[2], b[2], prev) for a, g, b in pairs):
            found.append(("ARV-07", "FAIL", "digit groups after right-to-left text are shown in reverse "
                          "order; wrap the number in LRI and PDI (or a <bdi dir=\"ltr\">)",
                          visible(para[groups[0][0]:groups[-1][1] + 1])))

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


def _direction_finding(seq: list[tuple[int, str]], base: str, direction: str) -> list[tuple[str, str, str, str]]:
    ltr = sum(1 for _, c in seq if c == "L")
    rtl = sum(1 for _, c in seq if c in ("R", "AL"))
    against = rtl if base == "L" else ltr
    if against <= (ltr if base == "L" else rtl):
        return []
    laid = "left-to-right" if base == "L" else "right-to-left"
    why = f"display_dir is {direction}" if direction in ("rtl", "ltr") else "dir=auto takes the first strong character"
    return [("ARV-08", "WARN", f"line is laid out {laid} ({why}) but {against} of its {ltr + rtl} strong "
             "characters run the other way; set the direction from the line's language",
             f"{ltr} left-to-right, {rtl} right-to-left")]


def check_display(text: str, direction: str = "auto") -> list[tuple[str, str, str, str]]:
    """ARV-06..ARV-08 findings (id, severity, message, evidence) for one display string."""
    found: list[tuple[str, str, str, str]] = []
    for offset, para in _paragraphs(text):
        controls = _control_findings(para, offset)
        found += controls
        if any(sev == "FAIL" for _, sev, _, _ in controls):
            continue
        seq = _outside(para)
        base = _base(seq, direction)
        if base == "L":
            found += _spillover(para, seq)
        found += _reversed_groups(para, seq, base)
        found += _direction_finding(seq, base, direction)
    return found


# ---------------------------------------------------------------- reading input
def _no_duplicates(items: list[tuple[str, Any]]) -> dict[str, Any]:
    keys = [key for key, _ in items]
    if len(set(keys)) != len(keys):
        raise InputError(f"key {next(k for k in keys if keys.count(k) > 1)!r} appears twice in one object")
    return dict(items)


def _no_constant(name: str) -> Any:
    raise InputError(f"{name} is not a number this checker accepts")


def parse_json(text: str, where: str) -> Any:
    try:
        return json.loads(text, object_pairs_hook=_no_duplicates, parse_constant=_no_constant)
    except InputError as exc:
        raise InputError(f"{where}: {exc}") from None
    except RecursionError:
        raise InputError(f"{where}: JSON nested too deeply to read") from None
    except ValueError as exc:  # json.JSONDecodeError, or an integer too long to read
        detail = f"{exc.msg} at column {exc.colno}" if isinstance(exc, json.JSONDecodeError) else str(exc)
        raise InputError(f"{where}: not valid JSON ({detail})") from None


def read_text(path: Path, label: str) -> str:
    if not path.is_file():
        raise InputError(f"{label} not found or not a file: {path.as_posix()}")
    try:
        return path.read_text(encoding="utf-8-sig")
    except UnicodeDecodeError:
        raise InputError(f"{label} is not UTF-8 text: {path.as_posix()}") from None
    except OSError as exc:
        raise InputError(f"cannot read {label} {path.as_posix()}: {exc.strerror or exc}") from None


def _slices(value: Any, where: str) -> dict[str, str]:
    if not isinstance(value, dict):
        raise InputError(f'{where}: "slices" must be an object of dimension: value')
    for dim, val in value.items():
        if not dim or "=" in dim:
            raise InputError(f'{where}: slice dimension {dim!r} must be non-empty and hold no "="')
        if not isinstance(val, str) or not val:
            raise InputError(f"{where}: slice {dim!r} needs a non-empty string value")
    return dict(value)


def parse_pair(obj: Any, line: int) -> Pair:
    where = f"line {line}"
    if not isinstance(obj, dict):
        raise InputError(f"{where}: a pair must be a JSON object")
    for key in ("ref", "hyp"):
        if key not in obj:
            raise InputError(f'{where}: missing "{key}"')
    ref = obj["ref"]
    refs = (ref,) if isinstance(ref, str) else tuple(ref) if isinstance(ref, list) else ()
    if not refs or not all(isinstance(r, str) for r in refs):
        raise InputError(f'{where}: "ref" must be a string or a non-empty list of strings')
    if not isinstance(obj["hyp"], str):
        raise InputError(f'{where}: "hyp" must be a string')
    if "id" in obj and (isinstance(obj["id"], bool) or not isinstance(obj["id"], (str, int))):
        raise InputError(f'{where}: "id" must be a string or a whole number')
    if "display" in obj and not isinstance(obj["display"], str):
        raise InputError(f'{where}: "display" must be a string')
    direction = obj.get("display_dir", "auto")
    if direction not in DISPLAY_DIRS:
        raise InputError(f'{where}: "display_dir" must be one of {", ".join(DISPLAY_DIRS)}')
    return Pair(line, refs, obj["hyp"], _slices(obj.get("slices", {}), where), obj.get("display"), direction)


def read_pairs(path: Path) -> list[Pair]:
    text = read_text(path, "pairs file")
    pairs = [parse_pair(parse_json(raw, f"line {n}"), n)
             for n, raw in enumerate(text.split("\n"), 1) if raw.strip()]
    if not pairs:
        raise InputError(f"no pair in {path.as_posix()}: the file is empty or holds only blank lines")
    return pairs


# ---------------------------------------------------------------- reading the config
def _number(value: Any, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise InputError(f"{where} must be a number")
    try:
        number = float(value)
    except OverflowError:
        raise InputError(f"{where} is too large to compare") from None
    if not math.isfinite(number) or number < 0:
        raise InputError(f"{where} must be a finite number of at least 0")
    return number


def _limits(value: Any, where: str) -> dict[str, float]:
    if not isinstance(value, dict):
        raise InputError(f"{where} must be an object")
    unknown = sorted(set(value) - set(LIMIT_KEYS))
    if unknown:
        raise InputError(f"{where}: unknown key {unknown[0]!r} (use max_wer, max_cer)")
    return {key: _number(val, f"{where}.{key}") for key, val in value.items()}


def _slice_key(key: Any, where: str) -> str:
    if key == "overall":
        return key
    dim, sep, val = key.partition("=") if isinstance(key, str) else ("", "", "")
    if not (dim and sep and val):
        raise InputError(f'{where}: slice {key!r} must be "overall" or "dimension=value"')
    return key


def _normalisation(value: Any, where: str) -> dict[str, bool]:
    if not isinstance(value, dict):
        raise InputError(f'{where}: "normalisation" must be an object of step: true or false')
    for step, on in value.items():
        if step not in STEPS:
            raise InputError(f"{where}: unknown normalisation step {step!r}")
        if not isinstance(on, bool):
            raise InputError(f"{where}: normalisation step {step!r} must be true or false")
    return dict(value)


def _required(value: Any, where: str) -> dict[str, tuple[str, ...]]:
    if not isinstance(value, dict):
        raise InputError(f'{where}: "required_slices" must be an object of dimension: [values]')
    for dim, vals in value.items():
        if not dim or "=" in dim:
            raise InputError(f'{where}: required dimension {dim!r} must be non-empty and hold no "="')
        if not isinstance(vals, list) or not vals or not all(isinstance(v, str) and v for v in vals):
            raise InputError(f"{where}: required_slices[{dim!r}] must be a non-empty list of non-empty strings")
    return {dim: tuple(vals) for dim, vals in value.items()}


def _claim(claim: Any, index: int, where: str) -> dict[str, Any]:
    w = f"{where}: reported[{index}]"
    if not isinstance(claim, dict):
        raise InputError(f"{w} must be an object")
    unknown = sorted(set(claim) - CLAIM_KEYS)
    missing = [key for key in ("slice", "metric", "value") if key not in claim]
    if unknown or missing:
        raise InputError(f"{w}: " + (f"unknown key {unknown[0]!r}" if unknown else f'missing "{missing[0]}"'))
    if claim["metric"] not in ("wer", "cer"):
        raise InputError(f'{w}: "metric" must be "wer" or "cer"')
    norm = claim.get("normalisation")
    if norm is not None and not isinstance(norm, str):
        raise InputError(f'{w}: "normalisation" must be a string')
    return {"index": index, "slice": _slice_key(claim["slice"], w), "metric": claim["metric"],
            "value": _number(claim["value"], f"{w}.value"), "normalisation": norm}


def parse_config(data: Any, where: str) -> Config:
    if not isinstance(data, dict):
        raise InputError(f"{where}: the config must be a JSON object")
    unknown = sorted(set(data) - CONFIG_KEYS)
    if unknown:
        raise InputError(f"{where}: unknown key {unknown[0]!r}; a misspelt key is a check that never runs")
    least = data.get("min_utterances", DEFAULT_MIN_UTTERANCES)
    if isinstance(least, bool) or not isinstance(least, int) or least < 1:
        raise InputError(f"{where}: min_utterances must be a whole number of at least 1")
    per_slice = data.get("slice_limits", {})
    reported = data.get("reported", [])
    if not isinstance(per_slice, dict) or not isinstance(reported, list):
        raise InputError(f"{where}: slice_limits must be an object and reported a list")
    return Config(
        normalisation=_normalisation(data["normalisation"], where) if "normalisation" in data else None,
        required=_required(data.get("required_slices", {}), where),
        min_utterances=least,
        limits=_limits(data.get("limits", {}), f"{where}: limits"),
        slice_limits={_slice_key(k, where): _limits(v, f"{where}: slice_limits[{k!r}]") for k, v in per_slice.items()},
        reported=tuple(_claim(c, n, where) for n, c in enumerate(reported, 1)),
        tolerance=_number(data.get("tolerance", DEFAULT_TOLERANCE), f"{where}: tolerance"),
    )


# ---------------------------------------------------------------- checks
REMEDIATION = {
    "ARV-01": 'Declare every step under "normalisation" as true or false and quote scores only with that config.',
    "ARV-02": "State the normalisation beside every reported figure, and report CER beside WER.",
    "ARV-03": "Report the rate recomputed here, as a fraction (write 0.214, not 21.4), or fix the pairs it came from.",
    "ARV-04": "Record or tag more utterances for the slice before comparing systems on it.",
    "ARV-05": "Fix the slice (model, routing, data), or change the limit on purpose and record why.",
    "ARV-06": "Close every LRI, RLI or FSI with PDI and every embedding with PDF in the same paragraph.",
    "ARV-07": "Wrap the number or the opposite-direction text in an isolate (LRI or FSI ... PDI, or <bdi>).",
    "ARV-08": "Set the line direction from the transcript's language instead of from its first letter.",
}


def finding(cid: str, severity: str, file: str, line: int, message: str, evidence: str = "") -> dict[str, Any]:
    return {"id": cid, "severity": severity, "file": file, "line": line, "message": message,
            "evidence": evidence, "remediation": REMEDIATION[cid]}


def check_normalisation(cfg: Config, pairs: list[Pair], label: str) -> list[dict[str, Any]]:
    if cfg.normalisation is None:
        return [finding("ARV-01", "FAIL", label, 0, "no normalisation declared: the scores are raw and cannot "
                        "be compared with any other run", 'no "normalisation" object in the config')]
    out = []
    if not any(cfg.normalisation.values()):
        out.append(finding("ARV-01", "WARN", label, 0, "every step is off: raw scores, comparable only with raw runs"))
    for step in (s for s in STEPS if s not in cfg.normalisation):
        changed = sum(1 for p in pairs if any(
            STEP_FUNCS[step](t) != t for t in (unicodedata.normalize("NFC", x) for x in (*p.refs, p.hyp))))
        if changed:
            out.append(finding("ARV-01", "WARN", label, 0, f"step {step} is not declared, so it is off, and it "
                               f"would change {changed} of {len(pairs)} pairs"))
    return out


def _recompute(claim: dict[str, Any], name: str, summary: dict[str, Any], tol: float, label: str) -> list[dict[str, Any]]:
    stats = summary.get(claim["slice"])
    if stats is None:
        return [finding("ARV-03", "FAIL", label, 0, f"{name}: no pair carries that slice to recompute it on")]
    rate = stats[claim["metric"]]
    if rate is None:
        return [finding("ARV-03", "FAIL", label, 0, f"{name}: the slice has no reference text to recompute it on")]
    if abs(claim["value"] - rate) <= tol + FLOAT_SLACK:
        return []
    hint = ("; rates are fractions, and this value looks like a percentage"
            if claim["value"] > 1 and abs(claim["value"] / 100 - rate) <= tol + FLOAT_SLACK else "")
    return [finding("ARV-03", "FAIL", label, 0, f"{name}: reported {claim['value']:g}, recomputed {rate:.4f} "
                    f"(tolerance {tol:g}){hint}")]


def check_reported(cfg: Config, summary: dict[str, Any], label: str) -> list[dict[str, Any]]:
    out = []
    for claim in cfg.reported:
        name = f"reported[{claim['index']}] {claim['metric'].upper()} for {claim['slice']}"
        norm = (claim["normalisation"] or "").strip()
        if not norm or norm.lower() in NO_NORMALISATION:
            out.append(finding("ARV-02", "FAIL", label, 0, f"{name} names no normalisation", repr(claim["normalisation"])))
        out += _recompute(claim, name, summary, cfg.tolerance, label)
    wer = {c["slice"] for c in cfg.reported if c["metric"] == "wer"}
    cer = {c["slice"] for c in cfg.reported if c["metric"] == "cer"}
    out += [finding("ARV-02", "WARN", label, 0, f"WER reported for {s} with no CER for the same slice")
            for s in sorted(wer - cer)]
    return out


def check_required(cfg: Config, pairs: list[Pair], summary: dict[str, Any], label: str,
                   pairs_label: str) -> list[dict[str, Any]]:
    out = []
    for dim, values in cfg.required.items():
        for val in values:
            have = summary.get(f"{dim}={val}", {}).get("utterances", 0)
            if have < cfg.min_utterances:
                out.append(finding("ARV-04", "FAIL", label, 0, f"required slice {dim}={val}: {have} pairs, "
                                   f"{cfg.min_utterances} needed"))
        untagged = [p.line for p in pairs if dim not in p.slices]
        if untagged:
            out.append(finding("ARV-04", "WARN", pairs_label, untagged[0], f"{len(untagged)} pair(s) carry no "
                               f"{dim} tag and count in no {dim} slice"))
    return out


def check_limits(cfg: Config, summary: dict[str, Any], label: str) -> list[dict[str, Any]]:
    required = [f"{d}={v}" for d, vals in cfg.required.items() for v in vals]
    out = []
    for key in dict.fromkeys(["overall", *required, *cfg.slice_limits]):
        limits = {**cfg.limits, **cfg.slice_limits.get(key, {})}
        stats = summary.get(key)
        if not limits or (stats is None and key in required):
            continue
        if stats is None:
            out.append(finding("ARV-05", "FAIL", label, 0, f"{key} has a limit but no pair carries it"))
            continue
        for limit_key, limit in limits.items():
            metric = limit_key.split("_")[1]
            rate = stats[metric]
            if rate is None:
                out.append(finding("ARV-05", "FAIL", label, 0, f"{key}: no reference text for {metric.upper()}"))
            elif rate > limit + FLOAT_SLACK:
                edits, units = (stats[field] for field in UNIT_FIELDS[metric])
                out.append(finding("ARV-05", "FAIL", label, 0, f"{key}: {metric.upper()} {rate:.4f} is above "
                                   f"the limit {limit:g}", f"{edits} edits over {units}"))
    return out


def check_displays(pairs: list[Pair], label: str) -> list[dict[str, Any]]:
    return [finding(cid, sev, label, p.line, msg, evidence)
            for p in pairs if p.display is not None
            for cid, sev, msg, evidence in check_display(p.display, p.display_dir)]


def not_run(cfg: Config, pairs: list[Pair]) -> list[str]:
    gaps = ((not cfg.reported, "ARV-02, ARV-03: no reported figures in the config"),
            (not cfg.required, "ARV-04: no required_slices"),
            (not cfg.limits and not cfg.slice_limits, "ARV-05: no limits"),
            (all(p.display is None for p in pairs), "ARV-06, ARV-07, ARV-08: no display strings"))
    return [text for missing, text in gaps if missing]


def evaluate(pairs: list[Pair], cfg: Config, max_chars: int, pairs_label: str,
             config_label: str | None) -> dict[str, Any]:
    steps = cfg.normalisation or {}
    scored = []
    for p in pairs:
        refs, hyp = tuple(normalise(r, steps) for r in p.refs), normalise(p.hyp, steps)
        longest = max(len(t) for t in (*refs, hyp))
        if longest > max_chars:
            raise InputError(f"line {p.line}: a text has {longest} characters after normalisation, over "
                             f"--max-chars {max_chars}; split long recordings into utterances or raise it")
        scored.append((p, score_pair(refs, hyp)))
    summary = summarise(scored)
    label = config_label or pairs_label
    findings = (check_normalisation(cfg, pairs, label) + check_reported(cfg, summary, label)
                + check_required(cfg, pairs, summary, label, pairs_label) + check_limits(cfg, summary, label)
                + check_displays(pairs, pairs_label))
    declared = None if cfg.normalisation is None else {s: cfg.normalisation.get(s, False) for s in STEPS}
    return {"normalisation": declared, "overall": summary["overall"],
            "slices": {k: v for k, v in sorted(summary.items()) if k != "overall"},
            "not_run": not_run(cfg, pairs), "findings": findings}


# ---------------------------------------------------------------- output
def _rate_text(name: str, rate: float | None, edits: int, units: int, unit: str) -> str:
    if rate is None:
        return f"{name} n/a (0 reference {unit})"
    return f"{name} {rate:.4f} ({edits}/{units} {unit})"


def print_text(result: dict[str, Any], pairs_label: str, failing: int) -> None:
    norm = result["normalisation"]
    if norm is None:
        print("normalisation: not declared (raw scores)")
    else:
        on, off = [s for s in STEPS if norm[s]], [s for s in STEPS if not norm[s]]
        print("normalisation: " + (", ".join(on) or "every step off") + (f" (off: {', '.join(off)})" if on and off else ""))
    for key, s in [("overall", result["overall"]), *result["slices"].items()]:
        print(f"{key}: {s['utterances']} pairs, {_rate_text('WER', s['wer'], s['word_edits'], s['ref_words'], 'words')}, "
              f"{_rate_text('CER', s['cer'], s['char_edits'], s['ref_chars'], 'characters')}")
    for f in result["findings"]:
        print(f"{f['severity']}  {f['id']}  {f['file']}:{f['line']}  {f['message']}")
    warnings = sum(1 for f in result["findings"] if f["severity"] == "WARN")
    if failing:
        print(f"{TOOL} FAIL - {pairs_label}: {failing} failing, {warnings} warnings")
        return
    tail = f"; not run: {'; '.join(result['not_run'])}" if result["not_run"] else ""
    print(f"{TOOL} OK - {pairs_label} ({CHECK_RANGE}: no failing check, {warnings} warnings{tail})")


# ---------------------------------------------------------------- self-test
def _self_test_cases() -> list[tuple[str, Callable[[], bool]]]:
    std = {s: s not in ("ta_marbuta_to_ha", "hamza_carriers") for s in STEPS}
    rows = [{"ref": "كتب الولد", "hyp": "كتب الوالد", "slices": {"dialect": "gulf"}},
            {"ref": "ذهب الولد للبيت اليوم", "hyp": "ذهب الولد للبيت اليوم", "slices": {"dialect": "egyptian"}}]

    def run(config: dict[str, Any], rows_: list[dict[str, Any]] = rows) -> dict[str, Any]:
        pairs = [parse_pair(r, n) for n, r in enumerate(rows_, 1)]
        return evaluate(pairs, parse_config(config, "<self-test>"), DEFAULT_MAX_CHARS, "<self-test>", None)

    def ids(config: dict[str, Any], severity: str = "FAIL") -> set[str]:
        return {f["id"] for f in run(config)["findings"] if f["severity"] == severity}

    def shown(text: str, direction: str = "auto") -> set[tuple[str, str]]:
        return {(cid, sev) for cid, sev, _, _ in check_display(text, direction)}

    claim, ok = {"slice": "overall", "metric": "wer", "value": 1 / 6}, {"normalisation": std}
    return [
        ("diacritics removed, not spaced", lambda: normalise("كَتَبَ", {"strip_diacritics": True}) == "كتب"),
        ("NFC before every step", lambda: normalise("\u0627\u0654", {}) == "\u0623"),
        ("alef variants", lambda: normalise("أ إ آ ٱ", {"unify_alef": True}) == "ا ا ا ا"),
        ("maqsura on, ta marbuta off", lambda: normalise("على مدرسة", std) == "علي مدرسة"),
        ("eastern digits", lambda: normalise("٢٠٢٦ ۲۰۲۶", std) == "2026 2026"),
        ("pooled WER", lambda: abs(run(ok)["overall"]["wer"] - 1 / 6) < FLOAT_SLACK),
        ("pooled CER", lambda: abs(run(ok)["overall"]["cer"] - 1 / 30) < FLOAT_SLACK),
        ("closest reference", lambda: run(ok, [{"ref": ["إيميل", "email"], "hyp": "Email"}])["overall"]["word_edits"] == 0),
        ("clean config passes", lambda: not ids(ok) and not ids(ok, "WARN")),
        ("ARV-01 no normalisation", lambda: "ARV-01" in ids({})),
        ("ARV-02 claim without normalisation", lambda: "ARV-02" in ids({**ok, "reported": [claim]})),
        ("ARV-03 claim mismatch", lambda: "ARV-03" in ids({**ok, "reported": [dict(claim, value=0.4, normalisation="v1")]})),
        ("ARV-04 missing slice", lambda: "ARV-04" in ids({**ok, "required_slices": {"dialect": ["iraqi"]}})),
        ("ARV-05 over the limit", lambda: "ARV-05" in ids({**ok, "limits": {"max_wer": 0.1}})),
        ("ARV-06 unclosed isolate", lambda: ("ARV-06", "FAIL") in shown("\u2067abc")),
        ("ARV-07 reversed digit groups", lambda: shown("رقمي 050 123 4567") == {("ARV-07", "FAIL")}),
        ("ARV-07 isolate fixes it", lambda: not shown("\u0631\u0642\u0645\u064a \u2066050 123 4567\u2069")),
        ("ARV-08 auto from an English first word", lambda: shown("OK شكرا جزيلا لك") == {("ARV-08", "WARN")}),
    ]


def run_self_test() -> int:
    failed = []
    cases = _self_test_cases()
    for name, case in cases:
        try:
            ok = case()
        except Exception as exc:  # a crashing case is a failed case; its error is reported below
            ok, name = False, f"{name} ({type(exc).__name__}: {exc})"
        if not ok:
            failed.append(name)
    if failed:
        sys.stderr.write(f"{TOOL} self-test failed: {'; '.join(failed)}\n")
        return EXIT_FAIL
    print(f"{TOOL} self-test OK ({len(cases)}/{len(cases)} cases passed)")
    return EXIT_OK


# ---------------------------------------------------------------- command line
class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> Any:
        sys.stderr.write(f"{TOOL}: {message}\n")
        raise SystemExit(EXIT_ERROR)


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(prog=TOOL, description=f"Score Arabic ASR output under a declared normalisation ({CHECK_RANGE}).")
    parser.add_argument("pairs", nargs="?", metavar="PAIRS", help="JSON Lines: one object per line with ref, hyp, "
                        "and optional id, slices, display, display_dir.")
    parser.add_argument("--config", metavar="CONFIG", help="JSON: normalisation, required_slices, min_utterances, "
                        "limits, slice_limits, reported, tolerance.")
    parser.add_argument("--json", action="store_true", help="Print one JSON report.")
    parser.add_argument("--strict", action="store_true", help="Fail on warnings too.")
    parser.add_argument("--max-chars", type=int, default=DEFAULT_MAX_CHARS,
                        help=f"Longest normalised text to score (default {DEFAULT_MAX_CHARS}).")
    parser.add_argument("--self-test", action="store_true", help="Run the built-in cases; print one count line.")
    return parser


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):  # a cp1252 console cannot print Arabic otherwise
        with contextlib.suppress(AttributeError, OSError, ValueError):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    args = build_parser().parse_args(argv)
    if args.self_test:
        return run_self_test()
    try:
        if not args.pairs:
            raise InputError("give a pairs file (JSON Lines), or --self-test")
        if args.max_chars < 1:
            raise InputError("--max-chars must be at least 1")
        pairs_path, config_path = Path(args.pairs), Path(args.config) if args.config else None
        pairs = read_pairs(pairs_path)
        cfg = EMPTY_CONFIG if config_path is None else parse_config(
            parse_json(read_text(config_path, "config file"), config_path.as_posix()), config_path.as_posix())
        result = evaluate(pairs, cfg, args.max_chars, pairs_path.as_posix(),
                          config_path.as_posix() if config_path else None)
    except InputError as exc:
        sys.stderr.write(f"{TOOL}: {exc}\n")
        return EXIT_ERROR
    failing = sum(1 for f in result["findings"] if f["severity"] == "FAIL" or args.strict)
    if args.json:
        warnings = sum(1 for f in result["findings"] if f["severity"] == "WARN")
        print(json.dumps({"file": pairs_path.as_posix(), "config": config_path.as_posix() if config_path else None,
                          **result, "failed": failing, "warnings": warnings}, ensure_ascii=False, indent=2))
    else:
        print_text(result, pairs_path.as_posix(), failing)
    return EXIT_FAIL if failing else EXIT_OK


if __name__ == "__main__":
    try:
        CODE = main()
    except Exception as _exc:  # fail closed: one clean line, never a traceback
        sys.stderr.write(f"{TOOL}: internal error: {type(_exc).__name__}: {_exc}\n")
        CODE = EXIT_ERROR
    raise SystemExit(CODE)
