# Recursive Improvement Loop — Run Record Schema and Checker Reference

This reference documents the `run.json` record validated by `optional reference in the full repository` (`RIL-01`–`RIL-06`) and maps each check back to the upstream `google-research/harness2` implementation.

## Minimal valid `run.json`

```json
{
  "run_id": "ledger-loop-001",
  "mode": "parallel",
  "k": 2,
  "live_harness_dir": "harness/live",
  "editable_surface": [
    "systemprompt.md",
    "guardrails.md",
    "LongTermMEMORY.md",
    "tool_descriptions/tool_guidance.md",
    "scripts_dir/summarize.py"
  ],
  "budget_ceiling": 5.0,
  "spent": 1.25,
  "scoring_set": {
    "path": "splits/ledger_v1.json",
    "sha256": "0123456789abcdef0123456789abcdef0123456789abcdef0123456789abcdef",
    "frozen_before_round_1": true,
    "edit_ids": ["t1", "t2"],
    "select_ids": ["t3", "t4"],
    "holdout_ids": ["t5", "t6"]
  },
  "rounds": [
    {
      "round": 1,
      "staging_dir": "runs/ledger-loop-001/stage-r1",
      "base_snapshot_sha256": "aaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaaa",
      "base_score": 0.5,
      "min_margin": 0.05,
      "kept_base": false,
      "candidates": [
        {
          "id": "inv1",
          "patches": [
            {"op": "replace", "path": "scripts_dir/summarize.py", "summary": "include negative amounts"}
          ],
          "staged_sha256": "bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb",
          "reversible": true,
          "restored_to_base": false,
          "scored_count": 2,
          "score": 1.0,
          "promoted": true
        },
        {
          "id": "dom1",
          "patches": [
            {"op": "replace", "path": "guardrails.md", "summary": "add decimal rounding note"}
          ],
          "staged_sha256": "cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc",
          "reversible": true,
          "restored_to_base": true,
          "scored_count": 2,
          "score": 0.5,
          "promoted": false
        }
      ],
      "experience": {
        "cue": "When a ledger includes signed credits and debits",
        "lesson": "Sum all signed amounts without filtering positives only.",
        "evidence": "inv1 raised selection score from 0.50 to 1.00 on select_ids."
      }
    }
  ],
  "final_eval": {
    "holdout_read_during_search": false,
    "item_count": 2,
    "baseline_score": 0.5,
    "winner_score": 1.0
  }
}
```

## Check catalogue (`RIL-01`–`RIL-06`)

| ID | Severity | What it checks | Upstream Harness² anchor |
| --- | --- | --- | --- |
| `RIL-01` | FAIL | `scoring_set` has non-empty `path`, 64-hex `sha256`, `frozen_before_round_1: true`, non-empty `select_ids`, and disjoint `edit_ids`, `select_ids`, `holdout_ids`. | `split_tasks.py` (`docs/EXPERIMENTS.md`) |
| `RIL-02` | FAIL | Every candidate `patch` targets a normalised relative path on `editable_surface`, with no `..`, no leading `/`, no drive prefix, and no reserved runner filename (`read_doc.py`, `pack.py`, `unpack.py`, in any letter case). | `SurfaceSpec`, `normalize_rel`, `RESERVED_SCRIPTS` (`harness2/core/tree.py`) |
| `RIL-03` | FAIL | Every round uses a `staging_dir` distinct from `live_harness_dir` (compared without letter case; neither may sit inside the other), records a 64-hex `base_snapshot_sha256`, and every candidate has a 64-hex `staged_sha256`, `reversible: true`, and `restored_to_base: true` when not promoted. A promoted candidate with `restored_to_base: true` fails. | Omitted-is-inherited staging and fallback (`harness2/core/recursion.py`, `tree.py`) |
| `RIL-04` | FAIL | Every candidate is scored on all `select_ids` (`scored_count == len(select_ids)`) with a numeric `score`; at most one candidate per round is `promoted: true`, and only when `score > base_score + min_margin` and no other candidate of that round has a higher `score`; `kept_base` is a boolean; ties and regressions keep the incumbent (`kept_base: true`). A round with a promoted candidate and `kept_base: true` fails. The incumbent carries over between rounds: after a round promotes a candidate, a later round's winner must also beat that candidate's score plus `min_margin`, whatever `base_score` the later round records; `round` numbers, when given, run 1, 2, 3 without repeats or gaps. A number too large to be a score (hundreds of digits) is not numeric. | Blind selection and incumbent retention (`harness2/core/selection.py`, `recursion.py`) |
| `RIL-05` | FAIL / WARN | No candidate (its patches or any other field such as a rationale), no other field of a round and no `experience` entry contains grader-verdict leakage markers (`RUBRICS.json`, `reference_answer.txt`, `grader_verdict`, `ground_truth_score`); if `budget_ceiling` is set, `spent <= budget_ceiling` (missing `budget_ceiling` emits a `WARN`). | `assert_tree_has_no_grader_verdicts`, `leak_globs` (`harness2/core/context.py`, `library.py`) |
| `RIL-06` | FAIL | `holdout_ids` must be non-empty and `final_eval` must be present; `holdout_read_during_search` must be `false`, `item_count` must equal `len(holdout_ids)`, and both `baseline_score` and `winner_score` must be numeric. | Held-out evaluation and `--bases` comparison (`docs/EXPERIMENTS.md`) |

## What a passing check does not prove

- It checks the run record, not the underlying execution: it cannot verify that the editor actually ran on `edit_ids`, that the network egress firewall blocked Hugging Face / GitHub during rollouts, or that the grading rubric is free from bias.
- For statistical significance between baseline and winner on `holdout_ids`, pair this check with `evals-and-testing` (`optional reference in the full repository`).
- For LLM-based grading of candidate outputs, calibrate the judge first with `judge-calibration` (`optional reference in the full repository`).
