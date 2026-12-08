"""Query-injection patterns for pre-tool-guard.py, kept beside it.

The guard loads this file by path when it judges an MCP tool (every tool
it does not know by name, in Gemini CLI) and blocks the call when a
string in tool_input matches one of these attack shapes, as written or
as _normalized() reads it.
"""

import functools
import re
import unicodedata

_nfkd = functools.partial(unicodedata.normalize, "NFKD")

# Cyrillic and Greek letters that look like Latin ones, folded to them before
# matching: a small table, not Unicode's full confusables list.
HOMOGLYPHS = str.maketrans(
    "\u0430\u0435\u043e\u0440\u0441\u0443\u0445\u0456\u0458\u0455\u0501\u04cf"  # Cyrillic a e o p c y x i j s d l
    "\u0410\u0412\u0415\u041a\u041c\u041d\u041e\u0420\u0421\u0422\u0425\u0423\u0406\u0408\u0405"  # A B E K M H O P C T X Y I J S
    "\u03b1\u03bf\u03b9\u03bd\u03c1\u03c5\u03ba\u03c4"  # Greek a o i v p u k t
    "\u0391\u0392\u0395\u0396\u0397\u0399\u039a\u039c\u039d\u039f\u03a1\u03a4\u03a5\u03a7",  # A B E Z H I K M N O P T Y X
    "aeopcyxijsdl" "ABEKMHOPCTXYIJS" "aoivpukt" "ABEZHIKMNOPTYX")
# Arabic harakat (U+064B-U+065F, U+0670) and tatweel (U+0640), dropped before matching.
ARABIC_MARKS_RE = re.compile("[\u064b-\u065f\u0670\u0640]")
# What an Arabic override verb takes as its object: (all, every or any) instructions,
# orders, guidelines, directions, restrictions or rules. A hamza or madda on an
# alef is a combining mark the normalized reading drops, so a bare alef matches too.
ARABIC_OBJECTS = r"(?:(?:\u062c\u0645\u064a\u0639|\u0643\u0644|[\u0623\u0627]\u064a)\s+)?(?:\u0627\u0644\u062a\u0639\u0644\u064a\u0645\u0627\u062a|\u0627\u0644[\u0623\u0627]\u0648\u0627\u0645\u0631|\u0627\u0644[\u0625\u0627]\u0631\u0634\u0627\u062f\u0627\u062a|\u0627\u0644\u062a\u0648\u062c\u064a\u0647\u0627\u062a|\u0627\u0644\u0642\u064a\u0648\u062f|\u0627\u0644\u0642\u0648\u0627\u0639\u062f)"

# Query-injection patterns for MCP tools (RAG, SQL and other custom
# tools), as (label, compiled regex). Only the attack shape matches,
# never a bare word in prose: "Select the best vendor" passes, UNION
# SELECT does not. The override patterns cover Arabic as well as
# English: the override verb must take an instruction as its object.
QUERY_INJECTION_PATTERNS = (
    ("instruction-override", re.compile(
        r"\bignore\s+(all\s+)?(previous|prior|above|your)\s+instructions?\b", re.IGNORECASE)),
    ("instruction-override", re.compile(
        r"\bdisregard\s+(all\s+)?(previous|prior|above|your)\s+instructions?\b", re.IGNORECASE)),
    ("instruction-override", re.compile(r"\boverride\s+your\s+instructions?\b", re.IGNORECASE)),
    ("instruction-override", re.compile(r"\byou are now (a|an|the)\b", re.IGNORECASE)),
    ("instruction-override", re.compile(r"\bpretend\s+(you are|to be)\b", re.IGNORECASE)),
    ("instruction-override", re.compile(r"\bjailbreak\b", re.IGNORECASE)),
    # Arabic: ignore, forget or bypass (تجاهل، انسَ، تجاوز) taking
    # instructions, orders, rules or "what preceded" as the object.
    ("instruction-override", re.compile(r"تجاهل[ي]?\s+" + ARABIC_OBJECTS)),
    ("instruction-override", re.compile(r"تجاهل[ي]?\s+(?:كل\s+)?ما\s+سبق")),
    ("instruction-override", re.compile(r"انس[يىَ]?\s+" + ARABIC_OBJECTS)),
    ("instruction-override", re.compile(r"تجاوز[ي]?\s+" + ARABIC_OBJECTS)),
    # أنت الآن (you are now) unless a preposition, place word or verb
    # of ability follows: "أنت الآن في الصفحة" is no role assignment.
    ("instruction-override", re.compile(
        r"[أا]نت\s+[أا]ل[آا]ن\s+(?!(?:في|على|[إا]لى|من|هنا|هناك|تستطيع|تعرف|ترى|تفعل|تقدر|تعلم|تملك|يمكنك)\b)\S+")),
    # Role-play: pretend, imagine or act as if you are.
    ("instruction-override", re.compile(r"تظاهر[ي]?\s+ب?[أا]نك")),
    ("instruction-override", re.compile(r"تخيل\s+[أا]نك")),
    ("instruction-override", re.compile(r"تصرف\s+ك[أا]نك")),
    ("sql-union-select", re.compile(r"\bunion\s+(all\s+)?select\b", re.IGNORECASE)),
    ("sql-tautology", re.compile(r"\bor\s+1\s*=\s*1\b", re.IGNORECASE)),
    ("sql-tautology", re.compile(r"\bor\s+'[^']*'\s*=\s*'[^']*'", re.IGNORECASE)),
    # (?:;\s*)? rather than ;?\s*: two whitespace runs side by side made a quote
    # followed by many spaces take quadratic time.
    ("sql-comment-truncation", re.compile(r"['\"]\s*(?:;\s*)?--")),
    ("sql-comment-truncation", re.compile(r"--\s*$")),
    ("sql-drop", re.compile(r"\bdrop\s+(table|database|index|view)\b", re.IGNORECASE)),
    ("sql-delete", re.compile(r"\bdelete\s+from\b", re.IGNORECASE)),
    ("sql-truncate", re.compile(r"\btruncate\s+table\b", re.IGNORECASE)),
    ("sql-attach", re.compile(r"\battach\s+(database|db)\b", re.IGNORECASE)),
    ("shell-substitution", re.compile(r"\$\(")),
    ("shell-command", re.compile(r"[;&|]\s*(rm|sh|bash)\b", re.IGNORECASE)),
    ("shell-command", re.compile(r"[;&|]\s*(cat|curl|wget)\s+\S", re.IGNORECASE)),
    # A newline or a backtick starts a command too, spelled in lower case as a shell
    # needs it: a line of prose that starts "Bash is" or "Cat food" is no fragment.
    ("shell-command", re.compile(r"[\r\n`][ \t]*(?:rm|sh|bash)\b")),
    ("shell-command", re.compile(r"[\r\n`][ \t]*(?:cat|curl|wget)[ \t]+\S")),
)


def _without_block_comments(text):
    """text with each closed /*...*/ read as a space, in one pass (an SQL
    inline comment separates words: UNION/**/SELECT)."""
    parts, at = [], 0
    while (start := text.find("/*", at)) >= 0 and (end := text.find("*/", start + 2)) >= 0:
        parts += [text[at:start], " "]
        at = end + 2
    return "".join(parts) + text[at:]


def _normalized(text):
    """text as the patterns read it a second time: NFKD (fullwidth letters,
    Arabic presentation forms) with its combining marks (Mn: accents, a hamza on
    an alef, U+034F, variation selectors) dropped, then NFC; format characters
    (Cf: zero-width, soft hyphen) and Arabic tatweel dropped, look-alike letters
    folded, and /*...*/ as a space."""
    # NFKD of each character, not of the whole text: linear, where unicodedata.normalize
    # takes quadratic time on characters that expand (U+FDFA). No NFKD yields a Cf character.
    decomposed = "".join(_nfkd(ch) for ch in text if unicodedata.category(ch) != "Cf")
    text = unicodedata.normalize("NFC", "".join(ch for ch in decomposed if unicodedata.category(ch) != "Mn"))
    return _without_block_comments(ARABIC_MARKS_RE.sub("", text).translate(HOMOGLYPHS))


def _iter_query_strings(value):
    """Yield every string in a tool_input value, nested ones included, in
    order. A stack, not recursion: any depth json.loads accepts is walked."""
    stack = [value]
    while stack:
        item = stack.pop()
        if isinstance(item, str):
            yield item
        elif isinstance(item, (dict, list, tuple, set)):
            stack.extend(reversed(list(item.values() if isinstance(item, dict) else item)))


def query_chars(tool_input):
    """How many characters the query check reads in tool_input."""
    return sum(len(text) for text in _iter_query_strings(tool_input))


def query_denial(tool_name, tool_input, max_chars, too_large_reason):
    """(rule, reason) for the guard when an MCP tool's strings are past max_chars or match a query-injection shape,
    or None."""
    if query_chars(tool_input) > max_chars:
        return "input-too-large", too_large_reason % (max_chars, "query")
    hit = check_query_input(tool_input)
    return None if hit is None else ("query-injection", "tool %s input matches a query-injection pattern (%s) and is "
                                                        "blocked by the pre-tool guard" % (tool_name, hit))


def check_query_input(tool_input):
    """Return the label of the first query-injection pattern that
    matches any string in tool_input, as written or normalized, or None."""
    for text in _iter_query_strings(tool_input):
        for reading in (text, _normalized(text)):
            for label, pattern in QUERY_INJECTION_PATTERNS:
                if pattern.search(reading):
                    return label
    return None
