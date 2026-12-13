# Normalisation and metrics

Arabic text can be spelled several ways without changing the word. Score raw text and two engines that recognised the same words get different WER because of spelling habits. Declare one normalisation, apply it to references and hypotheses alike, and print it beside every score.

## The steps the checker offers

The checker always applies Unicode NFC first (canonical composition, so a letter typed as alef plus a combining hamza equals the single letter أ) and always splits on white space at the end. Every other step is declared in the config as true or false and runs in this order:

| Step | What it changes | Turn it off when |
| --- | --- | --- |
| `nfkc` | Compatibility forms become ordinary letters: Arabic presentation forms (U+FB50 to U+FDFF, U+FE70 to U+FEFF) and ligatures such as ﻻ become their letters. | Rarely; text from legacy systems needs it most. |
| `strip_format_controls` | Removes invisible format characters (Unicode category Cf): LRM, RLM, the Arabic letter mark U+061C, isolates, ZWJ, ZWNJ, a stray byte-order mark. They count as characters in CER otherwise. | Never for scoring. |
| `strip_diacritics` | Removes every nonspacing mark in U+0600 to U+08FF: the harakat U+064B to U+0652 (tanwin, fatha, damma, kasra, shadda, sukun), superscript alef U+0670, and Quranic annotation marks. | You are evaluating diacritised output itself (a TTS front end); score that separately. |
| `strip_tatweel` | Removes tatweel U+0640, the letter-stretching stroke. | Never for scoring. |
| `unify_alef` | آ U+0622, أ U+0623, إ U+0625 and ٱ U+0671 become ا U+0627. | Hamza placement is what you are testing. |
| `alef_maqsura_to_ya` | ى U+0649 becomes ي U+064A. | Your references spell the two apart on purpose. |
| `ta_marbuta_to_ha` | ة U+0629 becomes ه U+0647. | Your references and engines agree on ta marbuta. |
| `hamza_carriers` | ؤ U+0624 becomes و, ئ U+0626 becomes ي. | Usually off: turn it on only when transcribers disagree on these. |
| `digits_to_western` | Arabic-Indic digits U+0660 to U+0669 and Extended Arabic-Indic (Persian and Urdu) digits U+06F0 to U+06F9 become 0 to 9. | Digit shape itself is under test. |
| `casefold` | Latin letters of code-switched words lose case ("Email" equals "email"). | Never for Arabic-script scoring. |
| `strip_punctuation` | Every punctuation character (Unicode category P), including ، ؛ ؟ and ۔, becomes a word break. | You are scoring punctuation; do that as its own metric. |

The alef, alef maqsura and ta marbuta mappings are the same characters as CAMeL Tools' `normalize_alef_ar`, `normalize_alef_maksura_ar` and `normalize_teh_marbuta_ar`. CAMeL Tools' `dediac_ar` removes U+064B to U+0652 and U+0670 only; the checker's `strip_diacritics` also removes the other nonspacing marks of the Arabic blocks. The Open Universal Arabic ASR Leaderboard paper removes punctuation and diacritics, normalises hamza and madda forms, and turns Eastern Arabic digits into Western ones; if you compare with its numbers, match those steps and say what you did about ta marbuta and alef maqsura, which it does not mention.

## A generic normaliser can break Arabic

Read any normaliser before you reuse it on Arabic. Whisper's open-source `BasicTextNormalizer` replaces every character of the Unicode mark, symbol and punctuation categories with a space after NFKC by default, so a diacritised كَتَبَ becomes three separate letters and one word turns into three errors. Its diacritics option decomposes text (NFKD) and then drops nonspacing marks, which also removes the hamza from أ and إ, because NFKD splits them into alef plus a combining hamza. Both behaviours were checked by running the same Unicode operations with Python's `unicodedata` on those words. Fold hamza forms on purpose, with `unify_alef`, and declare it.

## What normalisation cannot fix

- Number words against digits: خمسة and 5. Pick one convention for references; give a second reference where both are right.
- Transliteration against Latin script: ايميل and email. Allow both through multiple references.
- Dialect spellings with no standard: Egyptian ده and دا, Gulf and Levantine spellings of the same word. The MGB-3 challenge collected four transcriptions per test utterance because dialectal Arabic has no clearly defined orthography; it scored a multi-reference WER (a word counts as right if any reference has it in that form) and an average WER over the references. The checker scores the single closest reference per metric, which is simpler and is not the same number as MGB-3's multi-reference WER; say which one you report.
- Clitic segmentation choices in references: decide whether the article and prefixes stay attached (they do in normal spelling) and keep it that way.

## WER, CER and Arabic morphology

- WER is word edits (substitutions, deletions, insertions) over reference words. CER is character edits over reference characters, counting one space between words.
- Arabic writes many words as one token: the conjunctions و and ف, the prepositions ب, ل and ك, the article ال and pronoun suffixes attach to the word (وبالمدرسة is one token). One wrong clitic makes the whole token a word error, so WER punishes near misses as hard as complete misses. CER shows how close the output was. Report both, and decide on both.
- Pool over a slice: total edits over total reference units. Averaging per-utterance rates lets one short utterance weigh as much as a long one.
- A reference that is empty after normalisation adds its insertions to the edits and nothing to the reference count; a slice with no reference text at all has no rate (`null`), and a limit on it fails.

## Sources

Open Universal Arabic ASR Leaderboard (Wang, Alhmoud and Alqurishi, arXiv:2412.13788); Speech Recognition Challenge in the Wild: Arabic MGB-3 (Ali, Vogel and Renals, arXiv:1709.07276); CAMeL Tools source code (normalize and dediac modules); Whisper's text normaliser source code. Statuses are in the repository's SOURCES.md.
