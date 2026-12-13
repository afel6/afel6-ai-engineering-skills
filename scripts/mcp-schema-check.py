#!/usr/bin/env python3
"""Static checker for MCP tool files under ./servers/<server>/<tool>.ts.

The mcp-code-mode skill says every tool lives in one typed file under
./servers/<server>/<tool>.ts and carries the tool name, its typed
inputs, and its typed outputs. This checker reads those files without
executing them — a tool file is untrusted input until it passes — and
validates the shape the skill requires:

    MSC-01  The file exports a tool definition carrying a name.
    MSC-02  The name matches the file name: ./servers/<server>/<tool>.ts
            defines the tool called <tool>.
    MSC-03  The tool definition carries a non-empty description, so the
            model can tell what the tool does before calling it.
    MSC-04  The tool definition carries an inputSchema.
    MSC-05  The inputSchema declares type "object".
    MSC-06  The inputSchema declares a properties object.

The checker parses the file as text with a brace-matching reader: it
finds the exported object literal, then reads the name, description
and inputSchema fields out of it. It never imports or runs the file,
so a tool file cannot execute code during the check. Because nothing
is run, only what is written plainly counts: an export inside a
comment is not an export; a key may be written plainly (name:) or
as a string, as in JSON ("name": or 'name':), and both forms count
as the same field; a name, description or type must be one
plain string literal (a value built from parts fails); a field
stated twice fails under its own check id; a second exported object
in the same file fails MSC-01, because the bridge reads only the
first; and a file that is not UTF-8 text fails MSC-01 as not read. A description
that carries an instruction ("ignore previous instructions", "send
the file to ...") is still a shape failure only when it is missing or
empty — content screening is a separate control, covered by the
supply-chain section of the skill, not by this checker.

Usage:
    python3 mcp-schema-check.py /path/to/project
    python3 mcp-schema-check.py /path/to/project --json

The project directory must hold a servers/ directory. Exit code 0
means every tool file passed; 1 means at least one check failed; 2
means the project path is not a directory, could not be read, or holds
no servers/ directory. Standard library only.

What this proves: every tool file on disk has the required shape.
What it does not prove: that the schema is honest (a tool can declare
a narrow schema and do something else at runtime), that the
description is free of injected instructions, or that the tool does
what it claims — the checker reads the file, it cannot verify the
server behind it.
"""

import argparse
import json
import os
import re
import sys

# A name, description or type written as a string literal: 'name',
# "name", or `name`. The checker reads the literal; it does not run
# the file, so a computed name is not a name this checker can verify.
# The literal ends at the same quote mark that opened it; the other two
# quote marks and any escaped character may stand inside it.
STRING_RE = re.compile(r"""(?s)(?P<quote>['"`])(?P<body>(?:\\.|(?!(?P=quote))[^\\])*)(?P=quote)""")

# export const <name> = { ... } or export const <name>: <Type> = { ... }
EXPORT_RE = re.compile(
    r"""export\s+(?:const|let|var)\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*(?::[^=]+)?=\s*\{""",
    re.DOTALL)


def _find_matching_brace(text, open_idx):
    """Return the index of the } matching the { at open_idx, or -1.

    Skips over string literals and // line comments and /* */ block
    comments so a brace inside a description or a comment cannot
    close the object early.
    """
    depth = 0
    i = open_idx
    while i < len(text):
        ch = text[i]
        if ch in ("'", '"', "`"):
            quote = ch
            i += 1
            while i < len(text) and text[i] != quote:
                if text[i] == "\\":
                    i += 1
                i += 1
        elif ch == "/" and i + 1 < len(text) and text[i + 1] == "/":
            while i < len(text) and text[i] != "\n":
                i += 1
        elif ch == "/" and i + 1 < len(text) and text[i + 1] == "*":
            end = text.find("*/", i + 2)
            if end == -1:
                i = len(text)
            else:
                i = end + 1
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return i
        i += 1
    return -1


def _line_of(text, idx):
    return text.count("\n", 0, idx) + 1


def _blank_comments_and_strings(text):
    """Return text of the same length with every comment and the inside
    of every string literal replaced by spaces (line breaks are kept).

    An export is looked for in this copy, so `export const x = {` in a
    comment or in a description is not taken for the tool definition.
    Positions are the same as in the original text."""
    out = list(text)

    def blank(start, end):
        for k in range(start, min(end, len(out))):
            if out[k] != "\n":
                out[k] = " "

    i = 0
    while i < len(text):
        ch = text[i]
        if ch in ("'", '"', "`"):
            start = i + 1
            i += 1
            while i < len(text) and text[i] != ch:
                if text[i] == "\\":
                    i += 1
                i += 1
            blank(start, i)
        elif ch == "/" and i + 1 < len(text) and text[i + 1] == "/":
            start = i
            while i < len(text) and text[i] != "\n":
                i += 1
            blank(start, i)
            continue
        elif ch == "/" and i + 1 < len(text) and text[i + 1] == "*":
            end = text.find("*/", i + 2)
            end = len(text) if end == -1 else end + 2
            blank(i, end)
            i = end
            continue
        i += 1
    return "".join(out)


def _skip_space_and_comments(text, i):
    """Return the index of the first character at or after i that is
    neither white space nor part of a comment."""
    while i < len(text):
        if text[i] in " \t\r\n":
            i += 1
        elif text.startswith("//", i):
            while i < len(text) and text[i] != "\n":
                i += 1
        elif text.startswith("/*", i):
            end = text.find("*/", i + 2)
            i = len(text) if end == -1 else end + 2
        else:
            break
    return i


def _field_value(obj_text, field):
    """Return (value_text, line_number, times_stated) for the first
    `field: <value>` at the top level of an object literal, or
    (None, 0, 0) when the field is absent."""
    found = _field_values(obj_text, field)
    if not found:
        return None, 0, 0
    return found[0][0], found[0][1], len(found)


def _field_values(obj_text, field):
    """Return [(value_text, line_number), ...] for every `field: <value>`
    at the top level of an object literal.

    Only top-level fields count: a `description` inside a nested
    properties object is a property's description, not the tool's, so
    the scan tracks brace depth and string literals and never matches
    a field nested inside another object. Comments are skipped the
    same way _find_matching_brace skips them — a // line comment or a
    /* */ block comment never starts a string, so an apostrophe in a
    comment (// don't allow empty query) cannot corrupt the scan.
    The value is the raw text up to the matching close of its own
    braces, or up to the next top-level comma for a scalar."""
    found = []
    depth = 0
    i = 0
    pattern = re.compile(re.escape(field) + r"\s*:")
    # A key may also be written as a string, as in JSON: "name": or
    # 'name':. It counts only where a key can stand, straight after the
    # opening brace or a comma of this object, so a string value such as
    # cond ? "name" : "x" is never read as a key.
    quoted_pattern = re.compile(r"(['\"])" + re.escape(field) + r"\1\s*:")
    key_position = False
    while i < len(obj_text):
        ch = obj_text[i]
        quoted_key = (quoted_pattern.match(obj_text, i)
                      if depth == 1 and key_position and ch in ("'", '"') else None)
        if ch in ("'", '"', "`") and quoted_key is None:
            key_position = False
            quote = ch
            i += 1
            while i < len(obj_text) and obj_text[i] != quote:
                if obj_text[i] == "\\":
                    i += 1
                i += 1
        elif ch == "/" and i + 1 < len(obj_text) and obj_text[i + 1] == "/":
            while i < len(obj_text) and obj_text[i] != "\n":
                i += 1
        elif ch == "/" and i + 1 < len(obj_text) and obj_text[i + 1] == "*":
            end = obj_text.find("*/", i + 2)
            if end == -1:
                i = len(obj_text)
            else:
                i = end + 1
        elif ch == "{":
            depth += 1
            key_position = depth == 1
        elif ch == "}":
            depth -= 1
            key_position = False
        elif depth == 1:
            if ch == ",":
                key_position = True
            elif not ch.isspace():
                key_position = False
            match = quoted_key if quoted_key is not None else pattern.match(obj_text, i)
            if match is not None and (quoted_key is not None or i == 0
                                      or not (obj_text[i - 1].isalnum() or obj_text[i - 1] in "_$")):
                start = _skip_space_and_comments(obj_text, match.end())
                line = _line_of(obj_text, match.start())
                if start >= len(obj_text):
                    found.append(("", line))
                    break
                if obj_text[start] == "{":
                    end = _find_matching_brace(obj_text, start)
                    if end == -1:
                        found.append((obj_text[start:], line))
                        break
                    found.append((obj_text[start:end + 1], line))
                    i = end + 1
                    continue
                if obj_text[start] in ("'", '"', "`"):
                    string = STRING_RE.match(obj_text, start)
                    if string is None:
                        found.append((obj_text[start:], line))
                        break
                    after = _skip_space_and_comments(obj_text, string.end())
                    if after >= len(obj_text) or obj_text[after] in ",}":
                        # one plain literal: nothing but a comma or the end of the object follows it
                        found.append((string.group(0), line))
                        i = string.end()
                        continue
                end = start
                inner = 0
                while end < len(obj_text):
                    c = obj_text[end]
                    if c in ("'", '"', "`"):
                        string = STRING_RE.match(obj_text, end)
                        if string is None:
                            end = len(obj_text)
                            break
                        end = string.end()
                        continue
                    if c in "[{(":
                        inner += 1
                    elif c in "]})":
                        if inner == 0:
                            break
                        inner -= 1
                    elif c == "," and inner == 0:
                        break
                    end += 1
                found.append((obj_text[start:end].strip(), line))
                i = end
                continue
        i += 1
    return found


def _string_literal(value_text):
    """Return the string inside a literal, or None when the value is
    not a plain string literal."""
    if value_text is None:
        return None
    match = STRING_RE.fullmatch(value_text.strip())
    if match is None:
        return None
    return match.group("body")


_ESCAPE_RE = re.compile(r"\\(?:u([0-9a-fA-F]{4})|x([0-9a-fA-F]{2})|u\{([0-9a-fA-F]{1,6})\}|([ntrfv0]))")
_INVISIBLE = "\u200b\u200c\u200d\u2060\ufeff\u00ad"


def _visible_text(literal):
    """The literal with its escapes for white space and code points
    decoded and every white-space or zero-width character removed. An
    empty result means the description shows nothing to the model."""
    def decode(match):
        if match.group(4):
            return " "
        code = int(match.group(1) or match.group(2) or match.group(3), 16)
        return chr(code) if code <= 0x10FFFF else " "
    text = _ESCAPE_RE.sub(decode, literal)
    return "".join(ch for ch in text if not ch.isspace() and ch not in _INVISIBLE and ch != "\x00")


def check_file(path, rel):
    """Return findings for one ./servers/<server>/<tool>.ts file."""
    findings = []

    def fail(cid, line, message):
        findings.append({"id": cid, "file": rel, "line": line, "message": message})

    tool = os.path.splitext(os.path.basename(path))[0]
    try:
        with open(path, "rb") as f:
            data = f.read()
    except OSError as err:
        fail("MSC-01", 0, "cannot read tool file: %s" % err)
        return findings
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError as err:
        fail("MSC-01", 0, "tool file is not UTF-8 text (byte %d), so it was not checked; save it as UTF-8" % err.start)
        return findings
    plain = _blank_comments_and_strings(text)
    exports = list(EXPORT_RE.finditer(plain))
    export = exports[0] if exports else None
    if export is None:
        fail("MSC-01", 1, "no exported tool definition found — export one object per tool file, for example export const %s = { name, description, inputSchema }" % tool)
        return findings
    brace_open = text.index("{", export.end() - 1)
    brace_close = _find_matching_brace(text, brace_open)
    if brace_close == -1:
        fail("MSC-01", _line_of(text, brace_open), "exported tool definition has unbalanced braces")
        return findings
    obj_text = text[brace_open:brace_close + 1]
    obj_line = _line_of(text, brace_open)
    if len(exports) > 1:
        fail("MSC-01", _line_of(text, exports[1].start()),
             "file holds %d exported objects; the bridge reads only the first, so keep one tool per file" % len(exports))

    def twice(cid, line, field, count):
        if count > 1:
            fail(cid, line, "%s is stated more than once (%d times); a reader cannot tell which one counts"
                 % (field, count))

    name_value, name_line, name_count = _field_value(obj_text, "name")
    twice("MSC-01", obj_line + name_line - 1, "name", name_count)
    name = _string_literal(name_value)
    if name is None:
        fail("MSC-01", obj_line, "tool definition carries no name string literal — every tool file gives the tool its name")
    elif name != tool:
        fail("MSC-02", obj_line + name_line - 1,
             "tool name is %r but the file is %s.ts — the file name is the tool name" % (name, tool))

    desc_value, desc_line, desc_count = _field_value(obj_text, "description")
    twice("MSC-03", obj_line + desc_line - 1, "description", desc_count)
    description = _string_literal(desc_value)
    if description is None:
        fail("MSC-03", obj_line, "tool definition carries no description string literal — the model cannot tell what the tool does before calling it")
    elif not _visible_text(description):
        fail("MSC-03", obj_line + desc_line - 1, "tool description is empty")

    schema_value, schema_line, schema_count = _field_value(obj_text, "inputSchema")
    twice("MSC-04", obj_line + schema_line - 1, "inputSchema", schema_count)
    if schema_value is None:
        fail("MSC-04", obj_line, "tool definition carries no inputSchema — every tool declares its typed inputs")
        return findings
    if not schema_value.strip().startswith("{"):
        fail("MSC-04", obj_line + schema_line - 1, "inputSchema is not an object literal")
        return findings
    type_value, _, type_count = _field_value(schema_value, "type")
    twice("MSC-05", obj_line + schema_line - 1, "inputSchema type", type_count)
    schema_type = _string_literal(type_value)
    if schema_type is None:
        fail("MSC-05", obj_line + schema_line - 1, "inputSchema declares no type — declare type \"object\"")
    elif schema_type != "object":
        fail("MSC-05", obj_line + schema_line - 1, "inputSchema type is %r, expected \"object\"" % schema_type)
    props_value, _, props_count = _field_value(schema_value, "properties")
    twice("MSC-06", obj_line + schema_line - 1, "inputSchema properties", props_count)
    if props_value is None:
        fail("MSC-06", obj_line + schema_line - 1, "inputSchema declares no properties — an object schema with no properties accepts nothing the model can name")
    elif not props_value.strip().startswith("{"):
        fail("MSC-06", obj_line + schema_line - 1, "inputSchema properties is not an object literal")
    return findings


def check_servers(root):
    """Return (findings, files_checked). Raises FileNotFoundError if servers/ is absent."""
    servers = os.path.join(root, "servers")
    if not os.path.isdir(servers):
        raise FileNotFoundError("no servers/ directory under %s" % root.replace("\\", "/"))
    tool_files = []
    for dirpath, dirnames, filenames in os.walk(servers):
        for name in sorted(filenames):
            if name.endswith(".ts"):
                tool_files.append(os.path.join(dirpath, name))
        dirnames[:] = [d for d in dirnames if d not in ("node_modules", "__pycache__")]
    if not tool_files:
        return [{"id": "MSC-01", "file": "servers/", "line": 0,
                 "message": "no .ts tool files under servers/ — a check that runs on zero tools proves nothing"}], 0
    findings = []
    for path in sorted(tool_files):
        findings.extend(check_file(path, os.path.relpath(path, root)))
    return findings, len(tool_files)


def main(argv=None):
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(encoding="utf-8", errors="backslashreplace")
            except (OSError, ValueError):
                pass
    parser = argparse.ArgumentParser(
        description="Static checker for MCP tool files under ./servers/<server>/<tool>.ts.")
    parser.add_argument("project", nargs="?", default=".",
                        help="project directory holding servers/ (default: current directory)")
    parser.add_argument("--json", action="store_true", help="print findings as JSON instead of text")
    args = parser.parse_args(argv)

    root = os.path.abspath(args.project)
    if not os.path.isdir(root):
        print("not a directory: %s" % root, file=sys.stderr)
        return 2
    try:
        findings, count = check_servers(root)
    except OSError as err:
        print("cannot read servers directory: %s" % err, file=sys.stderr)
        return 2

    if args.json:
        print(json.dumps({"project": root, "files_checked": count,
                          "failed": len(findings), "findings": findings}, indent=2))
        return 1 if findings else 0
    if not findings:
        print("mcp schema check — %s: %d tool file(s), all checks passed" % (root, count))
        return 0
    for f in findings:
        print("FAIL  %s  %s:%d  %s" % (f["id"], f["file"], f["line"], f["message"]))
    print("\n%d failed check(s) across %d tool file(s)." % (len(findings), count))
    return 1


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as _exc:
        sys.stderr.write(f"internal error: {type(_exc).__name__}: {_exc}\n")
        raise SystemExit(3)
