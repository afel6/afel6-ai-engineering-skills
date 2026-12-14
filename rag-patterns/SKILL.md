---
name: rag-patterns
description: "Use when choosing or changing a RAG retrieval design: keyword/BM25, semantic, hybrid, GraphRAG, corrective, Self-RAG, agentic, cache-augmented, multimodal, or section-tree retrieval for long structured documents, starting simple and moving up only on a measured failure. Not for evaluating or gating a running pipeline (rag-quality) or vector-database tuning (qdrant:*)."
---

# RAG Patterns

Choose the simplest retrieval pattern that fixes a measured failure. Metrics and gates live in rag-quality; the measurement method lives in evals-and-testing.

Sources: Semantic, Hybrid, GraphRAG, Corrective, Self-RAG, Agentic and Multimodal follow Shirin Jam's short guide "All the RAG in 45 seconds". Keyword is the standard BM25 baseline. Cache-Augmented Generation is from Chan and colleagues (arXiv:2412.15605). Section-tree retrieval draws on STAIR and PageIndex.

Scripts need Python 3.10+ (`python` on Windows; use `python3` if `python` is missing).

## Start simple and move up only on measured failure

- Start with a keyword search baseline when the corpus has exact identifiers, codes, names or tickers, and with Semantic retrieval when the questions are about meaning and paraphrase. Choose the starting pattern by where the evidence lives; the patterns below are independent choices, not a ladder.
- Validate the routing decision before adopting a complex pattern. Write a record with these fields, then run `python "${CLAUDE_SKILL_DIR}/scripts/rag-route-check.py" route.json` and read the ROUTE-01 to ROUTE-06 findings:
  - the keyword baseline and the candidate pattern, measured on the same questions;
  - quality, cost and latency per query for both;
  - thresholds pre-registered before the run;
  - the adoption decision.

  Example record, from the script's docstring (illustrative figures, not from any run):

  ```json
  {"question_set": "golden-100",
   "n_questions": 100,
   "current_pattern": "keyword",
   "candidate_pattern": "agentic",
   "baseline": {"pattern": "keyword", "correct": 78,
                "n_questions": 100, "latency_p50_ms": 420,
                "cost_per_query_usd": 0.004},
   "candidate": {"pattern": "agentic", "correct": 86,
                 "n_questions": 100, "latency_p50_ms": 2100,
                 "cost_per_query_usd": 0.031},
   "thresholds": {"min_quality_gain": 5,
                  "max_latency_p50_ms": 3000,
                  "max_cost_per_query_usd": 0.05,
                  "pre_registered": true},
   "decision": "adopt",
   "run_id": "run-2026-12-05-a"}
  ```

- A record missing the baseline, the paired cost and latency table, or the pre-registered thresholds fails the check. A decision of "adopt" also fails when the candidate's correct count minus the baseline's correct count is below min_quality_gain, or when the candidate's p50 latency or cost per query is above its pre-registered maximum. Three more things fail it: a negative threshold, a min_quality_gain between 0 and 1 (it is a count of correct answers, not a rate), and a candidate arm that is the baseline's pattern or is not the pattern named in candidate_pattern. An "adopt" with no gain in correct answers fails unless the candidate is faster or cheaper. A record with no run_id or question_set gets a warning. A record that states a key twice in one object fails as unreadable (ROUTE-01), because a JSON reader keeps only the last value. The check compares raw counts against thresholds only. It does not test significance, so a pass is not the paired per-question evidence a real decision needs. Before adopting, run the exact McNemar test from evals-and-testing on the per-question outcomes of both patterns, and record b, c and p beside the decision.
- Exit code 0 means no check failed and 1 means one did. `--strict` makes warnings fail too, `--json` prints the findings as JSON, and `--self-test` checks the skill's own example record.
- Exit code 3 means the script itself crashed. Treat the result as not checked and report the error text.
- Define the failure in words before changing the pattern, and name the questions the current pattern gets wrong.
- Move up only when a measured failure proves the simpler pattern cannot do the job.
- Change one thing at a time, and re-measure after each change.
- Keep the simpler pattern when the measurement shows no gain, because extra machinery costs maintenance on every query.

## Keyword

- Add BM25 keyword search first, so exact terms are caught before any embedding is built.
- Pick it when exact identifiers and codes matter (X117, a part number, a ticker, a person's name). A keyword match usually finds an exact code where vector search can miss it; a typo, another separator or a format variant will not match, so test identifier handling.
- Pay for re-indexing when documents change, and for misses: keyword search cannot find a paraphrase, so it is the wrong start when questions use other words than the documents.
- Test identifier handling: X-117 and x117 must find the X117 document, so normalising those variants is safe once proven. X118 is a different identifier, never normalised into X117.
- Test index freshness: change one document, update the index, and confirm the new text is found and the old text is gone. An incremental update is enough when it proves both; otherwise rebuild.
- Measure the keyword baseline before adding Semantic, so vector search has to beat a real number.

## Semantic

- Add vector similarity, so the system finds text with the same meaning even when the words differ.
- Pick it when questions use different words from the documents and exact terms do not matter.
- Pay for an embedding model and a vector store, and for keeping the embeddings current when documents change.

## Hybrid

- Add BM25 keyword search beside vector search, so exact terms are caught as well as similar meaning.
- Pick it when exact codes like X117, names or tickers matter and vector search alone misses them.
- Pay for tuning the blend of keyword and vector scores, and for re-tuning it when the corpus changes.

## GraphRAG

- Add connections between people, places and ideas across documents, so the system follows relationships instead of matching single passages.
- Pick it when the answer needs relationships across documents, such as who did what with whom.
- Pay for building and maintaining a graph, and for keeping it in step with the documents.
- Build, update and evaluate the graph with graphrag-knowledge-graph once this pattern is chosen.

## Corrective

- Add a separate evaluator that scores document relevance before passing context to the language model.
- Pick it when retrieved passages sound plausible but are off topic.
- Pay for an extra evaluation step on every query, and for the latency it adds.

## Self-RAG

- Add a model judgement of retrieval quality, and let the model decide if another search is needed.
- Pick it when some questions need a second search and others do not.
- Pay for extra model calls on the questions that search again, and for longer answers on those questions.

## Agentic

- Add an agent that picks tools and iterates searches based on findings, so the system can run several searches before answering.
- Pick it when the question needs several searches and tool calls that no fixed pipeline can plan in advance.
- Pay for step caps, tool scoping and tracing; an agent without them will loop, overspend or call the wrong tool.

## Cache-Augmented Generation

- Add it when the corpus fits the model's context window and changes rarely: preload the whole corpus once, precompute the key-value cache, and answer later questions from the cached state with no retrieval step. Source: Chan and colleagues, "Don't Do RAG: When Cache-Augmented Generation is All You Need for Knowledge Tasks", arXiv:2412.15605.
- Pick it when the knowledge base is of a limited and manageable size, so the whole corpus fits in context and the prefill cost is paid once however many questions follow.
- Pay for rebuilding the cache on every corpus change, because the cache holds exactly what existed at build time, and for storing the cached state between questions.
- Pay for the model attending over the whole cached context on every query: zero retrieval latency is not zero cost, and a narrow retrieved context can be cheaper per query.
- Skip it when the corpus changes often, does not fit the context window, or every answer must cite a retrieved passage, because the cache carries no retrieval trace.
- Compare it against the keyword baseline and plain RAG on the same questions with the same paired cost and latency table, and run the routing check on the record.

## Multimodal

- Add images, charts and tables as well as text, so retrieval can find answers that live outside prose.
- Pick it when the answer lives in a chart, a table or an image.
- Pay for parsing and storing non-text content, and for keeping it linked to the text around it.

## Section tree (long structured documents)

- Add whole-section retrieval addressed by the document's own table of contents and headings, passing the section path with the text.
- Pick it for long structured documents (books, filings, manuals, reports) when flat chunks return fragments or lose context, when questions need a whole section, and only when the headings are reliable.
- Pay a full read of every document to build the tree (on a large corpus narrow with hybrid search first), plus a fallback to flat chunks.
- Skip it for unstructured text, short documents and single-fact lookups.
- Measure section retrieval and answer support as two separate numbers against the flat baseline.
- Read references/structured-retrieval.md when you build or evaluate a section tree: build steps, fallbacks, the sources' reported figures and the measurement.

## RAG vs Graph RAG vs Agentic RAG

- This comparison follows a diagram by DailyDoseofDS.com: Avi Chawla, "RAG vs. Graph RAG vs. Agentic RAG", https://blog.dailydoseofds.com/p/rag-vs-graph-rag-vs-agentic-rag.
- Plain RAG: one retrieval pass; embed the documents, retrieve the most similar passages, pass them as context, answer.
- Graph RAG: entities and relationships extracted from the documents go into a graph database beside the vectors; the query retrieves nodes, relationships and passages.
- Agentic RAG: an agent picks tools (web search, a database, APIs), gathers context and loops until it has enough to answer.
- Decision order: plain RAG first, with the keyword baseline inside it when exact identifiers matter; Graph RAG when single passages cannot answer relationship questions; Agentic RAG when no fixed pipeline can plan the lookups.
- ILLUSTRATIVE (not from any run): plain RAG 78/100 correct at 420 ms p50 and 0.004 USD per query versus Agentic RAG 86/100 at 2,100 ms and 0.031 USD. A real decision needs paired per-question outcomes for both patterns on the same questions, with a run identifier, and adopts the complex pattern only when the gain is worth the latency and cost.

## Audit before you add a pattern

- Write down which pattern runs today and why, so the next change starts from a decision instead of a guess.
- Re-run the golden set after changing the pattern, and confirm the failing questions now pass without breaking the ones that passed before.
