# Architecture, turn-taking and the latency budget

A voice product feels slow or rude for two reasons: it waits too long after the user stops, or it talks over the user. Both depend on the architecture, and both are tuned on recorded calls, per channel, never from a vendor default alone.

## Cascaded or speech-to-speech

| | Cascaded: STT, then LLM, then TTS | Speech-to-speech (realtime) model |
| --- | --- | --- |
| How it works | A recogniser writes text, a text model answers, a synthesiser speaks. | One model takes audio in and gives audio out, usually over a streaming session. |
| Strengths | Each stage can be swapped, scored and logged; a transcript exists for audit, eval and redaction; any text model, tools and guardrails work; a recogniser can be chosen per accent, channel or language. | Fewer hops, so a shorter turn; it hears tone and can answer with natural prosody; the vendor handles turn detection and interruption. |
| Weaknesses | Latency adds up across stages unless each one streams; tone and emphasis are lost in the text. | Harder to inspect and test; the transcript, if any, is a side output; fewer voices and languages; tools, guardrails and logging depend on the vendor. |
| Fits | Regulated or audited flows, telephony with a recogniser tuned for 8 kHz, strict tools, a locale that needs its own recogniser, products that must score every turn. | Open conversation where responsiveness matters most, and the model passes your slices. |

- Decide on measurements: run both on the same recorded slices and the same latency marks before you choose. A hybrid is common: a realtime model for the conversation with a separate transcription stream kept for logs and evaluation.
- A cascade stays fast only if every stage streams: partial ASR results, LLM tokens as they come, TTS from the first sentence while the rest is generated.
- The agent behind the voice (state machine, tools, approvals, handoff) is hardened as in `agent-production`; this file covers the voice layer around it.

## Voice activity detection and endpointing

- Voice activity detection (VAD) finds speech and silence; endpointing decides the turn is over, by a silence timeout, by a model that predicts the end of a turn from the words, or both. OpenAI's Realtime API, for example, offers `server_vad` (silence-based, with `silence_duration_ms`) and `semantic_vad` (a classifier on the user's words, with an `eagerness` setting), per its documentation.
- People pause mid-sentence: fillers, a search for a word, a long number read in groups. A short fixed timeout cuts them off; a long one adds delay to every turn.
- Make the timeout depend on what the agent just asked: longer after "what is your card number" or an address question, shorter after a yes-or-no question.
- Tune on recorded calls: count early cut-offs (the agent started while the user was still speaking) and dead air (long silence before the reply), per channel and accent, and change a setting only when those counts improve. Start from your engine's default and record every change.

## Barge-in and interruptions

- Stop the agent's speech when the user really speaks: confirmed speech of some minimum length, or a partial ASR result with words, not the first burst of sound.
- Backchannels are not barge-in. "Uh-huh", "right", "yeah" and "okay" while the agent talks usually mean "go on"; keep talking through them unless the user goes on speaking.
- The agent's own voice leaking back into the microphone (speakerphone, car Bluetooth) causes false barge-ins. Use echo cancellation and test on those devices.
- When the user cuts in, keep only what was actually played in the conversation history, so the next reply does not assume the rest was heard.
- The barge-in metrics (detection time, false barge-in rate, recovery time) are defined in `agent-production`; measure them per channel here.

## The latency budget

- Log a timestamp per stage for every turn, on one clock: end of user speech, endpoint decided, final ASR result, first LLM token, first TTS audio, first audio played to the user. In a speech-to-speech session use the marks it exposes (end of speech, first audio delta, audio played).
- The number users feel is end of user speech to first audio played. Report p50 and p95 for every stage and end to end, per channel; a mean hides the slow tail.
- Write the budget down before you measure, per stage, from the product's needs; there is no default that fits every product. Then gate it in CI on recorded audio replayed at real-time speed: `python "${CLAUDE_SKILL_DIR}/scripts/voice-eval.py" --turns turns.jsonl --config eval-config.json` checks every stage's percentiles against the budget (`VOI-09`; format in `references/eval-set-and-checker.md`).
- Measure on the deployment target, over the real network path (the phone carrier, the user's mobile network), not on a developer machine.
- Turns that end before the reply (the caller hung up, the user barged in) lack the later marks. The checker leaves them out of those stages and warns; count them, because the slowest turns are often the abandoned ones.
- Per-stage spans with these timestamps belong in your traces (`otel-genai-tracing`); keep audio and full transcripts out of them by default.

## Sources

OpenAI API documentation, "Voice activity detection (VAD)" (realtime guide). Statuses are in the repository's SOURCES.md.
