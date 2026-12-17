# Workflow spec and manual review

Use this format to describe a workflow before or beside its code. Keep the JSON valid and unambiguous: use UTF-8, do not repeat keys, and do not use NaN or Infinity. This bundle contains no executable workflow validator; compare the spec and implementation manually.

## Fields

Top level:

- `start`: id of the first step.
- `steps`: non-empty list of step objects.
- `edges`: list of `{"from": <id>, "to": <id>}` objects; `"loop": true` marks an intentional loop edge, and `"when"` describes a condition in free text.
- `dead_letter`: queue, table or handler that keeps a run whose retries are spent, with its input and last error.
- `workflow`: optional name.

Every step has a unique, non-empty `id`, a `kind` (`llm`, `tool`, `human`, `fan_out` or `loop`), and a finite positive `timeout_s`. A plain code step is a `tool` step. `terminal` marks a step that ends a run; `side_effect` marks a step that changes something outside the workflow.

Use `retry` with `max_attempts` counting the first attempt. For more than one attempt, document `initial_s`, `backoff` (`exponential` or `fixed`), optional `max_s`, and `jitter` (`full`, `equal`, `decorrelated` or `none`). Step Functions' `MaxAttempts` and Hatchet's `retries` count retries only; add one when documenting them here.

Use `idempotency_key` for a retryable side effect, such as `{run_id}:charge`, and `compensation` for the step that undoes a side effect. Avoid keys derived from an attempt number, clock or fresh random value; use stable identifiers from the run or input, and include the step id when needed to prevent collisions.

By kind:

- `llm`: document `output_schema` and/or `on_invalid` fallback step.
- `human`: document `on_timeout`, the step taken when nobody answers before the timeout.
- `fan_out`: document `max_concurrency`.
- `loop`: document `max_iterations` and `stop_when`. A loop step either closes a cycle through a `"loop": true` edge or represents an agent whose own loop it caps.

## Example

```json
{"start": "draft", "dead_letter": "replies-dead-letter",
 "steps": [
  {"id": "draft", "kind": "llm", "timeout_s": 60, "output_schema": "reply.v1", "retry": {"max_attempts": 1}},
  {"id": "judge", "kind": "llm", "timeout_s": 30, "output_schema": {"type": "object", "required": ["score"]},
   "retry": {"max_attempts": 3, "initial_s": 1, "backoff": "exponential", "max_s": 20, "jitter": "full"}},
  {"id": "polish", "kind": "loop", "timeout_s": 600, "max_iterations": 3, "stop_when": "judge.score >= 0.8"},
  {"id": "approve", "kind": "human", "timeout_s": 86400, "on_timeout": "escalate"},
  {"id": "send", "kind": "tool", "timeout_s": 30, "side_effect": true,
   "idempotency_key": "{run_id}:send", "terminal": true,
   "retry": {"max_attempts": 4, "initial_s": 2, "backoff": "exponential", "max_s": 60, "jitter": "full"}},
  {"id": "escalate", "kind": "tool", "timeout_s": 30, "terminal": true}],
 "edges": [{"from": "draft", "to": "judge"}, {"from": "judge", "to": "polish"},
  {"from": "polish", "to": "draft", "loop": true}, {"from": "polish", "to": "approve"},
  {"from": "approve", "to": "send"}]}
```

## Review criteria

- Confirm each step is an object with a unique id and known kind, all edges and routes name existing steps, and the start id exists.
- Check graph shape: ordinary edges and failure routes are acyclic; intentional loop edges leave loop steps; terminal steps have no ordinary outgoing edges; every reachable path can reach a terminal step.
- Require finite, positive timeouts for every step and a non-empty dead-letter destination.
- For every side effect, confirm retries are bounded and use a stable idempotency key. A compensation does not prevent duplicate execution during retries; it handles a later failure. Check compensation steps are themselves safe to retry.
- Confirm each retry policy has a positive attempt count, bounded backoff and an explicit jitter choice. Review engine defaults rather than inheriting them unknowingly.
- Confirm human waits time out to an escalation or refusal, not an approval. Bound fan-out concurrency.
- Validate model output against a schema before later steps consume it. Bound every loop with a positive iteration cap and a meaningful stop condition.
- Compare the implementation with the spec, including whether the target honors idempotency keys, timeouts are realistic and the concurrency and iteration caps are affordable.

A well-formed spec does not prove that code follows it, that a target honors a key, or that a timeout and cap are sensible. Use the engine replay test and fault-injection drills in `durable-execution.md`.
