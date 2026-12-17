# Field-level extraction evaluation

This reference describes a manual evaluation protocol. No evaluator or CI gate is included in this directory edition.

## Gold set

- Sample real inputs across every source type, layout, language and vendor. Use synthetic cases only for rare shapes and label them as synthetic.
- Include stated and unstated (`null`) cases for every field. For lists, include empty, single-item and multi-item cases. A field without a stated value cannot be scored for recall.
- Include deliberate hard cases: competing candidate values, values split across lines or pages, noisy OCR, unusual number and date spellings, and right-to-left scripts.
- Choose set size from the margin you need to detect. If a field has `n` stated values, one error changes its recall by `1/n`.
- Have two people label a sample independently. Compare field by field after the declared normalization, resolve disagreements in a labeling guide, and use the judge-calibration skill for categorical agreement.
- Freeze the gold set and pin it to the schema version. Add corrections as new reviewed cases rather than silently editing prior labels.

## Input files

Keep all evaluation files as UTF-8. A leading byte-order mark may be accepted by the parser, but use one consistent convention.

| File | Keys | Requirements |
| --- | --- | --- |
| Gold JSONL | `id`, `record`, optional `source` | One JSON object per line. `id` is a non-empty string or whole number and appears once. `record` is an object. `source`, when present, is the source text. |
| Prediction JSONL | `id`, exactly one of `record` or `raw`, optional `evidence` | One object per line. `record` is parsed output; `raw` is reply text to parse. `evidence` maps a field name to a quote or list of quotes. |
| Schema | JSON Schema object | The root is an object schema with at least one property. Each top-level property is a scored field. |

Reject missing, empty, unreadable or malformed files; duplicate ids or keys; duplicate prediction ids; non-object gold records; predictions with both or neither `record` and `raw`; and an invalid schema. Do not silently drop malformed rows.

## Schema subset

Use the subset supported by the production validator: `type`, `enum`, `const`, `anyOf`, local `$ref` under `$defs`, `properties`, `required`, `additionalProperties`, `items`, numeric and length limits, item-count limits, and `format` `date` or `date-time`. Reject unsupported keywords instead of silently ignoring them. Document any narrower subset used by the production system.

For JSON semantics, `integer` means a number with no fractional part; booleans are not numbers; numbers compare by value; and `required` checks presence, not non-nullness. A date-time must include an offset if the application requires UTC comparison. Review date-time and number parsing for invalid values and extreme sizes.

## Scoring

- Pair each gold record with the prediction having the same id. A missing, unparsed or schema-invalid prediction counts as an empty record for field scoring.
- For scalar values, exact normalized equality is a true positive. A different value is one false positive and one false negative. A gold value against empty is a false negative; an empty gold value against a predicted value is a false positive.
- For lists, match items as multisets after normalization; ignore order. `[]` is a value, not `null`.
- Compare nested objects and arrays of objects as whole values unless the schema exposes their fields separately. State this limitation.
- A `null` versus absent mismatch has no TP, FP or FN but makes the field incorrect for that record.
- Per field, calculate precision `TP/(TP+FP)`, recall `TP/(TP+FN)` and F1 `2TP/(2TP+FP+FN)`. Mark a metric undefined when its denominator is zero.
- Record accuracy is the share of gold records whose prediction is schema-valid and has every field correct. Schema-valid rate is valid predictions divided by gold records.

## Normalization and evidence

Declare normalization rules per field before evaluation. Apply them in a fixed order to strings and string list items. Common rules include Unicode NFC, whitespace trimming/collapse, case folding, unambiguous ISO date normalization and carefully specified number parsing. Do not guess locale-specific decimal or thousands separators.

For evidence, compare each quote with the corresponding source text after the declared normalization. A quote must occur in the source; also have a human check that it supports the extracted value. State what happens when source text is missing, a quote is empty, the field is unknown, or a quote cannot be found.

## Release gate and limitations

- Set per-field F1, record-accuracy, schema-valid-rate and grounding thresholds before the first run. Keep critical fields such as amounts, identifiers and dates on explicit gates.
- A missing prediction, invalid schema, ungrounded quote or `null`/absent mismatch must not be hidden by a high aggregate score. Review every warning and skipped row.
- Redact values and quotes in reports when readers do not have access to the gold data.
- For a model, prompt or schema comparison, run both versions on the same frozen cases and compare per-record outcomes with the paired method in `evals-and-testing`.
- Report the number of cases, split, source coverage, schema and prompt/model versions, thresholds, missing cases and all limitations.

This protocol cannot prove that gold labels are correct or complete, that a quote supports its value, that normalization is harmless, that nested structures were scored field by field, or that evaluated predictions came from the pipeline that will ship. Verify those separately.
