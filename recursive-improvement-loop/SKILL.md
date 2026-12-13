---
name: recursive-improvement-loop
description: "Use when running a recursive self-grading harness improvement loop: freeze disjoint scoring splits first, let a small editor propose deterministic patches in reversible staging, score each candidate, and keep only a strict winner. Not for choosing post-training rungs (prompt-compilation-and-post-training) or live state mutations (deterministic-agent-harness)."
---

# Recursive Improvement Loop

Run a self-grading harness improvement loop while keeping model weights fixed: freeze the scoring set before round one, let a small editor propose deterministic patches against an allowlisted harness tree inside reversible staging, score every candidate on the same selection set, and promote only a strict winner.

Source: Google Research's Harness² (*Harness²: Recursive Agent Harnessing for an Open World*, Ruiyao Xu et al., arXiv:2610.14224, Apache 2.0, `https://github.com/google-research/harness2`), verified against its repository code (`harness2/core/recursion.py`, `tree.py`, `selection.py`, `library.py`, `context.py`, `demo.py`) and `docs/EXPERIMENTS.md`.

## Read this before quoting any number

- The upstream repository README mentions headline gains on WorkBuddy-Bench, JobBench and LAB without naming the train/validation/test splits or table provenance in the repository docs. Do not quote those numbers; measure every gain on your own frozen holdout split.
- Verified counts from the repository code and docs: 8 editable harness components (`c1..c8`), `4k` rollouts and `3k` improvement stages per task (`STAGE_ATTEMPTS = 2` in `harness2/core/recursion.py`), 1,143 tasks in the full LAB stream with a 0.5 default train fraction (`docs/EXPERIMENTS.md`), and 2 deterministic ledger tasks in `harness2/demo.py`.
- Executor network access in the upstream release is unrestricted by default, and Codex runs with its sandbox disabled. In Google's own validation run (`docs/EXPERIMENTS.md`), a Codex rollout on JobBench fetched its task's `RUBRICS.json` from Hugging Face without being instructed to. Block `huggingface.co`, `hf.co`, `*.hf.co`, `github.com` and `raw.githubusercontent.com` at the network level before running benchmarks.

## The two levels of recursion

- **Task-level recursion (Propose–Probe–Compose):** refines the execution harness for the current task from behavioural contrasts between rollouts:
  - **Parallel (`--mode parallel`, on-disk `agg`):** probes `k` general (`invariant`) and `k` domain-specific candidates, then builds `k` independent compositions (`agg1..aggk`) from the shared evidence.
  - **Sequential (`--mode sequential`, on-disk `seq`):** carries the refined harness and accumulated evidence through `k` successive steps (`c1..ck`).
  - **Blind anonymised selection (`harness2/core/selection.py`):** drops non-answers, assigns seeded anonymous IDs (`A, B, ...`), and selects one winner. Note that the upstream selection pool excludes `base` by construction; run `harness2-judge --bases` to score the base harness on the same tasks.
- **Harnessing-level recursion (`harness2/core/library.py`):** after adoption, stores the full adopted harness tree alongside an evidence-backed `EXPERIENCE.md` (`cue`, `lesson`, `evidence`, `confidence`) in a per-domain library (`INDEX.md`). Tasks within a domain run in order and read only earlier entries; separate domains may run concurrently.

## Run the self-grading loop

1. **Freeze the scoring set first.** Partition tasks into three disjoint sets before touching the harness: an editing set (failure inspection only), a candidate-selection set (every candidate and the incumbent are scored here), and a holdout set (never read during search). Record the SHA-256 of the frozen scoring set and its split IDs before round one.
2. **Pin the editable surface.** Declare the allowlist of harness files the editor may touch — matching Harness²'s eight components (`system prompt`, `guardrails`, `memory`, `tool guidance`, `subagents`, `skills`, `scripts`, `plugins`) in `SurfaceSpec` (`harness2/core/tree.py`). Reject path escapes (`..`, leading `/`), files outside the allowlist, and reserved runner files (`read_doc.py`, `pack.py`, `unpack.py`).
3. **Propose deterministic patches in reversible staging.** Copy the incumbent harness into an isolated staging directory (`staging_dir != live_harness_dir`), record `base_snapshot_sha256`, and apply omitted-is-inherited patches so the editor emits only changed files. Give an invalid proposal at most one retry (`STAGE_ATTEMPTS = 2`); if it still fails validation, fall back to the incumbent (`kept_base: true`).
4. **Block grader-verdict leakage.** Reject any proposed harness tree or experience note that contains grader verdicts, rubric files (`RUBRICS.json`), or reference answers (`reference_answer.txt`), matching `assert_tree_has_no_grader_verdicts` and `leak_globs`.
5. **Score every candidate on the same selection set.** Score the incumbent (`base_score`) and every staged candidate on the exact same `select_ids` with the same grading rule and seed. Keep the incumbent on any tie, regression, or margin below the pre-registered `min_margin`; promote at most one strict winner per round and restore rejected candidates to base.
6. **Respect the budget ceiling and evaluate on holdout once.** Check `spent <= budget_ceiling` before each round. When the loop stops, run the unchanged baseline and the final winner on `holdout_ids` once, and report both scores with the split size and cost.

## Try the upstream local demo

In a separate checkout of `google-research/harness2` (Linux, Python 3.12, `uv`), the credential-free demo exercises both parallel and sequential recursion with deterministic scripted edits (`DemoProposer`) and real Python executions (`summarize.py` reconciling signed ledger amounts on `ledger-1` and `ledger-2`):

```bash
uv venv --python 3.12 .venv
source .venv/bin/activate
uv pip install -e '.[render]'
harness2-demo --output runs/demo --k 2
```

Read the code before running it, and keep benchmark runs inside a network-restricted environment.

## Verify your run record

Run the bundled checker on your loop's `run.json` (or run directory) before accepting a promoted harness:

```bash
python "${CLAUDE_SKILL_DIR}/scripts/recursive-improvement-check.py" path/to/run.json
python "${CLAUDE_SKILL_DIR}/scripts/recursive-improvement-check.py" path/to/run.json --strict --json
python "${CLAUDE_SKILL_DIR}/scripts/recursive-improvement-check.py" --self-test
```

The checker enforces `RIL-01` through `RIL-06` (frozen disjoint scoring splits, allowlisted deterministic patches, reversible staging with base snapshot hashes, winner-only promotion on the same selection set, no grader-verdict leakage plus budget ceiling, and untouched holdout evaluation). It exits `0` on pass, `1` on a failing check, and `2` with one clean error line on bad input (a record that is not UTF-8 JSON, or a key written twice in one object).

Read `references/run-schema.md` for the `run.json` format, the full `RIL-01`–`RIL-06` rule table, and what a passing check does not prove.

## Where this skill stops

- Deciding whether to tune prompts, compile with DSPy/GEPA, fine-tune with LoRA, or train with GRPO belongs to `prompt-compilation-and-post-training`.
- Letting an agent mutate live application state with JSON Patch, human approval, and atomic commit belongs to `deterministic-agent-harness`.
- Statistical significance testing on paired evaluation runs belongs to `evals-and-testing`; calibrating an LLM judge before trusting its scores belongs to `judge-calibration`.
