# Leakage channels

A permission filter on the top-k list is one control. Restricted content also travels through
everything that is built from the index or from a query. OWASP's Top 10 for LLM Applications 2025
lists the risks as LLM02 Sensitive Information Disclosure (it asks for least-privilege access to
data) and LLM08 Vector and Embedding Weaknesses (unauthorized access and data leakage, cross-context
leaks in multi-tenant vector stores, embedding inversion; it asks for permission-aware vector stores,
partitioned datasets and immutable retrieval logs).

| Channel | How it leaks | Control | Checked by |
| --- | --- | --- | --- |
| Retrieved text | a restricted chunk in the top k | pre-filter in the index | PAR-04 `returned` |
| Reranker and model context | the untrimmed set is reranked or put in the prompt | trim first; send only permitted ids | PAR-04 `context` |
| Citations and snippets | a citation or snippet from a document outside the returned set, or built before trimming | cite only from the permitted, returned set | PAR-04 `cited` (readable, and from the returned set) |
| Answer text | the model saw restricted text, or says "there is a document about X you cannot see" | it never sees it; a refusal names nothing hidden | adversarial tests |
| Semantic and response caches | a cached answer served to a principal with other permissions; a near-duplicate question matches another user's entry | do not cache restricted answers, or key by tenant, permission set (or principal) and ACL version; drop on revocation | PAR-06 (no ACL or index version in the scope: a warning) |
| Embeddings | vectors copied to a client, an export or a shared store; inversion recovers text | same ACL as the text; no raw vectors out | human review |
| Scoring statistics | term statistics over the unfiltered index reveal what the filtered-out documents contain | per-tenant index where it matters | human review |
| Counts, facets, aggregations | "12 results" or a facet value for documents the user cannot open | compute after the filter | human review |
| Suggestions and autocomplete | completions built from every user's documents or queries | build per tenant and permission set | PAR-04 `suggested` |
| Logs and traces | passage text or answers in a log many people can read | ids, not text; access-restricted | PAR-08 warning (text found by field name, at any depth) |
| Analytics | top queries or popular documents across tenants | aggregate per tenant | human review |
| Errors | "access denied" for an existing document, "not found" for a missing one | one reply for both | adversarial tests |

## Embeddings are text

Morris et al., "Text Embeddings Reveal (Almost) As Much As Text" (EMNLP 2023, arXiv:2310.06816,
author self-eval), recovered 92% of 32-token inputs exactly from their embeddings in the
authors' setting, and recovered full names from embeddings of clinical notes. Treat a vector as the
text it came from: same ACL, same retention, same deletion, no bulk export to a client.

## Scores, counts and suggestions

Azure's security-filter page says a filter limits which documents are returned and counted but
does not change the statistics used for BM25 relevance scoring. Elastic's DLS page says document
level security does not affect the global index statistics used for relevance scoring, that
aggregations can still return information about the whole index, and that suggesters are ignored
under document-level security. Azure's docs say autocomplete and suggest are not available on
indexes that enforce sensitivity labels. If those side channels matter for your data, use a
per-tenant index and build suggestions per tenant.

## Caches

The safe default comes from product-ai-architecture: never cache an answer that depends on the user
or the tenant. If a cache is needed:

- the key holds the tenant and either the principal or a fingerprint of the permission set (the
  user's groups that appear in any ACL), plus the ACL or index version the answer was built on;
- a semantic cache matches only inside that scope, never across it;
- a revocation, a group change or a document ACL change drops the affected entries;
- log the cache layer, key and scope per query so PAR-06 can find a key shared across scopes.

## Prompt injection

A retrieved document or a user message can ask the model for another user's data. The defence is
structural: the retriever and every tool run as the asking principal, so there is nothing else to
fetch. Never give the model a tool argument that selects the tenant or the principal. Tool rules are
agent-harness-safety's job; this skill keeps the retrieval path bound to the caller.
