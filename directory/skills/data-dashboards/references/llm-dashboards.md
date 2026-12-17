# Dashboards for LLM products

The detail behind section 6 of the skill. An LLM feature needs the same discipline as any other dashboard (a decision, a catalogue, percentiles, freshness), plus a few metrics of its own. Each row below is a catalogue entry: write its numerator and denominator, its grain and its owner before you draw it.

## The panel set

| panel | how it is computed | grain | who owns the method |
| --- | --- | --- | --- |
| cost per completed task | cost of every call made for the task, retries and failed attempts included / tasks completed | task | `token-economics-and-caching` computes and verifies it |
| tokens per task | input, output, cache-read and cache-write tokens, each summed per completed task and shown apart | task | `otel-genai-tracing` for the metric names that carry them |
| task latency | p50, p95 and p99 of end-to-end task duration, successes and failures apart | task | this skill; the SRE monitoring chapter for why |
| time to first token | p50 and p95 of the time to the first streamed output | call | `otel-genai-tracing` for the metric |
| eval pass rate | cases passed / cases in a frozen golden set, with the set's version, the case count and the run date | eval run | `evals-and-testing`; `judge-calibration` before a judge's verdicts count |
| refusal rate | responses classified as refusals / all responses in the window | response | this skill, with the detector's accuracy written beside it |
| error and timeout rate | failed calls / calls, with timeouts as their own series | call | this skill; `incident-response` for what happens when it rises |
| fallback share | calls answered by a fallback model / all calls | call | `token-economics-and-caching` for the routing rule |

## One grain per panel

- Per call, per task and per conversation give different numbers for the same traffic: a task that takes four calls counts once per task and four times per call. Pick the grain the decision needs, write it in the catalogue, and never mix two grains in one panel.
- Cost per completed task divides by completed tasks, not by attempts. Tasks that failed still cost money, so their cost stays in the numerator.
- Tokens per task shows the four token kinds apart. A cache hit changes what tokens cost, not how many there are, and one summed number hides that.

## Refusal rate

- Say how a refusal is detected: a rule on the response, a classifier, or a judge. Check that detector on a labelled sample and write its accuracy beside the panel; a rate from an unchecked detector measures the detector.
- When the labels allow it, show intended refusals (the policy said no) apart from unintended ones (the model refused a request it should have served). The two move for different reasons and call for different fixes.
- The denominator is every response in the window, including errors. Otherwise a spike in errors looks like a drop in refusals.

## Versions, freshness and tenants

- Mark every model change and prompt change on the time axis. A step at a deploy is a change you made; a slow drift is something else.
- An eval pass rate is as fresh as its last run. Show the run date and the model and prompt version it was run against, and label it stale when the deployed version has moved on.
- Per-tenant cost and usage come from your own invocation log, keyed by tenant. `otel-genai-tracing` keeps the tenant out of metric labels, so the metrics backend cannot split by tenant on its own.
- The latency rules of `references/metrics-and-time.md` apply unchanged: percentiles from histograms, never averaged, with the request count beside them.

## Hand-offs

- Emitting spans and metrics, and the GenAI metric names: `otel-genai-tracing`.
- Cost per task, cache break-even and proving a saving from logs: `token-economics-and-caching`.
- Whether a model or prompt change made answers better: `evals-and-testing`; an LLM judge's reliability: `judge-calibration`.
- Latency and error rates under a load test: `load-testing`.
- What to do when a panel goes red, and who is paged: `incident-response`.
- The loads, data tests and freshness checks behind the panels: `data-pipelines`; the tables, row-level security and slow queries: `database-design`.
