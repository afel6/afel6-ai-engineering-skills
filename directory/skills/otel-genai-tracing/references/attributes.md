# GenAI span and metric catalogue

Source: the OpenTelemetry GenAI semantic conventions in the open-telemetry/semantic-conventions-genai repository (Development status), release v0.1.0 of 21 November 2026, as read on 5 December 2026; check the repo for the current release. The conventions can rename attributes: pin the release you build against in your repo and re-check names before upgrading.

## Span names and kinds

| Operation | Span name | Kind | `gen_ai.operation.name` |
|---|---|---|---|
| Model call | `<operation> <model>`, e.g. `chat <model>` | CLIENT | the operation (e.g. `chat`) |
| Retrieval | `retrieval` | INTERNAL | `retrieval` |
| Tool execution | `execute_tool <tool>` | INTERNAL | `execute_tool` |
| Agent (model drives control flow) | `invoke_agent <agent>` | per agent spans doc | `invoke_agent` |
| Workflow (app defines control flow) | `invoke_workflow <workflow>` | per agent spans doc | `invoke_workflow` |
| Other framework entrypoint | `invoke <entrypoint>`, e.g. `invoke_runner` | per agent spans doc | |

Agent spans are defined in the agent spans document of the same repository.

## Attributes

- Provider: `gen_ai.provider.name`, using a listed value (`openai`, `anthropic`, `aws.bedrock`, `azure.ai.openai`, `gcp.vertex_ai`, `ollama`, ...). `gen_ai.system` is the old name; do not emit it.
- Models: `gen_ai.request.model` (asked for), `gen_ai.response.model` (served; differs when an alias maps to a dated variant).
- Prompt: `gen_ai.prompt.name`, `gen_ai.prompt.version`.
- Generation settings: `gen_ai.request.temperature`, `.max_tokens`, `.seed`, `.top_p`, `.top_k`.
- Outcome: `gen_ai.response.finish_reasons`, `gen_ai.response.id`, `error.type` (provider error code or exception name; `_OTHER` only when no defined value applies).
- Tokens: `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.cache_read.input_tokens`, `gen_ai.usage.cache_write.input_tokens`, `gen_ai.usage.reasoning.output_tokens` (when reported).
- Retrieval: `gen_ai.retrieval.documents` (each with id and relevance score; opt-in), `gen_ai.retrieval.top_k`, `gen_ai.retrieval.query.text` (opt-in). The conventions define no citation attribute: a citation is the id of the retrieved document.
- Tools: `gen_ai.tool.name`, `gen_ai.tool.call.id`, `gen_ai.tool.type`, `gen_ai.tool.call.arguments` and `gen_ai.tool.call.result` (opt-in).
- Agents: `gen_ai.agent.name`, and `gen_ai.agent.id` for the agent id. v0.1.0 removed `gen_ai.agent.id` and `gen_ai.agent.version` from the in-process agent span, so do not set them there.
- Conversation: `gen_ai.conversation.id`; propagate to nested spans.
- Content (all opt-in): `gen_ai.input.messages`, `gen_ai.output.messages`, `gen_ai.system_instructions`, and the reference forms `gen_ai.input.messages_ref`, `gen_ai.output.messages_ref`, `gen_ai.system_instructions_ref`.
- Sampling-relevant at creation: on model-call spans, operation name, provider name, requested model, server address and port; on tool spans, operation name, tool name and type, and agent name; on in-process agent spans, operation name, agent name and requested model (when set); on retrieval spans, operation name only.

No attribute exists for tenant, request id or question id. Use the trace id to correlate a request. Put the tenant in your own namespace as a span attribute set on each request (for example `com.example.tenant.id`). Use a resource attribute only when one process serves one tenant, because a Resource is fixed when the TracerProvider is created and cannot change per request. Keep it out of `gen_ai.*`, span names and metric labels.

## Metrics

- `gen_ai.client.inference.duration`, `gen_ai.client.inference.time_to_first_chunk`, `gen_ai.client.inference.time_per_output_chunk`.
- `gen_ai.client.inference.usage.input_tokens`, `.output_tokens`, `.cache_read.input_tokens`, `.cache_write.input_tokens`, `.reasoning.output_tokens`.
- `gen_ai.client.inference.operation.input_tokens`, `.output_tokens` (when the instrumentation reports them).
- `gen_ai.retrieval.duration`, `gen_ai.execute_tool.duration`.

Migrating from v1.41.0 names: `gen_ai.usage.cache_creation.input_tokens` became `gen_ai.usage.cache_write.input_tokens`; the `gen_ai.client.token.usage` histogram (split by `gen_ai.token.type`) became the usage metrics above; `gen_ai.client.operation.duration` now stays only for operations with no dedicated duration metric and is not used for inference. Emit old and new names together while dashboards still read the old ones, then drop the old.
