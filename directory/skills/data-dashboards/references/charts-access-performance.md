# Charts, accessibility, performance and access

The detail behind sections 4 and 5 of the skill.

## Chart by question

The mapping below is a house default, the same one `optional reference in the full repository` uses for its DSH-13 warning. Change the chart when the question changes, not the question to fit a chart you like.

| question | chart |
| --- | --- |
| trend over time | line or area; bars for a few counted buckets; a sparkline beside a number |
| comparison between categories | bar or column, sorted; a dot plot; a bullet against a target |
| ranking | sorted bar; a table when exact values matter |
| part-to-whole | stacked bar; a pie or donut only with a few slices |
| distribution | histogram, heatmap or box plot |
| relationship between two measures | scatter, or bubble for a third measure |
| one value against a target | stat or bullet, with the target and the window in its label |
| detail to look up | table or log list |

## Anti-patterns

- **Dual value axes.** In "Dual-Scaled Axes in Graphs: Are They Ever the Best Solution?" Stephen Few shows that where two lines on different scales cross means nothing, and says he could not think of a situation that warrants them in light of better solutions, such as two separate graphs, or both series on one common scale (his example shows each month as a percent of January). Grafana's dashboard best-practices guide does allow a right-hand axis for a series with a different unit, so the checker only warns.
- **Bars that do not start at zero.** The data.europa.eu data visualisation guide, "Starting bars at zero": when the scale does not start at zero, bar lengths are no longer proportional to the values. A line chart may zoom to the range of its data, because it encodes position, not length.
- **Pies with many slices, and anything 3D.** In "Save the Pies for Dessert" Few shows that slices are compared by angle and area, which people judge poorly, and that tilted 3-D pies change how the slices appear to compare. The checker's maximum of 5 slices is a house default; change it with `--max-pie-slices N`. Past a few slices, use a sorted bar.
- **Stacks for comparing middle layers.** Only the bottom layer of a stacked bar or area chart sits on a common baseline. When the question is about a middle layer, give it its own panel.
- **A colour scale with no stated meaning.** A gradient or a red-to-green fill needs its values in a legend or on the marks.

## Accessibility

- WCAG 2.2 success criterion 1.4.1 Use of Color (Level A): colour is not the only visual means of conveying information. Its failure F13 is a chart that conveys information by colour only. Give every colour-coded meaning a second cue: a direct label on the line, a shape or line style per series, an icon or a text status ("stale", "below SLO").
- 1.4.11 Non-text Contrast (Level AA): graphical objects needed to understand the content need a contrast ratio of at least 3:1 against adjacent colours; its Understanding document uses pie charts and line graphs as examples. Hold every series colour to at least 3:1 against the background, and slices against their neighbours or separated by a border.
- 1.4.3 Contrast (Minimum) (Level AA): text needs at least 4.5:1, large text at least 3:1. Axis labels, legends and numbers on tiles are text.
- The checker computes the ratio as WCAG defines it: (L1 + 0.05) / (L2 + 0.05) over relative luminance, with the sRGB linearisation threshold 0.04045 (0.03928 before May 2021, which WCAG says makes no practical difference).
- Look at the dashboard once in greyscale. If two series or two states can no longer be told apart, the second cue is missing.

## Performance

- Pre-aggregate to the grain the panels read: a daily rollup table for a 90-day trend, never a scan of raw events on every page load. Long ranges read rollups; raw rows are for the detail panels.
- A materialized view is one way to keep a rollup. The PostgreSQL documentation: it keeps its results like a table, reads are often much faster than the base tables, and its data is not always current. `REFRESH MATERIALIZED VIEW` replaces the contents; without `CONCURRENTLY` a refresh can block readers; `CONCURRENTLY` needs a populated view and at least one unique index that uses only column names and covers all rows; only one refresh runs on a view at a time. Schedule the refresh after the load. Carry the latest load time (`max(loaded_at)`) into the rollup and show that as the dashboard's freshness: the refresh time says only when the rollup was rebuilt, and a refresh after a failed load shows a new time over old data.
- Every panel is a query. Fewer panels load faster and cost less; a panel nobody reads still costs a query on every refresh.
- Measure each panel's query once before you ship: its plan and the rows or bytes it scans, from the database's plan or query history. Write down a budget per panel, and move a panel over it onto a rollup or drop it.
- Refresh no faster than the data changes. Grafana's guide: avoid unnecessary refreshing; if data changes hourly, a 30-second refresh is unnecessary. Cache query results for the same interval.
- Clear the cache when a load finishes (the load job's completion, or a new latest load time), not only when a timer runs out, so the cache never shows data older than the freshness the page claims. Key each cached result on the query, its parameters and the viewer's tenant.
- When one query is slow, read its plan before you add hardware: `database-design` covers EXPLAIN, indexes and pools.

## Access control and tenants

- A dashboard shared across tenants enforces the tenant filter where the data is read: row-level security in the database, a server-side query bound to the signed-in viewer's tenant, or a per-tenant view. The row-level security detail is in `database-design`.
- In PostgreSQL, row-level security is set on tables: a policy is created for a table (`CREATE POLICY`, then `ALTER TABLE ... ENABLE ROW LEVEL SECURITY`), and `ALTER MATERIALIZED VIEW` has no row-security action, so a rollup kept in a materialized view has no tenant policy: every role that may read it sees all of its rows. Keep the tenant column in the rollup and read it only through a server-side query bound to the viewer or a per-tenant view, or keep the rollup in a plain table with row-level security, reloaded by a job; add `FORCE ROW LEVEL SECURITY` if the role that reads it owns it, since a table's owner otherwise bypasses its policies. A plain view over a table with row-level security applies the view owner's policies, not the viewer's, unless it is created with `security_invoker`. Other warehouses differ: Snowflake's `CREATE MATERIALIZED VIEW` takes a row access policy (`WITH ROW ACCESS POLICY <policy> ON (<column>)`) set on the materialized view itself, so check what yours supports before you rely on either rule.
- A result cache serves whatever it holds to whoever asks. Key it on the viewer's tenant, or one tenant's numbers reach another.
- A dashboard variable, a filter box or a URL parameter is a convenience. The viewer can change it, so it is never access control.
- Embedded dashboards pass the viewer's identity from your server, never a tenant id the browser chose.
- Per-tenant panels read your own tables or invocation logs. `otel-genai-tracing` keeps the tenant out of metric labels, so a metrics backend fed only by those metrics cannot split by tenant.
- An aggregate across tenants can still identify one tenant when a group is small. Suppress cells below a minimum count; the minimum is a house default you choose and write down.
- The two-tenant test, before sharing: sign in as tenant A; ask for tenant B's rows by id, through every filter and through the URL; expect no rows and no totals that include B. Run it against the rollups and with a warm cache too, not only against the base tables. Repeat after every change to the queries.

## Testing a dashboard

- Reconcile every headline number against a source query written apart from the panel, over a closed past window (last full month), and keep that query in git beside the dashboard. A mismatch is a bug in one of them; find which before anyone reads the dashboard.
- Run data tests on the tables the panels read. In dbt a data test is a select that returns the failing rows, and the built-in generic tests are unique, not_null, accepted_values and relationships. The pipeline side of this belongs to `data-pipelines`.
- Give each metric a fixture: a few known rows with a known answer, so a change to the definition shows up as a failed test, not a quiet change in a chart.
- Re-run the reconciliation and the fixtures after every catalogue change, then run `optional reference in the full repository` on the spec.
