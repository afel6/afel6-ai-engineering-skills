# Self-grading edit loop (rungs 0 and 1)

Reference for the loop in prompt-compilation-and-post-training. The loop turns harness tuning from one person's guess into a cycle that tests its own edits and keeps only the winner. SKILL.md holds the loop's six steps; this file adds only the detail behind them.

## Source

This file cites one paper for the loop's figures: Zhang and colleagues, "Harness Learning Enables Generalizable Test-Time Adaptation" (arXiv:2609.35738, September 2026). There a 4B proposer, trained with reinforcement learning, revises the harness of a solver whose parameters stay fixed; its multi-hop QA runs sample 8 revisions per round and advance the highest-scoring one even when it scores below its parent, unlike this loop's promotion rule. In this loop the human job shrinks to one artifact, the scoring set. The takeaway: write the exam before the code.

This skill was first drafted from 2026 reading notes that named no paper. Whether they describe this paper is not confirmed, so no figure here rests on them.

dspy.GEPA can run the editor step (arXiv:2507.19457). Its proposals are scored on the same frozen candidate-selection set as any hand-written edit; it does not replace the three sets.

## Write the exam before the code

- Final-evaluation set: run it once, at the end. Touching it earlier turns it into a second selection set and leaves no honest final number.
- Cover the task as users will run it, hard cases and common cases. Write each grading rule so a run passes or fails without a human judging in the moment.
- Any change to a frozen set is a new experiment.
- Record the hand-written baseline on the selection set first; it judges the rounds.
- Keep each set small enough to run often and large enough to trust, and write down why you trust it.

## Run one round

- Score every candidate with the same frozen model. Never score on the editing set; never touch the final-evaluation set in a round.
- Write the rerun size and the promotion threshold beside each round. Lowering the threshold or shrinking the rerun after seeing scores does not count.
- Throw away losing edits and do not merge ideas from losers by hand. Repeat from the new harness.

## When the loop fits

- The task repeats with the same shape (answering questions, running a pipeline, scoring outputs).
- The outcome can be graded by a rule or check you trust, and you can afford to run the selection set once per edit per round.
- The harness is a file you can edit and version.

## When the loop does not fit

- No clear scoring rule exists: the loop optimises only what the score measures.
- One-off creative work, where no repeatable grade applies.
- Safety-critical actions, where a bad edit must never be tried, even on a test set.
- Any of the three sets is weak: fix the sets first.
- A human must judge every output.

## Rules that keep it honest

- Validity-breaking rule: if the editor reads a failure from the selection or final-evaluation set, or anyone picks a winner, tunes a threshold or rewrites a question using the final-evaluation set, the loop has optimised the exam, not the system. Stop, throw the touched set away, build a fresh final-evaluation set the loop has never seen, and restart the measurement.
- Add independent regression tests outside the loop, on tasks no set covered, and re-run them after every accepted edit.
- The editor never rewrites the scoring set and never grades its own edits.
- Log each round with the winning edit and its score so the climb can be checked later.

## Stop

- Set the target before the loop and use the same patience limit for every stopping decision. A limit chosen after the scores are in is an excuse to keep going.
- A selection-set score is inflated by repeated selection. Name the winning edits beside the two final-set scores. In the paper's multi-hop QA runs, held-out exact match keeps improving after the first revision.
- A flat score is a signal to improve the scoring set or the task, not to run more rounds on the same exam.
- No script ships: a script cannot write the sets or judge whether a grading rule is fair. The checks are human ones.
