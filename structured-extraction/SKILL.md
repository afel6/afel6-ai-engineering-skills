---
name: structured-extraction
description: "Use when an LLM extracts typed fields from text, emails, transcripts or OCR output: schema-first design, null vs absent, structured outputs and their limits, bounded repair, a source quote per field, review routing, chunk merging, field-level F1 in CI. Not for PDF layout or OCR (document-ingestion-and-ocr), A/B significance (evals-and-testing) or writes to live state (deterministic-agent-harness)."
---

# Structured Extraction

Turn unstructured input into records a program can load: one schema, output constrained to it, validation with a capped repair loop, a verbatim quote behind every value, a review queue for what fails, and a field-by-field evaluation that gates each change in CI. The input here is already text; layout parsing and OCR come first, in `document-ingestion-and-ocr`. Depth is in `references/schema-and-output.md`, `references/provenance-and-review.md` and `references/evaluation.md`.

Neighbours: loading extracted records, idempotent upserts and dedupe keys across documents belong to `data-pipelines`; citation faithfulness of a RAG answer belongs to `rag-quality`. Field values, a quote per field and field-level F1 stay here.

## 1. Write the schema before the prompt

- One JSON Schema file for the record is the contract: the request to the model wraps a copy of it with an evidence list (minus the constraints the provider refuses), and the validator and the evaluator read it as it is. Version it; a gold set names the schema version it was labelled against.
- Give each field one type and one canonical form, written in its `description`: dates as RFC 3339 `full-date` strings, money as a number plus a currency-code field, a quantity as a number plus a unit field (never `"12 kg"` in a number), closed `enum` lists for categories.
- Decide null against absent once, and write it down. The default here: every field is `required`, and `null` means "the source does not state it". Then an absent key is a broken output, not an answer. A schema that lets keys be omitted must say what absence means, and the gold set must use the same meaning.
- Keep optional and union-typed fields few: providers cap them, and each one is a state the gold set must cover. On Claude every nullable field (`"type": [X, "null"]`) counts toward the 16 union-typed parameters a request allows; past 16, split the record across requests, or make low-value fields optional and non-nullable (left out of `required`, `"type": "string"` with no `"null"`; 24 optional allowed) and write that absent means "not stated". An optional field that keeps `"null"` still counts toward the 16.

## 2. Get schema-shaped output

- Claude: load the `claude-api` skill first if it is installed, for current model ids, `output_config.format` and `tool_choice` rules. Send the schema as `output_config.format` with `type: "json_schema"`, or pass a Pydantic model to the SDK's `messages.parse()`; use `strict: true` on tools whose inputs must match a schema. Do not prefill the assistant turn or force `tool_choice` (`any` or `tool`) to get JSON: prefill is incompatible with JSON outputs and is rejected by current Claude 5.x models, and forced tool choice is rejected by the newest of them.
- Know the limits (Anthropic structured outputs docs, December 2026): no recursive schemas, `oneOf` or `not`; the API rejects numeric, string-length and most array constraints with a 400, and the SDK helpers strip them, so send a copy without them and validate them yourself; `additionalProperties` must be `false`; a request allows at most 20 strict tools, 24 optional parameters and 16 union-typed parameters (a type list such as `["string", "null"]` counts).
- Constrained decoding fixes the shape, not the truth. A `refusal` or `max_tokens` stop can break the schema, and enum casing is not guaranteed: check `stop_reason` first, then validate.
- Other providers differ: OpenAI's strict mode wants every field `required` (optional as a union with `null`) and a root object. Open-weight models can be constrained with Outlines, which compiles a regular expression or grammar into an index over the vocabulary (Willard and Louf, arXiv:2307.09702). Detail: `references/schema-and-output.md`.

## 3. Validate, then repair a bounded number of times

- Validate every output in code against the full schema, constraints the provider dropped included (for example Pydantic `model_validate_json`), plus business rules (totals add up, end date after start date).
- Repair by sending the validation errors back with the failed output, as instructor's re-ask does, at most twice (house default, configurable). Then route the record to review. Never loop until it passes, and never repair by deleting the field that failed.
- Report first-pass validity and validity after repair as two numbers, so a repair loop cannot hide a worse prompt.

## 4. Keep a quote behind every value

- Ask for an evidence list beside the record: for each non-null field, a short verbatim quote from the source (a list of `{field, quote}` items, because a map type comes back empty under Claude's structured outputs). Check in code that each quote occurs in the source text; a value whose quote is not there is ungrounded and goes to review.
- Emails and transcripts: values never come from quoted replies, forwarded headers or signatures unless the field asks for them, and a transcript quote keeps its speaker and turn (`references/provenance-and-review.md`).
- Claude's Citations feature cannot be combined with `output_config.format` (the API returns a 400). Either carry quotes in the schema, or use citations with one `field: value` line per field and parse the lines in code.
- A grounded quote is not a correct value: whether the value follows from its quote stays a human check (`references/provenance-and-review.md`).

## 5. Route uncertain records to a person

- Route on signals you can check: invalid after repair, an ungrounded or missing quote, a business-rule failure, two runs or two models that disagree, low OCR confidence upstream, a value outside its known range.
- A confidence score the model writes about itself is a field like any other: measure it against the gold set before routing on it.
- Show the reviewer the value beside its source span; each correction goes back into the gold set as a new labelled case.

## 6. Split long documents and merge the records

- Split on the section and page boundaries the layout step found, with overlap, and run the same schema on each chunk.
- Merge with written rules: a key per record (normalised), list fields as unions with duplicates removed by key, and a single-valued field whose chunks disagree sent to review, never "last chunk wins". Keep the chunk id and quote with each value.

## 7. Evaluate field by field and gate in CI

- Build the gold set from real inputs: every source type and layout, every field with stated and unstated cases, multi-value and conflicting cases, noisy OCR, every language you serve. Freeze it, pin it to the schema version, and have two people label a sample.
- Score each field: a wrong value is one false positive and one false negative; null and absent are separate states; list fields are matched as multisets. Report precision, recall and F1 per field, record accuracy and the schema-valid rate. Declare normalisation before the run.
- Gate pull requests on pre-registered thresholds with the evaluator below. To decide whether a new prompt or model beats the old one, write per-record results for both runs (`--per-record`) and compare them, paired, with `evals-and-testing`.

## 8. Handle personal data

- Extract only fields with a stated purpose; mask personal data in logs, traces and review screens that do not need it. The evaluator's findings quote value and quote excerpts; run it with `--redact` in CI, so a log shows only each value's type and length.
- Keep personal data out of the schema (names, `enum`, `const`, `pattern`): Anthropic caches compiled schemas apart from the prompt and says not to put PHI in them. Store the gold set under the same access rules as production data, or redact it.

## 9. Run the evaluator

```bash
python "${CLAUDE_SKILL_DIR}/scripts/extraction-eval.py" gold.jsonl pred.jsonl --schema schema.json
python "${CLAUDE_SKILL_DIR}/scripts/extraction-eval.py" gold.jsonl pred.jsonl --schema schema.json --normalize vendor=case,space --min-f1 0.9 --min-f1 total=0.98 --min-record-accuracy 0.8 --require-evidence --redact --json
python "${CLAUDE_SKILL_DIR}/scripts/extraction-eval.py" gold.jsonl pred.jsonl --schema schema.json --per-record candidate.jsonl
python "${CLAUDE_SKILL_DIR}/scripts/extraction-eval.py" --self-test
```

On Windows run `python` (or `py -3`); on macOS and Linux use `python3` where `python` is missing. Standard library only. The file formats, the schema subset and every rule are in `references/evaluation.md`. The checks (`EXT-01`–`EXT-09`):

- `EXT-01` every gold record is valid against the schema. `EXT-02` every gold id has one prediction.
- `EXT-03` each prediction parses as one JSON object. `EXT-04` it is valid against the schema; an invalid one is scored as an empty record. `EXT-05` the schema-valid rate meets `--min-valid` (house default 1.0).
- `EXT-06` per-field precision, recall and F1 with the declared `--normalize` rules, null against absent reported, gated by `--min-f1`. `EXT-07` record accuracy meets `--min-record-accuracy`.
- `EXT-08` each evidence quote occurs in the gold record's source text, gated by `--min-grounded` (house default 1.0 when quotes are given). `EXT-09` with `--require-evidence`, every stated value has a quote.

`--per-record` writes one `{"id", "correct"}` line per gold record for the paired comparison and refuses a path that is one of the inputs; `--strict` also fails the run on warnings; `--redact` hides values and quotes in findings.

Not checked by the script: whether a quote supports its value, whether the gold labels are right, whether the normalisation rules hide a real error, and fields nested in objects beyond whole-value equality. Exit `0`: no failing check. `1`: a check failed. `2`: bad usage, an unreadable, empty or malformed input, or a `--per-record` file that is an input or cannot be written, as one line on stderr with no traceback. A reply given as `raw` is judged, never refused, and a prediction nested more than 100 levels deep is an `EXT-03` finding.
