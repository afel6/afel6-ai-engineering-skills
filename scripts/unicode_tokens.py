"""Unicode-aware word tokenisation shared by rag-eval.py and memory-eval.py.

One tokeniser for both scripts, so a word that counts as a content
word in one never silently vanishes in the other. The old pattern
``[a-z0-9]+`` stripped every non-ASCII character: a pure-Arabic claim
yielded no content words at all, and a pure-Arabic expected answer
normalised to the empty string. This pattern keeps the Latin range
and adds the Arabic script range U+0600-U+06FF, which covers Arabic
letters and the Eastern Arabic numerals ٠-٩ (U+0660-U+0669).

What it does NOT do: it applies no diacritic stripping and no
letter-variant normalisation. A word written with diacritics is a
different token from the same word without them, and an Alef variant
is a different token from a bare Alef — neither skill states a rule
for those, so this module invents none. Matching is exact on the
tokens as written.
"""

import re

# Arabic letters, marks and digits only. The punctuation inside the
# Arabic block is left out, so it ends a word the way "?" and ","
# do in Latin text: U+0600-U+061F (number signs, the Arabic comma
# U+060C, semicolon U+061B, question mark U+061F), U+066A-U+066D
# (percent, decimal and thousands separators, star) and U+06D4
# (full stop).
TOKEN_RE = re.compile(r"[a-z0-9\u0620-\u0669\u066e-\u06d3\u06d5-\u06ff]+")


def word_tokens(text):
    """Lowercase word tokens of text, in order, duplicates kept."""
    return TOKEN_RE.findall((text or "").lower())
