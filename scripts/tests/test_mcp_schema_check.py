"""Regression tests for scripts/mcp-schema-check.py.

Each test builds a servers/ tree in a temp dir and runs the checker
through its CLI. Run from the repo root:

    python3 -m unittest discover -s scripts/tests -v

The suite proves what the checker catches and what it deliberately
does not claim: tool name, description and inputSchema presence and
shape, read without executing the file. It does not prove the schema
is honest, the description is free of injected instructions, or the
tool does what it claims.
"""

import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "mcp-schema-check.py"))

GOOD_TOOL = """export const search_docs = {
  name: "search_docs",
  description: "Search the documentation for a phrase.",
  inputSchema: {
    type: "object",
    properties: {
      query: { type: "string", description: "Phrase to search for." },
      limit: { type: "number", description: "Max results." }
    },
    required: ["query"]
  },
  outputSchema: {
    type: "object",
    properties: {
      results: { type: "array", description: "Matching passages." }
    }
  }
};
"""

TYPED_TOOL = """import type { Tool } from "./types";

export const read_file: Tool = {
  name: 'read_file',
  description: 'Read a file from disk.',
  inputSchema: {
    type: 'object',
    properties: {
      path: { type: 'string' }
    }
  }
};
"""


def run_cli(files):
    with tempfile.TemporaryDirectory() as root:
        for name, content in files.items():
            path = os.path.join(root, name)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(content)
        proc = subprocess.run(
            [sys.executable, SCRIPT, root],
            capture_output=True, text=True, timeout=60,
        )
        return proc.returncode, proc.stdout


APOSTROPHE_COMMENT_TOOL = """export const search_docs = {
  name: "search_docs",
  // don't allow empty query
  /* don't { break } on braces either */
  description: "Search the documentation for a phrase.",
  inputSchema: {
    // don't forget the type
    type: "object",
    properties: {
      query: { type: "string", description: "Phrase to search for." }
    }
  }
};
"""

BLOCK_COMMENT_BRACE_TOOL = """export const search_docs = {
  name: "search_docs",
  description: "Search the documentation for a phrase.",
  inputSchema: {
    type: "object",
    /* a } brace in a comment must not close the object early */
    properties: {
      query: { type: "string", description: "Phrase to search for." }
    }
  }
};
"""


class McpSchemaCheckTest(unittest.TestCase):
    def test_good_tool_passes(self):
        code, out = run_cli({"servers/docs/search_docs.ts": GOOD_TOOL})
        self.assertEqual(code, 0, out)
        self.assertIn("1 tool file(s), all checks passed", out)

    def test_typed_export_and_single_quotes_pass(self):
        code, out = run_cli({"servers/fs/read_file.ts": TYPED_TOOL})
        self.assertEqual(code, 0, out)

    def test_missing_name_fails_msc01(self):
        bad = GOOD_TOOL.replace('  name: "search_docs",\n', "")
        code, out = run_cli({"servers/docs/search_docs.ts": bad})
        self.assertEqual(code, 1, out)
        self.assertIn("MSC-01", out)
        self.assertIn("search_docs.ts", out)

    def test_name_mismatch_fails_msc02(self):
        bad = GOOD_TOOL.replace('"search_docs"', '"find_docs"')
        code, out = run_cli({"servers/docs/search_docs.ts": bad})
        self.assertEqual(code, 1, out)
        self.assertIn("MSC-02", out)

    def test_missing_description_fails_msc03(self):
        bad = GOOD_TOOL.replace('  description: "Search the documentation for a phrase.",\n', "")
        code, out = run_cli({"servers/docs/search_docs.ts": bad})
        self.assertEqual(code, 1, out)
        self.assertIn("MSC-03", out)

    def test_empty_description_fails_msc03(self):
        bad = GOOD_TOOL.replace("Search the documentation for a phrase.", "")
        code, out = run_cli({"servers/docs/search_docs.ts": bad})
        self.assertEqual(code, 1, out)
        self.assertIn("MSC-03", out)

    def test_missing_input_schema_fails_msc04(self):
        bad = GOOD_TOOL.replace("  inputSchema: {", "  inputs: {")
        code, out = run_cli({"servers/docs/search_docs.ts": bad})
        self.assertEqual(code, 1, out)
        self.assertIn("MSC-04", out)

    def test_non_object_schema_fails_msc05(self):
        bad = GOOD_TOOL.replace('type: "object",\n    properties:', 'type: "array",\n    properties:')
        code, out = run_cli({"servers/docs/search_docs.ts": bad})
        self.assertEqual(code, 1, out)
        self.assertIn("MSC-05", out)

    def test_missing_properties_fails_msc06(self):
        bad = GOOD_TOOL.replace("""    properties: {
      query: { type: "string", description: "Phrase to search for." },
      limit: { type: "number", description: "Max results." }
    },
""", "")
        code, out = run_cli({"servers/docs/search_docs.ts": bad})
        self.assertEqual(code, 1, out)
        self.assertIn("MSC-06", out)

    def test_no_export_fails_msc01_with_line(self):
        bad = "const search_docs = { name: \"search_docs\" };\n"
        code, out = run_cli({"servers/docs/search_docs.ts": bad})
        self.assertEqual(code, 1, out)
        self.assertIn("MSC-01", out)
        self.assertIn("search_docs.ts:1", out)

    def test_no_servers_dir_fails(self):
        with tempfile.TemporaryDirectory() as root:
            proc = subprocess.run(
                [sys.executable, SCRIPT, root],
                capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
            self.assertIn("servers/", proc.stderr)

    def test_empty_servers_dir_fails(self):
        with tempfile.TemporaryDirectory() as root:
            os.makedirs(os.path.join(root, "servers"))
            proc = subprocess.run(
                [sys.executable, SCRIPT, root],
                capture_output=True, text=True, timeout=60,
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("zero tools", proc.stdout)

    def test_apostrophe_line_comment_passes(self):
        """A // comment holding an apostrophe (don't) must not corrupt
        field extraction: the tool is valid and passes MSC-03/MSC-04."""
        code, out = run_cli({"servers/docs/search_docs.ts": APOSTROPHE_COMMENT_TOOL})
        self.assertEqual(code, 0, out)
        self.assertIn("1 tool file(s), all checks passed", out)

    def test_block_comment_with_apostrophe_and_braces_passes(self):
        code, out = run_cli({"servers/docs/search_docs.ts": APOSTROPHE_COMMENT_TOOL})
        self.assertEqual(code, 0, out)

    def test_block_comment_with_brace_does_not_truncate_object(self):
        """A } inside a /* */ comment must not close the exported
        object early, or the fields after it go missing."""
        code, out = run_cli({"servers/docs/search_docs.ts": BLOCK_COMMENT_BRACE_TOOL})
        self.assertEqual(code, 0, out)
        self.assertIn("1 tool file(s), all checks passed", out)

    def test_apostrophe_comment_does_not_mask_missing_description(self):
        """The comment fix must not hide a real failure: a tool with
        an apostrophe comment and no description still fails MSC-03."""
        bad = APOSTROPHE_COMMENT_TOOL.replace(
            '  description: "Search the documentation for a phrase.",\n', "")
        code, out = run_cli({"servers/docs/search_docs.ts": bad})
        self.assertEqual(code, 1, out)
        self.assertIn("MSC-03", out)

    def test_apostrophe_comment_does_not_mask_missing_input_schema(self):
        """The comment fix must not hide a real failure: a tool with
        an apostrophe comment and no inputSchema still fails MSC-04."""
        bad = APOSTROPHE_COMMENT_TOOL.replace("  inputSchema: {", "  inputs: {")
        code, out = run_cli({"servers/docs/search_docs.ts": bad})
        self.assertEqual(code, 1, out)
        self.assertIn("MSC-04", out)

    def test_multiple_files_all_checked(self):
        code, out = run_cli({
            "servers/docs/search_docs.ts": GOOD_TOOL,
            "servers/docs/broken.ts": "export const broken = {};\n",
        })
        self.assertEqual(code, 1, out)
        self.assertIn("broken.ts", out)
        self.assertIn("2 tool file(s)", out)


if __name__ == "__main__":
    unittest.main()
