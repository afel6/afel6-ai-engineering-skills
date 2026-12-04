# Agent Production

Use this skill whenever the user builds, changes, reviews or ships an AI agent that takes actions with tools, in any project and any domain. It turns a demo agent into a production agent that behaves the same way twice, spends predictably, and never takes a risky action unsupervised. It covers tool scoping, explicit state, approval gates, failure tracing, budgets and the final check before shipping.

The worked example running through this skill is the user's own SovereignFin-3M system. A LangGraph supervisor routes each question to one of three engines, a RAG engine over SEC 10-K filings in Qdrant, a knowledge graph engine and an anomaly engine, and returns a cited answer with a chart when it fits. The supervisor is a state machine with named steps and named tools, not an open loop. The AegisMed-4M example adds the safety side. It serves two clinics with tenant filtered retrieval, a guarded read only SQL runner and PII redaction, and 25 attack tests named ATK-01 to ATK-25 probe tenant isolation. Those systems are the example, not a target every project must match. Copy the method, not the shape.

## Replace the open loop with explicit state

- Draw the agent as a state machine before writing code, with named states, named transitions and a named exit for every path.
- Use a graph framework such as LangGraph for the state machine, so the current state is visible and inspectable at any moment.
- Give each step one job, such as retrieve, call a tool, draft an answer or hand off, and let no step do two jobs.
- Keep the state small and explicit, such as the question, the retrieved passages, the tool results so far and the step count, and write it down in the repo.
- Cap the step count and the tool call count per request, and stop with a clear handoff message when the cap is hit.
- Never let the model decide on its own to keep looping, and never let it invent a new tool call that is not in the tool list.
- Log the state at every transition, so a bad run can be replayed step by step. Log state ids and counts, not full content — a trace records that a passage was retrieved, not the passage text. Follow the redaction rules in the trace section below.
- A naive loop of a language model with tools burns tokens and ships chaos, because nothing records what happened or why. A state machine costs a little design up front and pays it back on the first bad answer.

## Scope every tool to the least it needs

- List every tool the agent may call, and write one sentence for each tool saying what it does and what it must never do.
- Give each tool the narrowest inputs it needs, and reject any input outside that shape before the tool runs.
- Make read tools read only, and keep write tools behind a separate permission from read tools.
- Give a tool no credentials the agent does not need, and keep secrets out of the model context entirely.
- Test each tool on its own with good inputs, bad inputs and empty inputs, before the agent ever calls it.
- In the SovereignFin-3M example the supervisor calls three engines and nothing else, and each engine has a fixed contract for what it returns.
- In the AegisMed-4M example the SQL runner accepts one plain select over four clinical tables with a 100 row limit and a 5 second timeout, and refuses every other statement.
- Remove a tool from the list when no step needs it, because a tool the agent never needs is a tool it can misuse.

## Gate risky actions with human approval

- Name the risky actions before building, such as refunds, deletions, messages sent to other people, payments and any change to stored data.
- Require a human approval step before every risky action, with no path around it.
- Show the approver exactly what will happen, including the inputs, the target and the expected effect, and record the approval with the request.
- Default to refusing a risky action when the approval is missing, expired or unclear.
- Let the agent draft the risky action and hand it to a human, and never let it execute the draft on its own.
- In the worked roadmap from the user's own learning material, the support assistant looks up an order freely but needs human approval before it issues a refund.
- Test the gate by trying to reach the risky action without approval, and confirm the attempt is refused and logged.
- Record every approved and refused action, so an audit can show who approved what and when.

## Trace every bad answer to one stage

- Trace every request, but redact by default. Record the question id, the state at each step, every tool call with its target and outcome, the passage ids, the citation ids and the final answer's outcome — never the full question, the passage text, the tool inputs or the full answer. Redact secrets, tokens and personal data always, and redact full question and passage text unless the operator opts in for a single debug session, with the opt-in recorded. A trace for Tenant A's invoice question shows the citation id INV-1042 and the outcome, never the sentence "Payment terms: net 30." and never Tenant B's INV-2077.
- Name the trace fields with OpenTelemetry GenAI semantic conventions, so a span from this agent means the same thing in any backend that reads gen_ai attributes (OpenTelemetry GenAI semantic conventions, semantic-conventions-genai v0.1.0, read 5 December 2026). Map the fields above to attributes this way, and keep the redaction rule above on top of the mapping — a gen_ai attribute that can hold content stays empty unless the operator opted in for a single debug session.
- Give every span gen_ai.operation.name and gen_ai.provider.name, which the conventions require on every GenAI span. Use the operation values the conventions define: chat for a model call, execute_tool for one tool invocation, retrieval for a RAG fetch, invoke_agent for calling an agent, invoke_workflow for a workflow, create_agent for creating a hosted agent, generate_content for a multimodal call, text_completion for a legacy completion, embeddings for an embeddings call.
- Record the model call as gen_ai.request.model for the model asked for, gen_ai.response.model for the model that answered, gen_ai.response.id for the completion id, and gen_ai.response.finish_reasons for why the model stopped, with tool_calls as the reason when the turn ends in tool calls. Record the request settings the call actually used as gen_ai.request.temperature, gen_ai.request.top_p, gen_ai.request.max_tokens, gen_ai.request.seed, gen_ai.request.stop_sequences, and gen_ai.request.choice.count.
- Record usage as gen_ai.usage.input_tokens and gen_ai.usage.output_tokens, with the splits gen_ai.usage.cache_read.input_tokens, gen_ai.usage.cache_write.input_tokens, and gen_ai.usage.reasoning.output_tokens when the provider reports them. Note the names exactly: the cache-write split is cache_write in the current conventions, and it was cache_creation in the released v1.41.0 conventions, so emit cache_write and also emit cache_creation as an alias while your dashboards still read the old name. The input total includes cached tokens.
- Record the session as gen_ai.conversation.id and the agent as gen_ai.agent.name, and record the workflow under gen_ai.agent.name too, because v0.1.0 replaced gen_ai.workflow.name with gen_ai.agent.name. Record gen_ai.agent.id and gen_ai.agent.version only on the client invoke_agent span, never on the internal agent span, because v0.1.0 removed both from the internal span. The question id itself has no gen_ai attribute — keep it as the trace id or the span id, which are OpenTelemetry's own, not gen_ai fields.
- Record a tool call as an execute_tool span carrying gen_ai.tool.name and gen_ai.tool.call.id, plus the outcome. Do not record gen_ai.tool.call.arguments or gen_ai.tool.call.result by default: the conventions warn both attributes may contain sensitive information, and this skill never logs tool inputs.
- Record retrieval as a retrieval span carrying gen_ai.data_source.id and gen_ai.retrieval.documents, with each document as an id and a score only — never the passage text. Do not record gen_ai.retrieval.query.text by default: the conventions warn it may contain sensitive information.
- Do not record gen_ai.input.messages, gen_ai.output.messages, or gen_ai.system_instructions by default: the conventions warn all three are likely to contain sensitive information including user and personal data. They are the opt-in debug content, nothing else.
- Record evaluation as gen_ai.evaluation.name, gen_ai.evaluation.score.value, and gen_ai.evaluation.score.label when a golden test scores an answer, and record failures with error.type on the span.
- Measure cost and latency with the current GenAI client metrics: gen_ai.client.inference.duration in seconds, and the gen_ai.client.inference.usage.input_tokens and gen_ai.client.inference.usage.output_tokens counters, with the cached splits gen_ai.client.inference.usage.cache_read.input_tokens and gen_ai.client.inference.usage.cache_write.input_tokens. Those are the names in semantic-conventions-genai v0.1.0, released 21 November 2026. The released v1.41.0 names were gen_ai.client.token.usage split by gen_ai.token.type input or output, and gen_ai.client.operation.duration, and both are superseded for inference calls: the token histogram is replaced by the per-type usage counters and the gen_ai.client.inference.operation.input_tokens and gen_ai.client.inference.operation.output_tokens histograms, and the duration metric for inference is now gen_ai.client.inference.duration, while gen_ai.client.operation.duration stays only for operations with no dedicated duration metric and must not be used for inference. Emit the old names as aliases alongside the current names while your dashboards still read them, then drop the aliases. There is no cost metric and no cost attribute in the conventions — derive cost from token counts and your own rates, and say so.
- Treat every gen_ai name as Development status, not stable. The conventions moved out of the main semantic-conventions repository into the open-telemetry semantic-conventions-genai repository, and names have already moved between releases: follow semantic-conventions-genai v0.1.0, released 21 November 2026 and re-checked 5 December 2026, and record that version beside your instrumentation. The v1.41.0 names above changed in v0.1.0 as the release notes list them: the cache-write attribute was renamed, the token usage histogram was replaced by per-type counters and histograms, and inference calls moved off the generic operation duration metric onto their own duration metric, so the generic metric is not a rename of the inference metric. The old attribute names gen_ai.system, gen_ai.usage.prompt_tokens, and gen_ai.usage.completion_tokens are deprecated — use gen_ai.provider.name, gen_ai.usage.input_tokens, and gen_ai.usage.output_tokens instead. Re-check the registry before building a dashboard on any gen_ai name.
- For the full span layout, sampling, and PII redaction processors behind the mapping above, follow otel-genai-tracing — it carries the span names, the attribute registry, and the redaction processors this skill's trace section summarises.
- Worked check: open one trace for a request that called a tool and retrieved passages, and confirm the spans carry gen_ai.operation.name, gen_ai.provider.name, and gen_ai.request.model, the tool span carries gen_ai.tool.name and gen_ai.tool.call.id with no arguments, the retrieval span carries gen_ai.retrieval.documents as ids and scores only, and no span carries gen_ai.input.messages or gen_ai.output.messages. If any span holds full question or passage text outside an opted-in debug session, the redaction is broken.
- Classify every failure into one stage before fixing anything, such as retrieval miss, ranking error, tool error, generation error, approval bypass or missing source.
- Fix the stage that failed, and do not tune generation to cover a retrieval miss or a tool error.
- Keep a short list of the worst recent failures with their queries, so the next review starts from real evidence.
- Re-run the golden test set after every fix, and confirm the fix helped the failing stage without hurting the others.
- Track failure counts by stage over time, and work on the stage with the most failures first.
- For RAG specific failure diagnosis and metrics, follow the rag-quality skill, and keep this skill for the agent behaviour around the retrieval.
- When a bad answer has no log trail, treat the missing logging as the first bug, and fix it before touching the model or the tools.

## Budget tokens, cost and time

- Set a token budget, a cost budget and a latency budget per request before shipping, and write them in the repo.
- Measure tokens, cost and latency on every request, and record the model version beside each measurement.
- Prefer fewer highly ranked passages over many weak ones, because context is the most expensive input the agent buys.
- Cache repeated answers at the level that is safe to cache, such as identical questions over unchanged data, and never cache an answer that depends on the user or the tenant.
- Stop a run that exceeds its budget, and return a clear partial answer or a handoff instead of a silent truncation.
- In the SovereignFin-3M example latency is p50 4172 ms and p95 7388 ms, and those numbers are measured and published rather than assumed.
- Alert when cost per request or latency p95 crosses its threshold, and treat the alert as a task, not as noise.
- Compare every prompt or model change on cost and latency as well as on quality, because a better answer that costs ten times more is a different product.

## Fail gracefully and hand off cleanly

- Write the handoff message before the happy path, so a failure still gives the user something useful.
- Hand off to a human when the agent cannot answer, cannot find a source, hits a tool error twice or reaches its step cap.
- Include in the handoff what was tried, what was found and what is still missing, so the human does not start from zero.
- Never invent an answer to avoid a handoff, and never hide a failure behind a confident tone.
- Return a clear error to the caller when a tool fails, and do not retry a write tool that may already have run. A write that timed out may already have happened, so reconcile before you retry: read the target first, and if the write is already there, do not repeat it. Retry once with the same idempotency key, so the second attempt is a no-op if the first one landed. If the target state is still uncertain after the read-back, hand off to a human with the idempotency key and the evidence, and never guess. The operator reconciles the same way: check the record, check the key, then decide — the retry is the last resort, not the first.
- Test the idempotency contract with the downstream service, not just with your own code: send the same idempotency key twice and verify in the downstream system that only one effect happened — one charge in the payment provider's records, one row in the database, one file written — and that the second call returned the first call's result instead of creating a second effect. Check the downstream record, not your own log, because your log only proves you sent the key, not that the service honoured it.

- Test the overlapping retry too, because a retry after the first call completes is the easy case: send the retry while the first request is still in flight, before it has returned, and confirm the downstream service still produces exactly one effect. The second call must return the first call's result, or wait for it — never a second charge, a second row, or a second write. Test this: hold the first request open, send the same idempotency key a second time, let the first complete, and check the downstream provider's records for exactly one effect.
- Reconcile a provider that answers "already in progress" instead of the first call's result: treat the first call as the owner of the effect, wait for it or poll its outcome, and then verify exactly one effect in the provider's records. Never issue a third call to find out what happened, and never assume the effect happened because the provider said it was in progress — an effect that is still in progress is not yet an effect, and only the provider's record proves it landed once.
- Retry a read tool once with a short pause, then hand off, because a second identical failure is evidence, not bad luck.
- Test every failure path with a real failing input, and confirm the user sees a handoff instead of a crash or a guess.

## Compare the naive loop with a production agent

- A naive loop has no named states, no step cap, no tool list and no log, and it tests a few questions and assumes it works when the answers sound right.
- A production agent has a state machine, a scoped tool list, an approval gate, a budget and a log for every request.
- A naive loop treats a bad answer as a prompt problem, and a production agent traces the bad answer to its stage and fixes that stage.
- A naive loop ships when the demo looks good, and a production agent ships when the golden tests pass, the gates hold and the failure paths are tested.
- The three levels from the user's own learning material describe the same ladder. Level 1 builds a demo with a prompt and an API call and tests by feel. Level 2 builds a system with RAG and real tools and repeatable test cases. Level 3 traces failures, adds permissions and approval steps, and monitors accuracy, cost and response time in production.
- Aim every agent at Level 3, and say plainly which level it is at today.

## Check before you ship

- Confirm the state machine is drawn in the repo and every path has a named exit.
- Confirm every tool is scoped, tested on its own and listed with its limits.
- Confirm every risky action has an approval gate with no path around it, and the gate was tested by trying to bypass it.
- Confirm the golden test set passes at the head commit, with retrieval, answer and handoff rates recorded.
- Confirm token, cost and latency budgets are set and measured on the deployment target, not on a developer machine.
- Confirm tenant isolation tests pass where the agent serves more than one tenant, and redaction tests pass where personal data is involved.
- Confirm the handoff message is written and tested, and every failure path returns a handoff instead of a guess.
- Confirm the limits are stated in the release notes, including what the agent cannot do and what it will not do without approval.
- This skill ships with no script. There is no genuine automated check for a production agent's behaviour: a script cannot draw the state machine, scope the tools, or judge a handoff, and a script that pretended to do those things would be dishonest. The checks in this skill are human checks: open the trace, read the state machine, run the golden tests.

## Available connectors

- Use `muse.connector_search` to find other connectors and `muse.skill_search` to find related skills.
- If nothing here fits, look on the web for a maintained API or MCP server and set it up with your agent's custom-connector skill, or build a custom connector.
