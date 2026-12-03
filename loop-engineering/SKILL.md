# Loop Engineering

Use this skill whenever the user improves a system that repeats the same task and the outcome can be graded with a clear score. It turns harness tuning from one person's guess into a loop that tests its own edits and keeps only the winner. It covers the scoring set, one round of the loop, when the loop fits, when it does not fit, the rules that keep it honest, and when to stop.

The source for this skill is reading notes from 2026 on a paper by a team of Chinese researchers. The notes argue that hand-written harness engineering is ending. A hand-written harness is one guess about one task on one afternoon, and once it ships it runs for months, unread and unscored. In the loop the paper describes, the harness is a file that grades itself. The reading notes say a small 4B editor model reads what failed and proposes 8 edits to the harness file, every edit is scored on held-out questions, and only the edit that scores best survives to become the next version, repeating every round. The big model stays frozen and is never retrained, and only the file around it changes. The human job shrinks to one artifact, the scoring set, written once before the loop starts. Frameworks become disposable and the exam becomes the job. The takeaway in the notes is to write the exam before the code.

## Write the exam before the code

- Write the scoring set before you write or change any harness code.
- Choose held-out questions that cover the task as the user will really run it, including the hard cases and the common cases.
- Write the grading rule for each question so a run passes or fails without a human judging it in the moment.
- Freeze the scoring set once the loop starts, and treat any change to it as a new experiment, not a tweak inside the loop.
- Record the hand-written baseline score first, because every later round is judged against it. The reading notes say the figures start from the hand-written baseline v0 and climb from there.
- Keep the scoring set small enough to run often and large enough to trust, and write down why you trust it.

## Run one round of the loop

- Start with the current harness, the frozen model, and the scoring set. The reading notes describe this as Algorithm 1 in the paper.
- Run the frozen model on the scoring set with the current harness and collect the failures.
- Ask the small editor model to read the failures and propose new edits to the harness file. The reading notes say the editor proposes 8 edits each round.
- Score every proposed edit by running the frozen model on the scoring set with that edit applied.
- Keep the single edit with the highest score as the next version of the harness.
- Throw away every losing edit, and do not merge ideas from losers into the winner by hand.
- Repeat the round from the new harness, and let the score decide each time.

## Know when the loop fits

- Use the loop for a task that repeats with the same shape, such as answering questions, running a pipeline, or grading outputs.
- Use the loop only when the outcome can be graded by a rule or a check you trust.
- Use the loop when you can afford to run the scoring set many times, once per edit per round.
- Use the loop when the harness is a file you can edit and version, not a black box you cannot change.

## Know when the loop does not fit

- Skip the loop when no clear scoring rule exists, because the loop can only optimise what the score measures.
- Skip the loop for one-off creative work, where each output is judged on its own merits and no repeatable grade applies.
- Skip the loop for safety-critical actions, where a bad edit must never be tried, even on a test set.
- Skip the loop when the scoring set is weak, and fix the scoring set first instead of running rounds on a bad exam.
- Skip the loop when a human must judge every output, because the loop needs a grade it can compute alone.

## Follow the rules that keep the loop honest

- Keep held-out questions out of the editing step and use them only for scoring.
- Keep a second validation set the loop never scores on, and run it only at the end. The scoring set itself gets overfit by repeated selection — the winning edit each round is chosen because it scored best on that set, so its score climbs even when nothing real improves.
- Add independent regression tests outside the loop, on tasks the scoring set never covered, and re-run them after every accepted edit.
- Refuse to let the editor model rewrite the scoring set, and refuse to let it grade its own edits.
- Score every edit on the same scoring set, with the same frozen model, so rounds can be compared.
- Keep the big model frozen through the whole loop, and change only the harness file.
- Throw away losing edits instead of keeping them around as options.
- Log each round with the winning edit and its score, so the climb from the baseline can be checked later.

## Stop when the score stops moving

- Stop the loop when the best edit in a round scores no better than the current harness.
- Stop the loop when several rounds in a row bring no improvement, and say how many rounds you waited before stopping.
- Stop the loop when the score reaches the target you set before the loop started.
- Report the final score beside the baseline score, and name the winning edits that got it there. The reading notes say the held-out score climbs round by round, changing only when a kept edit wins.
- Treat a flat score as a signal to improve the scoring set or the task, not as a reason to run more rounds on the same exam.

## Available connectors

- Use `muse.connector_search` to find other connectors and `muse.skill_search` to find related skills.
- If nothing here fits, look on the web for a maintained API or MCP server and set it up with your agent's custom-connector skill, or build a custom connector.
