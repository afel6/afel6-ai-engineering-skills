---
name: safe-deployment
description: "Use when planning how a change reaches production: CI and environment gates, rolling vs canary vs blue-green, pre-registered rollback thresholds, what a kubectl rollback restores, feature-flag lifecycle, deploy freezes. Not for Dockerfile or CI YAML (ecc:deployment-patterns), migration safety (database-design) or running an incident (incident-response)."
---

# Safe Deployment

This skill covers the deploy itself: the pipeline from a merged commit to live traffic, the rollout strategy that limits how much of production sees a change first, the rollback, the flags, the freeze, and the release record.

The reason this skill exists is a number from the Google SRE Book, Introduction, Change Management: roughly 70 percent of outages are due to changes in a live system. A deploy is a change, a config push is a change, a flag flip is a change, and a schema migration is a change. The same book gives the three practices that make change safe, all automated: implementing progressive rollouts, quickly and accurately detecting problems, and rolling back changes safely when problems arise. Every section below is one of those three practices made concrete.

This skill does not repeat the other skills. For the security gate before launch, follow launch-security-checklist. For the pre-release run on real devices, follow real-world-testing. For measuring whether a change helped, follow evals-and-testing. For circuit breakers, SLOs and error budgets, follow system-design-fundamentals. For releasing agent behaviour, follow agent-production. For lock-safe schema changes, follow database-design. For running a live incident, follow incident-response.

## The rule underneath everything

- Ship one change at a time, small, reversible, and observed. A deploy that bundles a code change, a config change, a flag flip and a migration in one step cannot be diagnosed when it breaks, because four suspects changed at once, and it cannot be rolled back cleanly, because the rollback only undoes one of the four.
- Never deploy what you cannot undo. Before the deploy starts, name the undo for every part of the change: the code rolls back to a named revision, the flag flips to a named value, the migration is backward compatible so the old code still runs, the config has a previous version to restore. A part with no undo is a part that does not ship yet.
- Never deploy what you cannot see. (Full detail in `references/worked-checks.md`.)
- Write the decision down before the deploy, not after. The promotion and rollback thresholds, the expected duration of each step, and the person who decides are written into the release record before the first pod changes. A threshold chosen after the metrics are already moving is a rationalisation, not a decision.

## The pipeline: what runs when, and what blocks a merge

- The pipeline answers one decision: which checks must pass before a change may reach production, and who may override them. Everything else in this skill assumes the pipeline enforces that answer, because a rollout strategy cannot save a change that was never tested.
- On every push, run the fast checks: the unit tests, the linter, the type check, the executable standards for this repo, and the secret scan. These run on every push because they are fast enough to run on every push, and because a check that only runs sometimes is a check that gets skipped exactly when it matters.
- On every pull request, run the slow checks as well: the integration tests, the evaluation golden set, and the review. (Full detail in `references/worked-checks.md`.)
- On release, and only on release, run the deploy steps: build the artifact once, sign or tag it with a unique version, run the migration in the expand step if there is one, and roll it out by the strategy in the next sections. (Full detail in `references/worked-checks.md`.)
- What blocks a merge is the failing check, not a person. A failing test, a failing executable standard, or a failing evaluation gate blocks the merge, and unblocking it means fixing the change or fixing the check with a written reason, never skipping the check for this one merge.
- What blocks a deploy is the protection rule on the production environment. (Full detail in `references/worked-checks.md`.)
- Do not use a deploy as a test. (Full detail in `references/worked-checks.md`.)
- The trade-off is speed for safety. A pipeline with more gates ships slower, and a gate that takes an hour will be routed around within a week. Keep the per-push checks under a few minutes, keep the slow checks on the pull request where waiting is expected, and keep the release path automated so a human approves the decision, not the typing.

## Rolling deploys: the default
- A rolling deploy answers one decision: how to replace the old version with the new one without taking the service down. It replaces pods gradually, a few at a time, so old and new versions serve traffic together until the old ones are gone.
- Use it as the default for stateless services. It needs no second environment, no traffic router, and no extra cost, and it is the default strategy of a Kubernetes Deployment.
- Do not use it when the old and new versions cannot run side by side. (Full detail in `references/worked-checks.md`.)
- The trade-off is simplicity for control. A rolling deploy is the simplest strategy, but it gives you no traffic percentage to watch and no instant switch back: the rollback is another rolling deploy in reverse, which takes as long as the deploy did.
- Read references/kubernetes-rolling.md for the Kubernetes numbers (maxSurge, maxUnavailable, revisionHistoryLimit, progressDeadlineSeconds defaults) and the worked check for a rolling deploy.

## Canary deploys
- A canary deploy answers one decision: how to prove a change is safe on real traffic before all of production sees it. It sends a small share of live traffic to the new version, compares it against the old version running at the same time, and widens the share only while the comparison stays clean.
- Use it for any change where the risk is in behaviour under real traffic, not in whether the code starts: a new algorithm, a changed query, a new dependency, a pricing change, or any change whose failure shows up as wrong answers rather than crashes. (Full detail in `references/worked-checks.md`.)
- Do not use it for changes that cannot be split by traffic: a database migration, a change to shared state, a change that writes data the old version must read, or a change where one user must see the same version on every request and the router cannot stick them to one version. (Full detail in `references/worked-checks.md`.)
- The trade-off is blast radius for time and complexity. A canary bounds the damage of a bad release to the canary share, but it doubles the versions in production during the rollout, needs a traffic splitter and version-split metrics, and takes longer than a rolling deploy because each step needs time to accumulate evidence.
- The definition comes from the Google SRE Workbook, chapter on canarying releases: canarying is a partial and time-limited deployment of a change in a service and its evaluation, effectively an A/B testing process. The part that receives the change is the canary, the remainder is the control, and the decision comes from comparing the two.
- Pre-register the promotion and rollback thresholds before the deploy, in the release record, never after seeing the metrics. (Full detail in `references/worked-checks.md`.)
- Compare the canary against the control running at the same time, never against last hour or yesterday. The Workbook warns that time is one of the largest factors altering observed metrics, so a before and after comparison confuses a traffic change with a code change. Compare the same metric, over the same window, split by version.
- Watch the canary's own metrics, never the service-wide metrics. (Full detail in `references/worked-checks.md`.)
- Read references/canary-math.md for one canary at a time, a small metric set, the sample-size arithmetic, the step schedule, the failure modes and the worked check. Read references/argo-rollouts.md when the canary runs on Argo Rollouts.

## Blue-green deploys
- A blue-green deploy answers one decision: how to switch all traffic to a new version at once, with an instant way back. It runs two production environments as identical as possible, blue live and green idle, deploys and tests the new version in green, then switches the router so all traffic goes to green. Blue stays idle as the rollback.
- Use it when the new version must be tested in full before any user sees it, when the switch must be instant rather than gradual, when the service is stateless and cheap to duplicate, or when a deploy must double as a disaster-recovery rehearsal, because each switch proves the standby environment works.
- Do not use it when the two environments cannot both be production-grade, when doubling the infrastructure costs more than the risk it removes, when the change touches a shared database schema, or when sessions or local state live in the environment rather than in a shared store. (Full detail in `references/worked-checks.md`.)
- The trade-off is instant rollback for double cost and a hard database problem. You pay for two full environments, and you must solve the shared-data problem, which is the whole difficulty of this strategy.
- The database is where blue-green deployments get hard, and Martin Fowler's blue-green deployment article says so directly: databases can often be a challenge with this technique, particularly when you need to change the schema to support a new version. (Full detail in `references/worked-checks.md`.)

## Rollbacks: what they restore and what they do not
- A rollback answers one decision: how to get back to the last known good state, and how far back that state actually reaches. Get the answer wrong and the rollback looks successful while the damage stays.
- A code rollback restores the code and the configuration that ships with it, and nothing else. (Full detail in `references/worked-checks.md`.)
- Use a rollback when the failure is in the code or the configuration that shipped with it, when the previous revision is known good, and when the data written since the deploy is compatible with the old code. That last condition is the one to check first, because it is the one that makes a rollback unsafe.
- Do not use a rollback when the failure is in the data, the schema, or an external dependency. (Full detail in `references/worked-checks.md`.)
- Roll forward instead when the fix is small, tested, and faster than the rollback, and when the rollback itself is risky because of data written since the deploy. (Full detail in `references/worked-checks.md`.)
- Read references/kubernetes-rolling.md for the rollback numbers: how many revisions Kubernetes keeps, what creates a revision, and the revision flags. If the team deploys with GitOps, roll back with a git revert, not with kubectl rollout undo, because the next GitOps sync will reapply the broken version from the repo and undo the rollback.

## Feature flags
- A feature flag answers one decision: how to separate deploying code from releasing a feature. The code ships dark, the flag turns it on for a chosen share of users, and the flag turns it off again without a deploy when the feature misbehaves.
- Use flags for releases that need gradual exposure, for features that need a kill switch, for entitlements and per-tenant behaviour, and for operational toggles such as load shedding. A flag is the cheapest rollback there is: flipping it is faster than any redeploy.
- Do not use flags for secrets, for configuration that should live in the deploy, or for branching that will never be removed. A flag that is never removed is a permanent branch in the code that no test covers and no one remembers, and a flag that holds a secret puts the secret in a system built for toggling, not for keeping secrets.
- The trade-off is control for complexity. Every flag doubles the behaviour the code can show, so two flags mean four combinations, and the combinations multiply faster than the tests do. The cost is paid in untested paths, in code no one dares to delete, and in incidents caused by a flag flip no one reviewed.
- A kill switch must work when everything else is broken. (Full detail in `references/worked-checks.md`.)
- Read references/feature-flags.md for the temporary-versus-permanent definitions, owners and expiries, the stale-flag thresholds, the removal steps, the failure modes and the worked check.

## Database migrations in production

- Ship the schema change before the code that needs it, as expand and contract: the expand step is backward compatible so old and new code both run, and the contract step (drop, rename, new not-null) ships only after no old code remains. (Full detail in `references/worked-checks.md`.)
- Follow the database-design skill (its Migrations section) for lock-safe DDL and expand-and-contract steps.

## Deploy freezes
- A deploy freeze answers one decision: when is the risk of shipping higher than the risk of waiting. A freeze is a calendar, not a feeling: it is written down, with a start, an end, and a named exception process, before the period it covers.
- Freeze when the team cannot respond to a failure: public holidays, the night before a major launch, a company event where the on-call engineer is unavailable, or an active incident in a neighbouring service. (Full detail in `references/worked-checks.md`.)
- Do not freeze for so long that changes pile up into one big deploy. A freeze that lasts a month produces a release with a month of changes, which is the opposite of the small reversible change this skill requires. Keep freezes short, keep the exception process working, and ship the backlog in small pieces when the freeze lifts.
- What counts as an exception is narrow and written down before the freeze: a security fix for an actively exploited vulnerability, a fix for data loss or data corruption, and a fix for a revenue-blocking outage. (Full detail in `references/worked-checks.md`.)

## When a deploy goes wrong

- Roll back before you debug: halt the rollout, set the canary weight to zero or flip the flag off first, then decide rollback or roll forward by the rule in the release record. If the record has no rule for the failure, the default is rollback. A hotfix is still a deploy and still needs a rollback plan, thresholds and a watcher.
- Follow the incident-response skill (its "Triage, then stop the bleeding" section), and during a live outage engineering:incident-response.

## The release record

- Every production deploy writes a release record before it starts, and a script checks it, not memory. The record is a JSON file, and the executable standard for this skill is `${CLAUDE_SKILL_DIR}/scripts/deploy-check.py`: the skill tells you what a safe release must contain, and the script fails the build when the record does not contain it. Read references/release-record.md for the field names and an example record that passes.
- The record must contain a version, a rollback plan naming the mechanism and the target revision, pre-registered canary thresholds with the time they were registered and the time the deploy started, a migration-safety attestation, and a flag inventory. (Full detail in `references/worked-checks.md`.)
- The script checks the record, not the system. (Full detail in `references/worked-checks.md`.)
- Worked check: run `python "${CLAUDE_SKILL_DIR}/scripts/deploy-check.py" <release record> --strict` and confirm it exits 0. Scripts need Python 3.10+ (`python` on Windows; use `python3` if `python` is missing). Then read the output and confirm the number of checks beside the verdict matches the record: a pass on a record with no canary section is not a pass, it is a missing section, and the script says so.
- Exit code 0 means no failing check. 1 means a check failed, which includes a record that cannot be read. 2 means the path does not exist, a folder does not hold exactly one `.json` file, or the waivers file cannot be read. Exit code 3 means the script itself crashed. Treat the result as not checked and report the error text.
- To waive a reviewed finding, pass `--waivers <file>`. Use `${CLAUDE_SKILL_DIR}/scripts/waivers.example.json` as the starter template: each waiver needs a reason, an owner and an expiry date (one without them is skipped with a warning and waives nothing), and no waiver covers a record that could not be read. When the file has more than one finding with the waiver's id, add `"finding"` with text from the message of the one finding it covers; without it the waiver waives none of them, so a waiver for a warning cannot hide a failure.

## Worked checks and failure modes

- Read `references/worked-checks.md` for the detailed worked checks and on-call failure modes moved out of this file to keep context load under 5,000 tokens.

## Canary soak and rollback verification steps

- Hold each canary step (for example 5%, 25%, 50%, 100%) for a pre-registered soak window and minimum request count before promoting; check error rate, p95 latency, and saturation at each gate.
- Rehearse the exact rollback command against staging (or verify the previous revision artifact is still warm and pullable) before starting the production rollout.
