#!/usr/bin/env python3
"""Join TypeScript/JavaScript source into logical statements.

Python files get a real parser (the ast module); .ts/.tsx/.js/.jsx do
not, so the two scanners in this repo used to read them line by line.
A call, a query, or a secret split over lines was invisible to the
line checks: a fetch whose URL sits on the next line looked like a
call with a dynamic URL, and SQL built by concatenation across lines
looked like two harmless lines.

This module is the lightweight fix: a standard-library-only statement
normalizer. It joins parenthesised, bracketed and braced expressions
and template literals across lines into one logical statement, and
keeps the original start line number so findings still point at the
line the statement starts on. It also blanks string, template-text,
comment and regex contents (keeping ${...} expressions) so a check
can match code patterns without matching words inside a string, and
it can say which statements sit inside an if that names an opt-in
flag, and which statements define a function.

It is NOT a parser. It does not build a syntax tree, resolve names,
or understand scope. What it does not prove, and what can still evade
it:

- A value built through an alias, a helper, or a computed property
  is not followed: the checks read the joined text, not the data flow.
- A call reached by dynamic dispatch, a decorator, or a re-export
  is not tracked: helper matching is by name, not by import.
- A regex literal is recognised only by the usual heuristic (a slash
  where an expression can start), so a slash in an unusual position
  can mis-count brackets.
- A template literal nested inside another template literal's ${...}
  is handled, but a string that spans lines with a backslash, or a
  comment that hides a bracket, is only handled as far as the
  character scan reaches.
- Semicolon-free code is joined by the same operator rules the
  language uses, so an unusual line break can join two statements
  that were meant to be separate; the checks read the joined text,
  which can only add a finding, never silently drop one the line
  checks would have caught.

Usage:
    from js_statements import normalize_js_statements, strip_js_strings
    from js_statements import guarded_lines, function_frames

    for stmt in normalize_js_statements(text):
        ...  # stmt.start_line is the line the statement starts on
"""

import re
from collections import namedtuple

JsStatement = namedtuple(
    "JsStatement",
    ["first_line", "start_line", "end_line", "text", "start_depth", "end_depth"],
)
"""One logical statement.

first_line is the first line of the statement's text, which can be a
comment line above the code; start_line is the first line that holds
code, and findings point at start_line. end_line is the last line of
the text. start_depth and end_depth are the bracket depths before and
after the statement.
"""

FunctionFrame = namedtuple("FunctionFrame", ["name", "start_line", "end_line"])

# A line ending with one of these cannot be a complete statement: a
# binary operator, an assignment, a comma, member access, the ternary
# marks, or the arrow. A line ending with one of these continues on
# the next line.
_CONTINUATION_END = set("+-*/%=,.:?&|^<>!~")
# A line starting with one of these continues the previous line: the
# same operators, plus ( and [ (a call or an index on the previous
# line's value — no semicolon is inserted before either).
_CONTINUATION_START = set("+-*/%.,:?&|^<>=!~([")
# Words that take an expression after them on the next line.
_CONTINUATION_WORDS = {
    "await", "typeof", "void", "delete", "new", "instanceof", "in", "of",
}
# Words after which a slash starts a regex literal, not a division.
_REGEX_WORDS = {
    "return", "typeof", "case", "delete", "void", "in", "of", "new",
    "instanceof", "yield", "await", "else", "do",
}
# Characters before a slash that mean the slash starts a regex.
_REGEX_PREV_CHARS = set("(,=:[!&|?{};")


# Characters before a { that mean the brace opens an expression
# (an object literal, a call argument, a ternary branch): an
# assignment, an opening bracket, a comma, a colon, or an operator.
# Anything else — a ) after a header, a ; or } ending the previous
# statement, an identifier such as a class name, or the start of the
# file — means the brace opens a block.
_EXPR_BRACE_PREV = set("=(:,[!&|?{+-*/%<>^~")


def _brace_is_block(last_code, last_word):
    """True when a { opens a block rather than an object literal."""
    if last_code.endswith("=>"):
        return True
    if last_word in ("else", "do", "try", "finally"):
        return True
    if last_word == "return":
        return False
    prev = last_code[-1] if last_code else ""
    if not prev:
        return True
    if prev in _EXPR_BRACE_PREV:
        return False
    return True


def _scan_text(text):
    """Walk JS/TS text once.

    Returns (records, stripped, spans): records has one dict per line
    with depth_before, depth_after, expr_depth_before,
    expr_depth_after, mode_at_eol, first_code, last_code, last_kind
    and has_text; stripped is the text with string, template-text,
    comment and regex contents replaced by spaces (newlines kept), so
    code patterns can match without matching words inside a string;
    spans are the (start, end) ranges of the string and template
    literals, so a match can be told apart from words inside a
    string. Positions in stripped match positions in the original
    text, because every replaced character becomes one space.
    """
    records = []
    stripped = []
    spans = []
    span_stack = []  # start indexes of open string/template literals
    n = len(text)
    i = 0
    depth = 0  # all brackets: parens, square brackets, braces
    expr_depth = 0  # expression brackets only: parens, square brackets,
    # expression braces, and template ${ braces. A brace that opens a
    # block (an if body, a function body) does not count: the statement
    # that opens a block is complete on its own, and the statements
    # inside the block are statements of their own.
    brace_stack = []  # "block", "expr" or "tmpl" for each open brace
    mode = "code"  # code, ', ", template, line_comment, block_comment
    last_code = ""  # last 16 non-whitespace code chars in the whole file
    last_word = ""  # last identifier word in code
    word = ""
    # Per-line state, reset at each newline.
    depth_before = 0
    expr_depth_before = 0
    first_code = ""
    line_last_code = ""
    line_last_kind = None  # kind of the last token on the line
    has_text = False

    def flush_word():
        nonlocal last_word, word
        if word:
            last_word = word
            word = ""

    def code_char(ch):
        nonlocal first_code, line_last_code, last_code, has_text, line_last_kind
        has_text = True
        line_last_kind = "code"
        if len(first_code) < 3:
            first_code += ch
        line_last_code = (line_last_code + ch)[-16:]
        last_code = (last_code + ch)[-16:]

    def end_line():
        nonlocal depth_before, expr_depth_before, first_code, line_last_code
        nonlocal line_last_kind, has_text
        records.append({
            "depth_before": depth_before,
            "depth_after": depth,
            "expr_depth_before": expr_depth_before,
            "expr_depth_after": expr_depth,
            "mode_at_eol": mode if mode != "line_comment" else "code",
            "first_code": first_code,
            "last_code": line_last_code,
            "last_kind": line_last_kind,
            "has_text": has_text,
        })
        depth_before = depth
        expr_depth_before = expr_depth
        first_code = ""
        line_last_code = ""
        line_last_kind = None
        has_text = False

    while i < n:
        ch = text[i]
        if ch == "\n":
            flush_word()
            stripped.append("\n")
            if mode == "line_comment":
                mode = "code"
            end_line()
            i += 1
            continue
        if mode == "line_comment":
            stripped.append(" ")
            i += 1
            continue
        if mode == "block_comment":
            if ch == "*" and i + 1 < n and text[i + 1] == "/":
                stripped.append("  ")
                i += 2
                mode = "code"
            else:
                stripped.append(" ")
                i += 1
            continue
        if mode in ("'", '"'):
            has_text = True
            if ch == "\\" and i + 1 < n:
                stripped.append("  ")
                i += 2
                continue
            if ch == mode:
                mode = "code"
                line_last_kind = "string"
                if span_stack:
                    spans.append((span_stack.pop(), i + 1))
            stripped.append(" ")
            i += 1
            continue
        if mode == "template":
            has_text = True
            if ch == "\\" and i + 1 < n:
                stripped.append("  ")
                i += 2
                continue
            if ch == "`":
                mode = "code"
                line_last_kind = "template"
                if span_stack:
                    spans.append((span_stack.pop(), i + 1))
                stripped.append(" ")
                i += 1
                continue
            if ch == "$" and i + 1 < n and text[i + 1] == "{":
                brace_stack.append("tmpl")
                depth += 1
                expr_depth += 1
                stripped.append("${")
                code_char("{")
                mode = "code"
                i += 2
                continue
            stripped.append(" ")
            i += 1
            continue
        # mode == "code"
        if ch in " \t\r\v\f":
            flush_word()
            stripped.append(ch)
            i += 1
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "/":
            flush_word()
            mode = "line_comment"
            stripped.append("  ")
            i += 2
            continue
        if ch == "/" and i + 1 < n and text[i + 1] == "*":
            flush_word()
            mode = "block_comment"
            stripped.append("  ")
            i += 2
            continue
        if ch in ("'", '"'):
            flush_word()
            mode = ch
            span_stack.append(i)
            stripped.append(" ")
            i += 1
            continue
        if ch == "`":
            flush_word()
            mode = "template"
            span_stack.append(i)
            stripped.append(" ")
            i += 1
            continue
        if ch == "/":
            # Regex literal or division? A slash after an operand is
            # division; anywhere an expression can start, it is a
            # regex. Getting this wrong mis-counts brackets inside
            # the regex, so the heuristic is worth the lines.
            prev = last_code[-1] if last_code else ""
            if (not last_code) or prev in _REGEX_PREV_CHARS or last_word in _REGEX_WORDS:
                j = i + 1
                in_class = False
                closed = False
                while j < n:
                    c = text[j]
                    if c == "\n":
                        break
                    if c == "\\":
                        j += 2
                        continue
                    if c == "[":
                        in_class = True
                    elif c == "]":
                        in_class = False
                    elif c == "/" and not in_class:
                        closed = True
                        j += 1
                        break
                    j += 1
                if closed:
                    while j < n and text[j].isalpha():
                        j += 1
                    stripped.append(" " * (j - i))
                    has_text = True
                    line_last_kind = "regex"
                    # A regex literal is an operand: the next slash
                    # is a division.
                    last_code = (last_code + "R")[-16:]
                    last_word = ""
                    i = j
                    continue
            # Division.
            flush_word()
            stripped.append(ch)
            code_char(ch)
            i += 1
            continue
        if ch in "([{":
            flush_word()
            if ch == "{":
                kind = "block" if _brace_is_block(last_code, last_word) else "expr"
                brace_stack.append(kind)
                depth += 1
                if kind == "expr":
                    expr_depth += 1
            else:
                depth += 1
                expr_depth += 1
            stripped.append(ch)
            code_char(ch)
            i += 1
            continue
        if ch in ")]}":
            flush_word()
            if ch == "}":
                if brace_stack:
                    kind = brace_stack.pop()
                    depth = max(0, depth - 1)
                    if kind in ("expr", "tmpl"):
                        expr_depth = max(0, expr_depth - 1)
                    if kind == "tmpl":
                        mode = "template"
                else:
                    depth = max(0, depth - 1)
            else:
                depth = max(0, depth - 1)
                expr_depth = max(0, expr_depth - 1)
            stripped.append(ch)
            code_char(ch)
            i += 1
            continue
        # Any other code character.
        if ch.isalnum() or ch in "_$":
            word += ch
            stripped.append(ch)
            code_char(ch)
        else:
            flush_word()
            stripped.append(ch)
            code_char(ch)
        i += 1
    # Last line, when the text does not end with a newline.
    if text and not text.endswith("\n"):
        flush_word()
        end_line()
    return records, "".join(stripped), spans


def strip_js_strings(text):
    """Blank string, template-text, comment and regex contents.

    Code stays, including the expressions inside ${...}. Positions
    match the original text, so a match in the stripped text points
    at the same place in the original.
    """
    return _scan_text(text)[1]


def js_string_spans(text):
    """(start, end) ranges of the string and template literals in the text."""
    return _scan_text(text)[2]


def _ends_with_continuation(last_code, last_kind):
    """True when a line's last token continues on the next line."""
    if last_kind != "code" or not last_code:
        return False
    if last_code[-1] in _CONTINUATION_END:
        return True
    m = re.search(r"([A-Za-z_$][A-Za-z0-9_$]*)$", last_code)
    return bool(m and m.group(1) in _CONTINUATION_WORDS)


def _starts_with_continuation(first_code):
    """True when a line's first token continues the previous line."""
    return bool(first_code) and first_code[0] in _CONTINUATION_START


def _next_text_record(records, idx):
    """The next record after idx that holds text, or None."""
    for j in range(idx + 1, len(records)):
        if records[j]["has_text"]:
            return records[j]
    return None


def _emit(buf, depth_before, start_line, depth_after, statements):
    if start_line is None:
        return  # a buffer of comment-only lines is no statement
    statements.append(JsStatement(
        first_line=buf[0][0],
        start_line=start_line,
        end_line=buf[-1][0],
        text="\n".join(line for _, line in buf),
        start_depth=depth_before,
        end_depth=depth_after,
    ))


def source_lines(text, keepends=False):
    """Lines of text, split on "\n" only.

    str.splitlines() also breaks a line at a form feed, a vertical
    tab, U+2028, U+2029, NEL and the file/group/record separators.
    The scanner in this module, Python's tokenizer, an editor and
    grep do not, so a line list from splitlines() goes out of step
    with every line number counted by "\n": the wrong line is read,
    or the index runs past the end. Callers that pair a line list
    with such a line number use this function. A "\r" before the
    "\n" is dropped, as splitlines() drops it; with keepends the
    lines are returned whole, so their lengths add up to the text.
    """
    parts = text.split("\n")
    last = parts.pop()
    if keepends:
        lines = [part + "\n" for part in parts]
        return lines + [last] if last else lines
    if last:
        parts.append(last)
    return [part[:-1] if part.endswith("\r") else part for part in parts]


def normalize_js_statements(text):
    """Join JS/TS text into logical statements.

    A statement is joined with the next line while expression
    brackets opened inside it are still open, while a template
    literal or a block comment is open, while the line ends with an
    operator that needs a right-hand side, or while the next line
    starts with an operator that needs a left-hand side. A brace
    that opens a block does not join: the statement that opens a
    block is complete on its own, and the statements inside the block
    are statements of their own. Blank lines never join or split. A
    comment-only line stays attached to the statement that follows
    it, so an ignore comment above a statement still belongs to that
    statement.
    """
    lines = source_lines(text)
    if not lines:
        return []
    records, _, _ = _scan_text(text)
    statements = []
    buf = []
    buf_depth_before = 0
    buf_expr_depth_before = 0
    buf_start_line = None
    for idx, line in enumerate(lines):
        rec = records[idx]
        if not line.strip():
            continue
        if not buf:
            buf_depth_before = rec["depth_before"]
            buf_expr_depth_before = rec["expr_depth_before"]
        buf.append((idx + 1, line))
        if buf_start_line is None and rec["has_text"]:
            buf_start_line = idx + 1
        if not rec["has_text"]:
            continue  # comment-only line: keep accumulating
        join = (
            rec["expr_depth_after"] > buf_expr_depth_before
            or rec["mode_at_eol"] in ("template", "'", '"', "block_comment")
        )
        if not join and _ends_with_continuation(rec["last_code"], rec["last_kind"]):
            join = True
        if not join:
            nxt = _next_text_record(records, idx)
            if nxt is not None and _starts_with_continuation(nxt["first_code"]):
                join = True
        if not join:
            _emit(buf, buf_depth_before, buf_start_line, rec["depth_after"], statements)
            buf = []
            buf_start_line = None
    if buf:
        _emit(buf, buf_depth_before, buf_start_line, records[-1]["depth_after"], statements)
    return statements


def _balanced_parens(text, open_idx):
    """Text inside the parens at open_idx, and the closing index.

    Returns (None, None) when the parens never close. Strings are
    skipped, so a paren inside a string does not count.
    """
    depth = 0
    i = open_idx
    quote = None
    while i < len(text):
        ch = text[i]
        if quote:
            if ch == "\\":
                i += 2
                continue
            if ch == quote:
                quote = None
        elif ch in ("'", '"', "`"):
            quote = ch
        elif ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
            if depth == 0:
                return text[open_idx + 1:i], i
        i += 1
    return None, None


_JS_TRUTHY = r"""(?:true|1|["'](?:1|true|yes|on)["'])"""
_JS_FALSY = r"""(?:false|0|null|undefined|["'](?:|0|false|no|off)["'])"""
_JS_NEGATED_AFTER_RE = re.compile(
    r"""^[\w$\]'")]*\s*(?:!==?\s*""" + _JS_TRUTHY + r"|===?\s*" + _JS_FALSY + r")\s*(?:$|[)&|])"
)


def _flag_negated(cond, start, end):
    """True when the flag at cond[start:end] is tested for being off:
    !FLAG, !process.env.FLAG, FLAG !== "1", FLAG === false."""
    i = start
    while i > 0 and (cond[i - 1].isalnum() or cond[i - 1] in "_$.[]'\"("):
        i -= 1
    before = cond[:i].rstrip()
    if before.endswith("!") and not before.endswith("!!"):
        return True
    return bool(_JS_NEGATED_AFTER_RE.match(cond[end:]))


def _if_polarity(raw, stripped, opt_in_re):
    """Which branch of an if is reached only with the opt-in flag on.

    "body" when the condition names an opt-in flag (if (USE_HOSTED)),
    "else" when every mention tests the flag for being off
    (if (!USE_HOSTED), if (process.env.USE_HOSTED !== "1")), "none"
    when such a negated test is joined with && (neither branch is tied
    to the flag), and None when no if names a flag. The if keyword is
    found in the stripped text, so an if inside a string does not
    count; the condition is read from the raw text at the same
    position, so a flag named inside a string (as in a getenv call)
    still counts.
    """
    for m in re.finditer(r"\bif\s*\(", stripped):
        cond, _ = _balanced_parens(raw, m.end() - 1)
        if cond is None:
            continue
        hits = list(opt_in_re.finditer(cond))
        if not hits:
            continue
        if all(_flag_negated(cond, h.start(), h.end()) for h in hits):
            return "none" if "&&" in cond else "else"
        return "body"
    return None


def _has_guarded_if(raw, stripped, opt_in_re):
    """True when the text holds an if whose body runs only with an opt-in flag on."""
    return _if_polarity(raw, stripped, opt_in_re) == "body"


def _is_bare_if(stripped):
    """True when the text is just an if with no block and no body."""
    m = re.search(r"\bif\s*\(", stripped)
    if not m:
        return False
    _, close = _balanced_parens(stripped, m.end() - 1)
    if close is None:
        return False
    return stripped[close + 1:].strip() in ("", ";")


def guarded_lines(statements, opt_in_re):
    """Start lines of statements guarded by an opt-in if.

    A statement is guarded when it sits inside the body of an if
    whose condition names an opt-in flag, when it is the body of such
    an if on the same line, or when it directly follows a brace-less
    guarded if. An else branch is not guarded, even when the if above
    it is. What this does not recognise, same as the Python check: a
    guard by early return. A call in an else branch on the same joined
    statement as the guarded if is treated as guarded — the two cannot
    be told apart inside one statement.
    """
    guarded = set()
    stack = []  # (inner_depth, is_guarded, else_is_guarded) for each open block
    pending_single = False  # the previous statement was a brace-less guarded if
    for stmt in statements:
        stripped = strip_js_strings(stmt.text)
        while stack and stmt.start_depth < stack[-1][0]:
            stack.pop()
        # else, catch and finally close the frame they follow. The else
        # of an inverted guard (if (!FLAG) {...} else {...}) is the
        # branch that runs with the flag on, so it is guarded.
        else_guard = False
        reopened = False
        if re.match(r"\s*\}?\s*(else|catch|finally)\b", stripped):
            if stack:
                closed = stack.pop()
                else_guard = closed[2] and bool(re.match(r"\s*\}?\s*else\s*\{?\s*$", stripped))
                # "} else {" closes one block and opens the next on the
                # same statement, so its depth does not change.
                reopened = stmt.end_depth == stmt.start_depth and stripped.rstrip().endswith("{")
        polarity = _if_polarity(stmt.text, stripped, opt_in_re)
        own_guard = polarity == "body" or else_guard
        was_pending = pending_single
        pending_single = False
        is_guarded = was_pending or own_guard or (bool(stack) and stack[-1][1])
        if is_guarded:
            guarded.add(stmt.start_line)
        if stmt.end_depth > stmt.start_depth:
            stack.append((stmt.start_depth + 1, own_guard or was_pending, polarity == "else"))
        elif reopened:
            stack.append((stmt.end_depth, own_guard or was_pending, polarity == "else"))
        elif own_guard and _is_bare_if(stripped):
            pending_single = True
    return guarded


_DEF_PATTERNS = [
    # function name( / async function name( / export function name(
    re.compile(
        r"(?:export\s+(?:default\s+)?)?(?:async\s+)?function\s*\*?\s*"
        r"([A-Za-z_$][A-Za-z0-9_$]*)\s*\("
    ),
    # const name = function( / const name = async (args) => / const name = x =>
    re.compile(
        r"(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*=\s*"
        r"(?:async\s+)?(?:function\b|(?:\([^)]*\)|[A-Za-z_$][A-Za-z0-9_$]*)\s*=>)"
    ),
    # name: function( / name: async (args) => / name: (args) =>
    re.compile(
        r"([A-Za-z_$][A-Za-z0-9_$]*)\s*:\s*(?:async\s+)?"
        r"(?:function\b|(?:\([^)]*\)|[A-Za-z_$][A-Za-z0-9_$]*)\s*=>)"
    ),
    # method shorthand: name(args) { / async name(args) {
    re.compile(
        r"(?:async\s+)?([A-Za-z_$][A-Za-z0-9_$]*)\s*\([^;{}()]*\)\s*\{"
    ),
]
# Words the method pattern must not mistake for a method name.
_DEF_KEYWORDS = {"if", "for", "while", "switch", "catch", "with", "return", "function"}


def _def_name(code):
    """The function name a statement defines, or None."""
    code = code.lstrip()
    for pattern in _DEF_PATTERNS:
        m = pattern.match(code)
        if m and m.group(1) not in _DEF_KEYWORDS:
            return m.group(1)
    return None


def function_frames(statements):
    """Function definitions in the statements, with their line ranges.

    A definition that opens a block covers the block; an arrow
    function with an expression body covers just its own statement.
    Names come from the statement that starts the definition, so a
    function assigned as part of a longer statement is not seen.
    """
    frames = []
    stack = []  # [name, start_line, inner_depth]
    last_end = None
    for stmt in statements:
        while stack and stmt.start_depth < stack[-1][2]:
            name, start, _ = stack.pop()
            frames.append(FunctionFrame(name, start, last_end))
        name = _def_name(strip_js_strings(stmt.text))
        if name is not None:
            if stmt.end_depth > stmt.start_depth:
                stack.append([name, stmt.start_line, stmt.start_depth + 1])
            else:
                frames.append(FunctionFrame(name, stmt.start_line, stmt.end_line))
        last_end = stmt.end_line
    while stack:
        name, start, _ = stack.pop()
        frames.append(FunctionFrame(name, start, last_end))
    return frames
