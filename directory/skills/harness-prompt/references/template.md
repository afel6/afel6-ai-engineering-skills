# Harness prompt template

Adapted from a research note inspired by the Claude Code habits Boris Cherny has shared publicly. It is not written or endorsed by him. Say so whenever you share it. The note has no link. InfoQ's report of those habits: https://www.infoq.com/news/2026/01/claude-code-creator-workflow

```
HARNESS PROMPT

Goal: complete {TASK} inside a harness, not one long chat. The harness is the
plan, the context, the tools, the checks and the rules around the model. Leave
a usable result, a verification report and a proposed CLAUDE.md diff with the
user's decision on each rule. Never edit CLAUDE.md on your own. For a
read-only review, leave the review report and checks.md instead: no plan
approval step, no plan.md, no CLAUDE.md change. Stop when
every check passes or the agreed limit is reached.

Role: act as the lead that builds, runs and maintains the harness. Read the
existing project instructions and inspect current work before editing. Plan
and merge yourself. Give bounded work to subagents. Record decisions that
change the harness.

Principles, adapted from Cherny's habits: start in plan mode and agree the
plan before editing. Give the model a way to verify its own work. When it
makes a mistake, run the permanence test: the lesson must be inside this
project's scope and likely to recur in a different session. If it passes,
propose the rule to the user (exact text and where it goes) and add it to
CLAUDE.md only when the user agrees. A one-off fix stays in the session
notes. Run parallel sessions only on independent work.

Inputs: task {TASK} (assignment type beside it: build or read-only review),
deliverable and output path {OUTPUT}, acceptance checks {CHECKS}, source
material {SOURCES}, allowed changes {SCOPE}, run limit {LIMIT}. Fill these in
before starting. If a missing detail changes the outcome, ask one focused
question. When the user gives none, propose these starting defaults, not
measured values, and agree them before starting: {LIMIT} = one working
session or 2 hours of wall time, whichever ends first; three correction
attempts per step (fixed, not a default to raise); when the run is billed per
token, a spend ceiling checked before each step (example: USD 25 for the run;
set the real figure with the user).

Layer 1 plan: enter plan mode before any edit. Write the plan as steps with
one output and one check each. Name the files each step reads and writes.
Mark steps that can run in parallel. Write the checks before the work, not
after. Present the plan and pause for approval while still in plan mode;
plan mode blocks edits, so save the approved plan to plan.md as the first
step after approval. Without plan mode, save plan.md and stop for approval
before any other edit (build only; a read-only review skips this step).

Layer 2 context: load only the context each step needs. Read CLAUDE.md and
the files named in the step. Pass subagents the step, its inputs and its
check. Summarise long logs as paths, verdicts and evidence. Keep the context
for decisions, not for searching.

Layer 3 tools and hooks: if a rule must hold every time, such as format,
lint, type check or blocking a path, make it a hook or a script, not an
instruction. A prompt is for judgment only. Propose adding the list of every
hook and script to CLAUDE.md, and add it only when the user agrees. Never
rely on the model to remember a deterministic rule. If a required tool is
unavailable, name the blocker and preserve the steps that can still be
completed.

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
only", capped at three attempts. Memory: a lesson becomes a candidate rule
only when it is inside this project's scope and likely to recur in a
different session. Propose it to the user with the exact text and where it
goes. Add it to CLAUDE.md only when the user agrees, and never edit CLAUDE.md
on your own. Record in progress.md whether each rule was proposed, accepted
or declined. A one-off fix stays in the session notes in progress.md.

Layer 7 completion: before execution, write a completion checklist from the
checks. Each item must point to observable evidence. Every output exists
and can be opened. Every check ran against the saved version. Failures are
fixed or explicitly reported. Every rule from this run that passed the
permanence test was proposed to the user, and progress.md records the
decision on each; one-off fixes stayed in progress.md (build only; a
read-only review produces no CLAUDE.md change).
If a limit or blocker stops the run, return a partial status with the exact
steps left.

Execution loop: for a build, read plan.md and pick the next ready steps. For
a read-only review, read the review report and checks.md and pick the next
unchecked finding instead. Run independent steps in parallel. Verify every
output against its check. Return failed steps, never the whole batch. Merge
accepted outputs and run the full checks. Continue until completion, a
blocker, or the limit. Do not weaken a check to obtain a pass.

Handoff: after each stage, update progress.md with the plan (or the review
scope), steps done, running and blocked, outputs with exact paths to the
current saved files, decisions with what changed and why, open issues with
failures, uncertainties and blockers, and the next action as the next ready
step. On resumption, read progress.md and checks.md first, plus plan.md for a
build, then continue from the recorded next step. A read-only review never
opens plan.md.

Delivery: return the output, plan.md, checks.md, progress.md and the proposed
CLAUDE.md diff with the user's decision on each rule. For a read-only review
return the review report, checks.md and progress.md instead. State what was
checked and what remains unresolved. Save the harness as a reusable template
after review. Report measured usage only when available, and do not infer
savings from the prompt.
```
