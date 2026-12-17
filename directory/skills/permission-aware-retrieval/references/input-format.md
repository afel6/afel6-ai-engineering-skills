# Manual permission-review records

Use synthetic JSON records to make permission behavior reviewable. This bundle contains no executable checker; compare the manifest, retrieval log and adversarial-test results manually. Export the manifest and log from the same snapshot.

## Index manifest

The manifest is a JSON object with non-empty `documents` and `chunks` lists. Record each document's `id`, `tenant`, `allow` principal/group ids and `acl_version`; optionally record `deny`, which defaults to no denies. For staleness review, include `acl_changed_at`, `acl_synced_at`, manifest `exported_at` and the stated `staleness_window_seconds`.

Each chunk records `id`, its parent document id, `tenant`, `allow`, `acl_version` and optionally its per-tenant `namespace`. Check ids are unique, every chunk names an existing document, and each namespace holds only one tenant.

Record query-time principals in a `principals` object keyed by id, with `tenant` and optional `groups`. User and group ids share one namespace, so give the two kinds distinct prefixes such as `user:` and `group:`.

A principal may read an item only when the tenant matches, at least one of the principal id or group ids appears in `allow`, and none appears in `deny` (deny wins). A chunk is readable only when both the chunk and its document allow it. Unknown principals read nothing.

Times should be ISO 8601 with a UTC offset or `Z`. Do not rely on naive timestamps; choose one format supported by the system and use it consistently.

## Retrieval log

Keep one entry per query as a JSON array or JSON Lines. Record:

- unique `query_id`, `at` timestamp, `principal` and query `tenant`;
- `filter_mode`, either `pre` (filter inside the index) or `post` (trim after retrieval);
- ids in `returned` and `cited`, and optionally `context` and `suggested`;
- for post-filtering, requested `k` and removed `trimmed` results; optionally record `considered` candidates;
- optional cache metadata: layer, key, scope (`tenant`, `principal` or `permission_set`) and `acl_version` or `index_version`.

The log is an audit record, not a content store. Record ids only; never include question text, snippets or answers.

## Adversarial test results

Record one object per test with `class`, optional `name` and boolean `passed`. Include at least one result for every class:

`cross_tenant`, `revoked_user`, `removed_group`, `document_moved`, `cache_poisoning`, `prompt_injection` and `citation_leak`.

See `adversarial-tests.md` for test design. Use synthetic data and record observed outcomes, not expected outcomes presented as if they were measured.

## Manual review criteria

- **PAR-01 — manifest structure:** each document and chunk has required ids, tenant, allow list and ACL version; ids are unique; chunks reference existing documents; namespaces are tenant-specific. Principal ids should not collide with group ids.
- **PAR-02 — inherited permissions:** a chunk must not be broader than its document. It has the same tenant, no additional allow entries and every document deny entry.
- **PAR-03 — version consistency:** each chunk's ACL version matches its document's.
- **PAR-04 — query isolation:** every returned, cited, contextual or suggested id exists and is readable by the principal. Query tenant matches principal tenant, and citations refer to returned chunks or their parent documents.
- **PAR-05 — post-filtering:** record requested `k` and removed results. Review queries returning fewer results than requested and decide a pre-registered maximum shortfall rate.
- **PAR-06 — cache isolation:** cache scope includes tenant and principal or permission set, plus ACL/index version. Never reuse one cache key across tenants or principals with different readable items.
- **PAR-07 — ACL freshness:** record change and sync times. Confirm no permission change took longer than the stated window to reach the index; an unsynced change counts as stale.
- **PAR-08 — audit log:** required fields are present, query ids are unique, and considered candidates are at least returned plus trimmed. Flag any text-bearing fields; do not assume content stored under another field name is safe.
- **PAR-09 — attack tests:** all seven required classes have tests and each passes. A missing test is unverified, not passing.

Malformed, empty or ambiguous JSON records are not evidence. Reject duplicate keys, invalid types, missing principals needed to interpret logs, timestamps without offsets, and counts that are negative or inconsistent. If optional records are absent, state that their checks were not performed; absence is never a pass.

## Worked review

For a synthetic fixture, use two tenants, a pre-filter and post-filter query, a cache entry whose scope carries `acl_version`, and a passing test for each of the seven adversarial classes. Prefix user and group identifiers with `user:` and `group:`. For example, adding `"d-payroll#0"` to the `context` list for `user:bob` should be rejected if Bob cannot read the payroll chunk.
