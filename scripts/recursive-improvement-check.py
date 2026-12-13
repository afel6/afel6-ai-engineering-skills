#!/usr/bin/env python3
"""Validate a recursive self-grading harness improvement loop run record.

Checks (RIL-01 through RIL-06):
    RIL-01  Scoring set frozen before round 1 with 64-hex SHA-256 and disjoint
            edit_ids, select_ids, and holdout_ids (select_ids non-empty).
    RIL-02  Every candidate patch targets an allowlisted path on editable_surface
            with no path escape ('..', leading '/', drive prefix) and no reserved
            runner file (read_doc.py, pack.py, unpack.py, in any letter case).
    RIL-03  Every round stages edits in a staging_dir distinct from
            live_harness_dir (compared without case; neither may sit inside
            the other) with a 64-hex base_snapshot_sha256; every candidate
            records a 64-hex staged_sha256, reversible=true, and
            restored_to_base=true when not promoted (and not true when promoted).
    RIL-04  Every candidate is scored on every item in select_ids; at most one
            candidate per round is promoted, and only when score strictly exceeds
            base_score + min_margin and no other candidate of the round scored
            higher; ties and regressions keep the incumbent (kept_base, a
            boolean, is true exactly when no candidate is promoted). The
            incumbent carries over: after a round promotes a candidate, a
            later round's winner must beat that score too, whatever
            base_score it records; round numbers run 1, 2, 3 in order.
    RIL-05  No candidate (its patches or any other field), round field or
            experience note contains grader-verdict leakage
            markers (RUBRICS.json, reference_answer.txt, grader_verdict,
            ground_truth_score); spent must not exceed budget_ceiling (WARN if
            budget_ceiling is omitted).
    RIL-06  holdout_ids must be non-empty and final_eval must be present;
            holdout_read_during_search must be false, item_count must equal
            len(holdout_ids), and baseline_score and winner_score must be
            numeric. A winner that scores below the baseline on the holdout
            is not flagged: that is a result to read, not a format error.

Usage:
    python recursive-improvement-check.py path/to/run.json
    python recursive-improvement-check.py path/to/run_dir --strict --json
    python recursive-improvement-check.py --self-test

Exit codes:
    0  No failing checks (and no warnings under --strict).
    1  One or more checks failed (or warnings under --strict).
    2  Usage error, unreadable/malformed input, or an internal error (one
       clean line, no traceback). A UTF-8 byte-order mark is accepted.

Standard library only. Python 3.10+.
"""
from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path, PurePosixPath
from typing import Any

HEX64_RE = re.compile(r"^[0-9a-fA-F]{64}$")
RESERVED_FILES = frozenset({"read_doc.py", "pack.py", "unpack.py"})
LEAK_MARKERS = (
    "rubrics.json",
    "reference_answer.txt",
    "grader_verdict",
    "ground_truth_score",
)
MAX_JSON_DEPTH = 64


def _is_number(value: Any) -> bool:
    """A finite number. A whole number too large for a float (hundreds of
    digits) is not one: no score, margin or budget is that large, and
    arithmetic on it would overflow."""
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return False
    try:
        return math.isfinite(value)
    except OverflowError:
        return False


def _norm_id(value: str) -> str:
    """Item IDs are compared without case and outer spaces."""
    return value.strip().casefold()


def _is_hex64(value: Any) -> bool:
    return isinstance(value, str) and bool(HEX64_RE.fullmatch(value))


def _norm_posix(path_text: str) -> str | None:
    """Normalise a relative path using '/'. Returns None if unsafe/escaping."""
    if not isinstance(path_text, str) or not path_text.strip():
        return None
    raw = path_text.strip().replace("\\", "/")
    if raw.startswith("/") or ":" in raw.split("/")[0]:
        return None
    parts = [p for p in raw.split("/") if p not in ("", ".")]
    if not parts or any(p == ".." for p in parts):
        return None
    return PurePosixPath(*parts).as_posix()


def _check_depth(obj: Any, depth: int = 0) -> None:
    if depth > MAX_JSON_DEPTH:
        raise ValueError(f"JSON nesting exceeds maximum depth of {MAX_JSON_DEPTH}")
    if isinstance(obj, dict):
        for v in obj.values():
            _check_depth(v, depth + 1)
    elif isinstance(obj, list):
        for v in obj:
            _check_depth(v, depth + 1)


def _add(
    findings: list[dict[str, Any]],
    cid: str,
    severity: str,
    rel_file: str,
    message: str,
    evidence: str,
    remediation: str,
) -> None:
    findings.append(
        {
            "id": cid,
            "severity": severity,
            "file": rel_file,
            "line": 0,
            "message": message,
            "evidence": evidence,
            "remediation": remediation,
        }
    )


def validate_record(record: Any, rel_file: str) -> list[dict[str, Any]]:
    """Validate a parsed recursive improvement loop run record dict. Returns shared-format findings."""
    findings: list[dict[str, Any]] = []
    if not isinstance(record, dict):
        _add(
            findings,
            "RIL-01",
            "FAIL",
            rel_file,
            "run record root must be a JSON object",
            type(record).__name__,
            "Write the run record as a top-level JSON object matching references/run-schema.md.",
        )
        return findings

    # --- RIL-01: Frozen disjoint scoring set ---
    ss = record.get("scoring_set")
    select_ids: list[str] = []
    holdout_ids: list[str] = []
    if not isinstance(ss, dict):
        _add(
            findings,
            "RIL-01",
            "FAIL",
            rel_file,
            "scoring_set is missing or not an object",
            "scoring_set",
            "Freeze the scoring set before round 1 and record its path, sha256, and disjoint splits.",
        )
    else:
        if not isinstance(ss.get("path"), str) or not ss["path"].strip():
            _add(
                findings,
                "RIL-01",
                "FAIL",
                rel_file,
                "scoring_set.path is missing or empty",
                "scoring_set.path",
                "Record the relative path of the frozen scoring set file.",
            )
        if not _is_hex64(ss.get("sha256")):
            _add(
                findings,
                "RIL-01",
                "FAIL",
                rel_file,
                "scoring_set.sha256 must be a 64-character hex SHA-256 digest",
                str(ss.get("sha256")),
                "Hash the frozen scoring set before round 1 and record its 64-char SHA-256.",
            )
        if ss.get("frozen_before_round_1") is not True:
            _add(
                findings,
                "RIL-01",
                "FAIL",
                rel_file,
                "scoring_set.frozen_before_round_1 must be true",
                str(ss.get("frozen_before_round_1")),
                "Freeze the scoring set before proposing any edit and set frozen_before_round_1 to true.",
            )
        splits: dict[str, list[str]] = {}
        for key in ("edit_ids", "select_ids", "holdout_ids"):
            val = ss.get(key)
            if not isinstance(val, list) or not all(isinstance(x, str) and x.strip() for x in val):
                _add(
                    findings,
                    "RIL-01",
                    "FAIL",
                    rel_file,
                    f"scoring_set.{key} must be a list of non-empty item IDs",
                    f"scoring_set.{key}",
                    f"Record non-empty string IDs in scoring_set.{key}.",
                )
                splits[key] = []
            else:
                splits[key] = val
        select_ids = splits["select_ids"]
        holdout_ids = splits["holdout_ids"]
        if not select_ids:
            _add(
                findings,
                "RIL-01",
                "FAIL",
                rel_file,
                "scoring_set.select_ids must be non-empty",
                "scoring_set.select_ids=[]",
                "Include at least one selection item ID in scoring_set.select_ids.",
            )
        for key in ("edit_ids", "select_ids", "holdout_ids"):
            seen: set[str] = set()
            repeated = sorted({_norm_id(x) for x in splits[key] if _norm_id(x) in seen or seen.add(_norm_id(x))})
            if repeated:
                _add(
                    findings,
                    "RIL-01",
                    "FAIL",
                    rel_file,
                    f"scoring_set.{key} repeats {len(repeated)} ID(s) - a repeated item is counted more than once",
                    ", ".join(repeated[:5]),
                    f"List each item once in scoring_set.{key} (IDs are compared without case or outer spaces).",
                )
        for a, b in (("edit_ids", "select_ids"), ("edit_ids", "holdout_ids"), ("select_ids", "holdout_ids")):
            overlap = sorted({_norm_id(x) for x in splits[a]} & {_norm_id(x) for x in splits[b]})
            if overlap:
                _add(
                    findings,
                    "RIL-01",
                    "FAIL",
                    rel_file,
                    f"scoring_set.{a} and {b} overlap ({len(overlap)} shared ID(s))",
                    ", ".join(overlap[:5]),
                    "Keep edit_ids, select_ids, and holdout_ids strictly disjoint.",
                )

    # --- Editable surface allowlist ---
    raw_surface = record.get("editable_surface")
    allowed_surface: set[str] = set()
    if not isinstance(raw_surface, list) or not raw_surface:
        _add(
            findings,
            "RIL-02",
            "FAIL",
            rel_file,
            "editable_surface must be a non-empty list of allowed relative paths",
            "editable_surface",
            "Declare the allowlisted harness component paths in editable_surface.",
        )
    else:
        for item in raw_surface:
            norm = _norm_posix(item) if isinstance(item, str) else None
            if norm is None:
                _add(
                    findings,
                    "RIL-02",
                    "FAIL",
                    rel_file,
                    f"editable_surface contains an invalid or escaping path: {item!r}",
                    str(item),
                    "Use clean relative POSIX paths inside the harness tree.",
                )
            else:
                allowed_surface.add(norm)

    live_dir_raw = record.get("live_harness_dir")
    live_dir = _norm_posix(live_dir_raw) if isinstance(live_dir_raw, str) else None
    if live_dir is None:
        _add(
            findings,
            "RIL-03",
            "FAIL",
            rel_file,
            "live_harness_dir must be a clean relative path",
            str(live_dir_raw),
            "Record the live_harness_dir so staging isolation can be verified.",
        )

    # --- Budget ceiling (RIL-05) ---
    ceiling = record.get("budget_ceiling")
    spent = record.get("spent")
    if ceiling is None:
        _add(
            findings,
            "RIL-05",
            "WARN",
            rel_file,
            "budget_ceiling is not set on the run record",
            "budget_ceiling=null",
            "Pre-register a numeric budget_ceiling and record spent before running the loop.",
        )
    elif not _is_number(ceiling) or ceiling <= 0:
        _add(
            findings,
            "RIL-05",
            "FAIL",
            rel_file,
            "budget_ceiling must be a positive number",
            str(ceiling),
            "Set budget_ceiling to a positive number in tokens or currency.",
        )
    elif not _is_number(spent) or spent < 0:
        _add(
            findings,
            "RIL-05",
            "FAIL",
            rel_file,
            "spent must be a non-negative number when budget_ceiling is set",
            str(spent),
            "Record total spent (editor + scoring runs) as a non-negative number.",
        )
    elif spent > ceiling:
        _add(
            findings,
            "RIL-05",
            "FAIL",
            rel_file,
            f"spent ({spent}) exceeds budget_ceiling ({ceiling})",
            f"spent={spent} > budget_ceiling={ceiling}",
            "Stop the loop before a round that would exceed budget_ceiling.",
        )

    # --- Rounds: RIL-02, RIL-03, RIL-04, RIL-05 ---
    rounds = record.get("rounds")
    if not isinstance(rounds, list) or not rounds:
        _add(
            findings,
            "RIL-04",
            "FAIL",
            rel_file,
            "rounds must be a non-empty list",
            "rounds",
            "Record at least one improvement round with base_score and candidates.",
        )
    else:
        # The incumbent carries over: once a round promotes a candidate, the
        # next round must beat that candidate's score, whatever base_score
        # the next round records.
        incumbent: float | None = None
        prev_round_no: int | None = None
        for r_idx, rnd in enumerate(rounds, start=1):
            if not isinstance(rnd, dict):
                _add(
                    findings,
                    "RIL-04",
                    "FAIL",
                    rel_file,
                    f"rounds[{r_idx - 1}] must be an object",
                    f"rounds[{r_idx - 1}]",
                    "Represent each round as a JSON object.",
                )
                continue
            r_label = f"round {rnd.get('round', r_idx)}"
            round_no = rnd.get("round")
            if isinstance(round_no, int) and not isinstance(round_no, bool):
                if prev_round_no is not None and round_no != prev_round_no + 1:
                    _add(
                        findings,
                        "RIL-04",
                        "FAIL",
                        rel_file,
                        f"{r_label}: round numbers must run 1, 2, 3 ... without repeats or gaps (previous round {prev_round_no})",
                        f"round={round_no}",
                        "Number the rounds in the order they ran, each once.",
                    )
                prev_round_no = round_no

            # RIL-03: reversible staging
            stage_dir = _norm_posix(rnd.get("staging_dir", "")) if isinstance(rnd.get("staging_dir"), str) else None
            if stage_dir is None:
                _add(
                    findings,
                    "RIL-03",
                    "FAIL",
                    rel_file,
                    f"{r_label}: staging_dir is missing or unsafe",
                    str(rnd.get("staging_dir")),
                    "Stage each round's edits in a dedicated relative staging_dir.",
                )
            elif live_dir is not None and stage_dir.casefold() == live_dir.casefold():
                _add(
                    findings,
                    "RIL-03",
                    "FAIL",
                    rel_file,
                    f"{r_label}: staging_dir equals live_harness_dir (in-place mutation)",
                    f"staging_dir={stage_dir}",
                    "Never edit live_harness_dir in place; stage patches in a separate staging_dir.",
                )
            elif live_dir is not None and (
                (stage_dir.casefold() + "/").startswith(live_dir.casefold() + "/")
                or (live_dir.casefold() + "/").startswith(stage_dir.casefold() + "/")
            ):
                _add(
                    findings,
                    "RIL-03",
                    "FAIL",
                    rel_file,
                    f"{r_label}: staging_dir and live_harness_dir are nested (one holds the other), so staging is not isolated",
                    f"staging_dir={stage_dir}, live_harness_dir={live_dir}",
                    "Stage in a folder that is neither inside live_harness_dir nor a parent of it.",
                )
            if not _is_hex64(rnd.get("base_snapshot_sha256")):
                _add(
                    findings,
                    "RIL-03",
                    "FAIL",
                    rel_file,
                    f"{r_label}: base_snapshot_sha256 must be a 64-character hex digest",
                    str(rnd.get("base_snapshot_sha256")),
                    "Snapshot and hash the base harness before applying candidate patches.",
                )

            base_score = rnd.get("base_score")
            if not _is_number(base_score):
                _add(
                    findings,
                    "RIL-04",
                    "FAIL",
                    rel_file,
                    f"{r_label}: base_score must be a number",
                    str(base_score),
                    "Score the unchanged incumbent harness on select_ids and record base_score.",
                )
            min_margin = rnd.get("min_margin", 0.0)
            if not _is_number(min_margin) or min_margin < 0:
                _add(
                    findings,
                    "RIL-04",
                    "FAIL",
                    rel_file,
                    f"{r_label}: min_margin must be a non-negative number",
                    str(min_margin),
                    "Set min_margin to 0 or a positive promotion threshold.",
                )
                min_margin = 0.0

            bar_score = base_score
            if incumbent is not None and _is_number(base_score) and incumbent > base_score:
                bar_score = incumbent
            candidates = rnd.get("candidates")
            if not isinstance(candidates, list) or not candidates:
                _add(
                    findings,
                    "RIL-04",
                    "FAIL",
                    rel_file,
                    f"{r_label}: candidates must be a non-empty list",
                    f"{r_label}.candidates",
                    "Record each proposed candidate in candidates.",
                )
                continue

            promoted_ids: list[str] = []
            round_scores: list[tuple[str, Any, bool]] = []
            for c_idx, cand in enumerate(candidates):
                if not isinstance(cand, dict):
                    _add(
                        findings,
                        "RIL-04",
                        "FAIL",
                        rel_file,
                        f"{r_label}: candidates[{c_idx}] must be an object",
                        f"{r_label}.candidates[{c_idx}]",
                        "Represent each candidate as a JSON object.",
                    )
                    continue
                cid_label = str(cand.get("id", f"cand-{c_idx}"))

                # RIL-02: deterministic patches on editable_surface
                patches = cand.get("patches")
                if not isinstance(patches, list) or not patches:
                    _add(
                        findings,
                        "RIL-02",
                        "FAIL",
                        rel_file,
                        f"{r_label} candidate '{cid_label}': patches must be a non-empty list",
                        f"{cid_label}.patches",
                        "Record every deterministic state patch proposed for the candidate.",
                    )
                else:
                    for p_idx, patch in enumerate(patches):
                        if not isinstance(patch, dict):
                            _add(
                                findings,
                                "RIL-02",
                                "FAIL",
                                rel_file,
                                f"{r_label} candidate '{cid_label}': patches[{p_idx}] must be an object",
                                str(patch),
                                "Represent each patch as an object with op and path.",
                            )
                            continue
                        p_raw = patch.get("path")
                        p_norm = _norm_posix(p_raw) if isinstance(p_raw, str) else None
                        if p_norm is None:
                            _add(
                                findings,
                                "RIL-02",
                                "FAIL",
                                rel_file,
                                f"{r_label} candidate '{cid_label}': unsafe or escaping patch path {p_raw!r}",
                                str(p_raw),
                                "Patch paths must be relative POSIX paths with no '..' or leading '/'.",
                            )
                        else:
                            if PurePosixPath(p_norm).name.casefold() in RESERVED_FILES:
                                _add(
                                    findings,
                                    "RIL-02",
                                    "FAIL",
                                    rel_file,
                                    f"{r_label} candidate '{cid_label}': patch targets reserved runner file '{p_norm}'",
                                    p_norm,
                                    "Never overwrite reserved runner scripts (read_doc.py, pack.py, unpack.py).",
                                )
                            elif allowed_surface and p_norm not in allowed_surface:
                                _add(
                                    findings,
                                    "RIL-02",
                                    "FAIL",
                                    rel_file,
                                    f"{r_label} candidate '{cid_label}': patch path '{p_norm}' is outside editable_surface",
                                    p_norm,
                                    "Restrict candidate edits strictly to paths declared in editable_surface.",
                                )
                        # RIL-05: leak markers in patch payload
                        patch_blob = json.dumps(patch, ensure_ascii=False).lower()
                        for marker in LEAK_MARKERS:
                            if marker in patch_blob:
                                _add(
                                    findings,
                                    "RIL-05",
                                    "FAIL",
                                    rel_file,
                                    f"{r_label} candidate '{cid_label}': patch references grader-leak marker '{marker}'",
                                    marker,
                                    "Keep grader verdicts, rubrics, and reference answers out of candidate patches.",
                                )

                # RIL-05: leak markers in any other field of the candidate
                # (a rationale, a note) - the editor saw what the field names.
                other_blob = json.dumps({k: v for k, v in cand.items() if k != "patches"}, ensure_ascii=False).lower()
                for marker in LEAK_MARKERS:
                    if marker in other_blob:
                        _add(
                            findings,
                            "RIL-05",
                            "FAIL",
                            rel_file,
                            f"{r_label} candidate '{cid_label}': a field outside its patches references grader-leak marker '{marker}'",
                            marker,
                            "Keep grader verdicts, rubrics, and reference answers out of everything the editor reads or writes.",
                        )

                # RIL-03: candidate staging hash & reversibility
                if not _is_hex64(cand.get("staged_sha256")):
                    _add(
                        findings,
                        "RIL-03",
                        "FAIL",
                        rel_file,
                        f"{r_label} candidate '{cid_label}': staged_sha256 must be a 64-character hex digest",
                        str(cand.get("staged_sha256")),
                        "Hash the staged candidate tree before scoring.",
                    )
                if cand.get("reversible") is not True:
                    _add(
                        findings,
                        "RIL-03",
                        "FAIL",
                        rel_file,
                        f"{r_label} candidate '{cid_label}': reversible must be true",
                        str(cand.get("reversible")),
                        "Stage candidate patches so any rejected candidate can be reverted cleanly.",
                    )

                promoted = cand.get("promoted")
                if not isinstance(promoted, bool):
                    _add(
                        findings,
                        "RIL-04",
                        "FAIL",
                        rel_file,
                        f"{r_label} candidate '{cid_label}': promoted must be a boolean",
                        str(promoted),
                        "Record promoted as true or false on every candidate.",
                    )
                    promoted = False
                if promoted and cand.get("restored_to_base") is True:
                    _add(
                        findings,
                        "RIL-03",
                        "FAIL",
                        rel_file,
                        f"{r_label} candidate '{cid_label}': promoted but restored_to_base is true - it cannot be both kept and reverted",
                        "promoted=true, restored_to_base=true",
                        "Record restored_to_base=false on the promoted candidate, or promoted=false if it was reverted.",
                    )
                if not promoted and cand.get("restored_to_base") is not True:
                    _add(
                        findings,
                        "RIL-03",
                        "FAIL",
                        rel_file,
                        f"{r_label} candidate '{cid_label}': rejected candidate must set restored_to_base=true",
                        str(cand.get("restored_to_base")),
                        "Revert rejected candidate staging back to base_snapshot_sha256 and record restored_to_base=true.",
                    )

                # RIL-04: scoring and winner-only promotion
                scored_count = cand.get("scored_count")
                if isinstance(scored_count, bool) or not isinstance(scored_count, int) or (
                    select_ids and scored_count != len(select_ids)
                ):
                    _add(
                        findings,
                        "RIL-04",
                        "FAIL",
                        rel_file,
                        f"{r_label} candidate '{cid_label}': scored_count ({scored_count}) != len(select_ids) ({len(select_ids)})",
                        f"scored_count={scored_count}",
                        "Score every candidate on the full selection set (select_ids).",
                    )
                score = cand.get("score")
                if not _is_number(score):
                    _add(
                        findings,
                        "RIL-04",
                        "FAIL",
                        rel_file,
                        f"{r_label} candidate '{cid_label}': score must be numeric",
                        str(score),
                        "Record a numeric selection-set score for every candidate.",
                    )
                else:
                    round_scores.append((cid_label, score, promoted))
                if _is_number(score) and promoted:
                    promoted_ids.append(cid_label)
                    if _is_number(base_score) and not (score > bar_score + min_margin):
                        bar_name = "base_score" if bar_score == base_score else "the incumbent promoted in an earlier round"
                        _add(
                            findings,
                            "RIL-04",
                            "FAIL",
                            rel_file,
                            f"{r_label} candidate '{cid_label}': promoted with score {score} <= {bar_name} + min_margin ({bar_score + min_margin})",
                            f"score={score}, base_score={base_score}, incumbent={incumbent}, min_margin={min_margin}",
                            "Promote a candidate only when it strictly beats base_score + min_margin; keep the incumbent on ties or regressions.",
                        )

            if len(promoted_ids) > 1:
                _add(
                    findings,
                    "RIL-04",
                    "FAIL",
                    rel_file,
                    f"{r_label}: {len(promoted_ids)} candidates promoted (at most 1 allowed)",
                    ", ".join(promoted_ids),
                    "Keep only the single winning candidate per round.",
                )
            if len(promoted_ids) == 1:
                winner_score = next(s for c, s, p in round_scores if p)
                better = [c for c, s, p in round_scores if not p and s > winner_score]
                if better:
                    _add(
                        findings,
                        "RIL-04",
                        "FAIL",
                        rel_file,
                        f"{r_label}: candidate '{promoted_ids[0]}' is promoted but '{better[0]}' scored higher on the same selection set",
                        f"promoted={promoted_ids[0]} ({winner_score}), higher={', '.join(better)}",
                        "Promote the round's best-scoring candidate, or record why the higher score is void and re-score.",
                    )
            if len(promoted_ids) == 1:
                incumbent = next(s for c, s, p in round_scores if p)
            elif _is_number(base_score) and (incumbent is None or base_score > incumbent):
                incumbent = base_score
            if "kept_base" in rnd and not isinstance(rnd.get("kept_base"), bool):
                _add(
                    findings,
                    "RIL-04",
                    "FAIL",
                    rel_file,
                    f"{r_label}: kept_base must be a boolean",
                    str(rnd.get("kept_base")),
                    "Record kept_base as true or false, not as text or a number.",
                )
            if promoted_ids and rnd.get("kept_base") is True:
                _add(
                    findings,
                    "RIL-04",
                    "FAIL",
                    rel_file,
                    f"{r_label}: a candidate is promoted but kept_base is true - the round cannot do both",
                    f"promoted={', '.join(promoted_ids)}, kept_base=true",
                    "Set kept_base=false when a candidate is promoted, or promoted=false when the incumbent was kept.",
                )
            if not promoted_ids and rnd.get("kept_base") is not True:
                _add(
                    findings,
                    "RIL-04",
                    "FAIL",
                    rel_file,
                    f"{r_label}: no candidate promoted but kept_base is not true",
                    str(rnd.get("kept_base")),
                    "When no candidate beats the incumbent, set kept_base=true.",
                )

            # RIL-05: leak markers in the round's own fields (notes and the like)
            round_blob = json.dumps({k: v for k, v in rnd.items() if k not in ("candidates", "experience")},
                                    ensure_ascii=False).lower()
            for marker in LEAK_MARKERS:
                if marker in round_blob:
                    _add(
                        findings,
                        "RIL-05",
                        "FAIL",
                        rel_file,
                        f"{r_label}: a field of the round references grader-leak marker '{marker}'",
                        marker,
                        "Keep grader verdicts, rubrics, and reference answers out of everything the editor reads or writes.",
                    )

            # RIL-05: experience note leak check
            exp = rnd.get("experience")
            if exp is not None:
                exp_blob = json.dumps(exp, ensure_ascii=False).lower()
                for marker in LEAK_MARKERS:
                    if marker in exp_blob:
                        _add(
                            findings,
                            "RIL-05",
                            "FAIL",
                            rel_file,
                            f"{r_label}: experience note references grader-leak marker '{marker}'",
                            marker,
                            "Write lessons from behavioural contrasts only, never from grader verdicts or rubrics.",
                        )

    # --- RIL-06: Holdout evaluation untouched during search ---
    final_eval = record.get("final_eval")
    if not holdout_ids:
        _add(
            findings,
            "RIL-06",
            "FAIL",
            rel_file,
            "scoring_set.holdout_ids is empty - a held-out evaluation split is required",
            "holdout_ids=[]",
            "Freeze a non-empty disjoint holdout_ids split before running the improvement loop.",
        )
    if final_eval is None:
        _add(
            findings,
            "RIL-06",
            "FAIL",
            rel_file,
            "final_eval is missing - the winner must be evaluated on the untouched holdout split",
            "final_eval=None",
            "Evaluate baseline and winner once on holdout_ids and record final_eval.",
        )
    elif final_eval is not None:
        if not isinstance(final_eval, dict):
            _add(
                findings,
                "RIL-06",
                "FAIL",
                rel_file,
                "final_eval must be a JSON object",
                type(final_eval).__name__,
                "Record holdout_read_during_search, item_count, baseline_score, and winner_score in final_eval.",
            )
        else:
            if final_eval.get("holdout_read_during_search") is not False:
                _add(
                    findings,
                    "RIL-06",
                    "FAIL",
                    rel_file,
                    "final_eval.holdout_read_during_search must be false",
                    str(final_eval.get("holdout_read_during_search")),
                    "Never inspect holdout_ids during editing or selection.",
                )
            ic = final_eval.get("item_count")
            if isinstance(ic, bool) or not isinstance(ic, int) or (holdout_ids and ic != len(holdout_ids)):
                _add(
                    findings,
                    "RIL-06",
                    "FAIL",
                    rel_file,
                    f"final_eval.item_count ({ic}) != len(holdout_ids) ({len(holdout_ids)})",
                    f"item_count={ic}",
                    "Evaluate both baseline and winner on every item in holdout_ids.",
                )
            for key in ("baseline_score", "winner_score"):
                if not _is_number(final_eval.get(key)):
                    _add(
                        findings,
                        "RIL-06",
                        "FAIL",
                        rel_file,
                        f"final_eval.{key} must be numeric",
                        str(final_eval.get(key)),
                        f"Report numeric {key} on holdout_ids.",
                    )

    return findings


def _resolve_target(target_arg: str) -> tuple[Path, str]:
    """Resolve target file against its own scan root (never os.getcwd() relative)."""
    raw = Path(target_arg).resolve()
    if raw.is_dir():
        candidate = raw / "run.json"
        if not candidate.is_file():
            raise FileNotFoundError(f"no run.json found in directory {raw.as_posix()}")
        return candidate, candidate.relative_to(raw).as_posix()
    if not raw.is_file():
        raise FileNotFoundError(f"run record not found: {raw.as_posix()}")
    return raw, raw.name


def _no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    """A key written twice in one object is refused: json keeps the last
    one, so the first (a holdout_read_during_search of true) would vanish."""
    out: dict[str, Any] = {}
    for key, value in pairs:
        if key in out:
            raise ValueError(f"key {key!r} is written twice in one object; keep one")
        out[key] = value
    return out


def _load_json_strict(path: Path) -> Any:
    raw = path.read_bytes()
    text = raw.decode("utf-8-sig")  # a UTF-8 byte-order mark from a Windows editor is accepted
    obj = json.loads(text, object_pairs_hook=_no_duplicate_keys)
    _check_depth(obj)
    return obj


def _self_test() -> int:
    good = {
        "run_id": "self-test-ok",
        "mode": "parallel",
        "k": 1,
        "live_harness_dir": "harness/live",
        "editable_surface": ["systemprompt.md", "scripts_dir/summarize.py"],
        "budget_ceiling": 2.0,
        "spent": 0.5,
        "scoring_set": {
            "path": "splits/demo.json",
            "sha256": "a" * 64,
            "frozen_before_round_1": True,
            "edit_ids": ["e1"],
            "select_ids": ["s1", "s2"],
            "holdout_ids": ["h1", "h2"],
        },
        "rounds": [
            {
                "round": 1,
                "staging_dir": "runs/demo/stage-r1",
                "base_snapshot_sha256": "b" * 64,
                "base_score": 0.5,
                "min_margin": 0.05,
                "kept_base": False,
                "candidates": [
                    {
                        "id": "inv1",
                        "patches": [{"op": "replace", "path": "scripts_dir/summarize.py"}],
                        "staged_sha256": "c" * 64,
                        "reversible": True,
                        "restored_to_base": False,
                        "scored_count": 2,
                        "score": 1.0,
                        "promoted": True,
                    }
                ],
                "experience": {"cue": "signed amounts", "lesson": "keep negatives", "evidence": "s1, s2"},
            }
        ],
        "final_eval": {
            "holdout_read_during_search": False,
            "item_count": 2,
            "baseline_score": 0.5,
            "winner_score": 1.0,
        },
    }
    bad = json.loads(json.dumps(good))
    bad["scoring_set"]["select_ids"] = ["e1", "s2"]  # overlaps edit_ids -> RIL-01
    bad["rounds"][0]["staging_dir"] = "harness/live"  # equals live_harness_dir -> RIL-03
    bad["rounds"][0]["candidates"][0]["patches"][0]["path"] = "../escape.py"  # RIL-02
    bad["rounds"][0]["candidates"][0]["score"] = 0.5  # tie promoted -> RIL-04
    bad["rounds"][0]["experience"]["lesson"] = "read RUBRICS.json"  # RIL-05
    bad["final_eval"]["holdout_read_during_search"] = True  # RIL-06

    good_findings = validate_record(good, "self-test-good.json")
    bad_findings = validate_record(bad, "self-test-bad.json")
    bad_ids = {f["id"] for f in bad_findings}
    expected_bad = {"RIL-01", "RIL-02", "RIL-03", "RIL-04", "RIL-05", "RIL-06"}
    if good_findings or bad_ids != expected_bad:
        print(
            f"recursive-improvement-check.py: self-test failed (good={len(good_findings)}, bad_ids={sorted(bad_ids)})",
            file=sys.stderr,
        )
        return 2
    print("recursive-improvement-check.py: self-test OK (6/6 rules verified)")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="recursive-improvement-check.py",
        description="Validate a recursive self-grading harness improvement loop run record.",
    )
    parser.add_argument("target", nargs="?", help="Path to run.json or a directory containing run.json")
    parser.add_argument("--json", action="store_true", help="Emit findings as JSON")
    parser.add_argument("--strict", action="store_true", help="Treat WARN findings as failures")
    parser.add_argument("--self-test", action="store_true", help="Run built-in verification fixtures and exit")
    args = parser.parse_args(argv)

    if args.self_test:
        return _self_test()
    if not args.target:
        print("recursive-improvement-check.py: missing required target path (or pass --self-test)", file=sys.stderr)
        return 2

    try:
        file_path, rel_file = _resolve_target(args.target)
        record = _load_json_strict(file_path)
    except (OSError, UnicodeDecodeError, json.JSONDecodeError, ValueError, RecursionError) as exc:
        print(f"recursive-improvement-check.py: cannot read run record: {exc}", file=sys.stderr)
        return 2

    findings = validate_record(record, rel_file)
    fails = [f for f in findings if f["severity"] == "FAIL"]
    warns = [f for f in findings if f["severity"] == "WARN"]
    failed = bool(fails) or (args.strict and bool(warns))

    if args.json:
        payload = {
            "files_scanned": 1,
            "files_unreadable": 0,
            "findings": findings,
            "status": "FAIL" if failed else "PASS",
            "cannot_check": [
                "Whether the editor only saw edit_ids during live runs",
                "Whether network egress to Hugging Face or GitHub was blocked",
                "Whether the scoring metric or judge is unbiased",
            ],
        }
        print(json.dumps(payload, indent=2))
    else:
        for f in findings:
            print(f"[{f['severity']}] {f['id']} {f['file']}:{f['line']} {f['message']} ({f['evidence']})")
            print(f"  Remediation: {f['remediation']}")
        status = "FAIL" if failed else "PASS"
        print(f"recursive-improvement-check.py: {status} (scanned 1 file, 0 unreadable; {len(fails)} FAIL, {len(warns)} WARN)")
        print("Note: a passing run checks only the recorded loop invariants, not live egress blocking or rubric quality.")

    return 1 if failed else 0


if __name__ == "__main__":
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            _stream.reconfigure(errors="backslashreplace")
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as _exc:  # fail closed: one clean line, never a traceback
        sys.stderr.write(f"recursive-improvement-check.py: internal error, record not checked: {type(_exc).__name__}: {_exc}\n")
        sys.exit(2)
