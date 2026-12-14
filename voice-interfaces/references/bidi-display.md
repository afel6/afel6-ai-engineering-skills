# Showing Arabic transcripts: bidirectional text

This file applies only where Arabic, or other right-to-left text, is actually shown. An English-only product needs none of it, and the checker reads a display string only when its pair is Arabic, its `display_dir` is `rtl`, it holds a right-to-left letter, or it holds an RLO override, which draws even Latin letters and digits right to left (`Order <RLO>1234<PDF>` shows 4321).

Arabic runs right-to-left; Latin words, digits and most code run left-to-right. Every screen and every plain-text channel that shows a transcript has to resolve the two, and the Unicode Bidirectional Algorithm (UAX #9, read in its Unicode 18.0.0 revision) decides how. Know the few rules that cause most transcript bugs.

## The rules behind most bugs

- **Line direction.** A paragraph takes the direction of its first strong character (a Latin letter, or a Hebrew or Arabic one), skipping text inside isolates (rules P2 and P3). HTML `dir="auto"` does the same and skips `<bdi>` content. An Arabic line that starts with "OK" is laid out left-to-right; the W3C article on structural markup calls this "not foolproof".
- **Digits after Arabic letters.** European digits whose nearest strong character before them is an Arabic letter become Arabic numbers (rule W2). After Latin letters they become part of the Latin run (rule W7), so `iPhone 15` stays together.
- **Numbers and spaces.** Spaces and other neutrals between two numbers take the direction around them, and numbers count as right-to-left for this (rule N1). After Arabic text, `050 123 4567` or a hyphenated date `2026-12-13` is shown with its groups in reverse order. One common separator (comma, full stop, colon, slash, no-break space) between two numbers keeps them one number (rule W4), so `10:30` and `13/12/2026` stay whole.
- **Spillover.** In a left-to-right line, a number after an Arabic name attaches to the name and is drawn on its other side: `Reply from <Arabic name> - 5 replies` shows the 5 before the name. The W3C article on inline markup describes this as spillover and fixes it by isolating the name. Brackets do not stop it: inside a bracket pair digits count as right-to-left (rule N0), so `<Arabic name> (5)` still draws `(5)` on the name's left unless a Latin letter sits inside the brackets. An embedding (RLE ... PDF) does not stop it either, because the text after it starts at the embedding's level (rule X10); an isolate does.
- **Paragraph ends close everything.** A paragraph separator (a newline in plain text) ends every isolate and embedding (rule X8), so a control opened on one line and closed on the next is unbalanced.
- **Isolates, not embeddings.** UAX #9 encourages isolates in new documents, and the W3C article says the embedding controls do not isolate the text they surround, so it is best not to use them.

| Control | Code point | Use |
| --- | --- | --- |
| LRI, RLI, FSI | U+2066, U+2067, U+2068 | Open an isolate: left-to-right, right-to-left, or the direction of its own first strong character. |
| PDI | U+2069 | Close the isolate. |
| LRE, RLE, LRO, RLO | U+202A, U+202B, U+202D, U+202E | Older embeddings and overrides; avoid in new text. |
| PDF | U+202C | Closes an embedding or override, never an isolate. |
| LRM, RLM, ALM | U+200E, U+200F, U+061C | Invisible strong marks; an LRM after an Arabic name in an English line stops spillover. |

Write these controls with escapes in code (`\u2066`), never as literal invisible characters in source files.

## A transcript screen that stays right

- Give each segment its own element with `dir` set from the segment's language ("rtl" for Arabic, "ltr" for English or French). Use `dir="auto"` only for text whose language you do not know, and then check lines that start with a Latin word.
- Put speaker labels, timestamps and confidence badges in their own elements, and wrap every inserted value whose direction you do not control in `<bdi>` (or an element with `dir`).
- Wrap phone numbers, ids, dates and amounts in `<bdi dir="ltr">`, so the digit groups keep their order inside Arabic text.
- In channels with no markup (push notifications, SMS, title attributes, CSV exports, logs), use the Unicode isolates instead: the W3C article on inline markup says the isolate controls are for places where markup cannot be used.
- Strip isolates and marks before scoring: copied transcripts keep them, and they count as characters in CER (`strip_format_controls`, in every profile).
- Choose one digit shape per locale and user setting, Arabic-Indic or Western, and never mix shapes inside one number. Arabic-Indic digits (U+0660 to U+0669) and Persian digits (U+06F0 to U+06F9) also behave differently in bidi: the first are Arabic numbers, the second European numbers.
- Align with `text-align: start`, not `left`, so the alignment follows the direction.

## Test strings for every transcript surface

- An Arabic line that starts with an English word: `OK شكرا جزيلا`.
- An English line with an Arabic name followed by a count.
- An Arabic line with a phone number, a hyphenated date and a time.
- An Arabic line with a Latin brand and a model number: `اشتريت iPhone 15 جديد`.
- A line with a newline inside a highlighted span (an isolate that crosses lines).

Put the rendered strings in the pairs file's `display` field with their `lang` and `display_dir`, and run `python "${CLAUDE_SKILL_DIR}/scripts/voice-eval.py" pairs.jsonl --config eval-config.json`: `VOI-06`, `VOI-07` and `VOI-08` read them (rules in `references/eval-set-and-checker.md`). The checker reads Unicode controls, not HTML; check markup by eye on a real screen.

## Sources

Unicode Standard Annex #9, Unicode Bidirectional Algorithm (Unicode 18.0.0, revision 52); W3C Internationalization, "Inline markup and bidirectional text in HTML" and "Structural markup and right-to-left text in HTML". Statuses are in the repository's SOURCES.md.
