# Export format for `optional reference in the full repository`

The checker reads one graph export and, with `--eval`, one eval file. It judges the export, not the store behind it: a section the export leaves out is not checked, and the run says so (`not checked` on the OK line, `not_checked` in `--json`).

## The export

A file ending in `.jsonl` or `.ndjson` is read as JSON Lines; any other file as one JSON document. A UTF-8 byte-order mark is accepted.

JSON form: one object with the sections below. JSON Lines form: one object per line with a `kind` of `meta`, `chunk`, `entity`, `relation`, `community` or `summary` and the same fields as the JSON form; a `meta` line holds `graph_version`. Blank lines are skipped.

```json
{
  "graph_version": 2,
  "chunks": [{"id": "c1", "document": "d1"}, {"id": "c2", "document": "d1", "deleted": true}],
  "entities": [{"id": "e1", "name": "Acme Corp", "type": "organization",
                "source_chunks": ["c1"], "updated_at": 2}],
  "relations": [{"id": "r1", "source": "e2", "target": "e1", "type": "works_for",
                 "source_chunks": ["c1"]}],
  "communities": [{"id": "k0", "level": 0, "parent": null, "members": ["e1", "e2"], "updated_at": 2}],
  "summaries": [{"id": "s0", "community": "k0", "entities": ["e1"], "source_chunks": ["c1"],
                 "built_at": 2}]
}
```

| Section | Required fields | Optional fields |
| --- | --- | --- |
| `chunks` | `id` | `document`, `deleted` (boolean), `updated_at` |
| `entities` | `id`, `name`, `type`, `source_chunks` | `updated_at`, `distinct_from` (entity ids), `aliases` |
| `relations` | `id`, `source`, `target`, `source_chunks` | `type`, `updated_at` |
| `communities` | `id`, `level`, `members` | `parent` (null or absent at level 0), `updated_at` |
| `summaries` | `id`, `community`, `entities`, `source_chunks` | `built_at` |

- An id is a non-empty string or a whole number; `41` and `"41"` name one record. `true`, `1.0` and `""` are not ids.
- `level`, `graph_version`, `updated_at` and `built_at` are whole numbers of 0 or more; a boolean, a fraction, `NaN` or an infinite number is not.
- A list of ids is a JSON array of ids. Other fields (`description`, `text`, embeddings) are ignored.
- `chunks` and `entities` are required; an export with no entity has nothing to check and exits 2. A missing `relations`, `communities` or `summaries` section turns off the checks that need it.
- A top-level key outside this table, such as `relationships`, is a `GRG-01` warning: a misspelt section is a check that does not run.

## The eval file

A JSON array of questions, a JSON object `{"questions": [...]}`, or JSON Lines with one question per line:

```json
{"id": "q2", "scope": "global", "question": "What are the main themes?",
 "answers": {"graphrag": {"text": "...", "cited_summaries": ["s0"]},
             "vector-rag": {"text": "...", "cited_chunks": ["c3"]}}}
```

`scope` is exactly `local` or `global`. `answers` is optional; each key names a system, and each answer has `text` and at least one of `cited_chunks` and `cited_summaries`.

GraphRAG's own search cites records by short id, as in `[Data: Sources (15, 16), Reports (1), Entities (5, 7); Relationships (23); Claims (2, 7, 34, 46, 64, +more)]`. Map each id through the tables the search sent to the model, which its result keeps in `context_data` (`sources`, `reports`, `entities`, `relationships`, `claims`), each with the `id` column the model saw:

- **Sources** (local, basic and DRIFT search): a text unit, by the `id` column of `context_data["sources"]`. In local search that id is the text unit's row index in the `text_units` table as the query loaded it, not its `human_readable_id`: GraphRAG's query loader numbers text units by row. Put that text unit's `text_units.id` in `cited_chunks`.
- **Reports** (local and global search): the id is `community_reports.community`; put the `id` of that community's summary in `cited_summaries`.
- **Entities**, **Relationships**, **Claims**: the id is the table's `human_readable_id`; put that record's `text_unit_ids` (a claim's `text_unit_id`) in `cited_chunks`.
- Drop `+more`. The prompts allow at most five ids per reference and add `+more` when the model used more, so the list is partial: an answer is grounded in at least the records listed. DRIFT's `[Data: General Knowledge (href)]` names no record, and an answer that cites nothing else fails `GRG-10`.

## What each rule checks

- **`GRG-01` structure.** Every record is an object with its required fields of the right types; ids are unique within a section; a JSON Lines `kind` is one of the six. A record with a bad field is reported and the bad field is left out of the other checks.
- **`GRG-02` provenance.** Every entity and relation has at least one source chunk, and every chunk it cites exists and is not `deleted`.
- **`GRG-03` dangling relations.** `source` and `target` are existing entity ids.
- **`GRG-04` likely duplicates (warning).** Two entities share a type and a name after normalisation: NFKD; combining marks dropped after a Latin, Greek, Cyrillic, Arabic or Hebrew letter (accents, vowel points) and kept after any other, where they are part of the word (a Devanagari or Thai vowel sign); the Arabic tatweel dropped; NFKC; case-folded; every run of characters that are not letters, digits or marks read as one space. Names that differ only in symbols, such as `C`, `C++` and `C#`, therefore share a key: mark them `distinct_from`. NFKD also splits some letters that are distinct in their own alphabet into a base letter and a mark, so `й` and `и`, `ї` and `і`, `ё` and `е`, `ñ` and `n`, and `ö` and `o` share a key too: `Мой Банк` and `Мои Банк`, or `Peña` and `Pena`, are reported as likely duplicates, and under `--strict` that warning fails the run. Mark such a pair `distinct_from` when they are two entities. A pair is not reported when either side lists the other in `distinct_from`. A group of more than 50 such entities is reported once, without the pair test.
- **`GRG-05` membership.** Every member is an existing entity, no community is empty or lists a member twice, and no entity is a member of two communities on one level. An entity in no level-0 community is a warning: no community summary covers it, so global search cannot see it (GraphRAG's `use_lcc` leaves out every entity outside the largest connected component).
- **`GRG-06` hierarchy.** A level-0 community has no parent; any other has an existing parent exactly one level up; every member of a child is a member of its parent.
- **`GRG-07` summary grounding.** A summary's community exists; it names at least one entity and every one is a member; it cites at least one chunk, and every cited chunk exists, is not deleted and is evidence of the community (cited by a member entity, or by a relation whose two ends are members). When the export has a `summaries` section, a community with no summary is a warning: global search cannot use it.
- **`GRG-08` staleness.** A summary's `built_at` is not below its community's `updated_at` or any member entity's `updated_at`, and not above `graph_version`; no record's `updated_at` is above `graph_version`. A summary with no `built_at` in an export that has versions is a warning. With no version anywhere the check is named as not run.
- **`GRG-09` eval coverage.** Every question has a unique id, non-empty question text and a valid scope, and the file holds at least one local and one global question.
- **`GRG-10` eval citations.** Every answer has text and cites at least one chunk or summary; each cited chunk exists in the export and is not deleted, and each cited summary exists.
- **`GRG-11` paired comparison.** Every system that answers any question answers every question. One system only is a warning: there is no plain vector RAG arm to compare with. With no answers the check is named as not run.

## Mapping GraphRAG's output tables

GraphRAG writes parquet tables. Read them with your own tooling and write this export:

| This export | GraphRAG table and field |
| --- | --- |
| `chunks[].id`, `document` | `text_units.id`, `text_units.document_id` |
| `entities[].id`, `name`, `type` | `entities.id` (a UUID), `title`, `type` |
| `entities[].source_chunks` | `entities.text_unit_ids` |
| `relations[].source`, `target` | `relationships.source`, `target` are entity titles: map each to its `entities.id` |
| `relations[].source_chunks` | `relationships.text_unit_ids` |
| `communities[].id`, `parent` | `communities.community` and `communities.parent`, the integer community numbers, not the UUID in `communities.id`: `parent` and `children` hold the integer. Write null as the parent of a level-0 community, whatever value the table holds there |
| `communities[].members`, `level` | `communities.entity_ids`, which holds `entities.id` values, and `level` |
| `summaries[].id`, `community` | `community_reports.id`, and `community_reports.community`, the same integer as `communities.community` |
| `summaries[].source_chunks`, `entities` | The report table holds no chunk ids: take `source_chunks` from `communities.text_unit_ids` of the same community, and `entities` from the entities the report cites, which it cites by `human_readable_id`: map each to its `entities.id`. Drop `+more`; a reference lists at most five ids. A report whose context was too long is written from its sub-communities' reports and may cite only `Reports (n)`, where `n` is a sub-community's `community` number: take its `entities` from those sub-communities' `communities.entity_ids` (all members of this community, as `GRG-06` checks), or list the report for review. Never write an empty `entities`: `GRG-07` fails it |
| `updated_at`, `built_at`, `graph_version` | GraphRAG keeps an ISO 8601 `period` instead: number your index runs and write the run that last changed each record |

## Output and exit codes

Text output is one line per finding, `FAIL  GRG-03  graph.json  relations[0] r1 target e9 is not an entity` (a JSON Lines finding names its line, `graph.jsonl:14`), then on success one OK line that names what was not checked. In text output, on stdout and on the stderr line for a bad argument or for input the checker cannot use, every control, format character (bidi, zero-width, tag), line or paragraph separator and other default-ignorable character (such as a variation selector or the combining grapheme joiner) is printed as an escape such as `\u202e`; a message or error over 1,000 characters keeps its first and last 500. `--json` prints `export`, `eval`, `counts` (records per section), `failed`, `warnings`, `not_checked` and `findings`, with characters as read and escaped only where JSON requires it: escape them before you show a message to a person or an agent; each finding has `id`, `severity`, `file`, `line`, `message`, `evidence` and `remediation`.

| Exit | Meaning |
| --- | --- |
| `0` | No failing check. Warnings are printed. |
| `1` | At least one check failed, or a warning under `--strict`. |
| `2` | Bad usage; a missing, unreadable or non-UTF-8 file; malformed JSON or JSON Lines; a key stated twice in one object; a number too long to read; a section that is not a list; an export with no entity; an eval file with no question; for `--self-test`, a missing `optional reference in the full repository`; an internal error. One line on stderr, no traceback. |

`--self-test` runs one clean export and eval and one planted fault per check, kept in `optional reference in the full repository` beside the script, and prints one line with the count of cases that behaved.
