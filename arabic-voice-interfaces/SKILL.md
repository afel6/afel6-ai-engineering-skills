---
name: arabic-voice-interfaces
description: "Use when building or evaluating Arabic voice features: dialect routing (MSA, Gulf, Egyptian, Levantine, Maghrebi, Iraqi), code-switching, normalised per-dialect WER and CER to pick ASR and TTS, diacritised TTS, bidi-safe transcripts, voice-agent turn-taking, voice-data consent. Not for significance tests (evals-and-testing), LLM judges (judge-calibration) or device QA (real-world-testing)."
---

# Arabic Voice Interfaces

Build Arabic speech features for the people who will speak to them: the dialects they speak, the English or French they mix in, the numbers they read out, and the screen that shows what they said. A vendor's "Arabic" result is one number; your users speak several dialects. Measure per dialect, normalise before you score, and lay transcripts out in the right direction.

Scripts need Python 3.10+ (`python` on Windows; use `python3` if `python` is missing).

## Which skill wins

- Whether a change is a real win on paired cases: `evals-and-testing`. This skill gives it per-slice error rates to compare.
- An LLM that grades transcripts or answers: `judge-calibration` before you trust it.
- Manual QA on real phones (interrupting calls, app kill, dropped network): `real-world-testing`.
- Running Whisper itself (install, decoding options, prompts): a Whisper skill wins. Call plumbing (SIP trunks, carrier media streams, call recording): a telephony skill wins. This skill decides what to measure and how to show Arabic text, whatever engine and carrier you use.
- Keeping audio and transcripts out of traces: `otel-genai-tracing`.

## 1. Inventory the dialects, then route

- List the dialects your users speak from your own traffic or recruitment, not from a country list: MSA, Gulf (Khaliji, with Najdi and Hijazi in Saudi Arabia), Egyptian, Levantine, Maghrebi (Moroccan, Algerian, Tunisian), Iraqi, and Sudanese or Yemeni if you serve them.
- Route by measured results: one model for every dialect when each slice meets its limit; a dialect-identification step that picks a model when one model fails a dialect. Dialect ID makes errors of its own; measure its confusion matrix before routing on it.
- Use a known dialect when you have it (account region, earlier calls) and fall back to detection.
- Treat code-switching as normal speech: Gulf and Levantine speakers mix English, Maghrebi speakers mix French, inside one sentence. Give it its own slice and accept either script for a borrowed word through multiple references.

Details, including the public dialect challenges: `references/dialects-and-vendors.md`.

## 2. Choose ASR and TTS by measured per-dialect results

- Run every candidate on your own recorded audio, sliced by dialect, channel and noise, under one declared normalisation, before you read a vendor figure. A figure "for Arabic" that names no dialect, test set or normalisation says nothing about your users.
- Use public leaderboards to shortlist, never to decide. The Open Universal Arabic ASR Leaderboard paper found every open model it ran best on MSA and clearly worse on dialects such as Egyptian and Khaliji (the authors' own evaluation).
- Judge TTS with native listeners per dialect: names, numbers, diacritisation errors, and a voice that matches the dialect the user spoke.

## 3. Normalise, then report WER and CER per slice

- Arabic spelling varies without changing the word: diacritics (tashkeel) are mostly left out, tatweel stretches letters, hamza and madda forms of alef are often written bare, alef maqsura and ya swap, ta marbuta and ha swap, and digits come in Western, Arabic-Indic and Persian forms. Score raw text and you measure spelling habits, not recognition.
- Declare one normalisation in a config file, apply it to references and hypotheses alike, and print it beside every score. The step list and the order are in `references/normalisation-and-metrics.md`.
- Read a generic normaliser before you reuse it: Whisper's open-source basic normaliser replaces every combining mark with a space by default, so a diacritised word splits into letters.
- Report CER beside WER. Arabic attaches conjunctions, prepositions and the article to the word, so one wrong clitic makes the whole word an error; CER shows how close the output was.
- Dialects have no fixed spelling; the MGB-3 challenge gave each test utterance four transcriptions for that reason. Allow several references per utterance and score the closest.
- Pool errors over a slice (total edits over total reference words); never average per-utterance rates.

## 4. TTS: diacritise and verbalise per dialect

- Undiacritised text is ambiguous: علم can be عِلْم (knowledge), عَلَم (flag) or عَلِمَ (he knew). Diacritise before synthesis, then have a native speaker check names, numbers and your domain's frequent words.
- Verbalise numbers, dates, times and currency before synthesis, per dialect. In MSA the counted noun changes with the number and numbers 3 to 10 take the opposite gender of the noun; month names differ by region; dialects simplify all of this differently.
- Pick a voice that speaks the user's dialect, or choose MSA on purpose. Read digit strings the user must copy one digit at a time and confirm them.

Details: `references/tts.md`.

## 5. Show transcripts in the right direction

- Set each transcript line's direction from its language. `dir="auto"` takes the first strong character, so a line that starts with "OK" is laid out left-to-right.
- Wrap every inserted value whose direction you do not control (a name, a code-switched phrase, a number) in an isolate: `<bdi>` or `dir` on its own element in HTML, FSI, LRI or RLI closed by PDI in plain text. UAX #9 and the W3C both prefer isolates to the older embedding controls.
- Isolate numbers left-to-right: a phone number or hyphenated date after Arabic text is shown with its groups in reverse order, and a number after an Arabic name in an English line jumps to the name's other side.

Details: `references/bidi-display.md`.

## 6. Voice-agent turn-taking

- Tune endpointing (when the user has finished) on your own recorded calls per dialect and channel; give a user reading a long number more silence before you cut in.
- Barge-in stops the agent when the user really speaks; backchannels such as "آه" or "طيب" and line noise must not stop it. Test both.
- Measure from the end of user speech to the first reply audio, p50 and p95, per channel, and budget each stage.

Details: `references/voice-agent-latency.md`.

## 7. Build the eval set by slice

- Tag every utterance with dialect, gender, age band, noise, channel and code-switch, and decide the required slices and their minimum size before you look at a result.
- Keep speakers apart between tuning and test sets, and freeze the test set while you compare systems (`evals-and-testing`).

Details, with the checker's input format: `references/eval-set-and-checker.md`.

## 8. Consent and privacy

- A recording is personal data. A voiceprint that identifies a person is biometric data: special-category data under the GDPR, and sensitive data under the Saudi and UAE data protection laws.
- Tell callers about recording and its purpose before it starts, ask separately before using recordings to train or tune models, and offer a non-voice way to verify identity.
- Keep the least you can: transcripts rather than audio where that is enough, a retention period, and names and numbers removed before anyone labels the data.

Details: `references/privacy-and-consent.md`.

## 9. Run the checker

```bash
python "${CLAUDE_SKILL_DIR}/scripts/arabic-asr-eval.py" pairs.jsonl --config eval-config.json
python "${CLAUDE_SKILL_DIR}/scripts/arabic-asr-eval.py" pairs.jsonl --config eval-config.json --json --strict
python "${CLAUDE_SKILL_DIR}/scripts/arabic-asr-eval.py" pairs.jsonl --config eval-config.json --max-chars 20000
python "${CLAUDE_SKILL_DIR}/scripts/arabic-asr-eval.py" --self-test
```

It prints WER and CER overall and per slice, then runs `ARV-01`–`ARV-08`:

- `ARV-01` a normalisation is declared; every step off, or a step left undeclared that would change the text, is a warning.
- `ARV-02` every reported figure names its normalisation; a WER with no CER beside it is a warning.
- `ARV-03` every reported figure matches the recomputed one within the tolerance.
- `ARV-04` every required slice holds at least the minimum number of utterances; untagged utterances are a warning.
- `ARV-05` overall and per-slice WER and CER stay within the limits you set.
- `ARV-06` isolate and embedding controls in display strings are balanced; embeddings are a warning.
- `ARV-07` no number in a display string is moved by the bidi algorithm: digits after right-to-left text in a left-to-right line, or digit groups that would show in reverse order.
- `ARV-08` (warning) a display line's direction matches most of its letters.

Not checked, needs a human: whether the references are right, whether the slices describe the speakers, TTS quality, latency, consent records, and display strings written as HTML markup instead of Unicode controls. Exit `0` no failing check (`--strict` also fails warnings), `1` a check failed, `2` bad usage or an unreadable or malformed file, one line and no traceback.
