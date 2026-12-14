# ACL-aware indexing and permission sync

The index holds a copy of every permission it enforces. This file is about making that copy
complete (every chunk carries it), correct (no chunk wider than its source) and fresh (changes
arrive within a stated window).

## What every chunk carries

| Field | Why |
| --- | --- |
| `tenant` | the hard boundary; checked on every query before anything else |
| `source` system and source item id | where the permission came from, for re-sync and audit |
| `allow` and `deny` (user and group ids) | the effective ACL of the source document, flattened |
| `acl_version` | which ACL the chunk holds; changes whenever the document's ACL changes |
| `acl_changed_at`, `acl_synced_at` (on the document) | how stale the copy may be |
| `namespace` (when tenants are split) | which per-tenant index or namespace holds it |

Copy these from the document when you chunk, embed or summarise. A derived item (a summary, a
table extracted as its own row, a generated question, a parent-child pair) inherits the narrowest
ACL of everything it was made from. A chunk may be narrower than its document, never wider.

Azure's document-level access docs for Foundry IQ (Azure AI Search) make two points that hold
for any engine: when a pipeline splits documents into chunks, the permission fields must be written
onto every chunk, and permission fields may come only from the connector's own permission metadata,
never from document content, custom metadata or an enrichment step. A document key is not an
authorization boundary.

## Inheritance

Most sources inherit permissions (site, library, folder, parent page, shared drive). Resolve the
effective ACL at ingest and store the result on the document and its chunks; do not ask the model
or the query to walk the hierarchy. Recompute when:

- the document moves (a move is a permission change: the old ACL must leave the index with it);
- a parent's ACL changes (every descendant changes, even if its own item did not);
- inheritance is broken or restored on the item.

A share link that anyone with the link may open is its own principal, never "everyone in the
tenant". Map source-specific "everyone" groups to an explicit group id so that a test can find them.

## Group expansion

Store group ids on chunks, not the users in them; a membership change then needs no re-index.
Resolve the user's groups, including nested groups, at query time from the identity provider, or
from a membership cache with its own stated staleness window. If the lookup fails, return nothing:
an empty group list is not "no restriction".

User and group ids share the one `allow` list, so keep them distinct: a user whose id equals a
group's id reads everything that group may read. Exports that use names or emails rather than
opaque ids collide most easily (a `finance` service account beside a `finance` group); give each
kind a prefix such as `user:` and `group:`.

Large group lists hit engine limits: Azure's security-filter pattern notes a cap on values in one
`search.in` call, and Pinecone's multitenancy page advises against filters on large lists of user
ids. Use groups, not users, in filters; split very large lists as the engine's docs describe.

## Relationship-based and attribute-based models

- Relationship-based access (ReBAC) follows Google's Zanzibar paper (USENIX ATC 2019), which keeps
  authorization decisions consistent with the causal order of user actions. OpenFGA and SpiceDB are
  open implementations. Neither stores your documents, so retrieval must combine them with the index;
  OpenFGA's "Search with permissions" page gives three ways, set out in `references/query-enforcement.md`.
- SpiceDB's consistency docs explain the "new enemy" problem: a check answered from a stale cache
  after a permission change. Ask for at-least-as-fresh consistency with the token from the change
  when the answer must reflect a revocation.
- Attribute-based access (ABAC, NIST SP 800-162) decides from attributes of the user, the object and
  the environment. Index the object attributes the policy reads (department, clearance, region) on
  every chunk and turn the policy into an index filter; evaluating it after retrieval is post-filtering.

## Sync and staleness

- Apply ACL changes as events (change feed, webhook, audit log), and run a periodic full
  reconciliation that compares source ACLs with the index, because events get lost.
- Bump `acl_version` and set `acl_synced_at` on every write; keep `acl_changed_at` from the source.
- State the staleness window you accept (your own setting; no source gives one that fits every
  product) and measure the lag of every change against it. `${CLAUDE_SKILL_DIR}/scripts/acl-retrieval-check.py` PAR-07
  fails a change that took longer, including one that has not arrived yet.
- Vendor sync is not instant. Azure's docs say ADLS ACL changes are picked up by a roughly daily
  automatic refresh or an explicit resync, and that permission refresh gives no immediate revocation
  and no corpus-wide freshness guarantee. Plan for that gap.
- Close the gap for revocations with a query-time deny overlay: a small list of revoked principals
  and quarantined documents that every query checks before the next sync lands.
- A deleted source document leaves the index, every cache and every derived item in the same change.
