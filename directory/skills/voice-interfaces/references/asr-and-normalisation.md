# Choosing ASR and normalising before you score

A vendor's WER is one number on someone else's audio, under someone else's normaliser. Your users have their own accents, rooms, phone lines and vocabulary. Measure every candidate on your own audio, per slice, under one declared normaliser.

## Choosing a recogniser

1. Collect audio from your real channels (8 kHz phone calls, the app's microphone, car Bluetooth), with consent that covers evaluation (`references/accessibility-and-privacy.md`).
2. Transcribe it with a written guide, adding a second reference where two forms are both right.
3. Tag the slices (`references/eval-set-and-review.md`): accent, gender, age band, noise, channel, domain, language.
4. Run every candidate on the same audio and segmentation, and record its settings: model version, language set or detected, streaming or batch, keyword list.
5. Score all of them with one normalization configuration.
6. Compare two candidates on the same utterances with the paired test in `evals-and-testing` before you call one better.
7. Then weigh streaming support, latency (`references/architecture-and-turn-taking.md`), cost per call (`token-economics-and-caching`), keyword support, and where audio is processed and kept.

Public results shortlist candidates; they do not choose for you:

- The Open ASR Leaderboard (Srivastav and colleagues, arXiv:2510.06961) compares open and proprietary systems on shared English short-form and long-form sets and a multilingual track, with WER and inverse real-time factor computed one way for all; its WER uses an English normaliser that closely follows Whisper's (the authors' description). Your audio is not its audio.
- Accent gaps are real and large. Koenecke and colleagues measured five commercial recognisers on audio matched on the speakers' age and gender and found an average WER of 0.35 for Black speakers against 0.19 for white speakers (independent study, PNAS 2020). Make every accent you serve a required slice.

## Channel: telephony is its own input

- Public phone audio is narrowband: G.711 (PCMU or PCMA) is carried at an 8,000 Hz clock (RFC 3551, Table 4), and Twilio Media Streams deliver mono mu-law at 8000 Hz (Twilio's documentation). G.722 wideband audio is sampled at 16,000 Hz (RFC 3551, section 4.5.2), and WebRTC endpoints must implement Opus and G.711, and RFC 7874 recommends offering Opus first where an endpoint handles audio above 8 kHz. A SIP or WebRTC leg can therefore be wideband: tag the rate you actually receive, not the channel's name.
- A model tuned on wideband speech can lose accuracy on 8 kHz audio. Evaluate `telephony_8k` and `wideband_app` as separate slices, never pooled, and send the engine the sample rate it expects instead of letting each hop resample.
- Test on the codecs, packet loss and echo of your real calls; a clean studio recording is not a phone call.

## Domain words and keyword boosting

- Most engines take a phrase list, custom vocabulary or keyword boost. Build a `domain` slice of the names, product terms and codes your product must get right, and measure it with the list and without.
- Boosting can make the engine hear a boosted word where a similar-sounding one was said. Check the other slices for new errors before you keep a list, and keep the list in version control beside the config.
- Score critical entities on their own as well (the amount, the date, the account number): a low overall WER can still get every account number wrong.

## The English profile

Apply Unicode NFC first and split on white space at the end. Declare every other normalization step in the configuration, either as `"standard"` (all on) or individually, and apply them in this order:

| Step | What it changes | Turn it off when |
| --- | --- | --- |
| `nfkc` | Compatibility forms become ordinary letters (ligatures, full-width forms). | Rarely. |
| `strip_format_controls` | Removes invisible format characters (Unicode category Cf): zero-width spaces and joiners, marks, a stray byte-order mark. | Never for scoring. |
| `strip_diacritics`, `strip_tatweel`, `unify_alef`, `alef_maqsura_to_ya`, `digits_to_western` | Arabic-script words and Arabic-Indic digits inside English speech (an Arabic name, a code read in Arabic digits) are folded as in the Arabic profile (`references/arabic.md`). Latin text is unchanged. | The Arabic spelling itself is under test. |
| `casefold` | "Email" equals "email". | You are scoring casing as its own metric. |
| `drop_fillers` | Removes the whole words hmm, mm, mhm, mmm, uh and um (Whisper's English list). | Your references keep fillers on purpose and you score them. |
| `expand_contractions` | won't, can't and let's become will not, can not, let us; then n't, 're, 's, 'd, 'll, 't, 've and 'm become not, are, is, would, will, not, have, am (the general contractions and three special cases of Whisper's table, whose other entries are not applied; a possessive 's also becomes "is", on both sides alike). A curly apostrophe counts. | Your references and engines agree on contractions. |
| `numbers_to_digits` | Removes a comma between two digits (1,000 becomes 1000), then turns spelled cardinals into digits: twenty-five, one hundred and five, two thousand twenty six. Number words that do not form one number stay apart: "one two three" becomes 1 2 3. | Never when you compare engines that write numbers differently. |
| `split_digits` | Puts a space between adjacent digits, so 555-1212, "five five five one two one two" and 5551212 all score digit by digit, and "twenty twenty six" equals 2026. | You want a whole number to count as one word; say so beside the score. |
| `strip_punctuation` | Every punctuation character (Unicode category P) becomes a word break. | You score punctuation; do that as its own metric. |

How it differs from Whisper's English normaliser (`whisper/normalizers/english.py`, read for this skill): Whisper also removes bracketed text, standardises British and American spellings and keeps decimal points and currency symbols beside digits; it removes accents from Latin letters, where this profile keeps them (Whisper's `remove_symbols_and_diacritics` in `whisper/normalizers/basic.py`, which `english.py` calls with `keep=".%$¢€£"`, applies NFKD, drops every nonspacing mark and maps a few letters by hand, ß to ss and æ to ae among them, so "café" equals "cafe"); and it joins successive single digits into one number where this profile splits every number into digits. Quote either one by name; never compare a figure from one with a figure from the other.

## What the English profile cannot fix

- Ordinals and decimals: "21st" against "twenty first", "3.5" against "three point five".
- Currency, percent and units: "$5" against "five dollars", "50%" against "fifty percent".
- "oh" read as zero in "five oh one": it stays a word.
- British and American spellings, and compound words ("e-mail", "email"): give a second reference.
- Accents on Latin letters in names and loanwords ("José" against "Jose", "café" against "cafe"): each is a word error, as it is not under Whisper's normaliser; give a second reference.

Give a second reference wherever two writings are both right; report the closest-reference score and state that multi-reference scoring differs.

## The generic profile and other languages

Any language key other than `en` and `ar` uses the generic profile: `nfkc`, `strip_format_controls`, `digits_to_western` (Arabic-Indic and Extended Arabic-Indic digits become 0 to 9), `casefold`, `split_digits`, `strip_punctuation`. It also has the Arabic-script folds (`strip_diacritics`, `strip_tatweel`, `unify_alef`, `alef_maqsura_to_ya`), off in `standard` because a language written in Arabic script, such as Persian or Urdu, may spell with those letters on purpose; turn them on for Arabic words inside a language written in another script. It knows nothing of the language's contractions, number words or diacritics; declare it, read a sample of normalised text before you trust it, and add references for the rest. The Arabic profile is in `references/arabic.md`; choosing and detecting the language is in `references/locales.md`.

## WER and CER

- WER is word edits (substitutions, deletions, insertions) over reference words. CER is character edits over reference characters, counting one space between words.
- WER is the headline for English. Report CER beside it for Arabic (one wrong clitic costs a whole word) and use CER as the headline for languages written without spaces between words.
- Pool over a slice: total edits over total reference units. Averaging per-utterance rates lets one short utterance weigh as much as a long one.
- A reference that is empty after normalisation adds its insertions to the edits and nothing to the reference count; a slice with no reference text has no rate (`null`), and a limit on it fails.
- Score final results, never streaming partials, and score the same segmentation for every candidate.

## Sources

Open ASR Leaderboard (Srivastav and colleagues, arXiv:2510.06961); Racial disparities in automated speech recognition (Koenecke and colleagues, PNAS 2020); RFC 3551; RFC 7874; Twilio Media Streams WebSocket messages; Whisper's text normaliser source code. Verify current behavior against the specifications and versions you use.
