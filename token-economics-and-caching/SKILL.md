# Token Economics and Caching

Use this skill whenever the user runs an AI system in production and needs to know what each answer costs, in any project and any domain. It covers cost per invocation, prompt caching, context window management, fallback routing, tracking, and a worked example with stated assumptions. The numbers in the worked example are illustrative, not measured. Copy the method, not the numbers.

## Measure cost per invocation before optimising anything

- Treat cost per invocation as the unit that matters, not the price of one model call.
- Define it as the sum of input tokens, output tokens, retrieval and tool calls, and retries, each priced at its own rate.
- Price complete calls: a call that moves to a free local model costs nothing at all — its input is free too, not just its output. Never remove one side of a call's cost and call the rest the saving.
- Compare cost per successfully completed task, not just totals: a cheaper total that completes fewer tasks is not a saving, and a higher total that completes more tasks at a lower cost each is not a failure. Divide the total cost of every invocation, including the failed ones, by the number of tasks that completed.
- Count a task as completed only when the log's completed field is boolean true. A missing completed field also counts as completed, as in older logs — but null, the string "false" or "true", or a number is not a completion status: the row cannot be verified, so it is skipped and no saving is judged until it is fixed, because counting such rows as completed would inflate the denominator and fake a saving. Whenever a cost-per-success figure is computed from logs with missing completion fields, label the assumption beside the number — "assumes missing completion = success" — so a reader knows the denominator is an assumption, not a measurement. The checker prints the two counts separately beside every cost-per-success figure, in both the text and JSON reports: measured completions (explicit boolean true) and assumed completions (field missing), so the denominator is never a single unexplained number.
- Verify both cost logs against their token counts and rates before you judge a saving: recompute every row's cost from its tokens and prices in the before log and in the after log, and refuse the verdict if any row's reported cost differs from its recomputation. Judge the saving on recomputed costs, never on the costs the logs report.
- A row that cannot be verified at all — missing fields, non-numeric values, negative tokens — is reported, and the saving is withheld until every row verifies: a comparison that skipped any row reports incomplete coverage and issues no savings verdict, because a saving judged on partial data is not a saving.
- A second log that reports a lower bill on the same usage and the same prices is a discrepancy to flag, not a saving — the bill cannot fall when nothing that determines it changed.
- Log the token counts for every invocation before you change anything, because you cannot cut a cost you have not measured.
- Build a small logging harness that records the task, the model, the tokens in, the tokens out, the cache hits, the cost and the latency for each invocation.
- Measure per task, not per system, because one task can cost ten times another.
- Rank tasks by total cost, not by unit cost, and work on the task that costs the most first.
- Report latency p50 and p95 beside cost, because a cheap answer that arrives too late is not a win.
- In the SovereignFin-3M example the measured latency is p50 4172 ms and p95 7388 ms, which shows how to report latency, not what your latency should be.

## Use prompt caching where it actually helps

- Understand what caching does: it stores the shared prefix of a prompt, such as the system prompt, the retrieved context or the few-shot examples, so a later call with the same prefix does not pay to process it again.
- Cache a prefix only when many calls share it, because a prefix used once saves nothing.
- Measure the cache hit rate, which is the share of calls that reused a cached prefix, and record it weekly.
- Do not cache when every prompt is unique, when the shared prefix is tiny, or when the retrieved context changes on every call.
- Put the stable content first in the prompt and the changing content last, so the shared prefix is as long as possible.
- Keep the cached prefix stable across a session, and do not rewrite the system prompt on every call.
- In a multi-tenant system, never key a shared prefix cache on the query or the chunk hash alone, because a cache hit across tenants hands one tenant's cached prefix to another: scope every cache key to the tenant, for example sha256(tenant_id + "::" + doc_id), or keep a separate cache per tenant.
- Re-measure the hit rate after every prompt change, because a small edit can break the shared prefix.
- Compare the cached cost against the uncached cost on the same task, and keep caching only when the saving is real.
- Price the cache write, not just the cache read: writing a prefix costs more than plain input, and the first call pays it before any saving exists.
- On Anthropic, a 5-minute cache write costs 1.25 times the base input price and a 1-hour write costs 2 times, while a cache read costs 0.1 times on most models, 0.05 times on Opus 5.5 and Sonnet 5.5, and 0.025 times on Fable 5.2, Mythos 5.2, Fable 5.1 and Mythos 5.1. Those multipliers are on Anthropic's pricing page, read 5 December 2026.
- On OpenAI, a 30-minute cache write costs 1.25 times the base input price and a 12-hour write costs 2.5 times, while a cached read costs 0.1 times on GPT-6 Astra and 0.05 times on GPT-6.1 Sol, GPT-6.2 Sol and GPT-6.2 Astra. Those rates are on OpenAI's pricing page, read 5 December 2026. Older OpenAI models list no separate write price, so check the page for your model instead of assuming one.
- Judge the break-even on the write plus the reads, not on the reads alone: Anthropic's pricing page states a 5-minute write pays for itself after one cache read and a 1-hour write after two, and the same arithmetic on OpenAI's published rates gives one read for the 30-minute write and two for the 12-hour write.
- Log the tokens you write to the cache beside the tokens you read from it, and price the writes at the write rate: the checker in scripts/cost-check.py reads a cache_write_tokens field on each row, prices it at cache_write_per_1k, prints the write cost on its own line, and fails a caching claim when the write surcharge exceeds the read saving. Run it as python3 scripts/cost-check.py --before before.json --after after.json --method cache from the repo root and read the COST-06 line in the output.
- Treat a prefix that is written once and read rarely as a loss, not a saving: measure reads per write, and drop caching for a prefix whose writes cost more than its reads save.

## Manage the context window with a hard budget

- Set a token budget per call before you build the prompt, and write the budget down.
- Load context on demand, and send only what the task needs.
- Filter tool outputs in code and send a count plus the top rows instead of the full output, following the mcp-code-mode skill.
- Truncate or compact conversation history with a summary when it grows past its share of the budget, and keep the summary short.
- Prefer fewer highly ranked retrieved snippets over many weak ones, following the rag-quality skill.
- Define what happens when a call exceeds its budget: refuse, truncate the lowest priority content, or escalate to a human, and log the event.
- Never let a call silently exceed its budget, because an unbounded prompt is an unbounded bill.
- Test the over-budget behaviour with a long input before you ship it.

## Route fallbacks by written rules

- Route the cheap model first and the expensive model only on failure or low confidence.
- Write the routing rule down in one place, so anyone can read why a call went to the expensive model.
- Log every routed call with the rule that fired and the reason.
- Route from a hosted model to a local model and back, for example from a NVIDIA NIM hosted model to a local Ollama model, when the hosted model is down, slow or too expensive for the task.
- Define what counts as a failure before you route on it: an error, a timeout, a low confidence score, or an answer that fails a check.
- Test the fallback path with the hosted model disabled, because a fallback you have never run is a claim, not a feature.
- Never route silently to a model with different privacy properties, and log every fallback that crosses the trust boundary.
- Review the routing log weekly, and ask whether the rule still sends calls to the right model.

## Worked example with stated assumptions

- This example is illustrative, with round numbers and stated assumptions. It is not a measured result from any project.
- Assume 1,000 invocations of one task, each needing 2,000 input tokens and 500 output tokens, at a price of 1 unit per 1,000 input tokens and 3 units per 1,000 output tokens.
- Before any change the cost is 1,000 times 2 units plus 1,000 times 1.5 units, which is 3,500 units for 1,000 invocations.
- Assume prompt caching covers half the input tokens on 80 percent of calls, so the cached input cost falls from 2,000 units to 1,200 units for the batch.
- Assume fallback routing moves 30 percent of calls from the expensive model to a local model that costs nothing per token. A moved call costs nothing at all — its input and its output are both free — so it removes 30 percent of the remaining input cost as well as 30 percent of the remaining output cost: the hosted share falls to 840 units of input and 1,050 units of output, 1,890 units in total.
- Assume filtering tool outputs in code cuts the input tokens by a quarter on every call, which removes a further share of the input cost.
- After all three changes the illustrative total is roughly 1,680 units for the same 1,000 invocations — 630 units of input plus 1,050 units of output — which is a little under half the starting cost. That is 1.68 units per successfully completed task, against 3.50 before. An earlier version of this skill said 1,950 units — 900 of input plus 1,050 of output — because it kept charging input for the calls moved to the free local model. Price complete calls.
- Treat that final number as arithmetic on invented assumptions, not as a result. Your own numbers will differ, and the point is the method: measure, cache the shared prefix, route the cheap model first, and filter before the model sees the data.
- Re-run this calculation with your own measured token counts before you promise anyone a saving.

## Track cost the way you track latency

- Keep a minimal per-invocation log: task, model, tokens in, tokens out, cache hits, cost and latency.
- Aggregate the log weekly by task and by model, and look at total cost first.
- Ask one question each week: which single change would cut cost the most, and what would prove it worked.
- Make the change, measure the same week again, and keep the change only when the saving is real.
- Follow the evals-and-testing skill when you measure, so a cheaper answer that is worse does not count as a win.
- Follow the agent-production skill for budgets and graceful handoff when a task exceeds its cost limit.
- Report cost per 1,000 invocations beside latency p50 and p95, because both numbers describe the same system, and report cost per successfully completed task beside it, because a total without the volume of work it bought is not a saving.

## Check before you ship

- Confirm the logging harness records tokens, cache hits, cost and latency for every invocation.
- Confirm the token budget per call is written down, with the over-budget behaviour defined and tested.
- Confirm the routing rule is written down, logged, and tested with the hosted model disabled.
- Confirm the cache hit rate is measured, and that caching is only kept where the saving is real.
- Confirm a shared prefix cache in a multi-tenant system keys on the tenant, so no tenant can hit another tenant's cached prefix.
- Confirm cache-write tokens are logged and priced at the write rate, and that no caching saving is claimed without the write cost beside it.
- Confirm the worked example in your own docs uses your own measured numbers, not the illustrative numbers in this skill.
- Confirm both cost logs verify against their token counts and rates before any saving is announced, and that the saving is judged on recomputed costs, not on the costs the logs report.
- Confirm no cost row was skipped as unverifiable before any saving is announced — a skipped row means the coverage is incomplete and the savings verdict is withheld.
- Confirm the cost of the most expensive task is known, and that someone owns it.
