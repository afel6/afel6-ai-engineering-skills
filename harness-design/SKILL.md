# Harness Design

Use this skill whenever the user wants an agent to build a whole app from a short idea without grading its own work. It puts three agents around one prompt: a planner that writes the spec, a generator that builds one sprint at a time, and an evaluator that clicks through the running app and fails anything under the bar. It covers the spec, the sprint contract, generation, evaluation, hard thresholds, and the loop that runs until every feature passes.

The worked example running through this skill comes from the November 2026 harness notes posted on X by Valentin, describing work by Anthropic's Labs team. The note reports that solo, a one sentence prompt gave a broken game in 20 minutes [UNVERIFIED — secondary source] for $9 [UNVERIFIED — secondary source]. The note reports that the harness ran 6 hours [UNVERIFIED — secondary source] for $200 [UNVERIFIED — secondary source] and the game was playable. Those numbers are the example, not a promise for every app. Copy the method, not the numbers.

## Let the planner write the spec

- Expand the app idea of 1 to 4 sentences into a full product spec
- List features, user stories, and design in the spec
- Stay at product level and write no implementation details in the spec
- Split the spec into sprints, with one feature or a small group per sprint
- Follow the note's example where the spec held 16 features across ten sprints

## Agree the sprint contract first

- Write contract.md before any code is written for the sprint
- State what gets built and how it is tested in the contract
- Send the contract to the evaluator for review before building starts
- Iterate on the contract until planner and evaluator agree on what done means, at most three rounds. After three rounds without agreement, stop the negotiation and hand the disagreement to a human with both positions written down — the planner's definition of done and the evaluator's objections — so the human decides instead of the two agents looping forever.
- Treat the agreed contract as the definition of done for the sprint

## Let the generator build one sprint at a time

- Build one feature per sprint and commit the work with git
- Self-check the build, then hand it off to QA without signing off on it
- Never sign off on your own work, and never mark a sprint done yourself
- Keep the stack fixed for the run, following the note's example stack of React, Vite, FastAPI, and SQLite
- Fix only what the evaluator files, and do not redesign the sprint mid-build

## Let the evaluator test like a user

- Click through the running app with Playwright, the way a user would
- Test the UI, the API, and the database for every feature in the contract
- File every bug with file and line, so the generator can find it fast
- Follow the note's example where sprint 3 alone had 27 criteria
- Report what passes and what fails in plain words, with no softening

## Hold hard thresholds

- Grade product depth, functionality, visual design, and code quality for each sprint
- Fail any sprint that scores under the quality bar, with no partial passes
- Send the failure and the feedback back to the generator for the next round
- Keep the quality bar fixed through the run, and do not lower it to pass a sprint
- Record every score beside the sprint it belongs to

## Run the loop to the end

- Repeat fail, fix, and retest until the sprint passes its contract, or until the three-attempt cap is hit and the sprint goes to a blocked handoff
- Set a whole-run spending ceiling before the run starts, in the harness inputs beside the quality bar, for teams working under a fixed budget. Check the spend against it before each sprint starts: if the next sprint would take the run past the ceiling, stop the run there and hand off with what was spent, what remains unspent, and which features were not built — the run does not start a sprint it cannot afford to finish. Check it again during a sprint, when the sprint's spend crosses a threshold such as halfway through the sprint's budget: if the ceiling would be exceeded mid-sprint, stop the run there and hand off the same way, instead of letting the sprint run to the end and discovering the overrun afterwards. Reserve the next call's possible cost as well, whenever you check the ceiling: subtract the next call's maximum possible cost, not its expected cost, from the remaining budget — if the ceiling minus the spend so far is smaller than the next call's possible cost, stop before making that call and hand off, because the call itself could take the run past the ceiling.
- Update progress.md after every sprint, with what passed and what is left
- Report cost and time at the end of the run
- Note the cost the note reports for harness v2, $124.70 [UNVERIFIED — secondary source] and 3 hr 14 min [UNVERIFIED — secondary source], and treat it as an example, not as a budget
- Stop when every feature in the spec passes, or when a sprint hits the three-attempt cap — in which case that sprint stops with a blocked handoff to a human, as in the section below. Say plainly which exit the run took when it ends
- Check the run record with scripts/harness-orchestrate.py in the skills repo before you report the run as a pass: give it the run record JSON and it enforces the three-attempt cap, the blocked handoff with the evaluator's objections, the attempts spent, the last failing evidence, and the decision the human has to make, and the whole-run spending ceiling checked before each sprint and each attempt with the next call's maximum possible cost reserved. Run it with python3 scripts/harness-orchestrate.py run.json from the repo root; exit code 0 means the record passes every check. The script checks the record, it cannot verify the agents did the work the record claims.

## Know what passing looks like, and when to stop

- A sprint passes only when every criterion in its contract.md is met in the running app, with evidence the evaluator can show — a screenshot, a test run, or an API response for each criterion. A claim without evidence is not a pass.
- Passing work looks like this: the login form rejects a wrong password with a visible error and keeps the user on the page; the save button writes the record and the record is there after a restart; the list shows every record the contract asked for, not just the first page of them. If the evaluator cannot point at the evidence, the sprint has not passed.
- Cap the loop at three fix attempts per sprint. Three attempts is the same cap the harness-prompt skill puts on corrections, and it is the point where more attempts cost more than they teach.
- Record the cost and time of each attempt in progress.md, so the spend is visible before the next attempt starts.
- When the third attempt still fails, stop the loop for that sprint and hand it back to a human — this is the blocked handoff. Write into progress.md the evaluator's objections, the attempts spent, and the last failing evidence, and name the decision the human has to make: change the contract, change the design, or drop the feature.
- Never lower the quality bar to pass a sprint, and never let the loop spin past the attempt cap while the evaluator keeps rejecting the same subjective design criterion. A sprint that cannot pass in three attempts is a decision for a human, not a fourth attempt.

## Use the prompt template

- Copy the template below and fill in the blanks for the app at hand
- Fill in {APP IN 1-4 SENTENCES} with the app idea in 1 to 4 sentences
- Fill in {STACK} with the stack the generator must use
- Fill in {QUALITY BAR} with the bar every sprint must clear
- Keep the six steps in order, and do not skip a step to save time

```
You are a harness of three agents around one prompt
APP IN 1-4 SENTENCES: {APP IN 1-4 SENTENCES}
STACK: {STACK}
QUALITY BAR: {QUALITY BAR}
Follow the six steps below in order
01 Planner: expand the app idea into a product spec
List features user stories and design at product level only
Split the spec into sprints with no implementation details
02 Contract: write contract.md before any code is written
State what gets built and how it is tested
Iterate with the evaluator until both agree on done, at most three rounds;
after three rounds without agreement, stop and hand both positions to a human
03 Generator: build one feature per sprint
Commit with git self-check and hand off to QA
Never sign off on your own work
04 Evaluator: click through the running app like a user
Test the UI the API and the database with Playwright
File every bug with file and line
05 Thresholds: grade depth functionality design and code quality
Fail any sprint that scores under the quality bar
06 Loop: fail fix retest update progress.md and stop when every feature passes
Cap each sprint at three fix attempts. On the third failure, stop and hand
the sprint back to a human with the evaluator's objections, the attempts
spent and the last failing evidence. Never lower the bar to pass a sprint.
Set a whole-run spending ceiling before the run starts and check it before
each sprint and again mid-sprint when the sprint's spend crosses a threshold;
stop and hand off when the ceiling would be exceeded. Reserve the next call's
maximum possible cost when you check, and stop before a call the remaining
budget cannot cover at its maximum.
```
