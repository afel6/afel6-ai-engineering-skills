---
name: judge-calibration
description: "Use before trusting any LLM-as-judge score (RAGAS faithfulness, rubric grade, pairwise win rate): calibrate on 50+ human-labelled items with Cohen's kappa, test position, length and self-preference bias, recalibrate when the judge model or prompt changes. Not for building the eval set itself (evals-and-testing)."
---

# Judge Calibration

Check an automated judge against human labels, and for three known biases, before any of its scores is trusted.

A judge is a model with opinions. It favours the answer shown first, the longer answer and its own model's answers. An uncalibrated judge gives a confidently wrong score, not a noisy one.

## Build the calibration split first

- Label at least 50 items by hand before the judge sees them. The script fails a smaller split (`--min-items`). Fifty items catch only a gross miscalibration. At kappa 0.6 with the labels split evenly (po 0.8, pe 0.5), the approximate standard error is 0.11 and the 95% interval runs from about 0.38 to 0.82. Size the split for the precision you need, and keep it fixed for the whole calibration.
- Use items the judge will face in production: same kind of answer, claim and rubric.
- Take human verdicts from someone who did not write the judge prompt, and record them before the judge runs.
- Cover both outcomes. If the humans give the same label every time, kappa is 0 whatever the judge does, or undefined if the judge gives that same label every time too (see below), so the split cannot calibrate anything.
- Freeze the split once the judge runs on it. Tuning the judge prompt on the same split turns it into training data; label a fresh split after a prompt change.
- Record the judge model, the judge prompt version and the date beside the split. A result belongs to that exact judge.
- Check that two humans agree with each other before you blame the judge. If humans disagree as often as the judge does, the task is ambiguous.

## The four measures

Each row has the human verdict, the judge verdict, and the judge verdict with the two answers swapped. Verdicts are `a`, `b` or `tie`; for claim checks use labels like `supported` and `not-supported`. The swap test is for pairwise judges. For a single-answer judge (faithfulness, claim check), re-run it with the retrieved passages in another order, or with claim and context swapped, and record that verdict as the swapped one; it should not change. Or leave `judge_swapped` out and accept that the position check is skipped.

| Measure | Formula | Starting point |
|---|---|---|
| Cohen's kappa | (po - pe) / (1 - pe). po = share of rows where judge equals human. pe = sum over labels of (share of human labels) x (share of judge labels). Undefined when pe = 1.0 (every label identical): stop, the split cannot calibrate anything. | at least 0.6 |
| Position flip rate | Share of rows where the swapped verdict is not the mirror of the first (`a` becomes `b`, `tie` stays `tie`). Other labels must simply stay unchanged. | at most 0.10 |
| Length win rate | Among rows with a decisive verdict (`a` or `b`) and unequal word counts, the share where the judge picks the longer answer. | at most 0.65 |
| Self-preference gap | Judge-human agreement on rows where the judge picked another model's answer, minus agreement on rows where it picked its own model's. A judge that favours its own model disagrees with the humans on its own picks, so a positive gap is self-preference. | at most 0.15 |

- These thresholds are pre-registered starting points, not established standards. Write your own down before running, for your task, and keep them beside the result.
- Landis and Koch (Biometrics, 1977) label kappa 0.21-0.40 fair, 0.41-0.60 moderate, 0.61-0.80 substantial, 0.81-1.00 almost perfect. They called the bands arbitrary: use them as vocabulary, not as a pass mark.
- Report kappa, not raw agreement. Raters who both say the common label agree by chance alone.
- Report a 95% interval for kappa beside the point estimate, with n. Use the asymptotic standard error sqrt(po(1-po) / (n(1-pe)^2)) or a bootstrap over the rows. Call the judge calibrated only when the lower bound clears your floor. If the point estimate clears the floor but the lower bound does not, there is not enough evidence: label more items before you trust the judge. The script reports the interval as `kappa_low` and `kappa_high` and fails the run in that case (exit code 1), with or without `--strict`.
- Read the disagreements. Decide whether the judge was wrong, the human was sloppy or the rubric is ambiguous.

## Fix what fails

- Position bias: score each pair in both orders and average, or rewrite the prompt so order cannot matter. Do not ship one-order scores and hope the bias cancels.
- Length bias: add a length instruction to the rubric. That changes the judge, so calibrate on a fresh split. To check whether length still drives verdicts, compare pairs of similar length. On a larger split you can instead regress the verdict on the length difference, which is how AlpacaEval's length-controlled win rate works. The script computes neither. Do not truncate answers before scoring that gets gated: it changes the answer being judged and can cut the part that makes it correct or complete, so the score no longer measures the production output. Truncation is fine only as a one-off probe of whether length sways the judge.
- Self-preference: judge with a model that wrote none of the answers, or hide which model wrote which answer. Also watch for length bias hiding in ties: judge the decisive rows.
- Never let the model under test write the human labels.

## Run it and gate the scores

```
python "${CLAUDE_SKILL_DIR}/scripts/judge-eval.py" calibration.jsonl --out judge-report.json
```

- Exit code 3 means the script itself crashed. Treat the result as not checked and report the error text.

Options: `--min-kappa`, `--max-flip-rate`, `--max-verbosity-win-rate`, `--max-self-enhancement-gap`, `--min-items`, `--strict`, `--json`, `--self-test`; run `--help` for details. A threshold outside the range its measure can take (rates 0 to 1, kappa -1 to 1, `--min-items` 1 or more) is refused with exit code 2. Scripts need Python 3.10+ (`python` on Windows; use `python3` if `python` is missing).

- Each row is one JSON object: `id`, `human`, `judge`, and optionally `judge_swapped`, `a_words`, `b_words`, `judge_model`, `a_model`, `b_model`. The position, length and self-preference checks report "skipped" when those fields are missing; each skip is a warning, which fails the run only under `--strict`.
- Every `id` counts once. A row that repeats an earlier id is a malformed row, so a split cannot be padded with copies; the ids 7 and "7" are the same item. A row that states a key twice (`judge` given two values, say) is malformed too, because a JSON reader would keep only the last value. Word counts must be finite numbers, zero or more. The file is read as UTF-8, with or without a byte-order mark.
- It prints pass, fail or warning per check and exits non-zero when the judge is not calibrated. Without the script, compute the four measures above by hand on the same rows.
- Keep the report file beside the scores it gates. It holds the item count, the four measures, the thresholds used and whether the judge was calibrated.
- Trust no score from an uncalibrated judge: not as a headline, a gate or a tiebreaker.
- Recalibrate when the judge prompt, the judge model or the task changes. A result expires when any of the three moves.
- The rag-quality skill can gate its scores on this calibration report.
