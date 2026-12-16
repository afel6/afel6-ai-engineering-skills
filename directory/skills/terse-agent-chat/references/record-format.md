# Record format for `optional reference in the full repository`

The checker reads one JSON file, the session record. It judges what is in the record. It cannot see the session behind it, so a record that leaves a part out is not checked on that part, and the run says so (`not checked` on the OK line, `not_checked` in `--json`).

## Minimal record

```json
{
  "mode": "working",
  "working_turns": [
    {"id": "T1", "text": "- decision: pin the parser to the stdlib json module\n- path: src/ingest/parse.py"},
    {"id": "T2", "text": "- blocker: UTF-8 BOM broke the first key\n- number: 213 passed in 4.812 s"}
  ],
  "required_items": {
    "decisions": ["pin the parser to the stdlib json module"],
    "blockers": ["UTF-8 BOM broke the first key"],
    "numbers": ["213 passed"]
  },
  "verified_numbers": [{"exact": "4.812 s"}]
}
```

## Fields

| Field | Required | Type | Rule | Meaning |
| --- | --- | --- | --- | --- |
| `mode` | no (default `working`) | `"working"` or `"end"` | `TAC-05` | `end` means the record must carry an explainer. |
| `working_turns` | yes | list of `{id, text}` | `TAC-01`, `TAC-04`, `TAC-09` | The agent's chat turns, oldest first. `id` is `T<number>`; `text` is the turn as sent. |
| `required_items` | yes | object | `TAC-02` | Lists `decisions`, `blockers`, `numbers` (all three required, may be empty) and optionally `errors`, `paths`, `tests`. Each item must appear verbatim in the working turns. Any other bucket name fails. |
| `verified_numbers` | no | list of `{exact, forbidden_rounded}` | `TAC-03` | `exact` is the value as the command, file or test run printed it. `forbidden_rounded` (optional list) names rounded forms that must not appear. |
| `expected_turn_ids` | no | list of strings | `TAC-04` | Turn ids that must still be in `working_turns`. |
| `previous_turns` | no | list of `{id, text}` | `TAC-04` | The turns as they stood at the last check. Each must still be present with the same text. |
| `deliverable_requested` | no | boolean | `TAC-05` | `true` only when the user asked for a document, report, handoff or explanation. |
| `end_artifact_text` | no | string | `TAC-05` | The explainer, inline. |
| `end_artifact_path` | no | string | `TAC-05` | Path of the explainer file (UTF-8), relative to the record file. Give this or `end_artifact_text`, not both. |
| `before_after` | no | object | `TAC-06` | `before_text`, `after_text` and the four reported counts `before_lines`, `before_words`, `after_lines`, `after_words` (whole numbers). |
| `handoff` | no | object | `TAC-07` | Exactly `Files Modified` (list of paths), `Decisions` (list), `Next Step` (string), `Blockers` (list). Field names are matched without regard to case; `files_modified` is accepted. |
| `previous_handoff` | no | object | `TAC-07` | The handoff before this one, same shape. |
| `reads` | no | list of objects | `TAC-08` | One entry per file read: `path`, `scope` (`range`, `grep`, `find` or `slice`), then `lines` for `range`/`slice` or `pattern` for `grep`/`find`; optional `turn`, and `changed: true` when the file changed since the last read. |
| `subagent_returns` | no | list of `{from, text}` | `TAC-09` | What a sub-agent or script handed back to the main chat. |

A top-level key that is not in this table is ignored with a `WARN` that names it (a misspelt field is a check that does not run). `--strict` turns every `WARN` into a failure.

## What each rule checks

- **`TAC-01` chat form.** Every judged line of a working turn is a bullet (`- ` or `* `). A bullet that is not nested under a labelled bullet starts with a label: `decision:`, `number:`, `path:`, `blocker:`, `next:`, `result:`, `error:` (plural forms too), or a handoff field (`Files Modified:`, `Decisions:`, `Next Step:`, `Blockers:`). The label may be bold (`**decision:**`) and may carry a short note in brackets (`decision (final):`). A bullet indented deeper than the labelled bullet above it needs no label. No filler from the closed lists in the script: openers such as `Sure,`, `Certainly.`, `Of course,`, `Got it.` at the start of a bullet; phrases such as `let me know`, `as mentioned earlier`, `I'll start`, `here is the` anywhere; the summing-up markers `in summary`, `to summarize`, `to recap`, `in conclusion` where they open a sentence or a bullet's text or stand before a comma, colon, dash or the end of the line (`totals differ in summary view` is not filler). At most `3` sentences and `40` words per bullet; the full stop of `e.g.`, `i.e.`, `etc.`, `vs.`, `cf.`, `approx.`, `incl.`, `excl.` does not end a sentence when lower-case text or a digit follows. A code fence that is never closed fails.
- **Verbatim text is never judged by `TAC-01`:** a fenced block (three or more backticks or tildes), an unfenced unified diff (read by its `@@ -a,b +c,d @@` headers), a Python traceback, a stack trace whose frames start with `at ` (JavaScript, Java, C#), and inside a bullet: inline code, quoted text, and any token that holds `/` or `\` (paths, URLs). A stack trace in another format must be fenced.
- **`TAC-02` preservation.** Every item of `required_items` appears verbatim in the working turns, and a number at either end of an item is not part of a longer number (`213 passed` is not found in `1213 passed`). An empty item or an unknown bucket fails.
- **`TAC-03` exact numbers.** Every `exact` value appears verbatim in the working turns (and in the explainer when there is one), not as part of a longer number (`0.874` is not found in `10.874`). No `forbidden_rounded` form appears. An `exact` value with decimals and a unit must not also appear with fewer decimals and the same unit (`4.812 s` as `4.81 s` or `4.8 s`). Two coarser forms are a `WARN` (a failure under `--strict`), because the same text can be a separate honest quantity: the whole number of a value with a unit (`212.7 ms` beside `213 ms` or `212 ms`), and fewer decimals of a value with no unit (`0.874` beside `0.87` or `0.9`). List the second quantity under `verified_numbers` when it is a measurement of its own and the warning goes. No number follows `~`, `about`, `approx`, `roughly`, `around`, `nearly`, `almost`, `close to`, `just under`, `just over`, `on the order of` or `in the region of`, and none is followed by `or so`, `-ish`, `give or take` or `more or less` (`~2.1.0`, a version range, is not a hedge). A bullet that states a percentage (`%`, `percent`, `per cent` or `pct`) together with a saving or gain word (`cut`, `saved`, `faster`, `fewer`, `reduced`, `improved`, `less` but not `less than`, ...) names a source type or a measurement on the same line: `independent`, `self-eval`, `vendor`, `provider`, `measured`, `local run`, `test run`, or inline code or a path.
- **`TAC-04` append-only record.** Ids are `T<number>`, strictly increasing, with no gap. Every id in `expected_turn_ids` is present. Every turn in `previous_turns` is still present with the same text. An explainer names every working turn id as a whole word.
- **`TAC-05` opt-in explainer.** A record with an explainer, or with `mode: "end"`, needs `deliverable_requested: true`. One explainer only. When present and requested, it must hold a fenced diagram (a code fence tagged `mermaid`, `ascii` or `text`) and a heading or `Label:` line for each of: walkthrough, architecture, models/tools (with a version such as `3.13.1` in that section), data, numbers. A file that is not UTF-8 fails.
- **`TAC-06` before/after.** The four reported counts are whole numbers and equal the counts of `before_text` and `after_text` (lines = `str.splitlines()`, words = runs of non-space characters). An `after_text` that is not shorter in words is a `WARN`.
- **`TAC-07` delta handoff.** The four fields, nothing else. `Files Modified` entries are paths. With `previous_handoff`, no decision is repeated from it; letter case, spacing, code ticks and end punctuation do not make a decision new.
- **`TAC-08` targeted reads.** Every read has a targeted `scope` and names its lines or pattern. The same path, scope and lines/pattern read twice fails unless the second entry has `changed: true`; paths are compared after `\` becomes `/` and `./` and `..` steps are resolved (`./src/a.py` is `src/a.py`).
- **`TAC-09` bulky output.** In a working turn: no fenced block or unfenced diff over `50` lines; no more than `2` per-test passing lines (`PASSED`, `... ok`, a check mark, `--- PASS:`, TAP `ok 1`, `PASS file`); no diff without an added or removed line; no more than `6` unchanged lines in a row in a diff. The same limits apply to each `subagent_returns` text as a whole.

## Not checked by the script, needs a human

- Whether code, a command or an error string was paraphrased or shortened, unless the original is listed in `required_items`.
- Whether a number that is not in `verified_numbers` came from a real run, and whether a bare percentage (no saving or gain word on the line) has a source.
- Filler that is not on the closed lists, and whether a labelled bullet says anything useful.
- The ceiling on chat-terseness claims (section 1 of the skill), the five-word note boundary, and whether the user's prompt was compressed.
- Cache hygiene (section 3 of the skill) and whether a harness or provider figure is reported as this skill's saving (section 5).
- Whether a second quantity that equals a rounded form of a verified number (`4.812 s` verified, a `4.8 s` budget elsewhere) is a rounding: the script reports it as one.
- Whether `reads`, `handoff`, `subagent_returns` and `previous_turns` are complete and true. The script checks what the record says, not what happened.
- Stack traces in formats other than Python and `at`-frames when they are not fenced: they are judged as chat and fail `TAC-01`.

## Output and exit codes

Text output is one line per finding: `FAIL  TAC-03  record.json:2  message`, then on success one line `terse-chat-check OK - <record> (TAC-01..TAC-09: no failing check; not in the record, so not checked: ...)`. `--json` prints `record`, `failed`, `warnings`, `not_checked`, `findings`.

| Exit | Meaning |
| --- | --- |
| `0` | No failing check. Warnings are printed. |
| `1` | At least one check failed (or a warning under `--strict`). |
| `2` | Bad usage, missing or unreadable file, a file that is not UTF-8, malformed JSON, or an internal error. One line on stderr, no traceback. |

`--measure <before.txt> <after.txt>` prints line and word counts of two files and their difference. `--self-test` runs one good record and one planted fault per rule (`9` of `9` must be caught).
