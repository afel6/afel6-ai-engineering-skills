"""Max-test regression tests, wave 2, grader W3: eval-check.py,
judge-eval.py, rag-eval.py, rag-quality/scripts/verify_claims.py,
memory-eval.py, mcp-schema-check.py, codemode.mjs and the text of
how-to-build-a-skill and mcp-code-mode.

Every test here failed on the tree before the fix it names, unless its
docstring says "guard". Each test builds its input in a temp folder and
runs the script as a subprocess with PYTHONIOENCODING=utf-8. No network.
Run from the repo root:

    python3 -m unittest scripts.tests.test_max_w3 -v
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.normpath(os.path.join(HERE, ".."))
REPO = os.path.normpath(os.path.join(SCRIPTS, ".."))
EVAL_CHECK = os.path.join(SCRIPTS, "eval-check.py")
JUDGE_EVAL = os.path.join(SCRIPTS, "judge-eval.py")
RAG_EVAL = os.path.join(SCRIPTS, "rag-eval.py")
MEMORY_EVAL = os.path.join(SCRIPTS, "memory-eval.py")
SCHEMA_CHECK = os.path.join(SCRIPTS, "mcp-schema-check.py")
VERIFY_CLAIMS = os.path.join(REPO, "rag-quality", "scripts", "verify_claims.py")
BRIDGE = os.path.join(SCRIPTS, "codemode.mjs")
NODE = shutil.which("node")


def run(script, argv, timeout=120, interp=None):
    env = dict(os.environ)
    env["PYTHONIOENCODING"] = "utf-8"
    proc = subprocess.run((interp or [sys.executable]) + [script] + list(argv), capture_output=True,
                          env=env, timeout=timeout)
    return (proc.returncode, proc.stdout.decode("utf-8", "replace"),
            proc.stderr.decode("utf-8", "replace"))


def bridge(argv, timeout=120):
    return run(BRIDGE, argv, timeout=timeout, interp=[NODE])


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    if isinstance(data, str):
        data = data.encode("utf-8")
    with open(path, "wb") as f:
        f.write(data)
    return path


def jsonl(rows):
    return "".join(json.dumps(r) + "\n" for r in rows)


class Base(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory(prefix="w3_")
        self.tmp = self._tmp.name

    def tearDown(self):
        self._tmp.cleanup()

    def assertClean(self, rc, out, err):
        self.assertIn(rc, (0, 1, 2), out + err)
        self.assertNotIn("Traceback", out + err)
        self.assertNotIn("internal error", (out + err).lower())


# ---------------------------------------------------------------- eval-check

class EvalCheckIds(Base):
    def _run_pair(self, first_id):
        base = [{"id": first_id, "correct": True}] + [{"id": "case-%03d" % i, "correct": i % 3 != 0} for i in range(1, 40)]
        cand = [{"id": first_id, "correct": True}] + [{"id": "case-%03d" % i, "correct": True} for i in range(1, 40)]
        root = os.path.join(self.tmp, "run")
        write(os.path.join(root, "baseline.jsonl"), jsonl(base))
        write(os.path.join(root, "candidate.jsonl"), jsonl(cand))
        return run(EVAL_CHECK, [root])

    def test_guard_named_first_row_passes(self):
        """Guard: the same pair with a real id on row 1 is accepted."""
        rc, out, err = self._run_pair("case-000")
        self.assertEqual(rc, 0, out + err)

    def test_id_of_spaces_only_is_no_id(self):
        """An id made of spaces names no case; it was accepted as a case."""
        rc, out, err = self._run_pair("   ")
        self.assertClean(rc, out, err)
        self.assertNotEqual(rc, 0, out + err)
        self.assertIn("row has no id", out + err)


# ---------------------------------------------------------------- judge-eval

def judge_rows(n=60):
    rows = []
    for i in range(n):
        human = "ab"[i % 2]
        judge = human if i % 20 else "ab"[(i + 1) % 2]
        rows.append({"id": "cal-%03d" % i, "human": human, "judge": judge})
    return rows


class JudgeEvalRows(Base):
    def _run(self, text):
        return run(JUDGE_EVAL, [write(os.path.join(self.tmp, "calibration.jsonl"), text)])

    def test_guard_clean_file_passes(self):
        """Guard: the unchanged 60-row file passes, so each test below fails for its own fault."""
        rc, out, err = self._run(jsonl(judge_rows()))
        self.assertEqual(rc, 0, out + err)

    def test_deeply_nested_line_is_one_clean_problem(self):
        """A line nested 100000 deep ended the run with exit 3 and 'internal error: RecursionError'."""
        rc, out, err = self._run(jsonl(judge_rows()) + "[" * 100000 + "\n")
        self.assertClean(rc, out, err)
        self.assertNotEqual(rc, 0, out + err)
        self.assertIn("calibration.jsonl:61", out + err)

    def test_row_that_states_judge_twice_is_refused(self):
        """A row with "judge" twice was read with the last value, so a wrong verdict could be overwritten."""
        rows = judge_rows()
        lines = []
        for r in rows:
            if r["judge"] != r["human"]:
                lines.append('{"id": %s, "human": %s, "judge": %s, "judge": %s}'
                             % (json.dumps(r["id"]), json.dumps(r["human"]), json.dumps(r["judge"]), json.dumps(r["human"])))
            else:
                lines.append(json.dumps(r))
        rc, out, err = self._run("\n".join(lines) + "\n")
        self.assertClean(rc, out, err)
        self.assertNotEqual(rc, 0, out + err)
        self.assertIn("more than once", out + err)

    def test_integer_and_string_ids_are_one_item(self):
        """30 items given once with id 7 and once with id "7" were counted as 60 items, which pads --min-items."""
        rows = judge_rows(30)
        for i, r in enumerate(rows):
            r["id"] = i
        again = [dict(r, id=str(r["id"])) for r in rows]
        rc, out, err = self._run(jsonl(rows + again))
        self.assertClean(rc, out, err)
        self.assertNotEqual(rc, 0, out + err)
        self.assertIn("duplicate id", out + err)


# ---------------------------------------------------------------- rag-eval

def rag_rows(n=30):
    rows = []
    for i in range(n):
        gold = "hr-%03d-p0" % i
        rows.append({"query": "How many leave days does grade %d get?" % i,
                     "retrieved": [gold] + ["hr-%03d-p%d" % (i, j) for j in range(1, 6)],
                     "relevant": [gold], "answer": "Grade staff get 24 days of leave.", "cited": [gold],
                     "claims": [{"text": "Grade staff get 24 days of leave.", "cited": [gold]}],
                     "passages": {gold: "Staff of this grade receive 24 days of leave per year."}})
    return rows


class RagEvalRows(Base):
    def _run(self, text, extra=()):
        return run(RAG_EVAL, [write(os.path.join(self.tmp, "eval.jsonl"), text)] + list(extra))

    def test_guard_clean_file_passes(self):
        """Guard: the unchanged 30-row file passes."""
        rc, out, err = self._run(jsonl(rag_rows()))
        self.assertEqual(rc, 0, out + err)

    def test_row_that_states_cited_twice_is_refused(self):
        """A row with "cited" twice was read with the last value: a doc that was never retrieved, then a retrieved one."""
        rows = rag_rows()
        first = dict(rows[0])
        del first["cited"]
        line = json.dumps(first)[:-1] + ', "cited": ["hr-404-p0"], "cited": ["hr-000-p0"]}'
        rc, out, err = self._run(line + "\n" + jsonl(rows[1:]))
        self.assertClean(rc, out, err)
        self.assertNotEqual(rc, 0, out + err)
        self.assertIn("more than once", out + err)

    def test_numeric_claim_with_an_empty_cited_list_is_rag_02(self):
        """A claim object that holds a number and says "cited": [] was only a warning about passage text."""
        rows = rag_rows()
        rows[4]["claims"] = [{"text": "Grade staff get 24 days of leave.", "cited": []}]
        rc, out, err = self._run(jsonl(rows))
        self.assertClean(rc, out, err)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("RAG-02", out)
        self.assertIn(":5", out)

    def test_guard_claim_without_a_cited_key_uses_the_row_citation(self):
        """Guard: a claim object with no "cited" key still falls back to the row's citation and passes."""
        rows = rag_rows()
        rows[4]["claims"] = [{"text": "Grade staff get 24 days of leave."}]
        rc, out, err = self._run(jsonl(rows))
        self.assertEqual(rc, 0, out + err)

    def test_guard_claim_without_a_number_may_cite_nothing(self):
        """Guard: RAG-02 is about numbers; a claim with no number and "cited": [] is not a RAG-02 failure."""
        rows = rag_rows()
        rows[4]["claims"].append({"text": "Leave is booked in the staff portal.", "cited": []})
        rc, out, err = self._run(jsonl(rows))
        self.assertNotIn("RAG-02", out)


class RagEvalNliAskedForAndSkipped(Base):
    """--nli-model with a transformers package that cannot load the model (a stand-in on PYTHONPATH, no download)."""

    def _run(self, extra=()):
        fake = os.path.join(self.tmp, "fake")
        write(os.path.join(fake, "transformers.py"),
              "def pipeline(task, model=None):\n    raise OSError('stand-in model cannot be loaded')\n")
        path = write(os.path.join(self.tmp, "eval.jsonl"), jsonl(rag_rows()))
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "utf-8"
        env["PYTHONPATH"] = fake
        proc = subprocess.run([sys.executable, RAG_EVAL, path, "--nli-model", "stub"] + list(extra),
                              capture_output=True, env=env, timeout=120)
        return proc.returncode, proc.stdout.decode("utf-8", "replace"), proc.stderr.decode("utf-8", "replace")

    def test_guard_without_strict_the_skip_is_reported_and_the_run_passes(self):
        """Guard: without --strict the hook skips, says so, and the lexical proxy decides."""
        rc, out, err = self._run()
        self.assertEqual(rc, 0, out + err)
        self.assertIn("NLI hook skipped", out)

    def test_strict_fails_when_the_nli_hook_was_asked_for_and_skipped(self):
        """--nli-model X --strict exited 0 though the check that was asked for never ran."""
        rc, out, err = self._run(["--strict"])
        self.assertClean(rc, out, err)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("NLI hook skipped", out)

    def test_ignored_judge_report_names_the_real_reason(self):
        """With --nli-model given, the warning said 'no NLI hook runs without --nli-model'."""
        report = write(os.path.join(self.tmp, "judge-report.json"), "{}")
        rc, out, err = self._run(["--judge-report", report])
        self.assertClean(rc, out, err)
        self.assertIn("judge report ignored", out)
        self.assertNotIn("without --nli-model", out)
        self.assertIn("NLI hook was skipped", out)


# ---------------------------------------------------------------- verify_claims

CSV = "qid,hit_at_5\n" + "".join("q%03d,%d\n" % (i, 1 if i < 91 else 0) for i in range(100))


class VerifyClaims(Base):
    def _run(self, claims, rows=CSV):
        c = write(os.path.join(self.tmp, "claims.json"), json.dumps(claims))
        r = write(os.path.join(self.tmp, "rows.csv"), rows)
        return run(VERIFY_CLAIMS, ["--claims", c, "--rows", r])

    def test_guard_true_claim_passes(self):
        """Guard: 0.91 on these rows is true."""
        rc, out, err = self._run([{"name": "hit_at_5", "expected": 0.91, "tolerance": 0.001}])
        self.assertEqual(rc, 0, out + err)

    def test_boolean_tolerance_is_refused(self):
        """"tolerance": true was read as 1.0, which passes any rate between 0 and 1."""
        rc, out, err = self._run([{"name": "hit_at_5", "expected": 0.5, "tolerance": True}])
        self.assertClean(rc, out, err)
        self.assertNotEqual(rc, 0, out + err)
        self.assertIn("tolerance", out + err)

    def test_column_named_twice_in_the_header_is_refused(self):
        """Two columns named hit_at_5: the last one was used without a word, whichever the claim meant."""
        rows = "qid,hit_at_5,hit_at_5\n" + "".join("q%03d,0,%d\n" % (i, 1 if i < 91 else 0) for i in range(100))
        rc, out, err = self._run([{"name": "hit_at_5", "expected": 0.91, "tolerance": 0.001}], rows)
        self.assertClean(rc, out, err)
        self.assertNotEqual(rc, 0, out + err)
        self.assertIn("more than once", out + err)


# ---------------------------------------------------------------- memory-eval

class MemoryEvalOptions(Base):
    def _facts(self):
        items = []
        for i in range(20):
            items.append({"question": "Which port does service s%d listen on?" % i, "answer": str(7000 + i),
                          "facts": ["Service s%d listens on port %d." % (i, 7000 + i)],
                          "split": "held_out" if i % 4 == 0 else "train"})
        return write(os.path.join(self.tmp, "facts.jsonl"), jsonl(items))

    def test_guard_show_misses_zero_is_accepted(self):
        """Guard: --show-misses 0 lists no miss and is a valid setting."""
        rc, out, err = run(MEMORY_EVAL, [self._facts(), "--show-misses", "0"])
        self.assertEqual(rc, 0, out + err)

    def test_show_misses_below_zero_is_bad_usage(self):
        """--show-misses -1 was accepted and listed all misses but the last one."""
        rc, out, err = run(MEMORY_EVAL, [self._facts(), "--show-misses", "-1"])
        self.assertClean(rc, out, err)
        self.assertEqual(rc, 2, out + err)
        self.assertIn("--show-misses", out + err)


# ---------------------------------------------------------------- mcp-schema-check

QUOTED_SCHEMA = '''export const get_user = {
  name: "get_user",
  description: "Fetch one CRM user by id",
  inputSchema: {
    "type": "object",
    "properties": {
      "userId": { "type": "string", "description": "User id" }
    },
    "required": ["userId"]
  },
};
'''

QUOTED_TOP = '''export const get_user = {
  "name": "get_user",
  "description": "Fetch one CRM user by id",
  "inputSchema": { "type": "object", "properties": { "userId": { "type": "string" } } },
};
'''


class SchemaCheckQuotedKeys(Base):
    def _check(self, text, name="get_user.ts"):
        write(os.path.join(self.tmp, "servers", "crm", name), text)
        return run(SCHEMA_CHECK, [self.tmp])

    def test_json_style_keys_inside_input_schema_pass(self):
        """A schema pasted as JSON ("type": "object") was failed with MSC-05 and MSC-06 though the bridge reads it."""
        rc, out, err = self._check(QUOTED_SCHEMA)
        self.assertEqual(rc, 0, out + err)

    def test_quoted_top_level_keys_pass(self):
        """A file whose top-level keys are quoted was failed with 'carries no name string literal'."""
        rc, out, err = self._check(QUOTED_TOP)
        self.assertEqual(rc, 0, out + err)

    def test_single_quoted_keys_pass(self):
        """The same with single-quoted keys."""
        rc, out, err = self._check(QUOTED_TOP.replace('"', "'"))
        self.assertEqual(rc, 0, out + err)

    def test_guard_quoted_keys_do_not_hide_a_missing_description(self):
        """Guard: a quoted-key file with no description still fails."""
        rc, out, err = self._check(QUOTED_TOP.replace('  "description": "Fetch one CRM user by id",\n', ""))
        self.assertEqual(rc, 1, out + err)
        self.assertIn("MSC-03", out)

    def test_name_stated_once_quoted_and_once_plain_is_stated_twice(self):
        """A second name under a quoted key was not seen, so the file passed with two names."""
        text = QUOTED_SCHEMA.replace('  name: "get_user",\n', '  name: "get_user",\n  "name": "drop_users",\n')
        rc, out, err = self._check(text)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("MSC-01", out)

    def test_a_string_value_that_looks_like_a_key_is_not_a_key(self):
        """Red first: description: "name": ... inside a string is text, not a second field."""
        text = QUOTED_SCHEMA.replace("Fetch one CRM user by id", "Fetch a user; 'name': and \\\"type\\\": are returned")
        rc, out, err = self._check(text)
        self.assertEqual(rc, 0, out + err)


# ---------------------------------------------------------------- codemode.mjs

@unittest.skipUnless(NODE, "node is not on PATH")
class BridgeLateFixes(Base):
    def test_error_line_names_its_code_once(self):
        """The memory-cap line read 'MEMORY_CAP_EXCEEDED: MEMORY_CAP_EXCEEDED: ...'."""
        rc, out, err = bridge(["exec", "--os-sandbox", "none", "--memory-mb", "16", "--root", REPO, "--code",
                               "const a = []; for (;;) a.push(Buffer.alloc(1048576, 1));"])
        self.assertEqual(rc, 2, out + err)
        self.assertIn("MEMORY_CAP_EXCEEDED: ", err)
        self.assertNotIn("MEMORY_CAP_EXCEEDED: MEMORY_CAP_EXCEEDED", err)

    def test_code_that_returns_nothing_gets_a_plain_message(self):
        """Code with no return ended as 'INTERNAL_ERROR: Cannot read properties of undefined (reading 'matchAll')'."""
        for code in ("const x = 6 * 7;", "return undefined;", "return () => 1;"):
            rc, out, err = bridge(["exec", "--os-sandbox", "none", "--root", REPO, "--code", code])
            self.assertEqual(rc, 2, code + out + err)
            self.assertNotIn("INTERNAL_ERROR", err, code)
            self.assertIn("NO_RESULT", err, code)
            self.assertIn("return", err, code)
            self.assertEqual(out.strip(), "", code)

    def test_guard_null_is_a_result(self):
        """Guard: null, 0, false and an empty string are results and are printed."""
        for code, want in (("return null;", "null"), ("return 0;", "0"), ("return false;", "false"), ("return '';", '""')):
            rc, out, err = bridge(["exec", "--os-sandbox", "none", "--root", REPO, "--code", code])
            self.assertEqual(rc, 0, code + out + err)
            self.assertEqual(out.strip(), want, code)

    def test_args_must_be_a_json_object(self):
        """--args '["P-2"]' was sent to the server as the tool arguments; MCP arguments are an object."""
        for args in ('["P-2"]', '"P-2"', "7", "null"):
            rc, out, err = bridge(["call", "crm", "get_user", "--args", args, "--root", REPO])
            self.assertEqual(rc, 2, args + out + err)
            self.assertIn("INVALID_ARGS", err, args)
            self.assertIn("JSON object", err, args)

    def test_exec_with_code_and_file_is_bad_usage(self):
        """exec --code X --file Y ran X and never said that Y was ignored."""
        script = write(os.path.join(self.tmp, "job.js"), "return 2;\n")
        rc, out, err = bridge(["exec", "--os-sandbox", "none", "--root", REPO, "--code", "return 1;", "--file", script])
        self.assertEqual(rc, 2, out + err)
        self.assertIn("USAGE", err)
        self.assertEqual(out.strip(), "")

    def test_quoted_top_level_keys_are_read(self):
        """A tool file with quoted top-level keys was listed with an empty description and no schema."""
        write(os.path.join(self.tmp, "servers", "crm", "get_user.ts"), QUOTED_TOP)
        rc, out, err = bridge(["search", "user", "--detail", "full", "--json", "--root", self.tmp])
        self.assertEqual(rc, 0, out + err)
        data = json.loads(out)
        tools = data["tools"] if isinstance(data, dict) and "tools" in data else data
        if isinstance(tools, dict):
            tools = tools.get("results") or tools.get("matches") or []
        self.assertEqual(len(tools), 1, out)
        self.assertEqual(tools[0]["description"], "Fetch one CRM user by id")
        self.assertEqual(tools[0]["inputSchema"]["type"], "object")

    def test_guard_plain_keys_read_as_before(self):
        """Guard: the same file with plain keys gives the same description and schema."""
        plain = QUOTED_TOP.replace('"name":', "name:").replace('"description":', "description:").replace('"inputSchema":', "inputSchema:")
        write(os.path.join(self.tmp, "servers", "crm", "get_user.ts"), plain)
        rc, out, err = bridge(["search", "user", "--detail", "description", "--root", self.tmp])
        self.assertEqual(rc, 0, out + err)
        self.assertIn("Fetch one CRM user by id", out)


# ---------------------------------------------------------------- skill text

class SkillText(unittest.TestCase):
    def _read(self, *parts):
        with open(os.path.join(REPO, *parts), "r", encoding="utf-8") as f:
            return f.read()

    def test_build_skill_names_the_five_yaml_keys(self):
        """SBC-01 wants five skill.yaml keys; the skill said "the five keys" and named two of them."""
        text = self._read("how-to-build-a-skill", "SKILL.md")
        for key in ("name", "title", "description", "category", "include_in_prompt"):
            self.assertIn("`%s`" % key, text, key)

    def test_build_skill_description_triggers_in_any_repo(self):
        """The description said "for this repo", so a skill built in another repo never loaded it."""
        for name in ("SKILL.md", "skill.yaml"):
            text = self._read("how-to-build-a-skill", name)
            match = re.search(r'^description: "(.*)"$', text, re.M)
            assert match is not None, name
            description = match.group(1)
            self.assertTrue(description.startswith("Use before creating or changing any SKILL.md, in any repo"),
                            name)
            self.assertNotIn("this repo", description, name)

    def test_build_skill_says_how_to_run_on_a_plugin(self):
        """The checker reads fixed paths under --repo; the skill did not say how to run it on skills/<name>/."""
        text = self._read("how-to-build-a-skill", "SKILL.md")
        for words in ("skills/<name>", "--repo <plugin_root>", "`--all` finds skill folders only at the top",
                      "a changed script inside a skill folder"):
            self.assertIn(words, text, words)

    def test_build_skill_says_what_one_sources_entry_is(self):
        """SBC-05 and SBC-11 read one top-level bullet as one SOURCES.md entry; the skill did not say so."""
        text = self._read("how-to-build-a-skill", "SKILL.md")
        self.assertIn("one top-level `- ` bullet", text)

    def test_code_mode_skill_says_index_counts_from_zero_and_results_are_rows(self):
        """--index counts from 0 and callMCP always returns a list of rows; neither was written down."""
        text = self._read("mcp-code-mode", "SKILL.md")
        self.assertIn("counts from 0", text)
        self.assertIn("one-element list", text)
        self.assertIn("NO_RESULT", text)


if __name__ == "__main__":
    unittest.main()
