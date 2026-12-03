# Deterministic Agent Harness

Use this skill whenever an agent has to change live structured state — a store, a catalogue, a configuration — and a wrong write costs real money. The core idea: the model proposes, the harness decides. The model never writes anything itself — it emits patches, and the harness validates, stages, and holds them for a human before anything goes live.

## The split: propose, then prove

- Give the model exactly four tools and nothing else: propose the change, search the documentation, inspect the live state, and navigate to a settings page.
- Turn parallel tool calls off and keep the temperature low (0.1 is a good default), so the agent works one step at a time and its output stays predictable.
- Cap the loop at a small number of turns (6 is a good default) so a confused agent stops instead of spiralling.
- The agent's only way to change anything is the propose tool. There is no direct write path, no shell, no database handle in the model's hands.

## Patches, not rewrites

- Know what is standard and what is the harness's own syntax. The store only ever applies standard RFC 6902 JSON Patch operations: add, replace, and remove. Everything else the model emits is harness syntax that the harness compiles down to those three operations before anything is applied — the model never writes a raw RFC 6902 patch with a numeric index.
- The harness syntax has three parts. Predicate paths target array items by business ID instead of numeric index, such as `/products[id=prod_001]/price` and `/paymentProviders[id=paylater]/enabled`; the harness resolves each predicate to the real index at compile time. Arithmetic operations state intent instead of a computed total — increment, decrement, percentage, and multiply compile down to replace. Wildcards expand to one operation per matching item, such as `/products[*]/price` or a predicate on a list field such as `/products[categories=Fiction]/price`, which expands to every item whose categories contain that value.
- Never let the model rewrite a whole document. A full rewrite lets it hallucinate state it never read, costs far more tokens, and races with every other writer. A patch names exactly what changes and leaves everything else untouched.
- Use arithmetic for relative changes so the model states its intent, not a computed total. A 10 percent discount is `{op: "percentage", path: "/products[id=prod_001]/price", value: -10}`, and the harness computes the new price itself and compiles it to a replace. The model must never guess the final total or set a price to the delta amount.
- Round arithmetic results to two decimals and clamp them at zero or above, so a decrement can never drive a price or an inventory count negative.
- Apply patches to a working clone one at a time, in order, so sequential patches always read fresh values — and sort multi-item removals into descending index order, so removing one item never shifts the index of the next.

## Read before you write

- Enforce read-before-write in the proposal handler, not in the prompt. A sentence in the system prompt is a suggestion the model can ignore; the handler is a check it cannot. The inspect tool returns an inspection receipt: the entity IDs it read and the base version it read them at. The propose tool requires that receipt, and the handler checks three things before it accepts any patch: a receipt exists for this session, every ID the patches touch is in the inspected set, and the base version in the proposal matches the version read at inspection.
- Reject in the handler, not by asking nicely. A propose call with no receipt, with an ID that was never inspected, or with a base version that does not match what was inspected is refused with a clear error naming what is missing. The model then inspects and proposes again — it does not get to argue the check away.
- The correction loop gets the same treatment: when a patch fails, the model may inspect up to two more times, and then it is forced to propose a corrected patch — it may not stall by asking the user. Each re-inspection produces a fresh receipt, and the corrected proposal must carry it.
- If the model claims changes are staged without calling the propose tool, treat that as a failure, not a success: force one more turn with the tool call required, and do not let the claim stand.

## Validate on a clone, then self-correct

- Stage every mutation through the same pipeline, in this order: check the version, clone the state in memory, compile the predicate paths, apply the RFC 6902 patches to the clone, validate the whole cloned state against a schema, build a human-readable diff, and check the result is not a no-op. Only then does a pending staging session exist.
- Validate the whole state, not just the patched fields. The schema is the contract: hex colours, non-negative prices and inventory, required SKUs, a fixed currency list. A patch that breaks any of it fails, even if the patched field itself looks fine.
- When validation fails, feed the exact validation issue paths back to the model — one line per issue, path and message — and let it propose a corrected patch. Allow up to 3 self-correction retries.
- Fail fast on the errors a rewrite cannot fix. A version conflict means the live state moved under the proposal, so return the conflict immediately without burning retries. A no-op means the requested values already match the live state, so answer that instead of staging nothing.

## Reversible staging

- Guard every staging session with optimistic concurrency: the proposal carries the base version it was built against, and staging fails if the live state has moved past it. Check again at commit time, so a session staged against an old version can never land. That commit-time check is the atomic claim in the next section — the check and the reservation happen as one indivisible step, so two writers cannot both pass it.
- Keep the staged state separate from the live state. The live state does not change until a human approves, and the staged copy is what the diff and the commit use.
- Turn the compiled patches into a semantic diff a non-technical person can read: one line per change, grouped by category (branding, catalogue, shipping, payments, navigation, general), each with the old value and the new value, for example "Enabled payment gateway 'PayLater'" or "Updated price for 'The Salt Road' from '65' to '58.5'".
- Refuse redundant edits. If every patch turns out to be a no-op — the value is already what was requested, the item is already removed — reject the staging with a clear message instead of creating an empty proposal.

## A human approves, rejects, or modifies

- Show the proposal as a card with the semantic diff and three actions: Accept, Reject, Modify. Never ask for text confirmation as well — the card is the confirmation.
- Never claim changes are staged or live unless the propose tool actually returned success. A model that says "done" without the tool call is lying to the user.
- Make Modify a first-class path, not a fresh start: merge the new patches with the staged ones, reject the old session so only one proposal is ever pending, and keep the earlier inspection and documentation context so the model does not have to re-discover everything.
- Keep rollbacks out of the model's hands. A rollback is a deterministic command, not a patch: the model must never generate reverse patches. When a user asks to undo, tell them the rollback command and how to list past versions.

## Immutable history

- Write every accepted commit as an immutable snapshot file (v1, v2, v3) plus a changelog entry holding the explanation and the exact patches that produced it. Nothing ever overwrites a snapshot.
- Number new versions from a high-water mark: the next version is one past the highest version ever created, not one past the live version. If the live state was rolled back to v1 and a new change is committed, it becomes v3, and the changelog notes it was based on the rollback.
- Record rollbacks in the changelog too, with the target version and the time, so the history shows what happened even though the live state moved backwards.

## Make the commit atomic

- An approved commit is one recoverable operation, not four separate writes. The claim, the live-state change, the snapshot write, and the history entry either all land, or none does and the system is left exactly as it was before the commit started. A commit that lands the live change but loses the snapshot leaves the store and its history disagreeing — and that is the failure this section exists to prevent.
- Claim the base version atomically, before anything else. The version check and the reservation are one indivisible step, not check-then-reserve with a gap between them: the writer claims the base version with an atomic compare-and-swap on the version record, and the claim succeeds only if the live version still equals the base version. The successful claim writes the pending-commit record as the reservation, in the same indivisible step. Exactly one writer can hold a claim on a given base version — a second writer claiming the same base version fails at the claim step, before it touches live state or writes a snapshot. A single-writer lock held continuously from the version check through the reservation is an acceptable alternative, but only if the lock is held without a gap: a lock taken after the check, or released before the reservation is durable, is not atomic and does not count.
- The losing writer sees a version-claim failure, not a silent retry. The failure names the base version and the winning owner — the session that holds the claim — and the failed attempt is recorded as a failed claim, in the changelog or an audit log, not as a committed change and not as a success. The loser does not retry the same commit: a new proposal must be built against the new live version, with a fresh inspection and a fresh receipt.
- Write a pending-commit record before touching live state. The record holds the new version number, the base version, the owner, the compiled patches, and the explanation. Only after that record is durable does the commit touch the live state, then the snapshot, then the history entry. Only after all four are durable is the pending record cleared.
- Recover by rolling forward — that is the policy for this harness, not a choice to make at the moment of the crash. A crash before the live-state change leaves nothing behind: the pending record is discarded on restart and the system is unchanged. A crash after the live-state change but before the snapshot or history entry is detected on restart by the pending record, and the restart finishes the commit: check the live version first — if it still equals the base version, apply the live change, then write the snapshot and the history entry; if it already equals the new version, the live change landed, so write only the missing snapshot and history entry; if it equals anything else, stop and require a human. The restart ends with one accepted change and live state and history agreeing. Rolling back is not an acceptable alternative for this harness: the pending record is the promise that the approved commit lands, and a crash must not silently discard an approved change.
- Test it three times. First, two approvals against the same base version, one after the other: approve the same staged session twice, or approve two sessions built on the same base version. The first commits; the second must fail the claim step, because the live version has moved past its base version. The expected outcome is exactly one accepted change, with the live state at the new version, one new snapshot, and one history entry — no second change, no duplicate snapshot. Second, two approvals paused at the same point and released together: both writers have passed validation and are about to commit against the same base version, and both are released at the same time. Exactly one acquires the version; the other must fail the claim step. The expected outcome is one accepted change, one new snapshot, one history entry, and the loser's attempt recorded as a failed claim naming the base version and the winner — not a committed change, and not a silently retried success. The harness must expose a way to pause both writers at the claim step for the test — a test hook or a barrier — because releasing two writers together by hand is not reproducible. Third, a restart midway through persistence: kill the process between the live-state change and the snapshot write, restart, and verify the roll-forward policy — one accepted change, the live state at the new version, the snapshot and the history entry present, and no pending record left behind. The harness must expose a way to stop at that point for the test — a test hook, or a log line to wait for — because timing a kill by hand is not reproducible.

## Watch it work: steps and telemetry

- Emit a named step for everything the agent does, with a duration: analysing the request, inspecting state, searching documentation, staging and validating changes. Stream the steps live (server-sent events work well) so the operator watches the work happen instead of staring at a spinner.
- Log per-turn telemetry on every request: total latency, model latency, number of model calls, tokens per second, milliseconds per output token, cache hit rate, JSON parse errors, self-correction retries, and cost. Append each turn to a JSONL query log, and aggregate latency as p50 and p95.
- Price cost from per-million-token rates the operator can override with environment variables, so the numbers track the real bill instead of a hardcoded guess.
- Keep a short, capped conversation memory per session (for example 3 turns, a few hundred characters each, at most 100 sessions), so follow-ups such as "make it 60" still resolve, and a long session cannot grow without bound.

## Retrieval: hybrid, bilingual, cached — in brief

- Retrieve with two rankings and fuse them: dense vectors plus Okapi BM25 (k1 1.5, b 0.75), merged with reciprocal rank fusion at k 60, then optionally re-ranked with a cross-encoder — a local reranker or a commercial one — falling back to the fused order if the reranker is down.
- Make every stage degrade gracefully: the vector store offline falls back to a file-backed store, an embedding endpoint failure falls back to BM25 alone, and a reranker failure falls back to the fusion order. A retrieval failure must never take the agent down.
- Normalise for the languages you serve. For Arabic and English: strip diacritics, unify Alef variants and Taa Marbuta and Alef Maqsura, strip clitic prefixes, apply a light English stemmer, and boost titles, section headers, entities, and tags above body text.
- Filter retrieved chunks by the store's own constraints — currency and country from the document frontmatter — so a store in one country never gets another country's payment guide.
- Cache answers in two tiers: an exact match on the canonicalised question costs no API call at all, and a paraphrase match is accepted only when every content word has a matching normalised form in the cached question and the embedding cosine is at least 0.90. The threshold alone is not enough — near-misses that flip meaning can score close to paraphrases, so the lexical check does the real filtering. Calibrate the threshold on your own near-misses before trusting it.
- Partition the cache by corpus hash plus currency, country, and locale, invalidate it when the corpus changes, cache only informational questions (an imperative such as "enable the new payment method" is a mutation and must always reach the agent), and never write tenant-specific state into the shared cache.
- Ground every answer: require a documentation search before answering any platform question, decline off-topic questions instead of force-fitting documentation, prune retrieved chunks that do not answer the question, and map answer sentences back to the passages they came from.
- For depth on retrieval design and on keeping it honest over time, use rag-patterns and rag-quality — this skill does not repeat them.

## Two providers, one harness

- Route the same harness across a commercial pair and a self-hosted pair: a hosted model with hosted embeddings against an open model served locally with local embeddings, each pair with its own vector collection.
- Probe before you trust: check each endpoint is alive (a models list or a health endpoint, with a short timeout) and treat placeholder keys as not configured, so an unconfigured pair is shown as unavailable instead of failing mid-conversation.
- Let the pairs choose their reranker independently, and migrate stored vectors for free when the corpus hash matches, instead of re-embedding everything when the vector store changes.

## Prove it with evals

- Keep two datasets: an agent task dataset (a dozen or more tasks across single mutations, arithmetic, wildcards, store inspection, compound question-plus-mutation, a second language, modify-proposal, guards, and navigation) and a RAG dataset (a dozen or more bilingual queries with ground truths, expected documents, currency and country constraints, and unanswerable hallucination traps).
- Score the agent tasks on more than a pass rate: task success rate, tool accuracy against expected and forbidden tools, state checks on the staged store, answer-term checks, latency p50 and p95, tokens per second, retries, JSON parse errors, and cost per task.
- Score retrieval with RAGAS — faithfulness, answer relevancy, context precision, context recall, answer correctness — and run the same suites against each provider pair so the comparison is a table, not an opinion.
- Keep a numbered integration test suite that exercises the harness without a model: staging, concurrency conflicts, predicate compilation, arithmetic and clamping, wildcards, no-op rejection, rollback, commit-after-rollback, atomic commit (two approvals on one base version, two approvals released together, restart midway through persistence), inspection-receipt enforcement, retrieval, the router, and the step stream. Run it before every change.

## Worked example: enable a payment method and 10 percent off all fiction

- The user runs Corner Books, a small online bookstore, live at v1, with three products: "The Salt Road" (hardcover) at 65, "The Salt Road" (paperback) at 58, and a leather bookmark at 90. A buy-now-pay-later provider is installed but disabled. The request: "enable the pay-later option and 10% off all fiction".
- The agent inspects the payment providers first and confirms the pay-later provider exists with id `paylater` and enabled false, then inspects the products and confirms which ones are fiction from their categories. It does not guess either fact. Each inspect returns a receipt — the IDs read and base version v1 — and the proposal must carry it, or the handler rejects the proposal.
- It searches the documentation for pay-later activation, so the answer about requirements is grounded in the docs rather than the model's memory.
- It proposes two operations: a standard replace `{op: "replace", path: "/paymentProviders[id=paylater]/enabled", value: true}` and a harness percentage operation `{op: "percentage", path: "/products[categories=Fiction]/price", value: -10}`.
- The harness compiles the operations: the predicate resolves `paylater` to its index, and the category predicate expands to the two fiction books only — the bookmark is an accessory, not fiction, so its price is untouched. The percentage compiles to replace operations: 65 becomes 58.50 and 58 becomes 52.20.
- Staging checks the base version (1 matches live v1), applies the patches to a clone, validates the whole store against the schema, and builds the diff: "Enabled payment gateway 'PayLater'", "Updated price for 'The Salt Road (hardcover)' from '65' to '58.5'", "Updated price for 'The Salt Road (paperback)' from '58' to '52.2'". Nothing is a no-op, so a pending session is created and the live store is still v1.
- The user accepts the proposal card. The commit first claims base version v1 atomically — no other writer can claim v1 after that — then writes v2 with a snapshot and a changelog entry holding the explanation and the two patches, as one atomic operation: the claim, the live change, the snapshot, and the history entry either all land or none does.
- The user then rolls back to v1. The live store returns to its v1 state, the rollback is logged, and the v2 snapshot stays on disk. A later change committed from v1 becomes v3, because the high-water mark is 2.

## What this skill does not cover

- There are no measured results behind this pattern. Run the evals yourself before quoting any number — a skill that states a success rate, a recall figure, or a latency without a run behind it is guessing.
- The reference shape here is one store in files on disk, plus snapshots and a changelog. That is fine for one shop and honest about its limits: there is no database and no backup story, and the concurrency control is the atomic version claim in the commit path plus the optimistic version check at staging — the harness is single-writer by design, and two writers never commit at the same time.
- Multi-tenant isolation needs more than this pattern. Shared retrieval with per-tenant files is the minimum: each tenant's state lives in its own files, and tenant-specific state never enters the shared cache. A hosted multi-tenant deployment needs its own design on top of this skill.
- The harness catches bad patches, not bad judgement. A model that proposes the wrong change, politely and with valid JSON, still needs the human on the proposal card. That is the point of the design, and it is also its limit.
