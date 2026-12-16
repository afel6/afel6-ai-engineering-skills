# TTS: SSML, lexicons, verbalisation and a consistent voice

A synthesiser reads whatever text it gets. Numbers, dates, codes and names are where it goes wrong, and a listener cannot scroll back. Decide how each kind of value is spoken, write it down, and test it with listeners.

## SSML

The W3C Speech Synthesis Markup Language 1.1 (Recommendation, 7 September 2010) gives the elements most engines accept in some form:

| Element | Use |
| --- | --- |
| `say-as` | Says how to read a value: `interpret-as` with a `format`. SSML 1.1 does not list the values; the W3C Note "SSML 1.0 say-as attribute values" (26 May 2005) defines `date` (formats such as `mdy`, `dmy`, `ymd`), `time`, `telephone`, `characters`, `cardinal` and `ordinal`. Engines add their own; check yours. |
| `sub` | Speaks the `alias` instead of the written text: `<sub alias="World Wide Web Consortium">W3C</sub>`. |
| `phoneme` | Gives a pronunciation in a phonetic alphabet (`ph`, `alphabet` such as IPA). |
| `lexicon` and `lookup` | Load an external pronunciation lexicon (PLS by default) and apply it to the text inside. |
| `break`, `prosody`, `emphasis` | Pauses, rate, pitch and volume. Use a break before a long number and between its groups. |
| `lang` | Marks a phrase in another language inside the text. |

Every vendor supports a different subset and adds its own tags. Keep the SSML you emit in templates you test, and fall back to plain verbalised text when an engine ignores a tag.

## Pronunciation lexicons

- The W3C Pronunciation Lexicon Specification (PLS) 1.0 (Recommendation, 14 October 2008) is an XML lexicon that ASR and TTS engines can share: a `lexeme` holds the written forms (`grapheme`) and either a pronunciation (`phoneme`) or a spoken spelling (`alias`).
- Keep one lexicon for your product's names, places, brands, acronyms and loanwords, in version control. Add every word a listener or a customer flags, with a test sentence.
- Decide per acronym: spelled out ("A-P-I"), read as a word ("NASA"), or expanded.

## Verbalise before synthesis

Turn values into words yourself, or mark them with `say-as`, per locale. Never rely on the engine's guess for a value the user must act on.

- **Numbers.** Cardinals and ordinals; whether "1,250" is read with an "and" ("one thousand two hundred and fifty") is a locale choice to write down; years read as "twenty twenty-six".
- **Dates.** 03/04/2026 is 4 March in the US and 3 April in the UK. Store dates as ISO 8601 and render them with the user's locale; read them as "March fourth", never as digits.
- **Times.** Choose 12-hour with "a.m." and "p.m." or 24-hour per locale, and say the time zone when it can differ from the user's.
- **Currency.** "$5.50" is "five dollars and fifty cents"; say the currency when it can be ambiguous (US, Canadian or Australian dollars).
- **Codes the user must copy** (phone, account, booking and card numbers, one-time codes): read them one character at a time, in groups, with a pause between groups, and offer to repeat. Never read them as one large number.
- **Letters.** For spelled codes, use a spelling alphabet ("B as in bravo") where letters sound alike (B, D, E, P, T, V).
- **Units, abbreviations and symbols.** "St." is "Street" or "Saint", "Dr." "Doctor" or "Drive": expand them from context before synthesis.

## A consistent voice

- Keep one voice, speaking rate and lexicon for the whole conversation; a voice that changes mid-call sounds like a different agent.
- Pin the voice and the engine version; a vendor's voice update is a change to test like any other.
- Match the voice to the locale and to the language the user chose (`references/locales.md`).
- Treat a cloned or custom voice as personal data of the speaker it came from, with that speaker's written consent (`references/accessibility-and-privacy.md`).

## Testing TTS

- Build a fixed list for your domain: names, numbers, dates, amounts, codes, acronyms and the homographs your text holds ("read", "live", "lead"). Every candidate engine reads it; listeners mark each item right or wrong.
- Re-transcribing TTS audio with your recogniser and scoring CER is a cheap regression check between TTS versions, not a quality score.
- Arabic TTS (diacritisation, number agreement, regional month names and currencies) is in `references/arabic.md`.

## Sources

W3C Speech Synthesis Markup Language (SSML) Version 1.1; W3C Note "SSML 1.0 say-as attribute values"; W3C Pronunciation Lexicon Specification (PLS) Version 1.0. Verify current requirements against the specification version you implement.
