# Captions, accessibility, privacy and consent

This is engineering guidance, not legal advice. Check the law of every place you serve, and every place you call into, with someone qualified to read it.

## Captions and a way out of voice

- Show what was heard and what the agent said, live, on any screen the product has: a running transcript helps deaf and hard-of-hearing users, people in noise, and anyone checking a number.
- WCAG 2.2 (W3C Recommendation) requires captions for prerecorded audio in synchronized media (1.2.2, Level A) and for live audio in synchronized media (1.2.4, Level AA). Recorded demos, help videos and call recordings you publish fall under these; a live voice interface is not synchronized media, but its transcript serves the same users.
- For published recordings, WebVTT (W3C, Candidate Recommendation Draft) gives timed cues and voice spans (`<v>`) to name the speaker.
- Offer the same task without speech: a text chat, a keypad path on phone lines, or a web form. People who cannot speak clearly, or who are in a place where they cannot, must still finish.
- Give users control: repeat the last prompt, slow the speaking rate, and extend timeouts. WCAG 2.2 success criterion 2.2.1 Timing Adjustable (Level A) asks that a time limit can be turned off, adjusted or extended; apply the same rule to no-input timeouts in a voice flow.
- Include atypical speech in the eval set where your users have it (stammering, dysarthria, older voices), with consent, and give it its own slice.
- Keep transcripts aligned to the audio language and direction; the rules for displaying Arabic text are in `references/bidi-display.md`.

## What the law calls voice data

- A recording of a person's voice is personal data. It becomes biometric data when it is processed with technical means to identify that person: the GDPR (Regulation (EU) 2016/679) defines biometric data in Article 4(14) as data from such processing of physical, physiological or behavioural characteristics that allows or confirms unique identification.
- Article 9(1) of the GDPR prohibits processing biometric data for the purpose of uniquely identifying a person unless an exception of Article 9(2) applies, such as explicit consent for specified purposes (Article 9(2)(a)). The European Data Protection Board applies these rules to voice assistants in its Guidelines 02/2021 on virtual voice assistants (final version adopted 7 July 2021).
- Recording a call can need the consent of every party in some places. California is one: the Reporters Committee for Freedom of the Press summarises Penal Code section 632 as requiring that all parties to a confidential conversation consent to its recording. Disclose recording to every caller rather than working out who is where.
- Outbound calls with an AI-generated voice in the US need prior express consent under the TCPA, as the FCC confirmed in 2024, and prior express written consent when they advertise or telemarket (`references/dialogue-and-telephony.md`).
- Data protection laws in Saudi Arabia and the UAE are in `references/arabic.md`.

## Practice

- **Notice before recording.** Say in the greeting, in the caller's language, that the call is recorded, why, and for how long it is kept. Do not start recording before the notice; tell users of an app before the microphone opens.
- **One purpose, one decision.** Serving the call, quality review by people, training or tuning models, and identifying the caller by voice are separate purposes. Ask separately for each that needs consent, and keep training off until the user agrees.
- **Voice identification.** Use explicit consent, offer a way to verify identity without voice (a one-time code or a PIN), keep voice templates apart from recordings, and delete them on request.
- **Keep less.** Keep transcripts rather than audio when transcripts are enough, set a retention period for each store, and make deletion reach audio, transcripts, derived features, eval sets and vendor copies.
- **Redact before people label.** Remove names and phone, account and card numbers from transcripts and audio before labellers see them. Spoken numbers appear as words and as digits (and in Arabic, in two digit shapes), so the redactor must handle both; keypad entry keeps card digits out of speech in the first place.
- **Eval sets.** Make sure consent covers evaluation, keep speaker ids pseudonymous, record accent, gender and age band only with consent and in coarse bands, and get a guardian's consent for children's speech.
- **Vendors.** Know where each vendor processes and stores audio, whether it trains on your audio and how to opt out, how long it keeps audio, and whether a transfer to another country needs its own basis.
- **Logs and traces.** Keep raw audio and full transcripts out of traces and logs by default (`otel-genai-tracing`: content off, allow-list redaction).

## Sources

WCAG 2.2 (W3C); WebVTT: The Web Video Text Tracks Format (W3C); GDPR text on EUR-Lex (Articles 4(14) and 9); EDPB Guidelines 02/2021 on virtual voice assistants (title and adoption date read on the EDPB page; the guideline text itself was not opened); Reporters Committee for Freedom of the Press, California Reporter's Recording Guide (a summary, not the statute). Confirm privacy and accessibility obligations against current official sources.
