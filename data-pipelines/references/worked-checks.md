# data-pipelines — Worked Checks and Failure Modes

## Ingest: batch vs streaming, pulls vs webhooks

- Failure modes, and what on-call sees: a silent partial load is the run succeeding while only half the source arrived, so row counts look plausible but a date range is missing, and the dashboard shows a quiet week that never happened. A source that paginates with an unstable order returns the same row on two pages and skips another, so counts match but content is wrong. A webhook that the source retries after a slow acknowledgement delivers the same event twice, so downstream counts double with no error anywhere.

## Ingest: batch vs streaming, pulls vs webhooks

- Worked check: after a run, query the store for the minimum and maximum source timestamp in the loaded window and compare both against the run manifest. Both must fall inside the window, using the same inclusive or exclusive bounds as the pull (the minimum at or after the window start, the maximum at or before the window end), and the maximum must equal the high-water mark the run recorded. The window start is a boundary, not a record, so do not expect a row exactly on it; instead, run the same minimum, maximum and count query against the source for the same window, and the store's row count plus the rows the manifest records as deduped or quarantined must equal the source's count, and the store's minimum and maximum must equal the source's unless the row at that end was deduped or quarantined, which catches a missing range at either end. Then run the same pull twice and count rows: the second run must add zero rows, which proves the pull is idempotent, not merely lucky.

## Clean so a re-run is safe

- Failure modes, and what on-call sees: a load that appends instead of merging shows as row counts growing faster than the source, and revenue or counts doubling a few days after a re-run. A normalisation rule applied to new rows but not old ones shows as the same value appearing twice in a group-by, with the split aligned exactly to the deploy date. A null policy that silently drops rows shows as a row count below the source count with no error and no quarantine record.

## Clean so a re-run is safe

- Worked check: load a small fictional batch of filings twice, then run a count grouped by filing id and a count of distinct filing ids. The two counts must be equal, and the total must equal the batch size, not twice it. Then change one filing's text and load again: the row count must stay the same and the text must be the new version, which proves the merge updated instead of appending.

## Evolve the schema without breaking readers

- Failure modes, and what on-call sees: a renamed column with no contract shows as downstream queries failing at read time, not at load time, so the pipeline is green while every dashboard is red. A removed column shows as nulls appearing in a report where values used to be, because the reader still selects a column that no longer exists and the query tool coerces it. A type change from text to number shows as a load failing on the first row with a value the new type rejects, which is the loud failure, or as silent truncation, which is the quiet one.

## Evolve the schema without breaking readers

- Worked check: add a new nullable column to a fictional filings table, run the load, and query the information schema for the new column and a count of nulls in it. The column must exist and old rows must hold null, which is the expected state, not a bug. Then declare an enforced contract naming the columns and types, and try removing a column from the model: the build must fail before any data moves, which proves the contract guards the shape.

## Backfill history safely

- Failure modes, and what on-call sees: a backfill without an idempotent load shows as row counts doubling for the backfilled window, discovered weeks later when a report totals the window. A backfill that runs while the daily run is also running shows as rows that appear, disappear, and reappear, because the two writers merge in different orders. A backfill with no progress record shows as a job that runs for hours, fails near the end, and must start again from the first day.

## Backfill history safely

- Worked check: pick a fictional week of lab results, delete the loaded rows for two days of that week from a test copy, backfill only those two days, and compare row counts and a hash of the two days against the original load. Counts and hashes must match exactly, and the other five days must be untouched. Then run the same backfill again: zero rows must change, which proves the backfill is idempotent.

## Check the data before anyone trusts it

- Failure modes, and what on-call sees: a check that warns instead of blocking shows as a dashboard that quietly goes wrong for days while the alert sits unread. A uniqueness check that was never written shows as a doubled total discovered by a reader, not by the pipeline. A freshness check with no deadline shows as a pipeline that is green while the data is three days old, because green means the last run succeeded, not that a run happened.

## Check the data before anyone trusts it

- Worked check: take a fictional filings load and deliberately insert three rows, each reusing a different existing filing id, five rows with a null company name, and one row pointing at a company that does not exist. Run the four dbt-style tests, unique on filing id, not_null on company name, accepted_values on filing type, relationships from filings to companies. Expect exactly three unique failures (dbt's unique test returns one row per duplicated value, with n_records showing how many rows share it), five not_null failures, and one relationships failure, with the failing rows written to the audit table. If any count differs, the test is not checking what you think it checks.

## Version the dataset, not just the code

- Failure modes, and what on-call sees: a dataset with no version shows as two people arguing over different numbers from the same table name, with no way to tell which run each one read. A source snapshot that was overwritten shows as a re-run producing different rows from the same code, with the manifest pointing at a source that no longer exists. A retention window shorter than the investigation window shows as the version you need being vacuumed away the week you need it.

## Version the dataset, not just the code

- Worked check: run a fictional lab-results load twice with a one-row change between runs, then query version 1 and version 2 of the table by version and count rows in each. Version 1 must still return the old rows, version 2 the new ones, and the manifest for each run must name the code version, the source snapshot, the schema version and the run id. If version 1 returns the new rows, the versioning is a label, not a version.


## Ingest: batch vs streaming, pulls vs webhooks

- Webhooks: verify the sender before you trust anything in the delivery. Check the provider's signature, usually an HMAC-SHA256 over the raw request body, against the raw bytes before any framework parses or re-serialises them. Use a constant-time comparison, and take the secret from a secret manager. Where the provider signs a timestamp, also reject deliveries outside its tolerance to block replays (Stripe's libraries default to 5 minutes). Reject a delivery that fails either check with a 4xx, never store or load it, and log the rejection with ids and counts only. Then store the verified raw payload, acknowledge quickly, and process asynchronously. If the provider's event id stays the same across retries, record it at the landing layer to skip repeat deliveries; the business-key merge is still the dedupe that counts. A webhook handler that transforms inline fails the delivery when the transform fails, and the source may or may not retry.


## Ingest: batch vs streaming, pulls vs webhooks

- Numbers, from the Airflow docs as restated in the Astronomer rerunning guide: an Airflow task retries 0 times [UNVERIFIED — secondary source] by default, so its first failure is final unless you set retries; retry_delay defaults to 300 seconds [UNVERIFIED — secondary source], 5 minutes; max_task_retry_delay defaults to 86,400 seconds [UNVERIFIED — secondary source], 24 hours.


## Ingest: batch vs streaming, pulls vs webhooks

- Airflow 3 catchup: in Airflow 3 the default is `catchup_by_default = False` (config `[scheduler] catchup_by_default`), so a DAG that does not set `catchup` no longer runs missed intervals, and a paused DAG resumed later does not run the intervals it missed. Set `catchup` explicitly on every DAG, `True` when missed intervals must run and `False` when they must not, so behaviour does not depend on the Airflow version or the config.


## Clean so a re-run is safe

- Numbers, from the dbt docs on incremental models: dbt builds an incremental model in full once, then updates it with only new or changed rows; with the merge strategy it matches rows on unique_key, updating the ones it has and inserting the rest; merge without a unique_key behaves like append, so a forgotten key produces duplicates with no error. The dbt docs call a merge scan of the whole destination table expensive for large tables, and offer incremental_predicates to narrow it.


## Evolve the schema without breaking readers

- Numbers, from the dbt docs: on_schema_change takes four values, ignore, fail, append_new_columns and sync_all_columns; ignore is the default, so a column added to the model does not appear in the existing table, and a column removed makes the run fail; append_new_columns adds new columns without dropping missing ones; sync_all_columns also removes columns and covers data type changes. No option backfills old rows for a newly added column, so old rows hold nulls until they are updated or a full refresh runs. The dbt docs also offer enforced model contracts, which fail the build when the output shape does not match the declared columns and types, and model versions, which let a breaking change ship as a new version while the old one stays available.


## Backfill history safely

- Numbers: in Airflow 3, a backfill runs a DAG for an explicit historical period, and is started from the CLI with `airflow backfill create --dag-id <dag_id> --from-date <start> --to-date <end>` (Airflow 3 docs). From the Astronomer rerunning guide: a retry repeats the whole task instance from its first line, so a task that extracts, transforms and loads in one step redoes all three on retry; splitting it into three tasks means a retry of the load repeats only the load.


## Check the data before anyone trusts it

- Decide the response per check before it fails: block stops the load and keeps the old data, quarantine loads the good rows and holds the bad ones aside for review, warn loads everything and pages someone. Block is for wrong keys and broken referential integrity. Quarantine is for a small share of bad rows with a known shape. Warn is for drift that might be real.


## Check the data before anyone trusts it

- Numbers, from the dbt docs on data tests: dbt ships four generic tests, unique, not_null, accepted_values and relationships. Unique fails when a value appears more than once, not_null when any value is null, accepted_values when a value is outside the supplied list, and relationships when a value has no match in the referenced model. The relationships test excludes nulls, matching how a database foreign key behaves, so pair it with not_null when nulls must also fail. A dbt data test fails when its query returns rows, and a test with store_failures set writes the failing rows to an audit table instead of only counting them. Great Expectations organises the same idea as Expectations bundled into a Suite and run by a Checkpoint, which is, per the Great Expectations docs, the primary means of validating data in a production deployment, with Actions that run after validation, such as storing the result, updating documentation, or sending a notification.


## Version the dataset, not just the code

- Numbers: Delta Lake records every write as a new version in a transaction log, and lets a reader query an earlier version with VERSION AS OF or a point in time with TIMESTAMP AS OF, list versions with DESCRIBE HISTORY, and roll a table back with RESTORE. Old versions stay available until VACUUM removes them under a retention window. These mechanics are from Delta Lake tutorials summarising the docs, not from the Delta Lake docs read in full, so verify the exact syntax in the docs before quoting it. DVC versions files through Git instead: it records a content hash per file, so a dataset version is a Git commit, which suits whole-file snapshots and training data, while Delta suits tables queried by version.


## Know the failure modes by their symptoms

- Timezone corruption shows as event times shifting by whole hours, usually after a daylight-saving change, with the shift aligned to a date boundary. Look at whether stored timestamps carry a zone, and whether the loader converted local time to UTC or stored the local time as if it were UTC. Store timestamps as UTC with an explicit zone, and convert to local time only at read time.

