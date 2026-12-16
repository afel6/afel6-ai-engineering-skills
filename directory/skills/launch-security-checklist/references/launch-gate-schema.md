# Launch-gate record schema

- Write one JSON file named `launch-gate.json` and keep it with the launch record. Use exactly these top-level keys: `product`, `version`, `date`, `surfaces`, `items`, `two_tenant_test` (only when `surfaces.storage_buckets` is true) and `launch_night`. `date` is an ISO date, for example 2026-12-05 (not `launch_date`).
- Set each key in `surfaces` to true when the product has it and false when not: `public_signup`, `user_sessions`, `redirects`, `uploads`, `storage_buckets`, `payments`, `custom_domain`, `passwords`.
- List every item in `items` exactly once with status `passed`, `waived` or `inapplicable`. Write each item as an object, for example `{"id": "confirm-emails", "status": "passed"}`, or with its waiver: `{"id": "backup-restore-test", "status": "waived", "waiver": {"reason": "restore drill booked after launch", "risk": "an untested restore may fail", "approver": "CTO", "expires": "2027-01-31"}}`.
  - An item with no surface is mandatory: pass or waive, never inapplicable. This holds for every id in the "No surface" list below, including login-rate-limit, dependency-audit, least-access, encryption-at-rest, backup-restore-test and security-headers.
  - A surface the product has: pass or waive, never inapplicable.
  - A surface the product lacks: mark it inapplicable with a written reason, never passed or waived.
- A waived item carries a `waiver` object with `reason`, `risk`, `approver` and `expires` (ISO date). An inapplicable item carries a `reason`.
- Write real text. A `reason`, `risk` or `approver` that holds only a placeholder fails (LGC-05 for a waiver, LGC-06 for an inapplicable item), and so does such a `product` or `version` (LGC-01). Placeholders, in any letter case, in fullwidth or other compatibility letters (`ＴＢＤ`), and with any punctuation around them: `TBD`, `TBA`, `TBC`, `TODO`, `FIXME`, `n/a`, `none`, `null`, `nil`, `unknown`, `xxx`, `placeholder`, punctuation alone (`-`, `?`, `...`), and a text that starts with `todo:` or `fixme:`. Any other text is read as written: the check does not judge whether a reason is a good one.
- A waiver must still hold on launch day: an `expires` date that has passed, or that falls before the launch date in `date`, fails LGC-05. An `expires` on the launch date itself passes. The check sets no upper limit on how far ahead a waiver may run; the approver decides that.
- Write each key once in an object. A key that appears twice in one object fails LGC-01, since JSON keeps only the last one and a reader may see the first.
- A key in `surfaces` outside the eight names above is reported as a warning (LGC-09) and fails under `--strict`: no item depends on it, so a misspelt surface (`storage_bucket`) would otherwise look recorded.
- An item whose id is not in the catalogue is reported as a warning (LGC-09) and fails under `--strict`. If its status is anything but `passed`, `waived` or `inapplicable` (for example `failed`), it also fails LGC-04 without `--strict`: a check the record says failed never passes the gate.

## Item ids

- No surface (mandatory): confirm-emails, login-rate-limit, restrict-api-keys, secret-scanning, protect-main-branch, outdated-package-alerts, dependency-audit, key-list, own-login-per-teammate, least-access, remove-access-on-leaving, encryption-at-rest, backup-restore-test, security-headers, privacy-policy, data-collection-statement.
- passwords: leaked-passwords, min-password-length.
- public_signup: captcha-signup, signup-spike-alert.
- user_sessions: auto-logout.
- redirects: restrict-redirects.
- storage_buckets: lock-storage-buckets, two-user-storage-test.
- uploads: cap-upload-sizes.
- custom_domain: lock-registrar.
- payments: payment-fraud-checks.

## Two-tenant test

When `surfaces.storage_buckets` is true, record `two_tenant_test` as an object holding a `steps` list, with one object per step: `"two_tenant_test": {"steps": [{"id": "user_a_read_own", "expected": "allowed", "observed": "allowed", "passed": true}, ...]}`. A bare list, or step ids used as keys, fails LGC-07. The step ids and their expected results:

- `user_a_read_own`: User A reads Tenant A's invoice (allowed).
- `user_b_read_other_denied`: User B is refused Tenant A's invoice (refused).
- `user_b_read_own`: User B reads Tenant B's invoice (allowed).
- `user_b_write_other_denied`: User B is refused a write to Tenant A's invoice (refused).
- `invoice_unchanged_after_denied_write`: Tenant A's invoice is unchanged (unchanged).

Record `expected` before the test and `observed` after it. Mark a step passed only when they match.

Write both as a plain result. The check (LGC-07) does not understand sentences: it reads each text as a plain result of the step's outcome or not at all, and a step it cannot read fails with a message asking for the plain form. Every word must come from the list for that outcome:

- refused: `refused`, `refusal`, `denied`, `denial`, `forbidden`, `blocked`, `rejected`, `rejection`, `unauthorized`; the codes `401`, `403`, `404`; `not found`, `access denied`, `permission denied`; `error`; and, as detail beside one of those, `no body returned` or `invoice not modified`.
- allowed: `allowed`, `permitted`, `granted`, `ok`, `success`, `successful`, `succeeded`; any 2xx code; `access`, `read`.
- unchanged: `unchanged`, `unmodified`, `intact`, `identical`, `same`, `match`, `matches`, `matched`; `same as before`, `no differences`, `no changes`, `nothing changed`, `not changed`, `not modified`; `invoice`, `record`, `row`, `file`, `data`, `original`.
- for every outcome: `http`, `status`, `code`, `response`, `request`, `returned`, `with`, `the`, `a`, `is`, `was`, in any letter case, with `, ; : ( ) - / .` between clauses.

So `refused (403)`, `404 Not Found`, `403 Forbidden - no body returned`, `allowed (200 OK)` and `same as before, nothing changed` pass, and `expected` and `observed` may differ in wording (`denied (403)` and `403 denied`). Any other word, number or character fails the step: `refused: false`, `not refused`, `expected 403, got the invoice body`, `identical except the amount field`. Two limits: an honest result written as a longer sentence fails too (rewrite it in the plain form), and a plain result is taken at its word, since the check reads the record and does not run the test.

## Launch night

`launch_night` holds these keys as true or false: `build_frozen`, `rollback_ready`, `privacy_policy_live`, `session_test_passed`, `payment_test_passed`, `refusal_tests_passed`.

- `build_frozen` and `rollback_ready` are true for every launch.
- `privacy_policy_live` is true for every launch, unless the `privacy-policy` item is waived: the waiver (checked like any other, LGC-05) then covers it.
- `session_test_passed` is true when the product has user sessions.
- `payment_test_passed` is true when the product takes payments.
- `refusal_tests_passed` is true when the product has a redirect, upload or storage surface.

Read each finding by its field path, for example `items[2].waiver.expires` or `two_tenant_test.steps[3].passed`. A finding quotes a value only where the value is the problem (an item id, a status, an expiry date, a step's `expected` or `observed` text, a key), cut to 60 characters; it never quotes a `reason`, a `risk` or an `approver`. Exit codes: 0 the gate passes, 1 a check failed (with `--strict`, also a warning), 2 the file could not be read, is not valid JSON or is nested too deeply to read.
