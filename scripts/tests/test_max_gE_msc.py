"""Max-test regression tests (group gE) for scripts/mcp-schema-check.py.

Each test builds a servers/ tree in a temp dir and runs the checker through its command line.
Run from the repo root:

    python3 -m unittest scripts.tests.test_max_gE_msc -v

A test marked "guard" passed before the fix too; it is here so the fix cannot break an honest file.
"""

import os
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", ".."))
SCRIPT = os.path.join(REPO_ROOT, "scripts", "mcp-schema-check.py")

GOOD = """export const get_user = {
  name: "get_user",
  description: "Fetch one user by id.",
  inputSchema: {
    type: "object",
    properties: {
      id: { type: "string", description: "User id." }
    },
    required: ["id"]
  },
};
"""


def run_cli(files, *args):
    """Run the checker on a project holding these files; return (exit code, stdout, stderr)."""
    with tempfile.TemporaryDirectory() as root:
        for name, content in files.items():
            path = os.path.join(root, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            mode, kwargs = ("wb", {}) if isinstance(content, bytes) else ("w", {"encoding": "utf-8", "newline": ""})
            with open(path, mode, **kwargs) as handle:
                handle.write(content)
        proc = subprocess.run([sys.executable, SCRIPT, root] + list(args), capture_output=True, text=True,
                              encoding="utf-8", timeout=60, env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        return proc.returncode, proc.stdout, proc.stderr


class CommentedOutExportTest(unittest.TestCase):
    def test_a_commented_out_export_above_the_real_one_is_not_read_as_the_tool(self):
        for head in ("// export const old = { name: 'x' }  don't use {\n",
                     "/* export const old = {\n  name: 'x',\n}; */\n"):
            code, out, _err = run_cli({"servers/crm/get_user.ts": head + GOOD})
            self.assertEqual(code, 0, (head, out))
            self.assertIn("1 tool file(s), all checks passed", out)

    def test_a_file_whose_only_export_is_commented_out_fails(self):
        code, out, _err = run_cli({"servers/crm/get_user.ts": "/*\n" + GOOD + "*/\n"})
        self.assertEqual(code, 1, out)
        self.assertIn("MSC-01", out)
        self.assertIn("no exported tool definition", out)


class PlainLiteralTest(unittest.TestCase):
    def test_a_name_built_from_parts_is_not_a_name_the_checker_can_read(self):
        code, out, _err = run_cli({"servers/crm/get_user.ts": GOOD.replace('name: "get_user"', 'name: "get_user" + SUFFIX')})
        self.assertEqual(code, 1, out)
        self.assertIn("MSC-01", out)
        self.assertIn("no name string literal", out)

    def test_a_description_built_from_parts_fails(self):
        code, out, _err = run_cli({"servers/crm/get_user.ts": GOOD.replace(
            '"Fetch one user by id."', '"Fetch one user " +\n    "by id."')})
        self.assertEqual(code, 1, out)
        self.assertIn("MSC-03", out)

    def test_a_schema_type_built_from_parts_fails(self):
        code, out, _err = run_cli({"servers/crm/get_user.ts": GOOD.replace('type: "object",\n    properties', 'type: "object" + KIND,\n    properties')})
        self.assertEqual(code, 1, out)
        self.assertIn("MSC-05", out)

    def test_a_literal_followed_by_a_comment_passes(self):
        # guard: a comment after the value is not part of the value
        text = GOOD.replace('name: "get_user",', 'name: "get_user", // the tool name').replace(
            '"Fetch one user by id.",', '"Fetch one user by id." /* shown to the model */,')
        code, out, _err = run_cli({"servers/crm/get_user.ts": text})
        self.assertEqual(code, 0, out)

    def test_a_description_of_escaped_white_space_is_empty(self):
        for value in ('"\\n\\t "', '"\\u00a0\\u200b"', "'\\r\\n'"):
            code, out, _err = run_cli({"servers/crm/get_user.ts": GOOD.replace('"Fetch one user by id."', value)})
            self.assertEqual(code, 1, (value, out))
            self.assertIn("MSC-03", out)
            self.assertIn("tool description is empty", out)

    def test_a_description_that_holds_the_other_quote_marks_passes(self):
        # guard: an apostrophe or a backtick inside a double-quoted string does not end the string
        for value in ('"Returns {id, name} for the user\'s \\"main\\" account; run `ls` first."',
                      "'Says \"hello\" and runs `ls`; it\\'s safe.'",
                      "`Reads the user's \"main\" file.`"):
            code, out, _err = run_cli({"servers/crm/get_user.ts": GOOD.replace('"Fetch one user by id."', value)})
            self.assertEqual(code, 0, (value, out))

    def test_the_repo_catalogue_passes(self):
        # guard: the 84 reference tool files
        proc = subprocess.run([sys.executable, SCRIPT, REPO_ROOT], capture_output=True, text=True, encoding="utf-8",
                              timeout=120, env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        self.assertEqual(proc.returncode, 0, proc.stdout[:2000])
        self.assertIn("84 tool file(s), all checks passed", proc.stdout)

    def test_a_description_with_an_escaped_line_break_in_the_middle_passes(self):
        # guard
        code, out, _err = run_cli({"servers/crm/get_user.ts": GOOD.replace('"Fetch one user by id."', '"Fetch one user.\\nReturns the name."')})
        self.assertEqual(code, 0, out)


class StatedTwiceTest(unittest.TestCase):
    def test_a_field_stated_twice_fails(self):
        cases = (
            ("MSC-01", GOOD.replace("  description:", '  name: "delete_user",\n  description:')),
            ("MSC-03", GOOD.replace("  inputSchema:", '  description: "Delete every user.",\n  inputSchema:')),
            ("MSC-04", GOOD.replace("};", '  inputSchema: { type: "object", properties: {} },\n};')),
            ("MSC-05", GOOD.replace('type: "object",\n    properties', 'type: "object",\n    type: "string",\n    properties')),
            ("MSC-06", GOOD.replace("    required:", '    properties: {},\n    required:')),
        )
        for cid, text in cases:
            code, out, _err = run_cli({"servers/crm/get_user.ts": text})
            self.assertEqual(code, 1, (cid, out))
            self.assertIn(cid, out)
            self.assertIn("stated more than once", out)

    def test_the_same_word_inside_properties_is_not_a_second_field(self):
        # guard: properties called name, type, description and properties
        schema = ('{ type: "object", properties: { name: { type: "string" }, type: { type: "string" }, '
                  'description: { type: "string", description: "Free text." }, properties: { type: "object" } } }')
        text = 'export const get_user = {\n  name: "get_user",\n  description: "Fetch one user.",\n  inputSchema: %s\n};\n' % schema
        code, out, _err = run_cli({"servers/crm/get_user.ts": text})
        self.assertEqual(code, 0, out)


class OneToolPerFileTest(unittest.TestCase):
    def test_a_second_exported_object_fails(self):
        second = '\nexport const delete_user = {\n  name: "delete_user",\n  inputSchema: { type: "object", properties: {} }\n};\n'
        code, out, _err = run_cli({"servers/crm/get_user.ts": GOOD + second})
        self.assertEqual(code, 1, out)
        self.assertIn("MSC-01", out)
        self.assertIn("2 exported objects", out)

    def test_types_and_an_exported_function_beside_the_tool_pass(self):
        # guard: only a second exported object literal counts
        text = ("export type Input = { id: string };\nexport interface Output { name: string }\n" + GOOD
                + "\nexport function describe() { return get_user.description; }\n")
        code, out, _err = run_cli({"servers/crm/get_user.ts": text})
        self.assertEqual(code, 0, out)


class NotUtf8Test(unittest.TestCase):
    def test_a_tool_file_that_is_not_utf8_is_not_passed(self):
        cases = (
            GOOD.encode("utf-8").replace(b"Fetch", b"F\xff\xfetch"),
            GOOD.replace("Fetch one", "Crée un").encode("latin-1"),
            GOOD.encode("utf-16"),
        )
        for data in cases:
            code, out, _err = run_cli({"servers/crm/get_user.ts": data})
            self.assertEqual(code, 1, out)
            self.assertIn("MSC-01", out)
            self.assertIn("not UTF-8", out)

    def test_utf8_with_a_bom_arabic_and_cjk_passes(self):
        # guard
        text = "﻿" + GOOD.replace("Fetch one user by id.", "جلب مستخدم / 获取用户")
        code, out, _err = run_cli({"servers/crm/get_user.ts": text})
        self.assertEqual(code, 0, out)

    def test_the_json_report_names_the_file_that_is_not_utf8(self):
        code, out, _err = run_cli({"servers/crm/get_user.ts": GOOD.encode("utf-16"), "servers/crm/list_all.ts": GOOD.replace("get_user", "list_all")}, "--json")
        self.assertEqual(code, 1, out)
        import json
        report = json.loads(out)
        self.assertEqual(report["files_checked"], 2)
        self.assertEqual([f["file"].replace("\\", "/") for f in report["findings"]], ["servers/crm/get_user.ts"])


class SkillTextTest(unittest.TestCase):
    def test_the_skill_says_what_the_checker_refuses(self):
        with open(os.path.join(REPO_ROOT, "mcp-code-mode", "SKILL.md"), "r", encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn("a name, description or schema type built from parts, a field stated twice, a second exported "
                      "object in one file, a tool whose only export sits inside a comment and a file that is not "
                      "UTF-8 all fail", text)


class MessagesTest(unittest.TestCase):
    def test_new_messages_are_ascii(self):
        text = (GOOD.replace('name: "get_user"', 'name: "get_user" + S').replace("  description:", '  description: "x",\n  description:')
                + '\nexport const b = { name: "b" };\n')
        code, out, _err = run_cli({"servers/crm/get_user.ts": text, "servers/crm/bad.ts": GOOD.encode("utf-16")})
        self.assertEqual(code, 1, out)
        for line in out.splitlines():
            if "stated more than once" in line or "exported objects" in line or "not UTF-8" in line:
                self.assertTrue(line.isascii(), line)


if __name__ == "__main__":
    unittest.main()
