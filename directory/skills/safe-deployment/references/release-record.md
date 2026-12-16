# Release record: field names and an example that passes

- The record is one JSON object. This example is the record `optional reference in the full repository --self-test` checks, and it passes with `--strict`:

```json
{"version": "1.4.2",
 "rollback_plan": {"mechanism": "kubectl rollout undo",
                   "target_revision": "42"},
 "canary": {"steps": [1, 5, 25, 50, 100],
            "promote_error_rate": 0.002,
            "rollback_error_rate": 0.005,
            "min_requests_per_step": 30000,
            "thresholds_registered_at": "2026-12-04T10:00:00Z",
            "deploy_started_at": "2026-12-04T10:05:00Z"},
 "migration": {"has_migration": true, "destructive": false,
               "backward_compatible": true,
               "same_release_as_dependent_code": false,
               "old_code_retired": false},
 "flags": [{"key": "new-checkout", "type": "temporary",
            "owner": "Raouf", "expires": "2027-01-31",
            "kill_switch": true}],
 "freeze": {"in_freeze": false, "exception": null}}
```

- What `optional reference in the full repository` reads, by check:
  - DEP-01: `version` must name a version: text that is not blank, a placeholder such as "TBD" or an unexpanded variable such as `${RELEASE_VERSION}`, or a build number. Every named field (owner, approver, mechanism) is read as a reader sees it: a value of only invisible characters (a zero-width space) names nothing, and two flag keys that differ only by one are the same key. The sections `rollback_plan`, `canary`, `migration`, `flags` and `freeze` must all be present. An empty object fails.
  - DEP-02: `rollback_plan.mechanism` and `rollback_plan.target_revision` must be non-empty, and the target revision must not be the `version` being deployed.
  - DEP-03: `canary.promote_error_rate`, `canary.rollback_error_rate`, `canary.min_requests_per_step` and `canary.steps` must be present; the two rates must be fractions from 0 to 1 with the promote rate not above the rollback rate, `min_requests_per_step` must be a positive whole number and `steps` a non-empty list of percentages that rise from one step to the next. A rollback rate of 1 fails, because the canary could then never roll back. `canary.thresholds_registered_at` must be an ISO 8601 timestamp, and the record fails when it is later than `canary.deploy_started_at`. A missing `deploy_started_at` is a warning. So is a `steps` list that does not end at 100, a `steps` list with no step below 100, and a `min_requests_per_step` so small that a step at the rollback rate would show fewer than one failed request.
  - DEP-04: `migration.has_migration` must be present, and it, `destructive`, `backward_compatible`, `same_release_as_dependent_code` and `old_code_retired` must be JSON booleans where given: the text "no" fails. `has_migration` false with `destructive` true fails as a contradiction. When `has_migration` is true, the record fails when `destructive` and `same_release_as_dependent_code` are both true, when `destructive` is true and `old_code_retired` is not, and when `backward_compatible` is not true unless `destructive` and `old_code_retired` are both true (the contract step).
  - DEP-05: `flags` is a list of objects. Each flag needs a `key` that appears once and a named `owner`. `type` must be "temporary" or "permanent". A temporary flag needs `expires` as an ISO date, and the record fails when that date is before the day of `canary.deploy_started_at` (or before today when the record has no start time). A flag with no `type` is a warning and is held to the same expiry rule as a temporary flag. `kill_switch` is not checked.
  - DEP-06: `freeze.in_freeze` must be true or false; a missing or null value fails. When it is true, `freeze.exception` must be an object with a named `approver`. A `freeze` that is not an object fails.
  - DEP-07: not a check that can fail. It is the summary line the script prints (and puts in the `--json` output) for a record it could read: how many required fields it checked across how many of the six sections, with the version beside it. It is labelled PASS. Read the count: a record with a section missing shows fewer than 6 of 6 sections, and DEP-01 fails beside it.
- `--self-test` needs no record. It prints DEP-S1 (the example record above passes every check) and DEP-S2 (thresholds registered after the deploy started fail DEP-03).
- The script ignores fields it does not read. Warnings fail the run only with `--strict`. Exit 0 means no failing check. 1 means at least one check failed; that includes a record that cannot be read, is not valid JSON, is empty, or writes the same key twice in one object (DEP-01; a JSON reader would keep only the last value). 2 means the path does not exist, a folder does not hold exactly one `.json` file, or the `--waivers` file cannot be read. 3 means the script itself crashed.
