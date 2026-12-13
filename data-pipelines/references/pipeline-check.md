# pipeline-check.py: per-check description

- `python "${CLAUDE_SKILL_DIR}/scripts/pipeline-check.py" <manifest.json>` validates a pipeline run manifest and reports PIP-01 to PIP-04, PIP-06 and PIP-08 as failures, PIP-05 and PIP-09 as warnings, and PIP-07 as a passing headline summary of the scored counts; with --strict, warnings also fail the run. It checks the manifest is readable and complete, that the run scored at least one row and at least one quality check, that rows written match rows read minus deduped and quarantined rows within the declared tolerance, that a failed quality check cannot sit inside a run marked success, and it warns when any quality check warned, that the schema version is recorded, that every recorded supersession, in the filings-specific shape described below, names the company, the base form type, the fiscal period end and both filing ids, with the two ids different and no two supersessions naming a different restatement for the same company and period, and it warns when the quarantine count does not cover the superseded filings, and it prints the scored counts beside every verdict. It is Experimental: it has a regression suite, but its checks have not been independently validated against deliberately flawed and correctly implemented real pipelines, and its false-positive and false-negative rates are unproven. Run it in CI as a non-blocking report and read its findings; do not fail the build on it until its checks are validated.

## Minimal example manifest

The checker requires every top-level key in this example. `schema_version` and the four `rows_*` counts are integers, and the counts are not negative. `row_count_tolerance` is a number from 0 to 1. `status` is `success` or `failed`. `checks` is a non-empty list, and each check needs a `name` and a `status` of `pass`, `fail` or `warn`; `rows_checked` and `failures` are optional, and must be integers when present; `failures` cannot be above `rows_checked`, a check name cannot be blank or listed twice, and a check that passes on 0 rows checked fails PIP-02. `pipeline`, `run_id`, `code_version` and `source_snapshot` must name something: a blank value, null, a placeholder such as "TBD", an unexpanded template such as `{{ ds }}` or `${RUN_ID}`, or a value of only spaces and invisible characters (a zero-width space) fails PIP-01. Check names and supersession ids are compared as a reader sees them, so two that differ only by surrounding spaces or an invisible character are the same name. `window_start` and `window_end` must be ISO dates or timestamps, with the start not after the end. A `row_count_tolerance` of 1 fails PIP-03, because any row count would pass. The checker reads a check's `threshold` for one rule only: a check with status `pass` and `failures` above 0 fails PIP-04 unless the failures are inside its threshold. A threshold of 1 or more is a count of rows; one between 0 and 1 is a rate of `rows_checked`; a threshold of 0, or none, allows no failures. The checker ignores keys it does not read, such as a high-water mark, so they never change the verdict. PIP-07 states the run's `status`: a manifest that honestly records a failed run is consistent, so it gets no failing check and exit code 0, and the headline, a `Run status: failed` line and `summary.status` in the `--json` output say the run failed. Exit code 0 is a verdict on the manifest, so read the status before you use the run's data, and gate on both. Each finding names the manifest file that was read. `--self-test` needs no manifest and prints five lines: PIP-S1 the worked example passes, PIP-S2 a row-count gap fails PIP-03, PIP-S3 a recorded supersession passes, PIP-S4 a self-superseding filing fails PIP-08, and PIP-S5 a supersession with nothing quarantined warns PIP-09. A whole number of any size is accepted wherever a number is: one too large for a float gets a verdict, not a crash. A manifest that writes the same key twice in one object is refused as not valid JSON (PIP-01), because a JSON reader would keep only the last value. Exit code 0 means no failing check; 1 means a check failed, which includes a manifest that cannot be read; 2 means the path does not exist or a folder does not hold exactly one `.json` file; 3 means the script crashed. This fictional manifest passes with `--strict`: 1,200 rows read, minus 5 deduped and 0 quarantined, is 1,195 written.

The optional `supersessions` key is a list, and each entry needs five non-empty strings: `cik`, `form_type_base`, `fiscal_period_end`, `superseded_filing_id` and `superseding_filing_id`. Supersessions that form a cycle (A superseded by B and B by A) fail PIP-08.

The optional `source_files` key lists the files the run took as inputs. When it is present, every file in it must also appear in `files_loaded`, `files_rejected` or `files_quarantined` (each an optional list of file names); an input file in none of them was dropped without a trace and fails PIP-03, because a silent partial load can hide inside matching row counts. Names are compared as a reader sees them, and a list that is not a list of non-empty strings fails PIP-01. Without `source_files` the checker cannot see a file the pipeline never recorded. In a folder, the `.json` extension is matched in any case, so `a.json` beside `b.JSON` is two manifests and exits 2. These names are fixed in the script for the filings example in worked-example.md, so PIP-08 and PIP-09 fit a feed whose identity key is a company, a form type and a period; a feed with another identity key needs a script change, not renamed fields.

```json
{
  "pipeline": "filings-ingest",
  "run_id": "2026-12-04T06:00:00Z",
  "code_version": "1.4.2",
  "schema_version": 3,
  "source_snapshot": "edgar-2026-12-04",
  "window_start": "2026-12-03",
  "window_end": "2026-12-04",
  "rows_read": 1200,
  "rows_written": 1195,
  "rows_deduped": 5,
  "rows_quarantined": 0,
  "row_count_tolerance": 0.01,
  "status": "success",
  "checks": [
    {"name": "unique_filing_id", "status": "pass", "rows_checked": 1200, "failures": 0, "threshold": 0},
    {"name": "not_null_company", "status": "pass", "rows_checked": 1195, "failures": 0, "threshold": 0},
    {"name": "accepted_filing_type", "status": "pass", "rows_checked": 1195, "failures": 0, "threshold": 0},
    {"name": "filings_to_companies", "status": "pass", "rows_checked": 1195, "failures": 0, "threshold": 0}
  ]
}
```
