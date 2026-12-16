# Worked example: skip the model between edit, build and test

This scenario is invented to show the mechanics; it is not a measured result and not from one project. It applies the rules in SKILL.md, which come from the HarnessMM paper (arXiv:2610.32813 v3).

The setting: a coding agent calls its slow model after every shell step, once after editing a file only to choose `make`, and again after `make` only to choose `pytest`. Neither call needs judgement when the step before it succeeded.

## 1. The model attaches the graph to its edit

When the actor H0 emits the file-write tool call, it attaches two chained nodes, each with closed literal arguments:

- d1 = (bash, `make`, predecessor: the file write, guard: the file-write receipt reports success)
- d2 = (bash, `pytest`, predecessor: d1, guard: d1's receipt reports exit code 0)

The harness accepts both: every argument is a literal, and each guard reads a receipt the harness will observe, never a predicted outcome.

## 2. Guarded reuse and certified substitution

- The file write succeeds. d1 is the single eligible node, so the dispatcher runs `make` through the same bash tool the model would have called, with no model call, and writes a certificate for the skipped callback.
- `make` exits 0. Now eligible(d2) holds: d1 completed, the guard is true, the arguments are closed. The dispatcher runs `pytest` directly and writes a certificate binding the pytest receipt, d2's literal arguments and the ID of the model request it skipped.

## 3. Fail closed

- If `make` exits non-zero, or its receipt is missing, d2's guard is false, nothing is eligible, and control returns to H0 with the failure in front of it. The harness never guesses the next step.

## 4. Audit the ledger before any rule is kept

- Over the whole test set, sum every token: the graph's authorship, selector decoding, fallbacks and recoveries, compaction, and the callbacks that still ran. Compare that total with the baseline harness on the same tasks.
- Keep the rule only if the total is lower and success holds on the paired comparison. Report the offline cost of finding and validating the rule on its own line beside the result.
