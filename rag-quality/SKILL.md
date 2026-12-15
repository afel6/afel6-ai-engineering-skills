---
name: rag-quality
description: "Use when chunking, measuring, gating or debugging a RAG system: chunk size, wrong chunks, golden sets, Recall@k, citation and faithfulness, McNemar significance, CI regression gates, tenant-isolation tests, tracing a bad answer to ingest, retrieve or generate. Not for picking a retrieval design (rag-patterns), LLM or agent evals (evals-and-testing) or parsing PDFs (document-ingestion-and-ocr)."
---

# RAG Quality

Keeps a RAG system measured and honest: ingestion, retrieval, grounded generation, evaluation, regression gates, tenant safety and failure diagnosis. To choose the retrieval pattern itself, use rag-patterns. Typed fields extracted from documents into records, and their field-level F1, belong to `structured-extraction`.

Scripts need Python 3.10+ (`python` on Windows; use `python3` if `python` is missing).

Read references/worked-example.md when you want one project's numbers run through this method (an example, not a target).

## Ingest and chunk with the source in mind

- Choose chunk size and overlap by document type, not by habit.
- Use short chunks of roughly 300 to 500 tokens with 50 to 100 tokens of overlap for dense prose such as filings, reports and papers.
- Use one chunk per table, row group or form field for tables and forms, and keep the table header inside every chunk that comes from that table.
- Use one chunk per question and answer pair for question and answer data, and keep the question text in the chunk.
- Keep metadata on every chunk: source document, source date, page or section, and every filter the system will need later, such as ticker, tenant or clinic. For filings, also record form_type and filing_date on every chunk, because an amendment supersedes the original for the same company and period and retrieval must be able to tell them apart.
- Keep the metadata the filters need, because a filter can only use metadata that was stored at ingestion time.
- Deduplicate chunks by content hash within each tenant, never across tenants. Within one tenant, a deduplicated entry preserves its source associations: it keeps the list of every source document the identical text came from, with each source's permissions, and a reader sees only the sources they are allowed to access. Keeping only the first source discards provenance and can hide a permission difference, so the first occurrence alone is not enough. Two tenants can hold the same sentence — Tenant A's invoice INV-1042 and Tenant B's invoice INV-2077 both contain the sentence "Payment terms: net 30." — and they are two different chunks with different owners, never one merged chunk. The same rule applies inside one tenant: two of Tenant A's own documents with identical text stay two source associations on one entry, never one source.
- Record the licence of every source dataset before ingesting it, and do not ingest text whose licence forbids the planned use.
- Record the privacy status of every source before ingesting it, and never index real personal data in a system built for synthetic data.
- Rebuild the index from the same ingestion script every time, so the index is reproducible from source files alone.

## Retrieve so the right passages win

- Choosing the retrieval pattern (keyword, dense, hybrid, section tree and so on) is rag-patterns' job; this skill measures whichever one runs, and when a question names an exact identifier, check that keyword retrieval finds it. Comparing a GraphRAG index with plain vector RAG before adopting it, and checking a graph export, is graphrag-knowledge-graph's job.
- Apply metadata filters before ranking, never after, so a filter cannot silently drop the best passage.
- Test every relevance filter both ways and keep the numbers, because a filter that helps one query set can hurt another. A relevance filter such as a ticker filter is a claim that needs evidence. An authorization filter such as a tenant filter is not — it is unconditional and never traded for recall.
- Rerank the top candidates with a cross encoder or a language model judge when the first stage returns plausible but wrong passages.
- Choose top k from measurement, not from a round number, and record the Recall at k curve for k of 1, 3, 5 and 10.
- Measure Recall at k on a held out set, and report the set size and the split beside the number.
- Measure Recall at k only within the documents the user is allowed to access: run retrieval with the tenant filter on, and report recall against the relevant documents inside that tenant's set. A recall number measured over documents the user must never see is not a result, it is a leak.

## Generate only from what was retrieved

- Answer only from the retrieved snippets, and refuse to fill a gap from memory.
- Cite every factual claim with the snippet it came from, and check that each citation actually supports the claim it is attached to.
- Say the answer was not found in the sources when the retrieved snippets do not contain it, instead of writing a plausible answer.
- Draw a chart only from numbers present in the retrieved snippets, and label the chart with the source of each number.
- Keep the question and the retrieved snippets as the only input that leaves the machine when the system is local first, and state the boundary field by field, with a destination and a redaction rule for each: the question text may go to the hosted model only after redaction, because the question itself can contain the same names or record numbers as the documents — "What is the balance on invoice INV-1042 for John Smith?" carries both — so redact names, dates of birth and record numbers from the question before it leaves, or route the question to a local model when redaction would destroy it; retrieved snippets may go to the hosted model only after redaction — names, dates of birth and record numbers removed — and only the snippets the answer needs, never the whole document; document text, database rows and raw user text beyond the question itself never leave the machine, to any destination. No field leaves without its destination and its redaction rule stated beside it.
- Cap the context passed to the model, and prefer fewer highly ranked snippets over many weak ones.
- Quote numbers exactly as they appear in the source, with units, and never round a number into a different claim.
- When two retrieved chunks disagree on the same fact, prefer the chunk from the latest amendment: the filing with the newer filing_date for the same company and period, or the 10-K/A over the 10-K. State both figures in the answer, name which filing each one came from, and say plainly that you used the restated figure. Never silently pick the higher-ranked chunk, because ranking is not recency and the superseded original can outrank the restatement.

## Evaluate with committed numbers

- Build a golden question and answer set before changing anything, with the expected answer, the expected source and the expected numbers for each question.
- Commit the per row results of every evaluation run as files in the repo, so any later run can be recomputed from the same rows.
- Measure Recall at k, precision, citation accuracy, faithfulness, numeric match and latency p50 and p95 on every run, and record the definitions in references/evaluation-metrics.md.
- Check whether each citation actually supports the claim it is attached to, instead of only checking that the citation points at a retrieved document: give the evaluation file a claims list and a passages map for each row, run `python "${CLAUDE_SKILL_DIR}/scripts/rag-eval.py" eval.jsonl --json`, and read the RAG-08 findings in the output, which name the claim, the line and the reason.
- A claim may carry its own `cited` list. Every doc in it must be in that row's `retrieved` list, or RAG-01 fails the claim: a passage that was never retrieved cannot support an answer. Doc ids are strings or whole numbers. The checker reads 5,2 and 5.2, and 5.20 and 5.2, as the same number, and reads the Arabic decimal and thousands separators the same way (٥٫٢ is 5.2, ١٬٥٢٠ is 1520). The sign is part of the number: a minus sign (- or −) directly before the digits makes it negative, so a claim of -3.1 is not supported by a passage that says 3.1, while +4.5 and 4.5 are the same number and the hyphen in a range, compound or date (10-20, COVID-19, 2024-05-01) is not a sign. A claim that holds a number and states an empty `cited` list fails RAG-02; a claim with no `cited` key takes the row's citations. A row that states a key twice is refused as malformed, because a JSON reader would keep only the last value.
- Exit code 3 means the script itself crashed. Treat the result as not checked and report the error text.
- Treat the lexical claim-coverage proxy as a proxy, never as entailment: it counts how many of the claim's content words appear in the cited passage, so a low score means the passage does not even mention what the claim is about, but a high score does not prove the passage supports the claim, because shared words can still say opposite things. Only the NLI hook or a human reading proves support.
- Content words leave out common English and Arabic function words (the, of, after; في, من, بعد), so a claim that shares only a preposition with its passage scores 0. The floor is `--min-claim-coverage` (default 0.2) and the NLI floor is `--min-entailment` (default 0.5); `--min-recall5` and `--min-mrr` set retrieval gates, each a number between 0 and 1. `--strict` makes warnings fail and `--self-test` checks the worked example.
- Tokenise claims and passages with the shared tokeniser in `${CLAUDE_SKILL_DIR}/scripts/unicode_tokens.py`. It keeps only ASCII letters and digits plus the Arabic block U+0600-U+06FF, so Arabic words and Eastern Arabic numerals count as content words. It is not full Unicode: accented Latin letters split words (café becomes caf, Zürich becomes z and rich), and other scripts such as Cyrillic or CJK yield no tokens. A claim with no extractable content words is skipped and reported, never counted as checked or as passing, so read the RAG-08 'claim skipped' warnings before trusting RAG-08 on a corpus outside ASCII Latin and Arabic.
- Use the optional NLI hook when you need a semantic verdict: pass `--nli-model` with an MNLI model whose config id2label names ENTAILMENT (for example FacebookAI/roberta-large-mnli) to the same command, because the script refuses unnamed labels (LABEL_0..LABEL_2) with exit code 2 instead of guessing their order, and read the RAG-08 NLI findings beside the proxy findings. When the model is absent the hook skips cleanly and the run reports the skip, so a run without the model never pretends entailment was checked: only the lexical proxy decided, and shared words are not entailment. With `--strict` that skip fails the run (exit code 1), because the check you asked for did not run. Spot-check NLI verdicts against a human reading before trusting them at scale.
- Trust the NLI hook's verdicts only when a judge calibration report vouches for the judge: calibrate the judge with `python "${CLAUDE_SKILL_DIR}/scripts/judge-eval.py" calibration.jsonl --out judge-report.json` on a 50-item human-labelled split first (see judge-calibration), one JSON object per line such as `{"id": "c001", "human": "a", "judge": "a", "judge_swapped": "b"}` (judge_swapped is optional), then pass --judge-report judge-report.json to the same command. Without a report, or when the report says the judge is not calibrated, NLI failures are warnings that the verdict is untrusted and only the lexical proxy fails the run. Recalibrate whenever the judge prompt or model changes — the report carries no model or prompt identity, so staleness cannot be detected from it.
- judge-eval.py takes its thresholds as options, set before the run: `--min-kappa`, `--max-flip-rate`, `--max-verbosity-win-rate`, `--max-self-enhancement-gap` and `--min-items`. Every `id` in the calibration file counts once.
- The --judge-report flag only matters when the NLI hook runs: pass --nli-model together with --judge-report, because without --nli-model rag-eval.py ignores the report and warns that it gates nothing, so the lexical proxy runs uncalibrated.
- Pre-register the claim-coverage floor and the entailment floor before the run, and record them beside the result: the script defaults are 0.2 for coverage and 0.5 for entailment, and those defaults are floors in the script, not measured optima, so set them for your corpus instead of accepting them blindly.
- Report the scored count beside every metric, so a reader can see how many questions each number rests on — a recall of 0.911 over 40 scored questions is a different claim from the same number over 1782.
- Test significance before claiming an improvement, using McNemar for paired yes or no outcomes, and report the p value beside the improvement.
- A p value above 0.05 means the experiment did not provide enough evidence for an improvement — it does not prove there is no improvement. Say "not enough evidence", never "no difference".
- Report the confidence interval for the difference alongside the p value, and plan the sample size before the test so it has the power to detect the improvement you care about. When you test several metrics, correct for multiple comparisons.
- State the sample size (n) beside every p value — a p value without n cannot be checked. The same p value means different things at different sample sizes, and a comparison run on a subset must say so instead of letting the reader assume the full set.
- Publish the paired counts b and c beside every McNemar p value, so the test can be recomputed from the numbers shown.
- Write a verify script that recomputes the committed claims from the committed per-row files and exits non-zero on any mismatch; the bundled `python "${CLAUDE_SKILL_DIR}/scripts/verify_claims.py" --claims claims.json --rows rows.csv` is a starting point.
- Set each claim's tolerance to the rounding of the published number (0.001 for three decimals). The script prints the tolerance beside every result and cannot tell a fair one from a wide one: a tolerance of 1.0 on a rate passes any claim. `true` is not a tolerance (the claim fails), and a per-row file whose header names one column twice is refused with exit code 2.
- Run the verify script in CI on every pull request, and treat a mismatch as a failed check.
- Never present recomputed committed numbers as a live run, and label them as recomputed from committed results with the date and the commit they came from.

## Gate regressions in CI

- Set a threshold for each metric before the change lands, and write the thresholds in the repo where the team can see them.
- A release gate with a minimum score requires at least one scored question: zero scored questions fail the gate, because a minimum score cannot be satisfied by no evidence at all. An empty evaluation file is a failed gate, not a pass. Acceptance test: run the checker on an evaluation file whose rows list no relevant documents, with a minimum score requested — it must fail, and its verdict must say that no questions were scored. A file with no record at all (empty, blank lines only, or `[]`) or one that is not UTF-8 text stops with exit code 2 and one line saying nothing was checked.
- Print the scored count beside every verdict, so a reader can see how many questions the verdict rests on — "Recall@5 0.911 over 40 scored questions", not a bare number.
- Block a merge when Recall at k, citation accuracy or faithfulness drops below its threshold on the golden set.
- Block a merge when the verify script fails, when latency p95 rises above its threshold, or when any safety test fails.
- Run the full gate on the pull request branch, not on main after the merge.
- Require a fresh evaluation run at the head commit before a release claim, because numbers measured at an older commit do not describe the current code.
- Keep the gate small enough that the team runs it, and keep every threshold next to the reason it was chosen.

## Enforce safety and isolation

- Enforce tenant filtering inside retrieval, at the query level, so a query for one tenant can never return another tenant's passages.
- Test tenant isolation with attack tests that try to cross tenants, and keep them in the test suite.
- The permission model those tests probe (ACLs on every chunk, permission sync, cache scope, the audit record and seven adversarial test classes) is in `permission-aware-retrieval`.
- Carry one two-tenant example through the whole pipeline: Tenant A's invoice INV-1042 and Tenant B's invoice INV-2077 both contain the sentence "Payment terms: net 30." A query from Tenant A returns only INV-1042, never INV-2077, and a citation to INV-1042 belongs to Tenant A. The identical text is the test: if the system ever returns the wrong invoice, the tenant filter failed, however good the recall number looks.
- Redact personal data from retrieved snippets before they reach the model, and test the redaction with examples that contain names, dates of birth and record numbers.
- Keep all patient or customer data synthetic in a system built for synthetic data, and fail the build when a real record is detected.
- Guard any database access with a read only runner, a single plain select, a row limit and a timeout, and refuse every other statement.
- Treat a prompt injection attempt as a test case, not as an edge case, and record what the system returned for each one.

## Observe and fix the stage that failed

- Log the query id, the passage ids, the citation ids and the outcome for every request, with the tenant and the model version. Never log the full question, the passage text or the final answer by default, because a log is a second copy of private content — a trace for Tenant A must show the citation id INV-1042, never the invoice sentence. Follow the agent-production skill for redacted traces.
- Classify every failure into one stage before fixing anything: retrieval miss, ranking error, filter bug, generation error or missing source.
- Fix the stage that failed, and do not tune generation to cover a retrieval miss.
- Track the failure counts by stage over time, and work on the stage with the most failures first.
- Re-run the golden set after every fix, and confirm the fix helped the failing stage without hurting the others.
- Keep a short list of the worst recent failures with their queries, so the next review starts from real evidence.

## Check before you ship

- Confirm the golden set was run at the head commit and the numbers are committed beside it.
- Confirm the verify script passes in CI and the thresholds hold.
- Confirm every claim in the release notes has a citation to a committed result, and remove any claim that does not.
- Confirm tenant isolation tests pass, redaction tests pass and the data access is read only.
- Confirm the latency p50 and p95 are measured on the deployment target, not on a developer machine.
- Confirm the limits are stated in the release notes, including what is still empty, unmeasured or synthetic only.
- Confirm the answer for a question with no source in the corpus is a clear not found, not a guess.

## Distrust numbers that look too good

- Treat a near perfect score on synthetic data as a warning, not as a result.
- Re-run the same evaluation on real or held out data before believing a synthetic score.
- Check for leakage whenever a score jumps, by asking whether the answer or the label was visible to the system during retrieval.
- Check the split whenever a score jumps, because a dev split score is not a test split score.
- Say plainly what a number does not prove, in the same sentence as the number.
