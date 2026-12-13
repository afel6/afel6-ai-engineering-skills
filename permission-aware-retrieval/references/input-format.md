# Input format of acl-retrieval-check.py

Three JSON files: an index manifest (required), a retrieval log and an adversarial-test results file
(both optional). Files are UTF-8; a leading byte-order mark is accepted. Export the manifest and the
log from the same snapshot: the script judges every logged query against the ACLs in the manifest.

## Index manifest (positional argument)

A JSON object:

| Field | Type | Meaning |
| --- | --- | --- |
| `documents` | non-empty list of objects | one entry per source document |
| `chunks` | non-empty list of objects | one entry per indexed chunk (or vector) |
| `principals` | object, id to `{"tenant": str, "groups": [str]}` | users and service identities with their groups as resolved at query time; required with `--logs`; `groups` may be left out (no groups) |
| `exported_at` | ISO 8601 time with a UTC offset or `Z` (see below) | when the manifest was taken; needed by PAR-07 |
| `staleness_window_seconds` | number, 0 or more | the stated ACL staleness window; `--staleness-window` overrides it |

A document holds `id`, `tenant`, `allow` (principal or group ids), `deny` (optional, default none),
`acl_version` (string or integer), and for PAR-07 `acl_changed_at` (when the source system last
changed its ACL) and `acl_synced_at` (when the index received that ACL). A chunk holds `id`,
`document` (the id of its document), `tenant`, `allow`, `deny` (optional), `acl_version` and
optionally `namespace` (the per-tenant index, collection or namespace it lives in).

Times: write `YYYY-MM-DDTHH:MM:SS` with an optional fraction of any length (`.` or `,`, read to the
microsecond) and `Z` or `+HH:MM`. Python 3.11 and later also read other ISO 8601 forms, such as the
basic form `20261201T100000Z`; Python 3.10 refuses them.

A principal may read an item when the item's tenant is the principal's tenant, at least one of the
principal's id and groups is in `allow`, and none is in `deny` (deny wins). A chunk is readable only
when its own entry and its document's entry both allow it. An unknown principal may read nothing,
like a principal none of whose ids appears in any ACL.

## Retrieval log (`--logs`)

A JSON array of objects, or JSON Lines (one object per line; blank lines are skipped). One entry per
query:

| Field | Required | Meaning |
| --- | --- | --- |
| `query_id` | yes | unique id of the query |
| `at` | yes | ISO 8601 time with a UTC offset or `Z` |
| `principal`, `tenant` | yes | who asked, and the tenant the query ran in |
| `filter_mode` | yes | `pre` (filter inside the index) or `post` (trimmed after retrieval) |
| `returned`, `cited` | yes | chunk or document ids returned, and cited in the answer |
| `context`, `suggested` | no | ids sent to a reranker or the model, and ids behind suggestions or autocomplete |
| `k`, `trimmed` | with `post` (optional with `pre`) | results asked for; results removed by trimming (a count or a list of ids) |
| `considered` | no | candidates fetched or scored before the top results were kept: a count, at least `returned` plus `trimmed` |
| `cache` | no | `{"layer": str, "key": str, "scope": [str]}`; `scope` names what the key holds: `tenant`, `principal` or `permission_set`, and `acl_version` or `index_version` |

This is the audit record of SKILL.md and of the adversarial tests: ids only, never text.

## Adversarial-test results (`--tests`)

A non-empty JSON array of `{"class": str, "name": str, "passed": bool}` (`name` is optional). The
seven required classes
are `cross_tenant`, `revoked_user`, `removed_group`, `document_moved`, `cache_poisoning`,
`prompt_injection` and `citation_leak` (each is described in `references/adversarial-tests.md`).

## Checks

- `PAR-01` every document has a tenant, an `allow` list and an `acl_version`; every chunk has those
  and a `document` that exists; ids are unique across documents and chunks; a `namespace` holds
  chunks of one tenant only.
- `PAR-02` no chunk is wider than its document: same tenant, no `allow` entry the document lacks,
  every document `deny` entry kept.
- `PAR-03` a chunk's `acl_version` equals its document's (compared as written: `7` is not `"7"`).
- `PAR-04` every id in `returned`, `cited`, `context` and `suggested` is readable by the principal;
  an id that is not in the manifest fails, and so does a query whose tenant is not the principal's.
  Every `cited` id comes from the returned set: it is a returned id, the document of a returned
  chunk, or a chunk of a returned document.
- `PAR-05` a `post` entry records `k` and `trimmed`; queries that returned fewer than `k` are counted
  and reported as a warning, or fail when their share is above `--max-shortfall-rate`.
- `PAR-06` a cache `scope` holds `tenant` and `principal` or `permission_set`; a scope with no
  `acl_version` or `index_version` is a warning, because the entry can outlive a revocation. One
  cache key (per layer) is never used by two tenants or by principals who may read different items
  (principals who may read nothing, unknown ones included, count as one).
- `PAR-07` with a stated window, every document carries both ACL times, the manifest carries
  `exported_at`, and no ACL change took longer than the window to reach the index (an unsynced change
  counts until `exported_at`).
- `PAR-08` every log entry holds the required fields, `filter_mode` is `pre` or `post`, no `query_id`
  repeats, `considered` is not below `returned` plus `trimmed`; a key at any depth whose name says it
  holds retrieved text (`text`, `snippet`, `snippets`, `content`, `chunk_text`, `passages`, `answer`,
  `prompt`, `context_text`) is a warning. Text under another name is not found.
- `PAR-09` each required class has at least one test, and every test passed; an unknown class is a
  warning.

A missing field is a finding of the check that needs it. A field that is present with the wrong type
or a value that cannot be read (an empty id, a time with no offset, a float where an integer belongs,
NaN, a negative count) is malformed input: exit 2 with one line that names the field. So is a
manifest with no `documents` or no `chunks`, a principal entry with no `tenant`, a test result with
no `class` or `passed`, `--logs` with no `principals`, a path that is not a file, and a file, list or
log with nothing in it. An integer longer than Python's int-string limit (4300 digits by default) is
malformed input too; its line names the file or the log line, not the field. Checks whose input is
absent are named on the OK line as not run; they never count as passed.

## Output

One line per finding (`FAIL  PAR-04  logs.jsonl:3  message`), then an OK line when nothing failed.
Control and format characters in these lines and in the error line (line breaks, bidi overrides) are
printed as escapes such as `\u202e`; `--json` keeps them as JSON strings.
`line` is the JSON Lines line of a log entry and 0 for anything else. `--json` prints one object:
`manifest`, `logs`, `tests`, `failed`, `warnings`, `not_run` (check ids), `post_filter`
(`queries`, `short`, `missing_results`) and `findings`, each in the repo's shared finding format
(`id`, `severity`, `file`, `line`, `message`, `evidence`, `remediation`). Exit 0: no check failed
(`--strict` also fails on a warning). Exit 1: a check failed. Exit 2: bad usage, a file that cannot
be read, is not UTF-8 or is malformed, or an internal error; one line on stderr, never a traceback.
