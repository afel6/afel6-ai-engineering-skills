# The workflow spec and its checks

`${CLAUDE_SKILL_DIR}/scripts/workflow-check.py` reads one JSON file that describes a workflow before, or beside, its code. It uses the standard library only, accepts a UTF-8 byte-order mark, and refuses a key stated twice in one object, NaN and Infinity, so a spec means one thing.

## Fields

Top level:

- `start` (required): the id of the first step.
- `steps` (required): a non-empty list of step objects. No list, or an empty one, exits 2: there is nothing to check.
- `edges`: a list of `{"from": <id>, "to": <id>}` objects; `"loop": true` marks the edge that goes back round a loop, and `"when"` is free text the checker does not read. Missing means no edges.
- `dead_letter` (required): the queue, table or handler that keeps a run whose retries are spent, with its input and last error.
- `workflow`: a name; not checked.

Every step:

- `id`: a non-empty string, unique in the spec. `kind`: one of `llm`, `tool`, `human`, `fan_out`, `loop`. A plain code step is a `tool` step.
- `timeout_s`: seconds, a finite number above zero.
- `terminal`: true on a step that ends a run. `side_effect`: true on a step that changes something outside the workflow (a payment, an email, a write).
- `retry`: `{"max_attempts": n}` where n counts the first attempt; with n above 1 also `initial_s` (the first wait), `backoff` (`exponential` or `fixed`), optional `max_s` (the longest wait) and `jitter` (`full`, `equal`, `decorrelated` or `none`). Step Functions' `MaxAttempts` and Hatchet's `retries` count retries only: add one.
- `idempotency_key`: a template such as `{run_id}:charge`; placeholders are `{...}` or `${...}`.
- `compensation`: the id of the step that undoes this one.
- Other keys are notes the checker does not read, except a key that is one of the fields above spelled another way (`sideEffect`, `Timeout_S`, `side_effects`, `has_side_effect`), which fails WFO-01.

By kind:

- `llm`: `output_schema` (a JSON Schema object or a schema name) and/or `on_invalid` (the fallback step).
- `human`: `on_timeout`, the step taken when nobody answers in `timeout_s`.
- `fan_out`: `max_concurrency`.
- `loop`: `max_iterations` and `stop_when`. A loop step either closes a cycle through a `"loop": true` edge (evaluator-optimizer) or stands for an agent whose own loop it caps.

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

## The checks

- `WFO-01` structure: a step that is not an object, an id that is missing, blank or repeated, an unknown kind, `terminal` or `side_effect` that is not true or false, an edge that is not an object or names a step that does not exist, `loop` that is not true or false, a `start` that names no step, and a step key that differs from a step field only in case, `_`, `-`, white space, a leading `is` or `has`, or a trailing `s` (`sideEffect`, `side_effects`, `has_side_effect`), because the field's own check would not run.
- `WFO-02` graph shape: the edges without `loop`, plus each `on_invalid` and `on_timeout` route, must form no cycle; the finding names the steps on it. A loop edge must leave a `loop` step. A terminal step must have no outgoing edge (its failure routes do not count). A loop edge whose target cannot reach its source over any edge or route, loop edges included, is a warning: it closes no cycle.
- `WFO-03` termination: every step reachable from `start` over all edges and routes, at least one terminal step, and a path to a terminal step from every reachable step. Steps named as a `compensation` run on the way back and are exempt.
- `WFO-04` timeouts on every step: `true`, a string, 0, a negative number, NaN and Infinity all fail.
- `WFO-05` side effects: a `side_effect` step must carry `retry`; with more than one attempt it needs an `idempotency_key`. A compensation does not replace the key: it undoes the step after a later failure, it does not stop a retried call from running twice. The key test reads names, not values. A key fails when a placeholder has the word `attempt`, `attempts`, `retry` or `retries`, alone or inside a snake_case or camelCase name (`{attempt_number}`, `{retryCount}`); when it names a clock or random call (`now`, `utcnow`, `uuid1`, `uuid4`, `uuid7`, `uuidv1`, `uuidv4`, `uuidv7`, `randomUUID`, `random`, `randint`, `randrange`, `token_hex`, `token_urlsafe`, `nonce`, `ulid`, `nanoid`, `cuid`, `time_ns`, `monotonic`, `monotonic_ns`, `perf_counter`), as in `{uuid.uuid4().hex}`, `{uuidv4()}` or `{time.time_ns()}`, or calls a name with `now`, `utcnow`, `random`, `randint`, `randrange`, `nonce`, `ulid`, `nanoid`, `cuid` or `monotonic` as one camelCase or snake_case word (`{crypto.randomBytes(8)}`, `{get_random_id()}`); when it holds `new Date()` with no argument; or when it is made only of those names and `today`, `time`, `timestamp`, `date`, `datetime`, `rand`, `uuid`, `v1`, `v4` and `v7` (`{uuid.v4()}`). A placeholder that starts with `workflow.` in any case (Temporal's replay-safe `{workflow.uuid4()}`, `{workflow.now()}`, `{Workflow.randomUUID()}`) passes the clock and random test, since replay returns the same value; an attempt word in it still fails. `{event.timestamp}` and `{input.order_uuid}` pass, because they are read from the input once; a value computed under another name passes unseen. A key with no placeholder is a warning: it is the same for every run. A key identical to another step's key is a warning too: add the step id, or the second call can be taken for the first.
- `WFO-06` retry policy: `max_attempts` must be a whole number of at least 1. Zero fails because it means "no limit" in Temporal and "never retried" in Step Functions. With more than one attempt: `initial_s` above zero, a known `backoff`, `max_s` at or above `initial_s`, a known `jitter`; a missing jitter or `none` is a warning. An `llm` or `fan_out` step with no `retry` is a warning, because it inherits the engine default (unlimited attempts on Temporal); `{"max_attempts": 1}` states that it is never retried. A whole number may be written `4` or `4.0`, here and in every cap.
- `WFO-07` compensation: names another step, and that step has an `idempotency_key` and more than one attempt, because it is retried until it succeeds.
- `WFO-08` human steps: `on_timeout` names another step. Whether that step escalates rather than approves is for a person to read.
- `WFO-09` fan-out steps: `max_concurrency` is a whole number of at least 1.
- `WFO-10` LLM steps: an `output_schema` that is a non-empty object or name, or an `on_invalid` that names another step; a present but empty or wrongly typed value fails.
- `WFO-11` loop steps: `max_iterations` is a whole number of at least 1, and `stop_when` is non-empty text.
- `WFO-12` the spec names a `dead_letter`.

## Output and exit codes

- Text mode prints one line per finding (severity, id, file, message, evidence) and a summary line. `--json` prints `spec`, `steps`, `edges`, `failed`, `warnings` and `findings`, each finding with `id`, `severity`, `file`, `line` (always 0: a JSON spec has no line per finding), `message`, `evidence` and `remediation`. `--strict` counts warnings as failures. Characters that change text direction or are invisible are escaped as `\uXXXX` in the output, in step ids, evidence and the file path alike, and on stderr.
- Exit 0: no failing check. Exit 1: a check failed. Exit 2: bad usage, a missing path or a folder, a file over 10 MB (10,485,760 bytes), an empty or unreadable file, text that is not UTF-8, malformed JSON, a root that is not an object, no steps, or an internal error; one line on stderr, never a traceback. `--self-test` runs a clean spec, one planted fault per check and one warning-only spec, and prints one count line.

## What it cannot see

- Whether the code does what the spec says, whether the target system honours the key, whether a timeout fits the measured latency, whether a cap is affordable, whether a schema is strict enough, and whether the orchestration code is deterministic. Those need a person, the replay test of your engine, and the drills in `durable-execution.md`.
- A cap is checked for being a whole number of at least 1, not for being sensible: a `max_iterations` of a million passes.
