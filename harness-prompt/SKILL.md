---
name: harness-prompt
description: "Use when the user explicitly asks to run a long, multi-session task under a harness: approved plan.md, checks.md with pass/fail/unresolved evidence, progress.md handoff, a three-attempt fix cap, CLAUDE.md rules proposed for approval, or a planner/generator/evaluator whole-app build under a spend ceiling. Not for ordinary multi-step coding or a request for a plan only."
---

# Harness Prompt

Run a long task inside a harness of plan, context, tools, checks and rules that survives across sessions.

The template is adapted from a research note inspired by the Claude Code habits Boris Cherny has shared publicly.
It is not written or endorsed by him. Say so whenever you share it.
The note has no link. InfoQ's report of those habits: https://www.infoq.com/news/2026/01/claude-code-creator-workflow

## When it applies

- Use it when the user asks for a harnessed, long or multi-session run.
- For a plan only, or ordinary multi-step coding, do not impose the harness.

## Inputs and defaults

- Fill in {TASK}, and write the assignment type beside it: build or read-only review.
- Fill in {OUTPUT} with the exact path, {CHECKS}, {SOURCES}, {SCOPE} and {LIMIT}.
- Ask one focused question when a missing detail changes the outcome.
- When the user gives none, propose these as "starting defaults, not measured values; agree them before starting":
  - {LIMIT}: one working session or 2 hours of wall time, whichever ends first.
  - Three correction attempts per step. This cap is fixed, not a default to raise.
  - When the run is billed per token, a spend ceiling checked before each step. Example: USD 25 for the run. Set the real figure with the user.

## Outputs by assignment

- Build: plan approval, plan.md, the output, checks.md, progress.md, and the proposed CLAUDE.md diff with the user's decision on each rule.
- Read-only review: no plan approval, no plan.md, no CLAUDE.md change. Deliver the review report (findings with file, line and the failed check), checks.md and progress.md.

## The seven layers

1. Plan
   - Enter plan mode. Write steps with one output and one check each.
   - Name the files each step reads and writes. Mark steps that can run in parallel.
   - Write the checks before the work.
   - For a build, present the plan and pause for approval while still in plan mode. Plan mode blocks project edits, so write the approved plan to plan.md as the first step after approval. Without plan mode, save plan.md and stop for approval before any other edit.
2. Context
   - Load only what each step needs.
   - Give a subagent the step, its inputs and its check.
   - Keep logs as paths, verdicts and evidence.
3. Tools and hooks
   - A rule that must always hold becomes a hook or a script. Use prompts for judgment only.
   - If a tool is missing, name the blocker and keep the steps that can still be completed.
   - Propose adding the list of hooks and scripts to CLAUDE.md.
4. Permissions
   - Check them first and stay in scope. Prose is not a boundary: enforce with tool rules or a sandbox.
   - Ask before publishing, sending or sharing.
   - Keep a recoverable version before risky changes.
   - Never run two sessions on one file.
5. Verification
   - Use real signals. Confidence comes last.
   - checks.md has one row per requirement: step, requirement, verdict, evidence. Verdicts are pass, fail or unresolved. Missing evidence stays visible.
   - Check the saved version, not a draft.
   - Lint the run: `python "${CLAUDE_SKILL_DIR}/scripts/harness-prompt-lint.py" <run-dir>`. It checks the checks.md header, that the table has rows, the verdict words, that each row names a step and a requirement, that pass rows carry evidence, the progress.md handoff sections, and that no fenced block runs over 50 lines, at any indent. A table inside a code fence or an HTML comment is an example, not the checks table. Evidence with no letter and no digit (a dash, an emoji) is refused. Evidence made only of words such as "tests pass" or "looks good" is refused: name a path, a command, a number, a link or who did what. The script knows such words from a closed list, so vague evidence in other words passes it, and a person still reads the evidence column. Exit 0 means both files keep the format, and the last line counts the pass, fail and unresolved rows, so read the counts before you call the run done. Exit 1 means a check failed. Exit 2 means a file could not be read or is not UTF-8. It reads files only and cannot prove the checks ran.
   - Add `--json` for machine output. Use `--checks <file> --progress <file>` when the two files are not in one folder.
   - Exit code 3 means the script itself crashed. Treat the result as not checked and report the error text.
   - Scripts need Python 3.10+ (`python` on Windows; use `python3` if `python` is missing).
6. Feedback
   - Correction: send a failed step back with the reason, the evidence and "fix this step only". Cap it at three attempts.
   - Memory: run the permanence test on each lesson. It must be inside this project's scope AND likely to recur in a different session.
   - If it passes, propose the rule to the user: the exact text and where it goes. Add it to CLAUDE.md only when the user agrees. Never edit CLAUDE.md on your own.
   - Record in progress.md whether each rule was proposed, accepted or declined. A one-off fix stays in progress.md.
7. Completion
   - Write a checklist before execution, with observable evidence per item.
   - Open every output at its path.
   - If a limit or blocker stops the run, return a partial status with the exact steps left.

## Execution loop and handoff

- Pick the next ready steps and run independent ones in parallel. For a review, pick the next unchecked finding.
- Verify each output. Return failed steps only. Merge, then re-run the full checks.
- Never weaken a check to get a pass.
- After each stage update progress.md with these sections: plan or review scope, steps done, running and blocked, outputs with exact paths, decisions, open issues, next action.
- On resume read progress.md and checks.md first, plus plan.md for a build. Never restart from memory.

## Delivery

- Return the files listed under outputs, and state what was checked and what is unresolved.
- Report measured usage only. Never infer savings.
- Save the harness as a reusable template after review.

## Minimal variant

- Use three files: a goal file, a progress file read every session, and a check script that gates human review.
- Pick names that fit the project. Propose adding them to CLAUDE.md so later sessions find them.

## Whole-app variant

- Use it when the user asks an agent to build a whole app from a 1-4 sentence idea over hours.
- Neighbour: ecc:gan-style-harness runs a similar planner, generator and evaluator loop scored against a weighted rubric. Use that skill for its own scripted loop. Use this variant when the run needs a spend ceiling checked before each sprint and call, the run record checked by harness-orchestrate.py, and the progress.md handoff.
- A planner writes a product spec split into sprints. Before each sprint, the generator proposes a contract.md and the evaluator reviews it until both agree.
- A generator builds one sprint at a time and commits with git.
- A separate evaluator clicks through the running app with a browser tool such as Playwright and fails anything under the quality bar. Nobody grades their own work.
- Three fix attempts per issue the evaluator raises, and nine attempts per sprint in total, then a blocked handoff to a human. A run record with no issue labels is held to three attempts per sprint.
- A whole-run spend ceiling is checked before each sprint and each call.
- State up front that it needs git, a browser automation tool and a runnable app.
- Check the run record before reporting a pass: `python "${CLAUDE_SKILL_DIR}/scripts/harness-orchestrate.py" run.json`. Exit 0 means the record passes, exit 1 means a check failed, exit 2 means the record could not be read (a key written twice in one object counts). Every sprint needs an id, a sprint ends passed only on a passing last attempt, no sprint is recorded after a blocked one, and evidence that is a placeholder or an unfilled slot (`TBC`, `TODO: attach screenshot`, `{EVIDENCE}`) is refused. It checks the record, not the work.
- Read references/three-agent-app-build.md when you run this variant: the full method, the quality bar and spend ceiling defaults, the run record and its prompt template.

Read references/template.md when you need the copy-paste harness prompt.

Related: agent-harness-audit, agent-harness-safety, evals-and-testing, agent-production.

## Plan-first and verification-before-completion discipline

- Write and confirm a concrete step-by-step plan before editing code on multi-file changes: list exact target files, invariants, and verification commands upfront.
- Never claim a step or sprint is complete until the verification command has run in the current session and its fresh output is recorded in `checks.md` (no "TBD" or cached assertions).
