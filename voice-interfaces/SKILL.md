---
name: voice-interfaces
description: "Use when building or testing a voice interface, English first: cascaded vs speech-to-speech, turn-taking, barge-in, per-stage latency budgets, ASR picked by normalised WER on your audio slices, SSML, read-back, telephony, captions, consent; Arabic and other locales supported. Not for A/B significance (evals-and-testing), the agent itself (agent-production) or Twilio/Whisper setup (vendor skills)."
---

# Voice Interfaces

Build products people talk to, and prove they hear and speak well for the people who use them. English is the default language; Arabic and every other language are supported locales with their own normalisation, slices and voices. Measure every choice on your own audio, per slice and per stage, before you trust a vendor's number.

Scripts need Python 3.10+ (`python`, or `py -3` on Windows; `python3` where `python` is missing).

## Which skill wins

- Whether a change is a real win on paired cases: `evals-and-testing`. An LLM that grades transcripts or answers: `judge-calibration`.
- The agent behind the voice (state machine, tools, approvals, human handoff, barge-in metrics): `agent-production`.
- End-to-end voice latency (end of speech to first audio, p50 and p95) and its per-stage budget and `VOI-09` gate: here; `agent-production`'s time to first token is the same number for voice and uses this budget.
- Per-stage spans and redaction in traces: `otel-genai-tracing`. Cost per call or per task: `token-economics-and-caching`.
- Manual QA on real phones (incoming calls, Bluetooth, dropped network): `real-world-testing`.
- Vendor setup wins in a vendor's skill: a telephony skill for numbers, SIP and call recording; a Twilio skill for TwiML, Media Streams or ConversationRelay; a Whisper skill for installing and decoding Whisper; a Synthflow skill for Synthflow agents. This skill decides what to build, measure and gate, whatever vendor you use.

## 1. Pick the architecture on measurements

- Cascaded (STT, then LLM, then TTS): every stage can be swapped, scored and logged, and a transcript exists for audit. Speech-to-speech (realtime) models: fewer hops and natural prosody, but harder to inspect, test and constrain.
- Choose cascaded for audited flows, strict tools, telephony with a recogniser tuned for 8 kHz, or a locale that needs its own recogniser; choose speech-to-speech when responsiveness matters most and the model passes your slices. Run both on the same slices and latency marks first.
- A cascade is only fast when every stage streams: partial ASR, LLM tokens, TTS from the first sentence.

Details: `references/architecture-and-turn-taking.md`.

## 2. Turn-taking and the latency budget

- VAD finds speech; endpointing decides the turn is over (silence timeout, a semantic end-of-turn model, or both). Give a longer endpoint after a question that invites digits or an address, a shorter one after yes-or-no.
- Barge-in stops playback when the user really speaks, not on a cough, a backchannel ("uh-huh", "right") or the agent's own echo; keep only what was played in the history.
- Log a timestamp per stage for every turn (end of speech, endpoint, final ASR, first token, first TTS audio, audio played). Report p50 and p95 per stage and end to end, per channel; write the budget down before you measure.

## 3. Choose ASR by WER measured on your own audio

- Record your real channels with consent and slice them: accent, gender, age band, noise, channel (8 kHz telephony against wideband app audio), domain vocabulary, language.
- Run every candidate on the same audio and segmentation under one declared normaliser. Vendor figures and leaderboards shortlist; they never decide.
- Accent gaps are large: Koenecke and colleagues found an average WER of 0.35 for Black speakers against 0.19 for white speakers across five commercial recognisers (independent study, PNAS 2020). Make every accent you serve a required slice.
- Measure keyword boosting on a domain slice with and without the list, and check the other slices for new errors.

Details: `references/asr-and-normalisation.md`.

## 4. Normalise before you score

- Declare the normaliser per language, apply it to references and hypotheses alike, and print it beside every score. The English `standard` profile casefolds, drops fillers, expands the general contractions of Whisper's table, turns spelled numbers into digits, splits digits, and removes punctuation; it also folds the Arabic-script spelling variants and digits of code-switched words, which leaves Latin text unchanged. Unlike Whisper's normaliser it keeps accents on Latin letters, so "café" against "cafe" is an error: give a second reference.
- WER is the headline for English. Pool edits over a slice; never average per-utterance rates. Give a second reference where two writings are both right.

## 5. TTS that says values right

- Verbalise numbers, dates, times, currency and codes per locale before synthesis, or mark them with SSML `say-as`; SSML 1.1 itself does not define the `say-as` values, so check what your engine supports.
- Keep a PLS pronunciation lexicon for names, brands and acronyms; read codes the user must copy one character at a time, in groups.
- Keep one voice, rate and lexicon for the whole conversation, and pin the engine version.

Details: `references/tts.md`.

## 6. Confirm, recover, and handle the phone line

- Read back critical entities (amounts, dates, account numbers, addresses, the action) in a fixed spoken form and get an explicit yes before acting; on "no", ask for that one value again.
- Reprompt differently on no input or no match, offer keypad entry for digits on calls, and escalate to a human with the collected context.
- Calls over the public phone network arrive as 8 kHz G.711 audio, while a G.722 or WebRTC leg can be wideband: tag the rate you receive. Carrier delay adds to every turn.
- Outbound AI-voice calls in the US need prior express consent under the FCC's 2024 ruling on the TCPA, and prior express written consent when they advertise or telemarket (47 CFR 64.1200(a)(2)-(3)).

Details: `references/dialogue-and-telephony.md`.

## 7. Captions, accessibility, privacy and consent

- Show a live transcript, offer a path without speech (text, keypad), let users repeat, slow down and extend timeouts; caption every recording you publish.
- Disclose recording before it starts, ask separately before training on voice data, and treat a voiceprint as biometric data.

Details: `references/accessibility-and-privacy.md`.

## 8. Eval set and regression gate

- Tag every utterance with its language and slices, decide the required slices and their minimum size before you look at results, keep speakers apart, and freeze the test set.
- Gate in CI on per-language and per-slice WER and CER limits and on the latency budget; a paired test in `evals-and-testing` decides whether a change is a win.

Details: `references/eval-set-and-checker.md`.

## 9. Other languages, Arabic included

- An explicit language choice beats detection; detect with a measured confidence and fall back to the session language or ask. Code-switching is normal speech: tag the utterance with its main language and give it a slice.
- `en` and `ar` have their own profiles; every other language uses the generic profile.
- Arabic: dialect slices (MSA, Gulf, Najdi, Hijazi, Egyptian, Levantine, Maghrebi, Iraqi), the Arabic profile, CER beside WER, diacritised TTS, and right-to-left rules for displayed text only where Arabic text is shown.

Details: `references/locales.md`, `references/arabic.md`, `references/bidi-display.md`.

## 10. Run the checker

```bash
python "${CLAUDE_SKILL_DIR}/scripts/voice-eval.py" pairs.jsonl --config eval-config.json
python "${CLAUDE_SKILL_DIR}/scripts/voice-eval.py" pairs.jsonl --turns turns.jsonl --config eval-config.json --json --strict
python "${CLAUDE_SKILL_DIR}/scripts/voice-eval.py" pairs.jsonl --config eval-config.json --max-chars 20000
python "${CLAUDE_SKILL_DIR}/scripts/voice-eval.py" --self-test
```

It prints the profile per language, WER and CER overall, per language and per slice, latency percentiles per stage, then runs `VOI-01`–`VOI-09`: a declared profile for every language (`VOI-01`), a normalisation named beside every reported figure and CER beside Arabic WER (`VOI-02`), reported figures recomputed (`VOI-03`), required slices present (`VOI-04`), WER and CER limits (`VOI-05`), right-to-left display strings (`VOI-06`–`VOI-08`, Arabic or right-to-left text, or a line with an RLO override), and the latency budget (`VOI-09`). Exit `0` no failing check (`--strict` also fails warnings), `1` a check failed, `2` bad usage or an unreadable or malformed file, one line and no traceback. Formats, defaults and what it cannot check: `references/eval-set-and-checker.md`.
