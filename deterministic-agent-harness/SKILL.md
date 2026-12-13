---
name: deterministic-agent-harness
description: "Use when a model must change live structured state (a catalogue, config or records) where a bad write costs money: propose-only tools, JSON Patch with predicate paths and arithmetic, validation on a clone, staged diff, human approve/reject/modify, atomic commit and immutable history. Not for free-form agents, document editing or approval rules in general (agent-harness-safety)."
---

# Deterministic Agent Harness

Build a harness where a model proposes patches to live structured state and the harness validates, stages and commits them after human approval.

The core idea: the model proposes, the harness decides. The model never writes anything itself — it emits patches, and the harness validates, stages, and holds them for a human before anything goes live.

## The split: propose, then prove

- Give the model exactly four tools and nothing else: propose the change, search the documentation, inspect the live state, and navigate to a settings page.
- Use the most deterministic settings the provider allows (for Claude, check the claude-api skill, which is outside this pack, or the provider's API reference). Keep parallel tool calls off, so the agent works one step at a time.
- Cap the loop at a small number of turns (6 is a starting default; tune it on your evals) so a confused agent stops instead of spiralling.
- The agent's only way to change anything is the propose tool. There is no direct write path, no shell, no database handle in the model's hands.

## Patches, not rewrites

- Know what is standard and what is the harness's own syntax. (Full detail in `references/worked-checks.md`.)
- The harness syntax has three parts. (Full detail in `references/worked-checks.md`.)
- Never let the model rewrite a whole document. A full rewrite lets it hallucinate state it never read, costs far more tokens, and races with every other writer. A patch names exactly what changes and leaves everything else untouched.
- Use arithmetic for relative changes so the model states its intent, not a computed total. A 10 percent discount is `{op: "percentage", path: "/products[id=prod_001]/price", value: -10}`, and the harness computes the new price itself and compiles it to a replace. The model must never guess the final total or set a price to the delta amount.
- Round arithmetic results to two decimals and clamp them at zero or above, so a decrement can never drive a price or an inventory count negative.
- Apply patches to a working clone one at a time, in order, so sequential patches always read fresh values — and sort multi-item removals into descending index order, so removing one item never shifts the index of the next.

## Read before you write

- Enforce read-before-write in the proposal handler, not in the prompt. (Full detail in `references/worked-checks.md`.)
- Reject in the handler, not by asking nicely. A propose call with no receipt, with an ID that was never inspected, or with a base version that does not match what was inspected is refused with a clear error naming what is missing. The model then inspects and proposes again — it does not get to argue the check away.
- The correction loop gets the same treatment: when a patch fails, the model may inspect up to two more times, and then it is forced to propose a corrected patch — it may not stall by asking the user. Each re-inspection produces a fresh receipt, and the corrected proposal must carry it.
- If the model claims changes are staged without calling the propose tool, treat that as a failure, not a success: force one more turn with the tool call required, and do not let the claim stand.

## Validate on a clone, then self-correct

- Stage every mutation through the same pipeline, in this order: check the version, clone the state in memory, compile the predicate paths, apply the RFC 6902 patches to the clone, run schema validation on the whole cloned state, build a human-readable diff, and check the result is not a no-op. Only then does a pending staging session exist.
- Validate the whole state, not just the patched fields. The schema is the contract: hex colours, non-negative prices and inventory, required SKUs, a fixed currency list. A patch that breaks any of it fails, even if the patched field itself looks fine.
- When validation fails, feed the exact validation issue paths back to the model — one line per issue, path and message — and let it propose a corrected patch. Allow up to 3 self-correction retries.
- Fail fast on the errors a rewrite cannot fix. A version conflict means the live state moved under the proposal, so return the conflict immediately without burning retries. A no-op means the requested values already match the live state, so answer that instead of staging nothing.

## Reversible staging

- Guard every staging session with optimistic concurrency: the proposal carries the base version it was built against, and staging fails if the live state has moved past it. (Full detail in `references/worked-checks.md`.)
- Keep the staged state separate from the live state. The live state does not change until a human approves, and the staged copy is what the diff and the commit use.
- Turn the compiled patches into a semantic diff a non-technical person can read: one line per change, grouped by category (branding, catalogue, shipping, payments, navigation, general), each with the old value and the new value, for example "Enabled payment gateway 'PayLater'" or "Updated price for 'The Salt Road' from '65' to '58.5'".
- Refuse redundant edits. If every patch turns out to be a no-op — the value is already what was requested, the item is already removed — reject the staging with a clear message instead of creating an empty proposal.

## A human approves, rejects, or modifies

- This section and the atomic commit below hold the patch-specific protocol. Approval binding and the audit log in general belong to agent-harness-safety.

- Show the proposal as a card with the semantic diff and three actions: Accept, Reject, Modify. Never ask for text confirmation as well — the card is the confirmation.
- Never claim changes are staged or live unless the propose tool actually returned success. A model that says "done" without the tool call is lying to the user.
- Make Modify a first-class path, not a fresh start: merge the new patches with the staged ones, reject the old session so only one proposal is ever pending, and keep the earlier inspection and documentation context so the model does not have to re-discover everything.
- Keep rollbacks out of the model's hands. (Full detail in `references/worked-checks.md`.)

## Immutable history

- Write every accepted commit as an immutable snapshot file (v1, v2, v3) plus a changelog entry holding the explanation and the exact patches that produced it. Nothing ever overwrites a snapshot.
- Number new versions from a high-water mark: the next version is one past the highest version ever created, not one past the live version. If the live state was rolled back to v1 and a new change is committed, it becomes v3, and the changelog notes it was based on the rollback.
- Record rollbacks in the changelog too, with the target version and the time, so the history shows what happened even though the live state moved backwards.

## Make the commit atomic

- An approved commit is one recoverable operation, not four separate writes. (Full detail in `references/worked-checks.md`.)
- Claim the base version atomically, before anything else. (Full detail in `references/worked-checks.md`.)
- The losing writer sees a version-claim failure, not a silent retry. (Full detail in `references/worked-checks.md`.)
- Write a pending-commit record before touching live state. The record holds the new version number, the base version, the owner, the compiled patches, and the explanation. Only after that record is durable does the commit touch the live state, then the snapshot, then the history entry. Only after all four are durable is the pending record cleared.
- Recover by rolling forward — that is the policy for this harness, not a choice to make at the moment of the crash. (Full detail in `references/worked-checks.md`.)
- Test it four times. (Full detail in `references/worked-checks.md`.)

## Watch it work: steps and telemetry

- Emit a named step for everything the agent does, with a duration: analysing the request, inspecting state, searching documentation, staging and validating changes. Stream the steps live (server-sent events work well) so the operator watches the work happen instead of staring at a spinner.
- Log per-turn telemetry on every request: total latency, model latency, number of model calls, tokens per second, milliseconds per output token, cache hit rate, JSON parse errors, self-correction retries, and cost. Append each turn to a JSONL query log, and aggregate latency as p50 and p95.
- Price cost from per-million-token rates the operator can override with environment variables, so the numbers track the real bill instead of a hardcoded guess.
- Keep a short, capped conversation memory per session (for example 3 turns, a few hundred characters each, at most 100 sessions), so follow-ups such as "make it 60" still resolve, and a long session cannot grow without bound.

## Prove it with evals

- Keep an agent task dataset: a dozen or more tasks across single mutations, arithmetic, wildcards, store inspection, compound question-plus-mutation, a second language, modify-proposal, guards, and navigation.
- Score the agent tasks on more than a pass rate: task success rate, tool accuracy against expected and forbidden tools, state checks on the staged store, answer-term checks, latency p50 and p95, tokens per second, retries, JSON parse errors, and cost per task.
- Run the same suite against each provider you support, so the comparison is a table, not an opinion.
- Keep a numbered integration test suite that exercises the harness without a model: staging, concurrency conflicts, predicate compilation, arithmetic and clamping, wildcards, no-op rejection, rollback, commit-after-rollback, atomic commit (two approvals on one base version, two approvals released together, restart midway through persistence, crash immediately after the reservation with a double restart), inspection-receipt enforcement, and the step stream. (Full detail in `references/worked-checks.md`.)
- Scripts need Python 3.10+ (`python` on Windows; use `python3` if `python` is missing).
- Run the four atomic-commit tests with the bundled runner: `python "${CLAUDE_SKILL_DIR}/scripts/patch-harness-check.py"`. It executes PHC-01 sequential double-approval, PHC-02 barrier-synchronised parallel approval, PHC-03 mid-persistence kill roll-forward, and PHC-04 post-reservation double-restart. Exit code 0 means all four passed. Add `--json` to print findings as JSON. A module without `AtomicStore`, `VersionClaimError`, `SimulatedCrash` or `NeedsHuman` fails all four with `not run: the module does not expose ...`. With `--path`, your module may import other files of its own folder by name. The four tests also read the live state after each commit and each restart (the change must be there, not only the version number), fail when a pending record is left after a finished commit, and fail when a failed claim names the loser as the winner.
- Exit code 1 means at least one of the four failed. Exit code 2 means the module to check could not be loaded, so nothing was checked: no such file, not a Python module, not UTF-8 text, a syntax error, an error raised while it was imported, or a call to `sys.exit()` while it was imported. A check during which the module under test raises or calls `sys.exit()` is a failed check, whatever exit code the module asked for. A run that prints no `N passed, N failed.` line (and no JSON object with `--json`) is not a pass: a module that ends the process with `os._exit()` cannot be caught.
- Exit code 3 means the script itself crashed. Treat the result as not checked and report the error text.
- The runner checks the reference store by default. To check your own module, pass `--path`: `python "${CLAUDE_SKILL_DIR}/scripts/patch-harness-check.py" --path path/to/your/store.py`.
- The reference store is `${CLAUDE_SKILL_DIR}/examples/deterministic-agent-harness/atomic_commit.py`. It is a standard-library module with no tests of its own: the runner imports it, so run the runner to test it. It implements the three RFC 6902 operations over dict keys and list indices plus the rollback command. `stage()` keeps its own copy of the patches, so a patch the caller adds or changes after staging is never committed, and it refuses a value JSON cannot hold (a set, NaN, infinity) before the human is asked.
- A TypeScript port of the commit protocol sits at `${CLAUDE_SKILL_DIR}/examples/deterministic-agent-harness/atomic_commit.ts`. It covers the same crash and concurrency barriers, except the parallel-approval barrier, which the Python runner exercises, and it does not cover the array paths, the add and remove operations, or rollback yet. Its `stage()` also keeps its own copy of the patches, and it refuses a patch path that does not start with `/`, names no key, or has a part named `__proto__`, `constructor` or `prototype`, so a patch can only reach the store's own state. Run its demo with `node "${CLAUDE_SKILL_DIR}/examples/deterministic-agent-harness/atomic_commit.ts"`, as its header says (this needs a Node.js version that runs TypeScript files directly). Like the Python reference, it validates the whole staged state: by default every `price`, `unitprice`, `amount`, `quantity`, `stock`, `inventory`, `fee` and `total` must be a finite number of zero or more, a demo list for a shop. For your own schema, extend `AtomicStore` and override `validateState()` (the Python reference takes a validator function instead). The repo's test suite (not installed with the skill) runs the Python reference through the runner. For the TypeScript port it checks that the file defines finishCommit, recover, VersionClaimError and NeedsHuman, and runs the demo when Node.js can run a `.ts` file directly. Run the demo yourself before relying on it.
- The reference is the protocol, not a production store: it proves the commit holds when the crash is injected at an exact point through a crash hook and the restart is a fresh load of the same directory, and the parallel test releases two writers together through a barrier at the claim step. (Full detail in `references/worked-checks.md`.)

## Worked example: enable a payment method and 10 percent off all fiction

- The user runs Corner Books, a small online bookstore, live at v1, with three products: "The Salt Road" (hardcover) at 65, "The Salt Road" (paperback) at 58, and a leather bookmark at 90. A buy-now-pay-later provider is installed but disabled. The request: "enable the pay-later option and 10% off all fiction".
- The agent inspects the payment providers first and confirms the pay-later provider exists with id `paylater` and enabled false, then inspects the products and confirms which ones are fiction from their categories. (Full detail in `references/worked-checks.md`.)
- It searches the documentation for pay-later activation, so the answer about requirements is grounded in the docs rather than the model's memory.
- It proposes two operations: a standard replace `{op: "replace", path: "/paymentProviders[id=paylater]/enabled", value: true}` and a harness percentage operation `{op: "percentage", path: "/products[categories=Fiction]/price", value: -10}`.
- The harness compiles the operations: the predicate resolves `paylater` to its index, and the category predicate expands to the two fiction books only — the bookmark is an accessory, not fiction, so its price is untouched. The percentage compiles to replace operations: 65 becomes 58.50 and 58 becomes 52.20.
- Staging checks the base version (1 matches live v1), applies the patches to a clone, validates the whole store against the schema, and builds the diff: "Enabled payment gateway 'PayLater'", "Updated price for 'The Salt Road (hardcover)' from '65' to '58.5'", "Updated price for 'The Salt Road (paperback)' from '58' to '52.2'". (Full detail in `references/worked-checks.md`.)
- The user accepts the proposal card. The commit first claims base version v1 atomically — no other writer can claim v1 after that — then writes v2 with a snapshot and a changelog entry holding the explanation and the two patches, as one atomic operation: the claim, the live change, the snapshot, and the history entry either all land or none does.
- The user then rolls back to v1. The live store returns to its v1 state, the rollback is logged, and the v2 snapshot stays on disk. A later change committed from v1 becomes v3, because the high-water mark is 2.

## What this skill does not cover

- There are no measured results behind this pattern. Run the evals yourself before quoting any number — a skill that states a success rate, a recall figure, or a latency without a run behind it is guessing.
- The reference shape here is one store in files on disk, plus snapshots and a changelog. (Full detail in `references/worked-checks.md`.)
- Multi-tenant isolation needs more than this pattern. Keep each tenant's state in its own files as the minimum. A hosted multi-tenant deployment needs its own design on top of this skill.
- Retrieval belongs to rag-patterns and rag-quality.
- The harness catches bad patches, not bad judgement. A model that proposes the wrong change, politely and with valid JSON, still needs the human on the proposal card. That is the point of the design, and it is also its limit.
