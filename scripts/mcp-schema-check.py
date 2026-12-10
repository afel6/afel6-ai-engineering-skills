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
so a tool file cannot execute code during the check. A description
that carries an instruction ("ignore previous instructions", "send
the file to ...") is still a shape failure only when it is missing or
empty — content screening is a separate control, covered by the
supply-chain section of the skill, not by this checker.

Usage:
    python3 mcp-schema-check.py /path/to/project
    python3 mcp-schema-check.py /path/to/project --json

The project directory must hold a servers/ directory. Exit code 0
means every tool file passed; 1 means at least one check failed
(including a missing or empty servers/ directory); 2 means the project
path is not a directory or could not be read. Standard library only.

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
STRING_RE = re.compile(r"""['"`]([^'"`\\]*(?:\\.[^'"`\\]*)*)['"`]""")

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


def _field_value(obj_text, field):
    """Return (value_text, line_number) for `field: <value>` at the top
    level of an object literal, or (None, 0) when the field is absent.

    Only top-level fields count: a `description` inside a nested
    properties object is a property's description, not the tool's, so
    the scan tracks brace depth and string literals and never matches
    a field nested inside another object. Comments are skipped the
    same way _find_matching_brace skips them — a // line comment or a
    /* */ block comment never starts a string, so an apostrophe in a
    comment (// don't allow empty query) cannot corrupt the scan.
    The value is the raw text up to the matching close of its own
    braces, or up to the next top-level comma for a scalar."""
    depth = 0
    i = 0
    pattern = re.compile(re.escape(field) + r"\s*:")
    while i < len(obj_text):
        ch = obj_text[i]
        if ch in ("'", '"', "`"):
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
        elif ch == "}":
            depth -= 1
        elif depth == 1:
            match = pattern.match(obj_text, i)
            if match is not None and (i == 0 or not (obj_text[i - 1].isalnum() or obj_text[i - 1] in "_$")):
                start = match.end()
                while start < len(obj_text) and obj_text[start] in " \t\n":
                    start += 1
                line = _line_of(obj_text, match.start())
                if start >= len(obj_text):
                    return "", line
                if obj_text[start] == "{":
                    end = _find_matching_brace(obj_text, start)
                    if end == -1:
                        return obj_text[start:], line
                    return obj_text[start:end + 1], line
                if obj_text[start] in ("'", '"', "`"):
                    string = STRING_RE.match(obj_text, start)
                    if string is None:
                        return obj_text[start:], line
                    return string.group(0), line
                end = start
                inner = 0
                while end < len(obj_text):
                    c = obj_text[end]
                    if c in "[{(":
                        inner += 1
                    elif c in "]})":
                        if inner == 0:
                            break
                        inner -= 1
                    elif c == "," and inner == 0:
                        break
                    end += 1
                return obj_text[start:end].strip(), line
        i += 1
    return None, 0


def _string_literal(value_text):
    """Return the string inside a literal, or None when the value is
    not a plain string literal."""
    if value_text is None:
        return None
    match = STRING_RE.match(value_text.strip())
    if match is None:
        return None
    return match.group(1)


def check_file(path, rel):
    """Return findings for one ./servers/<server>/<tool>.ts file."""
    findings = []

    def fail(cid, line, message):
        findings.append({"id": cid, "file": rel, "line": line, "message": message})

    tool = os.path.splitext(os.path.basename(path))[0]
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as f:
            text = f.read()
    except OSError as err:
        fail("MSC-01", 0, "cannot read tool file: %s" % err)
        return findings
    export = EXPORT_RE.search(text)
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

    name_value, name_line = _field_value(obj_text, "name")
    name = _string_literal(name_value)
    if name is None:
        fail("MSC-01", obj_line, "tool definition carries no name string literal — every tool file gives the tool its name")
    elif name != tool:
        fail("MSC-02", obj_line + name_line - 1,
             "tool name is %r but the file is %s.ts — the file name is the tool name" % (name, tool))

    desc_value, desc_line = _field_value(obj_text, "description")
    description = _string_literal(desc_value)
    if description is None:
        fail("MSC-03", obj_line, "tool definition carries no description string literal — the model cannot tell what the tool does before calling it")
    elif not description.strip():
        fail("MSC-03", obj_line + desc_line - 1, "tool description is empty")

    schema_value, schema_line = _field_value(obj_text, "inputSchema")
    if schema_value is None:
        fail("MSC-04", obj_line, "tool definition carries no inputSchema — every tool declares its typed inputs")
        return findings
    if not schema_value.strip().startswith("{"):
        fail("MSC-04", obj_line + schema_line - 1, "inputSchema is not an object literal")
        return findings
    type_value, _ = _field_value(schema_value, "type")
    schema_type = _string_literal(type_value)
    if schema_type is None:
        fail("MSC-05", obj_line + schema_line - 1, "inputSchema declares no type — declare type \"object\"")
    elif schema_type != "object":
        fail("MSC-05", obj_line + schema_line - 1, "inputSchema type is %r, expected \"object\"" % schema_type)
    props_value, _ = _field_value(schema_value, "properties")
    if props_value is None:
        fail("MSC-06", obj_line + schema_line - 1, "inputSchema declares no properties — an object schema with no properties accepts nothing the model can name")
    elif not props_value.strip().startswith("{"):
        fail("MSC-06", obj_line + schema_line - 1, "inputSchema properties is not an object literal")
    return findings


def check_servers(root):
    """Return (findings, files_checked)."""
    servers = os.path.join(root, "servers")
    if not os.path.isdir(servers):
        return [{"id": "MSC-01", "file": "servers/", "line": 0,
                 "message": "no servers/ directory — tools live in one typed file per tool under ./servers/<server>/<tool>.ts"}], 0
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
