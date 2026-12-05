# Evals and Testing

Use this skill whenever the user builds, changes or reviews an AI system and needs to know whether the change made it better, in any project and any domain. It replaces testing by feel with repeatable measurement, so a change is a win only when the same tests say so. It covers golden test sets, rates that describe real behaviour, comparing changes on the same tests, significance, failure diagnosis and the fix loop.

The worked example running through this skill is the user's own SovereignFin-3M system. Its evaluation commits per row results, and its verify.py recomputes 72 committed claims and passes 72 of 72. Its test split numbers are Recall at 5 of 0.911 with a ticker filter and 0.868 without it, on the 1782 questions that name the company. Its numeric match is 0.925 against plain dense RAG at 0.875, which is not significant with a McNemar p value of 0.289. Those two rates are the lenient match, on the 80 questions that have a numeric gold, and the paired counts behind the p value are b of 6 and c of 2, so anyone can recompute the p value from the numbers on this page. The strict match on the same run is 0.920 against 0.867 on 75 questions, with the same paired counts, b of 6 and c of 2. Its citation score is 0.900 against 0.825, with a p value of 0.064, on all 120 questions, with paired counts b of 14 and c of 5. Both comparisons ran on subsets of the 1782-question set, not the full set, and the eval-check self-test inversion bounds of at most 489 and 648 items agree with those exact sizes. The counts come from the committed per-row file evaluation/core/results.csv in the SovereignFin-3M 10-K benchmark run of 29 to 30 November 2026, question seed 20261125, code version a009cad. Publish b and c beside every p value from now on. Its latency is p50 4172 ms and p95 7388 ms. Those numbers are the example, not a target every project must hit. Copy the method, not the numbers.

## Build a golden test set first

- Write the golden set before changing anything, so the first measurement describes the system as it is today.
- Give every test case an input, an expected answer, an expected source and the expected numbers, and write down what a good answer must include.
- Use realistic inputs from real use, such as real support tickets, real questions or real documents, and not only clean examples.
- Include hard cases on purpose, such as questions with no answer in the sources, ambiguous questions, questions that need a number and questions that need a handoff.
- Keep the set small enough to run often, and large enough to trust, and record the set size beside every number that comes from it.
- In the worked roadmap from the user's own learning material, the support assistant is tested on realistic tickets with a written note of what a good answer should include.
- Freeze the golden set while comparing two changes, and change it only as a separate deliberate act with a note saying why.
- Commit the golden set in the repo, so any later run uses the same questions.

## Measure rates that describe real behaviour

- Track the retrieval rate, which is how often the system finds the right source or passage.
- Track the answer correctness rate, which is how often the final answer is right and supported by its citations.
- Track the handoff rate, which is how often the system hands off instead of answering, and whether each handoff was the right call.
- Track latency p50 and p95 and cost per request beside the quality rates, because a better answer that costs ten times more is a different product.
- Record the definition of every rate in the repo, so two runs of the same name always mean the same thing.
- Report every rate with the set size and the split it came from, such as test split or dev split, and never quote a dev split number as the headline.
- For RAG specific metrics such as Recall at k, citation accuracy, faithfulness and numeric match, follow the rag-quality skill, and keep this skill for the evaluation method around them.
- In the SovereignFin-3M example the test split Recall at 5 is 0.911 with the ticker filter, and the dev split 0.927 must not be quoted as the headline.

## Compare changes on the same tests

- Run the golden set on the old version and the new version with the same inputs, the same prompts and the same data, and compare the two runs.
- Give every case an id that is a string or an integer — a numeric id is a valid case identifier, normalised to a string, so 7 and "7" name the same case — and check the comparison covers every row in both files, because a case the checker drops silently is a case the verdict never saw. A row with a missing, empty, or neither-string-nor-integer id must fail loudly, never disappear. The golden set goes through the same validation as the two runs: a golden row with an invalid id fails loudly, and a duplicate normalised id in the golden file fails instead of overwriting the earlier row, so all three inputs are validated the same way and none can lose cases quietly.
- Change one thing at a time, such as the prompt, the model, the chunking or the retrieval, and name the change in the run record.
- Never judge a change by reading a few answers and deciding they sound better, because that is testing by feel and it drifts with mood.
- In the user's own learning material, Level 1 engineers test a few questions and assume the system works when the answers sound right, while Level 2 engineers build test cases to measure whether changes actually improve results.
- Record the before and after rates for every change, with the run date and the commit, so the improvement is a number and not a memory.
- Keep the losing version in the record too, because knowing what did not work stops the team from retrying it.
- Re-run the full set after every fix, and confirm the fix helped the failing cases without hurting the others.

## Keep the evaluator independent

- Use a separate evaluator for the verdict: a different session, a different agent, or a human — never the agent that built the change judging its own work.
- Write the acceptance criteria before the change is built, and freeze them: the rates, the thresholds, and what counts as a pass. The builder does not write its own pass mark.
- Give the evaluator the frozen criteria, the golden set, the per-row results, and the commit under test — and nothing the builder added after seeing the results.
- After the evaluator reports, the builder may fix what failed, but it must not change the code to fit the result, redefine what success means, or edit the criteria to turn a failure into a pass. A criterion changes only by a human decision, written down with the reason.
- Report every result as verified — recomputed from the committed per-row files at the stated commit — or as an assumption, labelled as one and never presented as a measured number.
- The eval record format in scripts/eval-check.py carries per-row outcomes only, with no field for who evaluated or which criteria were frozen, so independence is a process rule the team follows, not something the checker enforces. Record the evaluator and the frozen criteria beside the run record, in the same commit as the per-row files.

## Test significance before claiming a win

- Test significance before claiming an improvement, using McNemar for paired yes or no outcomes, and report the p value beside the improvement. The p value is exact, not an approximation: under the null the gains are Binomial(b + c, 0.5), so p = 2 * P(X <= min(b, c)), capped at 1.0. A balanced case proves the point — one gain and one loss (b = 1, c = 1) gives p = 1.0, no evidence of a difference at all, where the old chi-square approximation gave about 0.48. The confidence interval for the difference is still Newcombe method 10; the interval is a separate number from the p value and it stays.
- The eval-check self-test inverts published figures the same exact way: for a published p value it searches integer paired counts (b, c) and sample sizes, computing the exact two-sided binomial p value for each candidate pair, and reports the feasible sample-size range. Where no exact inversion exists — the figure was itself computed with an approximation — the self-test labels the bound approximate and says why, instead of silently using the approximation.
- A p value above 0.05 means the experiment did not provide enough evidence for an improvement — it does not prove there is no improvement. Say "not enough evidence", never "no difference".
- A significant exact result stands whatever the discordant count: with b of 7 and c of 0 on 25 questions the exact p value is 0.015625, and the improvement stands — the test had enough power for the effect it found, because power is the ability to detect an effect, and the effect was detected. The exact test is valid at any discordant count, since there is no approximation to break down; with fewer than 6 discordant pairs it cannot reach p below 0.05 at all, so a non-significant result on that few pairs says nothing either way.
- The underpowered warning fires only when the result is not significant and fewer than 10 discordant pairs back it: a non-significant result on a small set may be a power failure, not proof of no difference — grow the set and re-run. It never fires on a significant result, and never on identical outcomes, where the confidence interval already says how much the sample leaves open.
- Report the confidence interval for the difference alongside the p value, and plan the sample size before the test so it has the power to detect the improvement you care about. When you test several metrics, correct for multiple comparisons.
- State the sample size (n) beside every p value — a p value without n cannot be checked. The same p value means different things at different sample sizes, and a comparison run on a subset must say so instead of letting the reader assume the full set.
- Publish the paired counts beside every p value — b, the cases the candidate got right and the baseline got wrong, and c, the reverse — so anyone can recompute the McNemar test from the numbers on the page. A p value without its paired counts is a claim, not a check.
- In the SovereignFin-3M example the numeric match improvement from 0.875 to 0.925 has a McNemar p value of 0.289, so it is not significant and must not be presented as a win.
- Treat a small golden set as weak evidence, and say how many cases the claim rests on. A small set is enough when the effect is large and lopsided — 25 questions decided a 7-to-0 improvement. Grow the set when the result is not significant, when the confidence interval is wide, or when the difference you care about is small: a 5-point gain needs far more cases than a 28-point gain. Plan the size before the test so it has the power to detect the improvement you care about.
- Never claim an improvement from a single run, and repeat the run when the result decides a release or a public claim.
- Say plainly what a number does not prove, in the same sentence as the number.

## Diagnose the failing stage, then fix it

- Classify every failure into one stage before fixing anything, such as retrieval miss, ranking error, filter bug, tool error, generation error or missing source.
- Check retrieval first when an answer is wrong, by asking whether the right passage was retrieved at all.
- Check ranking next when the right passage was retrieved but a wrong one was used.
- Check generation only after retrieval and ranking are confirmed, because tuning generation cannot fix a retrieval miss.
- Fix the stage that failed, and do not change the prompt to cover a retrieval problem.
- Keep a short list of the worst recent failures with their inputs, so the next review starts from real evidence.
- In the user's own learning material, Level 3 engineers trace failures to their source, while Level 1 engineers assume the prompt is the problem.
- For RAG failure diagnosis in detail, follow the rag-quality skill.

## Commit results and verify them

- Commit the per row results of every evaluation run as files in the repo, so any later run can be recomputed from the same rows.
- Write a verify script that recomputes the committed claims from the committed per row files and exits non-zero on any mismatch.
- Run the verify script in CI on every pull request, and treat a mismatch as a failed check.
- Never present recomputed committed numbers as a live run, and label them as recomputed from committed results with the date and the commit they came from.
- In the SovereignFin-3M example verify.py passes 72 of 72 claims in about 1.5 seconds, and that result clears only the claim that the committed numbers recompute, not that the live system was run.
- Require a fresh evaluation run at the head commit before a release claim, because numbers measured at an older commit do not describe the current code.

## Gate regressions in CI

- Set a threshold for each rate before the change lands, and write the thresholds in the repo where the team can see them.
- Block a merge when the retrieval rate, the answer correctness rate or the citation accuracy drops below its threshold on the golden set.
- Block a merge when the candidate regresses on cases and improves on none, even if the difference is not significant: a candidate that is worse on every discordant case is strictly worse on the sampled cases, and releasing it needs an explicit human decision, not a silent pass.
- Block a merge when the candidate's regressions outnumber its gains by at least 7 with at most one gain — eight regressions against one gain is nearly as bad as strictly worse, and it fails the run with the same explicit human release decision, even when the sample is small. The threshold is stated plainly: regressions minus gains of 7 or more, with gains at most 1.
- Block a merge when the verify script fails, when latency p95 rises above its threshold, or when any safety test fails.
- Run the full gate on the pull request branch, not on main after the merge.
- Keep the gate small enough that the team runs it, and keep every threshold next to the reason it was chosen.
- In the AegisMed-4M example 25 attack tests named ATK-01 to ATK-25 probe tenant isolation, and they belong in the gate because a safety failure is a merge blocker.

## Distrust numbers that look too good

- Treat a near perfect score on synthetic data as a warning, not as a result.
- Re-run the same evaluation on real or held out data before believing a synthetic score.
- In the SovereignFin-3M example an anomaly score of 0.999 on synthetic data collapsed to 0.429 in the rule blind arm, which says nothing about real records.
- Check for leakage whenever a score jumps, by asking whether the answer or the label was visible to the system during retrieval.
- Check the split whenever a score jumps, because a dev split score is not a test split score.
- Keep a note of what each number does not prove, next to the number itself.

## Turn results into interview proof

- Keep the before and after numbers for the most important fix, with the run dates and the commits, because that is the story an interviewer wants.
- Record one real failure, what stage caused it, what changed and how much the test results improved, in the same place as the numbers.
- Put the measured improvement on the resume only with the set size and the metric beside it, and never as a bare percentage.
- In the worked roadmap from the user's own learning material, the engineer records a two minute demo, shows one case where the assistant failed, what changed and how much the test results improved, and puts that result on the resume.
- Rehearse the story out loud before the interview, using the same numbers that are committed in the repo.

## Available connectors

- Use `muse.connector_search` to find other connectors and `muse.skill_search` to find related skills.
- If nothing here fits, look on the web for a maintained API or MCP server and set it up with your agent's custom-connector skill, or build a custom connector.
