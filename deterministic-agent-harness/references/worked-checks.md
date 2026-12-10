# deterministic-agent-harness — Extended Guidance and Worked Checks


## Patches, not rewrites

- Know what is standard and what is the harness's own syntax. The store only ever applies standard RFC 6902 JSON Patch operations: add, replace, and remove. Everything else the model emits is harness syntax that the harness compiles down to those three operations before anything is applied — the model never writes a raw RFC 6902 patch with a numeric index.


## Patches, not rewrites

- The harness syntax has three parts. Predicate paths target array items by business ID instead of numeric index, such as `/products[id=prod_001]/price` and `/paymentProviders[id=paylater]/enabled`; the harness resolves each predicate to the real index at compile time. Arithmetic operations state intent instead of a computed total — increment, decrement, percentage, and multiply compile down to replace. Wildcards expand to one operation per matching item, such as `/products[*]/price` or a predicate on a list field such as `/products[categories=Fiction]/price`, which expands to every item whose categories contain that value.


## Read before you write

- Enforce read-before-write in the proposal handler, not in the prompt. A sentence in the system prompt is a suggestion the model can ignore; the handler is a check it cannot. The inspect tool returns an inspection receipt: the entity IDs it read and the base version it read them at. The propose tool requires that receipt, and the handler checks three things before it accepts any patch: a receipt exists for this session, every ID the patches touch is in the inspected set, and the base version in the proposal matches the version read at inspection.


## Reversible staging

- Guard every staging session with optimistic concurrency: the proposal carries the base version it was built against, and staging fails if the live state has moved past it. Check again at commit time, so a session staged against an old version can never land. That commit-time check is the atomic claim in the next section — the check and the reservation happen as one indivisible step, so two writers cannot both pass it.


## A human approves, rejects, or modifies

- Keep rollbacks out of the model's hands. A rollback is a deterministic command, not a patch: the model must never generate reverse patches. When a user asks to undo, tell them the rollback command and how to list past versions. The reference implementation carries that command as rollback(target): it restores the live state from that version's snapshot, leaves the snapshot on disk, keeps the high-water mark so the next commit still takes the next version past it, and records the rollback in the changelog with the target version and the time.


## Make the commit atomic

- An approved commit is one recoverable operation, not four separate writes. The claim, the live-state change, the snapshot write, and the history entry either all land, or the commit fails before the reservation is durable and the system is left exactly as it was before the commit started. A commit that lands the live change but loses the snapshot leaves the store and its history disagreeing — and that is the failure this section exists to prevent.


## Make the commit atomic

- Claim the base version atomically, before anything else. The version check and the reservation are one indivisible step, not check-then-reserve with a gap between them: the writer claims the base version with an atomic compare-and-swap on the version record, and the claim succeeds only if the live version still equals the base version. The successful claim writes the pending-commit record as the reservation, in the same indivisible step. Exactly one writer can hold a claim on a given base version — a second writer claiming the same base version fails at the claim step, before it touches live state or writes a snapshot. A single-writer lock held continuously from the version check through the reservation is an acceptable alternative, but only if the lock is held without a gap: a lock taken after the check, or released before the reservation is durable, is not atomic and does not count.


## Make the commit atomic

- The losing writer sees a version-claim failure, not a silent retry. The failure names the base version and the winning owner — the session that holds the claim — and the failed attempt is recorded as a failed claim, in the changelog or an audit log, not as a committed change and not as a success. The loser does not retry the same commit: a new proposal must be built against the new live version, with a fresh inspection and a fresh receipt.


## Make the commit atomic

- Recover by rolling forward — that is the policy for this harness, not a choice to make at the moment of the crash. There are exactly two cases, divided by the reservation. A crash BEFORE the reservation is durable leaves nothing behind: no pending record exists, so there is nothing to recover and the system is unchanged. Once the reservation IS durable, the crash rolls forward — at any point after that, including immediately after the reservation with the live version still at its base. Never discard a durable pending record: it is the promise that the approved commit lands, and a crash must not silently discard an approved change. On restart, the pending record is found, and the restart finishes the commit: check the live version first — if it still equals the base version, apply the live change, then write the snapshot and the history entry; if it already equals the new version, the live change landed, so write only the missing snapshot and history entry; if it equals anything else, stop and require a human. Clear the pending record only after the live change, the snapshot, and the history entry are all durable. The restart ends with one accepted change and live state and history agreeing. Rolling back is not an acceptable alternative for this harness.


## Make the commit atomic

- Test it four times. First, two approvals against the same base version, one after the other: approve the same staged session twice, or approve two sessions built on the same base version. The first commits; the second must fail the claim step, because the live version has moved past its base version. The expected outcome is exactly one accepted change, with the live state at the new version, one new snapshot, and one history entry — no second change, no duplicate snapshot. Second, two approvals paused at the same point and released together: both writers have passed validation and are about to commit against the same base version, and both are released at the same time. Exactly one acquires the version; the other must fail the claim step. The expected outcome is one accepted change, one new snapshot, one history entry, and the loser's attempt recorded as a failed claim naming the base version and the winner — not a committed change, and not a silently retried success. The harness must expose a way to pause both writers at the claim step for the test — a test hook or a barrier — because releasing two writers together by hand is not reproducible. Third, a restart midway through persistence: kill the process between the live-state change and the snapshot write, restart, and verify the roll-forward policy — one accepted change, the live state at the new version, the snapshot and the history entry present, and no pending record left behind. The harness must expose a way to stop at that point for the test — a test hook, or a log line to wait for — because timing a kill by hand is not reproducible. Fourth, a crash immediately after the reservation: kill the process the moment the pending record is durable, while the live version is still at the base version, then restart TWICE. The first restart must roll forward and finish the approved commit; the second restart must change nothing. The expected outcome is one live change, one snapshot, and one history entry — no second live change, no duplicate snapshot, no duplicate history entry, and no pending record left behind. The harness must expose a way to stop at that point for the test — a test hook, or a log line to wait for — because timing a kill by hand is not reproducible.


## Prove it with evals

- Keep a numbered integration test suite that exercises the harness without a model: staging, concurrency conflicts, predicate compilation, arithmetic and clamping, wildcards, no-op rejection, rollback, commit-after-rollback, atomic commit (two approvals on one base version, two approvals released together, restart midway through persistence, crash immediately after the reservation with a double restart), inspection-receipt enforcement, and the step stream. Run it before every change.


## Prove it with evals

- The reference is the protocol, not a production store: it proves the commit holds when the crash is injected at an exact point through a crash hook and the restart is a fresh load of the same directory, and the parallel test releases two writers together through a barrier at the claim step. It does not prove survival of a real power cut or a real kill mid-write, and its claim lock is in-process only, so two processes writing the same directory at once are out of scope.


## Worked example: enable a payment method and 10 percent off all fiction

- The agent inspects the payment providers first and confirms the pay-later provider exists with id `paylater` and enabled false, then inspects the products and confirms which ones are fiction from their categories. It does not guess either fact. Each inspect returns a receipt — the IDs read and base version v1 — and the proposal must carry it, or the handler rejects the proposal.


## Worked example: enable a payment method and 10 percent off all fiction

- Staging checks the base version (1 matches live v1), applies the patches to a clone, validates the whole store against the schema, and builds the diff: "Enabled payment gateway 'PayLater'", "Updated price for 'The Salt Road (hardcover)' from '65' to '58.5'", "Updated price for 'The Salt Road (paperback)' from '58' to '52.2'". Nothing is a no-op, so a pending session is created and the live store is still v1.


## What this skill does not cover

- The reference shape here is one store in files on disk, plus snapshots and a changelog. That is fine for one shop and honest about its limits: there is no database and no backup story, and the concurrency control is the atomic version claim in the commit path plus the optimistic version check at staging — the harness is single-writer by design, and two writers never commit at the same time.

