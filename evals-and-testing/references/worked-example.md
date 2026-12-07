# Example from one project

Figures from one finance-QA benchmark run (10-K filings, question seed 20261125, code version a009cad). Copy the method, not the numbers.

- Test split Recall at 5: 0.911 with a ticker filter, 0.868 without it, on 1782 questions that name the company. The dev split gave 0.927 and was not quoted as the headline.
- Numeric match 0.925 vs plain dense RAG 0.875 on the 80 questions with a numeric gold (strict match 0.920 vs 0.867 on 75): b of 6, c of 2, exact McNemar p = 0.289. Not a win.
- Citation score 0.900 vs 0.825 on all 120 questions: b of 14, c of 5, p = 0.064. Not a win.
- Both comparisons ran on subsets of the 1782-question set, and said so.
- Latency p50 4172 ms, p95 7388 ms.
- A verify script recomputed 72 committed claims from the per-row results file (72 of 72 passed, about 1.5 seconds). That clears only "the committed numbers recompute", not "the live system was run".
- An anomaly score of 0.999 on synthetic data fell to 0.429 on the rule-blind arm: a near-perfect synthetic score said nothing about real records.
- In a separate medical-assistant project, 25 attack tests (ATK-01 to ATK-25) probing tenant isolation sat in the CI gate, because a safety failure blocks a merge.
