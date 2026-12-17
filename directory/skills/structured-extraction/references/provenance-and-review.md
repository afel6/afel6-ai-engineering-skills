# Provenance, emails and transcripts, review routing, long documents and personal data

## A quote behind every value

- Ask for evidence beside the record: for each non-null field, the shortest verbatim span of the source that states the value; for a list field, one quote per item. A quote is copied, never paraphrased, and comes from the text the model was given (the OCR or layout text, not the original scan).
- Grounding check, in code: put both sides in Unicode NFC form (so a decomposed "ü" matches a composed one) and collapse runs of whitespace to one space, then require the quote to occur in the source. Case, format characters such as U+200F and every other character stay exact. This is what `EXT-08` of the evaluator does; run the same check in production and send a value whose quote is missing or not found to review.
- A grounded quote does not prove the value: a model can quote the right sentence and still copy the wrong number. Where it is cheap, check by rule that the value can be read from its quote (the normalised string occurs in it, the parsed number or date equals it); the rest is a review sample.
- A value the model computed (a sum, a converted unit, a date worked out from "net 30") has no single quote. Say so in the field's description, quote its inputs, and check the computation in code.
- If you store character offsets instead of quotes, record the unit: Python indexes strings by code point, JavaScript by UTF-16 code unit, so the same offsets point at different text once a character outside the Basic Multilingual Plane appears. A quote is portable; store it beside any offsets.

### Claude's Citations feature

Citations and `output_config.format` cannot be combined: the API returns a 400. Two ways to get a citation per value:

- Carry quotes in the schema (the evidence list in `schema-and-output.md`) and check them in code.
- Or turn citations on for the document and ask for one line per field in the form `field: value`, then parse the lines in code. Anthropic's citations docs say a prompt that asks for only JSON can return few or no citations, and that `cited_text` does not count toward output tokens. The parsed lines still go through the same schema validation.

## Emails and transcripts

- Emails: mark quoted reply history, forwarded headers and the signature block before extraction (or tell the model where they start), and take no value from them unless the field asks for it: a quoted older order or a signature phone number is a false source.
- Transcripts: keep the speaker and the turn id with each quote, so a value said by the wrong party is caught, and let a quote cross turns only when the field says so.
- Speech recognition errors: route on low word confidence behind a value (next section), and check numbers and names against reference lists where you have them.

## Confidence and routing to a person

Route on signals you can check, and record which signal sent each record:

| Signal | Action |
| --- | --- |
| Invalid after the last repair | review, with the validator's errors |
| Quote missing or not found in the source | review that value |
| Business-rule failure (sums, ranges, date order) | review |
| Two runs or two models disagree on a field | review that field |
| `stop_reason` is `refusal` or `max_tokens` | review the record, or split the input and rerun |
| Low OCR or speech-recognition confidence on the span behind a value | review that value |
| A value never seen before for a closed-world field (new vendor, new code) | review once, then add it to the reference list |

- A confidence number the model writes about itself is not a probability until you have measured it: bucket gold-set records by the stated confidence and compare each bucket's accuracy. Route on it only when higher buckets are measurably more accurate on your data.
- If an LLM judge decides whether a value follows from its quote, calibrate it against human labels first (`judge-calibration`).
- The review screen shows the value, the highlighted source span and the reason it was routed. The reviewer accepts, corrects or rejects; the correction is logged with who and when, and goes into the gold set as a new labelled case.
- Records that were not routed are sampled at random for review, so the auto-accept path has a measured error rate too.

## Long documents: split, extract, merge

- Prefer one pass when the document fits the model's context window: every merge rule is one more place to get a value wrong. Split when it does not fit, or when the document holds many independent records (a statement with hundreds of transactions).
- Split on the section, page and table boundaries the layout step found (`document-ingestion-and-ocr`), with an overlap so a record cut by a boundary appears whole in one chunk. Never split inside a table row.
- Run the same schema on each chunk and keep the chunk id with every value and quote.
- Merge with written rules, tested like code:
  - Records: a key per record (for example invoice number plus vendor, normalised the way the evaluator would). Records with the same key are one record.
  - List fields: the union of the chunks' items, duplicates removed by item key.
  - Single-valued fields: equal after normalisation, keep one; different, send the field to review. Never let the last chunk, the first chunk or the longest value win silently.
  - Document-level fields (issue date, parties) come from the chunk that holds the header or signature block, named by the layout step, not from a vote.
- Evaluate the merged records, not the chunks: the gold set holds one record per real-world entity, and merge bugs show up as duplicates (false positives) and lost items (false negatives).

## Personal data

- Extract only the fields a stated purpose needs. A field "in case it is useful" is personal data you must then protect, retain and delete.
- Mask personal data in logs, traces and dashboards (`otel-genai-tracing`: content capture off by default), and in review screens for reviewers who do not need it.
- Keep personal data out of the schema: no names, addresses or identifiers in property names, `enum`, `const` or `pattern`. Anthropic's structured outputs docs say compiled schemas are cached apart from prompts and responses, and that PHI must not appear in schema definitions.
- The gold set is production data: store it under the same access rules, or redact it consistently (the same person gets the same placeholder in source text, gold record and quotes, so grounding still works). Test the pipeline with synthetic personal data before real data reaches it.
- Set a retention period for sources, predictions and review logs, and delete on schedule; a deletion request covers the gold set too.
