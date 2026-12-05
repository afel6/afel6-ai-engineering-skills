# Judge Calibration

Use this skill whenever the user trusts an automated judge with a score that decides something — a RAGAS faithfulness score, a relevance grade, a pairwise win rate — in any project and any domain. A judge is a model with opinions, and its opinions carry the same biases any rater carries: it favours the answer shown first, the longer answer, and its own model's answers. Calibrate the judge against human labels before you trust it, and recalibrate whenever the judge prompt or the judge model changes. An uncalibrated judge does not give you a noisy score, it gives you a confidently wrong one.

## Build the calibration split first

- Label 50 items by hand before the judge sees them, and keep the split fixed for the whole calibration. Fifty is the pre-registered minimum in scripts/judge-eval.py: fewer items cannot support a calibration verdict, and the script fails the run instead of passing it.
- Make every item a judgment the judge will actually have to make in production: the same kind of answer, the same kind of claim, the same rubric. A judge calibrated on easy items is not calibrated on hard ones.
- Give every item a human verdict from someone who did not write the judge prompt, and record the verdict before the judge runs, so the human label cannot drift toward the judge's answer.
- Cover both outcomes in the split. A split where the human says the same thing every time cannot calibrate anything: kappa is undefined when chance agreement is 1.0, and the script fails instead of pretending the judge is perfect.
- Freeze the split once the judge runs on it. Tuning the judge prompt against the same split you calibrated it on turns the split into training data, and the next calibration number will be a lie. When the prompt changes, label a fresh split.
- Record the judge model name, the judge prompt version and the date beside the split, because a calibration result belongs to that exact judge, not to judging in general.

## Measure agreement with kappa, not raw agreement

- Report Cohen's kappa between the judge and the human labels, not the raw share of agreements. Raw agreement overstates reliability, because two raters who both say the common label most of the time agree by chance alone. Kappa subtracts the chance-expected agreement, so it says how much the judge agrees beyond chance.
- Pre-register the kappa floor before the run. The default in scripts/judge-eval.py is 0.6. Landis and Koch, in "The Measurement of Observer Agreement for Categorical Data", Biometrics 1977, call 0.61 to 0.80 substantial and 0.81 to 1.00 almost perfect — and they described those bands as arbitrary, so they are a vocabulary for the number, not a pass mark. Your pre-registered floor is the bar.
- Read the disagreements, not just the number. Open the items where the judge and the human parted ways and ask whether the judge was wrong, the human was sloppy, or the rubric is ambiguous. A kappa that hides a systematic misunderstanding is worse than a low kappa that names it.
- Check that two humans agree with each other on the same split before you blame the judge. If humans disagree at the same rate the judge disagrees with them, the task is ambiguous, not the judge.

## Check position bias: swap the order

- Run every pairwise item twice, once in each order, and record both verdicts. A judge that picks the first answer both times is grading position, not content.
- Pre-register the flip-rate ceiling before the run. The default in scripts/judge-eval.py is 0.10: at most one verdict in ten may change when the order swaps.
- When the flip rate is over the ceiling, score every pair in both orders and average the two verdicts, or rewrite the judge prompt so the verdict cannot depend on which answer came first, and recalibrate on a fresh split. Do not ship the one-order scores and hope the bias cancels out: it does not, it follows the order you happened to use.

## Check verbosity bias: the longer answer must not win by length

- Record the word count of each answer in the split, and measure how often the judge picks the longer one. The default ceiling in scripts/judge-eval.py is 0.65: a judge that picks the longer answer two times in three is grading length, not quality.
- When the judge is verbose-biased, add a length instruction to the rubric, or truncate answers to equal length before judging, and recalibrate. A rubric that says "prefer the concise answer when both are correct" is a change to the judge, so it needs a fresh split, not a re-run on the old one.
- Watch for the bias hiding inside ties: a judge that calls the longer answer better on close calls and ties the rest is still biased, and the win rate on decisive rows is where it shows.

## Check self-enhancement bias: the judge must not favour its own model

- Record which model judged and which model wrote each answer, and measure the judge's agreement with humans on its own model's answers against its agreement on other models' answers. The default ceiling in scripts/judge-eval.py is a gap of 0.15.
- When the gap is over the ceiling, judge with a model that wrote none of the answers, or blind the judge to which model wrote each answer, and recalibrate. A judge grading its own work is a conflict of interest, and the scores it returns are the ones that flatter it.
- Never let the model that wrote the answers also write the human labels. The human split is the ground the judge is measured against, and it must come from people, not from the model under test.

## Run the calibration and gate the scores on it

- Run scripts/judge-eval.py on the calibration split before any automated score is reported or acted on. It prints pass, fail or warning per check and exits non-zero when the judge is not calibrated. The proof is the script output and the report file saved beside the run record, not a claim that the judge was checked.
- Write the report with the --out flag and keep it with the scores it gates. The report carries the item count, the kappa, the flip rate, the verbosity win rate, the self-enhancement gap, the thresholds used and whether the judge was calibrated.
- Trust no automated score from an uncalibrated judge — not as a headline, not as a gate, not as a tiebreaker. A RAGAS faithfulness score from a judge that fails calibration is a number with no meaning, and quoting it as evidence is worse than having no number.
- Recalibrate whenever the judge prompt changes, the judge model changes, or the task changes. A calibration result is a property of one judge on one task on one split, and it expires the moment any of the three moves.
- The interface for rag-eval.py to consume is the report file: rag-eval.py reads it with a --judge-report flag and trusts its NLI-hook verdicts only when the report says the judge is calibrated. When the report says otherwise, or no report is given, the NLI verdicts are reported as untrusted and only the lexical proxy stands. That flag exists in rag-eval.py since v0.14.0. This skill and its script only produce the report and the importable check, load_report and judge_is_calibrated, that rag-eval.py calls.
- The report only matters when the NLI hook actually runs: pass --nli-model together with --judge-report, because without --nli-model rag-eval.py ignores the report, warns that it gates nothing, and the lexical proxy runs uncalibrated.

## Available connectors

- Use `muse.connector_search` to find other connectors and `muse.skill_search` to find related skills.
- If nothing here fits, look on the web for a maintained API or MCP server and set it up with your agent's custom-connector skill, or build a custom connector.
