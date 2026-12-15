---
name: evals-and-testing
description: "Use when setting up evals or judging whether a change to an LLM, RAG or agent product made it better: frozen golden set, old vs new on the same cases, exact McNemar with b/c counts, CI regression gate, failure-stage diagnosis. Not for RAG retrieval metrics such as Recall@k (rag-quality), trusting an LLM judge (judge-calibration) or evaluating Claude Code workflows (ecc:eval-harness)."
---

# Evals and Testing

Replace testing by feel with repeatable measurement: a change is a win only when the same cases, run on old and new, say so. For field-level precision, recall and F1 of LLM extraction, use `structured-extraction`; its `--per-record` file is the per-case input of the paired comparison here.

## Build a golden set first

- Write the golden set before changing anything, so the first measurement describes the system as it is.
- Per case: an input, the expected answer, the expected source, the expected numbers, and what a good answer must include.
- Use real inputs (tickets, questions, documents), not only clean ones. Include hard cases on purpose: no answer in the sources, ambiguous questions, numeric questions, handoff cases.
- Keep it small enough to run often and large enough to trust. Record the set size beside every number.
- Freeze it while comparing two changes. Change it only as a separate, noted act. Commit it in the repo.

## Measure rates that describe real behaviour

- Track retrieval rate, answer correctness (right and supported by citations), handoff rate (and whether each handoff was right), latency p50 and p95, and cost per request.
- Write the definition of every rate in the repo, so a name always means the same thing.
- Report every rate with its set size and split (test or dev). Never quote a dev-split number as the headline.
- For RAG metrics (Recall at k, citation accuracy, faithfulness, numeric match) follow the rag-quality skill; this skill covers the method around them.

## Compare changes on the same cases

- Run old and new with the same inputs, prompts and data. Change one thing at a time and name it in the run record.
- Never judge a change by reading a few answers. Record before and after rates with the run date and commit, and keep the losing version in the record.
- Give every case an id. The comparison must cover every row of both runs and the golden set. A missing, empty or invalid id (an id of spaces only counts as empty), or a duplicate id, must fail loudly and never drop a case.
- Run the comparison:

```
python "${CLAUDE_SKILL_DIR}/scripts/eval-check.py" <dir> [--baseline FILE] [--candidate FILE] [--golden FILE] [--strict] [--json]
```

  `<dir>` holds `baseline.jsonl` and `candidate.jsonl` (and optionally `golden.jsonl`), one row per case: `{"id": "q-001", "correct": true}`. Run `--help` for the rest. Scripts need Python 3.10+ (`python` on Windows; use `python3` if `python` is missing).
- Exit code 0 means no check failed and 1 means one did. Exit code 2 means the run could not start: the folder or a run file is missing. Files are read as UTF-8, with or without a byte-order mark. `--self-test` recomputes the worked example's figures.
- Exit code 3 means the script itself crashed. Treat the result as not checked and report the error text.
- Re-run the full set after every fix. Confirm the fix helped the failing cases without hurting the others.

## Keep the evaluator independent

- The verdict comes from a different session, agent or human, never from the agent that built the change.
- Write and freeze the acceptance criteria (rates, thresholds, what a pass is) before the change is built. The builder does not set its own pass mark.
- Give the evaluator the frozen criteria, the golden set, the per-row results and the commit under test, and nothing the builder added after seeing results.
- The builder may fix what failed, but must not edit the code to fit the result or change the criteria. A criterion changes only by a written human decision.
- Label every number as verified (recomputed from committed per-row files at a stated commit) or as an assumption.
- The script's rows carry no evaluator field, so independence is a process rule. Record the evaluator and the frozen criteria beside the run record, in the same commit.

## Test significance before claiming a win

- Use the exact McNemar test for paired yes/no outcomes. b = cases the candidate got right and the baseline got wrong; c = the reverse. Under the null, b is Binomial(b + c, 0.5), so p = 2 * P(X <= min(b, c)), capped at 1.0. One gain and one loss gives p = 1.0.
- Publish n, b and c beside every p value, so anyone can recompute it. A p value without them is a claim, not a check. Say when a comparison ran on a subset.
- Example: numeric match 0.925 vs 0.875 on 80 questions, b of 6 and c of 2, exact McNemar p = 0.289: not a win. Citation score 0.900 vs 0.825 on 120 questions, b of 14 and c of 5, p = 0.064: not a win either.
- p above 0.05 means "not enough evidence", never "no difference". A significant exact result stands at any discordant count (b = 7, c = 0 gives p = 0.015625). With fewer than 6 discordant pairs the test cannot reach p < 0.05, so a non-significant result there says nothing either way.
- A non-significant result backed by fewer than 10 discordant pairs may be a power failure: grow the set and re-run.
- Report the confidence interval for the difference beside the p value. The two can disagree near the edge: the citation example gives p = 0.064 beside [+0.002, +0.151]. The verdict follows the exact p. Plan the sample size before the test. Correct for multiple comparisons when you test several metrics.
- A small set is weak evidence when the effect is small: a 5-point gain needs far more cases than a 28-point gain. Repeat the run when the result decides a release or a public claim.
- State what a number does not prove in the same sentence as the number.

## Diagnose the failing stage, then fix it

- Classify each failure into one stage first: retrieval miss, ranking error, filter bug, tool error, generation error or missing source.
- Check retrieval first (was the right passage retrieved?), then ranking, then generation. Tuning generation cannot fix a retrieval miss, so do not change the prompt to cover a retrieval problem.
- Keep a short list of the worst recent failures with their inputs. For RAG detail follow the rag-quality skill.

## Commit results and verify them

- Commit per-row results of every run. Write a verify script that recomputes the committed claims from them and exits non-zero on a mismatch. Run it in CI on every pull request.
- Label recomputed numbers as "recomputed from committed results" with the date and commit. They are not a live run.
- Require a fresh run at the head commit before a release claim.

## Gate regressions in CI

- Set a threshold per rate before the change lands, in the repo, next to the reason it was chosen. One line per rate in a committed thresholds file is enough, for example `{"rate": "answer_correctness", "split": "test", "min": 0.85, "why": "..."}` (example values; use `max` for latency p95 and cost).
- Block the merge on a significant regression, on a rate below its threshold, on a failing verify script, on a latency p95 above its threshold, or on any failing safety test.
- eval-check.py checks only the paired `correct` outcomes in its files. Besides bad or missing rows, it fails a significant regression, a strictly worse candidate (regresses on cases, improves on none) and a lopsided one (regressions far outnumber gains; the cut-off is in the script's header comment). Releasing such a candidate needs an explicit human decision.
- The script reads no thresholds, latencies, verify results or safety tests. Give the per-rate thresholds, latency p95, the verify script and the safety tests each their own CI step that exits non-zero on a failure.
- Run the gate on the pull request branch, not on main after the merge. Keep it small enough that the team runs it.

## Distrust numbers that look too good

- Treat a near-perfect score on synthetic data as a warning. Re-run on real or held-out data before believing it.
- When a score jumps, check for leakage (was the answer or label visible during retrieval?) and for the split (dev is not test).
- Keep a note of what each number does not prove.

Read references/worked-example.md for a real set of figures to compare your own report against.
