# Other languages: selection, detection and locale profiles

English is the default language of this skill and of the checker (`default_lang` is `en`). Every other language is a supported locale: it gets its own way of being chosen, its own normalisation profile, its own slices and limits, and its own voice. Arabic is worked through in `references/arabic.md`.

## Choose the language: explicit first, detection second

- **Explicit choice beats detection.** Use what you already know: the language the user picked in the app or account, the phone number's country, an IVR menu ("for Spanish, say español"), the user's earlier calls. Store it with the session.
- **Auto-detect when you must,** and treat it as a classifier with errors of its own: run it on your audio, per accent and channel, and keep its confusion matrix. Short utterances ("yes", "OK", a name) are the hardest to detect.
- **Fall back on low confidence.** Below a confidence you set from that measurement, keep the session's language, or the default, and ask ("Would you like to continue in English or Spanish?") instead of switching on a guess. Never switch the reply language on one uncertain turn.
- **Keep the decision in the logs** beside the transcript (chosen or detected, the confidence, the fallback taken), so a bad slice can be traced to a wrong language.
- **Tag the eval pairs with the language that was spoken,** not the one detected; score the detector on its own. The checker trusts `lang`.

## Code-switching

- Bilingual users mix languages inside one sentence: Spanish-English in the US, Hindi-English in India, Arabic with English or French. It is normal speech, not noise: give it its own slice (`code_switch`), scoped to the language (`lang=es/code_switch`).
- Tag a code-switched utterance with its main language, the one whose grammar the sentence follows (`"lang": "en"` for an English sentence with an Arabic name). The `en` profile folds Arabic-script spelling variants and Arabic-Indic digits inside it; under the generic profile, turn on its Arabic-script folds, or give the other spelling as a second reference.
- Decide in the transcription guide how a borrowed word is written (in its own script, or transliterated), and give the other form as a second reference, because engines do both.
- Check that the recogniser keeps the borrowed words in the script your references use; a transliterated word costs a whole word in WER.
- For TTS, decide whether borrowed words are pronounced as in their source language, and mark them with SSML `lang` where the engine supports it (`references/tts.md`).

## Normalisation per locale

- Declare a profile for every language in the pairs; a language without one is scored raw and fails `VOI-01`. Keys are lower-case primary subtags: `en-GB` and `en-US` both use `en`; regional differences go in slices (`accent`, `dialect`).
- `en` and `ar` have their own profiles. Every other language uses the generic profile (`nfkc`, `strip_format_controls`, `digits_to_western`, `casefold`, `split_digits`, `strip_punctuation`, and the Arabic-script folds `strip_diacritics`, `strip_tatweel`, `unify_alef`, `alef_maqsura_to_ya`, off in `standard`; `references/asr-and-normalisation.md`).
- The generic profile does not know a language's contractions, number words, elisions or accents. Read a sample of normalised text before you trust a score, and add second references where two writings are both right.
- Languages written without spaces between words (Chinese, Japanese, Thai) make WER meaningless: report CER, and set limits on `max_cer`.

```json
{"default_lang": "en", "normalisation": {"en": "standard", "es": "standard", "ar": "standard"},
 "required_slices": {"lang": ["en", "es", "ar"], "lang=es/code_switch": ["none", "en"]},
 "slice_limits": {"lang=es": {"max_wer": 0.15}, "lang=ar": {"max_wer": 0.30, "max_cer": 0.12}}}
```

The limits here are illustrative own settings, not targets.

## Locale details beyond the transcript

- **Numbers, dates, times and currency** are spoken and written differently per locale; verbalise them with the locale's rules before synthesis (`references/tts.md`).
- **Voices.** Pick a voice native to the locale; keep it for the whole conversation, and switch only when the user switches language on purpose.
- **Prompts and read-backs** are translated and reviewed by native speakers, not machine-translated at run time for critical confirmations.
- **Right-to-left display** (Arabic, Hebrew, Persian, Urdu) needs isolates around numbers and opposite-direction text, but only where such text is actually shown (`references/bidi-display.md`).
- **Consent and recording notices** are given in the caller's language (`references/accessibility-and-privacy.md`).
