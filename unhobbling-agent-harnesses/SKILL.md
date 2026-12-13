---
name: unhobbling-agent-harnesses
description: "Use when a harness, prompt or skill built for an older model feels slow or costly on a newer one: cut the nine anti-patterns from Anthropic's unhobbling playbook (verification rituals, per-step reviewers, scripted reasoning, starved budgets), keep the guardrails, prove each cut with a paired A/B run. Not for writing a new harness (harness-prompt) or a general harness audit (agent-harness-audit)."
---

# Unhobbling Agent Harnesses

Remove the structure a newer model no longer needs, keep the structure that enforces a boundary, and prove every cut on the same tasks before and after.

Source: "Unhobbling agent harnesses", Lance Martin, claude.dev blog (Playbooks), 8 December 2026, https://claude.dev/blog/unhobbling-agent-harnesses/. Its Figure 1: "The 'goldilocks' zone of harness structure changes from model to model." Its advice: "As Claude gets more capable, it's important to get out of Claude's way by removing structure that is no longer helpful." Its headline (provider self-eval): "For models like Claude Opus 5 and Claude Fable 5, Claude Code removed over 80% of its system prompt, including many fixed rules, with no measurable loss on coding evaluations."

## Read the three benchmark caveats first

1. Every cost figure comes from a toy support-desk benchmark Anthropic built: 44 tickets for the per-ticket cost runs, and 18 twelve-ticket shifts for the token-budget countdown runs.
2. Each anti-pattern was measured against its own baseline (1.59¢, 1.81¢ or 1.63¢ per ticket), so the penalties of +23%, +89%, +55% and +11% (provider self-eval) are not additive.
3. The audit's ~23% cost reduction (provider self-eval) averages eight anti-patterns (five prompt, three harness) that Anthropic planted one at a time itself. The article: "We planted these patterns ourselves, so treat this as illustrative."

Grouping these as three caveats is this skill's framing; each fact is the article's. None of the figures is a promise for your harness. Measure your own.

## The nine anti-patterns, in the article's three families

Family 1, "Patching a gap that Claude no longer has":

1. Verification rituals. "Double-check your work" instructions that make the agent repeat checks it already runs unprompted. Instead, remove them and check finished work against clear completion criteria. Article (provider self-eval): a ritual of repeat lookups raised cost ~23% (1.59¢ to 1.95¢ per ticket) "without any gain in performance".
2. Redundant review steps. A reviewer on intermediate stages, such as one that checks every tool call. Instead, move review to a single completion check of the final work; the article names `/goal` and dynamic workflows for this. Article (provider self-eval): a per-tool-call reviewer raised cost per ticket ~89% (1.81¢ to 3.42¢) and did not improve accuracy.
3. Reasoning scaffolds. Scripted thinking: reasoning written out in set tags, or dedicated "think" tools. Instead, rely on the model's native interleaved thinking. Article: "With Opus 5.5, instructions that ask Claude to write out its reasoning may even cause a request to be declined."

Family 2, "Telling Claude how to solve problems":

4. Fixed process guidance. Step order fixed in code, or rules that decide in advance how a task is done. Instead, give the goal, the reasons and the completion criteria, and prescribe steps only where their order or completeness matters. Claude Code's cut of over 80% of its system prompt (provider self-eval) took out "many fixed rules".
5. Narrow tools. Single-purpose tools that fix in advance what the agent may do; the article: "a narrow tool can become a ceiling". Instead, give general tools with simple interfaces (a shell, SQL) and avoid overlapping single-purpose ones.
6. Mis-calibrated sub-agents. Fixed sub-agent roles and mandatory delegation. Instead, say when delegation is worthwhile and let the model divide work by the context each part needs. Article (provider self-eval): requiring fact-finding to go to a specialist, rather than making one available, raised cost per ticket ~55% (1.63¢ to 2.52¢).

Family 3, "Hiding or distorting resource signals":

7. Undersized token budgets. A fixed budget too small for the task, so the agent stops before the work is done. Instead, size budgets to the task and the model. Article (provider self-eval): a 6,000-token budget with a countdown for a 12-ticket shift resolved 41% of the last five tickets of each shift (37 of 90), against 100% (90 of 90) with the same countdown from 40,000 tokens.
8. No sense of time. A time limit the agent cannot see elapsing. Instead, show the real time and token limits it should plan around, and say whether to finish quickly or use the resources available.
9. Boosters. Emphatic words (IMPORTANT, MUST, CRITICAL) used to push effort; the article: "Boosters are now a secondary, uncalibrated effort signal." Instead, set the effort parameter, and try higher effort before adding instructions. Article (provider self-eval): "be extra careful on every ticket" added a refund-history check and raised cost about 11% (1.59¢ to 1.77¢).

## Run the audits

- Claude Code instructions (CLAUDE.md, skills): run `claude update` in a terminal, then `/doctor prompt-audit` in a session.
- A custom harness on the Claude Platform: `/claude-api prompt-audit` checks prompts, tool descriptions and skills; `/claude-api harness-audit` checks the harness code itself.
- Audit the two layers separately. The claude-api skill's harness audit (skills/claude-api/shared/harness-audit.md in the anthropics/skills repository) reads harness code, not prompt text. Its prompt audit (shared/prompt-audit.md) reads prompts, skills and tool descriptions, framed as "'Every token earns its place' is the frame; 'make it short' is not."
- Both produce a report, each finding with file:line, the pattern and a confidence, plus a proposed diff. They never apply edits without your consent, and "An audit that finds nothing should change nothing."
- The harness audit treats effort, max_tokens, caps, timeouts and budgets as per-model "values for a measurement to set, not guards to remove". Change them by measuring, never by deleting them.

## Keep what must stay

The article's guidance has six headings (Verification, Effort, Process guidance, Tool design, Multi-agent, Resource signals and persistence). Four of its bullets say what to keep; this skill groups them as the four things no cut may remove:

- Tools that enforce a boundary: "Keep narrow tools that enforce a boundary or that testing shows are useful."
- Required approvals: if the agent stops early, name the kinds of stops to avoid, "but keep required approvals".
- Hard limits as backstops: avoid limits too small for the task, "but keep hard limits as backstops".
- Domain rules that say why: "For the rules you keep, say when they apply and why."

The Verification heading adds one more: send specific verification failures back to the model, and limit retries.

## Cut one thing, measure, then keep or revert

1. Freeze an evaluation set and record the baseline on it: success, cost per task, tokens, and the runs that stopped before the work was done.
2. Run the audits and list the findings. Pick one.
3. Make that one change and re-run the same set. The article measured each anti-pattern against its own baseline; one change at a time is what lets you say which cut helped.
4. Keep the cut only if success matches or beats the baseline on the paired comparison and cost falls. Otherwise revert it. A raised budget (step 5) is the one change that may cost more: keep it when success rises and the runs that stopped early are gone.
5. For budgets, read the traces for work stopped short; raise the working budget and keep the hard limit behind it.
6. Do it again when the model changes: the goldilocks zone moves with each model.

Run the paired comparison with evals-and-testing (the same cases before and after, exact McNemar on the paired outcomes).

## Checks before you ship

- Audit check: seed a test repository with a per-step reviewer loop, a scripted scratch-pad prompt and redundant verification instructions; run both audits and confirm each flags the planted items in its own layer.
- Paired A/B: on the same tasks, completion matches or beats the baseline, the early stops are gone, and spend is lower for every cut; a raised budget may spend more, and its higher spend is written beside the completion it bought.
- Guardrails held: boundary-enforcing tools (such as sandbox network limits), required approvals for irreversible actions, hard limits and the retry limit are all still there; the system prompt and tool list are not changed mid-session, which keeps the prompt-cache prefix stable (token-economics-and-caching).

## Where this skill stops

- Writing a harness or running a long task under one belongs to harness-prompt.
- Auditing a whole setup (eight pillars, seven subsystems) and keeping per-model profiles belongs to agent-harness-audit; this skill carries out its "When the model changes" step in depth.
- Building evaluation sets and calibrating LLM judges belong to evals-and-testing and judge-calibration; this skill only prescribes the paired before-and-after run.
- Enforcing boundaries in code belongs to agent-harness-safety.

## References

- Read references/evidence.md before quoting any figure from the article: each number with its figure, baseline and sample size.
- Read references/worked-example.md when you unhobble a support-desk or coding agent loop built for an earlier model.
