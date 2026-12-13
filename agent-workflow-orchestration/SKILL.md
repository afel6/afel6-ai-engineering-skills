---
name: agent-workflow-orchestration
description: "Use when running LLM calls, tools, humans or agents as a durable workflow: workflow or agent, the five composable patterns, checkpoints and replay, idempotency keys, retries with jitter, timeouts, sagas, human-wait timeouts, fan-out and loop caps, dead letters, engine choice. Not for one agent's loop (agent-production), framework choice (agent-frameworks) or batch ingest (data-pipelines)."
---

# Agent Workflow Orchestration

Run model calls, tools, human approvals and whole agents as a workflow that survives a crash, a retry and a week-long wait without doing anything twice. Write the workflow as a spec first, check it with the script in section 6, then build it on an engine. Sources are named by title; links and verification status are in the repo's SOURCES.md.

## 1. Workflow or agent

- A workflow runs model calls and tools through code paths you wrote in advance; an agent lets the model choose its own steps and tools (Anthropic, "Building effective agents", December 2024). Start from the simplest thing that works: one model call with retrieval and examples, then a workflow, then an agent only when the steps cannot be named in advance.
- Choose a workflow when you can draw the steps today, when each step can be checked on its own, and when cost, latency and audit must be predictable. Choose an agent when the path depends on what the model finds and you can afford more calls and compounding errors.
- An agent can be one step inside a workflow: give that step kind `loop` with a step cap and a stop criterion. What happens inside the loop (state machine, tool scopes, approvals) belongs to agent-production.
- Write the spec before the code: steps, edges, step kinds, timeouts, retry policies, side effects. The checker reads that spec; `references/workflow-spec.md` gives the format.

## 2. Pick the pattern

| Pattern | Fits when | It must carry |
| --- | --- | --- |
| Prompt chaining | the task splits cleanly into fixed steps | a programmatic gate between steps that stops or reroutes, and a schema on each model output |
| Routing | inputs fall into distinct categories that are better handled apart | a schema on the classifier's answer and a fallback route for an invalid or unsure answer |
| Parallelisation, sectioning | independent subtasks can run at once | a concurrency cap and a join rule for a failed branch |
| Parallelisation, voting | several attempts at one task raise confidence | the aggregation and tie rule written before the run, and a cap |
| Orchestrator-workers | the subtasks cannot be predicted in advance | a schema on the plan, a cap on workers and on concurrency, a dead letter for a failed worker |
| Evaluator-optimizer | clear evaluation criteria exist and feedback improves the draft | a maximum iteration count, a stop criterion, and the best draft kept when the cap is hit |

The five patterns and their "when to use" tests come from "Building effective agents"; the gates, caps and fallbacks are what make them safe to run unattended. Read `references/patterns.md` for the failure each one invites.

## 3. Make it durable

- Checkpoint after every step and resume from the last checkpoint, so a finished step never runs again. Every engine in section 4 records step results; a script with no store records none.
- Keep the orchestration code deterministic. Clock reads, random values, network calls and every model call go inside a step (an activity in Temporal), whose recorded result replay reads back. A model call is never deterministic, so it is always a step.
- Version the workflow: a run started on old code must not replay on changed code without the engine's versioning (Temporal recommends Worker Versioning; patching is its other route).
- Give every side-effecting step an idempotency key built from values fixed once for the run (run id, order id, event id), never from the attempt number, the clock or a fresh random value, and make sure the target system honours it.
- Retry with a bounded attempt count, exponential backoff and jitter, retry at one layer only because retries multiply across layers, and list the errors that must not be retried (validation errors, refusals, most 4xx answers). Engine defaults differ: Temporal retries an activity without limit, Step Functions fails the run on a state error unless the state has `Retry` or `Catch`, Inngest allows four retries, Hatchet none. State the policy in the spec.
- Put a timeout on every step and every wait. A timed-out step may still be running (Temporal says the activity code on the worker is not stopped), so the key above still matters.
- For a side effect the target cannot deduplicate or roll back, register a compensating step before moving on, and on a failure that will not heal run the compensations in reverse order. A compensation must be idempotent and retried until it succeeds (Garcia-Molina and Salem, "Sagas", 1987; Restate's sagas guide).
- Wait for a human durably, with a timeout and an `on_timeout` route that escalates or rejects and never approves. A LangGraph `interrupt` waits until you resume it, so the timeout is yours to schedule, and the node runs again from its start on resume.
- Cap fan-out concurrency (a Step Functions Map state with `MaxConcurrency` 0 has no limit), and size the cap to the model provider's rate limit, not to the item count.
- After the retry budget, move the failed run or item to a dead letter with its input and its last error, alert, and replay it by hand once the cause is fixed. Never retry a poison message for ever.
- Cap every evaluator-optimizer and agent loop with `max_iterations` and a stop criterion; at the cap, return the best result with a flag or route to a human.
- Validate every model output against a schema before the next step reads it; on failure retry within the budget or route to a fallback step.

`references/durable-execution.md` has each rule with its engine primitive and the drills that prove it.

## 4. Choose an engine by need

| Your need | Start with |
| --- | --- |
| Long-running runs (days to months), several languages, strict replay | Temporal |
| Event-driven functions on serverless hosts, waits for events, per-key flow control | Inngest |
| Durable steps as a library inside an app that already runs Postgres | DBOS |
| A task platform with DAGs, durable tasks and per-key concurrency limits | Hatchet |
| Python data and ML flows with retries, schedules and a UI | Prefect |
| A graph of LLM nodes with per-thread state and human interrupts | LangGraph with a production checkpointer |
| AWS-native JSON state machines, callbacks, exactly-once runs up to a year | AWS Step Functions (Standard) |
| Low-latency durable handlers with a journal, awakeables and keyed state | Restate |

- Pick by the primitive you need (durable timers, signals, per-key concurrency, schedules, your language), where the state must live, and who will operate it. A short run of a few steps in one process needs no engine: a status table and an idempotent job is enough.
- Before you commit, run the drills in `references/durable-execution.md` on the candidate: kill a worker mid-step, time out a human wait, fail a compensation once. `references/engines.md` maps each engine's primitives to the rules above.

## 5. Hand tracing off

- One trace per run, one span per step, with the workflow name, run id, step id and attempt number as attributes; a retry is a new attempt span under the same step, and a resumed run links to the run it resumes. Never put a prompt, an answer or the idempotency key's input values in an attribute.
- Model, tool and agent spans inside a step follow otel-genai-tracing, which owns the names and the redaction rules.

## 6. Check the spec

```bash
python "${CLAUDE_SKILL_DIR}/scripts/workflow-check.py" <spec.json>
python "${CLAUDE_SKILL_DIR}/scripts/workflow-check.py" <spec.json> --json --strict
python "${CLAUDE_SKILL_DIR}/scripts/workflow-check.py" --self-test
```

Scripts need Python 3.10+ (`python` on Windows; use `python3` if `python` is missing). The checks (`WFO-01`–`WFO-12`), field by field in `references/workflow-spec.md`:

- `WFO-01` structure: unique step ids, known kinds, edges and `start` that name real steps, flags that are true or false.
- `WFO-02` the graph is acyclic except for edges marked `loop` that leave a `loop` step; a terminal step has no outgoing edge.
- `WFO-03` every step is reachable from `start`, at least one step is terminal, and every step can reach one; compensation steps are exempt.
- `WFO-04` every step has a finite, positive `timeout_s`.
- `WFO-05` every side-effecting step states its retry policy; one with more than one attempt has an idempotency key, and no key is built from the attempt, the clock or a random value.
- `WFO-06` every retry policy is bounded, and one with more than one attempt has a backoff interval; no jitter is a warning.
- `WFO-07` a compensation names another step that has an idempotency key and is retried.
- `WFO-08` a human step has `on_timeout` naming another step.
- `WFO-09` a fan-out step has `max_concurrency`.
- `WFO-10` an LLM step has an `output_schema` or an `on_invalid` fallback step.
- `WFO-11` a loop step has `max_iterations` and a `stop_when` criterion.
- `WFO-12` the workflow names a `dead_letter`.

Exit 0: no failing check (`--strict` also fails on a warning). Exit 1: a check failed. Exit 2: bad usage, an unreadable or malformed file, or a spec with no steps, as one line on stderr with no traceback. The checker reads the spec, not your code: whether the code matches the spec, whether the target honours the key, and whether a timeout or a cap is sensible still need a person and the drills.

## 7. Where this skill stops

- One tool-using agent's state machine, step caps, approval gates and write retries: agent-production. Choosing the agent framework: agent-frameworks.
- A model writing to live structured state through proposals: deterministic-agent-harness. Replacing routine model-picked steps with code: executable-decision-graphs.
- A long multi-session coding task under a harness: harness-prompt. Queues, idempotency keys and circuit breakers across a whole system: system-design-fundamentals. Batch and webhook ingest: data-pipelines.

## References

- `references/patterns.md`: the five patterns, their failure modes, and the workflow-or-agent test.
- `references/durable-execution.md`: each durability rule with its engine primitive, and the failure drills.
- `references/engines.md`: what each engine gives and what it leaves to you, as of December 2026.
- `references/workflow-spec.md`: the spec format, every check, and what the checker cannot see.
