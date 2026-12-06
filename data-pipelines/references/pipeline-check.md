# pipeline-check.py: per-check description

- `python "${CLAUDE_SKILL_DIR}/scripts/pipeline-check.py" <manifest.json>` validates a pipeline run manifest and reports PIP-01 to PIP-04, PIP-06 and PIP-08 as failures, PIP-05 and PIP-09 as warnings, and PIP-07 as a passing headline summary of the scored counts; with --strict, warnings also fail the run. It checks the manifest is readable and complete, that the run scored at least one row and at least one quality check, that rows written match rows read minus deduped and quarantined rows within the declared tolerance, that a failed quality check cannot sit inside a run marked success, and it warns when any quality check warned, that the schema version is recorded, that every recorded supersession, in the filings-specific shape described below, names the company, the base form type, the fiscal period end and both filing ids, with the two ids different and no two supersessions naming a different restatement for the same company and period, and it warns when the quarantine count does not cover the superseded filings, and it prints the scored counts beside every verdict. It is Experimental: it has a regression suite, but its checks have not been independently validated against deliberately flawed and correctly implemented real pipelines, and its false-positive and false-negative rates are unproven. Run it in CI as a non-blocking report and read its findings; do not fail the build on it until its checks are validated.

## Minimal example manifest

The checker requires every top-level key in this example. `schema_version` and the four `rows_*` counts are integers, and the counts are not negative. `row_count_tolerance` is a number from 0 to 1. `status` is `success` or `failed`. `checks` is a non-empty list, and each check needs a `name` and a `status` of `pass`, `fail` or `warn`; `rows_checked` and `failures` are optional, and must be integers when present. The checker ignores keys it does not read, such as `threshold` or a high-water mark, so they never change the verdict. This fictional manifest passes with `--strict`: 1,200 rows read, minus 5 deduped and 0 quarantined, is 1,195 written.

The optional `supersessions` key is a list, and each entry needs five non-empty strings: `cik`, `form_type_base`, `fiscal_period_end`, `superseded_filing_id` and `superseding_filing_id`. These names are fixed in the script for the filings example in worked-example.md, so PIP-08 and PIP-09 fit a feed whose identity key is a company, a form type and a period; a feed with another identity key needs a script change, not renamed fields.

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
