# Search modes and evaluation

Sections 6 and 8 of the skill in detail. Reported results here are the sources' own and are labelled; none of them transfers to your corpus without your own run.

## Search modes

| Mode | Starts from | Context it builds | Use for |
| --- | --- | --- | --- |
| Basic vector search | chunk embeddings | the top-k chunks | the baseline arm of every comparison |
| Local | entities whose description embeddings match the question | their chunks, relations, neighbours, community summaries and claims, ranked and fitted into one context window | questions about named entities |
| Global | community summaries of one chosen level | map: each batch of summaries gives points rated for importance; reduce: the top points form the answer | corpus-wide questions: themes, trends, comparisons |
| DRIFT | the top-k community summaries for the question | a broad first answer plus follow-up questions, each refined with local search; a confidence score decides whether to keep expanding | local questions whose answer needs wider context |
| Hybrid | chunk vectors plus a graph expansion | the top chunks, then the entities they cite and one or two hops of neighbours | mixed questions, when neither local nor vector alone is enough |

- Global search quality depends on the level: lower levels give more thorough answers at more model calls (GraphRAG docs). GraphRAG's `global_search` settings also include dynamic community selection (`dynamic_search_*`), which picks communities per question instead of a whole level.
- In the GraphRAG paper the map step scores each partial answer from 0 to 100 for helpfulness, drops the zeros and fills the reduce context from the highest scores down.
- LightRAG retrieves at two levels, low-level and high-level knowledge, over a graph combined with vectors, and updates incrementally (the LightRAG paper). LazyGraphRAG builds a concept graph without model calls and spends a per-query relevance-test budget instead (Microsoft Research post).
- GraphRAG's `query` command takes `--method local`, `global`, `drift` or `basic`.

## Routing and when the extra modes are worth it

- Route by question class: label a sample of real questions local or global, then route with rules or a small classifier, and report the router's accuracy on that sample beside the answer scores.
- Try DRIFT only when local answers on your set miss context that community summaries hold, and keep it only if it wins on the local set at a cost you accept. The GraphRAG docs say DRIFT draws on a wider variety of facts but give no figure.
- Try hybrid search when vector search finds the right chunk but misses the related entity one hop away. Keep it only if it beats both vector and local search on the same questions.
- A mode that does not beat basic vector search on its own question class is not kept for that class.

## Evaluation protocol

1. **Question sets.** Two labelled sets, local and global, written before the graph is built. Global questions can be generated as the GraphRAG paper does (personas, then tasks per persona, then questions per task) or with BenchmarkQED's AutoQ, whose classes cross data-driven and activity-driven questions with local and global scope. Keep a human-written subset and report it separately.
2. **Arms.** Plain vector RAG with the same chunks, the same answer model and the same context budget, against each GraphRAG mode you consider. Every arm answers every question; that is what `GRG-11` checks.
3. **Global answers.** Pairwise LLM judging of comprehensiveness, diversity and empowerment, with directness as a control (the GraphRAG paper). Show each pair in both orders, repeat trials, and score win 1, tie 0.5, loss 0 into a win rate (BenchmarkQED's AutoE does this). Calibrate the judge first: position, length and self-preference bias (judge-calibration).
4. **Claim counts.** The paper also counts distinct claims per answer for comprehensiveness and clusters of claims for diversity (author method); use it when a judge's preference alone is not enough.
5. **Local answers.** Correctness against a reference answer, or a set of assertions each answer must state (BenchmarkQED's assertions), scored per question.
6. **Citations.** Every cited chunk exists and is live (`GRG-10`), and supports the sentence it sits on; check support with rag-quality's claim checks or a calibrated judge.
7. **Cost and latency.** Tokens, calls and p50 latency per query for each arm, and the one-off indexing cost (token-economics-and-caching).
8. **Decision.** Paired tests from evals-and-testing: exact McNemar on per-question correct or incorrect, and a confidence interval on the pairwise win rate. Keep the graph only when it wins on the class it was built for and loses no more than a margin set before the run on the other class; record the decision with rag-patterns' routing record.

## Results the sources report

- The GraphRAG paper reports that its global approach beat a vector RAG baseline on comprehensiveness and diversity for global sensemaking questions over two datasets of about one and 1.7 million tokens (author self-eval, LLM judge).
- The LazyGraphRAG post reports comparable answer quality to GraphRAG global search at more than 700 times lower query cost (vendor self-eval, 5,590 news articles, 100 synthetic questions).
- The BenchmarkQED post reports LazyGraphRAG with higher win rates than a vector RAG baseline in nearly all of its comparisons (vendor self-eval, 1,397 news articles, 200 questions).

## Eval file for the checker

Write one question per line with its scope and each system's answer and citations; the format is in export-format.md. GraphRAG's own answers cite `[Data: Sources (...), Reports (...), Entities (...)]` by short id: map them to `cited_chunks` and `cited_summaries` as export-format.md says, or a grounded answer fails `GRG-10`. The checker tests that both scopes are present, that citations point at live chunks or existing summaries, and that the comparison is paired. It does not score the answers.
