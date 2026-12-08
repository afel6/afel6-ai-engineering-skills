"""Shell syntax, for pre_tool_guard_shell.py beside it.

That file loads this one by path and passes its names on to pre-tool-guard.py: redirection words, $'...' quoting,
brace expansion, expansions inside a word, ${x:-word} operands, Bash glob matching, one reading of a whole command the
way Bash reads it (quotes, escapes, comments, substitutions, heredocs and which heredoc bodies may be data), and the
pipelines of Bash, PowerShell and cmd text, with the separators their quotes make text hidden, and the
command word that starts each PowerShell group. Without it every shell command and file tool call is blocked.
"""

import collections
import functools
import re
import shlex
import string
import sys

# A redirection with its file descriptor (2>, &>, 2>&1, <<<). One that ends in &N or &- names no target word.
REDIRECT_TOKEN = r"(?:\d+|&)?(?:<<<|<<-|<<|<>|>>|>\||<|>)(?:&(?:\d+-?|-)?)?"
REDIRECT_RE = re.compile(REDIRECT_TOKEN)
COMPLETE_REDIRECT_RE = re.compile(r".*&(?:\d+-?|-)")
# Bash's $'...' quoting and the escapes it decodes inside it.
ANSI_C_QUOTE_RE = re.compile(r"\$'((?:[^'\\]|\\.)*)'", re.S)
ANSI_C_ESCAPE_RE = re.compile(r"\\(x[0-9a-fA-F]{1,2}|u[0-9a-fA-F]{1,4}|U[0-9a-fA-F]{1,8}|[0-7]{1,3}|.)", re.S)
ANSI_C_LETTERS = {"a": "\a", "b": "\b", "e": "\x1b", "E": "\x1b", "f": "\f", "n": "\n", "r": "\r",
                  "t": "\t", "v": "\v", "\\": "\\", "'": "'", '"': '"', "?": "?"}
# A brace group a shell expands ({env,x}; ${x} is a parameter, not a group; an
# empty {} is text, also inside a group: {a,{}} is a and {}), and the most words one expands to.
BRACE_RE = re.compile(r"(?<!\$)\{((?:[^{}]|\{\})+)\}")
MAX_BRACE_WORDS = 1024
# Bash's {x..y[..step]} sequence of numbers or letters. One longer than
# MAX_SEQUENCE_WORDS is read as a * glob ({1..5000} in a for loop).
SEQUENCE_RE = re.compile(r"(-?\d+)\.\.(-?\d+)(?:\.\.(-?\d+))?|([A-Za-z])\.\.([A-Za-z])(?:\.\.(-?\d+))?")
MAX_SEQUENCE_WORDS = 64
# An expansion inside a word, in any of the three shells: Bash and PowerShell $name, ${...}, $(...), $env:NAME and
# $1/$@, a backtick substitution, and cmd's %NAME% (%PATH:~0,0% included). EXPANSION marks where one stood: its value
# may be any text, the empty string included. Nested ones are marked from the inside out, MAX_EXPANSION_PASSES deep.
WORD_EXPANSION_RE = re.compile(r"\$\{[^{}]*\}|\$\((?:[^()]|\([^()]*\))*\)|\$[A-Za-z_][A-Za-z0-9_]*"
                               r"(?::[A-Za-z_][A-Za-z0-9_]*)?|\$[0-9@*#?$!-]|`[^`]*`|%[^%\s/]+%")
EXPANSION = "\0"
MAX_EXPANSION_PASSES = 8
OPEN_EXPANSION_RE = re.compile(r"\$[({].*", re.S)
# ${name OP word}: the operators whose word the value may be (:- - := = :+ + :? ?),
# and ${name/pattern/replacement} with its / // /# /% forms.
PARAMETER_OPERATOR_RE = re.compile(r"(?:[A-Za-z_][A-Za-z0-9_]*|[0-9@*#?$!-])(?:\[[^\]]*\])?(:?[-=+?]|/[/#%]?)")
UNESCAPED_SLASH_RE = re.compile(r"(?<!\\)/")
# Bash's [:class:] names. upper and lower read as any letter: names are compared in lower case.
GLOB_CLASSES = {"alpha": "a-zA-Z", "upper": "a-zA-Z", "lower": "a-zA-Z", "alnum": "a-zA-Z0-9", "digit": "0-9",
                "xdigit": "0-9a-fA-F", "word": "a-zA-Z0-9_", "space": " \\t\\n\\r\\f\\v", "blank": " \\t",
                "punct": re.escape(string.punctuation), "print": "\\x20-\\x7e", "graph": "\\x21-\\x7e",
                "cntrl": "\\x00-\\x1f\\x7f", "ascii": "\\x00-\\x7f"}
# [:class:], [=c=] and [.c.] inside a bracket expression.
BRACKET_ITEM_RE = re.compile(r"\[([:=.])(.*?)\1\]")
# The most heredoc targets a glob word is matched against one by one (names_target).
MAX_GLOB_TARGETS = 16

# The commands whose text the quotes of a plain stage only write (hide_quoted_text).
ECHO_COMMANDS = ("echo", "printf")
# What quotes and escapes text, per dialect, when a pipe is looked for.
QUOTE_CHARS = {"bash": "'\"", "powershell": "'\"", "cmd": '"'}
ESCAPE_CHARS = {"bash": "\\", "powershell": "`", "cmd": "^"}
# Text through which a quoted string could run code or end differently in another shell: $ ` % ! (substitutions and
# variables), # (a comment), ^ (cmd's escape), a line break, a curly quote (a quote in PowerShell), \ before a quote.
CODE_RE = re.compile("[$`%!#^\r\n\u2018-\u201e]|\\\\[\"']")
# Inside quotes, the separators and groups below are text. hide_quoted_text swaps
# them for private-use characters so no split cuts there; SHOW puts them back.
HIDE = str.maketrans(";&|(){}", "\ue000\ue001\ue002\ue003\ue004\ue005\ue006")
HIDE_BRACES = str.maketrans("{}", "\ue005\ue006")
SHOW = {value: key for key, value in HIDE.items()}
# A quoted word whose braces are only text (a glob such as "src/*.{ts,tsx}") holds none of these.
WORD_BREAK_RE = re.compile(r"[\s;&|()]")
# A %{name} placeholder (curl -w "%{http_code}\n"): its braces are text in Bash quotes with no other FORMAT_BREAK_RE.
PLACEHOLDER_RE = re.compile(r"%\{[\w.:]+\}", re.ASCII)
FORMAT_BREAK_RE = re.compile("[;&|(){}$`!#^\r\n\u2018-\u201e]|\\\\[\"']")  # CODE_RE but %, and what splits
# The command word that starts a PowerShell group, past a call operator: (irm x), (& curl.exe x).
GROUP_HEAD_RE = re.compile(r"\s*(?:[&.]\s+)?([^\s()'\"`;|]*)")


class BraceOverflow(Exception):
    """An unquoted shell word expands past MAX_BRACE_WORDS words."""


class UnclosedQuote(Exception):
    """A quote or substitution is still open at the end of a Bash command."""


def _sequence(body):
    """The words of a {x..y[..step]} sequence body, or None when body is no
    sequence or makes more than MAX_SEQUENCE_WORDS words."""
    match = SEQUENCE_RE.fullmatch(body)
    if match is None:
        return None
    numbers = match.group(1) is not None
    first, last = (int(match.group(1)), int(match.group(2))) if numbers else map(ord, match.group(4, 5))
    step = abs(int((match.group(3) if numbers else match.group(6)) or 1)) or 1
    if abs(last - first) // step + 1 > MAX_SEQUENCE_WORDS:
        return None
    values = range(first, last + (1 if last >= first else -1), step if last >= first else -step)
    return [str(value) if numbers else chr(value) for value in values]


def brace_words(word):
    """The words a shell expands word's {a,b} groups and short {a..c} sequences to, innermost first (a longer sequence
    becomes a * glob), or None past MAX_BRACE_WORDS words."""
    pending, done = [word], []
    while pending:
        if len(pending) + len(done) > MAX_BRACE_WORDS:
            return None
        current = pending.pop(0)
        group = BRACE_RE.search(current)
        if group is None:
            done.append(current)
            continue
        alternatives = _sequence(group.group(1)) or ["*" if ".." in alt else alt for alt in group.group(1).split(",")]
        pending += [current[:group.start()] + alt + current[group.end():] for alt in alternatives]
    return done


def brace_outline(word):
    """For a pattern past MAX_BRACE_WORDS words: Bash's first word, each alternative alone, then each alternative in
    place with the text before the first group and after the last kept and the rest read as *."""
    parts = BRACE_RE.split(word)
    texts, groups = parts[0::2], [part.split(",") for part in parts[1::2]]
    words = [BRACE_RE.sub(lambda match: match.group(1).split(",")[0], word)]
    words += [alt for group in groups for alt in group]
    for i, group in enumerate(groups):
        left, right = texts[0] if i == 0 else "*", texts[-1] if i == len(groups) - 1 else "*"
        words += [left + ("*" if ".." in alt else alt) + right for alt in group]
    return words


def _ansi_c_char(match):
    body = match.group(1)
    if body[0] not in "xuU01234567" or body in ("x", "u", "U"):
        return ANSI_C_LETTERS.get(body, "\\" + body)
    code = int(body[1:], 16) if body[0] in "xuU" else int(body, 8)
    return chr(code) if code <= sys.maxunicode else ""


def _ansi_c_text(match):
    """Bash's reading of $'...': the escapes decoded, quoted again."""
    text = ANSI_C_ESCAPE_RE.sub(_ansi_c_char, match.group(1))
    quote = '"' if "'" in text else "'"
    return quote + text + quote


def decode_quoting(text):
    """text with Bash's $'...' decoded and quoted again, and $"..." read as "..."."""
    return re.sub(r"\$(?=\")", "", ANSI_C_QUOTE_RE.sub(_ansi_c_text, text))


# decode_escapes(text): text with its backslash escapes decoded as $'...' and printf decode them.
decode_escapes = functools.partial(ANSI_C_ESCAPE_RE.sub, _ansi_c_char)


def join_words(words):
    """words as one Bash command line: each quoted, redirections bare."""
    return " ".join(word if REDIRECT_RE.fullmatch(word) else shlex.quote(word) for word in words)


def mark_expansions(word):
    """word with each expansion in it replaced by EXPANSION (.e${u}nv is .e\\0nv), and from a $( or ${ that is still
    open to the end of the word: a reading that splits a substitution at a space leaves such a piece ($(cat)."""
    for _ in range(MAX_EXPANSION_PASSES):
        marked = WORD_EXPANSION_RE.sub(EXPANSION, word)
        if marked == word:
            break
        word = marked
    return OPEN_EXPANSION_RE.sub(EXPANSION, word)


def _brace_pairs(word):
    """{index of each {: index of the } that closes it}, in one pass."""
    pairs, stack = {}, []
    for i, ch in enumerate(word):
        if ch == "{":
            stack.append(i)
        elif ch == "}" and stack:
            pairs[stack.pop()] = i
    return pairs


def _operand_start(word, start, end):
    """Where the word of the ${...} between start and end begins: after ${x:-, ${x-, ${x:=, ${x=, ${x:+, ${x+, ${x:?,
    ${x? or after the pattern of ${x/pattern/; None when it has no such word."""
    match = PARAMETER_OPERATOR_RE.match(word, start, end)
    if match is None or not match.group(1).startswith("/"):
        return None if match is None else match.end()
    slash = UNESCAPED_SLASH_RE.search(word, match.end(), end)
    return slash.end() if slash else None


def _operands_in(word, start, stop, pairs):
    """(text, found) for word[start:stop] with each ${x:-WORD} replaced by its WORD."""
    parts, i, found = [], start, False
    while (opening := word.find("${", i, stop)) >= 0 and pairs.get(opening + 1, stop) < stop:
        end = pairs[opening + 1]
        operand = _operand_start(word, opening + 2, end)
        inner = (word[opening:end + 1], False) if operand is None else _operands_in(word, operand, end, pairs)
        parts += [word[i:opening], inner[0]]
        found, i = found or operand is not None, end + 1
    return "".join(parts) + word[i:stop], found


@functools.lru_cache(maxsize=256)
def parameter_operands(word):
    """word with each ${x:-WORD} (and the other operators that take a word: -, :=, =, :+, +, :?, ?, and the
    replacement of ${x/pattern/replacement}) replaced by its WORD, nested ones too, or None when word holds no such
    expansion. Braces are paired once, so the work grows with the word's length."""
    if "${" not in word:
        return None
    text, found = _operands_in(word, 0, len(word), _brace_pairs(word))
    return text if found else None


def _bracket(pattern, start):
    """(regex, end) for the Bash bracket expression at pattern[start]: [!x] and [^x] negate, [:class:], [=c=] and [.c.]
    name characters; (None, start) when it never closes, so the [ is a plain character."""
    i = start + 1 + (pattern[start + 1:start + 2] in ("!", "^"))
    if pattern.find("]", i + 1) < 0:
        return None, start
    items, first = [], i
    while i < len(pattern) and (pattern[i] != "]" or i == first):
        item = BRACKET_ITEM_RE.match(pattern, i)
        if item:
            kind, inner = item.groups()
            items.append(GLOB_CLASSES.get(inner, "\\s\\S") if kind == ":" else re.escape(inner))
            i = item.end()
        elif pattern[i + 1:i + 2] == "-" and pattern[i + 2:i + 3] not in ("", "]"):
            low, high = pattern[i], pattern[i + 2]
            items.append("%s-%s" % (re.escape(low), re.escape(high)) if low <= high else "")
            i += 3
        else:
            items.append(re.escape(pattern[i]))
            i += 1
    if i >= len(pattern):
        return None, start
    negate, body = first > start + 1, "".join(items)
    return ("[%s%s]" % ("^" if negate else "", body) if body else "[\\s\\S]" if negate else "(?!)"), i + 1


@functools.lru_cache(maxsize=256)
def _glob_atoms(pattern):
    """pattern as Bash matches a name with it: "*" for a run of * (an EXPANSION
    is any text too), else a regex for one character; and how many of those."""
    atoms, i = [], 0
    while i < len(pattern):
        ch = pattern[i]
        regex, after = _bracket(pattern, i) if ch == "[" else (None, i)
        if regex is None and ch == "\\" and i + 1 < len(pattern):
            regex, after = re.escape(pattern[i + 1]), i + 2
        elif regex is None:
            regex, after = ("*" if ch in ("*", EXPANSION) else "." if ch == "?" else re.escape(ch)), i + 1
        if regex != "*" or atoms[-1:] != ["*"]:
            atoms.append(regex)
        i = after
    return tuple(atom if atom == "*" else re.compile(atom, re.S) for atom in atoms), sum(atom != "*" for atom in atoms)


def glob_match(name, pattern):
    """True when the Bash glob pattern matches name ([^x], [[:alpha:]] included), read one atom at a time over the
    positions of name it can reach, so a pattern such as *?*?*?x never backtracks."""
    atoms, singles = _glob_atoms(pattern)
    if singles > len(name):
        return False
    reach = {0}
    for atom in atoms:
        reach = set(range(min(reach), len(name) + 1)) if atom == "*" else {
            at + 1 for at in reach if at < len(name) and atom.fullmatch(name[at])}
        if not reach:
            return False
    return len(name) in reach


def globbed(word):
    """True when a Bash word is a glob (*, ? or a [...] bracket expression; not a lone [ or [[, nor a case
    pattern such as c*)), so it names a program or file only at run time."""
    case_pattern = word.endswith(")") and "(" not in word
    return re.search(r"[*?]|\[.+\]", command_name(word)) is not None and not case_pattern


def names_target(word, targets):
    """True when word or a piece of its value (value_pieces) names one of targets, the command_name of each
    heredoc target: by its own name or as a glob that matches one (./[f], ./?, core.pager=./f). Past
    MAX_GLOB_TARGETS targets a glob counts as naming one, so the walks stay few."""
    many = len(targets) > MAX_GLOB_TARGETS
    names = [(command_name(piece), globbed(piece)) for piece in value_pieces(word)]
    return any(name in targets or glob and (many or any(glob_match(each, name) for each in targets))
               for name, glob in names)


def value_pieces(word):
    """word, the value of a NAME=value or key=value word or else word itself, with a leading ! dropped
    (git -c alias.x='!sh f', git config alias.x '!sh f'), and each of those split at blanks: what a program
    may run or name."""
    value = [(word.split("=", 1)[1] if "=" in word else word).lstrip("!")]
    return [piece for each in [word, *value] for piece in [each, *each.split()]]


# Bash's own reading of a command, one pass over the raw text: quotes and escapes as Bash reads them, a comment up to
# its newline, heredoc bodies skipped, and each $(...), `...`, $((...)), <(...) and >(...) as one word (SUBST; an empty
# $() or `` adds nothing) whose body is read as commands of its own. ${IFS} and $IFS outside quotes end a word.
SUBST = "$SUBST"
SCAN_SEPARATORS = ("&&", "||", ";;&", ";;", ";&", "|&", ";", "&", "|", "\n", "(", ")")
SCAN_REDIRECT_RE = re.compile(r"(?:&(?=>))?(?:<<<|<<-|<<|<>|>>|>\||<|>)(?:&(?:\d+-?|-)?)?")
IFS_RE = re.compile(r"\$IFS(?![A-Za-z0-9_])")
DOUBLE_QUOTE_ESCAPES = '$`"\\\n'
BashReading = collections.namedtuple("BashReading", "stages pipelines closed runs data")
# A heredoc delimiter Bash reads exactly as written: a plain literal in one pair of quotes ('EOF', "EOF").
PLAIN_DELIMITER_RE = re.compile(r"[ \t]*(['\"])[\w.-]+\1(?=[\s;&|()<>]|$)", re.ASCII)


@functools.lru_cache(maxsize=64)
def bash_reading(text):
    """Bash's reading of text: its simple commands (word lists), its pipes as stage texts, whether every quote and
    substitution closes, each $(...) or `...` substitution as (its simple command, the index of its word there, the
    simple commands its body runs), and each heredoc body that may be data as (start, end, its stage's words) in
    text with \\r\\n read as \\n (_heredoc_bodies)."""
    reader = _BashReader(text.replace("\r\n", "\n")).run()
    runs = tuple((tuple(words), index, tuple(map(tuple, body))) for words, index, body in reader.runs)
    data = tuple((start, end, tuple(words)) for start, end, words in reader.data)
    return BashReading(tuple(map(tuple, reader.stages)), tuple(map(tuple, reader.pipelines)), reader.closed, runs, data)


class _BashReader:
    """Reads text from start until stop (")" or "`") or the end."""

    def __init__(self, text, start=0, stop=None):
        self.text, self.i, self.stop, self.closed, self.depth = text, start, stop, True, 0
        self.stages, self.pipelines, self.pipeline, self.words, self.feeds = [], [], [], [], []
        self.runs, self.substitutions, self.data = [], [], []
        self.word, self.quoted, self.brace, self.expect, self.heredocs = None, False, False, None, []

    def run(self):
        while self.i < len(self.text) and self.closed:
            ch = self.text[self.i]
            if ch == self.stop and (ch == "`" or self.depth == 0):
                self.i += 1
                break
            self._step(ch)
        else:
            self.closed = self.closed and self.stop is None
        self._end_pipeline()
        return self

    def _step(self, ch):
        text, i = self.text, self.i
        if ch == "\\":
            following = text[i + 1:i + 2]
            self.i += 2
            return following == "\n" or self._add(following, True)
        if ch in "<>" and text[i + 1:i + 2] == "(":
            return self._substitution(ch, i + 2)
        if (ch in "<>" or text.startswith("&>", i)) and self._redirect():
            return True
        if self._separator() or self._quoted(ch) or self._dollar(ch, False):
            return True
        if ch in " \t\r":
            self.i += 1
            return self._end_word()
        if ch == "#" and self.word is None:
            ends = [end for end in (text.find("\n", i), text.find("`", i) if self.stop == "`" else -1) if end >= 0]
            self.i = min(ends, default=len(text))
            return True
        self.brace = self.brace or ch == "{"
        self.i += 1
        return self._add(ch)

    def _add(self, piece, quoted=False):
        self.word = (self.word or []) + [piece]
        self.quoted = self.quoted or quoted
        return True

    def _end_word(self):
        if self.word is None:
            return True
        value, quoted, brace, (op, at) = "".join(self.word), self.quoted, self.brace, self.expect or (None, 0)
        self.word, self.quoted, self.brace, self.expect = None, False, False, None
        if op == "<<<":
            self.feeds.append(("<<<", value))
        elif op is not None:
            plain = self.stop is None and self.depth == 0 and PLAIN_DELIMITER_RE.match(self.text, at)
            self.heredocs.append((value, op == "<<-", at, self.words if plain else None))
        value = "'%s'" % value if quoted and REDIRECT_RE.fullmatch(value) else value
        expanded = brace_words(value) if brace else [value]
        if expanded is None:
            raise BraceOverflow()
        self.words += [each for each in expanded if each]
        return True

    def _redirect(self):
        match = SCAN_REDIRECT_RE.match(self.text, self.i)
        digits = "".join(self.word or ["-"])
        fd = digits if digits.isdigit() and not self.quoted else ""
        self.word = None if fd else self.word
        self._end_word()
        token = fd + match.group().replace(">|", ">")
        self.words.append(token)
        self.i = match.end()
        self.expect = next(((op, match.end()) for op in ("<<<", "<<-", "<<") if op in token), None)
        return True

    def _separator(self):
        op = next((op for op in SCAN_SEPARATORS if self.text.startswith(op, self.i)), None)
        if op is None:
            return False
        self._end_word()
        self.i += len(op)
        if op in ("|", "|&"):
            return self._end_stage()
        self.depth = self.depth + 1 if op == "(" else max(self.depth - (op == ")"), 0)
        self._end_pipeline()
        return op != "\n" or self._heredoc_bodies()

    def _heredoc_bodies(self):
        """Skip the bodies of the heredocs whose line ends here, keeping (start, end, its stage's words) of one that
        may be data: a plain delimiter at the top level, with no |, ( or backtick from its << to its body."""
        line_end = self.i
        for delimiter, strip_tabs, at, words in self.heredocs:
            start = self.i
            while self.i < len(self.text):
                last, end = self.i, self.text.find("\n", self.i)
                end = len(self.text) if end < 0 else end
                line, self.i = self.text[last:end], end + (end < len(self.text))
                if (line.lstrip("\t") if strip_tabs else line) == delimiter:
                    break
            else:
                last = len(self.text)
            if words is not None and not re.search(r"[|(`]", self.text[at:line_end]):
                self.data.append((start, last, words))
        self.heredocs = []
        return True

    def _quoted(self, ch):
        if ch == "'":
            end = self.text.find("'", self.i + 1)
            if end < 0:
                return self._unclosed()
            self._add(self.text[self.i + 1:end], True)
            self.i = end + 1
            return True
        if ch != '"':
            return False
        self.i += 1
        self._add("", True)
        while self.i < len(self.text) and self.closed:
            ch, following = self.text[self.i], self.text[self.i + 1:self.i + 2]
            if ch == '"':
                self.i += 1
                return True
            if ch == "\\" and following and following in DOUBLE_QUOTE_ESCAPES:
                self.i += 2
                self._add("" if following == "\n" else following, True)
            elif not self._dollar(ch, True):
                self.i += 1
                self._add(ch, True)
        return self._unclosed()

    def _dollar(self, ch, quoted):
        text, i = self.text, self.i
        if ch == "`":
            return self._substitution("`", i + 1)
        if ch != "$":
            return False
        following = text[i + 1:i + 2]
        if text.startswith("$((", i) or following == "{":
            return self._matched(following, quoted)
        if following == "(":
            return self._substitution("$", i + 2)
        if not quoted and following == "'":
            return self._ansi_c()
        if not quoted and IFS_RE.match(text, i):
            self.i += len("$IFS")
            return self._end_word()
        return False

    def _ansi_c(self):
        match = ANSI_C_QUOTE_RE.match(self.text, self.i)
        if match is None:
            return self._unclosed()
        self.i = match.end()
        return self._add(ANSI_C_ESCAPE_RE.sub(_ansi_c_char, match.group(1)), True)

    def _matched(self, opening, quoted):
        """$((...)) as one SUBST word, ${...} kept as written (${IFS} ends a word)."""
        closing, depth, j = {"(": ")", "{": "}"}[opening], 0, self.i + 1
        while j < len(self.text):
            depth += {opening: 1, closing: -1}.get(self.text[j], 0)
            j += 1
            if depth == 0:
                break
        if depth:
            return self._unclosed()
        written, self.i = self.text[self.i:j], j
        if written == "${IFS}":
            return self._add(" ", True) if quoted else self._end_word()
        return self._add(SUBST if opening == "(" else written)

    def _substitution(self, kind, start):
        body = _BashReader(self.text, start, "`" if kind == "`" else ")").run()
        self.closed = self.closed and body.closed
        self.stages += body.stages
        self.pipelines += body.pipelines
        self.runs += body.runs
        written, self.i = self.text[start:body.i - 1], body.i
        if kind in "<>":
            self.feeds.append((kind, written))
        elif written.strip():
            self.substitutions.append((len(self.words), body.stages))
        return self._add(SUBST) if written.strip() or kind in "<>" else True

    def _unclosed(self):
        self.closed, self.i = False, len(self.text)
        return True

    def _end_stage(self):
        self._end_word()
        stage, text, feeds = self.words, join_words(self.words), self.feeds
        self.runs += [(stage, index, body) for index, body in self.substitutions]
        self.words, self.feeds, self.substitutions = [], [], []
        self.stages += [stage] if stage else []
        self.pipeline.append(text)
        self.pipelines += [[written, text] if kind == "<" else [text, written] if kind == ">"
                           else ["echo " + shlex.quote(written), text] for kind, written in feeds]
        return True

    def _end_pipeline(self):
        self._end_stage()
        if len(self.pipeline) > 1:
            self.pipelines.append(self.pipeline)
        self.pipeline = []
        return True


def _escaped(text, i, quote, dialect):
    """True when text[i] escapes the next character: Bash \\ and PowerShell `
    outside single quotes (Bash's $'...' included), cmd ^ outside quotes."""
    if text[i] != ESCAPE_CHARS[dialect] and not (quote == "$'" and text[i] == "\\"):
        return False
    return quote is None or quote == "$'" or (quote == '"' and dialect != "cmd")


def _separator(text, i, dialect):
    """Length of the chain separator at text[i] that ends a pipeline (;, newline,
    &&, ||, and in Bash and cmd a lone & that is not part of a redirect), or 0."""
    pair = text[i:i + 2]
    if pair in ("&&", "||"):
        return 2
    lone_amp = dialect != "powershell" and text[i - 1:i] not in ("<", ">") and pair != "&>"
    return 1 if text[i] in ";\n" or (text[i] == "&" and lone_amp) else 0


def scan(text, dialect):
    """(each pipeline as its stage spans (start, end), each closed quote as
    (start, end, number of stages before its own, opening quote)): stages split
    at the |, |& and chain separators that no quote or escape of the dialect hides."""
    found, stages, quotes = [], [], []
    start, quote, opened, done, i = 0, None, 0, 0, 0
    while i < len(text):
        if _escaped(text, i, quote, dialect):
            i += 2
        elif quote is not None:
            if text[i] == quote[-1]:
                quotes.append((opened, i + 1, done, quote))
                quote = None
            i += 1
        elif text[i] in QUOTE_CHARS[dialect]:
            quote = "$'" if text[i - 1:i + 1] == "$'" and dialect == "bash" else text[i]
            opened, i = i, i + 1
        elif text[i] == "|" and text[i:i + 2] != "||":
            stages.append((start, i))
            start = i = i + (2 if text[i:i + 2] == "|&" else 1)
            done += 1
        elif _separator(text, i, dialect):
            found.append(stages + [(start, i)])
            stages, done = [], done + 1
            i += _separator(text, i, dialect)
            start = i
        else:
            i += 1
    return found + [stages + [(start, len(text))]], quotes


def pipelines(text, dialect):
    """Each pipeline in text as its stage texts, split at the |, |& and chain
    separators that no quote or escape of the dialect hides."""
    return [[text[start:end] for start, end in stages] for stages in scan(text, dialect)[0]]


def hide_quoted_text(text, dialect, echo=True):
    """text with the separators its quotes make plain text hidden (SHOW shows them again): every ; & | ( ) { } in the
    quotes of a plain echo or printf stage, and elsewhere the { and } of a quoted word with no space, separator,
    parenthesis or CODE_RE character in it (npx prettier "src/*.{ts,tsx}") or only PLACEHOLDER_RE braces and no other
    FORMAT_BREAK_RE in Bash. Text that already holds a hiding character is returned as it is. With echo
    False (the call may change what echo runs), an echo or printf stage's quotes are read as any other."""
    if any(chr(code) in text for code in SHOW):
        return text
    found, quotes = scan(text, dialect)
    spans = [span for stages in found for span in stages]
    by_stage = {}
    for start, end, stage, quote in quotes:
        if quote != "$'":
            by_stage.setdefault(stage, []).append((start, end))
    chars = list(text)
    for stage, quoted in by_stage.items():
        plain = echo and _plain_echo(text, spans[stage], quoted)
        for start, end in quoted:
            body = text[start + 1:end - 1]
            if plain or not (CODE_RE.search(body) or WORD_BREAK_RE.search(body)):
                chars[start + 1:end - 1] = body.translate(HIDE if plain else HIDE_BRACES)
            elif dialect == "bash" and not FORMAT_BREAK_RE.search(PLACEHOLDER_RE.sub("", body)):
                chars[start + 1:end - 1] = body.translate(HIDE_BRACES)
    return "".join(chars)


def _plain_echo(text, span, quoted):
    """True when the stage at span starts with echo or printf and holds no CODE_RE character, nor a ( or ) outside its
    quoted spans: its quotes are then text that echo or printf only writes."""
    stage = text[span[0]:span[1]]
    words = stage.split()
    if not words or command_name(words[0]) not in ECHO_COMMANDS or CODE_RE.search(stage):
        return False
    edges = [span[0]] + [edge for start, end in quoted for edge in (start, end)] + [span[1]]
    return not any(ch in "()" for start, end in zip(edges[0::2], edges[1::2], strict=True) for ch in text[start:end])


def ps_group_heads(text):
    """The first word (past a call operator & or .) of each ( ) or $( ) group PowerShell evaluates in text:
    outside quotes both, in double quotes only $( ), none in single quotes."""
    heads, quote, i = [], None, 0
    while i < len(text):
        ch = text[i]
        if ch == "`" and quote != "'":
            i += 1
        elif quote is None and ch in "'\"":
            quote = ch
        elif ch == quote:
            quote = None
        elif ch == "(" and (quote is None or (quote == '"' and text[i - 1:i] == "$")):
            heads += GROUP_HEAD_RE.match(text, i + 1).group(1).split()[:1]
        i += 1
    return heads


def command_name(word):
    """Lowercased basename without ( ) or .exe: /bin/rm and ("curl.exe") name rm and curl, pwsh-preview names pwsh."""
    name = word.lower().rsplit("/", 1)[-1].strip("()")
    return re.sub(r"^(pwsh|powershell)[\w.-]+$", r"\1", name[:-4] if name.endswith(".exe") else name)
