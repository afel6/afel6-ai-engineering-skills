"""Regression tests for scripts/js_statements.py.

The normalizer joins TypeScript/JavaScript statements across lines so
the structural checks can read a call, a query, or a secret that no
single line holds whole. Run from the repo root:

    python3 -m unittest discover -s scripts/tests -v

The suite proves what the joiner joins, what it keeps apart, and what
it honestly cannot tell — a joiner that cannot show its own limits
cannot be trusted underneath a CI gate.
"""

import os
import re
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from js_statements import (  # noqa: E402
    function_frames,
    guarded_lines,
    normalize_js_statements,
    strip_js_strings,
)

OPT_IN_RE = re.compile(
    "USE_HOSTED|HOSTED_FALLBACK|ENABLE_HOSTED|ALLOW_HOSTED|"
    "FALLBACK_ENABLED|USE_REMOTE|ALLOW_REMOTE|ENABLE_CLOUD|"
    "USE_CLOUD|HOSTED_MODEL|ALLOW_HOSTED_FALLBACK",
    re.IGNORECASE,
)


def statements_of(text):
    return [(s.start_line, s.text) for s in normalize_js_statements(text)]


class TestNormalize(unittest.TestCase):
    def test_single_line_statements_stay_separate(self):
        stmts = statements_of("const a = 1;\nconst b = 2;\n")
        self.assertEqual([s[0] for s in stmts], [1, 2])

    def test_parenthesised_call_joins_and_keeps_start_line(self):
        stmts = statements_of(
            "const r = await fetch(\n"
            "  'https://api.example.com/data',\n"
            "  { method: 'POST' }\n"
            ");\n"
            "console.log(r);\n"
        )
        self.assertEqual(len(stmts), 2)
        self.assertEqual(stmts[0][0], 1)
        self.assertIn("api.example.com", stmts[0][1])
        self.assertEqual(stmts[1][0], 5)

    def test_plus_continuation_joins_both_ways(self):
        # The + ends the first line.
        stmts = statements_of(
            'const q = "SELECT * FROM users WHERE id = " +\n'
            "  userId;\n"
        )
        self.assertEqual(len(stmts), 1)
        self.assertEqual(stmts[0][0], 1)
        # The + starts the second line.
        stmts = statements_of(
            'const q = "SELECT * FROM users WHERE id = "\n'
            "  + userId;\n"
        )
        self.assertEqual(len(stmts), 1)
        self.assertEqual(stmts[0][0], 1)

    def test_template_literal_sql_joins(self):
        stmts = statements_of(
            "const q = `SELECT * FROM users\n"
            "  WHERE id = ${userId}`;\n"
            "console.log(q);\n"
        )
        self.assertEqual(len(stmts), 2)
        self.assertEqual(stmts[0][0], 1)
        self.assertIn("${userId}", stmts[0][1])

    def test_template_expression_braces_do_not_break_depth(self):
        # Braces inside ${...} are code; the template closes after them.
        stmts = statements_of(
            "const s = `total: ${ {a: 1}.a }`;\n"
            "const t = 2;\n"
        )
        self.assertEqual([s[0] for s in stmts], [1, 2])

    def test_string_containing_brackets_does_not_open_depth(self):
        stmts = statements_of(
            'const s = "a (b [c {d";\n'
            "const t = 2;\n"
        )
        self.assertEqual([s[0] for s in stmts], [1, 2])

    def test_comment_containing_brackets_does_not_open_depth(self):
        stmts = statements_of(
            "const a = 1; // a (b [c {d\n"
            "const b = 2; /* ( [ { */\n"
            "const c = 3;\n"
        )
        self.assertEqual([s[0] for s in stmts], [1, 2, 3])

    def test_block_comment_spanning_lines_joins(self):
        stmts = statements_of(
            "/* a comment\n"
            "   that spans lines */\n"
            "const a = 1;\n"
        )
        self.assertEqual([s[0] for s in stmts], [3])

    def test_regex_with_brackets_does_not_open_depth(self):
        stmts = statements_of(
            "const re = /\\b(SELECT|INSERT)\\b/gi;\n"
            "const t = 2;\n"
        )
        self.assertEqual([s[0] for s in stmts], [1, 2])

    def test_division_slash_is_not_a_regex(self):
        # A slash after an operand is division, so the code after it
        # still counts as code.
        stmts = statements_of(
            "const x = total / count;\n"
            "const t = 2;\n"
        )
        self.assertEqual([s[0] for s in stmts], [1, 2])

    def test_method_chain_joins_on_leading_dot(self):
        stmts = statements_of(
            "fetch(url)\n"
            "  .then(r => r.json())\n"
            "  .then(console.log);\n"
            "const t = 2;\n"
        )
        self.assertEqual(len(stmts), 2)
        self.assertEqual(stmts[0][0], 1)

    def test_statement_ending_with_string_does_not_join(self):
        # A line ending with a string literal is complete, even
        # though the code before the string ends with =.
        stmts = statements_of(
            'const q = "SELECT * FROM users";\n'
            "const x = 1;\n"
        )
        self.assertEqual([s[0] for s in stmts], [1, 2])

    def test_semicolon_free_statements_stay_separate(self):
        stmts = statements_of(
            "const a = 1\n"
            "const b = 2\n"
        )
        self.assertEqual([s[0] for s in stmts], [1, 2])

    def test_object_literal_joins(self):
        stmts = statements_of(
            "const cfg = {\n"
            "  host: 'localhost',\n"
            "  port: 11434,\n"
            "};\n"
            "const t = 2;\n"
        )
        self.assertEqual([s[0] for s in stmts], [1, 5])

    def test_depth_is_reported(self):
        stmts = normalize_js_statements(
            "if (x) {\n"
            "  foo();\n"
            "}\n"
        )
        self.assertEqual(stmts[0].start_depth, 0)
        self.assertEqual(stmts[0].end_depth, 1)
        self.assertEqual(stmts[1].start_depth, 1)
        self.assertEqual(stmts[2].start_depth, 1)
        self.assertEqual(stmts[2].end_depth, 0)

    def test_ignore_comment_stays_with_the_statement(self):
        stmts = normalize_js_statements(
            "// audit-vibecode: ignore VIB-03\n"
            'const q = "SELECT * FROM users WHERE id = " +\n'
            "  userId;\n"
        )
        self.assertEqual(len(stmts), 1)
        self.assertEqual(stmts[0].first_line, 1)
        self.assertEqual(stmts[0].start_line, 2)


class TestStrip(unittest.TestCase):
    def test_strings_and_comments_are_blanked_but_positions_hold(self):
        text = "const s = \"fetch(inside)\"; // fetch(comment)\n"
        stripped = strip_js_strings(text)
        self.assertEqual(len(stripped), len(text))
        self.assertNotIn("inside", stripped)
        self.assertNotIn("comment", stripped)
        self.assertIn("const s =", stripped)

    def test_template_text_blanked_but_expression_kept(self):
        text = "const s = `total: ${count} items`;\n"
        stripped = strip_js_strings(text)
        self.assertIn("${count}", stripped)
        self.assertNotIn("total", stripped)
        self.assertNotIn("items", stripped)


class TestGuardedLines(unittest.TestCase):
    def test_call_inside_guarded_if_is_guarded(self):
        stmts = normalize_js_statements(
            "if (process.env.USE_HOSTED_FALLBACK) {\n"
            "  const r = await fetch('https://api.openai.com/v1/chat');\n"
            "}\n"
        )
        guarded = guarded_lines(stmts, OPT_IN_RE)
        self.assertIn(2, guarded)

    def test_call_in_else_branch_is_not_guarded(self):
        stmts = normalize_js_statements(
            "if (process.env.USE_HOSTED_FALLBACK) {\n"
            "  const a = 1;\n"
            "} else {\n"
            "  const r = await fetch('https://api.openai.com/v1/chat');\n"
            "}\n"
        )
        guarded = guarded_lines(stmts, OPT_IN_RE)
        self.assertNotIn(4, guarded)

    def test_flag_in_a_comment_does_not_guard(self):
        stmts = normalize_js_statements(
            "// set USE_HOSTED_FALLBACK to enable the hosted fallback\n"
            "const r = await fetch('https://api.openai.com/v1/chat');\n"
        )
        guarded = guarded_lines(stmts, OPT_IN_RE)
        self.assertNotIn(2, guarded)

    def test_braceless_guarded_if_guards_the_next_statement(self):
        stmts = normalize_js_statements(
            "if (USE_HOSTED_FALLBACK)\n"
            "  const r = await fetch('https://api.openai.com/v1/chat');\n"
        )
        guarded = guarded_lines(stmts, OPT_IN_RE)
        self.assertIn(2, guarded)

    def test_same_line_guarded_if_guards_its_call(self):
        stmts = normalize_js_statements(
            "if (USE_HOSTED_FALLBACK) fetch('https://api.openai.com/v1/chat');\n"
        )
        guarded = guarded_lines(stmts, OPT_IN_RE)
        self.assertIn(1, guarded)

    def test_multiline_fetch_inside_guarded_if_is_guarded(self):
        stmts = normalize_js_statements(
            "if (process.env.USE_HOSTED_FALLBACK) {\n"
            "  const r = await fetch(\n"
            "    'https://api.openai.com/v1/chat',\n"
            "    { method: 'POST' }\n"
            "  );\n"
            "}\n"
        )
        guarded = guarded_lines(stmts, OPT_IN_RE)
        self.assertIn(2, guarded)


class TestFunctionFrames(unittest.TestCase):
    def test_function_declaration_frame(self):
        stmts = normalize_js_statements(
            "function helper() {\n"
            "  return 1;\n"
            "}\n"
            "const x = 2;\n"
        )
        frames = function_frames(stmts)
        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0].name, "helper")
        self.assertEqual((frames[0].start_line, frames[0].end_line), (1, 3))

    def test_arrow_function_frame(self):
        stmts = normalize_js_statements(
            "const helper = async () => {\n"
            "  return 1;\n"
            "};\n"
            "const x = 2;\n"
        )
        frames = function_frames(stmts)
        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0].name, "helper")
        self.assertEqual((frames[0].start_line, frames[0].end_line), (1, 3))

    def test_expression_body_arrow_covers_its_statement(self):
        stmts = normalize_js_statements(
            "const helper = () => fetch('https://api.example.com');\n"
            "const x = 2;\n"
        )
        frames = function_frames(stmts)
        self.assertEqual(len(frames), 1)
        self.assertEqual(frames[0].name, "helper")
        self.assertEqual((frames[0].start_line, frames[0].end_line), (1, 1))

    def test_if_is_not_a_function(self):
        stmts = normalize_js_statements(
            "if (x) {\n"
            "  foo();\n"
            "}\n"
        )
        self.assertEqual(function_frames(stmts), [])


if __name__ == "__main__":
    unittest.main()
