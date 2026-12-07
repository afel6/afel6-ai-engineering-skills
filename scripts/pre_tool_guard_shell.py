"""How pre-tool-guard.py reads a command string, kept beside it.

The guard loads this file by path for every shell command and file path
it judges. It splits Bash, PowerShell and cmd text into the simple
commands and words each shell would run, in every reading a spelling
allows, and finds the pipelines in it; Bash text is also read once the
way Bash itself reads it (pre_tool_guard_bash.py, which it loads). It
also tells whether a word or path names a .env file (is_env_word) or one
of the guard's own files (is_guard_file, writes_guard_file), and whether
a command deletes files it picks itself (bulk_delete).
Without it every call that carries command or path text is blocked.
"""

import importlib.util
import os
import posixpath
import re
import sys
from urllib.parse import unquote


def _load_bash():
    """pre_tool_guard_bash.py beside this file (Bash's own syntax), loaded by path."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "pre_tool_guard_bash.py")
    spec = importlib.util.spec_from_file_location("pre_tool_guard_bash", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


bash = _load_bash()
# Bash's own syntax, used here and by the guard.
REDIRECT_TOKEN, REDIRECT_RE, COMPLETE_REDIRECT_RE = bash.REDIRECT_TOKEN, bash.REDIRECT_RE, bash.COMPLETE_REDIRECT_RE
BRACE_RE, MAX_BRACE_WORDS, BraceOverflow, UnclosedQuote = (bash.BRACE_RE, bash.MAX_BRACE_WORDS,
                                                           bash.BraceOverflow, bash.UnclosedQuote)
brace_words, brace_outline, bash_reading, join_words = (bash.brace_words, bash.brace_outline,
                                                        bash.bash_reading, bash.join_words)
decode_quoting, decode_escapes = bash.decode_quoting, bash.decode_escapes
EXPANSION, mark_expansions, parameter_operands, glob_match = (bash.EXPANSION, bash.mark_expansions,
                                                              bash.parameter_operands, bash.glob_match)


# A backslash or backtick before a newline continues the line.
CONTINUATION_RE = re.compile(r"[\\`]\r?\n")
# Statement separators, and the same plus the bodies of $(...), `...`,
# (...) and {...}. Both splits are judged: the second finds a command
# inside a substitution, the first keeps a flag that follows one. The &
# of a redirection (2>&1, &>file) separates nothing.
TOP_SEPARATOR_RE = re.compile(r"(?:[;|\r\n]|(?<![<>])&(?!>))+")
NESTED_SEPARATOR_RE = re.compile(r"(?:[;|\r\n(){}`]|(?<![<>])&(?!>))+")
# A word is a redirection, or a run of quoted and unquoted text.
WORD_RE = re.compile(REDIRECT_TOKEN + r"""|(?:"[^"]*"|'[^']*'|[^\s<>"'])+""")
# What a simple command starts with before the word it runs: NAME=,
# NAME+=, NAME[i]= and NAME[i]+= assignments, PowerShell's assignment
# operators after $name, and shell keywords ({ rm -rf x; } runs rm).
ASSIGNMENT_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*(?:\[[^\]]*\])?\+?=")
ASSIGN_OPERATOR_RE = re.compile(r"(?:[-+*/%]|\?\?)?=")
SHELL_KEYWORDS = frozenset(("if", "then", "elif", "else", "do", "while", "until", "!", "coproc", "{"))
# cmd switches, also glued (/s/q) or doubled by Git Bash (//s).
CMD_SWITCH_RE = re.compile(r"(?:/+[a-z?])+")
# A segment that starts with one of these may name ".env" as text
# (echo .env >> .gitignore reads no file), unless the command pipes
# that text on or redirects into the file. echo's options, and piped text
# a variable ($X, %X%) or a printf conversion (%s) fills in; with cmd on
# either side of the pipe, a ! too (cmd's delayed !X!).
ECHO_COMMANDS = ("echo", "printf")
ECHO_OPTION_RE = re.compile(r"-[neE]+|--")
FILLED_TEXT_RE = re.compile(r"[$%]")
# GNU xargs options that take the next word as their value (xargs --help).
XARGS_VALUE_OPTIONS = frozenset("adEILnPs")
XARGS_LONG_VALUE_OPTIONS = ("--arg-file", "--delimiter", "--max-lines", "--max-args", "--max-procs",
                            "--max-chars", "--process-slot-var")
QUOTE_RE = re.compile(r"[\"']")
# rd, rmdir, del or erase with its switches glued to the name (rd/s/q).
CMD_GLUED_RE = re.compile(r"(rd|rmdir|del|erase)((?:/+[a-z?])+)", re.IGNORECASE)
# PowerShell reads an en dash, em dash or horizontal bar as a parameter
# dash, curly quotes as quotes, and a backtick before a character as that
# character. Bash reads curly quotes as letters.
PS_DASHES = str.maketrans("–—―", "---")
PS_QUOTES = str.maketrans("‘’‚‛“”„", "''''\"\"\"")
BACKTICK_ESCAPE_RE = re.compile(r"`(.)")
# PowerShell's double-quoted escapes: `u{hex} is that character; `0 `a `b `e `f
# `n `r `t `v are control characters, read here as a space.
PS_ESCAPE_RE = re.compile(r"`(u\{[0-9a-fA-F]{1,6}\}|[0abefnrtv])")
# A word that names a URL (scheme:/...), percent-decoded before the .env check.
URL_WORD_RE = re.compile(r"[A-Za-z][A-Za-z0-9+.-]*:/")
# cmd reads a caret as an escape, takes the command after /c or /k (glued:
# /crd), and splits words at commas and semicolons too.
CARET_RE = re.compile(r"\^(.?)", re.S)
CMD_RUN_RE = re.compile(r"\s*(?:/+(?![ck])[a-z?](?::\w*)?\s*)*/+[ck]", re.IGNORECASE)
WORD_DELIMITERS = {"powershell": "[,]", "cmd": "[,;]"}
# What quotes and escapes text, per dialect, when a pipe is looked for.
QUOTE_CHARS = {"bash": "'\"", "powershell": "'\"", "cmd": '"'}
ESCAPE_CHARS = {"bash": "\\", "powershell": "`", "cmd": "^"}
# Quoted text, where a shell expands no brace group.
QUOTED_RE = re.compile(r"\"[^\"]*\"|'[^']*'")

# The guard, the files it loads and the settings that register it:
# writing them could switch the guard off, so file tools and shell writes may not.
GUARD_SCRIPTS = ("pre-tool-guard.py", "pre_tool_guard_shell.py", "pre_tool_guard_queries.py",
                 "pre_tool_guard_fetch.py", "pre_tool_guard_selftest.py", "pre_tool_guard_bash.py")
SETTINGS_DIRS = (".claude", ".gemini")
SETTINGS_FILES = ("settings.json", "settings.local.json")
# Commands that write the files they name: Bash's, PowerShell's cmdlets with
# their aliases (Get-Alias in pwsh 7.6 and Windows PowerShell 5.1), and cmd's
# built-ins copy, move, ren, rename, del, erase, rd and rmdir.
SHELL_WRITE_COMMANDS = frozenset((
    "cp", "mv", "rm", "rmdir", "tee", "sed", "dd", "truncate", "ln", "install", "rename",
    "copy-item", "copy", "cpi", "move-item", "move", "mi", "remove-item", "ri", "del", "erase", "rd",
    "set-content", "sc", "add-content", "ac", "out-file", "new-item", "ni", "rename-item", "rni", "ren",
))
# Deletes of files the command picks itself (find(1), git-clean(1), rsync(1)):
# find's deleting actions and what its -exec or -execdir may run (-ok asks first),
# git's global options that take the next word, and rsync's --del... options.
DELETE_VERBS = frozenset(("find", "git", "rsync", "shred"))
FIND_DELETERS = frozenset(("rm", "unlink", "rmdir", "shred"))
GIT_VALUE_OPTIONS = frozenset(("-C", "-c", "--git-dir", "--work-tree", "--namespace", "--config-env",
                               "--shallow-file", "--attr-source"))
# git -c alias.NAME=!TEXT: git runs TEXT as a shell command (git-config(1)).
GIT_ALIAS_RE = re.compile(r"alias\.[^=]*=!(.*)", re.IGNORECASE | re.S)
# Programs named dotenv that print .env values: python-dotenv's list and get
# commands, after its group options -f/--file, -q/--quote and -e/--export (each
# takes a value), and dotenv-cli's -p NAME before -- (its -e, -v and -c take a value).
DOTENV_PRINTERS = ("list", "get")
DOTENV_VALUE_OPTIONS = frozenset(("-f", "--file", "-q", "--quote", "-e", "--export", "-v", "-c"))
DOTENV_REASON = ("a program that prints .env values (dotenv list, dotenv get, dotenv -p) is blocked "
                 "by the pre-tool guard")

# .env templates hold no secrets and pass.
ENV_TEMPLATES = (".env.example", ".env.sample")
# Names a glob is tried against: one it matches can reach a secret.
ENV_PROBES = (".env", ".env.local", ".env.production", ".env.development", ".env.test")
GLOB_CHARS = "*?["
# Where a word splits into parts that may each name a file (--env-file=.env,
# .env::$DATA, k@.env): =, : and @ outside a bracket expression ([[:alpha:]]).
PART_SPLIT_RE = re.compile(r"[=:@](?![^\[]*\])")
# Cut from the end of a name: dots and spaces (Windows drops them) and closing
# punctuation. A ] that may close a bracket expression (.en[uv]) is also kept.
NAME_END = " .),];}"
CLOSERS = "),];}"


def words_of(segment):
    """Split one segment into words: quotes dropped ('a b' is one word),
    a redirection apart (cat<.env) unless quoted ('>' keeps its quotes),
    unquoted {a,b} groups expanded (past
    MAX_BRACE_WORDS words BraceOverflow), switches glued to rd split off."""
    words = []
    for raw in WORD_RE.findall(segment):
        word = QUOTE_RE.sub("", raw)
        # A quoted '>' is an argument: it keeps its quotes, so it is no redirection.
        word = raw if word != raw and REDIRECT_RE.fullmatch(word) else word
        expanded = brace_words(word) if BRACE_RE.search(QUOTED_RE.sub("", raw)) else [word]
        if expanded is None:
            raise BraceOverflow()
        for each in filter(None, expanded):
            glued = CMD_GLUED_RE.fullmatch(each)
            words += glued.groups() if glued else [each]
    return words


def dialect_text(command, dialect):
    """command as its dialect reads quotes: PowerShell's curly quotes as
    quotes, and cmd's text from the command after /c or /k on."""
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
    """word and the words it may also stand for: its ${x:-WORD} operands, an
    assignment's value split at whitespace (x=" .env"; cat $x), and a URL
    percent-decoded (file:///p/.e%6Ev)."""
    operand = parameter_operands(word)
    found = [word] + ([operand] if operand is not None else [])
    found += [piece for each in found if ASSIGNMENT_RE.match(each) for piece in each.split("=", 1)[1].split()]
    return found + [unquote(each) for each in found if "%" in each and URL_WORD_RE.match(each)]


def _readings(command, dialect):
    """command as each reading sees it. Continuations are read joined and
    not, $'...' and $"..." both as Bash quoting and as plain text, \\ as a
    path separator (PowerShell, cmd) and as Bash's escape, ` as PowerShell's
    escape; in cmd ^ as an escape, and the word delimiters of the dialect."""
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


def _reading_parts(command, dialect):
    """The word lists of every reading's segments and pipeline stages."""
    for text in sorted(_readings(command, dialect)):
        parts = [part for regex in (TOP_SEPARATOR_RE, NESTED_SEPARATOR_RE) for part in regex.split(text)]
        for part in parts + [stage for stages in pipelines(text, dialect) for stage in stages]:
            yield words_of(part)


def segments(command, dialect, strict=False):
    """Every simple command in a command string, as word lists, in every
    reading. Quotes hide no separator, and a split at the unquoted ones
    only keeps a quoted command line whole (bash -c 'cat f | sh'). Bash
    text is also read as Bash reads it (bash_reading); with strict, a quote
    still open at its end raises UnclosedQuote."""
    reading = bash_reading(command) if dialect == "bash" else None
    if strict and reading is not None and not reading.closed:
        raise UnclosedQuote()
    seen, found = set(), []
    for words in list(_reading_parts(command, dialect)) + [list(each) for each in (reading.stages if reading else ())]:
        if words and tuple(words) not in seen:
            seen.add(tuple(words))
            found.append(words)
    return found


def all_pipelines(command, dialect):
    """pipelines() of command as its dialect reads it, and in Bash also the
    pipes Bash's own reading finds, a process substitution and a here-string
    read as one (sh <(echo x) and sh <<< 'x' as echo x | sh)."""
    found = pipelines(dialect_text(command, dialect), dialect)
    return found + [list(each) for each in bash_reading(command).pipelines] if dialect == "bash" else found


def command_start(words, dialect):
    """Index of the word a simple command runs: past assignments, shell
    keywords, redirections with their targets and, outside Bash (where $x
    is a word to expand and run), PowerShell's $name = ..."""
    i = 0
    while i < len(words):
        word = words[i]
        if REDIRECT_RE.fullmatch(word):
            i += 1 if COMPLETE_REDIRECT_RE.fullmatch(word) else 2
        elif (ASSIGNMENT_RE.match(word) or ASSIGN_OPERATOR_RE.fullmatch(word) or word.lower() in SHELL_KEYWORDS
              or (dialect != "bash" and word.startswith("$"))):
            i += 1
        else:
            break
    return i


def xargs_command_index(words, i):
    """Index in words of the command xargs runs, read from i (past xargs):
    its options and their values skipped."""
    while i < len(words) and words[i].startswith("-") and words[i] != "-":
        word, i = words[i], i + 1
        if word == "--":
            break
        if word.startswith("--"):
            name = word.split("=", 1)[0]
            i += "=" not in word and any(option.startswith(name) for option in XARGS_LONG_VALUE_OPTIONS)
            continue
        for j, letter in enumerate(word[1:], 2):
            if letter in XARGS_VALUE_OPTIONS:
                i += j == len(word)
                break
    return i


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


def pipelines(text, dialect):
    """Each pipeline in text as its stage texts, split at the |, |& and chain
    separators that no quote or escape of the dialect hides."""
    found, stages, start, quote, i = [], [], 0, None, 0
    while i < len(text):
        if _escaped(text, i, quote, dialect):
            i += 2
        elif quote is not None:
            quote = None if text[i] == quote[-1] else quote
            i += 1
        elif text[i] in QUOTE_CHARS[dialect]:
            quote = "$'" if text[i - 1:i + 1] == "$'" and dialect == "bash" else text[i]
            i += 1
        elif text[i] == "|" and text[i:i + 2] != "||":
            stages, start = stages + [text[start:i]], i + (2 if text[i:i + 2] == "|&" else 1)
            i = start
        elif _separator(text, i, dialect):
            found, stages = found + [stages + [text[start:i]]], []
            i += _separator(text, i, dialect)
            start = i
        else:
            i += 1
    return found + [stages + [text[start:]]]


def command_name(word):
    """Lowercased basename without parentheses or .exe: /bin/rm, ("curl.exe")
    and curl.exe name rm and curl."""
    name = word.lower().rsplit("/", 1)[-1].strip("()")
    return name[:-4] if name.endswith(".exe") else name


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
    """The texts a plain echo or printf stage writes, as written and with its
    escapes decoded (printf, echo -e, echo \\0NNN), or None when the stage is
    anything else or its text holds a variable or a printf conversion. reader:
    the dialect of the shell the text is piped into."""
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
    """path as Windows and POSIX resolve it: / separators, the drive (C:)
    dropped, an NTFS stream (::$DATA) and trailing dots and spaces cut from
    each part, . and .. folded."""
    parts = re.sub(r"^[A-Za-z]:", "", path.replace("\\", "/")).split("/")
    return posixpath.normpath("/".join(part.split(":", 1)[0].rstrip(" .") or part for part in parts))


def is_env_word(word, dot_gate=True):
    """True when a word names a .env file: its basename, or a part of
    it after =, : or @ (--env-file=.env, .env::$DATA, k@.env), is .env or
    .env.<name> in any case, trailing dots dropped as Windows does, or
    a glob that can match one, as written or with . and .. folded
    (.env\\.). The same holds for the words word_spellings gives. With
    dot_gate (Bash, the Glob tool) a glob counts only when it starts with a dot or names env, as Bash globs skip
    dotfiles; cmd, PowerShell and the Grep tool's globs have no such rule.
    Templates (.env.example) pass."""
    return any(_names_env(each, dot_gate) for each in word_spellings(word))


def _names_env(word, dot_gate):
    """_is_env_word for one spelling, each expansion in it marked first."""
    word = mark_expansions(word)
    if BRACE_RE.search(word):
        return any(_names_env(each, dot_gate) for each in brace_words(word) or brace_outline(word))
    bases = {path.replace("\\", "/").rsplit("/", 1)[-1].lower() for path in (word, normal_path(word))}
    return any(_is_env_name(part, dot_gate) for base in bases for part in PART_SPLIT_RE.split(base))


def lone_star(word):
    """True when word is made only of * characters, optionally followed by any
    of ) ] } , ; (*, **, *), **]). In cmd and PowerShell a lone * is also
    multiplication and Select-Object's every property."""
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
    """True when path names one of the guard's files or a settings file."""
    for each in (path, normal_path(path)):
        parts = each.replace("\\", "/").lower().rstrip(" ./").split("/")
        if parts[-1] in GUARD_SCRIPTS or (
                len(parts) > 1 and parts[-2] in SETTINGS_DIRS and parts[-1] in SETTINGS_FILES):
            return True
    return False


def is_guard_dir(path):
    """True when path is a folder that holds settings files (.claude, .gemini)."""
    return normal_path(path).lower().rsplit("/", 1)[-1] in SETTINGS_DIRS


def option_values(word):
    """word and, in an option word, the value after its first = or :
    (--target-directory=x, -Path:x, --command=TEXT)."""
    return [word] + [word.split(sep, 1)[1] for sep in "=:" if word.startswith("-") and sep in word]


def path_values(word):
    """option_values, and the value after = in any other word (dd of=x)."""
    return option_values(word) + ([word.split("=", 1)[1]] if "=" in word and not word.startswith("-") else [])


def writes_guard_file(words, positions):
    """True when a segment redirects output into, or runs a write
    command on, one of the guard's files or a settings file."""
    writer = any(command_name(words[i]) in SHELL_WRITE_COMMANDS for i in positions)
    previous = ""
    for word in words:
        redirected = ">" in previous and REDIRECT_RE.fullmatch(previous)
        if any(((writer or redirected) and is_guard_file(path)) or (writer and is_guard_dir(path))
               for path in path_values(word)):
            return True
        previous = word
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
    """(force, d/x/X, dry run) set by git clean's arguments; -e takes a value."""
    found, skip = set(), False
    for word in args:
        if skip:
            skip = False
            continue
        if word == "--":
            break
        if word.startswith("--"):
            found |= {"f"} if len(word) > 2 and "--force".startswith(word) else set()
            found |= {"n"} if word == "--dry-run" else set()
            skip = "=" not in word and len(word) > 2 and "--exclude".startswith(word)
        elif word.startswith("-"):
            letters = word[1:].split("e", 1)
            found |= set(letters[0])
            skip = len(letters) > 1 and not letters[1]
    return "f" in found, bool(found & set("dxX")), "n" in found


def bulk_delete(name, args):
    """True when name, run with args, deletes files it picks itself: find
    -delete, find -exec or -execdir running rm, unlink, rmdir or shred, git
    clean with -f and -d, -x or -X (not -n or --dry-run), rsync with an option
    that starts with --del but not --delay (--del, --delete*), and shred."""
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


def prints_env(args):
    """True when dotenv, run with args, prints .env values: its first word that
    is neither an option nor an option's value is list or get, or a -p option
    comes before it and before --. A value is skipped unless it starts with -."""
    skip = False
    for arg in args:
        if skip and not arg.startswith("-"):
            skip = False
        elif arg == "--":
            return False
        elif arg.startswith("-p"):
            return True
        elif arg.startswith("-"):
            skip = arg in DOTENV_VALUE_OPTIONS
        else:
            return arg in DOTENV_PRINTERS
    return False
