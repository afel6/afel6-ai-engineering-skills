# Metrics, time and thresholds

The detail behind sections 1 to 3 of the skill. Field names match the spec format in `references/dashboard-check.md`.

## Start from the decision

Fill this in before you draw a panel, and keep it at the top of the dashboard's spec:

```text
decision:   whether to move agents onto the support queue this week
audience:   support team leads
cadence:    Monday planning meeting, and when paged
panels:     one line each: the question it answers, the metric, what a change would make you do
```

- Stephen Few's "Information Dashboard Design" describes a dashboard as a single screen of the most important information people need to do a job, read at a glance. A panel that needs scrolling, a click or a legend lookup to read is a candidate for another page.
- Grafana's dashboard best-practices guide asks the same thing in other words: a dashboard should tell a story or answer a question. A panel that answers no question on the list goes. So does a dashboard nobody has opened in a quarter (the same guide warns against dashboard sprawl).
- Analysis is a different job. Exploring data to find a cause needs filters, drill-downs and many charts; build that as an analysis page and keep the decision dashboard short.
- For a service, start from a known set and add only what the decision needs. The RED method (Tom Wilkie): rate, errors and duration of requests, for services. The USE method (Brendan Gregg): utilization, saturation and errors of every resource. The four golden signals of the Google SRE book, chapter 6 "Monitoring Distributed Systems": latency, traffic, errors and saturation. Grafana's guide pairs RED with services and USE with hardware resources.

## The metrics catalogue

- One entry per metric, written once, read by every panel and every report. A panel that recomputes a metric in its own query drifts from the catalogue within a few edits.
- Each entry holds: `definition` (the formula in words or SQL), `type` (simple, ratio, latency, count), `grain` (what one row is: a ticket, a request, a task), `unit` (ratio from 0 to 1, percent from 0 to 100, ms, s, count, a currency), `owner` (a team or person who answers questions about it), `filters` (what is left out, such as test accounts and spam; `[]` when nothing is), and for a ratio its `numerator` and `denominator`.
- Keep it in git and review changes like code. The dbt Semantic Layer does this with MetricFlow: metrics defined in YAML kept in git, semantic models with entities (join keys) and dimensions, and metric types simple, ratio, cumulative, derived and conversion. A single reviewed catalogue file works the same way for a small team.

An illustrative catalogue entry, in the spec's field names:

```yaml
ticket_resolution_rate:
  definition: tickets resolved in the window divided by tickets opened in the window
  type: ratio
  numerator: count of tickets with resolved_at in the window
  denominator: count of tickets with opened_at in the window
  unit: ratio
  grain: ticket
  owner: support-ops
  filters: [spam tickets excluded, internal test tenants excluded]
```

## Rates and shares

- Name the numerator and the denominator, each as a count with its own filters. In dbt a ratio metric names a numerator and a denominator metric, each can take its own filter, and the two are aggregated separately before they are divided.
- Divide sums, never average ratios. Illustrative: day one resolves 9 of 10 tickets (0.9), day two resolves 10 of 100 (0.1). The mean of the daily ratios is 0.5; the rate over both days is 19 of 110, about 0.17. Only the second describes the tickets.
- Show the denominator beside the rate. A rate of 1.0 over 2 tickets is not news; a rate of 0.9 over 20,000 is.
- Keep the scale consistent: a ratio from 0 to 1 is displayed as a percent, but the catalogue, the threshold and the tests use one scale.

## Percentiles, not means

- The Google SRE book's monitoring chapter warns that a healthy mean can hide a slow tail, and recommends recording request counts in latency buckets (a histogram) with roughly exponential bucket boundaries.
- Show p50 for the typical request and p95 or p99 for the tail. A max is a percentile too, but one slow request moves it.
- Never average percentiles across hosts, regions or time buckets. The Prometheus guide "Histograms and summaries" says quantiles from a summary cannot be aggregated and that averaging them gives statistically nonsensical values; aggregate the histograms and compute the percentile once (`histogram_quantile()`, for classic histograms only while the bucket boundaries stay the same).
- Show failed and successful requests apart; the SRE chapter notes that a slow error is worse than a fast one, and errors that fail fast pull a mixed percentile down.
- Show the request count beside a percentile. A p99 over a handful of requests is one request.

## Time windows and time zones

- Every panel states its `range` (the last 28 days) and its `bucket` (one day). A rate per bucket changes with the bucket size, so the bucket is part of the metric's meaning.
- The dashboard names one time zone: UTC, or the zone the business runs in. Store timestamps in UTC and convert at display. A browser-local zone gives a viewer in another country different day buckets and different totals per day.
- In a zone with daylight saving, a day bucket can be 23 or 25 hours long. Counts per day jump on those days; rates per hour do not.
- Compare like with like: the same weekday last week, the same length of window, the same filters.

## Incomplete periods

- The current day, week or month is partial. Drawn as a full bucket it looks like a drop every morning.
- Pick one rule per panel and write it in `incomplete_period`: `excluded` (the chart ends at the last complete bucket), `marked` (the partial bucket is drawn differently and labelled), or `rolling` (a rolling window such as the last 24 hours, which has no partial bucket).

## Freshness

- Show on the dashboard when the data was last loaded, computed from the data itself (the latest load timestamp), not the time the page rendered.
- Say when the data counts as stale, and make the stale state visible with text, not colour alone.
- Tie that age to the pipeline's freshness check. In dbt, `freshness` takes `warn_after` and `error_after`, each a `count` and a `period` (minute, hour or day), and `loaded_at_field` names the column with the latest load time; `dbt freshness` (dbt v2.0 and later) runs the checks. Before v2.0 run `dbt source freshness`, the legacy command, which checks sources only. The loads and their checks belong to `data-pipelines`.

## Thresholds

- A threshold line comes from a target or an SLO, and its `source` names it. A line copied from last month's average describes the past and moves with it.
- Keep the threshold on the metric's scale: 0.99 on a 0-to-1 metric, 99 on a 0-to-100 metric. A 99 drawn on a 0-to-1 metric can never be crossed.
- A threshold nobody acts on is decoration. Who is told, how fast, and what they do belongs to `incident-response`; SLOs and error budgets as design tools are in `system-design-fundamentals`.
