# Field-level evaluation and the CI gate

```bash
python "${CLAUDE_SKILL_DIR}/scripts/extraction-eval.py" gold.jsonl pred.jsonl --schema schema.json
python "${CLAUDE_SKILL_DIR}/scripts/extraction-eval.py" gold.jsonl pred.jsonl --schema schema.json --normalize vendor=case,space --normalize issued=date --min-f1 0.9 --min-f1 total=0.98 --min-valid 0.99 --min-record-accuracy 0.8 --min-grounded 1 --require-evidence --redact --strict --json
python "${CLAUDE_SKILL_DIR}/scripts/extraction-eval.py" gold.jsonl pred.jsonl --schema schema.json --per-record candidate.jsonl
python "${CLAUDE_SKILL_DIR}/scripts/extraction-eval.py" --self-test
```

## Gold set

- Real inputs, sampled across every source type, layout, language and vendor you serve; synthetic cases only for rare shapes, and labelled as synthetic.
- Every field has stated cases and unstated cases (`null`), and list fields have empty, single and many-item cases. A field with no stated value in the gold set cannot be scored: the evaluator fails a gate on it.
- Hard cases on purpose: two candidate values (an invoice and its credit note), values split across lines or pages, noisy OCR, unusual number and date spellings, right-to-left scripts.
- Size by the gap you gate on: with n stated values for a field, one error moves its recall by 1/n. Pick n so that one error is smaller than the margin you care about.
- Two people label a sample independently; compare field by field after normalisation, settle disagreements in the labelling guide, and use Cohen's kappa for categorical fields (`judge-calibration`).
- Freeze the gold set, pin it to the schema version, and change it only in a reviewed commit that says why. Review corrections enter it as new cases, never as silent edits.

## Input files

All three files are UTF-8 (a byte-order mark is accepted). The two JSONL files hold one JSON object per line; blank lines are skipped. JSON is read strictly: numbers are exact decimals (so a 5,000-digit integer or `1e400` keeps its value), and `NaN`, `Infinity`, a number whose exponent is too large for Python's `decimal` type (such as `1e99999999999999999999`) and a key repeated in one object are refused. A predictions line is read the same way, so a `record` written with `NaN`, a repeated key or nesting deeper than the JSON reader allows stops the run with exit 2: write prediction lines with `json.dumps(..., allow_nan=False)`, or put the reply text in `raw`, where a parse failure is an `EXT-03` finding.

| File | Keys | Rules |
| --- | --- | --- |
| gold | `id`, `record`, optional `source` | `id` is a non-empty string or a whole number of at most 100,000 digits (`41`, `41.0`, `4.1e1` and `"41"` name one record, and so do `1e2` and `"100"`, and `0`, `-0` and `-0.0`) and appears once; `record` is an object; `source`, when present, is the text the record came from (a string) |
| predictions | `id`, exactly one of `record` or `raw`, optional `evidence` | `record` is the parsed output (any JSON value; `null` for a failed call); `raw` is the reply text, parsed here; `evidence` maps a field name to a quote or a list of quotes |

Keys not in this table are not read and are named under "Not checked". Exit 2 with one line: a missing, unreadable, empty or non-UTF-8 file, a line that is not one JSON object, a bad or repeated `id`, a gold `record` that is not an object, a prediction with both or neither of `record` and `raw`, a `raw` that is not a string, and a gold record or schema nested too deeply to evaluate. Once its line is read, what a model wrote (inside `record`, `raw` and `evidence`) is judged by the checks, never refused: a prediction that nests arrays and objects more than 100 levels deep (the record itself is level 1) is an `EXT-03` finding scored as an empty record, and evidence nested that deep is an `EXT-08` finding with no quote read.

## Schema subset

The root is an object schema (`"type": "object"`) with at least one property; every top-level property is a scored field. Keywords read: `type` (one name or a list of `string`, `number`, `integer`, `boolean`, `null`, `array`, `object`), `enum`, `const`, `anyOf`, `$ref` to `#/$defs/<name>`, `properties`, `required` (names that `properties` defines), `additionalProperties` (`true` or `false`; absent means `true`), `items` (one schema), `minimum`, `maximum`, `minLength`, `maxLength`, `minItems`, `maxItems`, and `format`. Annotations are allowed and ignored: `title`, `description`, `default`, `examples`, `$comment`, `deprecated`, `readOnly`, `writeOnly`, and `$schema`, `$id`, `$defs` at the root. Any other keyword (for example `pattern`, `oneOf`, `prefixItems`, `exclusiveMinimum`) stops the run with exit 2, so no constraint is silently ignored; a `$ref` chain that returns to itself without reading the value stops it too.

Semantics follow JSON Schema 2020-12: `integer` is a number with a zero fractional part (`1200.0` is an integer); `true` is not a number; numbers are equal by value (`1` equals `1.0`); `required` checks presence, not a non-null value. `format` `date` (RFC 3339 `full-date`, year `0000` included) and `date-time` (RFC 3339, offset required, offset hour 00–23 and minute 00–59) are checked; any other format is an annotation, listed under "Not checked".

## Scoring

- Each gold record is paired with the prediction of the same `id`. A missing, unparsed or schema-invalid prediction is scored as an empty record: every field absent.
- A field has one of three states in each record: a value, `null`, or absent. Without rules, values are compared with JSON equality.
- Scalar field: equal values are one true positive (TP). A different value is one false positive (FP) and one false negative (FN). Gold value against empty (`null` or absent) is one FN; empty against a predicted value is one FP.
- List field (both sides arrays): items are matched as a multiset after the rules, ignoring order; TP is the size of the multiset intersection, FP the extra predicted items, FN the missed gold items. `[]` is a value, not `null`.
- Nested objects and arrays of objects are compared as whole values (an object item matches only when every key matches); rules do not reach inside them. To score a nested field by itself, flatten it into its own field in the schema, the gold file and the predictions, and keep the whole-value field too, so record accuracy still needs every item right. For invoice line items, `"line_items": [{"sku": "A1", "amount": 5}, {"sku": "B2", "amount": 7}]` gets the sibling fields `"line_item_skus": ["A1", "B2"]` and `"line_item_amounts": [5, 7]`; each is matched as a multiset, so one wrong amount is one FP and one FN in `line_item_amounts` and leaves `line_item_skus` correct.
- `null` against absent adds no TP, FP or FN but makes the field wrong for that record and is counted as a null/absent mismatch.
- Per field: precision TP/(TP+FP), recall TP/(TP+FN), F1 2TP/(2TP+FP+FN); each is `n/a` when its denominator is 0. A field is correct in a record when both states match and, for values, they are equal after the rules (equal multisets for lists).
- Record accuracy: the share of gold records whose prediction is schema-valid and has every field correct. Schema-valid rate: valid predictions over gold records.

## Normalisation rules (`--normalize FIELD=RULE[,RULE]`)

Declared per field before the run, applied to string values and to string items of list fields, always in this order whatever order they are listed in:

| Rule | Effect |
| --- | --- |
| `unicode` | Unicode NFC form, then every format character (category Cf, such as U+200F RIGHT-TO-LEFT MARK) removed |
| `space` | trims and collapses each run of whitespace (Python's `str.split` reading) to one space |
| `case` | `str.casefold()` |
| `date` | an ISO 8601 calendar date, `2026-03-05` or `20260305`, becomes `2026-03-05`; an RFC 3339 date-time becomes its UTC instant with every fraction digit kept and trailing zeros dropped (`+02:00` and `Z` forms of one moment are equal); a date-time with no offset is read as a local time and never converted; anything else, an impossible date, an offset outside 00:00–23:59 and a date-time in year `0000` included, stays as written |
| `number` | a string of an optional sign (`+`, `-`, U+2212), digits with optional comma thousands groups of exactly three, and an optional `.` fraction becomes that number, equal to a JSON number of the same value; `1.200,5` and `12,00` stay strings, because a decimal comma is never guessed |

## Checks

| Id | Severity | Rule |
| --- | --- | --- |
| `EXT-01` | FAIL | every gold record is valid against the schema |
| `EXT-02` | FAIL / WARN | every gold id has a prediction (FAIL); a prediction id with no gold record is not scored (WARN) |
| `EXT-03` | WARN per record | the prediction is one JSON object: `raw` parses, `record` is an object, not `null`, nested at most 100 levels deep |
| `EXT-04` | WARN per violation | the prediction is valid against the schema |
| `EXT-05` | FAIL | schema-valid rate is at least `--min-valid` (house default 1.0: a pipeline loads only valid records) |
| `EXT-06` | FAIL / WARN | each field's F1 is at least `--min-f1` (FAIL; `--min-f1 RATE` sets every field, `--min-f1 FIELD=RATE` overrides it for one field; a gated field with no stated value anywhere fails, because its F1 is undefined); each field with null/absent mismatches (WARN) |
| `EXT-07` | FAIL | record accuracy is at least `--min-record-accuracy` |
| `EXT-08` | FAIL / WARN / SKIP | each quote, after both sides are put in Unicode NFC form and whitespace is collapsed (format characters such as U+200F stay exact), occurs in the gold `source` (WARN per quote; an empty quote or one that is not a string counts as not found); the grounded rate is at least `--min-grounded` (FAIL; house default 1.0 once a quote is checked; an explicit `--min-grounded` with no quote checked fails); evidence that is not an object, nests more than 100 levels deep or names a field the schema lacks (WARN); evidence on a record whose gold row has no `source` is not checked (SKIP) |
| `EXT-09` | FAIL | with `--require-evidence`, every field a valid prediction states (not `null`, absent or `[]`) has at least one non-empty quote |

`--strict` also fails the run on any WARN, so it fails on every invalid prediction, ungrounded quote and null/absent mismatch whatever the rate gates say. `--per-record FILE` writes one `{"id": ..., "correct": true|false}` line per gold record (correct as in record accuracy), the per-row input of `evals-and-testing`'s paired comparison. It is written to a new file in the same folder and then moved over FILE, so a failed write leaves an older FILE whole; on POSIX systems such as macOS and Linux the new FILE keeps the permission bits of the file it replaces, and a FILE that did not exist gets 0666 less the umask, as a plain write would; a FILE that is the gold, predictions or schema file (by path or as the same file on disk) or a folder stops the run with exit 2 before anything is read.

## Output and exit codes

Text output: one line per finding (`FAIL  EXT-06  pred.jsonl  field 'total': F1 0.9412 is below 0.98`), a table of TP, FP, FN, precision, recall, F1 and null/absent mismatches per field, a totals line, the "Not checked" lines and `N failed, N warnings, N skipped.` `--json` prints the `gold`, `pred` and `schema` paths, `records`, `predictions`, `valid`, `valid_rate`, `records_correct`, `record_accuracy`, `quotes_checked`, `quotes_grounded`, `grounded_rate`, `records_without_source`, `fields`, `findings` (id, severity, file, line, message, evidence, remediation), `failed`, `warnings`, `skipped` and `not_checked`.

Findings quote up to 60 characters of gold and predicted values and of evidence quotes, in the text output and in the `message` and `evidence` of `--json`. With `--redact`, each shown value or quote is replaced by its JSON type and size (`<string, 10 chars>`, `<array, 3 items>`, `<object, 2 keys>`, `<number>`); ids, field names and key names are still shown.

| Exit | Meaning |
| --- | --- |
| `0` | no failing check |
| `1` | a check failed, or with `--strict` a warning was raised |
| `2` | bad usage, an unusable input file, a schema outside the subset, a `--per-record` file that is an input, a folder or unwritable, or an internal error: one line on stderr, no traceback |

`--self-test` runs built-in good and planted-fault cases and prints one count line.

## In CI

- Commit the gold set, the schema and the gate command together. Set every threshold before the first run of a change and never lower one in the same pull request that needs it lowered.
- Gate the fields that cost money or trust when wrong (amounts, identifiers, dates) with their own `--min-f1`, the rest with one shared value; keep `--min-valid` and the grounding gate at their house defaults for release runs.
- Add `--redact` when build logs are read by more people than the gold set: without it, findings copy value and quote excerpts into the log.
- To decide whether a new prompt, schema or model is better, write `--per-record` files for the old and the new run on the same gold set and compare them with `evals-and-testing` (paired, exact McNemar); a higher F1 on one run is not that answer.

## Not checked by the script

Whether a quote supports its value; whether the gold labels are right and complete; whether a normalisation rule hides a real error (declare rules before the run and review them like code); fields nested inside objects beyond whole-value equality; formats other than `date` and `date-time`; regular-expression `pattern`; and whether the predictions come from the pipeline you ship.
