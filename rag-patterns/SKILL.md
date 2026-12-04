# RAG Patterns

Use this skill whenever the user chooses or changes the retrieval pattern for a retrieval-augmented generation system, in any project and any domain. The seven patterns below come from Shirin Jam, an Applied AI Engineering Manager for Data, AI and ML, and her short guide called "All the RAG in 45 seconds". Cache-Augmented Generation is an eighth pattern, from Chan and colleagues rather than from Shirin Jam's guide. Start from a keyword baseline for exact identifiers and Semantic for meaning, and move up only when a measured failure proves the simpler pattern cannot do the job. For evaluation metrics follow the rag-quality skill, and for the measurement method follow the evals-and-testing skill. Shirin Jam audited her own open source projects with a model and counted 244 concepts [UNVERIFIED — secondary source] across 9 areas, which shows the audit habit rather than a target to hit.

## Start simple and move up only on measured failure

- Start with a keyword search baseline when the corpus has exact identifiers, codes, names or tickers, and with Semantic retrieval when the questions are about meaning and paraphrase. Choose the starting pattern by where the evidence lives, not by a fixed order — the patterns below are independent choices, not a ladder you must climb in order.

- Validate the routing decision before adopting a complex pattern: write the decision down as a record with the keyword baseline, the candidate pattern, both measured on the same questions with cost and latency per query, and thresholds pre-registered before the run, then run `python3 scripts/rag-route-check.py route.json` from the repo root and read the ROUTE-02 to ROUTE-05 findings in the output. A record missing the baseline, the paired cost and latency table, or the pre-registered thresholds fails the check, and an adoption the measured gain does not support fails it too.

- Define the failure in words before changing the pattern, and name the questions the current pattern gets wrong.

- Move up only when a measured failure proves the simpler pattern cannot do the job.

- Change one thing at a time, and re-measure after each change so you know what helped.

- Keep the simpler pattern when the measurement shows no gain, because extra machinery costs maintenance on every query.

## Keyword

- Add BM25 keyword search first, so exact terms are caught before any embedding is built.
- Pick Keyword as the first baseline when exact identifiers and codes matter, such as an identifier like X117, a part number, a ticker or a person's name — a keyword match usually finds an exact code, while vector search can miss it because the code has no meaning to embed. Usually, not always: a code with a typo, a different separator, or a format variant (X-117, X 117, x117) will not match the indexed form, so test identifier handling instead of assuming it.
- Pay for almost nothing: no embedding model, no vector store. You still pay for re-indexing when documents change — a changed document is not searchable until the index is updated, so update the index after every change (an incremental update is enough when it proves the new text findable and the old text gone) and check it is current before you trust a result. What you pay is also the misses: keyword search cannot find a paraphrase, so it is the wrong start when questions use different words from the documents.
- Test identifier handling before you trust the baseline: search for the code with a different separator (X-117) and in lower case (x117), and confirm the search finds the X117 document — those are formatting variants of the same identifier, so normalising them is safe. Then search for X117 and confirm the search does NOT return the X118 document: X118 is a potentially different valid identifier, never a formatting variant, so never normalise it into X117. The rule is: normalise formatting only after proving the variant maps to the same identifier — a different number is a different identifier until proven otherwise.
- Test document updates before you trust the index: change one document, update the index, and confirm the new text is found and the old text is gone. An incremental update satisfies the freshness check when it proves both — the new text searchable, the obsolete text gone — and a full rebuild is only needed when the incremental update cannot prove both. If the search still returns the old text, the index is stale — update it again and check before you ship.
- Measure the keyword baseline before adding Semantic, so the vector search has to beat a real number, not a guess.

## Semantic

- Add vector similarity, so the system finds text with the same meaning even when the words differ.

- Pick Semantic when questions use different words from the documents and exact terms do not matter.

- Pay for an embedding model and a vector store, and for keeping the embeddings current when documents change.

## Hybrid

- Add BM25 keyword search beside vector search, so exact terms are caught as well as similar meaning.

- Pick Hybrid when exact codes like X117, names or tickers matter and vector search alone misses them.

- Pay for tuning the blend of keyword and vector scores, and for re-tuning it when the corpus changes.

## GraphRAG

- Add connections between people, places and ideas across documents, so the system can follow relationships instead of matching single passages.

- Pick GraphRAG when the answer needs relationships across documents, such as who did what with whom.

- Pay for building and maintaining a graph, and for keeping it in step with the documents.

## Corrective

- Add a separate evaluator that scores document relevance before passing context to the language model.

- Pick Corrective when retrieved passages sound plausible but are off topic.

- Pay for an extra evaluation step on every query, and for the latency that step adds.

## Self-RAG

- Add a model judgement of retrieval quality, and let the model decide if another search is needed.

- Pick Self-RAG when some questions need a second search and others do not.

- Pay for extra model calls on the questions that search again, and for longer answers on those questions.

## Agentic

- Add an agent that picks tools and iterates searches based on findings, so the system can run several searches before answering.

- Pick Agentic when the question needs several searches and tool calls that no fixed pipeline can plan in advance.

- Pay for step caps, tool scoping and tracing, because an agent without those will loop, overspend or call the wrong tool.

- Give the agent the memory it needs, using working, semantic, episodic, procedural and retrieval memory as the concept list for what to store.

## Cache-Augmented Generation

- Add Cache-Augmented Generation when the corpus fits the model's context window and changes rarely: preload the whole corpus into the model's extended context once, precompute the key-value cache for it, and answer later questions from the cached state with no retrieval step at all. The idea comes from Chan and colleagues, "Don't Do RAG: When Cache-Augmented Generation is All You Need for Knowledge Tasks", arXiv:2412.15605.
- Pick Cache-Augmented Generation when the knowledge base is of a limited and manageable size, in the paper's words, so the whole corpus fits in context and the prefill cost is paid once no matter how many questions follow.
- Pay for rebuilding the cache on every corpus change, because the cached knowledge is exactly what was there at build time, and for storing the cached state between questions.
- Pay for the model attending over the whole cached context on every query: zero retrieval latency does not mean zero cost, and a narrow retrieved context can still be cheaper per query than a large cached one.
- Do not use Cache-Augmented Generation when the corpus changes often, when it does not fit the context window, or when every answer must cite a retrieved passage, because the cache carries no retrieval trace to cite.
- Compare Cache-Augmented Generation against the keyword baseline and plain RAG on the same questions with the same paired cost and latency table before adopting it, and run the routing check on the record as the section above says.

## Multimodal

- Add images, charts and tables as well as text, so retrieval can find answers that live outside prose.

- Pick Multimodal when the answer lives in a chart, a table or an image.

- Pay for parsing and storing non-text content, and for keeping it linked to the text around it.

## RAG vs Graph RAG vs Agentic RAG

- The comparison below follows a diagram by DailyDoseofDS.com that lays the three architectures side by side.

- Use plain RAG when one retrieval pass is enough: embed the documents, store the vectors in a vector database, retrieve the most similar passages for the query, pass them as context to the language model, and return the final response.

- Use Graph RAG when the answer lives in relationships: an LLM graph generator extracts entities and relationships from the documents, the graph and the vectors go into a graph database, the query retrieves nodes and relationships as well as passages, and the language model answers from both.

- Use Agentic RAG when the question needs several different lookups: the LLM agent picks tools such as web search, a database or APIs, gathers context from them, and loops back to the agent until it has enough to answer, then the language model gives the final response.

- Pick plain RAG first, with the keyword baseline inside it when exact identifiers matter, move to Graph RAG when single passages cannot answer relationship questions, and move to Agentic RAG when no fixed pipeline can plan the lookups in advance.
- Decide on a more complex pattern with a worked comparison, not a feeling: measure the simple pattern and the complex pattern on the same questions and compare quality, latency, and cost per query. The numbers below are ILLUSTRATIVE, not results from a run in this repo: they show how to make the comparison, and no run behind them is identified here. In the illustration, plain RAG answered 78 of 100 questions correctly at 420 ms p50 and $0.004 per query, while Agentic RAG answered 86 of 100 at 2,100 ms p50 and $0.031 per query. A real adoption decision needs real evidence in the same shape: the paired per-question outcomes for both patterns on the same question set, with a run identifier attached to the run that produced them, so anyone can tell which run the figures came from and re-check them. The complex pattern is adopted only when the quality gain is worth the latency and the cost: eight more correct answers for five times the latency and eight times the cost is a decision the team makes on purpose, with the numbers in front of them, not a default upgrade.

- Pay for the graph build and maintenance with Graph RAG, and for step caps, tool scoping and tracing with Agentic RAG, because an agent without those will loop, overspend or call the wrong tool.

## Audit before you add a pattern

- Audit what the system already covers before adding a pattern, and treat any concept count as a record of coverage rather than a target to hit.

- Write down which pattern the system uses today and why, so the next change starts from a decision instead of a guess.

- Re-run the golden set after changing the pattern, and confirm the failing questions now pass without breaking the ones that passed before.

## Available connectors

- Use `muse.connector_search` to find other connectors and `muse.skill_search` to find related skills.

- If nothing here fits, look on the web for a maintained API or MCP server and set it up with your agent's custom-connector skill, or build a custom connector.
