# OTel GenAI Tracing

Use this skill whenever the user instruments a GenAI system — a model call, a retrieval step, a tool call, or an agent run — with OpenTelemetry, in any project and any domain. It emits the standard spans the OpenTelemetry GenAI semantic conventions define, with content off by default and redaction enforced at export, so any backend can read the traces and no trace can leak what the model saw. The product-ai-architecture skill maps its own trace fields to these same attributes, and the agent-production skill emits the same spans for agents; this skill is the shared instrumentation both of them point to, so the two never drift into different attribute names.

The source for every span name and attribute below is the OpenTelemetry GenAI semantic conventions in the open-telemetry/semantic-conventions-genai repository, Development status, at release v0.1.0 of 21 November 2026, re-checked 5 December 2026. Those conventions can still rename attributes, so pin the release you built against in your repo, and re-check the names before you upgrade your instrumentation. Nothing in this skill invents an attribute name: if the conventions do not define it, this skill does not emit it.

## Emit one span per operation, named the way the conventions name it

- Emit a client inference span for every model call, named with the operation name followed by the model you asked for, such as chat followed by the model name. That span is gen_ai.client.inference, its kind is CLIENT, and its operation name goes in gen_ai.operation.name.
- Emit a retrieval span for every retrieval step, named retrieval. That span is gen_ai.retrieval, its kind is INTERNAL, and its operation name is retrieval.
- Emit a tool span for every tool execution, named execute_tool followed by the tool name. That span is gen_ai.execute_tool, its kind is INTERNAL, and its operation name is execute_tool.
- Emit an agent span for every agent or workflow invocation, named invoke_agent followed by the agent name when a model drives the control flow through tool calls, and invoke_workflow followed by the workflow name when your application defines the control flow. A framework entrypoint that is neither an agent nor a workflow uses invoke followed by the framework's own entrypoint name, such as invoke_runner. These spans are defined in the agent spans document of the same repository.
- Put the agent name in gen_ai.agent.name only when you have a real low-cardinality name for the agent, such as the name you gave it in configuration. Never use a framework default, a class name, or a type name there, and when no meaningful name exists, leave the attribute off entirely: the conventions forbid capturing a meaningless name by default.
- Nest the spans so the trace reads as one run: the agent span is the parent, the retrieval and model spans are its children, and each tool span is a child of the model span that called the tool.
- Record the provider on every span in gen_ai.provider.name, using the provider value the conventions list, such as openai, anthropic, aws.bedrock, azure.ai.openai, gcp.vertex_ai, or ollama. Never emit the old gen_ai.system name: the current conventions replaced it with gen_ai.provider.name, and the current attribute table has no gen_ai.system in it.
- Record the model you asked for in gen_ai.request.model and the model the provider actually served in gen_ai.response.model, since the two differ when you ask for an alias and get pinned to a dated variant.
- Record the prompt version in gen_ai.prompt.version together with the prompt name in gen_ai.prompt.name.
- Record the generation settings on the model span: temperature in gen_ai.request.temperature, max tokens in gen_ai.request.max_tokens, seed in gen_ai.request.seed, top_p in gen_ai.request.top_p, and top_k in gen_ai.request.top_k.
- Record the outcome in gen_ai.response.finish_reasons, the provider response id in gen_ai.response.id, and any failure in error.type, using the provider error code or the exception name, and the value _OTHER only when no defined value applies.
- Record token counts in gen_ai.usage.input_tokens and gen_ai.usage.output_tokens, with the cached split in gen_ai.usage.cache_read.input_tokens and gen_ai.usage.cache_write.input_tokens, and reasoning tokens in gen_ai.usage.reasoning.output_tokens when the provider reports them.
- Record the retrieved documents in gen_ai.retrieval.documents on the retrieval span, where each document carries its id and its relevance score, and record the retrieval limit in gen_ai.retrieval.top_k.
- Record each tool call with the tool name in gen_ai.tool.name, the provider tool call id in gen_ai.tool.call.id, the tool type in gen_ai.tool.type, and the outcome in error.type when the call fails.
- Group a run by its conversation with gen_ai.conversation.id, which the conventions define for the conversation or thread the messages belong to, and propagate it to the nested spans so a query can select the related spans without walking the tree.
- Set the attributes the conventions say matter for sampling decisions at span creation time, not at span end: the operation name, the provider name, the requested model, the agent name, and the server address and port. A sampler that only sees them at export time cannot use them.

## Keep content out by default, and enforce it at export

- Leave every content attribute off unless an authorised reviewer needs it for one specific replay: the question and the answer live in gen_ai.input.messages and gen_ai.output.messages, the system instructions live in gen_ai.system_instructions, the tool arguments and results live in gen_ai.tool.call.arguments and gen_ai.tool.call.result, the retrieved documents live in gen_ai.retrieval.documents, and the retrieval query text lives in gen_ai.retrieval.query.text. Every one of those is opt-in in the conventions, and content capture stays off unless the configuration enables it.
- Treat the reference attributes the same way: gen_ai.input.messages_ref, gen_ai.output.messages_ref, and gen_ai.system_instructions_ref hold only a URI to external storage, not content, so emit one only when that external store is access-controlled and its retention is written down.
- Never rely on the instrumentation default to keep content out: write a redaction processor of your own that runs on span end, before export, and deletes every opt-in content attribute by name, including the input messages, the output messages, the system instructions, the tool call arguments, the tool call results, the retrieval documents, and the retrieval query text. This processor is the skill's own rule, not something the conventions define: the conventions define which attributes carry content, and this skill says you must strip them yourself.
- Give the processor an allow-list, not a block-list, for the attributes that may leave the process: operation name, provider name, requested and served model, prompt name and version, generation settings, finish reasons, response id, token counts, tool name, tool call id, tool type, conversation id, agent name, agent id, retrieval limit, and error type. An attribute that is not on the list does not export, so a new content attribute in a future conventions version is dropped by default instead of leaking.
- Scrub values, not just names: before export, replace anything shaped like a secret, a token, or a record number in every remaining attribute value with the word redacted, and drop any attribute whose value you cannot classify. A trace that holds ids and outcomes has no place for a value shaped like a credential.
- Keep the tenant out of the gen_ai namespace entirely: the conventions define no tenant attribute, so record the tenant as a resource attribute outside gen_ai, never as a gen_ai attribute, and never let the tenant id appear in a span name.
- Test the processor the way you test a security control: build one test span that carries a fake secret in an input message attribute, a fake token in a tool result, and a personal name in a retrieval document, run it through the processor, and read the exported span JSON in your backend. The test passes only when none of the three values appears anywhere in the exported JSON. Keep that test in the suite and run it on every instrumentation change.

## Sample deliberately, with the rates written down first

- Write the sampling rates down before you turn tracing on, and treat them as pre-registered thresholds: keep 100 percent of spans that end in error, and 10 percent of successful spans, as a starting point you adjust from measured volume, not as a vendor recommendation.
- Sample at the head, on the attributes that exist at span creation time, so the decision is the same for a whole trace: sampling a child span without its parent leaves an orphan that proves nothing.
- Keep every error span even when the successful rate drops to zero under load: a system that drops its failures first is blind exactly when it needs its eyes open.
- Record the sampling decision on the trace so a missing span is explainable: a gap caused by sampling looks identical to a gap caused by a lost span unless the decision is recorded beside it.
- Measure the exported span volume weekly against the rate you wrote down, and adjust the rate when the volume moves, instead of letting the bill or the backend decide for you.

## Record the standard metrics beside the spans

- Record the inference duration in gen_ai.client.inference.duration, the time to the first streamed chunk in gen_ai.client.inference.time_to_first_chunk, and the time per output chunk in gen_ai.client.inference.time_per_output_chunk.
- Record token usage in gen_ai.client.inference.usage.input_tokens and gen_ai.client.inference.usage.output_tokens, with the cached split in gen_ai.client.inference.usage.cache_read.input_tokens and gen_ai.client.inference.usage.cache_write.input_tokens, and reasoning tokens in gen_ai.client.inference.usage.reasoning.output_tokens.
- Emit the current names above, and know their v1.41.0 predecessors while you migrate: the cache-write split was gen_ai.usage.cache_creation.input_tokens, token usage was the single gen_ai.client.token.usage histogram split by gen_ai.token.type, and inference calls were timed with gen_ai.client.operation.duration, which now stays only for operations with no dedicated duration metric and must not be used for inference. Emit both the current name and the old name as aliases during migration, then drop the old name once every dashboard and alert reads the current one.
- Record the operation token counts in gen_ai.client.inference.operation.input_tokens and gen_ai.client.inference.operation.output_tokens when your instrumentation reports them.
- Record the retrieval duration in gen_ai.retrieval.duration and the tool duration in gen_ai.execute_tool.duration.
- Tag metrics only with operation name, model, and provider, so the cardinality stays low: never tag a metric with a conversation id, a question id, a tenant, or any other high-cardinality value.

## Check before you ship

- Confirm every span name follows the pattern in this skill, and that no span carries an attribute the conventions do not define.
- Confirm the redaction processor test passes: export one test span carrying a fake secret, a fake token, and a personal name, and read the exported span JSON in your backend to confirm none of the three values appears in it.
- Confirm no exported span carries a content attribute, by reading a full exported trace in your backend and checking each attribute against the allow-list above.
- Confirm error spans are sampled at 100 percent and the sampling rates are written down beside the exporter configuration.
- Confirm the dashboards query only attribute names the conventions define, and that the repository state you built against is pinned in your repo.
- Confirm the tenant appears only as a resource attribute, never as a gen_ai attribute and never in a span name.

- This skill ships with no script. There is no genuine automated check for a tracing setup: a script cannot read your backend's exported spans, judge whether a span name matches the conventions, or decide whether a redacted value is really gone, and a script that pretended to do those things would be dishonest. The checks in this skill are human checks: export a trace, read the span JSON, run the redaction test.

## Available connectors

- Use `muse.connector_search` to find other connectors and `muse.skill_search` to find related skills.

- If nothing here fits, look on the web for a maintained API or MCP server and set it up with your agent's custom-connector skill, or build a custom connector.
