# What the optional checker or example in the full repository checks

`optional reference in the full repository` reads one dashboard spec, a JSON file that describes a dashboard and the metrics catalogue it reads, and checks it against the rules of this skill. It reads the spec, not the live dashboard: write the spec from the dashboard's own export or keep it in git beside the dashboard code.

```bash
Apply the corresponding checks manually in this light edition.
Apply the corresponding checks manually in this light edition.
Apply the corresponding checks manually in this light edition.
Apply the corresponding checks manually in this light edition.
```

On Windows use `python` (or `py -3`); `python3` is often missing there. Python 3.10 or newer, standard library only.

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

The file is malformed (exit 2, one line) when the top level is not an object; `dashboard` or `metrics` is missing or not an object; `dashboard.panels` is missing, not a list or empty; a panel is not an object; or a catalogue entry is not an object. Every other wrong value is a finding. A panel is named by its `id` when that is a non-empty string, otherwise as `panels[<index>]`. "Non-empty" below means a string with at least one character that is not whitespace.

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

- 3:1 for graphical objects and 4.5:1 for normal text are the WCAG 2.2 success criteria 1.4.11 Non-text Contrast and 1.4.3 Contrast (Minimum), computed with the WCAG relative-luminance formula. They are not configurable. Large text needs only 3:1 under 1.4.3; the checker holds all text to 4.5:1, so it can warn on large text that passes.
- The pie maximum of 5 slices is a house default, not a sourced figure. Change it with `--max-pie-slices N` (a whole number above 0).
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

## Output and exit codes

- Each finding prints as `SEVERITY  DSH-NN  <file>  <message>`, then a summary line with the panel and metric counts and the totals. `--json` prints one object: `file`, `panels`, `metrics_checked`, `failed`, `warnings` and `findings`, each finding with `id`, `severity`, `file`, `line` (always 0), `message`, `evidence` and `remediation`.
- Control, format, line-separator and paragraph-separator characters (Unicode categories Cc, Cf, Zl and Zp: bidi overrides, U+2028 and U+2029 among them) in a quoted value, the file name or an error line are printed in Python's `unicode_escape` form (U+202E prints as a backslash and `u202e`), so a spec cannot reorder or hide part of a line, or split it into a forged one.
- `--self-test` runs a good spec and one planted fault per check, and prints one line with the count of cases that passed.
- Exit 0: no check failed (warnings are printed). 1: a check failed, or a warning under `--strict`, or a self-test case failed. 2: bad usage, a path that is missing, a folder, a special file (anything that is not a regular file, such as the Windows device `CON` or a pipe; it is refused before it is opened) or unreadable, a file that is not UTF-8, malformed JSON or a malformed spec, or an internal error, as one line on stderr with no traceback.

## What it does not check

Whether the numbers are right (reconcile them against a source query, as the skill says), whether the definitions match the code that computes them, whether the decision is the one the audience faces, whether a percentile was averaged across hosts or time windows, whether the source of a threshold exists, whether a tenant filter really holds (run the two-tenant test), query cost and cache settings, and everything a person sees only on the rendered dashboard. A passing run means only that the implemented checks passed.
