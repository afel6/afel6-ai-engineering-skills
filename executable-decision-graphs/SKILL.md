---
name: executable-decision-graphs
description: "Use when a tool-calling harness calls a slow model after each tool step only to pick the next routine action: Executable Decision Graphs (literal arguments, receipt guards), Guarded Decision Reuse, Certified Callback Substitution, whole-task Substitution Paradox accounting. Not for engineer-written durable workflows (agent-workflow-orchestration) or prompt-cache cost (token-economics-and-caching)."
---

# Executable Decision Graphs

Skip the model call after a tool step when the next action was already decided, with literal arguments and a guard on the observed result, and prove that the whole task, not one step, got cheaper without losing success.

Source: the HarnessMM (HarnessMinusMinus) paper by Yuhua Jiang (Tsinghua University), Chang Xu (Microsoft Research Asia), Feifei Gao (Tsinghua University) and Li Zhao (Microsoft Research Asia), arXiv:2610.32813. Cite v3, last revised 28 November 2026; arXiv titles v3 "HarnessMinusMinus: A Technical Report on Efficient Agent Harnesses", and the repository README calls it "Recursive Self-Improvement for Harness Token Efficiency". Code: https://github.com/microsoft/HarnessMinusMinus, the link the paper gives (a mirror sits at https://github.com/YuhuaJiang2002/HarnessMM).

## Read this before quoting any number

- Every result below is author-reported. No independent reproduction was found.
- The SearchQA saving is not a deployment saving. The paper's 19.08% saving (author self-eval) against its Baseline harness was measured on the 3,395-question SearchQA validation set with the risk-220 candidate. That is under the paper's own bar of at least a 20% saving against the cheapest named control, and the xsci review says this candidate failed the 20% release gate. On the full 16,980-question evaluation (Appendix G.2), deployed HarnessMM used 2.29k tokens per task against 1.22k for the Baseline harness: nearly twice as expensive.
- The cost savings are firmer than the accuracy claims. In the MBPP ablation the success differences have intervals that include zero, so "preserves or improves quality" is not established there.
- Deployment savings leave out the cost of finding the rules. The paper: "These deployment savings exclude optimization, candidate evaluation, selection, validation and historical research costs", and "A net RSI benefit requires adding those measured costs."

## When it fits

- The paper keeps the actor's weights, the model, the tools and the task interfaces fixed. Only the harness changes.
- It fits when the next action after a tool call can be decided from what the tool returned: an exit code, a file written, a command that finished.
- It does not fit when the next action needs the model to read and judge the output, or its arguments need new inference. A new semantic decision always returns control to the original reasoning model.

## The three mechanisms

- Executable Decision Graph (EDG, paper §4.1). At a slow decision, the actor H0 emits the current tool action and a graph, "a bounded executable continuation", of future decision nodes d_j = (a_j, arg_j, pred_j, g_j): a_j is a native action, arg_j holds complete literal arguments that need no further inference, pred_j names the causal predecessors, and g_j is a public guard evaluated only on receipts observed later, never on predicted outcomes.
- Guarded Decision Reuse (GDR, §4.2). A node is eligible only when its predecessors completed, its guard is true on the observed state, and its arguments are closed. A single eligible node is dispatched deterministically. With more than one, a typed selector returns an eligible candidate ID or abstains, without revising arguments; when selection needs a model call, the paper uses single-token decoding. Unmet dependencies, missing receipts or arguments that need new inference defer to H0.
- Certified Callback Substitution (CCS, §4.3). The admitted action runs with its literal arguments through the original tool interface, the redundant post-tool model callback is omitted, and each omission emits a certificate κ_t = (graph_hash, decision_id, predecessor_receipt, exact_args, tool_receipt, bypassed_callback_id).
- Recursive self-improvement (RSI) is the paper's offline loop: it searches over node edits, edge edits, GDR insertions and CCS substitutions, validates candidate rules against logged trajectories, and only then merges them into the harness.

## Build it fail closed

1. Measure the baseline first on a fixed task set: tokens per task, model calls per task and success, every task counted.
2. When the actor emits a tool call, let it attach the graph. Accept a node only if every argument is a literal and its guard reads a receipt the harness will observe, such as an exit code. Reject a node whose guard would need the model to interpret output.
3. Dispatch by the eligibility rule: run a single eligible node; ask the typed selector to pick or abstain when several are eligible; call the model when none is or the selector abstains. Dispatch each node at most once: a node that has run, passed or failed, is never eligible again.
4. Run every substituted action through the same tool interface the model would have used, and write its certificate before the next step.
5. Fail closed. A false guard, a missing receipt, a failed command, an open argument or a selector that abstains returns control to the model. Never fill a gap with a guess.
6. Improve the rules offline only. Search, validate on logged trajectories, then merge; a rule never edits itself during a live run.

## Count the whole task: the Substitution Paradox

- Paper §3.3: "A beneficial substitution requires C_removed > C_introduced, where introduced computation includes authorship, routing, additional context and any fallback or recovery."
- Keep one ledger per task. Removed: the model callbacks you skipped. Introduced: the tokens spent writing the graph, selector calls, routing, extra context, fallbacks and recoveries, and compaction. Judge the saving on the task total, never on the per-step saving alone.
- Keep the offline RSI costs (search, candidate evaluation, selection, validation) in their own line, and add them before you claim a net benefit.
- Compare success on the same tasks, paired, and report the cost change and the success change each with its interval. One execution per task measures task-level variation, not run-to-run variability (the paper says so); repeat runs before a release decision.
- Price the ledger with token-economics-and-caching, and run the paired comparison with evals-and-testing.

## What the paper reports (author-reported)

- HumanEval, 98 tasks (author self-eval): the Codex harness kept 90.82% success while tokens per task fell from 66.72k to 47.02k (29.54% saving); the DeepSeek harness rose from 71.43% to 85.71% success while tokens per task fell from 96.28k to 11.62k (87.93% saving).
- VisualWebArena, 546 test tasks per arm with Qwen3.5-9B (author self-eval): success 14.84% to 15.93%, tokens per task 74.31k to 55.27k (25.63% lower), with 506 certified omissions.
- MBPP ablation (author self-eval): removing GDR raised cost, and GDR's 26.91% cost reduction has an adjusted interval of [4.01, 45.57]% that excludes zero. CCS's 19.52% cost reduction has an interval of [−2.07, 38.68]% that includes zero, and neither ablation's success difference is distinguishable from zero.
- SearchQA: see the caveat at the top. Do not quote 19.08% as a deployment saving.

Read references/evidence.md for every figure, its table, its split and the review's objections before you quote one.

## Try the reference code

- Prerequisites from the repository README: Python 3.10 to 3.14 and Node.js 22 or later; the core Python package has no third-party runtime dependencies, and the Python native-bank adapters also need Node.js.
- The README's three-action demo, `guarded_reuse.mjs` in the repository's examples folder, runs with Node: it sends three actions through an in-memory dispatcher, prints a certificate for each substitution and returns control to the model when the plan ends.
- `harness_boundaries.py` in the same folder is a synthetic baseline and Codex import check ("no provider or benchmark calls"), not a callback demo.
- With pi installed, `pi -e ./pi-harnessmm` from the repository root runs each planned terminal action when the preceding command's result satisfies its guard; if the result is missing or a command fails, control returns to the model.
- Read the code before you run it, and run it in a sandbox; this skill has not run it.

## Verify before you keep a rule

- Smoke test the reference: run `guarded_reuse.mjs` and confirm a certificate prints for each substitution and control returns to the model at the plan's end; run `harness_boundaries.py` and confirm it finishes with no provider or benchmark call.
- Branch test: in pi, run a compile-then-test sequence that passes (exit 0) and one that fails (exit 1). Step 2 must run by substitution on exit 0 and fall back to the model on exit 1.
- Certificate audit: every omitted callback has one certificate with all six fields; `exact_args` equals the node's literal arguments; `tool_receipt` matches the logged receipt; no `bypassed_callback_id` repeats.
- Ledger check: on your own harness, the full-task totals, with authorship, selection, fallback and compaction, sit below the baseline's on the same tasks, success holds on the paired comparison, and the offline RSI cost is reported beside them.

## Where this skill stops

- Static workflows and state machines an engineer writes belong to agent-production (the explicit state machine) and agent-frameworks (workflow, graph or plain code), and workflows whose steps must survive a crash, a retry or a long wait to agent-workflow-orchestration; here the model writes the graph at run time, with literal arguments and receipt guards.
- Pricing, prompt-cache stability, budgets and routing belong to token-economics-and-caching; this skill omits whole callbacks and accounts for that.
- Running a long task under a plan, checks and a handoff belongs to harness-prompt; the offline self-grading edit loop to prompt-compilation-and-post-training (rungs 0 and 1); cutting scaffolding a newer model no longer needs to unhobbling-agent-harnesses.

## References

- Read references/evidence.md before quoting any HarnessMM figure: every number with its table, split and caveat, and the review's objections.
- Read references/worked-example.md when you add a graph to a coding agent's edit, build and test loop.
