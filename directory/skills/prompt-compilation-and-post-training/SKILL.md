---
name: prompt-compilation-and-post-training
description: "Use when an LLM system has plateaued after prompt edits and you must choose the next lever: hand-tuned harness, a self-grading edit loop, DSPy/GEPA prompt compilation, LoRA fine-tuning or RLVR with GRPO, cheapest first, with a measured ceiling before each climb. Not for writing a first prompt or for training code itself (dspy, fine-tuning-with-trl, grpo-rl-training)."
---

# Prompt Compilation and Post-Training

Chooses the next lever for a plateaued LLM system (hand-written harness tuning, a self-grading edit loop, DSPy/GEPA compilation, LoRA, RLVR with GRPO), cheapest first, climbing only when the rung below has hit a ceiling you can name.

## The four rungs, cheapest first

- Rung 0, hand-written harness tuning, in two steps. Needs no training data. Ceiling: your own guesses about what a model responds to; the work does not carry over to a new model.
  - (a) No labeled set or metric yet: build them first. Build the golden set and its grading rule with evals-and-testing (if that skill is not installed: a frozen set of labelled examples, each with a pass/fail rule a script can apply); split it into the three frozen sets that step 1 of the loop below describes.
  - (b) Then hand-tune against it (rewrite the prompt, instructions and few-shot examples by hand and test each version on the candidate-selection set), or run the loop below against it. Run the loop before you conclude hand tuning has failed.
- Rung 1, prompt compilation: write the task as a typed signature plus a metric and let dspy.GEPA (Genetic-Pareto, arXiv:2507.19457) search for the instructions that score best. Right when the fix can be written as words. Needs a labeled set, a metric that returns text feedback, and a reflection model. Ceiling: behaviour a prompt cannot hold. The result is a versioned text artifact you can read, diff and roll back.
- Rung 2, LoRA fine-tuning: freeze the base weights and train small low-rank adapters (arXiv:2106.09685). Right when the behaviour cannot be expressed as instructions, or a small model must match a big one on one narrow task and the compiled prompt falls short. Needs a training set, GPU time and a held-out set to prove the adapter did not memorise the rows. Ceiling: the behaviour is baked into weights you cannot read.
- Rung 3, RLVR with GRPO (arXiv:2402.03300): reinforcement learning where a deterministic verifier (unit tests, exact match, format check) is the reward. Never a learned reward model: the policy learns to game the proxy. Right only when such a verifier exists and compilation has plateaued. Needs thousands of rollouts: the GEPA abstract says GRPO-style RL methods "often require thousands of rollouts to learn new tasks".

Read references/evidence.md when you need the published figures behind a rung; quote them as the sources' figures, not a promise for your task.

## Rung 0 and 1: the self-grading edit loop

1. Write three disjoint sets before touching the harness and freeze them: an editing set (the only set the editor reads failures from), a candidate-selection set (every edit and the unchanged harness are scored here), and a final-evaluation set (nobody reads it until the end).
2. Before round one, write down: the grading rule per question; the target score on the selection set; the patience limit (default 2 flat rounds in a row); the rerun size and promotion threshold (default when you have no better basis: re-run the selection set 3 times and promote only when the challenger's lowest score beats the incumbent's highest); and a spending ceiling for the whole loop in tokens or money, counting editor calls and every scoring run.
3. Each round: run the frozen model on the editing set and collect failures; the editor (a small model or dspy.GEPA) proposes edits from those failures only; score each edit and the unchanged harness on the selection set; a tie or a gain inside the rerun spread keeps the incumbent.
4. Before a winning edit becomes the live harness, a person reads its diff, a sample of its outputs and its scores, and approves it; an edit nobody approved stays a candidate.
5. Check the spending ceiling before each round; if the next round would pass it, stop, whatever the score.
6. Stop on the patience limit, the target or the ceiling; then run the hand-written baseline and the winner on the final-evaluation set; the gain is the difference of those two final-set scores.

Read references/loop.md when you set up the loop: when it fits and when it does not, the rules that keep it honest, and its source.

## Walk the decision in order

- No labeled set and metric? Stay on rung 0 and build them: no higher rung can run without a score.
- Can the fix be written as words? Compile the prompt on rung 1 before touching weights. A compiled prompt that fails is evidence the task needs more than words.
- Is a small model with the compiled prompt close but short, and the gap a behaviour the prompt cannot hold? Go to LoRA. If the large model already meets the bar, stop: a smaller model is a cost decision, made by recompiling for it, not by training.
- Does a deterministic verifier exist and has compilation plateaued on the frozen selection set? Go to RLVR with GRPO. With no verifier, rung 3 is closed whatever the budget.
- Never climb two rungs at once; two changes leave you unable to say which one helped.

## Guardrails that apply at every rung

- Keep the loop section's three disjoint sets at every rung; at rungs 2 and 3 the training set takes the editing set's place. A compiled prompt, adapter or policy scored on its own training data proves nothing.
- Give GEPA text feedback, not just a score; the feedback must say why a result failed so reflection can fix the cause.
- When you compile, keep train, validation and test splits separate: train supplies reflective updates, validation tracks Pareto scores and selects the program, test influences neither. Omitting validation lets the prompt overfit.
- Recompile when the model changes, and version the compiled prompt beside the model name and date.
- Watch for metric gaming, hardest at rung 3: read a sample of high scorers and ask whether they are actually good; if not, fix the metric before another round.
- Report the cost of the rung beside its gain, priced with token-economics-and-caching (or a plain table of calls x tokens x price per run). A gain that costs more than the problem is worth is not a win.
- Vet any outside package or MCP server before you install it for a rung (an optimizer library, a training framework, a connector): take it from a maintained source, pin the version, and read what it can access; agent-harness-safety covers MCP server pinning.

## Worked check: prove the rung earned its place

- Run the hand-written baseline and the new rung on the same untouched final-evaluation set, identical questions, and report both scores with the set size.
- Each climb (LoRA, GRPO) must beat the rung below on the same final set, or it was not earned. Beating means a significant paired difference: run the exact McNemar test from evals-and-testing (`optional reference in the full repository`) on the per-question outcomes of both, and record n, b, c and p beside the two scores. A raw gain that is not significant is not enough evidence for the climb. A final set that has already decided one climb is a selection set from then on: build a fresh one before the next climb.
- Keep a run record: both scores, set size, model names, compiled prompt or adapter version, date. A claim without one is a story.
- This skill ships with no script: whether a behaviour can be written as words, a verifier is deterministic or a high scorer is good takes human reading of outputs.
