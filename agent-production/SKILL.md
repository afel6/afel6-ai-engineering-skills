---
name: agent-production
description: "Use when hardening a tool-using AI agent for production: explicit state machine and step caps, least-privilege tools, approval gates, tracing a bad answer to one stage, token/cost/latency budgets, idempotent write retries and human handoff. Not for durable workflows (agent-workflow-orchestration), hooks (agent-harness-safety), framework choice (agent-frameworks) or spans (otel-genai-tracing)."
---

# Agent Production

Turn a demo agent loop into an agent you can run in production: it behaves the same way twice, spends predictably and takes no risky action unsupervised.

Read references/worked-example.md when you want one project's measured budgets and traces as a reference point.

## Replace the open loop with explicit state

- Draw the agent as a state machine before writing code, with named states, named transitions and a named exit for every path.
- Make the current state visible and inspectable at any moment, with a graph framework or plain code (agent-frameworks helps choose).
- Give each step one job, such as retrieve, call a tool, draft an answer or hand off.
- Keep the state small and explicit, such as the question, the retrieved passages, the tool results so far and the step count. Write it down in the repo.
- Cap the step count and the tool call count per request. Stop with a clear handoff message when a cap is hit.
- Never let the model decide on its own to keep looping, and never let it call a tool that is not in the tool list.
- Log the state at every transition so a bad run can be replayed step by step. Log ids and counts, not content.

## Scope every tool to the least it needs

- List every tool the agent may call. Write one sentence for each saying what it does and what it must never do.
- Give each tool the narrowest inputs it needs. Reject any input outside that shape before the tool runs.
- Make read tools read only. Keep write tools behind a separate permission.
- Give a tool no credentials the agent does not need. Keep secrets out of the model context.
- Test each tool alone with good, bad and empty inputs before the agent calls it.
- Remove a tool from the list when no step needs it.

## Gate risky actions with human approval

- Name the risky actions before building, such as refunds, deletions, messages to other people, payments and any change to stored data.
- Require a human approval step before every risky action, with no path around it.
- Show the approver the target, the inputs and the expected effect. Record the approval with the request.
- Default to refusing when the approval is missing, expired or unclear.
- Let the agent draft the action and hand it to a human. Never let it execute the draft itself: after approval, harness code runs the approved draft unchanged.
- Test the gate by trying to reach the action without approval. Confirm the attempt is refused and logged.
- Enforcement (deny hooks, approval binding, audit log) belongs to agent-harness-safety.

## Trace every bad answer to one stage

- Emit one span per stage (model call, tool call, retrieval, approval, handoff), so a bad answer can be traced to one stage. Model, tool and retrieval spans use the OpenTelemetry GenAI semantic conventions; those define no approval or handoff span, so name these two in your own namespace.
- otel-genai-tracing owns the attribute names and the span layout.
- Redact by default. Record ids, step states, tool targets and outcomes, never full question text, passage text, tool inputs or full answers. Redact secrets and personal data always. Allow content only with a recorded opt-in for one debug session.
- Check one trace: if any span holds full question or passage text outside an opted-in session, the redaction is broken.
- Classify every failure into one stage before fixing anything: retrieval miss, ranking error, tool error, generation error, approval bypass or missing source.
- Fix the stage that failed. Do not tune generation to cover a retrieval miss or a tool error.
- Keep a short list of the worst recent failures by trace id and failed stage. Take the question text from an authorised source (a golden-set case, or the user again), never from the trace.
- Re-run the golden test set after every fix. Confirm the failing stage improved and the others did not get worse.
- Track failure counts by stage over time. Work on the stage with the most failures first.
- For RAG failure diagnosis, follow the rag-quality skill.
- When a bad answer has no log trail, the missing logging is the first bug.

## Budget tokens, cost and time

- Set a token budget, a cost budget and a latency budget per request before shipping. Write them in the repo.
- Measure tokens, cost and latency on every request. Record the model version beside each measurement.
- Prefer fewer highly ranked passages over many weak ones.
- Cache repeated answers only where it is safe, such as identical questions over unchanged data. Never cache an answer that depends on the user or tenant.
- Stop a run that exceeds its budget. Return a clear partial answer or a handoff, not a silent truncation.
- Alert when cost per request or p95 latency crosses its threshold. Treat the alert as a task.
- Compare every prompt or model change on cost and latency as well as quality.

## Voice and streaming agents: measure responsiveness

The voice layer itself (endpointing, ASR chosen by measured WER, read-back of critical values, telephony, captions) is in voice-interfaces; this section covers responsiveness only.

- Measure time to first token: from the end of the user's utterance to the first audible output (voice), or to the first streamed token (text). Report p50 and p95 with the run id.
- For voice, that time is the end-to-end latency voice-interfaces budgets per stage and gates in CI: voice-interfaces wins on the budget and its limits; this section measures the same total and owns barge-in.
- Measure on the deployment target, under the users' network conditions, not on a developer machine.
- Where the user can interrupt, measure barge-in: detection latency (user starts speaking to agent stops), false barge-in rate (interruptions that were not the user, over all detected interruptions) and recovery time (agent stops to agent answers the interruption).
- Write the p50 and p95 limits down before you measure. No default fits every product.
- Test barge-in with real speech over the agent at different volumes and background noise, not scripted pauses. The agent must stop, hear the interruption and answer it instead of resuming the old sentence.

## Fail gracefully and hand off cleanly

- Write the handoff message before the happy path.
- Hand off to a human when the agent cannot answer, cannot find a source, hits a tool error twice or reaches its step cap.
- Say in the handoff what was tried, what was found and what is missing.
- Never invent an answer to avoid a handoff. Never hide a failure behind a confident tone.
- Retry a write tool only when it carries an idempotency key the target honours: on a timeout or transient error, retry once with the same key. Without such a key, do not retry: check whether the write happened, then continue or hand off.
- Test the key against the downstream system: send the same key twice, including while the first call is still in flight, and confirm one effect in the downstream record.
- Retry a read tool once after a short pause, then hand off.
- Test every failure path with a real failing input. Confirm the user sees a handoff, not a crash or a guess.

## Compare the naive loop with a production agent

- A naive loop has no named states, step cap, tool list or log, and ships when the demo looks good.
- A production agent has a state machine, a scoped tool list, an approval gate, a budget and a log for every request. It ships when the golden tests pass, the gates hold and the failure paths are tested.
- A naive loop treats a bad answer as a prompt problem. A production agent traces it to a stage.

## Check before you ship

- The state machine is drawn in the repo and every path has a named exit.
- Every tool is scoped, tested alone and listed with its limits.
- Every risky action has an approval gate, tested by trying to bypass it.
- The golden test set passes at the head commit.
- Token, cost and latency budgets are set and measured on the deployment target. For a voice or streaming agent, that includes time to first token and barge-in, against limits written down before the run.
- Tenant isolation tests pass where the agent serves more than one tenant. Redaction tests pass where personal data is involved.
- The handoff message is written and tested.
- The release notes state what the agent cannot do and what it will not do without approval.
- These checks are human checks: open the trace, read the state machine, run the golden tests.

## Pre-deploy evaluation loop

- Before promoting a prompt, model, or tool change to production, run a deterministic pre-deploy evaluation loop against a frozen task suite: compare pass rate, latency, and error budget against the incumbent, and block promotion on any regression or unapproved cost increase.
