# Evaluation metrics for RAG

Definitions to use with the rag-quality skill. Report the set size and the split beside every number, and report the p value beside every claimed improvement.

## Recall at k

The share of golden questions for which at least one passage containing the answer appears in the top k retrieved passages. Report k, the set size and the split.

Worked example from SovereignFin-3M: Recall at 5 is 0.911 with the ticker filter and 0.868 without it, on the test split of 1782 questions that name the company. A value of 0.934 on all 5564 questions uses the dataset's own ticker, which the system cannot know when a question does not name the company, so it is an upper bound and must be labelled as one.

## Precision

The share of retrieved passages that are relevant to the question. Measure it on the same golden set as Recall at k.

## Citation accuracy

The share of claims in the final answer whose attached citation actually supports the claim. Check each citation by hand on a sample, and never score a citation as correct from its presence alone.

Worked example from SovereignFin-3M: citation is 0.900 against plain dense RAG at 0.825, with a p value of 0.064, so the improvement is not significant at the 0.05 level.

## Faithfulness

The share of answer claims that are supported by the retrieved snippets, with no claim added from the model's memory. A faithful answer may say the answer was not found.

## Numeric match

The share of numeric answers that match the expected number exactly, including units. A rounded or reworded number that changes the value is a miss.

Worked example from SovereignFin-3M: numeric match is 0.925 against plain dense RAG at 0.875, with a McNemar p value of 0.289, so the improvement is not significant.

## Latency p50 and p95

The median and the 95th percentile of end to end answer time, measured on the deployment target. Report both, never the mean alone.

Worked example from SovereignFin-3M: latency p50 is 4172 ms and p95 is 7388 ms.

## Significance

Use McNemar for paired yes or no outcomes, such as whether each system got the same question right. Report the p value beside the improvement. Treat a p value above 0.05 as no proven improvement.

## Recomputed versus live

A verify script recomputes committed claims from committed per row files. It proves the committed numbers recompute, and nothing else. It is not a live run, it does not call a model or a database, and it must be labelled as recomputed with the date and the commit.

Worked example from SovereignFin-3M: verify.py passes 72 of 72 claims in about 1.5 seconds at commit 43b4dbb, run on 1 Dec 2026.
