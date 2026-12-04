# Harness Prompt

Use this skill whenever the user starts a task that is too big for one long chat and needs a harness around the model instead: a plan, a context, tools, checks and rules that survive across sessions, so the work ends with a usable result, a verification report and an updated CLAUDE.md. It covers the full harness template below, from the plan to the handoff, and it works for coding tasks, reviews and any multi step job with checks that must pass.

The template comes from a research note the user saved, titled "Research Note - Cherny-inspired harness prompt - Opus 5.5". Its author adapted it from the Claude Code habits Boris Cherny, the creator of Claude Code, has shared publicly. It is not written or endorsed by Boris Cherny himself. Say that plainly whenever you share the template, and never present it as his words.

## Fill in the inputs before starting

- Copy the template at the end of this skill into the working session.
- Fill in {TASK} with the task in one sentence, {OUTPUT} with the deliverable and its exact output path, {CHECKS} with the acceptance checks, {SOURCES} with the source material to read, {SCOPE} with the changes allowed, and {LIMIT} with the run limit.
- Ask one focused question when a missing detail changes the outcome, and do not start the harness until the inputs that decide the result are filled in.
- Read the existing project instructions and inspect the current work before editing anything, because the harness builds on what is already there.

## Set the goal and the role

- State the goal in the harness: complete the task inside a harness, not one long chat, where the harness is the plan, the context, the tools, the checks and the rules around the model.
- Leave three things at the end of a build: a usable result, a verification report and an updated CLAUDE.md. A read-only review leaves the review report and checks.md instead — see the assignment section below.
- Stop when every check passes or the agreed limit is reached, and say which of the two stopped the run.
- Act as the lead that builds, runs and maintains the harness, not as a worker that only writes code.
- Plan and merge the work yourself, give bounded work to subagents, and record every decision that changes the harness.

## Make the outputs depend on the assignment

- A build and a read-only review are different assignments with different outputs, and the harness must not force review work through build steps.
- For a build, the outputs are a usable result, a verification report and an updated CLAUDE.md; the plan approval step applies, and the deliverables are the output, plan.md, checks.md, progress.md and the CLAUDE.md diff.
- For a read-only review, there is nothing to edit, so there is no plan approval step and no plan.md and no CLAUDE.md change. The deliverables are the review report — findings with file and line and the check each one failed — plus checks.md and progress.md. A lesson from a review still runs the permanence test in Layer 6 before it becomes a rule, and a one-off review fix stays in the session notes.
- Decide the assignment type when you fill in the inputs, write it down beside {TASK}, and let it choose which outputs the run must produce. Do not demand a build output from a review, and do not skip the plan approval step on a build.

## Follow the principles

- Start in plan mode and agree the plan before editing anything, following the habit the note adapts from Cherny.
- Give the model a way to verify its own work, so no step is accepted on confidence alone.
- Add a rule to CLAUDE.md only when the lesson passes the permanence test in Layer 6: it is inside this project's scope, and it is likely to recur in a different session. A one-off fix stays in the session notes, not in the permanent file.
- Run parallel sessions only on independent work, and never let two sessions edit the same file.

## Layer 1: plan

- Enter plan mode before any edit, and write the plan as steps with one output and one check each.
- Name the files each step reads and the files each step writes, so no step works blind.
- Mark the steps that can run in parallel, and keep dependent steps in order.
- Write the checks before the work, not after, so the work is judged against checks that were not shaped to fit it.
- Save the plan to plan.md and pause for approval before running it — for a build. A read-only review has no plan approval step and no plan.md, because nothing will be edited.

## Layer 2: context

- Load only the context each step needs, and pass nothing extra into a step.
- Read CLAUDE.md and the files named in the step before starting that step.
- Pass each subagent the step, its inputs and its check, and nothing else.
- Summarise long logs as paths, verdicts and evidence, and keep the raw log behind a path instead of pasting it whole.
- Keep the context for decisions, not for searching, and re-read the source files when a decision needs a fact.

## Layer 3: tools and hooks

- Make a rule a hook or a script when it must hold every time, such as format, lint, type check or blocking a path, and never leave it as an instruction alone.
- Use a prompt for judgment only, because a prompt cannot enforce a deterministic rule.
- List every hook and script in CLAUDE.md, so the enforcement is visible in one place.
- Never rely on the model to remember a deterministic rule, because memory is not enforcement.
- Name the blocker and preserve the steps that can still be completed when a required tool is unavailable, instead of stopping the whole run or working around it silently.

## Layer 4: permissions

- Check the active permissions before running the harness, and confirm they cover what the plan needs.
- Keep every edit inside the scope, and stop when a step would leave it.
- Configure tool rules or sandbox controls when enforcement is required, because prose alone is not a boundary.
- Ask before publishing, sending or sharing anything, and never let the harness do those things on its own.
- Preserve a recoverable version before risky changes, so a bad step can be undone.

## Layer 5: verification

- Verify with real signals: tests, builds, type checks, screenshots and the actual output.
- Treat the model's confidence as the last signal, never the first.
- Save checks.md with a row for each requirement: step, requirement, verdict and evidence.
- Use pass, fail or unresolved as the only verdicts, and leave missing evidence visible instead of filling the gap with a guess.
- Lint checks.md and progress.md with scripts/harness-prompt-lint.py in the skills repo before you hand the run off: run it with python3 scripts/harness-prompt-lint.py against the run directory and it checks the checks.md table header and verdict vocabulary, that a pass row carries evidence, that progress.md carries the handoff sections (plan or review scope, steps done, running and blocked, outputs with exact paths, decisions, open issues, next action), and that no fenced code block in progress.md runs past 50 lines — a longer block is a raw log pasted whole instead of a summary with a path behind it. It fails with file and line; exit code 0 means both files pass. The linter reads the files, it cannot verify the checks were actually run or the evidence points at a real output.
- Run every check against the saved version of the output, not against a draft that was never written down.

## Layer 6: feedback

- Build two feedback paths: correction and memory.
- Send a failed step back with the reason, the evidence and the scope "fix this step only", and cap correction at three attempts per step.
- Before a lesson becomes a permanent rule, run the permanence test: is it inside this project's scope, and is it likely to recur in a different session? Only when both answers are yes does the rule go into CLAUDE.md. A lesson that fails either question — a one-off review fix, a workaround for this task's data, a rule about a file that will not exist next week — stays in the session notes in progress.md, not in the permanent file.
- Tell the difference by asking what changes if the task changes: a rule about how this codebase handles dates, secrets or approvals survives a new task, so it is permanent; a fix that only makes sense for this one review, this one dataset or this one output does not, so it stays in progress.md.
- Record the correction in progress.md with the step, the reason and the attempt count, and note beside it whether the lesson passed the permanence test and where the rule now lives.

## Layer 7: completion

- Write a completion checklist from the checks before execution starts, and give each item an observable piece of evidence it must point to.
- Confirm every output exists and can be opened at its stated path.
- Confirm every check ran against the saved version, and that failures are fixed or explicitly reported.
- Confirm CLAUDE.md holds every rule from this run that passed the permanence test, and that one-off fixes stayed in progress.md instead — for a build; a read-only review produces no CLAUDE.md change.
- Return a partial status with the exact steps left when a limit or a blocker stops the run, instead of presenting it as finished.

## Run the execution loop

- Read plan.md and pick the next ready steps, running independent steps in parallel — for a build. For a read-only review there is no plan.md: read the review report and checks.md and pick the next unchecked finding instead.
- Verify every output against its check before accepting it.
- Return failed steps, never the whole batch, and keep the accepted steps merged.
- Merge accepted outputs and run the full checks after each merge.
- Continue until completion, a blocker, or the limit, and never weaken a check to obtain a pass.

## Hand off between stages

- Update progress.md after each stage with the plan, the steps done, running and blocked, the outputs with exact paths to the current saved files, the decisions with what changed and why, the open issues with failures, uncertainties and blockers, and the next action as the next ready step. For a read-only review the "plan" entry is the review scope, not a plan.md — the review has none.
- Read progress.md and checks.md first on resumption, plus plan.md for a build, then continue from the recorded next step. A read-only review never opens plan.md, because the review branch explicitly omits it.
- Treat progress.md as the single record of where the run stands, and never restart from memory.

## Deliver and reuse

- Return the output, plan.md, checks.md, progress.md and the CLAUDE.md diff at the end of a build run. For a read-only review, return the review report, checks.md and progress.md instead — no plan.md and no CLAUDE.md diff.
- State what was checked and what remains unresolved, in the same delivery.
- Save the harness as a reusable template after review, so the next run starts from this one instead of from scratch.
- Report measured usage only when it is available, and never infer savings from the prompt itself.

## The template

```
HARNESS PROMPT

Goal: complete {TASK} inside a harness, not one long chat. The harness is the
plan, the context, the tools, the checks and the rules around the model. Leave
a usable result, a verification report and an updated CLAUDE.md. For a
read-only review, leave the review report and checks.md instead: no plan
approval step, no plan.md, no CLAUDE.md change. Stop when
every check passes or the agreed limit is reached.

Role: act as the lead that builds, runs and maintains the harness. Read the
existing project instructions and inspect current work before editing. Plan
and merge yourself. Give bounded work to subagents. Record decisions that
change the harness.

Principles, adapted from Cherny's habits: start in plan mode and agree the
plan before editing. Give the model a way to verify its own work. When it
makes a mistake, add the rule to CLAUDE.md only if the lesson is inside
this project's scope and likely to recur; a one-off fix stays in the
session notes. Run parallel sessions only on independent work.

Inputs: task {TASK}, deliverable and output path {OUTPUT}, acceptance checks
{CHECKS}, source material {SOURCES}, allowed changes {SCOPE}, run limit
{LIMIT}. Fill these in before starting. If a missing detail changes the
outcome, ask one focused question.

Layer 1 plan: enter plan mode before any edit. Write the plan as steps with
one output and one check each. Name the files each step reads and writes.
Mark steps that can run in parallel. Write the checks before the work, not
after. Save the plan to plan.md and pause for approval (build only; a
read-only review skips this step).

Layer 2 context: load only the context each step needs. Read CLAUDE.md and
the files named in the step. Pass subagents the step, its inputs and its
check. Summarise long logs as paths, verdicts and evidence. Keep the context
for decisions, not for searching.

Layer 3 tools and hooks: if a rule must hold every time, such as format,
lint, type check or blocking a path, make it a hook or a script, not an
instruction. A prompt is for judgment only. List every hook and script in
CLAUDE.md. Never rely on the model to remember a deterministic rule. If a
required tool is unavailable, name the blocker and preserve the steps that
can still be completed.

Layer 4 permissions: check the active permissions before running the
harness. Keep edits inside the scope. Configure tool rules or sandbox
controls when enforcement is required, because prose alone is not a
boundary. Ask before publishing, sending or sharing. Never let two sessions
edit the same file. Preserve a recoverable version before risky changes.

Layer 5 verification: verify with real signals, such as tests, builds, type
checks, screenshots and the actual output. The model's confidence comes
last. Save checks.md with a row for each requirement: step, requirement,
verdict, evidence. Use pass, fail or unresolved. Leave missing evidence
visible.

Layer 6 feedback: build two feedback paths. Correction: a failed step sends
the step back with the reason, the evidence and the scope "fix this step
only", capped at three attempts. Memory: a lesson becomes a permanent rule
in CLAUDE.md only when it is inside this project's scope and likely to
recur in a different session; a one-off fix stays in the session notes in
progress.md.

Layer 7 completion: before execution, write a completion checklist from the
checks. Each item must point to observable evidence. Every output exists
and can be opened. Every check ran against the saved version. Failures are
fixed or explicitly reported. CLAUDE.md holds every rule from this run that
passed the permanence test, and one-off fixes stayed in progress.md (build
only; a read-only review produces no CLAUDE.md change).
If a limit or blocker stops the run, return a partial status with the exact
steps left.

Execution loop: for a build, read plan.md and pick the next ready steps. For
a read-only review, read the review report and checks.md and pick the next
unchecked finding instead. Run independent steps in parallel. Verify every
output against its check. Return failed steps, never the whole batch. Merge
accepted outputs and run the full checks. Continue until completion, a
blocker, or the limit. Do not weaken a check to obtain a pass.

Handoff: after each stage, update progress.md with the plan, steps done,
running and blocked, outputs with exact paths to the current saved files,
decisions with what changed and why, open issues with failures,
uncertainties and blockers, and the next action as the next ready step. On
resumption, read progress.md and checks.md first, plus plan.md for a build,
then continue from the recorded next step. A read-only review never opens
plan.md.

Delivery: return the output, plan.md, checks.md, progress.md and the
CLAUDE.md diff. For a read-only review return the review report, checks.md
and progress.md instead. State what was checked and what remains unresolved. Save
the harness as a reusable template after review. Report measured usage only
when available, and do not infer savings from the prompt.
```

## Available connectors

- Use `muse.connector_search` to find other connectors and `muse.skill_search` to find related skills.
- If nothing here fits, look on the web for a maintained API or MCP server and set it up with your agent's custom-connector skill, or build a custom connector.
