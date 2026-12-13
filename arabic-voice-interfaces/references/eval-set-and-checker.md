# Eval set design and the checker's input

The checker scores what the pairs file holds. It cannot hear the audio, so an eval set that leaves a dialect out, or tags speakers wrongly, passes on the part it does not hold. Design the set first, then let the checker hold you to it.

## Slices to tag

| Dimension | Example values | Why it is a slice |
| --- | --- | --- |
| `dialect` | `msa`, `gulf`, `egyptian`, `levantine`, `maghrebi`, `iraqi` | Engines that do well on MSA can fail a dialect. |
| `gender` | `female`, `male` | A voice range the training data under-represents shows up here. |
| `age_band` | `child`, `adult`, `older` | Keep the bands coarse; record age only with consent. |
| `noise` | `quiet`, `street`, `car`, `cafe` | Where your users actually call from. |
| `channel` | `phone`, `app`, `bluetooth`, `speakerphone` | Narrowband phone audio and app audio are different inputs. |
| `code_switch` | `none`, `en`, `fr` | Arabic-English and Arabic-French mixing inside one sentence. |
| `domain` | `numbers`, `names`, `products` | The words your product cannot afford to get wrong. |

- Decide the required slices and the minimum number of utterances per slice before you look at a result. The checker's `min_utterances` defaults to 1, which only proves the slice is present (a house default, not a sample size); set your own.
- Count speakers too. Many utterances from one speaker are weak evidence about a slice, and the checker counts utterances only.
- Keep speakers apart between tuning and test sets, and freeze the test set while you compare systems; the paired comparison and its significance test are in `evals-and-testing`.
- Write a transcription guide before anyone transcribes: the script for code-switched words, digits or number words, fillers kept or dropped, and dialect spellings. Give a second reference where two spellings are both right.

## Pairs file (JSON Lines)

One object per line; blank lines are skipped; a UTF-8 byte-order mark is accepted.

| Field | Required | Type | Meaning |
| --- | --- | --- | --- |
| `ref` | yes | string, or a non-empty list of strings | The reference transcription, or several equally right ones. Each metric uses the one with the fewest edits. |
| `hyp` | yes | string (may be empty) | The engine's output for the same audio. |
| `id` | no | string or whole number | Your utterance id. |
| `slices` | no | object of dimension: value (non-empty strings; no `=` in a dimension) | The slice tags. |
| `display` | no | string | The transcript line exactly as the UI shows it, with any Unicode controls. |
| `display_dir` | no | `"rtl"`, `"ltr"` or `"auto"` (default) | The direction the UI gives that line. |

A line that is not a JSON object, lacks `ref` or `hyp`, holds a wrong type, repeats a key, or holds `NaN` or `Infinity` stops the run with exit 2 and names the line. Other fields (audio path, duration) are ignored.

```json
{"id": "u-0042", "ref": ["أرسل الإيميل", "أرسل email"], "hyp": "ارسل email", "slices": {"dialect": "gulf", "channel": "phone", "code_switch": "en"}}
```

## Config file (JSON)

| Key | Type | Check | Meaning |
| --- | --- | --- | --- |
| `normalisation` | object of step: true or false | `ARV-01` | The steps of `references/normalisation-and-metrics.md`. A step left out is off. |
| `reported` | list of objects | `ARV-02`, `ARV-03` | Figures someone reported for this very pairs file: `slice` (`"overall"` or `"dimension=value"`), `metric` (`"wer"` or `"cer"`), `value` (a fraction: 0.214, not 21.4), `normalisation` (a string naming what was applied). |
| `tolerance` | number | `ARV-03` | Largest absolute gap between a reported and a recomputed rate; house default 0.005. |
| `required_slices` | object of dimension: [values] | `ARV-04` | Slices the set must hold. |
| `min_utterances` | whole number, at least 1 | `ARV-04` | Pairs each required slice needs; house default 1. |
| `limits` | object with `max_wer`, `max_cer` | `ARV-05` | Applied to overall and to every required slice. |
| `slice_limits` | object of slice: limits | `ARV-05` | Per-slice limits that replace `limits` for that slice. |

An unknown key, a step name that does not exist, a value of the wrong type, or a number that is negative, not finite or too large for a float stops the run with exit 2: a misspelt key would be a check that never runs.

```json
{
  "normalisation": {"nfkc": true, "strip_format_controls": true, "strip_diacritics": true,
                    "strip_tatweel": true, "unify_alef": true, "alef_maqsura_to_ya": true,
                    "ta_marbuta_to_ha": false, "hamza_carriers": false, "digits_to_western": true,
                    "casefold": true, "strip_punctuation": true},
  "required_slices": {"dialect": ["msa", "gulf", "egyptian", "levantine", "maghrebi"],
                      "code_switch": ["none", "en"]},
  "min_utterances": 50,
  "limits": {"max_wer": 0.30, "max_cer": 0.12},
  "slice_limits": {"dialect=maghrebi": {"max_wer": 0.40}},
  "reported": [{"slice": "overall", "metric": "wer", "value": 0.214, "normalisation": "this config"}]
}
```

The numbers in this example are illustrative own settings, not targets: set limits from what your product needs and from your first measured baseline.

## The checks

- `ARV-01` fails when the config declares no normalisation (or there is no config). It warns when every step is off, and for each step the config leaves out that would change at least one reference or hypothesis.
- `ARV-02` fails a reported figure whose `normalisation` is missing, null, empty, or one of none, raw, no, off, unnormalised. It warns when a slice has a reported WER and no reported CER.
- `ARV-03` recomputes every reported figure and fails when the gap is above `tolerance`, when no pair carries the slice, or when the slice has no reference text. A value that matches only after dividing by 100 is named as a percentage written where a fraction belongs.
- `ARV-04` fails a required slice with fewer than `min_utterances` pairs, and warns about pairs that carry no tag for a required dimension (they count in no slice of it).
- `ARV-05` fails overall, a required slice or a slice in `slice_limits` whose WER or CER is above its limit, a limited slice with no pairs, and a limited slice with no reference text. A rate equal to its limit passes.
- `ARV-06` fails an isolate (LRI, RLI, FSI) or embedding (LRE, RLE, LRO, RLO) that is not closed in its paragraph, a PDI or PDF that closes nothing, a PDF used to close an isolate, and an embedding still open at its isolate's PDI. Embeddings that are balanced are a warning.
- `ARV-07` fails, outside isolates, digits that follow right-to-left text in a left-to-right line before the next Latin letter, and two or more digit groups that resolve right-to-left and are split by anything other than one separator character (they show in reverse order). An opening bracket after the right-to-left text, an isolate, or a left-to-right mark after it ends the first case. Digits after Latin letters join the Latin run and are not flagged. Details in `references/bidi-display.md`.
- `ARV-08` warns when a line's direction (from `display_dir`, or from its first strong character under `auto`) is not the direction of most of its strong characters outside isolates.

A paragraph that fails `ARV-06` is not read for `ARV-07` and `ARV-08`, because its direction is undefined until the controls are fixed.

## Running it

```bash
python "${CLAUDE_SKILL_DIR}/scripts/arabic-asr-eval.py" pairs.jsonl --config eval-config.json
python "${CLAUDE_SKILL_DIR}/scripts/arabic-asr-eval.py" pairs.jsonl --config eval-config.json --json
python "${CLAUDE_SKILL_DIR}/scripts/arabic-asr-eval.py" pairs.jsonl --config eval-config.json --strict
```

Text output: the normalisation in force, one line per slice (`dialect=gulf: 120 pairs, WER 0.2140 (...), CER 0.0870 (...)`), one line per finding (`FAIL  ARV-05  eval-config.json:0  ...`), then one verdict line that names the checks that did not run. Line `0` means the whole file. `--json` prints the same as one object: `file`, `config`, `normalisation`, `overall`, `slices`, `not_run`, `findings` (each with `id`, `severity`, `file`, `line`, `message`, `evidence`, `remediation`), `failed`, `warnings`. A rate with no reference text is `null`.

`--max-chars` (house default 5000) is the longest normalised text the checker scores; edit distance grows with the product of the two lengths, so split long recordings into utterances before scoring, or raise the value.

| Exit | Meaning |
| --- | --- |
| `0` | No failing check. Warnings are printed. |
| `1` | A check failed, or a warning under `--strict`. |
| `2` | Bad usage, a missing or unreadable file, text that is not UTF-8, a malformed pair or config, a text over `--max-chars`, or an internal error. One line on stderr, no traceback. |

## Not checked, needs a human

- Whether the references are right, and whether the transcription guide was followed.
- Whether the slice tags describe the speakers, and how many distinct speakers stand behind each slice.
- Whether the difference between two systems is significant (`evals-and-testing`).
- TTS quality, latency, and consent records.
- Display strings written as HTML: the checker reads Unicode controls only, so check `dir` and `<bdi>` markup by hand or export the rendered string.
- Bidi cases outside its rules: bracket pairs beyond an opening bracket, mirrored glyphs, and punctuation that belongs to an opposite-direction phrase.
