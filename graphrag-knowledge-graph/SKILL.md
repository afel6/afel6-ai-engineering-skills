---
name: graphrag-knowledge-graph
description: "Use when building, updating or evaluating a GraphRAG knowledge graph once chosen: entity and relation extraction (schema, gleaning), entity resolution, graph storage, Leiden communities and summaries, local, global or DRIFT search, incremental updates, provenance, indexing cost, evals against vector RAG. Not for choosing a retrieval design (rag-patterns) or AtlasKV (memory-vs-rag-research)."
---

# GraphRAG Knowledge Graph

Build, run and evaluate a GraphRAG index once rag-patterns has chosen graph retrieval on a measured failure. Measuring a running RAG system stays in rag-quality, parsing the input files in document-ingestion-and-ocr, and a knowledge graph loaded into model attention (AtlasKV) in memory-vs-rag-research.

Sources, by title (entries in the repo's SOURCES.md): Edge and colleagues, "From Local to Global: A Graph RAG Approach to Query-Focused Summarization" (arXiv:2404.16130); Traag, Waltman and van Eck, "From Louvain to Leiden: guaranteeing well-connected communities" (arXiv:1810.08473); Guo and colleagues, "LightRAG: Simple and Fast Retrieval-Augmented Generation" (arXiv:2410.05779); the Microsoft GraphRAG documentation; the Microsoft Research posts on LazyGraphRAG and BenchmarkQED; the Neo4j GraphRAG for Python user guide.

Scripts need Python 3.10+ (`python` on Windows; use `python3` if `python` is missing).

## 1. Write the questions before the graph

- Write the questions the graph must answer first, in two sets: local questions, whose answer sits in a few passages about named entities, and global questions, whose answer needs most of the corpus (its main themes, say).
- Run plain vector RAG on both sets first. Keep the graph only if it beats that baseline on the same questions (section 8).
- Derive the schema from the questions: a closed list of entity types and relation types, each with a one-line definition and an example. GraphRAG's default entity types are organization, person, geo and event; replace them for your domain.

## 2. Extract entities and relations

- One extraction call per chunk returns entities (name, type, description) and relations (source, target, type, description, strength) as structured output. Validate it, and send types outside the schema to a review list, never into the graph unseen.
- Every entity and relation keeps the ids of the chunks it came from. A record with no chunk id is not stored.
- Chunk size trades calls for recall: the GraphRAG paper found almost twice as many entity references with 600-token chunks as with 2400-token chunks (author self-eval, one dataset). Measure on a sample of your own.
- Gleaning asks the model whether entities were missed and runs another pass if so, up to a set maximum (`max_gleanings` in GraphRAG). Each round is one more call per chunk; raise it only when a labelled sample shows missed entities.
- Claim extraction is optional; GraphRAG leaves it off by default because its prompts need tuning.
- Prompt skeletons and the record to store: references/build-and-update.md.

## 3. Resolve entities

- Merge on a normalised key first: Unicode-normalised, case-folded, accents and Arabic vowel marks dropped, punctuation and spacing collapsed, same type. GraphRAG itself merges on exact title and type only.
- Then review near matches (string or embedding similarity) with their source chunks side by side; a model or a person confirms each merge. Never merge across types silently, and never merge X117 into X118.
- Keep an alias list and a merge log (old id to surviving id) so old citations still resolve. Two people who share a name stay two entities: mark each with `distinct_from` and say why.

## 4. Store the graph

- A property graph fits most GraphRAG work: Neo4j, or PostgreSQL with node and edge tables (the Apache AGE extension adds Cypher-like queries). Choose RDF and SPARQL only when you must link to standard vocabularies or need ontology reasoning.
- Kùzu, an embedded graph database, had its repository archived in October 2025 (last release 0.11.3); do not start a new build on it without a maintained fork you have checked.
- Store chunks, entities, relations, communities and summaries with their ids, chunk ids, versions and a deleted flag; the fields are listed in references/build-and-update.md.

## 5. Build communities and summaries

- Cluster with hierarchical Leiden, not Louvain: Leiden guarantees connected communities, while Louvain can return badly connected or even disconnected ones (Traag and colleagues). Fix the seed and record the maximum cluster size, so a rebuild is comparable.
- Level 0 is the root level. Each lower level splits its parent, and an entity sits in one community per level.
- Summarise bottom-up. Each summary names the member entities it draws on, cites their chunk ids and records the graph version it was built from.

## 6. Answer with the right search mode

- Local search starts from entities that match the question, then adds their relations, neighbours, chunks and community summaries. Use it for questions about named entities.
- Global search map-reduces over the community summaries of one level; lower levels give more thorough answers for more calls. Use it for corpus-wide questions.
- DRIFT search starts from the most relevant community summaries and refines with local follow-up questions. Try it when local questions need wider context, and keep it only if it wins on your local set.
- Hybrid search adds a graph-neighbourhood expansion to vector retrieval over chunks. Keep basic vector search as the baseline arm. Routing rules: references/search-and-eval.md.

## 7. Update incrementally

- Diff documents by content hash into new, changed and deleted. Retire the chunks of changed and deleted documents, remove their ids from every entity and relation, and drop records left with no chunk.
- Extract only the new chunks, resolve them against the existing entities, recompute communities, and re-summarise only the communities whose members or evidence changed, stamped with the new version.
- Keep the previous version until the new one passes the check below; GraphRAG's `update` command also writes the new index to a separate output folder. Procedure: references/build-and-update.md.

## 8. Know the cost and evaluate

- Estimate indexing cost on a sample before the full run: extraction calls are the chunk count times one plus the gleaning rounds, plus description and community summaries. Microsoft's GraphRAG docs estimate graph extraction at roughly 75% of indexing cost (vendor claim). Cache model calls so a re-run does not pay twice.
- Cheaper indexes exist: FastGraphRAG extracts noun phrases instead of calling a model, and LazyGraphRAG defers model calls to query time. Their cost figures are Microsoft's own (vendor self-eval) and are in references/build-and-update.md.
- Evaluate both question sets against plain vector RAG on the same questions: pairwise LLM judging of comprehensiveness, diversity and empowerment in counterbalanced order (calibrate the judge with judge-calibration first), directness as a control, citation correctness, and the paired test from evals-and-testing. Protocol: references/search-and-eval.md.

## 9. Run the check

```bash
python "${CLAUDE_SKILL_DIR}/scripts/graph-rag-check.py" graph.json
python "${CLAUDE_SKILL_DIR}/scripts/graph-rag-check.py" graph.jsonl --eval eval.jsonl --strict
python "${CLAUDE_SKILL_DIR}/scripts/graph-rag-check.py" graph.json --json
python "${CLAUDE_SKILL_DIR}/scripts/graph-rag-check.py" --self-test
```

The export format, every rule and how to map GraphRAG's own output tables are in references/export-format.md. Checks (`GRG-01`–`GRG-11`):

- `GRG-01` the export reads as records of the right types with unique ids.
- `GRG-02` every entity and relation cites at least one chunk that exists and is not deleted.
- `GRG-03` every relation's source and target is an existing entity.
- `GRG-04` (warning) two entities of one type share a normalised name and are not marked `distinct_from`.
- `GRG-05` members exist, no community is empty, and an entity sits in one community per level.
- `GRG-06` a root has no parent, every other community has a parent one level up, and its members are inside the parent's.
- `GRG-07` a summary belongs to a community, names only its members and cites live chunks of the community's own evidence; a community with no summary is a warning.
- `GRG-08` no summary is older than its community or a member entity, or newer than the graph.
- `GRG-09` (with `--eval`) the eval set holds local and global questions with unique ids.
- `GRG-10` every answer cites at least one live chunk or existing summary.
- `GRG-11` every system answers every question, so the comparison is paired; one system only is a warning.

Not checked, needs a person: whether an extraction is true to its chunk, whether a citation supports its sentence, whether a merge was right, whether the questions are a fair sample, and any part the export leaves out (named on the OK line). Exit `0` no failing check, `1` a check failed (`--strict` also fails on warnings), `2` bad usage or an unreadable, malformed or empty file, as one line with no traceback.
