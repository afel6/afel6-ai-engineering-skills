# RAG Quality

Use this skill whenever the user builds, changes, reviews or ships a retrieval-augmented generation system, in any project and any domain. It keeps the system measured and honest instead of letting it drift. It covers ingestion, retrieval, grounded generation, evaluation, regression gates, tenant safety, observability and the final check before shipping.

The worked example running through this skill is the user's own SovereignFin-3M system. It retrieves over SEC 10-K filings in Qdrant behind a LangGraph supervisor. Its test split numbers are Recall at 5 of 0.911 with a ticker filter and 0.868 without it, on the 1782 questions that name the company. Its numeric match is 0.925 against plain dense RAG at 0.875, which is not significant with a McNemar p value of 0.289. Its citation score is 0.900 against 0.825, with a p value of 0.064. Its latency is p50 4172 ms and p95 7388 ms. Its verify.py recomputes 72 committed claims and passes 72 of 72. Those numbers are the example, not a target every project must hit. Copy the method, not the numbers.

## Ingest and chunk with the source in mind

- Choose chunk size and overlap by document type, not by habit.
- Use short chunks of roughly 300 to 500 tokens with 50 to 100 tokens of overlap for dense prose such as filings, reports and papers.
- Use one chunk per table, row group or form field for tables and forms, and keep the table header inside every chunk that comes from that table.
- Use one chunk per question and answer pair for question and answer data, and keep the question text in the chunk.
- Keep metadata on every chunk: source document, source date, page or section, and every filter the system will need later, such as ticker, tenant or clinic.
- Keep the metadata the filters need, because a filter can only use metadata that was stored at ingestion time.
- Deduplicate chunks by content hash before indexing, and keep the first occurrence with its source recorded.
- Record the licence of every source dataset before ingesting it, and do not ingest text whose licence forbids the planned use.
- Record the privacy status of every source before ingesting it, and never index real personal data in a system built for synthetic data.
- Rebuild the index from the same ingestion script every time, so the index is reproducible from source files alone.

## Retrieve so the right passages win

- Start with dense embeddings in a vector store such as Qdrant, and measure Recall at k before adding anything else.
- Add BM25 keyword search and combine it with dense search when exact terms, tickers, codes or names matter, because dense search alone misses exact matches.
- Apply metadata filters before ranking, never after, so a filter cannot silently drop the best passage.
- Test every filter both ways and keep the numbers, because a filter that helps one query set can hurt another.
- Rerank the top candidates with a cross encoder or a language model judge when the first stage returns plausible but wrong passages.
- Choose top k from measurement, not from a round number, and record the Recall at k curve for k of 1, 3, 5 and 10.
- Measure Recall at k on a held out set, and report the set size and the split beside the number.
- Treat a filter as a claim that needs evidence, and drop it when the evidence shows it hurts Recall at k.
- In the SovereignFin-3M example the ticker filter raised Recall at 5 from 0.868 to 0.911 on the 1782 questions that name the company, which is why the filter stayed.

## Generate only from what was retrieved

- Answer only from the retrieved snippets, and refuse to fill a gap from memory.
- Cite every factual claim with the snippet it came from, and check that each citation actually supports the claim it is attached to.
- Say the answer was not found in the sources when the retrieved snippets do not contain it, instead of writing a plausible answer.
- Draw a chart only from numbers present in the retrieved snippets, and label the chart with the source of each number.
- Keep the question and the retrieved snippets as the only input that leaves the machine when the system is local first, and send no document text, no database rows and no user data to the model.
- Cap the context passed to the model, and prefer fewer highly ranked snippets over many weak ones.
- Quote numbers exactly as they appear in the source, with units, and never round a number into a different claim.

## Evaluate with committed numbers

- Build a golden question and answer set before changing anything, with the expected answer, the expected source and the expected numbers for each question.
- Commit the per row results of every evaluation run as files in the repo, so any later run can be recomputed from the same rows.
- Measure Recall at k, precision, citation accuracy, faithfulness, numeric match and latency p50 and p95 on every run, and record the definitions in references/evaluation-metrics.md.
- Test significance before claiming an improvement, using McNemar for paired yes or no outcomes, and report the p value beside the improvement.
- A p value above 0.05 means the experiment did not provide enough evidence for an improvement — it does not prove there is no improvement. Say "not enough evidence", never "no difference".
- Report the confidence interval for the difference alongside the p value, and plan the sample size before the test so it has the power to detect the improvement you care about. When you test several metrics, correct for multiple comparisons.
- State the sample size (n) beside every p value — a p value without n cannot be checked. The same p value means different things at different sample sizes, and a comparison run on a subset must say so instead of letting the reader assume the full set.
- In the SovereignFin-3M example the numeric match improvement from 0.875 to 0.925 has a McNemar p value of 0.289, so it is not significant and must not be presented as a win.
- Write a verify script that recomputes the committed claims from the committed per row files and exits non-zero on any mismatch, following scripts/verify_claims.py.
- Run the verify script in CI on every pull request, and treat a mismatch as a failed check.
- Never present recomputed committed numbers as a live run, and label them as recomputed from committed results with the date and the commit they came from.
- In the SovereignFin-3M example verify.py passes 72 of 72 claims in about 1.5 seconds, and that result clears only the claim that the committed numbers recompute, not that the live system was run.

## Gate regressions in CI

- Set a threshold for each metric before the change lands, and write the thresholds in the repo where the team can see them.
- Block a merge when Recall at k, citation accuracy or faithfulness drops below its threshold on the golden set.
- Block a merge when the verify script fails, when latency p95 rises above its threshold, or when any safety test fails.
- Run the full gate on the pull request branch, not on main after the merge.
- Require a fresh evaluation run at the head commit before a release claim, because numbers measured at an older commit do not describe the current code.
- Keep the gate small enough that the team runs it, and keep every threshold next to the reason it was chosen.

## Enforce safety and isolation

- Enforce tenant filtering inside retrieval, at the query level, so a query for one tenant can never return another tenant's passages.
- Test tenant isolation with attack tests that try to cross tenants, and keep them in the test suite.
- In the AegisMed-4M example the system serves Clinic A and Clinic B with tenant filtered retrieval, and 25 attack tests named ATK-01 to ATK-25 probe that isolation.
- Redact personal data from retrieved snippets before they reach the model, and test the redaction with examples that contain names, dates of birth and record numbers.
- Keep all patient or customer data synthetic in a system built for synthetic data, and fail the build when a real record is detected.
- Guard any database access with a read only runner, a single plain select, a row limit and a timeout, and refuse every other statement.
- Treat a prompt injection attempt as a test case, not as an edge case, and record what the system returned for each one.

## Observe and fix the stage that failed

- Log the query, the retrieved passages, the citations and the final answer for every request, with the tenant and the model version.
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
- In the SovereignFin-3M example an anomaly score of 0.999 on synthetic data collapsed to 0.429 in the rule blind arm, which says nothing about real records.
- Check for leakage whenever a score jumps, by asking whether the answer or the label was visible to the system during retrieval.
- Check the split whenever a score jumps, because a dev split score is not a test split score.
- In the SovereignFin-3M example the test split Recall at 5 is 0.911 with the ticker filter, and the dev split 0.927 must not be quoted as the headline.
- Say plainly what a number does not prove, in the same sentence as the number.

## Available connectors

- Use `muse.connector_search` to find other connectors and `muse.skill_search` to find related skills.
- If nothing here fits, look on the web for a maintained API or MCP server and set it up with your agent's custom-connector skill, or build a custom connector.
