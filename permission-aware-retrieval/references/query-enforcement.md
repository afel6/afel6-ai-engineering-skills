# Query-time enforcement

## Who is asking

Take the principal, tenant and groups from the verified session on the server. Never read them from
the request body, a URL parameter, a header the client sets, or a tool argument the model wrote: a
prompt injection can write any of those. An agent that retrieves on a user's behalf carries that
user's identity, not a service identity that can read everything.

## Pre-filter or post-filter

| | Pre-filter (inside the index) | Post-filter (security trimming afterwards) |
| --- | --- | --- |
| Where | the permission filter is part of the vector or keyword query | the index returns top results, your code drops what the user may not read |
| Results | k permitted results when k exist | fewer than k when the top results were restricted (the k-shortfall) |
| Recall | measured inside the permitted set | lower: permitted items ranked below the cut are never fetched |
| Risk | a missing filter clause returns everything | the unfiltered set exists in memory and can reach a reranker, a log or the model |
| Use when | almost always | the filter matches most documents, or the permission service cannot be indexed |

Elastic's "Filter approximate kNN results" page states the difference for its engine: a filter
inside the kNN clause is applied during the approximate search so that k matching documents are
returned, while a post-filter runs after the kNN step and can return fewer than k.

When you must post-filter:

- over-fetch (ask the index for more than k), trim, and keep the top k that remain;
- size the over-fetch from the share p of candidates the principal may read: if readable items are
  spread evenly through the ranking, a fetch of n keeps about p·n, so ask for about k / p, capped at
  what the engine allows. Estimate p from past post-filter queries as (`considered` − `trimmed`) /
  `considered`. Illustrative arithmetic, not a measurement: k = 10 and p = 0.25 gives a fetch of 40;
  with a cap of 100 and p = 0.05 the user still gets about 5 of 10, so pre-filter that user instead;
- record `k`, `considered` (the number fetched), the number trimmed and the number returned for
  every query;
- report the share of short queries and the results missing; `--max-shortfall-rate` in
  `${CLAUDE_SKILL_DIR}/scripts/acl-retrieval-check.py` turns a stated limit into a gate;
- never fill the gap with unpermitted results, and trim before the reranker or the model sees the set;
- measure Recall@k inside the permitted set (rag-quality), or the shortfall hides as a quality drop.

## Mechanisms by engine

- **Foundry IQ (Azure AI Search).** The security-filter pattern stores principal ids in a filterable
  string-collection field and filters each query with `search.in`; marking the field not retrievable
  keeps it out of results but is not field-level security. Native document-level access evaluates the
  user's token, sent in the `x-ms-query-source-authorization` header, against indexed ACL, RBAC
  scope, SharePoint or sensitivity-label metadata.
- **Elasticsearch and OpenSearch document-level security.** A role carries a query that limits the
  documents its users can read, templated with the user's attributes (Elastic uses mustache templates
  over `_user`; OpenSearch substitutes `${user.name}` and `${user.roles}`). Elastic's page notes that
  suggesters are ignored under DLS, that aggregations can still reveal information about the whole
  index, and that DLS does not affect the global index statistics used for relevance scoring.
- **PostgreSQL row level security.** With RLS enabled and no policy, nothing is visible (default
  deny). Superusers and roles with BYPASSRLS skip it, and so does the table owner unless the table is
  set to FORCE ROW LEVEL SECURITY: connect the application as a role that cannot bypass it. Writing
  the policies is database-design's job.
- **Qdrant.** Its multitenancy guide keeps tenants in one collection, partitioned by a payload field
  with a keyword index marked `is_tenant`; separate collections only for a few tenants that need
  strict isolation. The tenant filter is your code's job on every request.
- **Pinecone.** One namespace per tenant; every read and write targets one namespace. Metadata
  filters in a shared namespace still scan the whole namespace, and the docs advise against filters
  on large lists of user ids.
- **OpenFGA, SpiceDB and other ReBAC services.** OpenFGA's "Search with permissions" page gives
  three ways: search then check each result (few results, or users can read most objects), keep a
  local index of permissions built from the change feed (users read many objects but a small share),
  or list the objects a user can read and pass their ids into the search (small accessible sets).

## Per-tenant index or shared index

| Choose | When |
| --- | --- |
| Per-tenant index, collection or namespace | isolation is contractual; few, large tenants; per-tenant keys, deletion or residency; scoring statistics must not mix tenants |
| Shared index with a tenant filter | many small tenants; cross-tenant search is a real feature; one schema |

Either way, check the tenant before anything else, and keep a two-tenant test in CI. A namespace that
holds two tenants' chunks (PAR-01) is a shared index that believes it is not.
