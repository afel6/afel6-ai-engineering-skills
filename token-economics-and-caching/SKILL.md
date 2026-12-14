---
name: token-economics-and-caching
description: "Use when estimating or cutting what an LLM feature costs to run: cost per completed task, prompt-cache write vs read break-even, per-call token budgets, cheap-model-first fallback routing, proving a saving from logs. Not for writing Claude caching code (claude-api) or cloud infrastructure bills."
---

# Token Economics and Caching

Work out what each completed task costs, cut it with caching, budgets and routing, and prove the saving from logs.

Scripts need Python 3.10+ (`python` on Windows; use `python3` if `python` is missing).

## Measure cost per task first

- The unit that matters is the cost of one invocation: input tokens, output tokens, retrieval and tool calls, and retries, each at its own rate.
- Price complete calls. A call moved to a local model still costs its hardware, energy and operations time: price it at an amortised GPU-hour or per-token rate (for example GPU cost per hour divided by tokens served per hour), input and output alike. Treat a local call as free only as a stated assumption, written beside the result. Never drop one side of a call and call the rest the saving.
- Compare cost per completed task: total cost of every invocation, failed ones included, divided by the tasks that completed. A cheaper total that completes fewer tasks is not a saving.
- Log tokens in and out, cache hits, cache-write tokens, cost and latency for every invocation, before you change anything.
- Rank tasks by total cost and work on the costliest first. Report latency p50 and p95 beside cost.
- Verify both logs before judging a saving: recompute each row's cost from its tokens and prices, and judge on the recomputed costs. A row that cannot be verified withholds the verdict. A lower bill on the same usage and prices is a discrepancy, not a saving.
- Run the checker with your real prices (its docstring and `--help` describe the completed-field rules and the checks). In `prices.json`, all prices are per 1,000 tokens: `input_per_1k` and `output_per_1k` are your model's vendor prices; `cached_input_per_1k` and `cache_write_per_1k` are the input price times the read and write multipliers in references/pricing.md. For a local model, add `local_input_per_1k` and `local_output_per_1k` at your amortised rate. These six are the only keys: any other key (a misspelt one included), a negative price or a value that is not a number stops the run with exit 2 and `bad prices`. Any price you leave out keeps a toy default (1 per 1k input, 3 per 1k output, 1.25 per 1k cache write, cached reads 0); the defaults exist only for the worked example, so never judge a real saving on them.

```
python "${CLAUDE_SKILL_DIR}/scripts/cost-check.py" --before before.json --after after.json --method cache --prices-file prices.json
```

- To audit one log, or every `.json` log in a folder, pass its path instead of `--before` and `--after`: `python "${CLAUDE_SKILL_DIR}/scripts/cost-check.py" costs.json --prices-file prices.json`.
- Log rows: `input_tokens` is the whole input, and `cached_input_tokens` and `cache_write_tokens` are parts of it, so a row where their sum is above `input_tokens` is refused. Anthropic's usage reports them apart (`input_tokens` is only the uncached part), so log `input_tokens + cache_read_input_tokens + cache_creation_input_tokens` as `input_tokens`, `cache_read_input_tokens` as `cached_input_tokens` and `cache_creation_input_tokens` as `cache_write_tokens`. OpenAI's `prompt_tokens` already includes `cached_tokens`.
- Options: `--method cache|routing|filtering` names the saving you claim, and the claim is refused if that method's inputs did not move. `--budget N` warns when one task's total passes N. `--cost-decimals N` says the log rounds each cost to N decimals; each row may then be half a unit of the last decimal off, in an audit and in a comparison, but the log total must still be within 0.5 percent. `--free-models a,b` adds model-name fragments priced at the local rate. `--strict` makes warnings fail the run. `--json` prints the report as JSON. `--verbose` prints the arithmetic for each row. `--self-test` recomputes the worked example below. `--prices '{...}'` gives prices inline instead of in a file.
- A model is priced at the local rate when a whole part of its name is `local`, `localhost`, `localai` or `ollama` (`ollama/llama3.3`, `llama3:local`), or when it matches `--free-models`. A hosted model whose name only contains those letters (`acme-localization-v2`) is priced as hosted. The report lists every model it priced at the local rate; read that list.
- Each finding line names its check: COST-01 a row's stated cost does not match its recomputation; COST-02 the worked-example self-test; COST-03 a task's total passes `--budget` (a warning); COST-04 the saving is not supported, or the verdict is withheld; COST-05 a row, or a whole log, cannot be verified; COST-06 the cache write surcharge is above the read saving.
- Exit code 0 means every row verified and no check failed. 1 means a check failed: a cost that does not match, a log with no rows, a row that could not be verified (the run reports incomplete coverage), a log that cannot be read (a row that writes the same key twice is refused, since a JSON reader keeps only the last), or a saving that is not supported. 2 means the input could not be used: no log at that path, bad prices, or `--before` without `--after`.
- Exit code 3 means the script itself crashed. Treat the result as not checked and report the error text.

## Use prompt caching where it helps

- Caching stores a shared prompt prefix (system prompt, retrieved context, few-shot examples) so later calls do not pay full price for it.
- Cache only a prefix that many calls share. Skip it when prompts are unique, the prefix is tiny, or the context changes on every call.
- Put stable content first and changing content last. Do not rewrite the system prompt on every call.
- Writes cost more than plain input and reads cost a fraction of it. Judge break-even on writes plus reads, not reads alone. A prefix written once and read rarely is a loss.
- Log cache-write tokens beside cache reads and price them at the write rate. Claim no caching saving without the write cost beside it.
- Measure the hit rate weekly and after every prompt change; a small edit can break the prefix.
- Provider prompt caches are keyed by the provider on the exact prefix and isolated by organization (and by workspace on some platforms), so a request hits only a prefix it sent in full. Check the vendor's cache-isolation docs, including what any key you set yourself (such as OpenAI's `prompt_cache_key`) does.
- In a multi-tenant system, scope every cache you key yourself (response, semantic, retrieval, embedding) to the tenant, for example `sha256(tenant_id + "::" + doc_id)`, or keep one such cache per tenant. A key on the query or chunk hash alone serves one tenant's cached answer or content to another.
- Read references/pricing.md when you need current vendor multipliers; check the vendor page, prices change.

## Hold a token budget per call

- Write down a budget before you build the prompt, and load context on demand.
- Filter tool outputs in code and send a count plus the top rows (see mcp-code-mode).
- Adopt `headroom` (context-compression proxy/library) as the "how to save" tool for shrinking repeated prompts and tool payloads before they hit the model, then verify the actual before/after bill with `${CLAUDE_SKILL_DIR}/scripts/cost-check.py` rather than trusting headline compression percentages. Do not rebuild a custom compressor when `headroom` already fits.
- Compact history with a short summary when it passes its share of the budget.
- Prefer a few well-ranked snippets over many weak ones (see rag-quality).
- Define what happens over budget: refuse, truncate the lowest-priority content, or escalate to a human. Log it, and test it with a long input. Never let a call exceed its budget silently.

## Route fallbacks by written rules

- Send the cheap model first and the expensive one only on failure or low confidence.
- Define failure first: an error, a timeout, a low confidence score, or an answer that fails a check.
- Keep the rule in one place and log each routed call with the rule that fired.
- A hosted-to-local fallback is fine when the hosted model is down, slow or too costly. Test it with the hosted model disabled.
- Never route silently to a model with different privacy properties; log every fallback that crosses the trust boundary.

## Worked example (illustrative, not a measured result)

Assumptions: 1,000 invocations, 2,000 input and 500 output tokens each; 1 unit per 1,000 input tokens, 3 per 1,000 output.

| Step | Input | Output | Total |
|---|---|---|---|
| Baseline | 2,000 | 1,500 | 3,500 |
| Cache the shared prefix | 1,330 | 1,500 | 2,830 |
| Route 30% to a local model (assumed free) | 931 | 1,050 | 1,981 |
| Filter tool outputs (input -25%) | 698.25 | 1,050 | 1,748 |

- Caching: each call starts with the same 1,000-token prefix, half its input. Short-lived cache, reads at 0.1x, writes at 1.25x. Assume 800 calls read it (800 x 0.1 = 80 units) and the 200 that miss write it (200 x 1.25 = 250 units); the other 1,000 tokens per call stay at full price (1,000 units). The write count is an assumption; in practice it depends on traffic and cache lifetime.
- Routing: assumes the local model is free. A moved call's input and output both cost 0 here; with a real amortised local rate, add that cost back before you claim the saving.
- Result: about 1,748 units, 1.75 per completed task against 3.50 before, about half.
- This is arithmetic on invented assumptions. Re-run it with your own counts before you promise a saving.

## Track cost like latency

- Aggregate the per-invocation log weekly by task and model; look at total cost first.
- Each week ask which one change would cut cost most and what would prove it. Make it, measure again, keep it only if the saving is real.
- Measure quality too (see evals-and-testing) so a cheaper but worse answer is not a win. Follow agent-production for budgets and handoff when a task exceeds its cost limit.
- Report cost per 1,000 invocations and per completed task beside latency p50 and p95.

## Check before you ship

- The log records tokens, cache hits, cache-write tokens, cost and latency per invocation.
- The per-call budget and its over-budget behaviour are written down and tested.
- The routing rule is written down, logged, and tested with the hosted model disabled.
- The hit rate is measured; caching stays only where the saving is real; write cost sits beside every caching claim.
- In a multi-tenant system, every cache you key yourself (response, semantic, retrieval, embedding) keys on the tenant, and provider prompt-cache isolation has been checked against the vendor's docs.
- Both cost logs verify, no row was skipped, and the saving is judged on recomputed costs.
- Your docs use your own measured numbers, not the example's.
- The costliest task is known and someone owns it.
