# Launch-gate record schema

- Write one JSON file named `launch-gate.json` and keep it with the launch record. Use exactly these top-level keys: `product`, `version`, `date`, `surfaces`, `items`, `two_tenant_test` (only when `surfaces.storage_buckets` is true) and `launch_night`. `date` is an ISO date, for example 2026-12-05 (not `launch_date`).
- Set each key in `surfaces` to true when the product has it and false when not: `public_signup`, `user_sessions`, `redirects`, `uploads`, `storage_buckets`, `payments`, `custom_domain`, `passwords`.
- List every item in `items` exactly once with status `passed`, `waived` or `inapplicable`. Write each item as an object, for example `{"id": "confirm-emails", "status": "passed"}`, or with its waiver: `{"id": "backup-restore-test", "status": "waived", "waiver": {"reason": "restore drill booked after launch", "risk": "an untested restore may fail", "approver": "CTO", "expires": "2027-01-31"}}`.
  - An item with no surface is mandatory: pass or waive, never inapplicable. This holds for every id in the "No surface" list below, including login-rate-limit, dependency-audit, least-access, encryption-at-rest, backup-restore-test and security-headers.
  - A surface the product has: pass or waive, never inapplicable.
  - A surface the product lacks: mark it inapplicable with a written reason, never passed or waived.
- A waived item carries a `waiver` object with `reason`, `risk`, `approver` and `expires` (ISO date). An inapplicable item carries a `reason`.
- Write real text. `reason`, `risk` and `approver` must not be placeholders, nor should `product` or `version`. Avoid values such as `TBD`, `TODO`, `n/a`, `none`, `unknown`, punctuation alone or equivalent fullwidth text. A human reviewer must assess whether the reason is adequate.
- A waiver must still hold on launch day: its `expires` date must not have passed and must be on or after the launch date. The approver decides how far ahead a waiver may run.
- Write each key once in an object. Duplicate JSON keys are ambiguous because readers may retain only one value.
- Use only the eight documented `surfaces` keys and the listed item ids. Review any unknown or misspelled key explicitly rather than assuming it satisfies an item.
- Each item status must be `passed`, `waived` or `inapplicable`; a failed or unknown status never satisfies the gate.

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

Write both as a plain result that clearly states the expected and observed outcome, such as `refused (403)`, `allowed (200 OK)` or `unchanged after denied write`. Review the evidence from the actual test; a record is taken at its word and does not run the test.

## Launch night

`launch_night` holds these keys as true or false: `build_frozen`, `rollback_ready`, `privacy_policy_live`, `session_test_passed`, `payment_test_passed`, `refusal_tests_passed`.

- `build_frozen` and `rollback_ready` are true for every launch.
- `privacy_policy_live` is true for every launch, unless the `privacy-policy` item is waived: the waiver (checked like any other, LGC-05) then covers it.
- `session_test_passed` is true when the product has user sessions.
- `payment_test_passed` is true when the product takes payments.
- `refusal_tests_passed` is true when the product has a redirect, upload or storage surface.

Review each field path in the record, including item status, waiver expiry, two-tenant expected and observed outcomes, and launch-night checks. Keep sensitive rationale and approver details out of shared findings unless needed.
