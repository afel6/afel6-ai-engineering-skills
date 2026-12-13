# Three-agent app build

Three agents around one prompt build a whole app from a 1-4 sentence idea without grading their own work: a planner writes the spec, a generator builds one sprint at a time, and an evaluator clicks through the running app and fails anything under the bar.

## Prerequisites

State these up front:

- git, for the generator's commits.
- A browser automation tool. The note's example uses Playwright.
- A runnable app.

The note's example stack, React, Vite, FastAPI and SQLite, is an example, not a requirement.

## Planner

- Expand the idea into a full product spec: features, user stories and design.
- Stay at product level. Write no implementation details.
- Split the spec into sprints, one feature or a small group per sprint.

## Contract

- Before any code for the sprint, the generator proposes contract.md: what it will build and how success will be verified, including the criteria the evaluator scores.
- The evaluator reviews the proposal before building starts, to check the generator is building the right thing.
- Iterate until generator and evaluator agree on done. The source sets no round limit; this harness caps it at three rounds. Then stop and hand both positions to a human: the generator's proposed definition of done and the evaluator's objections.
- The agreed contract is the definition of done for the sprint. The generator builds against it.

## Generator

- Build one feature per sprint and commit with git.
- Keep the stack fixed for the run.
- Self-check, then hand off to QA. Never sign off on your own work or mark a sprint done.
- Fix only what the evaluator files. Do not redesign the sprint mid-build.

## Evaluator

- Click through the running app like a user.
- Test the UI, the API and the database for every feature in the contract.
- File every bug with file and line.
- Report passes and fails in plain words, with no softening.

## Quality bar and thresholds

{QUALITY BAR} is fixed for the run and recorded beside each sprint's scores.

- The evaluator scores each sprint on four axes: product depth, functionality, visual design and code quality. Each is 1 to 5 against written criteria in contract.md.
- Default bar: every contract criterion has evidence AND no axis scores below 4. The 4-of-5 is a starting default, not a measured value. Agree it with the user.
- Fail any sprint under the bar. No partial passes. Send the failure and feedback back to the generator.
- Never lower the bar to pass a sprint.

## What passing looks like

- A sprint passes only when every criterion in contract.md is met in the running app, with evidence the evaluator can show: a screenshot, a test run or an API response per criterion. A claim without evidence is not a pass.
- Examples: the login form rejects a wrong password with a visible error and keeps the user on the page. The save button writes the record, and the record is there after a restart. The list shows every record the contract asked for, not just the first page.

## Loop, attempt cap and blocked handoff

- Repeat fail, fix and retest until the sprint passes its contract.
- Cap each issue the evaluator raises at three fix attempts, and each sprint at nine attempts in total. More attempts cost more than they teach. The evaluator names the issue, not the generator, so a renamed issue does not restart the count. When the run record carries no `issue` label on its attempts, the cap is three attempts per sprint.
- Record each attempt's cost and time in progress.md before the next attempt starts. Update progress.md after every sprint with what passed and what is left.
- On the third failure on one issue, or when the ninth attempt in the sprint is not a pass, stop that sprint and hand it to a human. Write into progress.md the evaluator's objections, the attempts spent and the last failing evidence. Name the decision: change the contract, change the design, or drop the feature.
- Do not keep retrying while the evaluator rejects the same subjective design criterion. That is a decision for a human.
- Stop when every feature passes or a sprint is blocked. Say which exit the run took. Report cost and time at the end.

## Spend ceiling

- Set it before the run, beside the quality bar. Example: USD 50 for the whole run. Set the real figure with the user.
- Check it before each sprint. Check again mid-sprint when the sprint's spend crosses a threshold, such as half its budget.
- Before every call, reserve the next call's maximum possible cost: input tokens x input price + max_tokens x output price.
- Stop and hand off when the remainder cannot cover it. Report spent, unspent and unbuilt features.

## Run record

Keep a JSON record and check it before reporting a pass. All costs use one currency.

```
{
  "run": "my-app",
  "ceiling": 50.0,
  "next_call_max_cost": 2.0,
  "sprints": [
    {
      "id": "sprint-1",
      "planner_spec": "spec.md",
      "contract": "contract.md",
      "generator_output": "app/",
      "attempts": [
        {"verdict": "fail", "cost": 6.0, "evidence": "evaluator note, file and line"},
        {"verdict": "pass", "cost": 5.0, "evidence": "screenshot and test run"}
      ],
      "status": "passed",
      "handoff": null
    },
    {
      "id": "sprint-2",
      "planner_spec": "spec.md",
      "contract": "contract.md",
      "generator_output": "app/",
      "attempts": [ ... three failed attempts ... ],
      "status": "blocked",
      "handoff": {
        "objections": "evaluator objections",
        "attempts_spent": 3,
        "last_failing_evidence": "screenshot and test run",
        "decision": "change the contract, change the design, or drop the feature"
      }
    }
  ]
}
```

Check it with `python "${CLAUDE_SKILL_DIR}/scripts/harness-orchestrate.py" run.json`. Exit 0 means the record passes. It checks the record, not the work.

What the record must hold, beyond the cap and the ceiling:

- Each sprint has its own `id`, names `planner_spec`, `contract` and `generator_output` as text, and has a `status` of `passed` or `blocked`.
- Every attempt, failed or passed, carries `evidence` as text. A blank string, `TBD`, `n/a`, `...` or evidence promised for later (`screenshot to follow`) is not evidence; full-width letters read as their plain forms.
- A `blocked` sprint carries the `handoff` with all four fields filled, however few attempts it spent.
- A `blocked` sprint's last attempt is not a pass, and a `passed` sprint's last attempt is a pass and its `handoff` is `null`. A record whose status disagrees with its last verdict or its handoff fails (ORC-05).
- Exit 1 means a check failed. Exit 2 means the file could not be read: missing, not UTF-8 (a byte-order mark is fine), not JSON, or nested too deeply.

## Source

November 2026 notes posted on X by Valentin, describing work by Anthropic's Labs team. Solo, a one-sentence prompt gave a broken game in 20 minutes for $9. The harness ran 6 hours for $200 and the game was playable. A secondary source reported this and it is not verified. Copy the method, not the numbers.

## Prompt template

```
You are a harness of three agents around one prompt
APP IN 1-4 SENTENCES: {APP IN 1-4 SENTENCES}
STACK: {STACK}
QUALITY BAR: every contract criterion has evidence and no axis (product
depth, functionality, visual design, code quality) scores below 4 of 5
SPEND CEILING: {CEILING}
Follow the six steps below in order
01 Planner: expand the app idea into a product spec
List features user stories and design at product level only
Split the spec into sprints with no implementation details
02 Contract: before any code, the generator proposes contract.md for the sprint
State what gets built and how it is tested
The evaluator reviews it; iterate until both agree on done, at most three rounds
(a cap this harness adds); after three rounds without agreement, stop and hand
both positions to a human
03 Generator: build one feature per sprint
Commit with git self-check and hand off to QA
Never sign off on your own work
04 Evaluator: click through the running app like a user
Test the UI the API and the database with a browser automation tool
File every bug with file and line
05 Thresholds: score depth functionality design and code quality 1 to 5
Fail any sprint that scores under the quality bar
06 Loop: fail fix retest update progress.md and stop when every feature passes
Cap each issue the evaluator raises at three fix attempts and each sprint at
nine attempts in total. On the third failure on one issue, or when the
ninth attempt is not a pass, stop and hand the sprint back to a human with
the evaluator's objections, the attempts spent and the last failing
evidence. Never lower the bar to pass a sprint.
Check the spend ceiling before each sprint and again mid-sprint when the
sprint's spend crosses a threshold; reserve the next call's maximum possible
cost and stop and hand off when the remaining budget cannot cover it.
```
