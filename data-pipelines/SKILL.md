---
name: data-pipelines
description: "Use when building or debugging a batch ETL or webhook ingest that loads data others read: source contract, idempotent merge loads, dedupe keys, schema evolution, safe backfills, dbt-style quality checks, a run manifest. Not for streaming or CDC engines, warehouse modelling, or RAG chunking (rag-quality)."
---

# Data Pipelines

This skill covers moving data from a source into a store other people or systems read from: ingestion, cleaning, schema evolution, backfills, data-quality checks, dataset versioning, failure modes and observability for the pipeline itself. A pipeline is not a script that copies rows. It is a repeatable, checkable, re-runnable path from a source to a dataset, with a record of every run.

The worked checks use fictional data, and every number attached to them is illustrative, not measured. Copy the method, not the numbers. Read references/worked-example.md when the source can amend or restate earlier records, for the supersession rules and checks from one SEC-filings ingest.

This skill does not repeat the other skills. For message queues, idempotency keys and eventual consistency, follow system-design-fundamentals. For measured evaluation of a change, follow evals-and-testing. For ingestion into a retrieval index, follow rag-quality, which covers chunking, metadata and tenant-filtered retrieval. For model or tool calls inside a pipeline, such as per-row LLM enrichment, that must survive a crash, a retry or a long wait without repeating a side effect, follow agent-workflow-orchestration. For producing typed records from documents with an LLM (a schema, a source quote per value, field-level F1), follow structured-extraction; this skill loads what it produces. This skill is the pipeline around those pieces: data in, data clean, data checked, data reproducible.

## Decide the shape before you write the loader

- Name the five stages and keep them separate: extract from the source, validate the raw shape, transform into the target shape, load into the store, check the loaded data. A stage that does two jobs hides which one failed.
- Write the source contract before the loader: which fields arrive, which are required, what type each one is, what the source promises about ordering and duplicates, and how the source announces a change. A contract is a written agreement, not a guess from one sample file.
- Decide batch or streaming from the freshness the reader needs, not from what is fashionable. Batch is a run on a schedule over a bounded window. Streaming is a continuous flow with per-record processing. Batch is simpler to re-run and to reason about; streaming is the only honest answer when a reader needs data within seconds.
- Decide pull or push from who owns the timing. A pull reads the source on your schedule, so a missed run is visible as a gap. A webhook push arrives on the source's schedule, so a missed delivery is invisible unless the source retries and you reconcile. Prefer a pull when you can, because you control the schedule and the retry.
- Pre-register every threshold and size before you look at candidate data: the row-count tolerance, the null-rate limit, the freshness deadline, the backfill window. A threshold chosen after seeing the data is a threshold chosen to pass. The evals-and-testing skill says the same about any measurement.

## Ingest: batch vs streaming, pulls vs webhooks

- Use batch when the reader tolerates hours of delay, when the source only offers files or an API with pagination, when a re-run must reproduce the same result, or when the team is small. A batch run has a start, an end, a row count and a verdict, which is what makes it checkable.
- Use streaming when the reader needs data within seconds, when the source is an event log or a change feed, or when the volume makes re-reading the whole source per run too slow. Streaming trades the clean run boundary for continuous partial state, and every check in this skill gets harder.
- Do not use streaming to avoid writing a scheduler. A cron job and a queue cover most near real time needs, and a stream you do not need is a failure mode you bought for nothing.
- The trade-off is freshness for simplicity and re-runnability. Batch is late by design and easy to re-run. Streaming is fresh by design and hard to rewind, because there is no single run to repeat.
- Pulls: poll on a schedule, page through the source, and record the high-water mark, the last timestamp or id you have safely stored. A pull that restarts from the beginning every time re-reads the world and hides whether it finished.
- Webhooks: verify the sender before you trust anything in the delivery. (Full detail in `references/worked-checks.md`.)
- Numbers, from the Airflow docs as restated in the Astronomer rerunning guide: an Airflow task retries 0 times [UNVERIFIED — secondary source] by default, so its first failure is final unless you set retries; retry_delay defaults to 300 seconds [UNVERIFIED — secondary source], 5 minutes; max_task_retry_delay defaults to 86,400 seconds [UNVERIFIED — secondary source], 24 hours. (Full detail in `references/worked-checks.md`.)
- Airflow 3 catchup: in Airflow 3 the default is `catchup_by_default = False` (config `[scheduler] catchup_by_default`), so a DAG that does not set `catchup` no longer runs missed intervals, and a paused DAG resumed later does not run the intervals it missed. (Full detail in `references/worked-checks.md`.)

## Clean so a re-run is safe

- Normalise before you load: one spelling for each value, one case rule, one date format, one unit. A value that arrives as "Net 30", "net 30" and "NET 30" is three values downstream unless the pipeline decides it is one.
- Decode text once, at the boundary, and store it as UTF-8. A file read as Latin-1 and stored as UTF-8 corrupts every non-ASCII character, and no downstream check can tell the original from the corruption.
- Decide the null policy per column before the first load: a missing value is either allowed and recorded as null, replaced by a stated default, or a reason to reject the row. A column with no null policy gets all three at once, in different rows.
- Deduplicate on a stated key, not on whole-row equality, and never on a delivery or record id the source generates per delivery. Two identical deliveries of the same record are one row delivered twice.
- When a source can restate an earlier record, key the supersession on the business identity, keep both record ids, quarantine the superseded record, and record the supersession in the run manifest. Read references/worked-example.md for the rules and checks from one SEC-filings ingest.
- Make every load idempotent: re-running a load with the same input must not change the store. The mechanism is a merge on a unique key, where a matched row is updated and an unmatched row is inserted. Without a unique key there is nothing to match on, and the load becomes an append.
- Numbers, from the dbt docs on incremental models: dbt builds an incremental model in full once, then updates it with only new or changed rows; with the merge strategy it matches rows on unique_key, updating the ones it has and inserting the rest; merge without a unique_key behaves like append, so a forgotten key produces duplicates with no error. (Full detail in `references/worked-checks.md`.)

## Evolve the schema without breaking readers

- Treat additive changes and breaking changes differently. Adding a nullable column breaks nobody. Renaming a column, removing a column, or changing a type breaks every reader that named the old shape, including readers you do not know about.
- Use expand and contract for any breaking change: add the new shape alongside the old one, write to both, backfill the old rows, move readers to the new shape one at a time, and only then remove the old shape. Each phase is its own deployment, and no phase breaks a reader.
- The pattern is from Martin Fowler's Parallel Change, as summarised in secondary material; the original Fowler page was not read for this skill, so treat the phase names as the received version, not a verified quote.
- Version the dataset when a breaking change ships, and keep the old version readable until every consumer has moved. A version is a promise: version 3 of the dataset has this shape, and a reader pinned to version 2 keeps getting that shape.
- Numbers, from the dbt docs: on_schema_change takes four values, ignore, fail, append_new_columns and sync_all_columns; ignore is the default, so a column added to the model does not appear in the existing table, and a column removed makes the run fail; append_new_columns adds new columns without dropping missing ones; sync_all_columns also removes columns and covers data type changes. (Full detail in `references/worked-checks.md`.)

## Backfill history safely

- A backfill is a re-run over a historical window, and it must obey the same rules as a normal run: the same transform, the same checks, and an idempotent load, so re-running a day that already loaded changes nothing.
- Key every backfill by its window: pipeline name, start date, end date, and the code version that ran it. A backfill with no key cannot be told apart from a duplicate load, and cannot be resumed.
- Run backfills in small windows, one day or one week at a time, and record progress after each window. A backfill that writes its progress only at the end restarts from the beginning after a failure, and a backfill over a year of data restarts over a year of data.
- Cap the concurrency of a backfill so it does not starve the daily run. A backfill and a daily run writing the same table at the same time is two writers with no lock, and the merge order decides the result.
- Numbers: in Airflow 3, a backfill runs a DAG for an explicit historical period, and is started from the CLI with `airflow backfill create --dag-id <dag_id> --from-date <start> --to-date <end>` (Airflow 3 docs). (Full detail in `references/worked-checks.md`.)

## Check the data before anyone trusts it

- Check six things on every load: row count against the source, null rate per required column, freshness against the promised deadline, distribution drift against the last good run, uniqueness of the stated key, and referential integrity against the parent table.
- Pre-register the threshold for each check before the run, and store the threshold beside the check, not in someone's head. A null-rate limit of 1 percent means nothing if it was chosen after seeing a null rate of 0.9 percent. The evals-and-testing skill says the same about any threshold.
- Decide the response per check before it fails: block stops the load and keeps the old data, quarantine loads the good rows and holds the bad ones aside for review, warn loads everything and pages someone. (Full detail in `references/worked-checks.md`.)
- Numbers, from the dbt docs on data tests: dbt ships four generic tests, unique, not_null, accepted_values and relationships. (Full detail in `references/worked-checks.md`.)

## Version the dataset, not just the code

- A dataset version means a reader can name it and get the same rows back: the code version, the source snapshot, the schema version, and the run id that produced it. A version that is only a date is not a version, because two runs on the same date can differ.
- Record all four in the run manifest for every run, and store the manifest beside the data, not in a chat message. A run with no manifest cannot be reproduced, and a bug in it cannot be traced to its input.
- Reproduce a run by re-running the same code version against the same source snapshot and comparing the output hash. If the source is gone or has changed, the run is not reproducible, and the manifest must say so.
- Numbers: Delta Lake records every write as a new version in a transaction log, and lets a reader query an earlier version with VERSION AS OF or a point in time with TIMESTAMP AS OF, list versions with DESCRIBE HISTORY, and roll a table back with RESTORE. (Full detail in `references/worked-checks.md`.)

## Know the failure modes by their symptoms

- A silent partial load shows as a run that succeeded with a row count below the source count and no error. Look at rows read versus rows written in the run manifest, and at the source count for the same window. A count that is close but not equal is worse than a count that is zero, because zero gets noticed. For a file source, list the input files in the manifest's `source_files` and record each as loaded, rejected or quarantined; the checker fails an input file in none of them.
- Schema drift shows as a new column appearing, a column disappearing, or a type changing in the source, while the pipeline keeps running. Look at the source schema recorded in the manifest against the schema the loader expected. A loader that selects columns by position instead of by name breaks silently on a reordered source.
- Late data shows as rows arriving after the window closed, so the daily total for a day changes after it was published. Look at the maximum event timestamp in the store against the run window, and at whether any row has an event date earlier than the last run's high-water mark.
- Duplicate delivery shows as the same source row appearing twice with the same key, or twice with different keys because the key was generated at load time. Look at the count of distinct keys against the row count. A generated key hides duplicates by design, so never generate the dedup key at load time.
- A poison record shows as one bad row failing the same stage on every retry, while the rest of the batch waits behind it. Look at the retry count and the failing row in the dead-letter record. A pipeline that retries the whole batch for one bad row never finishes, and the symptom is a run that is always running.
- Timezone corruption shows as event times shifting by whole hours, usually after a daylight-saving change, with the shift aligned to a date boundary. (Full detail in `references/worked-checks.md`.)
- Encoding corruption shows as replacement characters or mojibake in text fields, usually in names and addresses, starting from the first non-ASCII row. Look at the raw bytes of the source file and the decoding step in the loader. Decode once at the boundary and store UTF-8, and never decode twice.
- A poison record and a late-arriving schema change can look identical in the logs, both failing the same stage. Read the failing row before choosing the fix: a poison record is one row, a schema change is every row after a date.

## Observe the run, not just the output

- Write a run manifest for every run, in JSON, beside the data: pipeline name, run id, code version, schema version, source snapshot, window start and end, high-water mark, rows read, rows written, rows deduped, rows quarantined, the supersessions recorded on the run, and the result of every quality check with its threshold. Read references/pipeline-check.md for an example manifest and the keys the checker reads. A manifest is the pipeline's memory, and a pipeline without one has no past.
- Compare rows in against rows out on every run, and alert when the difference is larger than the declared tolerance. The comparison is the cheapest check in this skill, and the one most often skipped.
- Classify every failure into one stage before fixing anything: extract, validate, transform, load, or check. Track failure counts by stage over time, and work on the stage with the most failures first. The rag-quality skill says the same about its own stages.
- Never log full row content by default, because a log is a second copy of the data. Log ids, counts, keys and the failing check name. A trace that shows a filing id is useful; a trace that shows the filing text is a leak.
- Worked check: run the manifest checker, `python "${CLAUDE_SKILL_DIR}/scripts/pipeline-check.py" <manifest.json>`, against a fictional manifest for the filings pipeline, then against a manifest with a row-count mismatch and one with a failed check marked success. The good manifest must pass, the mismatch must fail with the counts beside the verdict, and the failed check marked success must fail, because a run cannot be both failed and successful. The checker is the executable half of this skill.

## Check before you ship

- Confirm the source contract is written and the loader enforces it, not just the happy path.
- Confirm a re-run of the last load adds zero rows, and a re-run of the last backfill changes zero rows.
- Confirm every quality check has a pre-registered threshold, a stated response of block, quarantine or warn, and a test that proves it fires.
- Confirm the run manifest is written on every run and the checker's report is read in CI.
- Confirm the webhook handler rejects a delivery with a bad signature, and one with a stale signed timestamp where the provider sends one, and that neither reaches the raw store or the dataset.
- Confirm the schema change path is expand and contract, with the old version readable until every consumer has moved.
- Confirm the failure modes above each have a named alert and a named owner, not just a log line.
- Confirm the limits are stated in the release notes, including which checks are warnings only, which sources have no contract, and how long old dataset versions are retained.

## What this skill does not cover

- It does not cover stream processing frameworks, exactly-once semantics in a streaming engine, or change-data-capture tooling. Those need their own skill, because their failure modes are different from batch loads.
- It does not cover warehouse modelling, such as star schemas or slowly changing dimensions. It covers getting data in cleanly and reproducibly; what the warehouse does with it is a separate decision.
- It does not cover data governance, access control, or retention law. A pipeline that loads personal data it should not hold is a governance failure, not a pipeline failure, and no check in this skill catches it.

## Executable standard

- Scripts need Python 3.10+ (`python` on Windows; use `python3` if `python` is missing).
- `python "${CLAUDE_SKILL_DIR}/scripts/pipeline-check.py" <manifest.json>` checks a run manifest for completeness, rows in against rows out, failed checks inside a successful run, and the schema version; it also takes `--strict`, `--json` and `--self-test`. It is Experimental. Run it in CI as a non-blocking report and read its findings; do not fail the build on it until its checks are validated. Read references/pipeline-check.md when you need the per-check detail.
- Exit code 0 means no failing check. A consistent manifest with status `failed` also exits 0, and its headline says the run failed: gate on the status as well as the exit code. 1 means a check failed, which includes a manifest that cannot be read. 2 means the path does not exist or a folder does not hold exactly one `.json` file. Exit code 3 means the script itself crashed. Treat the result as not checked and report the error text.
- The checker reads the manifest, not the data, so it cannot catch a wrong transform, a silently dropped column, or a check whose threshold was chosen after the fact. Those still need the worked checks above and a human reading the manifest.

## Worked checks and failure modes

- Read `references/worked-checks.md` for the detailed worked checks and on-call failure modes moved out of this file to keep context load under 5,000 tokens.
