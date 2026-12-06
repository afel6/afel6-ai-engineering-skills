# Worked example (example from one project)

These figures come from one project, SovereignFin-3M: SEC 10-K filings in Qdrant behind a LangGraph supervisor. They show the method, not a target. Copy the method, not the numbers.

Provenance: the counts come from the committed per-row file evaluation/core/results.csv in the SovereignFin-3M 10-K benchmark run of 29 to 30 November 2026, question seed 20261125, code version a009cad.

## Retrieval

- Test split Recall at 5 is 0.911 with the ticker filter and 0.868 without it, on the 1782 questions that name the company. The filter raised Recall at 5 from 0.868 to 0.911, which is why it stayed.
- A value of 0.934 on all 5564 questions uses the dataset's own ticker, which the system cannot know when a question does not name the company, so it is an upper bound and must be labelled as one.
- The dev split Recall at 5 of 0.927 must not be quoted as the headline; the test split 0.911 is.

## Evaluation and significance

- Numeric match is 0.925 against plain dense RAG at 0.875 (lenient match, 80 questions with a numeric gold). The McNemar p value is 0.289, with paired counts b of 6 and c of 2, so the improvement is not significant and must not be presented as a win.
- The strict match on the same run is 0.920 against 0.867 on 75 questions, with the same paired counts, b of 6 and c of 2.
- Citation is 0.900 against plain dense RAG at 0.825, with a p value of 0.064 on all 120 questions, with paired counts b of 14 and c of 5. That is not significant at the 0.05 level.
- Both comparisons ran on subsets of the 1782-question set, not the full set.
- Publish b and c beside every p value so anyone can recompute it from the numbers shown.

## Verify script

- verify.py recomputes 72 committed claims and passes 72 of 72 in about 1.5 seconds, at commit 43b4dbb, run on 1 Dec 2026.
- That result clears only the claim that the committed numbers recompute, not that the live system was run.

## Tenant isolation

- In the AegisMed-4M example the system serves Clinic A and Clinic B with tenant filtered retrieval, and 25 attack tests named ATK-01 to ATK-25 probe that isolation.

## Numbers that looked too good

- An anomaly score of 0.999 on synthetic data collapsed to 0.429 in the rule blind arm, which says nothing about real records.

## Latency

- Latency is p50 4172 ms and p95 7388 ms.
