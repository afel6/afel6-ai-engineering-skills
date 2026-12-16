# Arabic as a supported locale

Arabic is a family of spoken varieties beside one written standard. A vendor's "Arabic" result is one number; your users speak several dialects, mix in English or French, and read numbers in two digit shapes. Everything in the main skill still applies; this file adds what Arabic needs. Use it only for utterances whose language is Arabic (`"lang": "ar"`).

## Dialect inventory

Inventory what your users speak from your own traffic, recordings or recruitment, and name the slices the same way in every eval (`lang=ar/dialect`).

| Group | Where it is spoken | What to test |
| --- | --- | --- |
| MSA (Modern Standard Arabic) | News, speeches, read text, formal calls | The baseline most engines know best; few users speak it in conversation. |
| Gulf (Khaliji) | Kuwait, UAE, Qatar, Bahrain, Oman, eastern Saudi Arabia | English loanwords. |
| Najdi and Hijazi | Central (Najdi) and western (Hijazi) Saudi Arabia | Not Gulf: Glottolog lists Najdi as its own variety beside Gulf, and Hijazi on another branch of Arabian Peninsula Arabic. Give each its own slice if you serve Saudi users. |
| Egyptian | Egypt | Its own spellings in transcripts (no standard orthography). |
| Levantine | Syria, Lebanon, Jordan, Palestine | Arabic-English and, in Lebanon, Arabic-French mixing. |
| Iraqi | Iraq | Its own slice; do not fold it into Gulf or Levantine without measuring. |
| Maghrebi | Morocco, Algeria, Tunisia, Libya | Arabic-French mixing and loanwords; test each country you serve. |

Dialect identification is hard: MGB-3 ran a five-class task (Egyptian, Levantine, Gulf, North African, MSA); MGB-5 moved to 17 country-level dialects, as an MGB-5 system paper describes the task (Miao and McLoughlin, arXiv:1912.09003).

## Routing and code-switching

- One model for every dialect is simplest; keep it while every required dialect slice meets its limit. Route by dialect only when one model fails a dialect another handles, and measure the dialect classifier's confusion matrix and the end-to-end rates with routing against without.
- A known dialect (account region, earlier calls, an explicit choice) beats detection; fall back to the general model when detection is unsure (`references/locales.md`).
- Gulf and Levantine speakers mix English, Maghrebi and many Lebanese speakers mix French, inside one sentence. Give it a slice (`lang=ar/code_switch`) and give both written forms of a borrowed word as references (ايميل and email).

## Choosing engines: public results shortlist, they do not choose

- The Open Universal Arabic ASR Leaderboard (Wang, Alhmoud and Alqurishi, arXiv:2412.13788) runs open Arabic ASR models zero-shot on multi-dialect test sets (SADA, Common Voice 18.0, MASC clean and noisy, MGB-2) and reports WER and CER. The authors report that every model they ran does best on MSA and clearly worse on dialects such as Egyptian and Khaliji (the authors' own evaluation).
- MGB-2 (Ali and colleagues, arXiv:1609.05625) is broadcast speech from Aljazeera programmes; it tells you about broadcast audio, not phone calls.
- Whisper (Radford and colleagues, arXiv:2212.04356) and MMS (Pratap and colleagues, arXiv:2305.13516, ASR and TTS for 1,107 languages) report results per language. A result for "Arabic" from either does not tell you a dialect's result on your channel.

## The Arabic profile

Declare `"ar": "standard"` or every step. The checker applies NFC first and splits on white space last; the steps run in this order:

| Step | What it changes | Turn it off when |
| --- | --- | --- |
| `nfkc` | Arabic presentation forms (U+FB50 to U+FDFF, U+FE70 to U+FEFF) and ligatures such as ﻻ become their letters. | Rarely. |
| `strip_format_controls` | Removes Cf characters: LRM, RLM, the Arabic letter mark U+061C, isolates, ZWJ, ZWNJ. | Never for scoring. |
| `strip_diacritics` | Removes every nonspacing mark in U+0600 to U+08FF: harakat U+064B to U+0652, superscript alef U+0670, Quranic marks. | You score diacritised output itself (a TTS front end). |
| `strip_tatweel` | Removes tatweel U+0640. | Never for scoring. |
| `unify_alef` | آ أ إ ٱ (U+0622, U+0623, U+0625, U+0671) become ا U+0627. | Hamza placement is under test. |
| `alef_maqsura_to_ya` | ى U+0649 becomes ي U+064A. | Your references spell them apart on purpose. |
| `ta_marbuta_to_ha` | ة U+0629 becomes ه U+0647. Off in `standard`. | References and engines agree on ta marbuta. |
| `hamza_carriers` | ؤ U+0624 becomes و, ئ U+0626 becomes ي. Off in `standard`. | Usually off; on only when transcribers disagree. |
| `digits_to_western` | Arabic-Indic U+0660 to U+0669 and Extended Arabic-Indic U+06F0 to U+06F9 become 0 to 9. | Digit shape itself is under test. |
| `casefold` | Latin letters of code-switched words lose case. | Never. |
| `split_digits` | Puts a space between adjacent digits, so every number scores digit by digit. | You count a whole number as one word. |
| `strip_punctuation` | Every punctuation character, including ، ؛ ؟ and ۔, becomes a word break. | You score punctuation separately. |

- The alef, alef maqsura and ta marbuta mappings are the characters of CAMeL Tools' `normalize_alef_ar`, `normalize_alef_maksura_ar` and `normalize_teh_marbuta_ar`; its `dediac_ar` removes U+064B to U+0652 and U+0670 only. The Open Universal Arabic ASR Leaderboard removes punctuation and diacritics, normalises hamza and madda forms and turns Eastern Arabic digits Western; to compare with its numbers, match those steps and say what you did about ta marbuta and alef maqsura, which it does not mention.
- Read a generic normaliser before you reuse it on Arabic. Whisper's `BasicTextNormalizer` replaces every mark, symbol and punctuation character with a space after NFKC, so a diacritised كَتَبَ becomes three letters; its diacritics option decomposes text (NFKD) and drops nonspacing marks, which also removes the hamza from أ and إ. Both were checked by running the same `unicodedata` operations on those words.
- Normalisation cannot fix number words against digits (خمسة and 5), transliteration (ايميل and email) or dialect spellings with no standard (Egyptian ده and دا): give a second reference. The MGB-3 challenge collected four transcriptions per test utterance for that reason and scored a multi-reference WER; the checker scores the single closest reference, which is not the same number, so say which you report.

## CER beside WER

Arabic writes clitics into the word: the conjunctions و and ف, the prepositions ب, ل and ك, the article ال and pronoun suffixes (وبالمدرسة is one token). One wrong clitic makes the whole token a word error, so WER punishes near misses as hard as complete misses. Report CER beside every Arabic WER (`VOI-02` warns when it is missing), and set `max_cer` on Arabic slices.

## Arabic TTS

- Arabic is mostly written without short vowels: علم can be عِلْم (knowledge), عَلَم (flag) or عَلِمَ (he knew). Diacritise before synthesis and test the diacritiser on your text; decide whether the voice reads MSA case endings or drops them at phrase ends.
- Verbalise numbers per dialect. In MSA the counted noun changes with the number (كتاب واحد، كتابان، ثلاثة كتب، أحد عشر كتابًا، مئة كتاب) and three to ten take the opposite gender of the noun; dialects simplify this, each in its own way.
- Month names differ by region: يناير in Egypt and the Gulf, كانون الثاني in the Levant and Iraq, جانفي in Tunisia and Algeria; some users use Hijri dates, so say which calendar a date is in.
- Currency: say the name with its dual and plural (ريال، ريالان، ريالات; درهم، دراهم; دينار، دنانير) and its sub-unit (هللة, فلس, قرش). Western and Arabic-Indic digits must verbalise the same way.
- Pick a voice in the user's dialect, or MSA on purpose, and keep it for the call; test with native listeners per dialect.

## Data protection in Arabic-speaking markets

- Saudi Arabia's Personal Data Protection Law (Royal Decree M/19, amended by Royal Decree M/148), in force since 14 September 2023 and overseen by SDAIA, lists biometric data as sensitive data.
- The UAE's Federal Decree-Law No. 45 of 2021 on the Protection of Personal Data includes biometric data in sensitive personal data. Free zones can have their own regimes; check which applies.
- Give the recording notice in the caller's dialect or in MSA, and redact Arabic number words and both digit shapes before labelling (`references/accessibility-and-privacy.md`).

## Display

Arabic transcripts on a screen need direction set per line and isolates around numbers and English words: `references/bidi-display.md`. Those rules, and the checker's `VOI-06` to `VOI-08`, apply only where Arabic (or other right-to-left) text is shown.

## Sources

Open Universal Arabic ASR Leaderboard (arXiv:2412.13788); Arabic MGB-3 (Ali, Vogel and Renals, arXiv:1709.07276); MGB-2 (arXiv:1609.05625); Miao and McLoughlin (arXiv:1912.09003); Whisper (arXiv:2212.04356); MMS (arXiv:2305.13516); CAMeL Tools and Whisper normaliser source code; Glottolog's entries for Hijazi, Najdi and Gulf Arabic; DLA Piper's Data Protection Laws of the World pages for Saudi Arabia and the UAE (a law firm's summary, not the official text). Statuses are in the repository's source notes in the full repository.
