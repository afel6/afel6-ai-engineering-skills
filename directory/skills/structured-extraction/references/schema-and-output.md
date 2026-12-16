# Schema design, constrained output and bounded repair

Sources are named by title. Their links, and what was read, are in `source notes in the full repository` at the root of the afel6-ai-engineering-skills repository this skill comes from; that file is not installed with the skill.

## The schema is the contract

- Keep one record schema file. The request to the model wraps a copy of it in code with an evidence list (below), the validator reads it, and the evaluator reads it with `--schema`. A field changes in that file first, with a new schema version, and the gold set is relabelled for it.
- Every field gets a type, a canonical form and a one-line `description` that says what counts as stated. Models read descriptions; reviewers and labellers read them too.

| Field kind | Write it as | Not as |
| --- | --- | --- |
| Date | string, RFC 3339 `full-date` (`2026-03-05`) | `"5 March"`, `"03/05/26"` |
| Instant | string, RFC 3339 `date-time` with an offset | a local time with no zone |
| Money | number plus a `currency` field of ISO 4217 codes | `"€1,200.50"` in one string |
| Quantity | number plus a `unit` field (closed enum) | `"12 kg"` |
| Category | closed `enum` | free text you map later |
| Identifier | string, as printed (keep leading zeros) | number |
| Several values | array, one item per value | a comma-separated string |

- Numbers that must keep every digit (money, identifiers) are parsed from the reply text with an exact decimal type, never a binary float: `json.loads(text, parse_float=Decimal)` in Python.
- Enums are closed. Add an `other` value only when a person handles `other`; otherwise an unknown category is `null` and goes to review.

## Null, absent and required

JSON Schema 2020-12 keeps these apart: `required` checks only that a key is present, so `null` satisfies it, and `"type": ["string", "null"]` is what allows `null`. So there are three states per field: a value, `null`, and absent.

- The default here: every field is `required` and may be `null`, and `null` means "the source does not state it". An absent key is then a broken output, which validation catches. This shape also suits providers that want every field required (OpenAI's strict mode) and keeps optional parameters, which Anthropic caps, at zero.
- On Claude the default has a limit: a nullable field is a type list (`"type": ["string", "null"]`), and type lists count toward the 16 union-typed parameters a request allows, across every strict schema in it (below). For a record with more than 16 nullable fields, split it across requests (header fields in one, line items in another), or make the low-value fields optional and non-nullable instead: left out of `required` and typed `"type": "string"` with no `"null"` (24 optional parameters allowed). An optional field that keeps `"null"` in its type still counts toward the 16, because the limit counts every type list and `anyOf`, required or not. Absent then means "not stated", written in each such field's description, and the gold set labels it the same way.
- If your schema lets keys be omitted, write what absence means in each field's description, and label the gold set with the same meaning. The evaluator scores null and absent as different states and reports every mismatch.
- Parsing with Pydantic: a field with a default of `None` turns "absent" and `null` into the same `None`. Pydantic's `model_fields_set` names the fields that were set explicitly; or validate the raw JSON first.

## Getting schema-shaped output from Claude

Send the schema as `output_config.format` with `type: "json_schema"` (the older `output_format` parameter is deprecated), or pass a Pydantic model to the Python SDK's `messages.parse()`, which sends it the same way. Mark tools whose inputs must match a schema with `strict: true`. Model ids, parameters and SDK calls change: before writing the request, load the `claude-api` skill if it is installed, for current model ids, `output_config.format` and `tool_choice` rules, or check the provider's current docs.

The schema file keeps every constraint the validator and the evaluator check. The request sends a copy without the constraints the API refuses, with the file's `$defs` moved to the root of the request schema, where `#/$defs/...` references resolve:

```python
import json
from decimal import Decimal

import anthropic

REFUSED = {"minimum", "maximum", "minLength", "maxLength", "maxItems"}   # a 400 from the API
FORMATS = {"date-time", "time", "date", "duration", "email", "hostname", "uri", "ipv4", "ipv6", "uuid"}


def for_request(node):
    """A copy of a schema node in the form the API takes; the file keeps every constraint."""
    out = {k: v for k, v in node.items() if k not in REFUSED and not (k == "minItems" and v > 1)
           and not (k == "format" and v not in FORMATS)}
    if any(isinstance(v, (dict, list)) for v in [*out.get("enum", []), out.get("const")]):
        raise ValueError("the API takes only strings, numbers, booleans and null in enum and const")
    if "anyOf" in out and ("type" in out or "properties" in out):
        raise ValueError("the API refuses anyOf beside type or properties in one schema object")
    kinds = out["type"] if isinstance(out.get("type"), list) else [out.get("type")]
    if "object" in kinds or "properties" in out:
        out["additionalProperties"] = False          # the only value the API takes, on every object
    for key in ("properties", "$defs"):
        if key in out:
            out[key] = {name: for_request(sub) for name, sub in out[key].items()}
    if "items" in out:
        out["items"] = for_request(out["items"])
    if "anyOf" in out:
        out["anyOf"] = [for_request(sub) for sub in out["anyOf"]]
    return out


with open("invoice.schema.json", encoding="utf-8") as handle:
    RECORD = json.load(handle)                     # the file the evaluator reads
SENT = for_request(RECORD)
REQUEST = {
    "type": "object",
    "$defs": SENT.get("$defs", {}),               # "#/$defs/..." resolves from this root
    "properties": {
        "record": {k: v for k, v in SENT.items() if k not in ("$defs", "$schema", "$id")},
        "evidence": {"type": "array", "items": {
            "type": "object",
            "properties": {"field": {"type": "string", "enum": list(RECORD["properties"])},
                           "quote": {"type": "string"}},
            "required": ["field", "quote"], "additionalProperties": False}},
    },
    "required": ["record", "evidence"], "additionalProperties": False,
}

client = anthropic.Anthropic()
response = client.messages.create(
    model="claude-opus-5-5",
    max_tokens=16000,
    system="Extract the invoice. Use null for a field the text does not state. "
           "For each non-null field add an evidence item with a short verbatim quote.",
    messages=[{"role": "user", "content": document_text}],
    output_config={
        "effort": "high",                          # Opus 5.5 defaults to medium: choose it, then measure it on the gold set
        "format": {"type": "json_schema", "schema": REQUEST},
    },
)
if response.stop_reason != "end_turn":             # refusal or max_tokens: the shape may not hold
    send_to_review(doc_id, reason=response.stop_reason)
else:
    out = json.loads(next(b.text for b in response.content if b.type == "text"), parse_float=Decimal)
```

- `for_request()` drops what the API refuses (numeric, length and item-count constraints, and a `format` outside the ten it supports), sets `additionalProperties: false` on every object, because the API takes no other value (so keys the file allows beyond `properties` never come back), and raises on what it cannot turn into an accepted form: an `enum` or `const` holding an object or array, and `anyOf` beside `type` or `properties`. It does not detect a recursive `$ref` or count the per-request limits below; the API refuses those.
- Validate `out["record"]` against the full schema file (the section on validation below), so the constraints the request left out still hold. Passing a Pydantic model to `messages.parse()` instead lets the SDK make the same reduced copy and validate the reply against the full model.
- The evidence is a list of `{field, quote}` items, not a map: Anthropic's docs say a map type lists no keys, so the API can only return `{}` for it. Turn the list into the evaluator's `evidence` object (`field` to a list of quotes) when you write the prediction line.
- Do not prefill the assistant turn (the structured outputs docs list prefilling as incompatible with JSON outputs, and current Claude 5.x models reject it) and do not force `tool_choice` to `any` or `tool` to get JSON: Anthropic's Define tools docs, under "Forcing tool use", list the models that reject it with a 400 (Claude Opus 5.5 and Sonnet 5.5 among them) and reject it with manual extended thinking on any model. Use `output_config.format`.
- Claude's Citations feature returns a 400 together with `output_config.format`; see `provenance-and-review.md` for the two ways round it.

### Limits of Claude's structured outputs (Anthropic docs, read December 2026)

- Supported: the basic types, `enum` and `const` of scalars, `anyOf`, `allOf` within limits, local `$ref` and `$defs`, `required`, `additionalProperties: false` (required on every object), the formats `date-time`, `time`, `date`, `duration`, `email`, `hostname`, `uri`, `ipv4`, `ipv6`, `uuid`, `minItems` of 0 or 1, simple `pattern` expressions.
- Not supported: recursive schemas, `oneOf`, `not`, `anyOf` in the same schema object as `type` or `properties`, external `$ref`, numeric constraints (`minimum`, `maximum`, `multipleOf`), string length constraints, other array constraints, `additionalProperties` other than `false`. An unsupported feature returns a 400; the Python and TypeScript SDK helpers instead remove such constraints, note them in the description and validate the response against the original schema.
- Per request: at most 20 strict tools, 24 optional parameters and 16 parameters with union types (`anyOf` or a type list, so every nullable field) across all strict schemas, plus internal grammar-size limits ("Schema is too complex for compilation") and a 180-second compilation timeout. Compiled grammars are cached for 24 hours from last use.
- Output order: required properties first, then optional ones, each in schema order. Read fields by name.
- Not guaranteed: a `refusal` or `max_tokens` stop may break the schema, and string `enum` and `const` values may differ in capitalisation. Compare enum values without regard to case before validating, and never use two enum values that differ only in case.
- A property that asks for step-by-step reasoning can draw a `reasoning_extraction` refusal; ask for a short justification field instead, or none.

### Other providers and open-weight models

- OpenAI Structured Outputs (`text.format` with `type: "json_schema"` and `strict: true` in the Responses API) supports a subset of JSON Schema: the root must be an object, not `anyOf`; every field must be `required`, with an optional field written as a union with `null`; `additionalProperties: false` on every object; up to 5,000 object properties and 10 levels of nesting; `allOf`, `not`, `if`/`then`/`else` and `dependentRequired` are not supported. A refusal comes back in a `refusal` field and need not follow the schema. JSON mode gives valid JSON but not schema adherence.
- Open-weight models can be constrained during decoding: Outlines turns a regular expression or a context-free grammar into a finite-state index over the model's vocabulary and masks tokens that would leave it (Willard and Louf, "Efficient Guided Generation for Large Language Models", arXiv:2307.09702).
- Constrained decoding guarantees the shape. It cannot make a value true, and a tight grammar can force a value where the text has none: keep `null` allowed.

## Validate in code, then repair a bounded number of times

1. Parse the text with an exact decimal type. Validate against the full schema, the constraints the provider dropped included (Pydantic `model_validate_json` raises one `ValidationError` that lists every failing location).
2. Check business rules: line items sum to the total, end date after start date, currency in the allowed list, a value in its known range.
3. On failure, send the errors back with the failed output and ask for a corrected record (the re-ask pattern of the instructor library). Append the model's whole reply, thinking blocks included, before the follow-up message.
4. Stop after a fixed number of repairs (house default 2, configurable) and route the record to review with the last errors. Never loop until it passes, never repair by deleting a field, and never accept a record with a business-rule failure.
5. Log first-pass validity, validity after repair and the repair count per record; a rise in repairs is a regression even when the final valid rate holds.
