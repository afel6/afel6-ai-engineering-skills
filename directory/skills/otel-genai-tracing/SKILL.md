---
name: otel-genai-tracing
description: "Use when adding OpenTelemetry spans or metrics to LLM calls, retrieval, tool calls or agent runs: gen_ai.* names per the GenAI semantic conventions, prompt and response capture off, allow-list redaction before export, sampling that keeps errors. Not for non-GenAI service tracing or Langfuse SDK setup (langfuse)."
---

# OTel GenAI Tracing

Emit standard OpenTelemetry GenAI spans and metrics, keep prompt and response content out of exported traces, and sample so errors survive.

Read references/attributes.md for the full list of span names, `gen_ai.*` attributes and metrics, and the conventions version it was read against.

## Spans

- One span per model call, retrieval step, tool execution and agent run, named as the conventions name them (for example `chat <model>`, `retrieval`, `execute_tool <tool>`, `invoke_agent <agent>`).
- Nest them as one run: the agent span is the parent, and retrieval, model and tool spans are its children. A tool span is a sibling of the model span that requested the call, not its child, because that model call has ended before the tool runs. When a tool invokes another agent, that agent's `invoke_agent` span is a child of the tool span.
- On model-call spans, set `gen_ai.operation.name`, `gen_ai.provider.name` (never the old `gen_ai.system`), `gen_ai.request.model` and `gen_ai.response.model`, plus token counts, finish reasons and `error.type` on failure. Other spans have their own attributes. Every span sets `gen_ai.operation.name`, and `error.type` on failure. Tool spans add `gen_ai.tool.name`, plus the tool call id and type when available. Retrieval spans add `gen_ai.retrieval.top_k`. In-process agent spans add the agent name, and `gen_ai.request.model` only when the agent uses a single model. Do not put provider or response-model attributes on retrieval, tool or in-process agent spans (in v0.1.0 they define none). See references/attributes.md.
- Record prompt name and version, and the generation settings, on the model span.
- Set attributes a sampler needs when the span starts, not when it ends. On model-call spans these are operation, provider, requested model, server address and port; other span types list their own (see references/attributes.md).
- Use `gen_ai.agent.name` only for a real, low-cardinality name. Leave it off rather than use a class name or framework default.
- Put app-specific attributes (tenant, request id, question id) in your own namespace or, for a single-tenant deployment, on the resource, never under `gen_ai.*`. Keep the tenant out of span names.

## Keep content out, and enforce it before export

Content attributes are opt-in in the conventions: input and output messages, system instructions, tool call arguments and results, retrieved documents, retrieval query text. Leave them off unless an authorised reviewer needs one for a specific replay.

Layer the controls in this order:

1. **At the source.** Keep content capture off in the instrumentation's own setting. Check its docs for the setting name; do not assume a default.
2. **In an exporter wrapper.** Wrap the span exporter so it copies each span without the attributes that are not on your allow-list, then exports the copy. A span processor's on-end hook receives a read-only span in the common SDKs (Python `on_end(ReadableSpan)`, JS `onEnd(ReadableSpan)`), so do not delete attributes there.
3. **Or in a Collector processor.** Use the `redaction` processor with `allowed_keys` (fail-closed: an empty list removes every attribute unless `allow_all_keys` is true).

Rules for the allow-list:

- Use an allow-list, not a block-list, so a content attribute added in a later conventions version is dropped by default.
- Allow only: operation, provider, requested and served model, prompt name and version, generation settings, finish reasons, response id, token counts, tool name, tool call id and type, conversation id, agent name and id, retrieval limit, `error.type`, `server.address`, `server.port`, and the app-namespace keys you set yourself (see Spans).
- The Collector `redaction` processor checks `allowed_keys` against resource, scope, span and span-event attributes on every span in its pipeline, not only GenAI spans. When you use this list as `allowed_keys`, also add every resource key (`service.name`, the tenant attribute, other `service.*`/`deployment.*` keys) and every non-GenAI span key (for example `http.*`, `db.*`) that the pipeline must keep. Otherwise do the allow-listing in the exporter wrapper (step 2), where you choose which spans it applies to. Do not split a trace's spans across Collector pipelines, because tail sampling needs the whole trace (see Sampling).
- Treat `*_ref` attributes (URIs to external storage) as content unless that store is access-controlled and its retention is written down.
- Scrub values too: mask anything shaped like a secret, token or record number in the attributes that remain (the redaction processor's `blocked_values` does this). Drop values you cannot classify.

Test it as a security control: export one span with a fake secret in an input message, a fake token in a tool result and a personal name in a retrieved document. Read the exported JSON in your backend. It passes only if none of the three appears. Keep the test in the suite.

## Sampling

Write the rates down before turning tracing on, and adjust them from measured volume.

- Head sampling (the SDK sampler) decides when the trace starts, before any error exists, so it cannot keep every error. A trace it drops is never exported, so no later sampler can recover it. When a tail sampler keeps errors (next bullet), leave the SDK sampler at its default, parent-based always-on, and set the base rate (for example 10 percent) in the tail `probabilistic` policy. Use a head ratio for the base rate only when there is no tail sampler. If volume forces both, errors are kept only among the traces the head sampler kept: write that effective error rate down.
- To keep 100 percent of error traces, use tail sampling, for example the Collector's `tail_sampling` processor: a `status_code` policy with `status_codes: [ERROR]` beside a `probabilistic` policy. A trace is kept if any policy matches.
- That policy reads the span status, not `error.type`: on every failure set the span status to `ERROR` as well as `error.type`, and check that your instrumentation does both. A failed span left with status UNSET is sampled like a success.
- Tail sampling buffers whole traces (`decision_wait`), so route all spans of a trace to the same Collector instance. Check the processor's README for load-balancing guidance.
- Record the sampling decision so a missing trace is explainable.
- Compare exported span volume with the written rate weekly.

## Metrics

Record duration, time to first chunk and token usage for inference, plus retrieval and tool durations. Tag metrics only with operation, model and provider; never with conversation id, tenant or question id. Names and the migration from older metric names are in references/attributes.md.

## Check before you ship

- Every span name follows the pattern, and no span carries an unknown attribute in the `gen_ai.*` namespace.
- The redaction test passes, and a full exported trace holds no content attribute outside the allow-list.
- Error traces are kept by a tail-sampling policy, the SDK sampler is parent-based always-on (or the reduced error retention from a head ratio is written down), and the rates are written beside the exporter config.
- Dashboards query only defined attribute names, and the conventions release you built against is pinned in your repo.
- The tenant appears only in your own attribute namespace: a span attribute set on each request (for example `com.example.tenant.id`), or, when one process serves only one tenant, a resource attribute. Never put it under `gen_ai.*`, in a span name or in a metric label.

No script ships with this skill: the checks are human ones (export a trace, read the span JSON, run the redaction test).
