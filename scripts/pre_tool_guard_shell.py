"""How pre-tool-guard.py reads a command string, kept beside it.

The guard loads this file by path for every shell command and file path it judges. It splits Bash, PowerShell and
cmd text into the simple commands and words each shell would run, in every reading a spelling allows, and into
pipelines; the quote scanner and Bash's own reading of Bash text are in pre_tool_guard_bash.py, which it loads. It also
tells whether a word or path names a .env file (is_env_word) or one of the guard's own files (is_guard_file,
writes_guard_file), and whether a command deletes files it picks itself (bulk_delete). Without it every call that
carries command or path text is blocked.
"""

import importlib.util
import os
import posixpath
import re
import sys
from urllib.parse import unquote

# A run from an installed skill must leave the skill folder as it was
# installed. Python would write a __pycache__ folder beside the Python
# files this script loads, so bytecode writing is switched off first.
sys.dont_write_bytecode = True

# pre_tool_guard_bash.py beside this file (Bash's own syntax), loaded by path; its names are used here and by the guard.
_BASH = importlib.util.spec_from_file_location("pre_tool_guard_bash", os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "pre_tool_guard_bash.py"))
bash = importlib.util.module_from_spec(_BASH)
_BASH.loader.exec_module(bash)
REDIRECT_TOKEN, REDIRECT_RE, COMPLETE_REDIRECT_RE = bash.REDIRECT_TOKEN, bash.REDIRECT_RE, bash.COMPLETE_REDIRECT_RE
BRACE_RE, MAX_BRACE_WORDS, BraceOverflow, UnclosedQuote = (bash.BRACE_RE, bash.MAX_BRACE_WORDS,
                                                           bash.BraceOverflow, bash.UnclosedQuote)
brace_words, brace_outline, bash_reading, join_words = (bash.brace_words, bash.brace_outline,
                                                        bash.bash_reading, bash.join_words)
decode_quoting, decode_escapes = bash.decode_quoting, bash.decode_escapes
EXPANSION, mark_expansions, parameter_operands, glob_match = (bash.EXPANSION, bash.mark_expansions,
                                                              bash.parameter_operands, bash.glob_match)
globbed, names_target, value_pieces = bash.globbed, bash.names_target, bash.value_pieces
# How quotes and escapes split text into pipelines, in each dialect.
pipelines, hide_quoted_text, SHOW, command_name = bash.pipelines, bash.hide_quoted_text, bash.SHOW, bash.command_name


# A backslash or backtick before a newline continues the line.
CONTINUATION_RE = re.compile(r"[\\`]\r?\n")
# Statement separators, and the same plus the bodies of $(...), `...`, (...) and {...}. Both splits are judged: the
# second finds a command inside a substitution, the first keeps a flag that follows one. The & of a redirection (2>&1,
# &>file) separates nothing.
TOP_SEPARATOR_RE = re.compile(r"(?:[;|\r\n]|(?<![<>])&(?!>))+")
NESTED_SEPARATOR_RE = re.compile(r"(?:[;|\r\n(){}`]|(?<![<>])&(?!>))+")
# A word is a redirection, or a run of quoted and unquoted text.
WORD_RE = re.compile(REDIRECT_TOKEN + r"""|(?:"[^"]*"|'[^']*'|[^\s<>"'])+""")
# What a simple command starts with before the word it runs: NAME=, NAME+=, NAME[i]= and NAME[i]+= assignments,
# PowerShell's assignment operators after $name, and shell keywords ({ rm -rf x; } runs rm).
ASSIGNMENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:\[[^\]]*\])?\+?=")
ASSIGN_OPERATOR_RE = re.compile(r"(?:[-+*/%]|\?\?)?=")
SHELL_KEYWORDS = frozenset(("if", "then", "elif", "else", "do", "while", "until", "!", "coproc", "{"))
# cmd switches, also glued (/s/q) or doubled by Git Bash (//s).
CMD_SWITCH_RE = re.compile(r"(?:/+[a-z?])+")
# A segment that starts with one of these may name ".env" as text (echo .env >> .gitignore reads no file), unless the
# command pipes that text on or redirects into the file. echo's options, and piped text a variable ($X, %X%) or a
# printf conversion (%s) fills in; with cmd on either side of the pipe, a ! too (cmd's delayed !X!).
ECHO_COMMANDS = bash.ECHO_COMMANDS
ECHO_OPTION_RE = re.compile(r"-[neE]+|--")
FILLED_TEXT_RE = re.compile(r"[$%]")
# GNU xargs options that take the next word as their value (xargs --help).
XARGS_VALUE_OPTIONS = frozenset("adEILnPs")
XARGS_LONG_VALUE_OPTIONS = ("--arg-file", "--delimiter", "--max-lines", "--max-args", "--max-procs",
                            "--max-chars", "--process-slot-var")
QUOTE_RE = re.compile(r"[\"']")
# rd, rmdir, del or erase with its switches glued to the name (rd/s/q).
CMD_GLUED_RE = re.compile(r"(rd|rmdir|del|erase)((?:/+[a-z?])+)", re.IGNORECASE)
# PowerShell reads an en dash, em dash or horizontal bar as a parameter dash, curly quotes as quotes, and a backtick
# before a character as that character. Bash reads curly quotes as letters.
PS_DASHES = str.maketrans("–—―", "---")
PS_QUOTES = str.maketrans("‘’‚‛“”„", "''''\"\"\"")
BACKTICK_ESCAPE_RE = re.compile(r"`(.)")
# PowerShell's double-quoted escapes: `u{hex} is that character; `0 `a `b `e `f
# `n `r `t `v are control characters, read here as a space.
PS_ESCAPE_RE = re.compile(r"`(u\{[0-9a-fA-F]{1,6}\}|[0abefnrtv])")
# A word that names a URL (scheme:/...), percent-decoded before the .env check.
URL_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:/")
# cmd reads a caret as an escape, takes the command after /c or /k (glued: /crd), splits words at commas and semicolons.
CARET_RE = re.compile(r"\^(.?)", re.S)
CMD_RUN_RE = re.compile(r"\s*(?:/+(?![ck])[a-z?](?::\w*)?\s*)*/+[ck]", re.IGNORECASE)
WORD_DELIMITERS = {"powershell": "[,]", "cmd": "[,;]"}
# Quoted text, where a shell expands no brace group.
QUOTED_RE = re.compile(r"\"[^\"]*\"|'[^']*'")
# Who reads a heredoc body Bash runs nothing in (data_blanked): cat and tee with their output in a file only write
# it; python and node run it as code, so its words that name a .env file (split at CODE_WORD_SPLIT_RE) stay judged.
# By bare name only: another spelling (/tmp/cat, ./python, cat.exe) may run another program.
DATA_READERS = {"cat": "file", "tee": "file", "python": "code", "python3": "code", "py": "code", "node": "code"}
STDOUT_REDIRECTS = frozenset((">", ">>", "1>", "1>>", "&>", "&>>"))
# A word that sends their output on to a stream, not a file: a copy or read-write open of standard output (>&2, 1>&2,
# 1<>), or a device path other than /dev/null (_device_path: /dev/stdout, ../../dev/stdout, /proc/self/fd/1).
STREAM_WORD_RE = re.compile(r"1?(?:>&|<>)")
CODE_WORD_SPLIT_RE = re.compile(r"[\s'\"`(),;{}<>|&]+")

# The guard, the files it loads and the settings that register it, which file tools and shell writes may not change.
GUARD_SCRIPTS = ("pre-tool-guard.py", "pre_tool_guard_shell.py", "pre_tool_guard_queries.py",
                 "pre_tool_guard_fetch.py", "pre_tool_guard_selftest.py", "pre_tool_guard_bash.py")
SETTINGS_DIRS = (".claude", ".gemini")
SETTINGS_FILES = ("settings.json", "settings.local.json")
# PowerShell cmdlets (with their aliases, Get-Alias in pwsh 7.6 and Windows PowerShell 5.1) that take the file they
# write from the pipeline: -Path or -LiteralPath binds by property name (Get-Command), so gi x | sc -Value y writes x.
PIPELINE_PATH_WRITERS = frozenset((
    "copy-item", "copy", "cpi", "cp", "move-item", "move", "mi", "mv", "remove-item", "ri", "rm", "del", "erase",
    "rd", "rmdir", "set-content", "sc", "add-content", "ac", "clear-content", "clc", "out-file", "new-item", "ni",
    "rename-item", "rni", "ren", "clear-item", "cli", "set-item", "si", "expand-archive", "compress-archive",
    "set-itemproperty", "sp", "set-acl", "start-bitstransfer"))
# Commands that write the files they name: Bash's, those cmdlets, others that write a path given them, cmd's built-ins
# copy, move, ren, rename, del, erase, rd and rmdir, and the fetchers, which write what they fetch.
SHELL_WRITE_COMMANDS = PIPELINE_PATH_WRITERS | frozenset((
    "tee", "sed", "dd", "truncate", "ln", "install", "rename", "tee-object", "export-csv", "epcsv",
    "export-clixml", "start-transcript", "curl", "wget", "iwr", "irm", "invoke-webrequest", "invoke-restmethod",
    "bitsadmin", "certutil"))
# Deletes of files the command picks itself (find(1), git-clean(1), rsync(1)): find's deleting actions and what its
# -exec or -execdir may run (-ok asks first), and git's global options that take the next word. rsync deletes with a
# word that starts with --del but not --delay (bulk_delete).
DELETE_VERBS = frozenset(("find", "git", "rsync", "shred"))
FIND_DELETERS = frozenset(("rm", "unlink", "rmdir", "shred"))
GIT_VALUE_OPTIONS = frozenset(("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env",
                               "--shallow-file", "--attr-source"))
# git -c alias.NAME=!TEXT: git runs TEXT as a shell command (git-config(1)).
GIT_ALIAS_RE = re.compile(r"alias\.[^=]*=!(.*)", re.IGNORECASE | re.S)
# grep, egrep, fgrep and rg by bare name, with their options that take no value (grep's alike in GNU, BSD and busybox):
# past only these the first operand is the pattern (guard's _grep_pattern; GREP_HEAD_RE: a stage up to it or a last -e),
# judged when it may stand for other words (a glob, braces, an expansion) or GREP_UNSURE_RE finds grep may not be grep,
# a word list may drop a word or PowerShell (Gemini's shell) may end a quote elsewhere (a curly quote, \").
GREP_FLAGS = {**dict.fromkeys(("grep", "egrep", "fgrep"), frozenset("acEFGHhIiLlnoPqRrsvwxz0123456789")),
              "rg": frozenset("bcFHhiILlNnoPpqSsUuVvwxz0.")}
GREP_ENV = {**dict.fromkeys(GREP_FLAGS, "GREP_OPTIONS"), "rg": "RIPGREP_CONFIG_PATH"}  # in the guard's environment too
GREP_HEAD_RE = re.compile(r"\s*(?:%s)\s+" % "|".join(r"{0}(?:\s+-[{1}]+)*(?:\s+-[{1}]*e)?".format(
    name, re.escape("".join(sorted(flags)))) for name, flags in GREP_FLAGS.items()))
UNSURE_PATTERN_RE = re.compile(r"[*?\[{`]|\$[\w{(@*#?!$-]")
# A function definition: ( ), blanks, continuations and comment lines (one reaching a ( ends the scan), then a body.
FUNCTION_DEF = r"\(\s*\)(?:[\s\\]|#[^\n(]*\n)*(?:[{(\[]|#[^\n(]*\(|(?:if|for|while|until|case|select)\b)"
FUNCTION_DEF_RE = re.compile(FUNCTION_DEF)
# What may change the program a name runs (may_redefine): a function, alias, eval, source, ., hash,
# enable, PATH, BASH_; in PowerShell an alias (sal, alias:x), function, filter, module or dot-sourced script.
REDEFINE = FUNCTION_DEF + (r"|\b(?:alias|function|eval|source|hash|enable)\b|(?:^|[;&|({\n])\s*\.\s"
                           r"|\bPATH\b|\bBASH_")
REDEFINE_RE = re.compile(REDEFINE)
PS_REDEFINE_RE = re.compile(r"(?i)\b(?:alias|function|filter|sal|nal|ipal|ipmo|import-module)\b"
                            r"|(?:^|[;&|({\n])\s*\.\s")
REDEFINERS = frozenset(("alias", "function", "eval", "source", "hash", "enable", "trap"))
PROGRAM_WRAPPERS = frozenset("timeout sudo doas env nice nohup time command builtin exec stdbuf".split())
GREP_UNSURE_RE = re.compile(r"''|\"\"|[\ue000-\ue006\u2018-\u201e]|"
                            r'\\"|(?i:ripgrep_config_path|grep_options)')

# .env templates hold no secrets and pass.
ENV_TEMPLATES = (".env.example", ".env.sample")
# Names a glob is tried against: one it matches can reach a secret.
ENV_PROBES = (".env", ".env.local", ".env.production", ".env.development", ".env.test")
GLOB_CHARS = "*?["
# Where a word splits into parts that may each name a file (--env-file=.env,
# .env::$DATA, k@.env): =, : and @ outside a bracket expression ([[:alpha:]]).
PART_SPLIT_RE = re.compile(r"[=:@](?![^\[]*\])")
# PowerShell's provider-qualified path: FileSystem::x is x.
PROVIDER_RE = re.compile(r"^(?:microsoft\.powershell\.core[\\/])?filesystem::", re.IGNORECASE)
# A guard-name glob that also matches one of these matches any file of its kind (*.py, *), so it names no guard file.
NEUTRAL_NAMES = ("x", "x.py", "x.json")
# PowerShell commands that run a group's output as code (iex (irm ...), pwsh -c (irm ...)).
PS_CODE_RUNNERS = frozenset(("iex", "invoke-expression", "pwsh", "powershell", "&", "."))
# A short option group whose last letter takes a value glued to it (-o.claude/x).
SHORT_GROUP_RE = re.compile(r"-[A-Za-z]+(?=[^A-Za-z])")
# Cut from the end of a name: dots and spaces (Windows drops them) and closing
# punctuation. A ] that may close a bracket expression (.en[uv]) is also kept.
NAME_END = " .),];}"
CLOSERS = "),];}"


def words_of(segment, outline=False):
    """Split one segment into words: quotes dropped ('a b' is one word), a redirection apart (cat<.env) unless
    quoted ('>' keeps its quotes), unquoted {a,b} groups expanded (past MAX_BRACE_WORDS words BraceOverflow, or with
    outline the brace_outline words), switches glued to rd split off."""
    words = []
    for raw in WORD_RE.findall(segment):
        word = QUOTE_RE.sub("", raw)
        word = raw if word != raw and REDIRECT_RE.fullmatch(word) else word
        expanded = brace_words(word) if BRACE_RE.search(QUOTED_RE.sub("", raw)) else [word]
        if expanded is None and not outline:
            raise BraceOverflow()
        for each in filter(None, expanded or brace_outline(word)):
            glued = CMD_GLUED_RE.fullmatch(each)
            words += glued.groups() if glued else [each]
    return words


def dialect_text(command, dialect):
    """command as its dialect reads quotes: PowerShell's curly quotes as quotes, and cmd's text after /c or /k."""
    if dialect == "powershell":
        return command.translate(PS_QUOTES)
    run = CMD_RUN_RE.match(command) if dialect == "cmd" else None
    return command[run.end():] if run else command


def _ps_char(match):
    """The character a PowerShell escape stands for; a control character is a space."""
    code = match.group(1)
    value = int(code[2:-1], 16) if code.startswith("u") else 0
    char = chr(value) if value <= sys.maxunicode else ""
    return char if char.isprintable() and char else " "


def word_spellings(word):
    """word and the words it may also stand for: its ${x:-WORD} operands, an assignment's value split at whitespace
    (x=" .env"; cat $x), and a URL percent-decoded (file:///p/.e%6Ev)."""
    operand = parameter_operands(word)
    found = [word] + ([operand] if operand is not None else [])
    found += [piece for each in found if ASSIGNMENT_RE.match(each) for piece in each.split("=", 1)[1].split()]
    return found + [unquote(each) for each in found if "%" in each and URL_WORD_RE.match(each)]


def _readings(command, dialect):
    """command as each reading sees it. Continuations are read joined and not, $'...' and $"..." both as Bash quoting
    and as plain text, \\ as a path separator (PowerShell, cmd) and as Bash's escape, ` as PowerShell's escape; in cmd ^
    as an escape, and the word delimiters of the dialect."""
    plain = dialect_text(command.replace("\r\n", "\n").replace(">|", ">").translate(PS_DASHES), dialect)
    plain = CARET_RE.sub(r"\1", plain) if dialect == "cmd" else plain
    texts = set()
    for flat in (plain, decode_quoting(plain)):
        joined = CONTINUATION_RE.sub(" ", flat).replace("\\", "/")
        bash = re.sub(r"\\(.)", r"\1", flat.replace("\\\n", ""))
        texts |= {joined, flat.replace("\\", "/"), bash, BACKTICK_ESCAPE_RE.sub(r"\1", joined)}
        if dialect == "powershell":
            texts.add(BACKTICK_ESCAPE_RE.sub(r"\1", PS_ESCAPE_RE.sub(_ps_char, joined)))
    delimiters = WORD_DELIMITERS.get(dialect)
    return texts | {re.sub(delimiters, " ", text) for text in texts} if delimiters else texts


def _unclosed(text):
    """True when text holds a quote character outside its closed quotes."""
    return bool(QUOTE_RE.search(QUOTED_RE.sub("", text)))


def _reading_parts(command, dialect):
    """(words, cut) for every reading's segments and pipeline stages. cut: a separator inside a quote ended the part
    (the reading's quotes all close, the part's do not), so the rest of the quoted text is not in its words. In Bash
    only Bash's own reading (bash_reading) raises BraceOverflow: a word these readings misread (a \\" in double
    quotes) gives its brace_outline."""
    for text in sorted(_readings(command, dialect)):
        parts = [part for regex in (TOP_SEPARATOR_RE, NESTED_SEPARATOR_RE) for part in regex.split(text)]
        closed = not _unclosed(text)
        for part in parts + [stage for stages in pipelines(text, dialect) for stage in stages]:
            yield words_of(part.translate(SHOW), dialect == "bash"), closed and _unclosed(part)


def segments(command, dialect, strict=False):
    """Every simple command in a command string, as word lists, in every reading: split at every separator, quoted
    ones too unless _quoted_text_hidden hides them, and at the unquoted ones only (bash -c 'cat f | sh' stays whole),
    and as Bash reads it (bash_reading); with strict, an unclosed quote raises UnclosedQuote."""
    reading = bash_reading(command) if dialect == "bash" else None
    if strict and reading is not None and not reading.closed:
        raise UnclosedQuote()
    seen, found = set(), []
    stages = [list(each) for each in (reading.stages if reading else ())]
    parts = [words for words, _ in _reading_parts(_quoted_text_hidden(command, dialect), dialect)]
    for words in parts + stages:
        if words and tuple(words) not in seen:
            seen.add(tuple(words))
            found.append(words)
    return found


def cut_segments(command, dialect):
    """The word lists segments() returns only for a part that a separator inside a quote cut short (psql -c "DELETE
    FROM t<newline>WHERE id=1" read as far as the line break), as tuples. The end of the quoted text is missing from
    them, so a rule that needs the end of a statement must not judge them; every whole reading is still returned by
    segments()."""
    whole = {tuple(each) for each in (bash_reading(command).stages if dialect == "bash" else ())}
    cut = set()
    for words, is_cut in _reading_parts(_quoted_text_hidden(command, dialect), dialect):
        (cut if is_cut else whole).add(tuple(words))
    return cut - whole


def _quoted_text_hidden(command, dialect):
    """hide_quoted_text (its echo and printf text only when may_redefine finds nothing), and in Bash, unless
    GREP_UNSURE_RE or may_redefine finds grep may not be grep, every ; & | ( ) { } in a grep stage's quoted
    pattern (GREP_HEAD_RE): '...' or "..." with no $ * ? [ {, and no backtick in either."""
    redefined = may_redefine(command, dialect)
    hidden = hide_quoted_text(command, dialect, not redefined)
    if dialect != "bash" or redefined or GREP_UNSURE_RE.search(command):
        return hidden
    scanned, quotes = bash.scan(hidden, "bash")
    spans, chars = [span for each in scanned for span in each], list(hidden)
    for start, end, stage, quote in quotes:
        if GREP_HEAD_RE.fullmatch(hidden, spans[stage][0], start) and "`" not in hidden[start:end] and (
                quote == "'" or not UNSURE_PATTERN_RE.search(hidden, start, end)):
            chars[start + 1:end - 1] = hidden[start + 1:end - 1].translate(bash.HIDE)
    return "".join(chars)


def may_redefine(command, dialect):
    """True when the call may change the program a name such as echo or grep runs: REDEFINE_RE (in
    PowerShell PS_REDEFINE_RE), or in Bash's own words a REDEFINERS name or a program (program_index)
    that is ., holds a brace or matches one, also where it is known only at run time (ha?h, ${H}sh, $H)."""
    if (PS_REDEFINE_RE if dialect == "powershell" else REDEFINE_RE).search(command):
        return True
    for stage in bash_reading(command).stages if dialect == "bash" else ():
        head = mark_expansions((stage[program_index(stage):] or ("",))[0])
        if REDEFINERS & set(stage) or "{" in head or any(glob_match(n, head) for n in REDEFINERS | {"."}):
            return True
    return False


def grep_unsure(command):
    """True when grep may not be grep or its pattern other words (GREP_UNSURE_RE, may_redefine)."""
    return bool(GREP_UNSURE_RE.search(command)) or may_redefine(command, "bash")


def all_pipelines(command, dialect):
    """pipelines() of command in its dialect, in Bash also bash_reading's (sh <(echo x), sh <<< x as echo x | sh)."""
    found = pipelines(dialect_text(command, dialect), dialect)
    return found + [list(each) for each in bash_reading(command).pipelines] if dialect == "bash" else found


def data_blanked(command, keep=False):
    """Bash text with each heredoc body that is only data blanked, line breaks kept (\\r\\n read as \\n): one
    bash_reading finds Bash runs nothing in, read by DATA_READERS. A code body keeps its words naming a .env file, or
    with keep (the call may run a body) all of it. A named dev or proc folder, or keep, keeps cat and tee bodies."""
    reading, text = bash_reading(command), command.replace("\r\n", "\n")
    if not reading.data or "\0" in command:
        return command
    devices = keep or any(_device_path(word, "/x") for stage in reading.stages for word in stage)
    for start, end, words in reversed(reading.data):
        kind, bare = _data_reader(words, devices)
        if kind is not None:
            kept = [word for word in CODE_WORD_SPLIT_RE.split(text[start:end]) if kind == "code" and is_env_word(word)]
            body = "\n" + text[start:end] if keep or not bare else "\n" * text.count("\n", start, end)
            text = text[:start] + " ".join(kept) + body + text[end:]
    return text


def _data_reader(words, devices=False):
    """(the DATA_READERS kind of the command a stage runs (command_start, no keyword skipped) or None,
    whether its word is that bare name); cat and tee only with output redirected (STDOUT_REDIRECTS), no
    word sending it on (STREAM_WORD_RE, _device_path) and no devices. Another spelling's body (./python)
    is judged whole."""
    i = command_start(words, "bash", keywords=False)
    head = words[i] if i < len(words) else ""
    kind = DATA_READERS.get(command_name(head))
    stream = devices or any(STREAM_WORD_RE.match(word) or _device_path(word) for word in words)
    return (kind if kind == "code" or (STDOUT_REDIRECTS.intersection(words) and not stream) else None,
            head in DATA_READERS)


def writes_reader(stage, every=False):
    """True when a word of a stage, but its program (program_index) with no option before it (env -S 'cp x
    ~/bin/cat') unless every (a=( ~/bin/cat ) splits off), is a / or \\ path ending in a DATA_READERS name."""
    program = -1 if every else program_index(stage)
    return any(re.search(r"[/\\]", word) and command_name(word.replace("\\", "/")) in DATA_READERS
               for i, word in enumerate(stage) if i != program or i and stage[i - 1][:1] == "-")


def _device_path(word, suffix=""):
    """True when word, a word it may stand for (word_spellings: D=/dev, ${D:-/dev}) or a run of path characters in
    either (CDPATH=/x:/dev, eval "cd /dev"), other than /dev/null, may name a device once suffix is added: . and ..
    folded, its first part past leading / or .. parts (a path may start in /) is dev or proc in any case or a glob."""
    for path in [run for each in word_spellings(word) for run in [each] + re.findall(r"[\w./~!^-]+", each)]:
        parts = re.sub(r"^(?:\.\.(?:/|$))+", "", posixpath.normpath(path + suffix).lstrip("/")).split("/")
        if path != "/dev/null" and parts[1:] and any(glob_match(name, parts[0].lower()) for name in ("dev", "proc")):
            return True
    return False


def command_start(words, dialect, keywords=True):
    """Index of the word a simple command runs: past assignments, redirections with their targets and, with keywords,
    shell keywords, a lone assignment operator and outside Bash ($x is a word to run there) PowerShell's $name = ..."""
    i = 0
    while i < len(words):
        word = words[i]
        if REDIRECT_RE.fullmatch(word):
            i += 1 if COMPLETE_REDIRECT_RE.fullmatch(word) else 2
        elif ASSIGNMENT_RE.match(word) or keywords and (ASSIGN_OPERATOR_RE.fullmatch(word) or (
                word.lower() in SHELL_KEYWORDS) or (dialect != "bash" and word.startswith("$"))):
            i += 1
        else:
            break
    return i


def program_index(stage):
    """Index of the program a Bash stage runs: its command word or, past PROGRAM_WRAPPERS and their options,
    NAME=value words and numbers (timeout 60 x, sudo -E x, env X=1 x, nice -n 5 x), the next word."""
    i = start = command_start(stage, "bash")
    while i + 1 < len(stage) and (command_name(stage[i]) in PROGRAM_WRAPPERS or i > start and re.match(
            r"-|\d[\d.]*[smhd]?$|[A-Za-z_]\w*=", stage[i])):
        i += 1
    return i


def xargs_options(words, i):
    """(index in words of the command xargs runs, read from i past xargs, options and their values
    skipped; its replace string or None): -I R, -IR, -iR, --replace=R (a prefix: --rep=R) set R;
    -i and --replace set {}."""
    replace = None
    while i < len(words) and words[i].startswith("-") and words[i] != "-":
        word, i = words[i], i + 1
        if word == "--":
            break
        if word.startswith("--"):
            name, equals, value = word.partition("=")
            replacing = len(name) > 2 and "--replace".startswith(name)
            replace = (value if equals else "{}") if replacing else replace
            i += not equals and any(option.startswith(name) for option in XARGS_LONG_VALUE_OPTIONS)
            continue
        for j, letter in enumerate(word[1:], 2):
            if letter in XARGS_VALUE_OPTIONS or letter == "i":
                glued = word[j:] or (words[i] if letter == "I" and i < len(words) else "{}")
                replace = glued if letter in "Ii" else replace
                i += j == len(word) and letter != "i"
                break
    return i, replace


def xargs_marked(words):
    """words with the replace string (xargs_options) in each word from an xargs command position on read as
    an expansion (EXPANSION), as mark_expansions reads $X: xargs builds the word from its input (-I X ./X)."""
    marked = list(words)
    for at, word in enumerate(words):
        start, replace = xargs_options(words, at + 1) if command_name(word) == "xargs" else (len(words), None)
        if replace:
            marked[start:] = [each.replace(replace, EXPANSION) for each in marked[start:]]
    return marked


def _rm_flags(arg):
    """(recursive, force) that one GNU rm argument sets: any case, short or long (--rec --forc)."""
    if arg.startswith("--"):
        return "--recursive".startswith(arg), "--force".startswith(arg)
    flags = arg[1:].lower() if arg.startswith("-") else ""
    return "r" in flags, "f" in flags


def _is_recurse_switch(arg):
    """PowerShell -Recurse in any case or prefix (-r, -Rec:$true), or cmd's /s."""
    flag = arg.lower().split(":", 1)[0]
    return (len(flag) > 1 and "-recurse".startswith(flag)) or bool(
        CMD_SWITCH_RE.fullmatch(flag) and "s" in flag.replace("/", ""))


def delete_flags(words):
    """For each word, (rm's recursive and force flags, a recurse switch) in
    the words after it, read once from the right; rm's flags end at --."""
    flags, has_r, has_f, recurse = [], False, False, False
    for word in reversed(words):
        flags.append((has_r and has_f, recurse))
        word_r, word_f = (False, False) if word == "--" else _rm_flags(word)
        has_r, has_f = (False, False) if word == "--" else (has_r or word_r, has_f or word_f)
        recurse = recurse or _is_recurse_switch(word)
    return flags[::-1]


def echo_texts(stage, dialect, reader=None):
    """The texts a plain echo or printf stage writes, as written and with its escapes decoded (printf, echo -e, echo
    \\0NNN), or None when the stage is anything else or its text holds a variable or a printf conversion. reader: the
    dialect of the shell the text is piped into."""
    stage = decode_quoting(stage)
    words = words_of(CARET_RE.sub(r"\1", stage) if dialect == "cmd" else stage)
    if not words or command_name(words[0]) not in ECHO_COMMANDS:
        return None
    args = words[1:]
    while args and ECHO_OPTION_RE.fullmatch(args[0]):
        args = args[1:]
    said = " ".join(args)
    if FILLED_TEXT_RE.search(said) or ("!" in said and "cmd" in (dialect, reader)):
        return None
    octal = re.sub(r"\\0(?=[0-7])", r"\\", said)
    return said, decode_escapes(said), decode_escapes(octal)


def normal_path(path):
    """path as Windows and POSIX resolve it: PowerShell's provider prefix (FileSystem::) and the drive (C:) dropped, /
    separators, an NTFS stream (::$DATA) and trailing dots and spaces cut from each part, . and .. folded."""
    parts = re.sub(r"^[A-Za-z]:", "", PROVIDER_RE.sub("", path).replace("\\", "/")).split("/")
    return posixpath.normpath("/".join(part.split(":", 1)[0].rstrip(" .") or part for part in parts))


def is_env_word(word, dot_gate=True):
    """True when a word names a .env file: its basename, or a part of it after =, : or @ (--env-file=.env, .env::$DATA,
    k@.env), is .env or .env.<name> in any case, trailing dots dropped as Windows does, or a glob that can match one, as
    written or with . and .. folded (.env\\.). The same holds for the words word_spellings gives. With dot_gate (Bash,
    the Glob tool) a glob counts only when it starts with a dot or names env, as Bash globs skip dotfiles; cmd,
    PowerShell and the Grep tool's globs have no such rule. Templates (.env.example) pass."""
    return any(_names_env(each, dot_gate) for each in word_spellings(word))


def _names_env(word, dot_gate):
    """_is_env_word for one spelling, each expansion in it marked first."""
    word = mark_expansions(word)
    if BRACE_RE.search(word):
        return any(_names_env(each, dot_gate) for each in brace_words(word) or brace_outline(word))
    bases = {path.replace("\\", "/").rsplit("/", 1)[-1].lower() for path in (word, normal_path(word))}
    return any(_is_env_name(part, dot_gate) for base in bases for part in PART_SPLIT_RE.split(base))


def lone_star(word):
    """True when word is only * characters, then any of ) ] } , ; (*, **]): cmd and PowerShell multiply with it."""
    return not word.rstrip(CLOSERS).strip("*")


def _is_env_name(part, dot_gate=True):
    head = re.sub(r"^(?:-[a-z0-9#]+)?[@<]*", "", part)
    ends = (NAME_END, NAME_END.replace("]", "")) if "[" in head else (NAME_END,)
    return any(_env_name_matches(head.rstrip(end), dot_gate) for end in ends)


def _env_name_matches(name, dot_gate):
    """_is_env_name for one name with its end cut."""
    if not name or name in ENV_TEMPLATES:
        return False
    mark = EXPANSION
    if mark in name:
        # An expansion the shell module marked inside literal text (.e${u}nv) may be
        # empty or any text, a leading dot included; a word that is only expansions is not judged.
        return bool(name.strip(mark + "*?")) and (_is_env_name(name.replace(mark, ""), dot_gate) or any(
            glob_match(probe, name) for probe in ENV_PROBES))
    if any(ch in name for ch in GLOB_CHARS):
        # A Bash glob reaches a dotfile only when it starts with a dot
        # (or, read strictly, names env): `ls *` is not a read.
        return (not dot_gate or name.startswith(".") or "env" in name) and any(
            glob_match(probe, name) for probe in ENV_PROBES)
    return name == ".env" or name.startswith(".env.")


def is_guard_file(path):
    """True when path names one of the guard's files or a settings file, by
    name or by a glob that only such a name matches (_match_level)."""
    for each in (path, normal_path(path)):
        parts = each.replace("\\", "/").lower().rstrip(" ./").split("/")
        levels = (_match_level(parts[-2], SETTINGS_DIRS), _match_level(parts[-1], SETTINGS_FILES)) if len(
            parts) > 1 else (0,)
        if _match_level(parts[-1], GUARD_SCRIPTS) == 2 or (min(levels) and max(levels) == 2):
            return True
    return False


def is_guard_dir(path):
    """True when path is a folder that holds settings files (.claude, .gemini), by name or glob."""
    return _match_level(normal_path(path).lower().rsplit("/", 1)[-1], SETTINGS_DIRS) == 2


def _match_level(part, names):
    """2 when part is one of names or a glob that matches one and no NEUTRAL_NAMES name (pre*.py, .cl*), 1 for a glob
    that matches one and a neutral name too (*.py, *), else 0."""
    if part in names:
        return 2
    if not any(ch in part for ch in GLOB_CHARS) or not any(glob_match(name, part) for name in names):
        return 0
    return 1 if any(glob_match(name, part) for name in NEUTRAL_NAMES) else 2


def option_values(word):
    """word and, in an option word, the value after its first = or : (--target-directory=x, -Path:x, --command=TEXT)."""
    return [word] + [word.split(sep, 1)[1] for sep in "=:" if word.startswith("-") and sep in word]


def path_values(word):
    """option_values, the value after = in any other word (dd of=x), and the
    text after a short option group's letters (curl -so.claude/settings.json)."""
    glued = SHORT_GROUP_RE.match(word)
    return option_values(word) + ([word.split("=", 1)[1]] if "=" in word and not word.startswith("-") else []) + (
        [word[glued.end():]] if glued else [])


def writes_guard_file(words, positions):
    """True when a segment redirects into, or runs a write command on, one of the guard's files or a settings file."""
    writer = any(command_name(words[i]) in SHELL_WRITE_COMMANDS for i in positions)
    previous = ""
    for word in words:
        redirected = ">" in previous and REDIRECT_RE.fullmatch(previous)
        if any(((writer or redirected) and is_guard_file(path)) or (writer and is_guard_dir(path))
               for path in path_values(word)):
            return True
        previous = word
    return False


def pipes_a_guard_path(stages, dialect, names_at):
    """True when a pipeline stage names a guard file or folder and a later stage writes the paths the pipe hands it:
    in PowerShell a cmdlet whose -Path binds from the pipeline (gi x | Set-Content), elsewhere an xargs that runs a
    write command. names_at: the guard's reading of which words run."""
    last = max((i for i, stage in enumerate(stages) if i and _writes_piped_paths(stage, dialect, names_at)), default=0)
    return any(is_guard_file(path) or is_guard_dir(path) for stage in stages[:last]
               for words in segments(stage, dialect) for word in words for path in path_values(word))


def _writes_piped_paths(stage, dialect, names_at):
    """True when a pipeline stage writes the paths the pipe hands it (pipes_a_guard_path)."""
    if dialect == "powershell":
        return any(names & PIPELINE_PATH_WRITERS for words in segments(stage, dialect) for _, names in names_at(words))
    words = words_of(stage)
    at = next((i for i, names in names_at(words) if "xargs" in names), None)
    run = [] if at is None else words[xargs_options(words, at + 1)[0]:]
    return any(names & SHELL_WRITE_COMMANDS for _, names in names_at(run))


def runs_download(command, dialect, names_at, fetchers):
    """True when a fetch (one of fetchers) has its output run as code: in Bash a $(...) or backtick substitution where
    a command runs (eval "$(curl ...)", sh -c "$(curl ...)"), in PowerShell a group handed to iex, pwsh, & or .
    (iex (irm ...)). names_at: the guard's reading of which words run."""
    if dialect == "bash":
        return any(index in dict(names_at(words)) and any(
            names & fetchers for each in body for _, names in names_at(each))
            for words, index, body in bash_reading(command).runs)
    if dialect != "powershell":
        return False
    for stage in (each for stages in pipelines(dialect_text(command, dialect), dialect) for each in stages):
        runners = {name for _, names in names_at(words_of(stage)) for name in names} & PS_CODE_RUNNERS
        if (runners or "[scriptblock]::create" in stage.lower()) and any(
                command_name(head) in fetchers for head in bash.ps_group_heads(stage)):
            return True
    return False


def _git_command(args):
    """Index in git's args of its subcommand, past the global options."""
    i = 0
    while i < len(args) and args[i].startswith("-"):
        i += 1 + (args[i] in GIT_VALUE_OPTIONS)
    return i


def git_alias_texts(args):
    """The shell text of each git -c alias.NAME=!TEXT before git's subcommand."""
    head = args[:_git_command(args)]
    return [match.group(1) for option, value in zip(head, head[1:], strict=False)
            if option == "-c" and (match := GIT_ALIAS_RE.match(value))]


def _git_clean_flags(args):
    """(force, d/x/X, dry run) set by git clean's arguments, read as git's parse-options reads them: a long option may
    be cut to a unique prefix (--forc, --dr), the last of -n, --dry-run and --no-dry-run (also cut, --no-d) decides the
    dry run, and -e or --exclude takes a value."""
    found, dry, skip = set(), False, False
    for word in args:
        if skip:
            skip = False
            continue
        if word == "--":
            break
        if word.startswith("--"):
            name = word[2:]
            found |= {"f"} if name and "force".startswith(name) else set()
            dry = _dry_run_after(name, dry)
            skip = "=" not in name and bool(name) and "exclude".startswith(name)
        elif word.startswith("-"):
            letters = word[1:].split("e", 1)
            found |= set(letters[0])
            dry = dry or "n" in letters[0]
            skip = len(letters) > 1 and not letters[1]
    return "f" in found, bool(found & set("dxX")), dry


def _dry_run_after(name, dry):
    """The dry run after git clean's long option --name: on for --dry-run or a
    prefix of it (--d), off for --no-dry-run or a prefix of it (--no-d)."""
    if name and "dry-run".startswith(name):
        return True
    negated = name[3:] if name.startswith("no-") else ""
    return False if negated and "dry-run".startswith(negated) else dry


def bulk_delete(name, args):
    """True when name, run with args, deletes files it picks itself: find -delete, find -exec or -execdir running rm,
    unlink, rmdir or shred, git clean with -f and -d, -x or -X (not when a dry run is on), rsync with an option that
    starts with --del but not --delay (--del, --delete*), and shred."""
    if name == "find":
        return "-delete" in args or any(action in ("-exec", "-execdir") and command_name(run) in FIND_DELETERS
                                        for action, run in zip(args, args[1:], strict=False))
    if name == "rsync":
        return any(word.startswith("--del") and not word.startswith("--delay") for word in args)
    if name == "git":
        i = _git_command(args)
        force, tree, dry = _git_clean_flags(args[i + 1:]) if args[i:i + 1] == ["clean"] else (False,) * 3
        return force and tree and not dry
    return name == "shred"
