# Loop Engineering

Use this skill whenever the user improves a system that repeats the same task and the outcome can be graded with a clear score. It turns harness tuning from one person's guess into a loop that tests its own edits and keeps only the winner. It covers the scoring set, one round of the loop, when the loop fits, when it does not fit, the rules that keep it honest, and when to stop.

The source for this skill is reading notes from 2026 on a paper by a team of Chinese researchers. The notes argue that hand-written harness engineering is ending. A hand-written harness is one guess about one task on one afternoon, and once it ships it runs for months, unread and unscored. In the loop the paper describes, the harness is a file that grades itself. The reading notes say a small 4B editor model reads what failed and proposes 8 edits [UNVERIFIED — secondary source] to the harness file, every edit is scored on held-out questions, and only the edit that scores best survives to become the next version, repeating every round. The big model stays frozen and is never retrained, and only the file around it changes. The human job shrinks to one artifact, the scoring set, written once before the loop starts. Frameworks become disposable and the exam becomes the job. The takeaway in the notes is to write the exam before the code.

A named reflective optimizer that does the editor step in production is dspy.GEPA. GEPA stands for Genetic-Pareto, proposed in "GEPA: Reflective Prompt Evolution Can Outperform Reinforcement Learning" by Agrawal and others in 2025, arXiv:2507.19457. The DSPy documentation describes it as a reflective optimizer that adaptively evolves textual components such as prompts: it takes scalar scores from the metric and text feedback saying why a result got its score, reflects on that feedback, and proposes high-performing prompts in very few rollouts. The paper reports that across six tasks GEPA beats GRPO by 6 percent on average and by up to 20 percent, while using up to 35 times fewer rollouts, and beats the leading prompt optimizer MIPROv2 by over 10 percent, including 12 percent better accuracy on AIME-2025. GEPA is one way to run the editor step — it does not replace the three sets, and it is scored on the same frozen candidate-selection set as any hand-written edit.

## Write the exam before the code

- Write three distinct sets before you write or change any harness code, and keep them separate for the whole loop. The sets are: an editing set, a candidate-selection set, and a final-evaluation set. Each set has one reader and one job, and mixing them up is what breaks the loop.
- The editing set is the only set the editor model may read failures from. It proposes edits by reading what failed here.
- The candidate-selection set is where every proposed edit is scored, and where the winner is picked. The editor never reads failures from this set, and no edit is written against it.
- The final-evaluation set is read by nobody during the loop. Run it once, at the end, to learn the true score of the winning harness. Touching it earlier — reading it, editing against it, or picking a winner with it — turns it into a second candidate-selection set and leaves you with no honest final number.
- Choose held-out questions for each set that cover the task as the user will really run it, including the hard cases and the common cases, and keep the three sets disjoint — no question appears in more than one.
- Write the grading rule for each question so a run passes or fails without a human judging it in the moment.
- Freeze all three sets once the loop starts, and treat any change to one as a new experiment, not a tweak inside the loop.
- Record the hand-written baseline score on the candidate-selection set first, because every later round is judged against it. That selection-set baseline judges the rounds; it is not the number you compare the final score against — run the baseline on the final-evaluation set too, at the end, before claiming a gain.
- Keep each set small enough to run often and large enough to trust, and write down why you trust it.

## Run one round of the loop

- Start with the current harness, the frozen model, and the three sets. The reading notes describe this as Algorithm 1 in the paper [UNVERIFIED — secondary source].
- Run the frozen model on the editing set with the current harness and collect the failures.
- Ask the small editor model to read the failures from the editing set only, and propose new edits to the harness file. The reading notes say the editor proposes 8 edits [UNVERIFIED — secondary source] each round.
- When you run the editor step with an existing optimizer instead of a hand-written prompt, use a reflective optimizer such as dspy.GEPA, which rewrites prompt text from the metric's textual feedback on failures and keeps a Pareto frontier of candidates — and score its proposals on the same frozen candidate-selection set as any other edit, because the optimizer is not a substitute for the exam.
- Score every proposed edit by running the frozen model on the candidate-selection set with that edit applied. Never score an edit on the editing set, and never touch the final-evaluation set in a round.
- Score the unchanged current harness on the same candidate-selection set as one more candidate, so every round has a control to beat. An edit that scores below the current harness is not progress, however well it ranks against the other edits.
- Keep the single edit with the highest score on the candidate-selection set as the next version of the harness — and if that highest scorer is the unchanged harness, keep it and record the round as no improvement. Promoting the best new edit when every edit scores below the current harness is a regression disguised as progress. A tie keeps the current harness: the challenger must beat the incumbent, not match it — a score equal to the current harness is not a promotion. A small gain that sits within run-to-run variation is not a promotion on its own either: re-run the scoring set, or a larger one, and promote the edit only if the gain survives the re-run. If the gain disappears on the re-run, it was noise, and the current harness stays. Set the rerun size and the promotion threshold before the round's scores are seen, and write them down beside the round: the rerun size is how many times the scoring set is re-run to check a marginal gain, and the promotion threshold is how much better than the current harness the challenger must score to promote. A marginal gain that only passes because the threshold was lowered, or the rerun size shrunk, after seeing the scores does not count — the rule is fixed before the scores, not fitted to them.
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
- Skip the loop when any of the three sets is weak, and fix the sets first instead of running rounds on a bad exam.
- Skip the loop when a human must judge every output, because the loop needs a grade it can compute alone.

## Follow the rules that keep the loop honest

- Keep the three sets apart, or the loop's scores stop meaning anything. The editor reads failures only from the editing set. Candidates are scored only on the candidate-selection set. The final-evaluation set is read by nobody until the end.
- The rule that breaks the loop's validity if violated: if the editor reads a failure from the candidate-selection set or the final-evaluation set — or if anyone picks a winner, tunes a threshold, or rewrites a question using the final-evaluation set — the loop has optimised the exam, not the system. The scores will climb while nothing real improves, and the final number will be a lie. When that happens, stop, throw the touched set away, build a fresh final-evaluation set the loop has never seen, and start the measurement again.
- Add independent regression tests outside the loop, on tasks no set covered, and re-run them after every accepted edit.
- Refuse to let the editor model rewrite the scoring set, and refuse to let it grade its own edits.
- Score every edit on the same candidate-selection set, with the same frozen model, so rounds can be compared.
- Keep the big model frozen through the whole loop, and change only the harness file.
- Throw away losing edits instead of keeping them around as options.
- Log each round with the winning edit and its score, so the climb from the baseline can be checked later.

## Stop when the score stops moving

- Choose one patience limit before the experiment starts and write it down: the number of consecutive flat rounds the loop will tolerate, for example two. Stop the loop when that many rounds in a row bring no improvement over the current harness, and report the limit beside the stopping decision. The same limit governs every stopping decision in the run — do not end on the first flat round in one place and wait several rounds in another. A limit chosen after the scores are in is not a limit, it is an excuse to keep going.
- Stop the loop when the score reaches the target you set before the loop started.
- Before you claim a gain, run BOTH versions on the same untouched final-evaluation set: the hand-written baseline and the winning harness, on identical questions. The gain is the difference between those two final-set scores, not the difference between the baseline's selection-set score and the winner's final-set score — those two numbers were measured on different questions and cannot be compared. Report the final score beside the baseline score, both measured on the final-evaluation set, and name the winning edits that got it there. Measure the final score on the final-evaluation set, which the loop never saw, and say so beside the number — a final score measured on the candidate-selection set is inflated by repeated selection, because the winning edit each round was chosen for scoring best on that set. The reading notes say the held-out score climbs round by round [UNVERIFIED — secondary source], changing only when a kept edit wins.
- Treat a flat score as a signal to improve the scoring set or the task, not as a reason to run more rounds on the same exam.
- This skill ships with no script. There is no genuine automated check for running the loop: a script cannot write the three scoring sets, judge whether a grading rule is fair, or decide that a flat score means the exam is weak, and a script that pretended to do those things would be dishonest. The checks in this skill are human checks: read the failures, score the edits on the frozen sets, and stop when the patience limit is hit.

## Available connectors

- Use `muse.connector_search` to find other connectors and `muse.skill_search` to find related skills.
- If nothing here fits, look on the web for a maintained API or MCP server and set it up with your agent's custom-connector skill, or build a custom connector.
