# Evaluation protocol: model memory vs keyword retrieval and RAG

This is a manual, reproducible comparison protocol. The bundle contains no evaluator or scoring implementation; keep the per-question evidence and recompute reported aggregates independently.

## Freeze the fact set

- Build a fixed fact set before changing the system. Include at least 100 questions and 20 held-out questions where practical. Label each question with its expected answer, supporting facts and source documents.
- Keep each question's split explicit (`train` or `held_out`). Select the held-out set before any baseline run and never remove questions because a system fails them.
- Include single-document questions and multi-document questions. For a multi-document question, the answer must require facts from at least two documents and must not appear verbatim in any single fact. Add plausible distractor facts that share entities but have different values.
- For questions with multiple valid forms, record each accepted reference. Preserve every source association when identical fact text appears in more than one document.
- Freeze the set, normalization rules and scoring rubric before comparing systems. Keep identifiers stable and retain the commit or version associated with every result.

## Compare the same arms

Evaluate three arms on the same held-out questions:

1. A simple keyword baseline that ranks facts by keyword overlap and returns the top facts.
2. The memory-model variant, with its language model and memory state frozen for the evaluation.
3. The production RAG pipeline.

Use the same question wording and scoring rules in each arm. For every question record the answer, retrieved or cited sources, correctness, source coverage, and joint success. Score single-document and multi-document questions separately, and do not pool their denominators.

- **Answer correctness:** the output contains the expected answer under the pre-registered normalization rules.
- **Source coverage:** every supporting source named for the question was retrieved or cited. For a flat facts list with no source identity, mark coverage not applicable rather than passing it.
- **Joint success:** both answer correctness and source coverage are satisfied.

A correct answer that cites only one of two required sources receives answer credit but no source-coverage or joint-success credit, for every arm. A joined output that happens to contain the answer without all supporting sources is not evidence that the system combined them.

## Apply a consistent answer rubric

- Compare numbers as values, not substrings: `10` must not match `100` or `10,000`. Preserve signs; a negative answer does not match the corresponding positive number.
- Require units when the source provides them. Convert only units covered by a conversion table written before scoring; do not silently treat `%`, currency or compound units as equivalent.
- Apply the same text normalization to answers and references. Record language limitations and do not score scripts or diacritics unsupported by the chosen normalization as if they were equivalent.
- A negated answer must not receive credit merely because the expected text appears in it. Review negation in context; simple word-distance heuristics are not a substitute for scope analysis.
- Keep claims and citations together. A citation must support the claim, not merely point to a document that was retrieved.

## Report evidence and uncertainty

- Report answer correctness, source coverage and joint success separately, each with its denominator. Show single-document and multi-document results separately and include the held-out sample size.
- Compare systems pairwise on the same questions. Use McNemar's test for paired yes/no outcomes; report the discordant counts `b` and `c`, p value, sample size and a confidence interval. A p value above 0.05 means there is not enough evidence for an improvement, not proof of no difference.
- Pre-plan sample size and correct for multiple comparisons when testing several metrics. Keep every threshold and its reason next to the results.
- Record cost and latency end to end for a memory update and for retrieval-store reindexing. Include update behavior, not only query-time performance.
- Report results as recomputed from the committed per-question evidence, with the run date and commit. Do not present recomputed results as a live run.

## Worked example

Use two fictional clinic documents: a prescriptions source says “Dr. Amara prescribed Cardionex”; a clinics source says “Clinic B stocks Cardionex” and “Clinic B is in Rovaniemi.” Ask “Which drug was prescribed by Dr. Amara, and which clinic stocks it?” with expected answer “Cardionex, Clinic B” and both documents as supporting sources. The answer appears in no single fact, so the question tests whether both sources are retrieved. If the keyword baseline fails, keep the question and count the miss; do not change the question to make the baseline pass.

Also test stale or incorrect memory: introduce an outdated fact and record whether the system detects or repeats it. Compare the time and cost of repairing memory with reindexing the retrieval store.
