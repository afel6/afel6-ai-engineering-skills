# Engines by need, as of December 2026

Every engine fact below was checked against a page of the engine's own documentation opened in December 2026; source notes in the full repository of the skills repository (not installed with the skill) lists those pages. Defaults change between releases, so check the current docs of the version you pin. No engine here was benchmarked for this skill, and none is ranked: pick by the primitive you need, where the state must live, and who will operate it.

## First: do you need an engine?

- A few steps, minutes long, in one process, with no human wait: no. A status row per run, an idempotent job, a timeout per call and a retry with a cap are enough, and data-pipelines or system-design-fundamentals cover them.
- Waits of hours or days, human approvals, fan-out with caps, or a crash that must not redo paid model calls: yes. Then choose by the table in SKILL.md section 4 and confirm with the drills in `durable-execution.md`.

## Temporal

- Model: deterministic workflow code replayed against an event history; activities do the non-deterministic work, LLM calls included.
- Gives: activity retry policies (by default: 1 second initial interval, coefficient 2.0, maximum interval 100 times the initial one, unlimited attempts); Start-To-Close, Schedule-To-Close, Schedule-To-Start and heartbeat timeouts, one of the first two required; Signals and a waited condition with a timeout for approvals; Worker Versioning and patching for code changes.
- Leaves to you: a bounded attempt count, the idempotency of each activity, and jitter (the retry-policy page does not mention it). Workflow executions do not retry by default.

## Inngest

- Model: functions made of `step.run` calls whose results are memoized; the handler replays, so code outside a step can run again.
- Gives: four retries after the first attempt by default, a retry counter per step, `NonRetriableError`, an `onFailure` handler; `step.waitForEvent` with a timeout that returns null; an `idempotency` key expression that drops duplicate events for 24 hours; concurrency limits per key value.
- Leaves to you: the idempotency of each step's own call, and the route a null from a timed-out wait takes.

## Hatchet

- Model: tasks and DAG workflows; durable tasks keep an event log, sleep or wait for events, spawn children, and replay from the last checkpoint.
- Gives: `retries` (default 0) with a backoff factor and a backoff ceiling, `NonRetryableError`; a scheduling timeout (default 5 minutes) and an execution timeout (default 60 seconds); concurrency limits keyed by a CEL expression with `max_runs` and strategies such as group round robin.
- Leaves to you: stating retries at all, and an execution timeout long enough for a durable task's waits.

## Prefect

- Model: Python flows and tasks with an orchestration API and UI.
- Gives: `retries`, `retry_delay_seconds` (a number or a list), `exponential_backoff(backoff_factor=...)`, `retry_jitter_factor`, `retry_condition_fn`; `timeout_seconds` on tasks and flows; pausing or suspending a flow run to wait for input.
- Leaves to you: interrupting blocking calls (its docs say the timeout of a sync task on the default thread-pool runner cannot interrupt a blocking operation), and idempotency of the work each task does.

## LangGraph

- Model: a graph of nodes over shared state, saved by a checkpointer under a thread id; durability modes `exit`, `async` and `sync`.
- Gives: `interrupt()` to pause for a person and `Command(resume=...)` to continue; Postgres and MongoDB checkpointers its docs mark for production, SQLite and in-memory savers for experiments; resume from the last successful step without rerunning finished nodes.
- Leaves to you: the timeout of an interrupt (it waits until resumed), idempotency of any side effect before an `interrupt` call (the node reruns from its start), and retries with backoff around each model or tool call. Do not wrap `interrupt` in a bare try/except.

## AWS Step Functions

- Model: Amazon States Language state machines. Standard workflows run up to one year with exactly-once execution, suited to non-idempotent actions; Express workflows run up to five minutes, at-least-once when asynchronous and at-most-once when synchronous, without the `.sync` or `.waitForTaskToken` patterns.
- Gives: `Retry` (`IntervalSeconds` 1, `MaxAttempts` 3, `BackoffRate` 2.0 by default, `MaxDelaySeconds`, `JitterStrategy` FULL or NONE with NONE the default, `MaxAttempts` 0 meaning never retried); `Catch` to a fallback state; `TimeoutSeconds` and `HeartbeatSeconds`; `.waitForTaskToken` callbacks for approvals; a Map state with `MaxConcurrency` (0 means no limit; inline mode runs up to 40 iterations at once).
- Leaves to you: jitter (off by default), a timeout on every callback wait, and the fact that a `Retry` on an inline Map state reruns every iteration, not only the failed one.

## DBOS

- Model: a library in your application that checkpoints workflows and steps to Postgres, with no separate orchestration server.
- Gives: deterministic workflows with non-deterministic work in steps; an assigned workflow id that acts as an idempotency key; step retries with attempts, interval and backoff rate; workflow timeouts that cancel the workflow and its children; queues with global and per-worker concurrency; `recv` with a timeout that returns None.
- Leaves to you: turning step retries on where you want them, and the idempotency of each step's own call.

## Restate

- Model: durable handlers whose steps are journaled by the Restate server; Virtual Objects give keyed state, with at most one handler that can write it running per key at a time.
- Gives: retries with exponential backoff, a retry policy on each `run` block (`maxRetryAttempts`, `maxRetryDuration`), `TerminalError` for failures not worth retrying; awakeables that an outside system resolves, with `.orTimeout`; a sagas guide with compensations run in reverse order.
- Leaves to you: capping retries (set a policy rather than relying on defaults), choosing whether an exhausted invocation pauses or is killed, and idempotent compensations.
