# Manual pipeline manifest review

Review the run manifest alongside the data and the source snapshot. It records a run; it does not prove that the transformation is correct. This bundle contains no manifest checker.

## Required record

Record a non-empty `pipeline`, `run_id`, `code_version`, `schema_version` and `source_snapshot`, plus `window_start` and `window_end`. Use ISO dates or timestamps, with the start no later than the end. Avoid placeholders and unresolved templates.

Record non-negative integer counts for `rows_read`, `rows_written`, `rows_deduped` and `rows_quarantined`, and a `row_count_tolerance` between 0 and 1. Check that:

`rows_written` is approximately `rows_read - rows_deduped - rows_quarantined`, within the pre-registered tolerance.

The tolerance must be chosen before the run and be small enough to reveal a silent partial load. A tolerance of 1 makes the comparison useless.

Record `status` as `success` or `failed`, and a non-empty `checks` list. Give each check a unique, non-empty name and a status of `pass`, `fail` or `warn`. If present, `rows_checked` and `failures` must be non-negative integers, and failures cannot exceed rows checked. A check that passes on zero rows is not evidence. Record the threshold beside the result and ensure a passing check does not exceed it.

For each run, record the source files and classify each as loaded, rejected or quarantined. Any input file missing from those outcome lists needs an explanation; otherwise it may have been silently dropped. Preserve source snapshot identifiers, output hashes and the code version needed to reproduce the run.

## Superseding records

When a source can restate a record, retain both source identifiers and record the supersession. Each entry should include the business identity, such as company, base form type and fiscal period end, and distinct superseded and superseding filing ids. Check that one identity does not have conflicting restatements or a supersession cycle. Confirm superseded records are quarantined or otherwise accounted for.

These example identity fields fit the filings example in `worked-example.md`; adapt them to the business identity used by another source rather than copying the names blindly.

## Example manifest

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

In this example, 1,200 rows read minus 5 deduplicated and 0 quarantined gives 1,195 written. Independently compare the record with the actual run; a consistent manifest with `status: "failed"` still describes a failed pipeline run.

## Limits

The manifest cannot prove a transform is correct, detect a source column silently omitted by the loader, or show that a threshold was selected before the run. Review the source contract, code version, input files, representative output rows and each quality check. Compare the output against the source snapshot or a separately computed expected result.
