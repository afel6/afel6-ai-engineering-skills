# Arabic TTS: diacritisation, verbalisation, voices

## Diacritise for pronunciation

- Arabic is mostly written without short vowels, so a TTS engine must guess them. The same letters علم read as عِلْم (knowledge), عَلَم (flag) or عَلِمَ (he knew); the sentence decides. Run a diacritiser before synthesis (the engine's own or a separate one) and test it on your text, not on news text.
- Decide whether the voice reads MSA case endings (formal reading) or drops them at the end of phrases as most speakers do, and check that the diacritiser follows that choice.
- Dialects have no standard diacritisation. Test a dialect voice with native speakers of that dialect, on sentences written the way your product writes them.
- Keep a pronunciation lexicon for names, places, brands and loanwords, and add every word a listener flags.
- Build a fixed list of hard words for your domain (homographs, names, numbers) and have every candidate engine read it; native listeners mark each item right or wrong.

## Verbalise numbers, dates, times and currency

Turn them into words before synthesis, per dialect, and test the output with a native speaker.

- MSA counting changes the noun with the number: one follows the noun (كتاب واحد), two is usually the dual (كتابان), three to ten take a plural noun and the opposite gender of the noun (ثلاثة كتب, ثلاث سيارات), eleven to ninety-nine take a singular noun (أحد عشر كتابًا), and hundreds and thousands take a singular noun (مئة كتاب). Dialects drop case endings and simplify agreement, each in its own way.
- Month names differ by region: يناير، فبراير in Egypt and the Gulf; كانون الثاني، شباط in the Levant and Iraq; جانفي، فيفري in Tunisia and Algeria; Morocco has its own forms such as يوليوز and غشت. Some users and documents also use Hijri dates; say which calendar a date is in.
- Times: decide between a 12-hour reading with صباحًا or مساءً and a 24-hour reading, and match the dialect's way of saying halves and quarters.
- Currency: verbalise the symbol or code (ر.س, SAR, د.إ, AED) as the currency's name with its dual and plural (ريال، ريالان، ريالات; درهم، دراهم; دينار، دنانير; جنيه، جنيهات) and its sub-unit (هللة, فلس, قرش).
- Digit strings the user must copy (phone, account, booking and card numbers) are read one digit at a time, in groups, and confirmed. Never read them as one large number.
- Western and Arabic-Indic digits must verbalise the same way; normalise digit shape before the verbaliser.

## Voices and dialects

- Offer a voice in the dialect your users speak, or answer in MSA on purpose; record which, per market.
- Keep the voice consistent within a call: switching dialect or gender mid-call confuses users.
- Code-switched replies: decide whether English or French words are pronounced as in the source language or adapted, and test brand names with native listeners.
- Treat a cloned or custom voice as personal data of the speaker it came from, with that speaker's written consent (`references/privacy-and-consent.md`).

The checker does not judge TTS. Its CER can serve as a regression check when you re-transcribe TTS audio with your ASR, nothing more.
