---
name: data-dashboards
description: "Use when designing or reviewing dashboards people act on: decision and audience first, a metrics catalogue, explicit rate parts, latency percentiles, time zones, partial periods, freshness, SLO thresholds, accessible charts, tenant filters, LLM cost and quality panels. Not for emitting metrics (otel-genai-tracing), cost-per-task math (token-economics-and-caching) or chart code (a dataviz skill)."
---

# Data Dashboards

A dashboard earns its place when someone changes a decision because of it. This skill is the design and the review of such a dashboard: what it is for, what each number means, how time and freshness are shown, which chart answers which question, who may see which rows, and how you prove the numbers are right. It ends with a checker that reads a dashboard spec. Detail lives in the references; this file holds the rules.

## 1. Start from the decision and the audience

- Write down before any panel: the decision the dashboard serves, who makes it, and how often they look. Stephen Few's "Information Dashboard Design" describes a dashboard as one screen of the information people need for a job, read at a glance.
- Give every panel one question that feeds that decision ("a dashboard should tell a story or answer a question", Grafana's dashboard best-practices guide). A panel that answers no question goes; so does a dashboard nobody opens.
- For service monitoring, start from a known set: RED (rate, errors, duration) for services, USE (utilization, saturation, errors) for resources, or the four golden signals of the Google SRE book (latency, traffic, errors, saturation).
- Template and examples: `${CLAUDE_SKILL_DIR}/references/metrics-and-time.md`.

## 2. Define every metric once, in a catalogue

- Each metric has a definition or formula, a type, a grain (what one row is), a unit, an owner and its filters. Panels refer to the catalogue by name and never redefine a metric in their own query.
- Keep the catalogue in git: a semantic layer such as the dbt Semantic Layer (MetricFlow) or one reviewed catalogue file.
- A rate or share names its numerator and denominator, with the filters of each side. Compute it as a ratio of sums, never as the mean of per-day or per-tenant ratios, and show the denominator count beside it.
- Latency and other durations are shown as percentiles (p50, p95, p99), built from histograms. Never average percentiles across hosts or windows (the Prometheus histograms guide), and show failed requests apart from successful ones.

## 3. Time, freshness and thresholds

- Every panel states its range and its bucket. The dashboard states one named time zone (UTC or the business's zone); a browser-local zone gives each viewer different day buckets.
- The current day or week is partial and looks like a drop: exclude it, mark it, or use a rolling window.
- Show on the dashboard when the data was last loaded, and when it counts as stale. Tie that age to the pipeline's freshness check (`data-pipelines`).
- A threshold line comes from a target or an SLO, with its source written beside it, never from last month's value. Keep it on the metric's scale: 0.99 on a 0-to-1 metric, not 99.

## 4. Choose the chart by the question

- Trend: line. Comparison and ranking: bar. Part-to-whole: a stacked bar, or a pie with few slices. Distribution: histogram or heatmap. One value against a target: a stat or a bullet.
- Avoid dual value axes (Few, "Dual-Scaled Axes in Graphs": where the lines cross means nothing), bar axes that do not start at zero (bar lengths stop being proportional), pies with many slices and anything 3D (Few, "Save the Pies for Dessert").
- Colour is never the only cue (WCAG 2.2, 1.4.1 Use of Color): add a label, a shape, a line style or a text status. Lines, bars and slices need a contrast of at least 3:1 against the background (1.4.11 Non-text Contrast); text needs at least 4.5:1 (1.4.3).
- Table, sources and greyscale test: `${CLAUDE_SKILL_DIR}/references/charts-access-performance.md`.

## 5. Performance, access and testing

- Pre-aggregate to the grain the panels read: rollup tables or materialized views refreshed on a schedule. Refresh the dashboard no faster than its data changes, cache query results, and read a slow query's plan with `database-design`.
- A dashboard shared across tenants enforces the tenant filter where the data is read: row-level security, a server-side query bound to the viewer, or a per-tenant view. A dashboard variable or URL parameter the viewer can change is a convenience, not access control. In PostgreSQL, row-level security does not cover a materialized view (some warehouses, such as Snowflake, can attach a row access policy to one: check yours), and a result cache serves whatever it holds: read rollups through the viewer-bound query, and key every cache on the viewer's tenant. Run the two-tenant test, against the rollups and a warm cache too, before you share it.
- Test the numbers: reconcile each headline figure against a source query written apart from the panel, over a closed past window; run data tests on the tables behind it; re-run both after every catalogue change.

## 6. Dashboards for LLM products

- Panels: cost per completed task, tokens per task (input, output, cache read, cache write), task latency p50/p95/p99 and time to first token, eval pass rate on a frozen set, refusal rate, error and timeout rate, fallback share. Each names its numerator and denominator and its grain (per call, per task or per conversation, never mixed).
- Mark model and prompt versions on the time axis, and show the date of the last eval run beside the pass rate.
- Hand-offs: the metric names and emitting them belong to `otel-genai-tracing`; the cost-per-task arithmetic to `token-economics-and-caching`; the pass-rate method to `evals-and-testing`, and `judge-calibration` before an LLM judge's verdicts count. Detail: `${CLAUDE_SKILL_DIR}/references/llm-dashboards.md`.

## 7. Executable standard: dashboard-check.py

```bash
python "${CLAUDE_SKILL_DIR}/scripts/dashboard-check.py" spec.json
python "${CLAUDE_SKILL_DIR}/scripts/dashboard-check.py" spec.json --json --strict
python "${CLAUDE_SKILL_DIR}/scripts/dashboard-check.py" spec.json --max-pie-slices 6
python "${CLAUDE_SKILL_DIR}/scripts/dashboard-check.py" --self-test
```

- Python 3.10+, standard library only. On Windows run `python` or `py -3`; `python3` is often missing there.
- The spec is one JSON file: the dashboard (audience, decision, time zone, freshness, tenant sharing, palette, panels) and the metrics catalogue. The format, each rule and the house defaults are in `${CLAUDE_SKILL_DIR}/references/dashboard-check.md`.
- Checks `DSH-01`–`DSH-14`: audience and decision; panel metrics in the catalogue; definition, unit, owner and grain; numerator and denominator; latency as percentiles; freshness shown; thresholds sourced and on scale; chart anti-patterns; colour-only meaning; contrast; tenant filter on shared dashboards; time zone, window and partial periods; chart fits the question (warning); refresh faster than the data (warning).
- Exit 0 no failing check; 1 a check failed (`--strict` also fails on warnings); 2 bad usage, an unreadable or malformed spec, or an internal error, as one line with no traceback.
- It reads the spec, not the live dashboard: it cannot tell whether the numbers are right, whether the tenant filter holds, or whether the audience acts on it. A passing run means only that the implemented checks passed.

## 8. When another skill wins

- Emitting spans, metrics and their names: `otel-genai-tracing`. Cost per task and cache savings: `token-economics-and-caching`. Reading load-test results: `load-testing`. Whether a change made the model better: `evals-and-testing`.
- Alerting, paging and what to do when a panel goes red: `incident-response`, with SLOs and error budgets in `system-design-fundamentals`. Loads, data tests and freshness checks: `data-pipelines`. Schema, row-level security and slow queries: `database-design`.
- Chart styling, palettes and plotting code in a given library: a general data-visualisation skill (such as `dataviz`) wins; use this skill for what the dashboard shows and whether it can be trusted.
- Building the dashboard itself (an HTML page, or a Grafana or BI dashboard): a dashboard-building skill or the platform's own documentation wins. This skill supplies the metric definitions and the spec, and `dashboard-check.py` reviews the result.
