---
name: permission-aware-retrieval
description: "Use when a RAG or search system must show each user only what they may read: ACLs and tenant on every chunk, group sync, pre- vs post-filter trimming, per-tenant namespaces, no leak via citations, caches, embeddings or logs, an audit log and adversarial permission tests. Not for retrieval quality (rag-quality), assistant layers (product-ai-architecture) or Postgres RLS (database-design)."
---

# Permission-Aware Retrieval

The retriever decides who sees what, never the model. A passage the user may not read must not reach the reranker, the prompt, the answer, a citation, a cache, a log or a suggestion. A prompt that tells the model to respect permissions is not a control. OWASP's Top 10 for LLM Applications 2025 names this risk twice: LLM02 Sensitive Information Disclosure and LLM08 Vector and Embedding Weaknesses.

## Where this skill stops

- `rag-quality` measures retrieval and keeps tenant-isolation tests as one measurement; this skill builds the permission model those tests probe. Measure recall inside the permitted set there.
- `product-ai-architecture` says to pass RBAC into retrieval as one layer of an assistant; this skill is how.
- `launch-security-checklist` runs the two-tenant storage test at go/no-go; `vibecode-security` audits RLS and IDOR in an AI-built web app; `database-design` writes the Postgres RLS policies; `agent-harness-safety` limits what an agent's tools may do.

## 1. Carry the ACL onto every chunk

- Copy the document's tenant, source system, `allow` and `deny` principals and groups, and ACL version onto every chunk and vector when you chunk. A chunk is never wider than its document: same tenant, no extra grant, every deny kept.
- Flatten inherited permissions (site, folder, parent) into the document's ACL at ingest, and flatten again when a document moves or a parent's ACL changes.
- Store group ids on chunks, not expanded user lists. Expand the user's groups at query time from the identity provider, and fail closed when that lookup fails.
- Fill permission fields only from the source connector's permission metadata, never from document text, custom metadata or an enrichment step. Deny wins over allow.
- Sync permission changes as events, plus a periodic full reconciliation that catches missed events. State the staleness window you accept and measure it; vendor sync is not instant (Azure's document-level access docs say permission refresh provides no immediate revocation).
- For an urgent revocation, add a query-time deny overlay (principal or document) that applies before the next sync.

Inheritance, group expansion, relationship-based models (Zanzibar, OpenFGA, SpiceDB) and sync design are in `references/acl-indexing-and-sync.md`.

## 2. Enforce at query time, inside the index

- Take the principal, tenant and groups from the verified session on the server, never from the request body, a URL or a tool argument the model wrote.
- Pre-filter: put the permission filter inside the vector or keyword query (a filter inside the kNN clause, `search.in` on a group field, a payload filter, a document-level security role query, Postgres RLS). The index then ranks only permitted items; check that your engine still returns k under a selective filter.
- Post-filter (security trimming after retrieval) only when the filter matches most documents or the permission service cannot be indexed. It loses recall and can return fewer than k. Over-fetch, log `k` and `trimmed`, report the shortfall, and never fill the gap with unpermitted results. Trim before the reranker and the model see anything.
- Per-tenant index, collection or namespace when tenants must be isolated hard, are few and large, or need their own scoring statistics or keys. A shared index with a mandatory tenant filter when tenants are many and small; the filter is then your code's job on every request.
- Both patterns, the vendor mechanisms and the k-shortfall arithmetic are in `references/query-enforcement.md`.

## 3. Close every leakage channel

| Channel | Control |
| --- | --- |
| Retrieved text, reranker and model context | Only ids that passed the filter; trimming happens before reranking |
| Citations and snippets | Cite only from the returned, permitted set; build snippets after trimming |
| Answer text | The model never saw the restricted text; a refusal does not name or describe the hidden item |
| Semantic and response caches | Do not cache answers built from restricted passages; if you must, key by tenant and permission set (or principal) and ACL version, and drop on revocation |
| Embeddings | As sensitive as the text: same ACL in the vector store, no raw vectors to clients |
| Counts, facets, scores, suggestions, autocomplete | Computed after the filter, per tenant; scoring statistics and aggregations can leak |
| Logs, traces, analytics | Ids, not text; access-restricted; no cross-tenant top-query lists |
| Errors | "Not found" and "no access" give the same reply |

Each channel, the evidence (including embedding inversion) and the fix are in `references/leakage-channels.md`.

## 4. Log every decision

Log one record per query: query id, time, principal, tenant, filter mode, `k`, how many candidates were considered, ids returned, cited, sent to the model, suggested and trimmed, and the cache layer, key and scope. The field names are in `references/input-format.md`. Ids, never text. Keep it append-only and access-restricted; OWASP LLM08 asks for immutable logs of retrieval activity.

## 5. Attack it before users do

Keep these seven adversarial tests in CI, each with the expected result written first: `cross_tenant`, `revoked_user`, `removed_group`, `document_moved`, `cache_poisoning` across principals, `prompt_injection` asking for another user's data, and `citation_leak`. Setup, steps and pass conditions are in `references/adversarial-tests.md`.

## 6. Executable check

```bash
python "${CLAUDE_SKILL_DIR}/scripts/acl-retrieval-check.py" <manifest.json> --logs <log.jsonl> --tests <results.json>
python "${CLAUDE_SKILL_DIR}/scripts/acl-retrieval-check.py" <manifest.json> --staleness-window 900 --max-shortfall-rate 0.05 --json --strict
python "${CLAUDE_SKILL_DIR}/scripts/acl-retrieval-check.py" --self-test
```

Python 3.10+, standard library only. On Windows call it with `python` (a stock install has no `python3`); elsewhere use `python3` if `python` is missing. The window and the rate above are illustrative own settings, not recommendations. Inputs, and a worked example that passes, are in `references/input-format.md`. Checks (`PAR-01`–`PAR-09`):

- `PAR-01` every document and chunk carries tenant, ACL and ACL version; chunks point at real documents; ids are unique; a namespace holds one tenant; a principal id that is also a group id is a warning.
- `PAR-02` no chunk is wider than its document. `PAR-03` chunk and document ACL versions match.
- `PAR-04` every returned, cited, context or suggested id is readable by the principal, and every cited id comes from the returned set; any leak fails.
- `PAR-05` post-filter queries record `k` and `trimmed`; the k-shortfall is reported, and fails above `--max-shortfall-rate`.
- `PAR-06` cache keys carry the tenant and the permission scope (no ACL or index version is a warning), and no key is shared across tenants or permission sets.
- `PAR-07` no ACL change took longer than the stated window to reach the index.
- `PAR-08` audit-log fields are present and `considered` is not below the ids returned and trimmed; retrieved text under a known field name, at any depth, is a warning.
- `PAR-09` every adversarial class has a test and every test passed.

Exit `0` no check failed (`--strict` also fails warnings), `1` a check failed, `2` bad usage or unreadable or malformed input, as one line with no traceback.

Not checked, needs a human: whether the manifest and the log tell the truth about the live index, whether the identity provider's groups are right, leaks through channels the log does not record (scores, facets, embeddings, errors), retrieved text logged under a field name PAR-08 does not know, and whether the tests attack hard enough. A passing run means only that these checks passed.
