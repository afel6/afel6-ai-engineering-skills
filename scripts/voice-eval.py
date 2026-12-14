#!/usr/bin/env python3
"""Voice evaluation checker for the voice-interfaces skill.

Reads reference/hypothesis pairs (JSON Lines), each in a language ("en"
unless the pair or the config says otherwise), normalises every language
under the profile a JSON config declares for it (English "en", Arabic "ar",
or the generic profile for any other language), prints WER and CER overall,
per language and per slice tag, and runs these checks (input format and
details: the skill's references/eval-set-and-checker.md):

  VOI-01  every language in the pairs has a declared normalisation profile
  VOI-02  every reported figure names its normalisation (CER beside Arabic WER)
  VOI-03  every reported figure equals the rate recomputed from the pairs
  VOI-04  every required slice holds at least min_utterances pairs
  VOI-05  overall, required and limited slices are within max_wer and max_cer
  VOI-06  isolates and embeddings in a right-to-left display string balance
  VOI-07  numbers in a right-to-left display string that UAX #9 moves
  VOI-08  (warning) a display line's direction is that of most of its letters
  VOI-09  with --turns: latency percentiles per stage are within the budget

Usage:
    python voice-eval.py <pairs.jsonl> --config <config.json> [--json] [--strict]
    python voice-eval.py [pairs.jsonl] --turns <turns.jsonl> --config <config.json>
    python voice-eval.py --self-test

Exit codes: 0 no failing check (--strict fails warnings too); 1 a check
failed; 2 bad usage, a missing, unreadable, non-UTF-8 or malformed file, a
text over --max-chars, a missing voice_text.py, or an internal error: one
line on stderr, never a traceback. Standard library only.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import math
import os
import re
import sys
import unicodedata
from decimal import ROUND_CEILING, Decimal, localcontext
from pathlib import Path
from typing import Any, Callable, NamedTuple

sys.dont_write_bytecode = True  # an installed skill folder stays as it was installed
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from voice_text import (PROFILE_STEPS, STEP_FUNCS, check_display, has_rtl, normalise, profile_of,
                            score_pair, standard, visible)
except ModuleNotFoundError as _missing:
    if _missing.name != "voice_text":
        raise
    sys.stderr.write("voice-eval: voice_text.py is missing; it must sit beside this script.\n")
    raise SystemExit(2) from None

EXIT_OK, EXIT_FAIL, EXIT_ERROR = 0, 1, 2
TOOL = "voice-eval"
CHECK_RANGE = "VOI-01..VOI-09"

# House defaults, changeable per run; none of them is a measured value.
DEFAULT_LANG = "en"
DEFAULT_MAX_CHARS = 5000      # longest normalised text scored; edit distance is quadratic in length
DEFAULT_TOLERANCE = 0.005     # absolute gap allowed between a reported and a recomputed rate
DEFAULT_MIN_UTTERANCES = 1    # pairs a required slice needs; 1 means only "present"
DEFAULT_PERCENTILES = ("p50", "p95")  # reported for every latency stage beside the budgeted ones
FLOAT_SLACK = 1e-9            # float rounding only, far below any rate or time a report prints

LANG_TAG = re.compile(r"[A-Za-z]{2,3}(?:-[A-Za-z0-9]{1,8})*")
LANG_KEY = re.compile(r"[a-z]{2,3}")
PERCENTILE_KEY = re.compile(r"p(\d+(?:\.\d+)?)")
UNIT_FIELDS = {"wer": ("word_edits", "ref_words"), "cer": ("char_edits", "ref_chars")}
NO_NORMALISATION = frozenset(("none", "raw", "no", "off", "unnormalised", "unnormalized"))
CONFIG_KEYS = frozenset(("default_lang", "normalisation", "required_slices", "min_utterances", "limits",
                         "slice_limits", "reported", "tolerance", "latency"))
LIMIT_KEYS = ("max_wer", "max_cer")
CLAIM_KEYS = frozenset(("slice", "metric", "value", "normalisation"))
DISPLAY_DIRS = ("rtl", "ltr", "auto")
RLO = "\u202e"  # RIGHT-TO-LEFT OVERRIDE


class InputError(Exception):
    """Bad usage or an unusable file: one line, exit 2."""


Pair = NamedTuple("Pair", [("line", int), ("refs", tuple[str, ...]), ("hyp", str), ("lang", str),
                           ("slices", dict[str, str]), ("display", "str | None"), ("display_dir", str)])
Latency = NamedTuple("Latency", [("marks", tuple[str, ...]), ("budget", dict[str, dict[str, float]])])
Turn = NamedTuple("Turn", [("line", int), ("marks", dict[str, float])])


class Config(NamedTuple):
    default_lang: str = DEFAULT_LANG
    normalisation: dict[str, dict[str, bool]] | None = None
    required: tuple[tuple[str | None, str, tuple[str, ...]], ...] = ()
    min_utterances: int = DEFAULT_MIN_UTTERANCES
    limits: dict[str, float] = {}
    slice_limits: dict[str, dict[str, float]] = {}
    reported: tuple[dict[str, Any], ...] = ()
    tolerance: float = DEFAULT_TOLERANCE
    latency: Latency | None = None


def _keys(pair: Pair) -> list[str]:
    keys = ["overall", f"lang={pair.lang}"]
    for dim, val in pair.slices.items():
        keys += [f"{dim}={val}", f"lang={pair.lang}/{dim}={val}"]
    return keys


def summarise(scored: list[tuple[Pair, dict[str, int]]]) -> dict[str, dict[str, Any]]:
    """Pooled totals for "overall", "lang=xx", "dimension=value" and "lang=xx/dimension=value"."""
    totals: dict[str, dict[str, Any]] = {}
    for pair, score in scored:
        for key in _keys(pair):
            t = totals.setdefault(key, {"utterances": 0, "ref_words": 0, "word_edits": 0,
                                        "ref_chars": 0, "char_edits": 0, "langs": set()})
            t["utterances"] += 1
            t["langs"].add(pair.lang)
            for field, value in score.items():
                t[field] += value
    return {key: {**t, "langs": sorted(t["langs"]),
                  "wer": t["word_edits"] / t["ref_words"] if t["ref_words"] else None,
                  "cer": t["char_edits"] / t["ref_chars"] if t["ref_chars"] else None}
            for key, t in totals.items()}


def nearest_rank(times: list[float], percentile: Decimal) -> float:
    """The value at rank ceil(p / 100 * n) of the sorted times, computed exactly: the precision holds every
    digit of p times n, so a percentile of any length is never rounded."""
    with localcontext() as ctx:
        ctx.prec = len(percentile.as_tuple().digits) + len(str(len(times)))
        rank = (percentile * len(times) / 100).to_integral_value(rounding=ROUND_CEILING)
    return times[max(int(rank), 1) - 1]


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


def read_lines(path: Path, label: str, parse: Callable[[Any, int], Any]) -> list[Any]:
    text = read_text(path, label)
    rows = [parse(parse_json(raw, f"{label} line {n}"), n) for n, raw in enumerate(text.split("\n"), 1) if raw.strip()]
    if not rows:
        raise InputError(f"no record in {path.as_posix()}: the file is empty or holds only blank lines")
    return rows


def lang_key(value: Any, where: str) -> str:
    """The lower-case primary subtag of a language tag such as en-GB."""
    if not isinstance(value, str) or not LANG_TAG.fullmatch(value):
        raise InputError(f'{where} must be a language tag such as "en" or "en-GB"')
    return value.split("-", 1)[0].lower()


def _dimension(dim: Any, where: str) -> str:
    if not isinstance(dim, str) or not dim or "=" in dim or "/" in dim or dim == "lang":
        raise InputError(f'{where}: dimension {dim!r} must be non-empty, hold no "=" or "/", and not be '
                         '"lang" (the lang field sets the language)')
    return dim


def _slices(value: Any, where: str) -> dict[str, str]:
    if not isinstance(value, dict):
        raise InputError(f'{where}: "slices" must be an object of dimension: value')
    for dim, val in value.items():
        _dimension(dim, where)
        if not isinstance(val, str) or not val:
            raise InputError(f"{where}: slice {dim!r} needs a non-empty string value")
    return dict(value)


def _check_id(obj: dict[str, Any], where: str) -> None:
    if "id" in obj and (isinstance(obj["id"], bool) or not isinstance(obj["id"], (str, int))):
        raise InputError(f'{where}: "id" must be a string or a whole number')


def pair_parser(default_lang: str) -> Callable[[Any, int], Pair]:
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
        _check_id(obj, where)
        if "display" in obj and not isinstance(obj["display"], str):
            raise InputError(f'{where}: "display" must be a string')
        direction = obj.get("display_dir", "auto")
        if direction not in DISPLAY_DIRS:
            raise InputError(f'{where}: "display_dir" must be one of {", ".join(DISPLAY_DIRS)}')
        lang = lang_key(obj["lang"], f'{where}: "lang"') if "lang" in obj else default_lang
        return Pair(line, refs, obj["hyp"], lang, _slices(obj.get("slices", {}), where), obj.get("display"), direction)
    return parse_pair


def _finite(value: Any, where: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise InputError(f"{where} must be a number")
    try:
        number = float(value)
    except OverflowError:
        raise InputError(f"{where} is too large to compare") from None
    if not math.isfinite(number):
        raise InputError(f"{where} must be a finite number")
    return number


def _number(value: Any, where: str) -> float:
    number = _finite(value, where)
    if number < 0:
        raise InputError(f"{where} must be a finite number of at least 0")
    return number


def parse_turn(obj: Any, line: int) -> Turn:
    where = f"turns line {line}"
    if not isinstance(obj, dict) or not isinstance(obj.get("marks"), dict):
        raise InputError(f'{where}: a turn must be a JSON object with "marks", an object of mark: milliseconds')
    _check_id(obj, where)
    return Turn(line, {name: _finite(ms, f"{where}: marks[{name!r}]") for name, ms in obj["marks"].items()})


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
    text = key if isinstance(key, str) else ""
    scoped = text.startswith("lang=") and "/" in text
    scope, _, rest = text.partition("/") if scoped else ("", "", text)
    dim, eq, val = rest.partition("=")
    scope_ok = not scoped or (LANG_KEY.fullmatch(scope[len("lang="):]) and dim != "lang")
    if not (dim and eq and val and "/" not in dim and scope_ok and (dim != "lang" or LANG_KEY.fullmatch(val))):
        raise InputError(f'{where}: slice {key!r} must be "overall", "dimension=value" or "lang=xx/dimension=value", '
                         'xx a lower-case primary language subtag such as "en"')
    return text


def _normalisation(value: Any, where: str) -> dict[str, dict[str, bool]]:
    if not isinstance(value, dict):
        raise InputError(f'{where}: "normalisation" must be an object of language: "standard" or {{step: true or false}}')
    out = {}
    for lang, spec in value.items():
        if not LANG_KEY.fullmatch(lang):
            raise InputError(f'{where}: normalisation key {lang!r} must be a lower-case primary language subtag such as "en"')
        profile = profile_of(lang)
        if spec == "standard":
            out[lang] = standard(profile)
            continue
        if not isinstance(spec, dict):
            raise InputError(f'{where}: normalisation[{lang!r}] must be "standard" or an object of step: true or false')
        for step, on in spec.items():
            if step not in PROFILE_STEPS[profile]:
                raise InputError(f"{where}: step {step!r} is not in the {profile} profile that {lang} uses")
            if not isinstance(on, bool):
                raise InputError(f"{where}: normalisation step {step!r} must be true or false")
        out[lang] = dict(spec)
    return out


def _required(value: Any, where: str) -> tuple[tuple[str | None, str, tuple[str, ...]], ...]:
    if not isinstance(value, dict):
        raise InputError(f'{where}: "required_slices" must be an object of dimension: [values]')
    out = []
    for spec, vals in value.items():
        scope, _, dim = spec.rpartition("/") if spec.startswith("lang=") and "/" in spec else ("", "", spec)
        if scope and not LANG_KEY.fullmatch(scope[5:]):
            raise InputError(f'{where}: required_slices key {spec!r} must be "dimension" or "lang=xx/dimension"')
        if dim != "lang" or scope:
            _dimension(dim, f"{where}: required_slices")
        if not isinstance(vals, list) or not vals or not all(isinstance(v, str) and v for v in vals):
            raise InputError(f"{where}: required_slices[{spec!r}] must be a non-empty list of non-empty strings")
        if dim == "lang" and not all(LANG_KEY.fullmatch(v) for v in vals):
            raise InputError(f'{where}: required_slices["lang"] values must be lower-case primary language subtags '
                             'such as "en"; pairs are grouped by that subtag')
        out.append((scope[5:] or None, dim, tuple(vals)))
    return tuple(out)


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


def percentile_of(key: Any, where: str) -> Decimal:
    """A Decimal, not a Fraction or an int: Python refuses to read more than 4,300 digits into an int."""
    match = PERCENTILE_KEY.fullmatch(key) if isinstance(key, str) else None
    value = Decimal(match.group(1)) if match else Decimal(0)
    if not 0 < value <= 100:
        raise InputError(f'{where}: percentile {key!r} must be "p" and a number above 0 and at most 100, such as "p95"')
    return value


def _latency(value: Any, where: str) -> Latency:
    if not isinstance(value, dict) or set(value) - {"marks", "budget_ms"}:
        raise InputError(f'{where}: "latency" must be an object with "marks" and optional "budget_ms"')
    marks = value.get("marks")
    if (not isinstance(marks, list) or len(marks) < 2 or not all(isinstance(m, str) and m for m in marks)
            or len(set(marks)) != len(marks) or "total" in marks):
        raise InputError(f'{where}: latency.marks must list at least two different mark names, none empty or "total"')
    budget = value.get("budget_ms", {})
    if not isinstance(budget, dict):
        raise InputError(f"{where}: latency.budget_ms must be an object of stage: {{percentile: milliseconds}}")
    out = {}
    for stage, limits in budget.items():
        if stage not in (*marks[1:], "total"):
            raise InputError(f'{where}: latency.budget_ms[{stage!r}] is not a stage (a mark after the first) or "total"')
        if not isinstance(limits, dict) or not limits:
            raise InputError(f"{where}: latency.budget_ms[{stage!r}] must be a non-empty object of percentile: milliseconds")
        for key in limits:
            percentile_of(key, where)
        out[stage] = {key: _number(ms, f"{where}: latency.budget_ms[{stage!r}][{key!r}]") for key, ms in limits.items()}
    return Latency(tuple(marks), out)


def parse_config(data: Any, where: str) -> Config:
    if not isinstance(data, dict):
        raise InputError(f"{where}: the config must be a JSON object")
    unknown = sorted(set(data) - CONFIG_KEYS)
    if unknown:
        raise InputError(f"{where}: unknown key {unknown[0]!r}; a misspelt key is a check that never runs")
    least = data.get("min_utterances", DEFAULT_MIN_UTTERANCES)
    if isinstance(least, bool) or not isinstance(least, int) or least < 1:
        raise InputError(f"{where}: min_utterances must be a whole number of at least 1")
    per_slice, reported = data.get("slice_limits", {}), data.get("reported", [])
    if not isinstance(per_slice, dict) or not isinstance(reported, list):
        raise InputError(f"{where}: slice_limits must be an object and reported a list")
    return Config(
        default_lang=lang_key(data.get("default_lang", DEFAULT_LANG), f"{where}: default_lang"),
        normalisation=_normalisation(data["normalisation"], where) if "normalisation" in data else None,
        required=_required(data.get("required_slices", {}), where),
        min_utterances=least,
        limits=_limits(data.get("limits", {}), f"{where}: limits"),
        slice_limits={_slice_key(k, where): _limits(v, f"{where}: slice_limits[{k!r}]") for k, v in per_slice.items()},
        reported=tuple(_claim(c, n, where) for n, c in enumerate(reported, 1)),
        tolerance=_number(data.get("tolerance", DEFAULT_TOLERANCE), f"{where}: tolerance"),
        latency=_latency(data["latency"], where) if "latency" in data else None,
    )


REMEDIATION = {
    "VOI-01": 'Declare a profile for every language under "normalisation" ("standard" or every step as true '
              "or false) and quote scores only with that config.",
    "VOI-02": "State the normalisation beside every reported figure; for Arabic, report CER beside WER.",
    "VOI-03": "Report the rate recomputed here, as a fraction (write 0.214, not 21.4), or fix the pairs it came from.",
    "VOI-04": "Record or tag more utterances for the slice before comparing systems on it.",
    "VOI-05": "Fix the slice (model, routing, data), or change the limit on purpose and record why.",
    "VOI-06": "Close every LRI, RLI or FSI with PDI and every embedding with PDF in the same paragraph.",
    "VOI-07": "Wrap the number or the opposite-direction text in an isolate (LRI or FSI ... PDI, or <bdi>).",
    "VOI-08": "Set the line direction from the transcript's language instead of from its first letter.",
    "VOI-09": "Find the slow stage in the per-turn marks and fix it, or change the budget on purpose and record why.",
}


def finding(cid: str, severity: str, file: str, line: int, message: str, evidence: str = "") -> dict[str, Any]:
    return {"id": cid, "severity": severity, "file": file, "line": line, "message": message,
            "evidence": evidence, "remediation": REMEDIATION[cid]}


def _undeclared(lang: str, spec: dict[str, bool], group: list[Pair], label: str) -> list[dict[str, Any]]:
    out = []
    if not any(spec.values()):
        out.append(finding("VOI-01", "WARN", label, 0, f"language {lang}: every step is off: raw scores, "
                           "comparable only with raw runs"))
    for step in (s for s in PROFILE_STEPS[profile_of(lang)] if s not in spec):
        changed = sum(1 for p in group if any(
            STEP_FUNCS[step](t) != t for t in (unicodedata.normalize("NFC", x) for x in (*p.refs, p.hyp))))
        if changed:
            out.append(finding("VOI-01", "WARN", label, 0, f"language {lang}: step {step} is not declared, so it "
                               f"is off, and it would change {changed} of {len(group)} pairs"))
    return out


def check_normalisation(cfg: Config, pairs: list[Pair], label: str) -> list[dict[str, Any]]:
    if cfg.normalisation is None:
        return [finding("VOI-01", "FAIL", label, 0, "no normalisation declared: the scores are raw and cannot "
                        "be compared with any other run", 'no "normalisation" object in the config')]
    out = []
    for lang in sorted({p.lang for p in pairs}):
        group = [p for p in pairs if p.lang == lang]
        spec = cfg.normalisation.get(lang)
        if spec is None:
            out.append(finding("VOI-01", "FAIL", label, 0, f"language {lang}: no normalisation profile declared; "
                               f"its {len(group)} pair(s) are scored raw",
                               f'add "{lang}": "standard" (the {profile_of(lang)} profile) under "normalisation"'))
        else:
            out += _undeclared(lang, spec, group, label)
    return out


def _recompute(claim: dict[str, Any], name: str, summary: dict[str, Any], tol: float, label: str) -> list[dict[str, Any]]:
    stats = summary.get(claim["slice"])
    if stats is None:
        return [finding("VOI-03", "FAIL", label, 0, f"{name}: no pair carries that slice to recompute it on")]
    rate = stats[claim["metric"]]
    if rate is None:
        return [finding("VOI-03", "FAIL", label, 0, f"{name}: the slice has no reference text to recompute it on")]
    if abs(claim["value"] - rate) <= tol + FLOAT_SLACK:
        return []
    hint = ("; rates are fractions, and this value looks like a percentage"
            if claim["value"] > 1 and abs(claim["value"] / 100 - rate) <= tol + FLOAT_SLACK else "")
    return [finding("VOI-03", "FAIL", label, 0, f"{name}: reported {claim['value']:g}, recomputed {rate:.4f} "
                    f"(tolerance {tol:g}){hint}")]


def check_reported(cfg: Config, summary: dict[str, Any], label: str) -> list[dict[str, Any]]:
    out = []
    for claim in cfg.reported:
        name = f"reported[{claim['index']}] {claim['metric'].upper()} for {claim['slice']}"
        norm = (claim["normalisation"] or "").strip()
        if not norm or norm.lower() in NO_NORMALISATION:
            out.append(finding("VOI-02", "FAIL", label, 0, f"{name} names no normalisation", repr(claim["normalisation"])))
        out += _recompute(claim, name, summary, cfg.tolerance, label)
    wer = {c["slice"] for c in cfg.reported if c["metric"] == "wer"}
    cer = {c["slice"] for c in cfg.reported if c["metric"] == "cer"}
    out += [finding("VOI-02", "WARN", label, 0, f"WER reported for {s}, which holds Arabic pairs, with no CER "
                    "for the same slice") for s in sorted(wer - cer) if "ar" in summary.get(s, {}).get("langs", ())]
    return out


def required_keys(cfg: Config) -> list[str]:
    return [f"lang={scope}/{dim}={v}" if scope else f"{dim}={v}" for scope, dim, vals in cfg.required for v in vals]


def check_required(cfg: Config, pairs: list[Pair], summary: dict[str, Any], label: str,
                   pairs_label: str) -> list[dict[str, Any]]:
    out = []
    for scope, dim, values in cfg.required:
        prefix = f"lang={scope}/" if scope else ""
        for val in values:
            have = summary.get(f"{prefix}{dim}={val}", {}).get("utterances", 0)
            if have < cfg.min_utterances:
                out.append(finding("VOI-04", "FAIL", label, 0, f"required slice {prefix}{dim}={val}: {have} pairs, "
                                   f"{cfg.min_utterances} needed"))
        untagged = [p.line for p in pairs if (scope is None or p.lang == scope) and dim != "lang" and dim not in p.slices]
        if untagged:
            whose = f" of language {scope}" if scope else ""
            out.append(finding("VOI-04", "WARN", pairs_label, untagged[0], f"{len(untagged)} pair(s){whose} carry no "
                               f"{dim} tag and count in no {dim} slice"))
    return out


def _limits_for(key: str, cfg: Config) -> dict[str, float]:
    lang = key[len("lang="):].split("/", 1)[0] if key.startswith("lang=") else None
    inherited = cfg.slice_limits.get(f"lang={lang}", {}) if lang else {}
    return {**cfg.limits, **inherited, **cfg.slice_limits.get(key, {})}


def check_limits(cfg: Config, summary: dict[str, Any], label: str) -> list[dict[str, Any]]:
    required = required_keys(cfg)
    out = []
    for key in dict.fromkeys(["overall", *required, *cfg.slice_limits]):
        limits, stats = _limits_for(key, cfg), summary.get(key)
        if not limits or (stats is None and key in required):
            continue
        if stats is None:
            out.append(finding("VOI-05", "FAIL", label, 0, f"{key} has a limit but no pair carries it"))
            continue
        for limit_key, limit in limits.items():
            metric = limit_key.split("_")[1]
            rate = stats[metric]
            if rate is None:
                out.append(finding("VOI-05", "FAIL", label, 0, f"{key}: no reference text for {metric.upper()}"))
            elif rate > limit + FLOAT_SLACK:
                edits, units = (stats[field] for field in UNIT_FIELDS[metric])
                out.append(finding("VOI-05", "FAIL", label, 0, f"{key}: {metric.upper()} {rate:.4f} is above "
                                   f"the limit {limit:g}", f"{edits} edits over {units}"))
    return out


def reads_display(p: Pair) -> bool:
    """The display checks read right-to-left text, and a line with an RLO override, which draws even Latin
    letters and digits right to left."""
    return p.display is not None and (p.lang == "ar" or p.display_dir == "rtl" or has_rtl(p.display)
                                      or RLO in p.display)


def check_displays(pairs: list[Pair], label: str) -> list[dict[str, Any]]:
    return [finding(cid, sev, label, p.line, msg, evidence)
            for p in pairs if reads_display(p)
            for cid, sev, msg, evidence in check_display(p.display, p.display_dir)]


def _stage_findings(name: str, start: str, end: str, have: list[tuple[int, float]], missing: list[int],
                    percentiles: dict[str, float | None], budget: dict[str, float],
                    label: str) -> list[dict[str, Any]]:
    out = []
    if missing:
        out.append(finding("VOI-09", "WARN", label, missing[0], f"{name}: {len(missing)} of {len(have) + len(missing)} "
                           f"turns lack the {start} or {end} mark and are left out; slow turns are often the "
                           "ones that were abandoned"))
    backwards = [line for line, ms in have if ms < 0]
    if backwards:
        out.append(finding("VOI-09", "FAIL", label, backwards[0], f"{name}: {len(backwards)} turn(s) reach {end} "
                           f"before {start}; check the clocks and the order of the marks"))
    for key, limit in budget.items():
        value = percentiles[key]
        if value is None:
            out.append(finding("VOI-09", "FAIL", label, 0, f"{name}: no turn has both the {start} and {end} marks "
                               f"to compare with the {key} budget"))
        elif value > limit + FLOAT_SLACK:
            out.append(finding("VOI-09", "FAIL", label, 0, f"{name}: {key} {value:g} ms is above the budget "
                               f"{limit:g} ms", f"{len(have) - len(backwards)} turns"))
    return out


def _elapsed(turn: Turn, start: str, end: str) -> tuple[int, float]:
    ms = turn.marks[end] - turn.marks[start]
    if not math.isfinite(ms):
        raise InputError(f"turns line {turn.line}: the time from {start} to {end} is too large to compare")
    return turn.line, ms


def evaluate_latency(turns: list[Turn], latency: Latency, label: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    marks = latency.marks
    stages = [(end, start, end) for start, end in zip(marks, marks[1:])] + [("total", marks[0], marks[-1])]
    report, findings = {}, []
    for name, start, end in stages:
        have = [_elapsed(t, start, end) for t in turns if start in t.marks and end in t.marks]
        missing = [t.line for t in turns if start not in t.marks or end not in t.marks]
        times = sorted(ms for _, ms in have if ms >= 0)
        budget = latency.budget.get(name, {})
        percentiles = {key: nearest_rank(times, percentile_of(key, "latency")) if times else None
                       for key in dict.fromkeys([*DEFAULT_PERCENTILES, *budget])}
        report[name] = {"turns": len(have), "missing": len(missing), "backwards": sum(1 for _, ms in have if ms < 0),
                        "percentiles": percentiles, "budget": budget}
        findings += _stage_findings(name, start, end, have, missing, percentiles, budget, label)
    return {"turns": len(turns), "stages": report}, findings


def declared(cfg: Config) -> dict[str, Any] | None:
    if cfg.normalisation is None:
        return None
    return {lang: {"profile": profile_of(lang), "steps": {s: spec.get(s, False) for s in PROFILE_STEPS[profile_of(lang)]}}
            for lang, spec in sorted(cfg.normalisation.items())}


def score_pairs(pairs: list[Pair], cfg: Config, max_chars: int) -> list[tuple[Pair, dict[str, int]]]:
    scored = []
    for p in pairs:
        steps = (cfg.normalisation or {}).get(p.lang, {})
        refs, hyp = tuple(normalise(r, steps) for r in p.refs), normalise(p.hyp, steps)
        longest = max(len(t) for t in (*refs, hyp))
        if longest > max_chars:
            raise InputError(f"line {p.line}: a text has {longest} characters after normalisation, over "
                             f"--max-chars {max_chars}; split long recordings into utterances or raise it")
        scored.append((p, score_pair(refs, hyp)))
    return scored


def evaluate_pairs(pairs: list[Pair], cfg: Config, max_chars: int, pairs_label: str,
                   config_label: str | None) -> dict[str, Any]:
    summary = summarise(score_pairs(pairs, cfg, max_chars))
    label = config_label or pairs_label
    findings = (check_normalisation(cfg, pairs, label) + check_reported(cfg, summary, label)
                + check_required(cfg, pairs, summary, label, pairs_label) + check_limits(cfg, summary, label)
                + check_displays(pairs, pairs_label))
    multilingual = len({p.lang for p in pairs}) > 1
    named = {*cfg.slice_limits, *(c["slice"] for c in cfg.reported), *required_keys(cfg)}
    slices = {k: v for k, v in sorted(summary.items()) if k != "overall"
              and (not (k.startswith("lang=") and "/" in k) or multilingual or k in named)}
    gaps = ((not cfg.reported, "VOI-02, VOI-03: no reported figures in the config"),
            (not cfg.required, "VOI-04: no required_slices"),
            (not cfg.limits and not cfg.slice_limits, "VOI-05: no limits"),
            (not any(reads_display(p) for p in pairs), "VOI-06, VOI-07, VOI-08: no right-to-left display strings"))
    return {"overall": summary["overall"], "slices": slices, "findings": findings,
            "not_run": [text for missing, text in gaps if missing]}


def _rate_text(name: str, rate: float | None, edits: int, units: int, unit: str) -> str:
    if rate is None:
        return f"{name} n/a (0 reference {unit})"
    return f"{name} {rate:.4f} ({edits}/{units} {unit})"


def print_scores(result: dict[str, Any]) -> None:
    norm = result["normalisation"]
    if norm is None:
        say("normalisation: not declared (raw scores)")
    for lang, entry in (norm or {}).items():
        on = [s for s, v in entry["steps"].items() if v]
        off = [s for s, v in entry["steps"].items() if not v]
        say(f"normalisation {lang} ({entry['profile']} profile): " + (", ".join(on) or "every step off")
            + (f" (off: {', '.join(off)})" if on and off else ""))
    for key, s in [("overall", result["overall"]), *result["slices"].items()]:
        say(f"{key}: {s['utterances']} pairs, {_rate_text('WER', s['wer'], s['word_edits'], s['ref_words'], 'words')}, "
              f"{_rate_text('CER', s['cer'], s['char_edits'], s['ref_chars'], 'characters')}")


def say(line: str) -> None:
    """Print a line with format controls shown as <U+XXXX>, so no file name or tag can reorder it."""
    print(visible(line))


def print_text(result: dict[str, Any], label: str, failed: int, warnings: int, strict: bool) -> None:
    if result["overall"] is not None:
        print_scores(result)
    for name, s in (result["latency"] or {}).get("stages", {}).items():
        shown = ", ".join(f"{k} n/a" if v is None else f"{k} {v:g} ms" for k, v in s["percentiles"].items())
        budget = ", ".join(f"{k} {v:g} ms" for k, v in s["budget"].items())
        say(f"latency {name}: {s['turns']} turns, {shown}" + (f" (budget {budget})" if budget else ""))
    for f in result["findings"]:
        say(f"{f['severity']}  {f['id']}  {f['file']}:{f['line']}  {f['message']}")
    tail = f"; not run: {'; '.join(result['not_run'])}" if result["not_run"] else ""
    if failed or (strict and warnings):
        held = " (--strict fails warnings)" if strict and warnings else ""
        say(f"{TOOL} FAIL - {label}: {failed} failing, {warnings} warnings{held}{tail}")
    else:
        say(f"{TOOL} OK - {label} ({CHECK_RANGE}: no failing check, {warnings} warnings{tail})")


def _self_test_cases() -> list[tuple[str, Callable[[], bool]]]:
    en = {"normalisation": {"en": "standard"}}
    rows = [{"ref": "turn left now", "hyp": "turn right now", "slices": {"accent": "us"}},
            {"ref": "go home", "hyp": "go home", "slices": {"accent": "indian"}}]

    def run(config: dict[str, Any], rows_: list[dict[str, Any]] = rows) -> dict[str, Any]:
        cfg = parse_config(config, "<self-test>")
        pairs = [pair_parser(cfg.default_lang)(r, n) for n, r in enumerate(rows_, 1)]
        return evaluate_pairs(pairs, cfg, DEFAULT_MAX_CHARS, "<self-test>", None)

    def ids(config: dict[str, Any], rows_: list[dict[str, Any]] = rows) -> set[str]:
        return {f["id"] for f in run(config, rows_)["findings"] if f["severity"] == "FAIL"}

    def shown(text: str, direction: str = "auto") -> set[tuple[str, str]]:
        return {(cid, sev) for cid, sev, _, _ in check_display(text, direction)}

    def latency(budget: dict[str, Any]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
        turns = [Turn(n, {"end": 0.0, "audio": float(n)}) for n in range(1, 21)]
        return evaluate_latency(turns, _latency({"marks": ["end", "audio"], "budget_ms": budget}, "<self-test>"), "t")

    claim = {"slice": "overall", "metric": "wer", "value": 0.2}
    english = normalise("Um, I'd like Twenty-Five apples.", standard("en"))
    return [
        ("English standard profile", lambda: english == "i would like 2 5 apples"),
        ("Arabic diacritics removed, not spaced", lambda: normalise("كَتَبَ", {"strip_diacritics": True}) == "كتب"),
        ("pooled English WER", lambda: abs(run(en)["overall"]["wer"] - 0.2) < FLOAT_SLACK),
        ("clean config passes", lambda: not run(en)["findings"]),
        ("VOI-01 no normalisation", lambda: "VOI-01" in ids({})),
        ("VOI-01 language without a profile", lambda: "VOI-01" in ids(en, rows + [{"ref": "a", "hyp": "a", "lang": "fr"}])),
        ("VOI-02 claim without normalisation", lambda: "VOI-02" in ids({**en, "reported": [claim]})),
        ("VOI-03 claim mismatch", lambda: "VOI-03" in ids({**en, "reported": [dict(claim, value=0.4, normalisation="v1")]})),
        ("VOI-04 missing slice", lambda: "VOI-04" in ids({**en, "required_slices": {"accent": ["nigerian"]}})),
        ("VOI-05 over the limit", lambda: "VOI-05" in ids({**en, "limits": {"max_wer": 0.1}})),
        ("VOI-06 unclosed isolate", lambda: ("VOI-06", "FAIL") in shown("\u2067مر")),
        ("VOI-07 reversed digit groups", lambda: shown("رقمي 050 123 4567") == {("VOI-07", "FAIL")}),
        ("VOI-08 auto from an English first word", lambda: shown("OK شكرا جزيلا لك") == {("VOI-08", "WARN")}),
        ("English display not read", lambda: not run(en, [{"ref": "a", "hyp": "a", "display": "Call 050 123 \u2067"}])["findings"]),
        ("VOI-09 nearest-rank p95", lambda: latency({})[0]["stages"]["total"]["percentiles"]["p95"] == 19),
        ("VOI-09 over the budget", lambda: [f["id"] for f in latency({"audio": {"p95": 18}})[1]] == ["VOI-09"]),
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


class _Parser(argparse.ArgumentParser):
    def error(self, message: str) -> Any:
        sys.stderr.write(f"{TOOL}: {visible(message)}\n")
        raise SystemExit(EXIT_ERROR)


def build_parser() -> argparse.ArgumentParser:
    parser = _Parser(prog=TOOL, description=f"Score speech recognition output per language and check a voice "
                     f"latency budget ({CHECK_RANGE}).")
    parser.add_argument("pairs", nargs="?", metavar="PAIRS", help="JSON Lines: one object per line with ref, hyp, "
                        "and optional id, lang, slices, display, display_dir.")
    parser.add_argument("--config", metavar="CONFIG", help="JSON: default_lang, normalisation, required_slices, "
                        "min_utterances, limits, slice_limits, reported, tolerance, latency.")
    parser.add_argument("--turns", metavar="TURNS", help="JSON Lines: one object per turn with marks "
                        "(mark: milliseconds); needs a latency object in the config.")
    parser.add_argument("--json", action="store_true", help="Print one JSON report.")
    parser.add_argument("--strict", action="store_true", help="Fail on warnings too.")
    parser.add_argument("--max-chars", type=int, default=DEFAULT_MAX_CHARS,
                        help=f"Longest normalised text to score (default {DEFAULT_MAX_CHARS}).")
    parser.add_argument("--self-test", action="store_true", help="Run the built-in cases; print one count line.")
    return parser


def run(args: argparse.Namespace) -> tuple[dict[str, Any], dict[str, Any]]:
    if not args.pairs and not args.turns:
        raise InputError("give a pairs file (JSON Lines), a --turns file, or --self-test")
    if args.max_chars < 1:
        raise InputError("--max-chars must be at least 1")
    paths = {key: Path(value).as_posix() if value else None
             for key, value in (("file", args.pairs), ("turns", args.turns), ("config", args.config))}
    cfg = Config() if not args.config else parse_config(
        parse_json(read_text(Path(args.config), "config file"), paths["config"]), paths["config"])
    if args.turns and cfg.latency is None:
        raise InputError('--turns needs a "latency" object in --config, with the marks in their order')
    result: dict[str, Any] = {"default_lang": cfg.default_lang, "normalisation": declared(cfg), "overall": None,
                              "slices": {}, "latency": None, "findings": [], "not_run": []}
    if args.pairs:
        pairs = read_lines(Path(args.pairs), "pairs file", pair_parser(cfg.default_lang))
        result.update(evaluate_pairs(pairs, cfg, args.max_chars, paths["file"], paths["config"]))
    else:
        result["not_run"].append("VOI-01 to VOI-08: no pairs file")
    if args.turns:
        turns = read_lines(Path(args.turns), "turns file", parse_turn)
        result["latency"], found = evaluate_latency(turns, cfg.latency, paths["turns"])
        result["findings"] = result["findings"] + found
    else:
        result["not_run"].append("VOI-09: no --turns file")
    return paths, result


def main(argv: list[str] | None = None) -> int:
    for stream in (sys.stdout, sys.stderr):  # a cp1252 console cannot print Arabic otherwise
        with contextlib.suppress(AttributeError, OSError, ValueError):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")
    args = build_parser().parse_args(argv)
    if args.self_test:
        return run_self_test()
    try:
        paths, result = run(args)
    except InputError as exc:
        sys.stderr.write(f"{TOOL}: {visible(str(exc))}\n")
        return EXIT_ERROR
    failed = sum(1 for f in result["findings"] if f["severity"] == "FAIL")
    warnings = sum(1 for f in result["findings"] if f["severity"] == "WARN")
    if args.json:
        print(json.dumps({**paths, **result, "failed": failed, "warnings": warnings}, ensure_ascii=False, indent=2,
                         allow_nan=False))
    else:
        print_text(result, paths["file"] or paths["turns"], failed, warnings, args.strict)
    return EXIT_FAIL if failed or (args.strict and warnings) else EXIT_OK


if __name__ == "__main__":
    try:
        CODE = main()
    except Exception as _exc:  # fail closed: one clean line, never a traceback
        sys.stderr.write(f"{TOOL}: internal error: {type(_exc).__name__}: {visible(str(_exc))}\n")
        CODE = EXIT_ERROR
    raise SystemExit(CODE)
