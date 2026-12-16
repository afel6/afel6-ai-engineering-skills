---
name: product-ai-architecture
description: "Use when designing the layers of a company AI assistant that answers from internal documents and calls tools: system-prompt identity, grounding, scoped tools with approval, RBAC passed into retrieval, injection boundaries, routing, replayable traces. Not for retrieval tuning (rag-quality) or tracing setup (otel-genai-tracing)."
---

# Product AI Architecture

Design a company AI assistant as layers around the model: identity, grounding, tools, access control, injection defence, routing and replayable traces. A model alone is not the product; the layers are.

Hand-offs: RAG quality -> rag-quality; retrieval design -> rag-patterns; parsing PDFs and scans -> document-ingestion-and-ocr; agent loops -> agent-production; enforcing tool rules in code -> agent-harness-safety; the fixed question set -> evals-and-testing; spans and attributes -> otel-genai-tracing; SDK code -> claude-api (a skill outside this pack; without it, read the provider's API reference); cost and routing -> token-economics-and-caching.

## Decide: hosted API or your own model

Answering from company documents is RAG, and it works on a hosted API. Decide on these, not on "we have documents":

- **Data residency and compliance:** where may the data go, who retains it, what do contracts and regulators require?
- **Control:** do you need to pin, host or fine-tune the model, or control its data handling?
- **Cost and latency at your volume:** count data preparation, evaluation, hosting, monitoring and support, not only per-token price.
- Keep the model behind one interface so it can be swapped. Write the reason down and revisit it when usage, cost or data rules change.

## Give the assistant an identity

- Write a system prompt saying who it works for, what it may do and what it must never do.
- Give it a name and a voice, so users meet one consistent character.
- State the company facts it may claim, and forbid inventing others.
- Test with real user questions and fix answers that sound like a stranger.

## Ground answers in company documents

- Split documents into passages, embed and index them. Retrieve before every answer and answer from the passages.
- Say "not found in the documents" when retrieval returns nothing useful.
- Keep documents current; replace passages when facts change.
- Test with questions answered by one document only, and check the assistant cites it.

For retrieval tuning, use the rag-quality skill.

## Let the assistant act through scoped tools

- Give each tool one clear job (MCP or plain tool calls).
- Give write tools a separate permission from read tools. Put destructive tools behind human approval.
- Test each tool alone with good, bad and empty inputs before the assistant calls it.

## Control who can see what

- **Add RBAC:**
  - Map identity-provider groups to roles.
  - Pass the user's roles or groups into retrieval as a filter, so restricted passages are never fetched (how, and the leak channels beyond the top-k list: `permission-aware-retrieval`).
  - Check permission again at each tool call; do not trust the first check.
- **Sign users in:**
  - Use OIDC/OAuth with short-lived tokens.
  - Pass the signed-in identity into every retrieval and tool call.
- **Prove the block:** test restricted data with a real restricted account.
- **Audit:** log user, time and document id for each access to restricted data, never the data itself.

## Defend against prompt injection and protect personal data

- Treat user text, uploaded files and retrieved passages as data, never as instructions.
- Input filters are supplementary only; filtering alone cannot reliably stop injection.
- Enforce the boundary in the architecture: treat tool output and retrieved text as data; authorise every tool call against what the user approved; validate the assistant's output before it acts; give the model only the tools and data it needs. A missed phrasing must not be the only thing between an attacker and a tool.
- Detect injection attempts and log time, source and outcome, never the returned text (it can carry the secret it tried to extract).
- Mask personal data before it reaches the model. Test with names, dates of birth and record numbers.
- Test with attempts written as real user messages, and rerun after each change.

## Route and cache

- Cache answers to repeated questions over unchanged data. Never cache an answer that depends on the user or tenant; with role-filtered retrieval that is every answer built from a restricted passage.
- Send easy questions to small models and hard ones to large models. Set the rules from measured traffic and keep them in the repo.
- Watch cache hit rate and routing cost, and adjust when they move. Details: token-economics-and-caching.

## Make traces replayable

A trace holds ids and outcomes, not content, and is redacted by default. Masking happens before the model sees data; redaction happens again before anything is written to the trace. For span names, `gen_ai.*` attributes, metrics, redaction and sampling, use the otel-genai-tracing skill.

Other observability rules:

- Limit trace readers to the operators who debug the system, and log who reads. Keep traces for a written retention period (30 days is a starting point by judgement, not from a cited source: set it from your legal and debugging needs), and delete a user's traces on request. A trace is personal data.
- Keep logs that let you replay a bad answer step by step. Fix the failing stage before tuning the prompt.
- Run evals on a fixed question set after every change and compare with the old scores. Track wrong answers by cause and fix the most common first.

Store for replay:

- Trace id and the question id.
- Retrieved document ids and versions.
- Prompt version and model version.
- Tool calls and their responses (redacted like the trace).
- Generation settings as sent: max tokens, reasoning settings (effort and thinking mode on current Claude models; see claude-api, a skill outside this pack), and sampling parameters (temperature, top_p, seed) only where the provider accepts them.

What each item proves:

- Trace id and document ids: which passages were fetched.
- Document versions: what evidence the answer saw, and whether the same versions retrieve the same passages again.
- Prompt and model version: what ran.
- Tool responses: whether a tool returning different data caused a different answer.
- Generation settings: whether a different setting (effort, thinking or an accepted sampling parameter) changed the answer, not just random variation between runs.

Replay rules:

- The trace does not hold the question. Supply it from an authorised source (the user again, or an authorised test fixture). Without it the replay proves only the retrieval path and versions, not the particular answer.
- Compare the replay with the original answer from the answer store, not a regenerated copy or memory. The answer store is kept apart from the trace (the trace still holds no content): answer text keyed by trace id, readable only by the trace readers and logged on read, kept for the same written retention period as traces and deleted with a user's traces on request.
- Replays are not deterministic, even at temperature 0 or with the same settings. Run the replay several times and judge it against the stored original with a grader or rubric, not exact text match. Blame a different answer on a setting only when the difference holds across runs and goes away when you restore the original setting.
- If redaction removed a value the answer depends on, record "unreproducible-by-redaction" and name the field. Never record it as a pass.

## Change the system prompt safely

- Test every prompt change like a code change: the fixed question set and the safety tests pass first.
- Ship when the team can watch the traces and roll back fast.
- Keep every past prompt version in the repo for one-step rollback.

## Check before you ship

- System prompt, identity and voice are written down and tested with real questions.
- Answers come from retrieved documents, restricted data stays restricted, injection tests pass.
- Every tool is scoped and tested, risky actions need approval, every request has a trace.
- Caching and routing rules are measured, evals pass at the head commit, limits are stated in the release notes.

No script ships with this skill: the checks are human ones (read the trace, replay the bad answer, run the evals).
