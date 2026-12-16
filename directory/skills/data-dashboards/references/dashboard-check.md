# Manual dashboard review

Review the dashboard spec, metrics catalogue and live dashboard against the criteria below. Keep the spec beside the dashboard implementation and verify the actual numbers and access controls independently; a valid spec cannot prove the live dashboard is correct.

## The spec format

One JSON object with two keys, `dashboard` and `metrics`. A leading byte-order mark is accepted. A key written twice in one object, `NaN`, `Infinity` and a number too large for a float are refused as malformed (exit 2).

```json
{
  "dashboard": {
    "title": "Support queue health",
    "audience": "support team leads",
    "decision": "whether to move agents onto the queue this week",
    "timezone": "UTC",
    "shared_across_tenants": true,
    "tenant_filter": {"column": "tenant_id", "enforced_by": "row_level_security"},
    "freshness": {"shown": true, "field": "max(loaded_at)", "stale_after_minutes": 90},
    "refresh_seconds": 3600,
    "data_update_seconds": 3600,
    "palette": {"background": "#ffffff", "text": "#1a1a1a", "colors": ["#1f5fa8", "#b3261e"]},
    "panels": [
      {"id": "resolution-rate", "metric": "ticket_resolution_rate", "question": "trend",
       "chart": "line",
       "time_window": {"range": "28d", "bucket": "1d", "incomplete_period": "excluded"},
       "threshold": {"value": 0.9, "source": "SLO support-resolution: 90 percent within 28 days"},
       "color_meaning": "below or above the SLO", "redundant_cues": ["label", "threshold line"]},
      {"id": "first-reply", "metric": "first_reply_latency", "question": "trend", "chart": "line",
       "aggregation": "p95",
       "time_window": {"range": "7d", "bucket": "1h", "incomplete_period": "marked"}}
    ]
  },
  "metrics": {
    "ticket_resolution_rate": {
      "definition": "tickets resolved in the window divided by tickets opened in the window",
      "type": "ratio", "numerator": "tickets resolved", "denominator": "tickets opened",
      "unit": "ratio", "grain": "ticket", "owner": "support-ops", "filters": ["spam excluded"]},
    "first_reply_latency": {
      "definition": "time from ticket opened to first agent reply",
      "type": "latency", "unit": "s", "grain": "ticket", "owner": "support-ops", "filters": []}
  }
}
```

Treat the spec as malformed when the top level is not an object; `dashboard` or `metrics` is missing or not an object; `dashboard.panels` is missing, not a list or empty; a panel is not an object; or a catalogue entry is not an object. Review every other wrong value as a finding. Name a panel by its non-empty `id`, otherwise by its position (for example, `panels[0]`). "Non-empty" below means a string with at least one non-whitespace character.

## The checks

| id | severity | it fails or warns when |
| --- | --- | --- |
| DSH-01 | FAIL | `dashboard.audience` or `dashboard.decision` is missing or not a non-empty string |
| DSH-02 | FAIL | a panel has no `metric` string, or names a metric that is not a key of `metrics` |
| DSH-03 | FAIL, WARN | a metric a panel uses lacks a non-empty `definition`, `unit`, `owner` or `grain` (FAIL); `filters` is present but not a list of non-empty strings (FAIL); `filters` is absent (WARN: write `[]` when the metric has none) |
| DSH-04 | FAIL | a metric whose `type` is `ratio`, or whose `unit` is `ratio`, `fraction`, `share`, `percent` or `%`, lacks a non-empty `numerator` or `denominator`, or names the same text for both |
| DSH-05 | FAIL | a latency metric (its `type` is `latency`, or its `unit` is a duration: `ns`, `us`, `µs`, `ms`, `s`, `sec`, `min`, `h`, `d` and their spelled-out forms) is shown with an aggregation that is not a percentile; the panel's `aggregation` wins over the metric's. Accepted: `p` and a number in ASCII digits, above 0 and at most 100 (`p50`, `p95`, `p99`, `p99.9`), `median`, `max`. Missing, `mean`, `avg`, `average`, `sum` and anything else fail, except that a panel whose chart has the word `histogram`, `heatmap`, `box` or `boxplot` shows the whole distribution and passes with no aggregation; an aggregation it or its metric names is still checked |
| DSH-06 | FAIL, WARN | `dashboard.freshness` is missing, `shown` is not `true`, or `field` (what the shown time is computed from) is not a non-empty string (FAIL); `stale_after_minutes` is present but not a number above 0 (FAIL) or absent (WARN) |
| DSH-07 | FAIL, WARN | a threshold (`threshold`, an object, or `thresholds`, a list of objects) lacks a numeric `value` or a non-empty `source` naming the target or SLO it comes from; or its value is off the metric's scale: outside 0 to 1 for unit `ratio`, `fraction` or `share`, outside 0 to 100 for `percent` or `%` (99 on a 0-to-1 metric can never be crossed) (FAIL). The scale comes from the unit, not the type: a `ratio`-type metric with another unit, such as cost per task in a currency, keeps its own scale. A value above 0 and below 1 on a `percent` or `%` metric: WARN, since 0.99 there means 0.99 percent, not 99 percent; a real target below 1 percent, such as an error rate, can keep it |
| DSH-08 | FAIL, WARN | the `chart` names 3D, as a word of the chart that is `3d` fused to a chart word (`bar3d`, `3dpie`) or a word `3d` next to one (`3d_pie`, `3D column`): FAIL; any other `3d` (`sparkline_last_3d` may mean three days): WARN (chart words: those of the mapping below plus `bars`, `columns` and `doughnut`); a bar chart (a word of the chart is `bar`, `bars`, `column`, `columns` or `histogram`) with `y_axis_min` other than 0: FAIL; a pie (`pie`, `donut` or `doughnut`) with `slices` above the maximum, or `slices` that is not a whole number above 0: FAIL; a pie with no `slices`: WARN; `y_axes` above 1 (two value scales): WARN |
| DSH-09 | FAIL | a panel's `color_meaning` is a non-empty string and `redundant_cues` is missing or empty, or is not a list of non-empty strings: colour is then the only cue |
| DSH-10 | FAIL, WARN | `dashboard.palette` has a colour in `colors` below 3:1 against `background`, or a `text` colour below 4.5:1 against it; a colour that is not `#rgb` or `#rrggbb`; `colors` not a list (FAIL). No `palette`: WARN, contrast not checked |
| DSH-11 | FAIL | `dashboard.shared_across_tenants` is not `true` or `false`; or it is `true` and `tenant_filter` lacks a non-empty `column`, or its `enforced_by` is not one of `row_level_security`, `server_side_query`, `per_tenant_view` (a `viewer_variable` the viewer can change is not access control) |
| DSH-12 | FAIL, WARN | `dashboard.timezone` is not a non-empty string (FAIL), or is `browser` or `local` in any case (WARN: day buckets then differ per viewer); a panel lacks `time_window`, a non-empty `range` or `bucket`, or an `incomplete_period` of `excluded`, `marked` or `rolling` (FAIL) |
| DSH-13 | WARN | a panel has no `question`, an unknown one, or a chart with no word from the house mapping below for that question |
| DSH-14 | FAIL, WARN | `refresh_seconds` or `data_update_seconds` is present but not a number above 0 (FAIL); both are present and the dashboard refreshes faster than its data changes (WARN) |

Numbers are JSON numbers; `true` and `false` are never read as numbers. A string such as `"0.9"` is not a number. The values of `type`, `unit`, `aggregation` and `timezone` are compared in any case (`MS` is `ms`), and spaces around a `unit` are ignored; every other value is compared exactly as written.

### Where the limits come from

- 3:1 for graphical objects and 4.5:1 for normal text are the WCAG 2.2 success criteria 1.4.11 Non-text Contrast and 1.4.3 Contrast (Minimum), computed with the WCAG relative-luminance formula. They are not configurable. Large text needs only 3:1 under 1.4.3; a review using a stricter 4.5:1 threshold for all text may flag large text that otherwise passes.
- A maximum of 5 pie slices is a house default, not a sourced figure. Choose and document a different project-specific maximum if appropriate.
- The question-to-chart mapping of DSH-13 is a house default, and DSH-13 only warns:

| question | chart words accepted |
| --- | --- |
| `trend` | line, area, bar, column, sparkline |
| `comparison` | bar, column, table, dot, bullet |
| `ranking` | bar, column, table |
| `part_to_whole` | bar, column, stacked, pie, donut, treemap |
| `distribution` | histogram, heatmap, box, boxplot |
| `relationship` | scatter, bubble |
| `single_value` | stat, bullet, number, table |
| `detail` | table, log, logs |

A chart's words are its lower-cased text split at every character that is not an ASCII letter or digit, so `stacked_bar` is `stacked` and `bar`.

## Manual review process

- Parse the JSON and confirm the required top-level objects, panel list and catalogue entries are present and well formed.
- Review each metric and panel against the criteria above. Record the panel id, issue, evidence and remediation; distinguish blocking defects from warnings that require explanation.
- Escape or quote control and bidirectional characters in shared evidence so they cannot reorder or hide parts of a report.
- Reconcile displayed values against an independent source query, then compare the specification with the rendered dashboard and run the two-tenant access test where applicable.

## What it does not check

This review does not prove that the numbers are right, definitions match the code that computes them, the decision serves the audience, percentiles were aggregated correctly, a threshold's source exists, a tenant filter works, queries are affordable, or the rendered dashboard is accessible. Verify each against its source or runtime behavior.
