# Release record: field names and an example that passes

- The record is one JSON object. This example is the record `deploy-check.py --self-test` checks, and it passes with `--strict`:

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

- What `${CLAUDE_SKILL_DIR}/scripts/deploy-check.py` reads, by check:
  - DEP-01: `version` must be non-empty, and the sections `rollback_plan`, `canary`, `migration`, `flags` and `freeze` must all be present. An empty object fails.
  - DEP-02: `rollback_plan.mechanism` and `rollback_plan.target_revision` must be non-empty.
  - DEP-03: `canary.promote_error_rate`, `canary.rollback_error_rate`, `canary.min_requests_per_step` and `canary.steps` must be present; the two rates must be fractions from 0 to 1 with the promote rate not above the rollback rate, `min_requests_per_step` must be a positive whole number and `steps` a non-empty list of percentages. `canary.thresholds_registered_at` must be an ISO 8601 timestamp, and the record fails when it is later than `canary.deploy_started_at`. A missing `deploy_started_at` does not fail. A `steps` list that does not end at 100 is a warning.
  - DEP-04: `migration.has_migration` must be present. When it is true, the record fails when `destructive` and `same_release_as_dependent_code` are both true, when `destructive` is true and `old_code_retired` is not, and when `backward_compatible` is not true unless `destructive` and `old_code_retired` are both true (the contract step).
  - DEP-05: `flags` is a list of objects. Each flag needs an `owner`; a flag with `type` "temporary" needs `expires`. A flag with no `type` is a warning, and no expiry is enforced for it. `key` names the flag in the output; `kill_switch` is not checked.
  - DEP-06: when `freeze.in_freeze` is true, `freeze.exception` must be an object with a non-empty `approver`. A `freeze` that is not an object is a warning.
- The script ignores fields it does not read. Warnings fail the run only with `--strict`. Exit 0 means no failing check, 1 means at least one failed, 2 means the input could not be used, 3 means the script itself crashed.
