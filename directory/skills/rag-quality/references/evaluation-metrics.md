# Evaluation metrics for RAG

Definitions to use with the rag-quality skill. Report the set size and the split beside every number, and report the p value beside every claimed improvement.

## Recall at k

For each golden question, the share of its relevant passages that appear in the top k retrieved passages, averaged over the scored questions. This is what `optional reference in the full repository` reports as Recall@k. Questions with no relevant passage listed are skipped and counted separately. Report k, the set size and the split.

## Hit at k

The share of golden questions for which at least one relevant passage appears in the top k retrieved passages. It is guaranteed to equal Recall at k only when every question has exactly one relevant passage. Never report a Hit at k figure as Recall at k. `optional reference in the full repository` does not compute hit@k.

## Precision

The share of retrieved passages that are relevant to the question. Measure it on the same golden set as Recall at k.

## Citation accuracy

The share of claims in the final answer whose attached citation actually supports the claim. Check each citation by hand on a sample, and never score a citation as correct from its presence alone.

## Faithfulness

The share of answer claims that are supported by the retrieved snippets, with no claim added from the model's memory. A faithful answer may say the answer was not found.

## Numeric match

The share of numeric answers that match the expected number exactly, including units. A rounded or reworded number that changes the value is a miss.

## Latency p50 and p95

The median and the 95th percentile of end to end answer time, measured on the deployment target. Report both, never the mean alone.

## Significance

Use McNemar for paired yes or no outcomes, such as whether each system got the same question right. Report the p value beside the improvement. Treat a p value above 0.05 as no proven improvement.

## Recomputed versus live

A verify script recomputes committed claims from committed per row files. It proves the committed numbers recompute, and nothing else. It is not a live run, it does not call a model or a database, and it must be labelled as recomputed with the date and the commit.
