# Evaluation set, regression gate and manual review

This reference describes a manual evaluation protocol. It cannot hear the audio, so a set that leaves out an accent, channel or language cannot establish quality for it. Design the set first, then review the results against it.

## Slices to tag

| Dimension | Example values | Why it is a slice |
| --- | --- | --- |
| `lang` (its own field) | `en`, `es`, `ar` | Each language has its own profile, rates and limits. English is the default. |
| `accent` | `us-general`, `us-south`, `aave`, `indian`, `nigerian`, `scottish` | Error rates differ by accent and dialect of English; measure each one you serve. |
| `gender` | `female`, `male` | A voice range the training data under-represents shows up here. |
| `age_band` | `child`, `adult`, `older` | Keep bands coarse; record age only with consent. |
| `noise` | `quiet`, `street`, `car`, `cafe` | Where your users actually speak from. |
| `channel` | `telephony_8k`, `wideband_app`, `bluetooth`, `speakerphone` | 8 kHz phone audio and 16 kHz or better app audio are different inputs. |
| `domain` | `numbers`, `names`, `product_terms` | The words your product cannot afford to get wrong. |
| `dialect` (Arabic) | `msa`, `gulf`, `egyptian`, `levantine`, `maghrebi`, `iraqi` | Scope it to Arabic: `lang=ar/dialect` (`references/arabic.md`). |

- Decide the required slices and the minimum number of utterances per slice before you look at a result. `min_utterances` defaults to 1, which only proves the slice is present (a house default, not a sample size); set your own.
- Count speakers too: many utterances from one speaker are weak evidence about a slice; report both utterance and speaker counts.
- Keep speakers apart between tuning and test sets, and freeze the test set while you compare systems; the paired comparison is in `evals-and-testing`.
- Write a transcription guide before anyone transcribes: digits or number words, fillers kept or dropped, spelling of brand names, and a second reference where two forms are both right.

## The regression gate

1. Freeze the test set and the config (normaliser, required slices, limits, latency budget) in the repository.
2. Run the same review on every change of model, prompt, vendor setting or normaliser; require all declared limits once the set is stable.
3. Set limits from your first measured baseline and what the product needs, per language and per slice; never loosen one to make a run pass without recording why.
4. A limit catches a slice that got worse than the line; whether a change is a real win is the paired test in `evals-and-testing`.

## Pairs file (JSON Lines)

One object per line; blank lines are skipped; a UTF-8 byte-order mark is accepted.

| Field | Required | Type | Meaning |
| --- | --- | --- | --- |
| `ref` | yes | string, or a non-empty list of strings | The reference transcription, or several equally right ones. Each metric uses the one with the fewest edits. |
| `hyp` | yes | string (may be empty) | The engine's output for the same audio. |
| `lang` | no | language tag such as `en`, `en-GB`, `ar-EG` | The utterance's language; its lower-case primary subtag (`en`, `ar`) picks the profile. Default: the config's `default_lang`, else `en`. |
| `id` | no | string or whole number | Your utterance id. |
| `slices` | no | object of dimension: value | Tags. A dimension is non-empty, holds no `=` or `/`, and is not `lang`; a value is a non-empty string. |
| `display` | no | string | The transcript line exactly as the UI shows it, with any Unicode controls. |
| `display_dir` | no | `"rtl"`, `"ltr"` or `"auto"` (default) | The direction the UI gives that line. |

Reject a line that is not a JSON object, lacks `ref` or `hyp`, holds a wrong type, repeats a key, or contains `NaN` or `Infinity`. Identify the line and do not silently ignore malformed input. Other fields (audio path, duration) are not part of this format.

```json
{"id": "u-0042", "lang": "en-US", "ref": ["email me at noon", "e-mail me at noon"], "hyp": "Email me at 12", "slices": {"accent": "indian", "channel": "telephony_8k"}}
```

## Config file (JSON)

| Key | Type | Check | Meaning |
| --- | --- | --- | --- |
| `default_lang` | language tag | all | The language of a pair with no `lang`; house default `en`. |
| `normalisation` | object of language: `"standard"` or {step: true or false} | `VOI-01` | One profile per language key (`en`, `ar`, `fr`). Keys `en` and `ar` use those profiles; any other key uses the generic profile. Steps: `references/asr-and-normalisation.md` and `references/arabic.md`. A step left out is off. |
| `reported` | list of objects | `VOI-02`, `VOI-03` | Figures someone reported for this very pairs file: `slice`, `metric` (`"wer"` or `"cer"`), `value` (a fraction: 0.214, not 21.4), `normalisation` (a string naming what was applied). |
| `tolerance` | number | `VOI-03` | Largest absolute gap between a reported and a recomputed rate; house default 0.005. |
| `required_slices` | object of dimension: [values] | `VOI-04` | `"accent"` for all pairs, `"lang"` for languages, `"lang=ar/dialect"` for one language's pairs. A `lang` value is a lower-case primary subtag (`en`, not `EN` or `en-GB`), because pairs are grouped by it. |
| `min_utterances` | whole number, at least 1 | `VOI-04` | Pairs each required slice needs; house default 1. |
| `limits` | object with `max_wer`, `max_cer` | `VOI-05` | Applied to overall and to every required slice. |
| `slice_limits` | object of slice: limits | `VOI-05` | Per-slice limits that replace `limits`; those of `lang=xx` also apply to every `lang=xx/...` slice unless that slice has its own. |
| `latency` | object with `marks` and `budget_ms` | `VOI-09` | The marks in their order, and per stage (a mark after the first, or `total`) an object of percentile (`p50`, `p95`, `p99.9`) to milliseconds. |

A slice is `overall`, `lang=xx`, `dimension=value`, or `lang=xx/dimension=value`, where `xx` is a lower-case primary subtag. Reject an unknown key, an unknown step or one outside that language's profile, a value of the wrong type, or a negative, non-finite or unrepresentably large number. A misspelled key must not silently disable a check.

```json
{
  "default_lang": "en",
  "normalisation": {"en": "standard", "ar": "standard"},
  "required_slices": {"lang": ["en", "ar"], "lang=en/accent": ["us-general", "indian", "nigerian"],
                      "channel": ["telephony_8k", "wideband_app"], "lang=ar/dialect": ["gulf", "egyptian"]},
  "min_utterances": 50,
  "limits": {"max_wer": 0.12},
  "slice_limits": {"lang=ar": {"max_wer": 0.30, "max_cer": 0.12}},
  "reported": [{"slice": "lang=en", "metric": "wer", "value": 0.083, "normalisation": "en standard"}],
  "latency": {"marks": ["speech_end", "endpoint", "asr_final", "llm_first_token", "tts_first_audio", "audio_played"],
              "budget_ms": {"endpoint": {"p95": 700}, "total": {"p50": 900, "p95": 1600}}}
}
```

The numbers in this example are illustrative own settings, not targets: set limits and budgets from what your product needs and from your first measured baseline.

## Turns file (JSON Lines, with `--turns`)

One object per turn: `marks`, an object of mark name to milliseconds on one clock per turn (only differences are used), and an optional `id`. A stage is the time from one mark to the next in the config's order; `total` runs from the first mark to the last. Unknown marks and keys are ignored.

```json
{"id": "call-7/turn-3", "marks": {"speech_end": 0, "endpoint": 610, "asr_final": 680, "llm_first_token": 1150, "tts_first_audio": 1290, "audio_played": 1330}}
```

Percentiles are nearest-rank: the value at rank ceil(p / 100 × n) of the sorted times, so p95 of fewer than 20 turns is the slowest turn. p50 and p95 are reported for every stage beside any budgeted percentile.

## The checks

- `VOI-01` fails when the config declares no normalisation (or there is no config), and for every language in the pairs with no profile under `normalisation`: its pairs are scored raw (NFC and white space only). It warns when every step of a profile is off, and for each step a profile leaves out that would change at least one text of that language.
- `VOI-02` fails a reported figure whose `normalisation` is missing, null, empty, or one of none, raw, no, off, unnormalised. It warns when a slice that holds Arabic pairs has a reported WER and no reported CER; English WER needs no CER beside it.
- `VOI-03` recomputes every reported figure and fails when the gap is above `tolerance`, when no pair carries the slice, or when the slice has no reference text. A value that matches only after dividing by 100 is named as a percentage written where a fraction belongs.
- `VOI-04` fails a required slice with fewer than `min_utterances` pairs, and warns about pairs that carry no tag for a required dimension; for `lang=xx/dimension` only that language's pairs count.
- `VOI-05` fails overall, a required slice or a slice in `slice_limits` whose WER or CER is above its limit, a limited slice with no pairs, and a limited slice with no reference text. A rate equal to its limit passes.
- `VOI-06` fails an isolate (LRI, RLI, FSI) or embedding (LRE, RLE, LRO, RLO) that is not closed in its paragraph, a PDI or PDF that closes nothing, a PDF used to close an isolate, and an embedding still open at its isolate's PDI. Balanced embeddings are a warning. A paragraph gives at most one `VOI-06` failure: it names the first three problems by position and counts the rest.
- `VOI-07` fails, outside isolates, digits that follow right-to-left text in a left-to-right line before the next Latin letter or a bracket pair that holds one (rule N0: a bracket pair with no Latin letter inside, such as `(5)`, joins the text before it), two or more digit groups that resolve right-to-left and are split by anything other than one separator character, and digits inside an RLO override. An embedding counts as one letter of its direction, because the text after it starts at its level (rule X10). Details in `references/bidi-display.md`.
- `VOI-08` warns when a line's direction (from `display_dir`, or from its first strong character under `auto`) is not the direction of most of its strong characters outside isolates.
- `VOI-09` fails a budgeted percentile above its budget (equal passes), a stage where a turn reaches the later mark first, and a budgeted stage that no turn has both marks for. It warns about turns that lack a mark a stage needs: they are left out of that stage, and slow turns are often the abandoned ones.

`VOI-06` to `VOI-08` read a display string only when its pair is Arabic, its `display_dir` is `rtl`, it holds a right-to-left letter, or it holds an RLO override (U+202E), which draws even Latin letters and digits right to left; other English-only lines are not read. A paragraph that fails `VOI-06` is not read for `VOI-08` or the other `VOI-07` rules; digits inside an RLO override are still reported, because the override runs to the paragraph end.

## Manual review and reporting

For each language and required slice, report WER and CER with the normalization profile, sample count and limit. Recompute any reported figure from the pairs. Report latency percentiles for each stage alongside the relevant budget, and identify any slice or stage that could not be evaluated. Escape bidirectional controls and other format characters when displaying names or evidence.

Set a maximum transcript length appropriate to the task. Split longer recordings into utterances and report omissions; do not silently exclude long text. Keep excerpts in findings short and redact personal content as needed.

Reject unreadable or malformed pairs, turns and configuration. Do not claim a pass if required inputs, profiles, slices or latency marks are missing.

## Not checked, needs a human

- Whether the references are right and the transcription guide was followed; whether the tags describe the speakers, and how many speakers stand behind each slice.
- Whether a difference between two systems is significant (`evals-and-testing`).
- Whether the language tags are right: this protocol trusts `lang`; score your language detector separately.
- TTS quality, read-back wording, consent records, and barge-in behaviour.
- Display strings written as HTML require a separate markup review. A left-to-right line with controls and no right-to-left letters may not be covered by the checks described here, so review isolates around Latin digit groups separately.
- Bidi cases outside its rules: bracket pairs other than the one after right-to-left text, mirrored glyphs, and punctuation that belongs to an opposite-direction phrase. Bracket pairs are matched by character name (LEFT and RIGHT, OPENING and CLOSING), not by the Unicode bracket property, which Python does not ship.
- Lists and scores: `VOI-07` treats digit groups split by spaces or a hyphen after right-to-left text as one number, so a list of separate numbers (`5 7 9`) or a score (`3 - 2`) fails although its right-to-left order may be what you want. Isolate it, or read the finding and leave it.
