# Durable execution: the rules, the primitives, the drills

Each rule names the failure it prevents and the primitive that implements it. Engine details were checked against pages of each engine's documentation opened in December 2026, listed in source notes in the full repository of the skills repository (not installed with the skill); `engines.md` has the rest. Where a rule is a house default rather than an engine fact, it says so.

## Checkpoint and resume

- Failure prevented: a crash after step seven of nine reruns steps one to six, paying for the model calls again and repeating their side effects.
- Primitive: the engine records each step's result and resumes from the last one: Temporal's event history, a LangGraph checkpointer keyed by thread id (`durability="sync"` writes each checkpoint before the next step starts), Inngest's memoized steps, DBOS's checkpoints in Postgres, Hatchet's durable event log, Restate's journal.
- LangGraph's in-memory and SQLite savers are for experiments; its docs mark the Postgres and MongoDB checkpointers as the production choices.

## Deterministic orchestration and replay

- Failure prevented: a resumed run takes a different branch than the first run because the code read the clock, a random value or a model answer outside a step, and the engine stops it with a non-determinism error or, worse, carries on.
- Rule: the workflow function only decides; every call to the outside world (model, tool, database, clock, random) is a step whose recorded result replay reads back, except an engine's replay-safe helper such as Temporal's `workflow.now()` or `workflow.uuid4()`. Temporal's docs list LLM invocations among the operations that belong in activities; Inngest warns that code outside a step can run again each time the handler replays.
- Version changes: Temporal recommends Worker Versioning, with patching as the other route; test a change by replaying recorded histories before you deploy it.

## Idempotency keys

- Failure prevented: a retry after a timeout charges the card twice, because the first call succeeded and its answer was lost.
- Rule: build the key from values fixed once for the run (run id, order id, event id) plus the step id, send it on every attempt, and confirm the target deduplicates on it. A key with the attempt number, the clock or a fresh random value in it is a new key every time (WFO-05).
- Engine help: an assigned DBOS workflow id acts as an idempotency key for the whole workflow; Inngest's `idempotency` option drops duplicate triggering events within 24 hours; Step Functions Standard starts no second execution under a name already used (the same name and input while it runs returns the first execution; the name is free again 90 days after it closes). None of these makes the call inside a step safe to repeat; only the target's own deduplication does.

## Retries with backoff and jitter

- Failure prevented: a provider outage turns into a retry storm, every worker retrying at the same moment, and every layer multiplying the attempts beneath it (AWS Builders' Library, "Timeouts, retries, and backoff with jitter").
- Rule: retry at one layer, bound the attempts, back off exponentially with a ceiling, add jitter, and mark permanent errors as not retryable (Temporal non-retryable errors, Inngest `NonRetriableError`, Hatchet `NonRetryableError`, Restate `TerminalError`). Honour a provider's Retry-After where it sends one.
- Defaults differ, so the spec states the policy: Temporal retries an activity with no attempt limit by default, starting at 1 second with a backoff coefficient of 2.0; Step Functions retries only when a state has a `Retry` field, whose `JitterStrategy` defaults to `NONE`; Inngest allows four retries after the first attempt; Hatchet's `retries` defaults to 0. In this skill's spec `max_attempts` counts the first attempt (Temporal's meaning); Step Functions' `MaxAttempts` and Hatchet's `retries` count retries only.

## Timeouts everywhere

- Failure prevented: a hung model call or tool holds a worker slot and the run for ever.
- Rule: every step gets a timeout (WFO-04) sized from the latency you measured, and every wait gets one too. Temporal requires a Start-To-Close or Schedule-To-Close timeout on each activity; Hatchet's execution timeout defaults to 60 seconds; Step Functions applies a default to request-response tasks.
- A timeout ends the wait, not always the work: Temporal does not stop activity code already running on the worker, and Prefect says the timeout of a sync task on its default thread-pool runner cannot interrupt a blocking operation. The side effect still needs its key.

## Sagas and compensation

- Failure prevented: a booking flow reserves a flight and a hotel, the payment fails for good, and the reservations stay held.
- Rule (Garcia-Molina and Salem, "Sagas", 1987): run a long transaction as a sequence of steps, each with a compensating step that undoes it semantically, and on a failure that will not heal run the compensations of the finished steps in reverse order. Restate's sagas guide adds that compensations must be idempotent, because they are retried.
- In the spec, `compensation` names the undo step, which needs its own idempotency key and more than one attempt (WFO-07). An effect nothing can undo (an email sent) gets no compensation: put it last, after every step that can still fail.

## Human-in-the-loop waits

- Failure prevented: an approval request nobody answers keeps the run open for months, or a timeout quietly approves.
- Rule: wait durably, with a timeout and an escalation route (WFO-08). Temporal's approval pattern waits for a Signal with a timeout and takes the timeout path; Inngest's `step.waitForEvent` returns null when its timeout passes; Restate puts `.orTimeout` on an awakeable; DBOS `recv` returns None after its timeout; a Step Functions task token waits up to the one-year execution quota unless `HeartbeatSeconds` or `TimeoutSeconds` is set. A LangGraph `interrupt` waits until resumed, so schedule the timeout yourself, and remember that the interrupted node runs again from its start on resume: side effects before the `interrupt` call must be idempotent.

## Fan-out caps, poison messages and dead letters

- Cap concurrency at what the slowest downstream takes, usually the model's rate limit (WFO-09). A Step Functions Map state's `MaxConcurrency` of 0 means no limit; Inngest and Hatchet limit concurrency per key, so one tenant cannot take every slot.
- A poison message fails every attempt. After the retry budget, move it to the `dead_letter` (WFO-12) and replay it by hand after the fix; Inngest's `onFailure` handler and Step Functions' `Catch` are the hooks for that route.
- The dead-letter record holds what a person needs to fix and replay the run: the run id, the step id, the input, the attempt count, and the first and the last error. The first error often names the cause; the last is the one the retry budget ended on.
- Replay with the original ids, so every idempotency key resolves as before and the target deduplicates what already happened; a fresh run id re-sends every side effect. Step Functions' redrive continues a failed Standard Workflow execution from the failed step with the same input and the same execution ARN, within 14 days of its close, and restarts the retry counts at 0. A Temporal Reset creates a new Workflow Execution with the same Workflow ID, so build the keys from the Workflow ID.
- Alert on the dead letter's depth and on the age of its oldest item, and keep items longer than the source keeps them. On Amazon SQS, alarm on the dead-letter queue's `ApproximateNumberOfMessagesVisible`, and set its retention above the source queue's: a standard queue keeps a message's original enqueue time when it moves the message, so the clock does not restart.

## Loop caps

- Every evaluator-optimizer and agent loop gets `max_iterations` and `stop_when` (WFO-11). The cap value is a house default you set from cost: as a starting point, three rounds for evaluator-optimizer is a configurable house default, not a sourced figure.

## Drills before you trust it

Run each on the engine you chose, in staging, and keep the evidence:

1. Kill the worker after a side effect and before its result is recorded: the run resumes and the target shows one effect.
2. Make the model return invalid output: the schema check stops it, the retry budget runs, then the fallback route takes over.
3. Let a human wait time out: the run takes the escalation route and approves nothing.
4. Fail a late step for good: the compensations run in reverse order; fail one compensation once and see it retried to success.
5. Feed a poison input: the run lands in the dead letter with its input, attempt count and first and last error, the depth alert fires, and a replay after the fix, under the original ids, completes it while the target shows each effect once.
6. Deploy changed workflow code while a run waits: the waiting run finishes correctly on its version.
7. Fan out well past the cap: concurrency never exceeds the cap, and rate-limit errors are retried with jitter.
8. Make the evaluator never pass: the loop stops at `max_iterations` and returns the best draft with a flag.
