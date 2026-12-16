# Build and update a GraphRAG index

The build steps behind sections 2 to 5, 7 and 8 of the skill. Figures quoted here are the source's own, with the source type beside each.

## Extraction prompt skeleton

A starting point, not GraphRAG's own prompt. Fill the lists from your schema and keep the output a fixed JSON shape so it can be validated.

```text
You extract a knowledge graph from one text chunk.
Entity types: <type: one-line definition>, ...
Relation types: <type: one-line definition, direction>, ...
Return JSON only:
{ "entities": [{"name": "", "type": "", "description": ""}],
  "relations": [{"source": "", "target": "", "type": "", "description": "", "strength": 1}]}
Rules: names as written in the chunk; only the types listed; the source and target
of a relation are names from your entities list; state only what the chunk says;
return empty lists when nothing matches.
Chunk <chunk_id>:
<chunk text>
```

Gleaning follow-up, sent in the same conversation:

```text
Some entities or relations of the listed types may be missing from your last answer.
Return only the missing ones in the same JSON shape, or empty lists if none are missing.
```

- The GraphRAG paper first asks a yes or no question (forced with a logit bias) and continues only on yes, up to a set maximum. A provider with no logit bias can return a boolean field in structured output instead.
- GraphRAG's own code (its graph extractor, `max_gleanings` set to N) differs: it sends the first follow-up on every chunk without asking, then a yes-or-no check (continue only on `Y`) before each later follow-up. That is up to 2N calls per chunk (one extraction, N follow-ups, N − 1 checks), each resending the conversation so far.
- Store the chunk id with every record the model returns, before any merge.
- An entity seen in many chunks collects many descriptions; GraphRAG merges them with one more model call per entity and relation (`summarize_descriptions`). Keep every chunk id when you do.
- GraphRAG's `prompt-tune` command drafts domain prompts from your data; review them like code before use.

## Schema

- Entity and relation types come from the questions of section 1. Each type has a definition, a positive and a negative example, and a direction for relations.
- A type the model returns outside the list goes to a review queue. Add it to the schema, map it to an existing type, or drop it, and re-run only the affected chunks.
- Keep the schema under version control beside the prompts; a schema change is a re-index of the chunks it touches.

## Entity resolution

1. Key: the normalised name and type that `GRG-04` uses (see export-format.md).
2. Candidates: same key, a shared alias, or a near neighbour by string or embedding similarity. The similarity cut-off is your own setting: choose it on a labelled sample of pairs, never by eye.
3. Decide with evidence: both names, types, descriptions and two source chunks each; the answer is same, different or unsure, and unsure goes to a person.
4. Merge: keep one surviving id, take the union of chunk ids and aliases, re-summarise the description, repoint relation ends, and log `{from, to, reason, version}`.
5. Split a node that joins two things, and mark same-name entities that differ with `distinct_from`.
6. Measure merge precision and recall on the labelled pairs before every schema or threshold change.

The GraphRAG paper used exact string matching and notes that duplicates tend to land in the same community. They still split degree, rank and citations, so resolve them. The Neo4j GraphRAG for Python user guide offers an exact-match, a fuzzy (RapidFuzz) and a spaCy semantic resolver, and marks its graph builder as experimental.

## Storage

| Choice | Fits when | Watch |
| --- | --- | --- |
| Property graph in Neo4j | graph queries, Cypher, a vector index beside the graph | its GraphRAG for Python builder stores Document and Chunk nodes and links each entity to its chunk (the lexical graph) |
| PostgreSQL tables | you already run Postgres; neighbourhoods by recursive queries | one join table per citation list (entity to chunk, relation to chunk, summary to chunk) |
| PostgreSQL with Apache AGE | Cypher-like queries inside Postgres | check the extension supports your Postgres major version |
| Parquet files and a vector store | GraphRAG's own output (LanceDB was its default local vector store at version 1.0) | no transactions: write each version to its own folder |
| RDF triple store | public vocabularies, SPARQL, ontology reasoning | relation properties and provenance need reification or named graphs |
| Kùzu | none for a new build | repository archived in October 2025 |

Store, per record: chunks (id, document id, text, content hash, deleted, updated_at); entities (id, name, type, description, aliases, source chunk ids, distinct_from, updated_at); relations (id, source, target, type, description, weight, source chunk ids, updated_at); communities (id, level, parent, member ids, updated_at); summaries (id, community, text, cited entity ids, source chunk ids, built_at); and one graph version for the whole index. Embeddings sit beside the records they embed.

## Communities and summaries

- Hierarchical Leiden recursively splits communities until a size limit; GraphRAG's `cluster_graph` settings are `max_cluster_size`, `use_lcc` and `seed`. With `use_lcc` on, only the largest connected component is clustered: count the entities left with no community, because global search cannot see them.
- The Leiden paper shows Louvain can return badly connected and even disconnected communities, and Leiden guarantees connected ones (author self-eval in the paper's experiments).
- The GraphRAG paper's summaries work bottom-up: a leaf community fills its context with element summaries ranked by degree until the token limit; a higher level uses its members' summaries when they fit and swaps in sub-community summaries when they do not.
- A summary cites the entities and relations it uses. GraphRAG's reports carry a title, a summary, findings and a rank; keep the entity ids and chunk ids beside them so a reviewer can verify grounding (`GRG-07`).

## Incremental update

1. Hash every document. New hash: new document. Changed hash: retire its old chunks and chunk it again. Missing document: retire its chunks.
2. Retire means `deleted: true` on the chunk and removal of its id from every entity, relation and summary; drop an entity or relation left with no chunk, and repoint or drop the relations that touched a dropped entity.
3. Extract the new chunks only, then resolve the new entities against the existing ones (section 3 of the skill).
4. Recompute communities on the whole graph; the clustering costs no model call. Match new communities to old ones by member overlap. A community whose members and evidence are unchanged keeps its summary; any other is re-summarised and stamped with the new version.
5. Bump `graph_version`, set `updated_at` on every changed record, run the check, and switch reads to the new version only when it passes. Keep the old version for rollback and never serve a mix of the two.

GraphRAG's `update` command computes the delta between an existing index and new content and merges it, writing to its own output folder (GraphRAG 1.0 post and CLI reference); its community tables carry `period` and `size` for those merges. The posts describe adding content: check how your version handles a deleted or edited document before relying on it. LightRAG describes an incremental update that merges new data into the existing graph without a full rebuild (the LightRAG paper).

## Indexing cost

- Model calls: chunks times up to 2N for extraction with `max_gleanings` N (chunks times 1 with gleaning off), plus one per entity or relation with several descriptions, plus one per community report, plus claim extraction if it is on. Each extraction call sends the prompt and the chunk; each follow-up and check also resends the conversation so far.
- Embedding tokens, priced separately: GraphRAG's embedding step covers chunk text, entity titles with descriptions, and the full text of community reports.
- Estimate on a sample of your own corpus with your provider's prices (token-economics-and-caching), then multiply out. Cache model calls by their input: GraphRAG reuses its cache when you re-index, so a re-run pays only for calls whose input changed.
- Microsoft's GraphRAG docs estimate graph extraction at roughly 75% of indexing cost (vendor claim).
- FastGraphRAG takes noun phrases and co-occurrence instead of model extraction and suits global, summary-style questions; Microsoft's docs call its graph noisier (vendor documentation).
- LazyGraphRAG indexing cost is identical to vector RAG and 0.1% of full GraphRAG (Microsoft Research post, November 2024, vendor self-eval).
- The GraphRAG paper's root-level summaries needed over 97% fewer tokens than summarising the source text directly (author self-eval, two datasets).
