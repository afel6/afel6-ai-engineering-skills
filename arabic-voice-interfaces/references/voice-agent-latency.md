# Voice-agent turn-taking and latency

A voice agent feels slow or rude for two reasons: it waits too long after the user stops, or it talks over the user. Both are tuned on recorded calls, per dialect and per channel, never from a vendor default alone.

## Measure the turn first

- Log a timestamp per stage for every turn: end of user speech (as the endpointer decided it), final ASR result, first model token, first TTS audio chunk, first audio played to the user.
- The number users feel is end of user speech to first reply audio. Report p50 and p95 per channel (phone, app, Bluetooth) and per dialect; a mean hides the slow tail.
- Budget each stage from that measurement, and test the budget in CI on recorded audio replayed at real-time speed.
- Score accuracy on final ASR results, never on partials.

## Endpointing

- Voice activity detection finds speech and silence; endpointing decides the turn is over, by a silence timeout, by a model that predicts the end of a turn, or both.
- Arabic speech has its own pauses: fillers such as يعني and اممم mid-sentence, code-switch hesitations while the speaker finds the English or French word, and long numbers read in groups with a pause after each group. A short fixed timeout cuts these speakers off; a long one adds delay to every turn.
- Make the timeout depend on what the agent just asked: longer after "what is your phone number" or an address question, shorter after a yes-or-no question.
- Tune on recorded calls: count early cut-offs (the agent started while the user was still speaking) and dead air (long silence before the reply), per dialect and channel, and change the setting only when those counts improve. Start from your engine's default and record every change.

## Barge-in

- Stop the agent's speech when the user is really speaking: confirmed speech of some minimum length, or a partial ASR result with words, not the first burst of sound.
- Backchannels are not barge-in. Listeners say آه، أيوه، إيه، نعم، طيب or ماشي while the agent talks; keep a per-dialect list and keep talking through them unless the user goes on speaking.
- The agent's own voice leaking back into the microphone (speakerphone, car Bluetooth) triggers false barge-ins. Use echo cancellation and test on those devices.
- When the user does cut in, record what the user actually heard before the cut, so the next reply does not assume the rest was said.

## The channel

- Phone audio on the public network is narrowband and app audio is usually wideband; evaluate them as separate `channel` slices, never pooled.
- Carrier plumbing (SIP trunks, media streams, call recording) belongs to a telephony skill; this file covers what to measure on top of it.

The checker does not measure latency or barge-in. Keep these numbers in your own turn logs and gate them in CI beside the WER and CER gate.
