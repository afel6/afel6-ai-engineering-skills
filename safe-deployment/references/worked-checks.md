# safe-deployment — Worked Checks and Failure Modes

## The pipeline: what runs when, and what blocks a merge

- Failure modes, and what on-call sees: a flaky test that fails one run in twenty teaches the team to re-run the pipeline until it passes, and then a real failure gets re-run away too, so the symptom is a green pipeline on a broken change. A check that only runs on the main branch, never on the pull request, means the first failure appears after the merge, so the symptom is a red main branch with no pull request to blame. A production secret that only exists in the deploy environment, never in staging, means staging passes and production fails at startup, so the symptom is a deploy that rolls out and then crashes on every pod.

## The pipeline: what runs when, and what blocks a merge

- Worked check: open the workflow file for the production deploy and read it line by line. Confirm the build job and the deploy job are separate, confirm the deploy job references a named environment with required reviewers, confirm the artifact built in the build job is the artifact the deploy job ships, and confirm no step in the deploy job rebuilds from source. Then open the environment settings and confirm the protection rules are enabled. In a public repository, or on an Enterprise plan, also confirm the reviewer list is not empty and prevent self-review is on. In a private repository on Free, Pro or Team, those settings are not available: confirm the deployment branch and tag restriction is set (Pro and Team), and that the release record names the alternative approval gate. If the applicable gate is missing, the pipeline is a suggestion, not a gate.

## Rolling deploys: the default

- Failure modes, and what on-call sees: a new pod that crashes on startup but passes a shallow readiness probe keeps getting traffic, so the symptom is a rising error rate on a fraction of requests with no rollout failure. A rollout that stalls because new pods never become ready shows as a deployment stuck partway, with both versions serving, and the old version carrying the load. A bad image that cannot be pulled shows as pods stuck in image pull backoff and the rollout never progressing.

## Blue-green deploys

- Failure modes, and what on-call sees: a green environment that was never tested under real load passes smoke tests and then falls over at full traffic, so the symptom is a switch followed by a latency spike and errors on all requests. A green environment with a stale cache, an empty connection pool, or cold caches shows as slow responses for the first minutes after the switch, then recovery. A shared database that only the new version can write to shows as the old version failing after a rollback, because the rollback restored the code but not the data shape.

## Blue-green deploys

- Worked check: before the switch, run the smoke tests and the health endpoint against the green environment directly, not through the router, and confirm the green environment answers with the new version string. Check the green environment's cache warmth and connection pool by watching its first requests, and confirm the shared database schema supports both versions by running one read and one write from the old version against the current schema. After the switch, watch the error rate split by environment for 10 minutes, and keep blue running and healthy until the switch has bedded down, so the rollback is a router flip, not a redeploy.

## Rollbacks: what they restore and what they do not

- Failure modes, and what on-call sees: a rollback to a revision whose image was deleted from the registry shows as pods stuck in image pull backoff after the rollback, so the symptom is an outage that survives the rollback. A rollback that restores old code on a new schema shows as the old code failing on every query that touches the changed column, so the symptom is errors that change shape but do not stop. A GitOps revert that is then overwritten by a kubectl undo shows as the broken version coming back minutes after the rollback, so the symptom is a release that will not stay rolled back.

## Rollbacks: what they restore and what they do not

- Worked check: before any rollback, run kubectl rollout history for the deployment and read the revision list, then run the history command for the specific revision you would roll back to and confirm its image tag, environment variables and resource limits are the ones you expect. Confirm the revision is still within the 10 kept by default, and confirm no migration ran since that revision that the old code cannot read. Only then run the undo. After the undo, watch the error rate and confirm it falls to the pre-deploy baseline, and confirm the revision number climbed by one, proving the rollback is a new revision, not a rewind.

## Deploy freezes

- Failure modes, and what on-call sees: a freeze with no exception process shows as an emergency deploy done in secret, with no record, no thresholds and no watcher, so the symptom is an incident with no release record to read. A freeze that no one enforces shows as deploys landing during the freeze anyway, so the symptom is a freeze calendar that no one believes. A freeze that is too long shows as a single giant release the day it lifts, so the symptom is a deploy with a hundred changes and no way to say which one broke it.

## Deploy freezes

- Worked check: before any deploy, read the freeze calendar and the release record together. If the deploy falls inside a freeze, confirm the record names the exception, the approver, the rollback plan, and the watcher. If any of those is missing, the deploy waits. If the deploy is not in a freeze, confirm the record says so, because a missing freeze statement is not the same as a checked one.


## The rule underneath everything

- Never deploy what you cannot see. Before the deploy starts, name the dashboard, the metric and the alert that will show this change failing: the error rate and latency of the changed endpoint, split by version, and an alert that fires on the new version alone, not on the service as a whole. A change with no version-split metric is invisible by construction, and the canary section below shows why that hides failures.


## The pipeline: what runs when, and what blocks a merge

- On every pull request, run the slow checks as well: the integration tests, the evaluation golden set, and the review. A pull request merges only when the fast checks, the slow checks and at least one human review all pass. The launch-security-checklist skill requires the main branch to be protected so no one can push to it directly or bypass review, and this pipeline is what that protection enforces.


## The pipeline: what runs when, and what blocks a merge

- On release, and only on release, run the deploy steps: build the artifact once, sign or tag it with a unique version, run the migration in the expand step if there is one, and roll it out by the strategy in the next sections. Build once and promote the same artifact through staging to production. Rebuilding for production produces a different artifact from the one staging tested, and the difference is untested by definition.


## The pipeline: what runs when, and what blocks a merge

- What blocks a deploy is the protection rule on the production environment. GitHub Actions environments carry deployment protection rules, and a job that references an environment does not start until every rule passes, per the GitHub Actions deployments and environments docs. The rules include required reviewers, a wait timer, deployment branch and tag restrictions, and custom deployment protection rules (GitHub Apps). You can list up to six users or teams as required reviewers, and only one of them needs to approve for the job to proceed. Turn on the prevent self-reviews option, so the person who started the deploy cannot approve it. A custom deployment protection rule waits up to 30 days for its response before the job fails. Plan limits, per the same docs: on GitHub Free, Pro and Team plans, required reviewers (and so prevent self-review), wait timers and custom deployment protection rules are available only in public repositories. Deployment branch and tag restrictions also work in private repositories on Pro and Team. For a private repository on Pro or Team, restrict the production environment to the release branch or tag. Then put the human approval where your plan allows it, such as an approval step in the deploy tool, or move to an Enterprise plan. Write down in the release record which gate you use.


## The pipeline: what runs when, and what blocks a merge

- Do not use a deploy as a test. Staging exists to catch what the pipeline missed, and the real-world-testing skill exists to catch what staging missed. A deploy to production that is also the first time the change runs outside a developer machine is not a deploy, it is an experiment on users, and it needs a canary and a rollback plan, not optimism.


## Rolling deploys: the default

- Do not use it when the old and new versions cannot run side by side. That is the case when the new code requires a schema the old code cannot read, when the two versions write the same data in incompatible formats, or when the change is a breaking API change with no backward-compatible window. Those cases need the expand-and-contract migration first (see the migrations section below), or a blue-green deploy with a compatible schema.


## Canary deploys

- Use it for any change where the risk is in behaviour under real traffic, not in whether the code starts: a new algorithm, a changed query, a new dependency, a pricing change, or any change whose failure shows up as wrong answers rather than crashes. Use it when the service has enough traffic for the canary to see a meaningful sample, which the arithmetic below decides.


## Canary deploys

- Do not use it for changes that cannot be split by traffic: a database migration, a change to shared state, a change that writes data the old version must read, or a change where one user must see the same version on every request and the router cannot stick them to one version. Do not use it as a substitute for the pre-release run in real-world-testing: a canary catches production-only failures, it does not catch the interruptions and device failures the pre-release run covers.


## Canary deploys

- Pre-register the promotion and rollback thresholds before the deploy, in the release record, never after seeing the metrics. The record names the metric, the comparison, and the numbers: for example, promote when the canary error rate stays within 0.5 percentage points of the control for 10 minutes on at least 30,000 requests, and roll back when the canary error rate exceeds the control by more than 1 percentage point, or p99 latency exceeds the control by more than 20 percent, on the same sample. The percentages in that example are illustrative: set yours from your own SLO, and write them down before the deploy starts. The deploy-check script (see the release record below) fails a release record whose thresholds were registered after the deploy started, because a threshold written after the fact is not a threshold.


## Canary deploys

- Watch the canary's own metrics, never the service-wide metrics. The Workbook's own example is the reason: a version that fails 20 percent of its requests, canaried to 5 percent of traffic, shows up as a 1 percent error rate for the service as a whole, which looks like noise against the overall trend. A 1 percent canary that fails every request moves the service error rate by 1 percent, and a service-wide alert will not fire on it. Split every metric by version, or the canary is unobserved.


## Blue-green deploys

- Do not use it when the two environments cannot both be production-grade, when doubling the infrastructure costs more than the risk it removes, when the change touches a shared database schema, or when sessions or local state live in the environment rather than in a shared store. A blue-green switch that drops every session is an outage with a nicer name.


## Blue-green deploys

- The database is where blue-green deployments get hard, and Martin Fowler's blue-green deployment article says so directly: databases can often be a challenge with this technique, particularly when you need to change the schema to support a new version. His answer is to separate the deployment of schema changes from application upgrades: first apply a database change that supports both the old and the new version, deploy it, check everything works so you have a rollback point, then deploy the new version of the application, and remove support for the old version only after the upgrade has bedded down. That is the expand-and-contract pattern, and the migrations section below points to the steps. A blue-green deploy that ships a breaking schema change with the application has no rollback: flipping the router back to blue puts the old code on a schema it cannot read.


## Rollbacks: what they restore and what they do not

- A code rollback restores the code and the configuration that ships with it, and nothing else. In Kubernetes, kubectl rollout undo scales the previous ReplicaSet back up and the current one down, using the same rolling update strategy as a normal release, and the rollback is recorded as a new revision, not as a step back in history. It restores the pod template: image, environment variables, resource limits. It does not restore the database, the data written since the deploy, the flag values, the external config, the queue contents, or the state in any external service. A migration that dropped a column stays dropped. Rows written in the new format stay in the new format. A flag flipped during the deploy stays flipped.


## Rollbacks: what they restore and what they do not

- Do not use a rollback when the failure is in the data, the schema, or an external dependency. Rolling back the code does not un-write bad rows, does not restore a dropped column, and does not fix a third-party service. Those failures need a data fix, a forward fix, or a wait, and the section on a deploy that goes wrong gives the rule for choosing.


## Rollbacks: what they restore and what they do not

- Roll forward instead when the fix is small, tested, and faster than the rollback, and when the rollback itself is risky because of data written since the deploy. Roll back instead when the fix is unknown, untested, or slower than the rollback. There is one outcome per failure path: write down which condition means rollback and which means roll forward before the deploy, in the release record, and follow it. Two different instructions for the same condition is how a team rolls back and rolls forward at the same time, and ends up with neither.


## Feature flags

- A kill switch must work when everything else is broken. Test the flag's fallback value: the value the code uses when the flag platform is unreachable or the flag is deleted. The fallback must be the safe behaviour, usually the old behaviour, and it must be tested, because a kill switch whose fallback is the new behaviour cannot kill anything. The flag platform being down must not take the service down with it.


## Database migrations in production

- Ship the schema change before the code that needs it, as expand and contract: the expand step is backward compatible so old and new code both run, and the contract step (drop, rename, new not-null) ships only after no old code remains. A destructive change never ships in the same release as the code that depends on it, and the deploy-check script fails a release record that claims one.


## Deploy freezes

- Freeze when the team cannot respond to a failure: public holidays, the night before a major launch, a company event where the on-call engineer is unavailable, or an active incident in a neighbouring service. Freeze when the blast radius is at its largest: a sale, a conference, a product launch, or the first week after a major release. Freeze when the error budget is already spent, because a deploy that consumes budget you do not have is a deploy that will page someone for a failure the team already agreed not to cause. The system-design-fundamentals skill covers error budgets and SLOs; a freeze is what you do when the budget says stop.


## Deploy freezes

- What counts as an exception is narrow and written down before the freeze: a security fix for an actively exploited vulnerability, a fix for data loss or data corruption, and a fix for a revenue-blocking outage. A feature, a performance improvement, and a refactor are not exceptions, however urgent they feel. An exception needs a named approver, a named rollback plan, and a named person watching the deploy through the bake, and the exception is recorded in the release record with the approver's name. The deploy-check script fails a release record that claims a deploy during a freeze with no recorded exception.


## The release record

- The record must contain a version, a rollback plan naming the mechanism and the target revision, pre-registered canary thresholds with the time they were registered and the time the deploy started, a migration-safety attestation, and a flag inventory. The script fails the record when any of those is absent, when the record is empty, when the thresholds were registered after the deploy started, when a destructive migration ships in the same release as dependent code, when a migration is not attested backward compatible and is not recorded as a destructive contract step after the old code retired, when a flag has no owner, when a temporary flag has no expiry, or when a deploy during a freeze has no recorded exception. A failing record blocks the deploy.


## The release record

- The script checks the record, not the system. A passing run means only that the record is complete and internally consistent. It does not prove the thresholds are the right numbers, the rollback will work, the migration is truly safe, or the flags are the right ones. A record can pass and still be wrong, and the worked checks in each section above are what catch that. Read the list of what the script cannot check at the end of its output before you claim the release is safe.

