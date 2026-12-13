# Worked example: unhobble a loop built for an earlier model

This scenario is invented to show the order of work; it is not a measured result and not from one project. The figures it mentions are the article's, from Anthropic's toy support-desk benchmark, and they are there to show what to look for, not what you will get.

The setting: a support-desk agent loop, written for an earlier model generation, now runs on a newer one and feels slow and costly. It has a reviewer after every agent step, a system prompt that scripts reasoning and asks for repeated verification, and a tight token budget per shift of tickets.

## 1. Audit the code and the instructions separately

- Run `/claude-api harness-audit` over the orchestration code. It reads harness code, not prompt text, and reports each finding with file:line, pattern and confidence, plus a proposed diff that it does not apply without your consent.
- Run `/claude-api prompt-audit` over the system prompt, tool descriptions and skills (or `/doctor prompt-audit` for Claude Code's own CLAUDE.md and skills, after `claude update`). Expect it to flag the scripted reasoning (a reasoning scaffold) and the repeated checks (a verification ritual).
- Freeze an evaluation set and record the baseline before changing anything: success, cost per task and early stops.

## 2. Replace the per-step reviewer with one completion check

- Remove the reviewer call after every step. On the article's benchmark (provider self-eval) a reviewer on every tool call raised cost per ticket by about 89% without improving accuracy.
- Put a single completion check on the final result instead, the move the article describes for its evaluator.
- Re-run the frozen set. Keep the change only if success holds and cost falls.

## 3. Lift the starved budget, keep the backstop

- Read the traces for tickets left unresolved when the budget ran out. On the article's benchmark (provider self-eval) a countdown from 6,000 tokens per 12-ticket shift resolved 41% of the last five tickets against 100% from 40,000.
- Raise the working budget to what the task needs and show the agent the real limit it should plan around. Keep a hard limit above it as a backstop.
- Leave the system prompt and the tool list unchanged mid-session, so the prompt-cache prefix stays stable (token-economics-and-caching).
- Re-run the frozen set and compare.

## 4. Check what must stay

- Boundary-enforcing tools are still in place, such as sandbox network limits.
- Required approvals still gate irreversible actions, and failing checks still stop after a retry limit (harness-prompt uses a three-attempt cap) and go to a person.
- Each rule that stays says when it applies and why.
- Accuracy on the frozen set matches or beats the baseline. Claude Code's own cut of over 80% of its system prompt, with no measurable loss on coding evaluations (provider self-eval), is the article's example of what holding the line looks like; your own numbers decide your harness.
