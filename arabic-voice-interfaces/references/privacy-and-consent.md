# Consent and privacy for voice data

This is engineering guidance, not legal advice. Check the law of every country you serve with someone qualified to read it.

## What the law calls voice data

- A recording of a person's voice is personal data. It becomes biometric data when it is processed with technical means to identify that person: the GDPR (Regulation (EU) 2016/679) defines biometric data in Article 4(14) as data from such processing of physical, physiological or behavioural characteristics that allows or confirms unique identification.
- Article 9(1) of the GDPR prohibits processing biometric data for the purpose of uniquely identifying a person unless an exception of Article 9(2) applies, such as explicit consent for specified purposes (Article 9(2)(a)). The European Data Protection Board applies these rules to voice assistants in its Guidelines 02/2021 on virtual voice assistants (final version adopted 7 July 2021).
- Saudi Arabia's Personal Data Protection Law (Royal Decree M/19, amended by Royal Decree M/148), in force since 14 September 2023 and overseen by SDAIA, lists biometric data as sensitive data.
- The UAE's Federal Decree-Law No. 45 of 2021 on the Protection of Personal Data includes biometric data in sensitive personal data, and defines biometric data as data that allows or confirms a person's unique identification. Free zones can have their own data protection regimes; check which applies.

## Practice

- **Notice before recording.** Say in the greeting, in the caller's dialect, that the call is recorded, why, and for how long it is kept. Do not start recording before the notice.
- **One purpose, one decision.** Serving the call, quality review by people, training or tuning models, and identifying the caller by voice are separate purposes. Ask separately for each that needs consent, and keep training off until the user agrees.
- **Voice identification.** Use explicit consent, offer a way to verify identity without voice (a one-time code or a PIN), keep voice templates apart from recordings, and delete them on request.
- **Keep less.** Keep transcripts rather than audio when transcripts are enough, set a retention period for each store, and make deletion reach audio, transcripts, derived features, eval sets and vendor copies.
- **Redact before people label.** Remove names and phone, id and card numbers from transcripts and audio before labellers see them. Spoken numbers appear as words and in two digit shapes, so the redactor must handle Arabic number words, Arabic-Indic digits and Western digits.
- **Eval sets.** Make sure consent covers evaluation, keep speaker ids pseudonymous, record dialect, gender and age band only with consent and in coarse bands, and get a guardian's consent for children's speech.
- **Vendors.** Know where each vendor processes and stores audio, whether it trains on your audio and how to opt out, how long it keeps audio, and whether a transfer outside the country needs its own basis.
- **Logs and traces.** Keep raw audio and full transcripts out of traces and logs by default (`otel-genai-tracing`: content off, allow-list redaction).

## Sources

GDPR text on EUR-Lex (Articles 4(14) and 9); EDPB Guidelines 02/2021 on virtual voice assistants (title and adoption date read on the EDPB page; the guideline text itself was not opened); DLA Piper's Data Protection Laws of the World pages for Saudi Arabia and the UAE (a law firm's summary, not the official text). Statuses are in the repository's SOURCES.md.
