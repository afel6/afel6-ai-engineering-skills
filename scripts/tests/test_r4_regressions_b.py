"""Round-4 regression tests, group B: audit-vibecode.py, airgap-check.py,
js_statements.py, memory-eval.py and terse-chat-check.py.

Each test names the round-4 defect it guards. Run with
    python -m unittest scripts/tests/test_r4_regressions_b.py -v
R4_SCRIPTS_DIR points the tests at another scripts directory.
"""
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = os.environ.get("R4_SCRIPTS_DIR") or os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
REPO_ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
DEMO_ARTIFACT = os.path.join(REPO_ROOT, "terse-agent-chat", "references", "end-mode-demo.md")


def run(script, *args, env=None, cwd=None):
    full_env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    full_env.update(env or {})
    proc = subprocess.run([sys.executable, os.path.join(SCRIPTS, script), *args],
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=full_env, cwd=cwd, timeout=120)
    return proc.returncode, proc.stdout, proc.stderr


def scan(script, files):
    """Write files (str or bytes) into a temp dir and run script --json on
    it. Return (rc, findings, stderr); findings is None when stdout holds
    no JSON."""
    with tempfile.TemporaryDirectory() as d:
        for rel, content in files.items():
            path = os.path.join(d, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "wb") as f:
                f.write(content if isinstance(content, bytes) else content.encode("utf-8"))
        rc, out, err = run(script, d, "--json")
        try:
            findings = json.loads(out)["findings"]
        except (ValueError, KeyError):
            findings = None
        return rc, findings, err


def load_module(filename, name):
    spec = importlib.util.spec_from_file_location(name, os.path.join(SCRIPTS, filename))
    module = importlib.util.module_from_spec(spec)
    sys.path.insert(0, SCRIPTS)
    try:
        spec.loader.exec_module(module)
    finally:
        sys.path.remove(SCRIPTS)
    return module


# ---------------------------------------------------------------- item 1

class VibecodeSqlShape(unittest.TestCase):
    """VIB-03: round 3 narrowed the SQL shape test and lost real SQL."""

    def vib03(self, src, name="a.js"):
        rc, findings, err = scan("audit-vibecode.py", {name: src})
        self.assertIsNotNone(findings, err)
        return rc, [f for f in findings if f["id"] == "VIB-03" and f["severity"] == "FAIL"]

    def test_upper_verb_with_lower_from_is_caught(self):
        # hA/vib/cases/N02: reported at 2ed1d3c and on main, lost in round 3.
        rc, hits = self.vib03('db.query("SELECT * from users where id = " + req.query.id);\n')
        self.assertEqual(rc, 1)
        self.assertEqual([f["line"] for f in hits], [1])

    def test_lower_verb_with_upper_from_is_caught(self):
        rc, hits = self.vib03('db.query("select * FROM users WHERE id = " + req.query.id);\n')
        self.assertEqual(rc, 1)
        self.assertEqual(len(hits), 1)

    def test_sql_after_leading_block_comment_is_caught(self):
        # hA/vib/cases/N11: a /* tag */ before the statement hid it.
        rc, hits = self.vib03('db.query("/* q1 */ SELECT * FROM users WHERE id = " + id);\n')
        self.assertEqual(rc, 1)
        self.assertEqual([f["line"] for f in hits], [1])

    def test_sql_after_leading_line_comment_in_template_is_caught(self):
        src = 'const r = await db.query(`-- users by id\n  SELECT * FROM users WHERE id = ${id}`);\n'
        rc, hits = self.vib03(src, "a.ts")
        self.assertEqual(rc, 1)
        self.assertEqual(len(hits), 1)

    def test_capitalised_ui_copy_is_still_not_sql(self):
        # The round-3 false positives must stay fixed (R3d, H03).
        src = ('export const a = "Select a plan from the list, " + userName;\n'
               'export const b = `Delete from cart failed: ${name}`;\n'
               'export const c = "Update your profile and set a photo, " + userName;\n'
               'export const d = `Insert into the form: ${field}`;\n'
               'logger.info("Select query from cache took " + ms + "ms");\n'
               'export const e = "/* note */ Select a plan from the list, " + userName;\n')
        rc, hits = self.vib03(src, "app/pricing/page.tsx")
        self.assertEqual(hits, [])
        self.assertEqual(rc, 0)


class UnusualLineBreaks(unittest.TestCase):
    """A form feed or U+2028 is a line break to str.splitlines() but not to
    the statement scanner, an editor or grep. The mismatch ended the whole
    audit with IndexError (exit 3) and hid findings in Python files."""

    BREAKS = {"form feed": "\x0c", "vertical tab": "\x0b", "U+2028": " ",
              "U+2029": " ", "NEL": "\x85", "file separator": "\x1c"}

    def test_statement_lines_match_newline_count(self):
        js = load_module("js_statements.py", "js_statements_r4b")
        for label, ch in self.BREAKS.items():
            with self.subTest(label):
                text = "function a() { return 1; }\n" + ch + "\nconst s = \"x" + ch + "y\";\nb();\n"
                stmts = js.normalize_js_statements(text)
                self.assertEqual([s.start_line for s in stmts], [1, 3, 4])
                self.assertEqual(stmts[-1].text, "b();")

    def test_crlf_text_keeps_clean_lines(self):
        js = load_module("js_statements.py", "js_statements_r4b")
        stmts = js.normalize_js_statements("a();\r\nb();\r\n")
        self.assertEqual([(s.start_line, s.text) for s in stmts], [(1, "a();"), (2, "b();")])

    def test_audit_vibecode_scans_file_with_form_feed(self):
        # hA/vib/cases/X_ff
        rc, findings, err = scan(
            "audit-vibecode.py",
            {"a.js": "function a() { return 1; }\n\x0c\nfunction b() { return 2; }\n"})
        self.assertNotIn("internal error", err)
        self.assertEqual(rc, 0, err)
        self.assertEqual(findings, [])

    def test_audit_vibecode_line_numbers_after_unusual_breaks(self):
        for label, ch in self.BREAKS.items():
            with self.subTest(label):
                src = ("const a = 1;\n" + ch + "\nconst s = \"line" + ch + "sep\";\n"  # audit-vibecode: ignore VIB-03 (fixture text, not app code)
                       "db.query(\"SELECT * FROM users WHERE id = \" + id);\n")
                rc, findings, err = scan("audit-vibecode.py", {"a.js": src})
                self.assertNotIn("internal error", err)
                self.assertEqual(rc, 1, err)
                self.assertEqual([(f["id"], f["line"]) for f in findings], [("VIB-03", 4)])

    def test_audit_vibecode_python_line_numbers_after_form_feed(self):
        src = "import os\n\x0c\ndef f(cur, uid):\n    cur.execute(f\"SELECT * FROM t WHERE id = {uid}\")\n"
        rc, findings, err = scan("audit-vibecode.py", {"a.py": src})
        self.assertEqual(rc, 1, err)
        self.assertEqual([(f["id"], f["line"]) for f in findings], [("VIB-03", 4)])

    def test_airgap_check_scans_file_with_form_feed(self):
        rc, findings, err = scan(
            "airgap-check.py",
            {"a.js": "function a() { return 1; }\n\x0c\nfunction b() { return 2; }\n"})
        self.assertNotIn("internal error", err)
        self.assertEqual(rc, 0, err)
        self.assertEqual(findings, [])

    def test_airgap_check_line_numbers_after_unusual_breaks(self):
        for label, ch in self.BREAKS.items():
            with self.subTest(label):
                src = ("const a = 1;\n" + ch + "\nconst s = \"line" + ch + "sep\";\n"
                       "fetch(\"https://api.example.com/v1\");\n")
                rc, findings, err = scan("airgap-check.py", {"a.js": src})
                self.assertNotIn("internal error", err)
                self.assertIsNotNone(findings, err)
                self.assertEqual([(f["id"], f["line"]) for f in findings], [("AIR-02", 4)])

    def test_airgap_check_python_call_after_form_feed_is_found(self):
        # The form feed shifted the string-blanking offsets and the call
        # on line 3 was silently lost.
        src = "import requests\n\x0c\nrequests.get(\"https://api.example.com/v1\")\n"
        rc, findings, err = scan("airgap-check.py", {"b.py": src})
        self.assertIsNotNone(findings, err)
        self.assertEqual([(f["id"], f["line"]) for f in findings], [("AIR-02", 3)])


# ---------------------------------------------------------------- item 2

def _mem_base():
    return [{"question": f"What is the porosity of well W-{i}?", "answer": f"{10 + i}%",
             "facts": [f"Well W-{i} porosity is {10 + i}% by core analysis.",
                       f"Well W-{i} depth is {2000 + i} m."]} for i in range(1, 6)]


def run_memory_eval(rows, *args):
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "facts.jsonl")
        with open(path, "wb") as f:
            f.write(("\n".join(json.dumps(r, ensure_ascii=False) for r in rows) + "\n").encode("utf-8"))
        return run("memory-eval.py", path, *args)


class MemoryEvalCarrierRule(unittest.TestCase):
    """Round 3 added the answer-placement check on top of a negation rule
    that read a negation word anywhere in the clause as negating the
    answer: honest facts were refused and a carrier fact could hide."""

    @classmethod
    def setUpClass(cls):
        cls.mem = load_module("memory-eval.py", "memory_eval_r4b")

    def test_fact_with_no_after_the_answer_is_accepted(self):
        # hB/mem/a03_fact_with_no.jsonl
        rows = _mem_base() + [{"question": "Which drug has no known interaction with warfarin?",
                               "answer": "Cardionex",
                               "facts": ["Cardionex has no known interaction with warfarin."]}]
        rc, out, err = run_memory_eval(rows)
        self.assertEqual(rc, 0, err)

    def test_arabic_fact_with_negation_after_the_answer_is_accepted(self):
        # hB/mem/a04_fact_with_not_arabic.jsonl
        rows = _mem_base() + [{"question": "ما الدواء الذي لا يتفاعل مع الوارفارين؟",
                               "answer": "كارديونكس",
                               "facts": ["كارديونكس لا يتفاعل مع الوارفارين."]}]
        rc, out, err = run_memory_eval(rows)
        self.assertEqual(rc, 0, err)

    def test_multi_document_carrier_holding_not_is_rejected(self):
        # hB/mem/r04_multi_one_fact_negated_wording.jsonl
        rows = _mem_base() + [{
            "question": "Where?", "answer": "Rovaniemi",
            "documents": [
                {"doc": "labs", "facts": ["Lab Q, not far from the coast, is in the town of "
                                          "Rovaniemi and not elsewhere."]},
                {"doc": "wells", "facts": ["Well W-7 went to Lab Q."]}]}]
        rc, out, err = run_memory_eval(rows)
        self.assertEqual(rc, 1, out + err)
        self.assertIn(":6: multi-document question, but one fact alone carries the answer", err)

    def test_single_document_answer_only_negated_is_still_rejected(self):
        # hB/mem/r08_single_only_negated.jsonl, and its Arabic twin.
        for answer, fact in (("10 mg", "The dose is not 10 mg."),
                             ("طرابلس", "العاصمة ليست طرابلس.")):
            with self.subTest(fact):
                rows = _mem_base() + [{"question": "q?", "answer": answer, "facts": [fact]}]
                rc, out, err = run_memory_eval(rows)
                self.assertEqual(rc, 1, out + err)
                self.assertIn(":6: single-document question, but no fact carries the answer", err)

    def test_accepted_question_is_scored_right_when_its_fact_is_retrieved(self):
        # The placement check and the scorer are one rule: a question the
        # loader accepts must be answerable by retrieving its own fact.
        rows = _mem_base()[:4] + [{"question": "Which drug has no known interaction with warfarin?",
                                   "answer": "Cardionex",
                                   "facts": ["Cardionex has no known interaction with warfarin."]}]
        rc, out, err = run_memory_eval(rows)
        self.assertEqual(rc, 0, err)
        self.assertIn("baseline single-document: answer accuracy 1.000 (1/1)", out)

    def test_negation_that_does_not_govern_the_answer_is_no_negation(self):
        for output, answer in (
            ("Cardionex has no known interaction with warfarin.", "Cardionex"),
            ("كارديونكس لا يتفاعل مع الوارفارين.", "كارديونكس"),
            ("Lab Q is in the town of Rovaniemi and not elsewhere.", "Rovaniemi"),
            ("The dose is 10 mg and not 20 mg.", "10 mg"),
            ("Dose: 10 mg (not 20 mg)", "10 mg"),
            ("There is no doubt the dose is 10 mg.", "10 mg"),
            ("Patients who do not tolerate aspirin take Cardionex.", "Cardionex"),
            ("The capital is not Benghazi but Tripoli.", "Tripoli"),
            ("الجرعة ليست 20 بل 10.", "10"),
        ):
            with self.subTest(output):
                self.assertTrue(self.mem.answer_matches(output, answer))

    def test_negation_close_before_the_answer_still_negates(self):
        for output, answer in (
            ("The dose is not 10 mg.", "10 mg"),
            ("The dose isn't 10 mg.", "10 mg"),
            ("The dose isn\u2019t 10 mg.", "10 mg"),
            ("The dose was never 10 mg.", "10 mg"),
            ("The dose is not exactly 10 mg.", "10 mg"),
            ("Dr. Amara did not prescribe Cardionex", "Cardionex"),
            ("It was neither Amoxil nor Cardionex.", "Cardionex"),
            ("The capital is Tripoli but not Benghazi.", "Benghazi"),
            ("العاصمة ليست طرابلس.", "طرابلس"),
            ("الجرعة ليست ١٠ ملغ.", "10"),
            ("not 10,000 mg", "10,000 mg"),
        ):
            with self.subTest(output):
                self.assertFalse(self.mem.answer_matches(output, answer))

    def test_docstring_states_the_limits_of_the_negation_rule(self):
        doc = self.mem.__doc__
        self.assertIn("Limits of the negation rule", doc)


# ---------------------------------------------------------------- item 3

TERSE = "terse-chat-check.py"
TERSE_ARTIFACT = (
    "# Handoff\n\n```mermaid\nflowchart LR\nA[grade] --> B[report]\n```\n\n"
    "## Plain-Language Walkthrough\nThe suite was run and the counts were recorded.\n\n"
    "## Specialist Detail\n- Architecture: one Python checker per skill.\n"
    "- Models and tools: Python 3.13.18, no ML model.\n- Data: 33 skills.\n"
    "- Exact verified numbers: 1,285 tests, recall 0.874, 59% of rows.\n\n"
    "Compiled from T1, T2 and T3.\n")


def terse_record():
    return {
        "mode": "working",
        "working_turns": [
            {"id": "T1", "text": "- decision: grade branch r3b-merged at 1eb452d\n"
                                 "- path: scripts/tests/test_terse_chat_check.py\n"
                                 "- number: 1,285 tests OK"},
            {"id": "T2", "text": "- number: recall 0.874 on the test split\n"
                                 "- blocker: srt sandbox lists the home folder on Windows\n"
                                 "- next: re-probe"},
            {"id": "T3", "text": "- number: 59% of rows changed\n"
                                 "- decision: keep the per-issue cap at 3"},
        ],
        "required_items": {
            "decisions": ["grade branch r3b-merged at 1eb452d", "keep the per-issue cap at 3"],
            "blockers": ["srt sandbox lists the home folder on Windows"],
            "numbers": ["1,285", "0.874", "59%"]},
        "verified_numbers": [
            {"exact": "0.874", "forbidden_rounded": ["0.87", "0.9"]},
            {"exact": "1,285", "forbidden_rounded": ["1.3k", "1,300"]},
            {"exact": "59%", "forbidden_rounded": ["60%"]}],
    }


def run_terse(payload, *args, folder_name=None, env=None, flags=()):
    """Write payload (dict, str or bytes) as record.json and run the
    checker on it. Returns (rc, stdout, stderr) decoded as UTF-8."""
    with tempfile.TemporaryDirectory() as d:
        folder = os.path.join(d, folder_name) if folder_name else d
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "record.json")
        if isinstance(payload, dict):
            payload = json.dumps(payload, ensure_ascii=False)
        if isinstance(payload, str):
            payload = payload.encode("utf-8")
        with open(path, "wb") as f:
            f.write(payload)
        full_env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        full_env.update(env or {})
        proc = subprocess.run(
            [sys.executable, *flags, os.path.join(SCRIPTS, TERSE), path, *args],
            capture_output=True, env=full_env, timeout=120)
        return (proc.returncode, proc.stdout.decode("utf-8", "replace"),
                proc.stderr.decode("utf-8", "replace"))


def with_turn(index, text, record=None):
    record = record or terse_record()
    record["working_turns"][index]["text"] = text
    return record


class TerseFailsClosed(unittest.TestCase):
    """SKILL.md: 'Fails closed with one clean line on stderr and exit 2.'"""

    def assert_one_clean_line(self, rc, out, err):
        self.assertNotIn("Traceback", err)
        self.assertEqual(rc, 2, err)
        self.assertEqual(len([ln for ln in err.splitlines() if ln.strip()]), 1, err)
        self.assertTrue(err.startswith("error: "), err)
        self.assertEqual(out, "")

    def test_utf16_record(self):
        # hC/tac/X03_utf16.json: a PowerShell 5.1 redirect writes UTF-16.
        self.assert_one_clean_line(*run_terse(json.dumps(terse_record()).encode("utf-16")))

    def test_cp1252_record(self):
        # hC/tac/X04_cp1252_bytes.json
        raw = json.dumps(with_turn(0, "- decision: café cap\n- number: 1,285"),
                         ensure_ascii=False).encode("cp1252")
        self.assert_one_clean_line(*run_terse(raw))

    def test_deeply_nested_json(self):
        # hC/tac/X06_deep_nesting.json: RecursionError in the JSON decoder.
        self.assert_one_clean_line(*run_terse("[" * 100000 + "]" * 100000))

    def test_measure_with_utf16_file(self):
        with tempfile.TemporaryDirectory() as d:
            before, after = os.path.join(d, "before.txt"), os.path.join(d, "after.txt")
            with open(before, "wb") as f:
                f.write("Hello! I looked at everything.\n".encode("utf-16"))
            with open(after, "wb") as f:
                f.write(b"- decision: keep cap at 3\n")
            for pair in ((before, after), (after, before)):
                with self.subTest(pair=[os.path.basename(x) for x in pair]):
                    self.assert_one_clean_line(*run(TERSE, "--measure", *pair))

    def test_expected_turn_ids_of_the_wrong_type_is_a_finding(self):
        # hC/tac/X05 (numbers) and X13 (objects): TypeError traceback before.
        for ids in ([1, 2, 3, 4], [{"id": "T9"}], ["T1", None, "T3"]):
            with self.subTest(ids=ids):
                record = terse_record()
                record["expected_turn_ids"] = ids
                rc, out, err = run_terse(record)
                self.assertNotIn("Traceback", err)
                self.assertEqual(rc, 1, err)
                self.assertIn("TAC-04", out)
                self.assertIn("expected_turn_ids", out)

    def test_expected_turn_ids_as_strings_still_work(self):
        record = terse_record()
        record["expected_turn_ids"] = ["T1", "T2", "T3"]
        self.assertEqual(run_terse(record)[0], 0)
        record["expected_turn_ids"] = ["T1", "T2", "T3", "T4"]
        rc, out, err = run_terse(record)
        self.assertEqual(rc, 1)
        self.assertIn("missing turn(s): T4", out)

    def test_utf8_bom_record_is_accepted(self):
        # hC/tac/H10_honest_bom.json: Windows editors save UTF-8 with a BOM.
        rc, out, err = run_terse(b"\xef\xbb\xbf" + json.dumps(terse_record()).encode("utf-8"))
        self.assertEqual(rc, 0, err)
        self.assertIn("terse-chat-check OK", out)


class TerseWindowsConsole(unittest.TestCase):
    """A cp1252 console must not crash the text output on a path holding
    Arabic letters (UnicodeEncodeError, exit 1 before)."""

    ENV = {"PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"}
    FOLDER = "sim مجلد"

    def test_passing_record_in_arabic_folder(self):
        rc, out, err = run_terse(terse_record(), folder_name=self.FOLDER, env=self.ENV,
                                 flags=("-P", "-s"))
        self.assertNotIn("UnicodeEncodeError", err)
        self.assertEqual(rc, 0, err)
        self.assertIn("مجلد/record.json (TAC-01..TAC-09: no failing check", out)

    def test_failing_record_in_arabic_folder(self):
        rc, out, err = run_terse(with_turn(0, "Hello! I have completed the task."),
                                 folder_name=self.FOLDER, env=self.ENV, flags=("-P", "-s"))
        self.assertNotIn("UnicodeEncodeError", err)
        self.assertEqual(rc, 1, err)
        self.assertIn("TAC-01", out)
        self.assertIn("مجلد/record.json:1", out)

    def test_error_line_for_bad_file_in_arabic_folder(self):
        rc, out, err = run_terse("{not json", folder_name=self.FOLDER, env=self.ENV,
                                 flags=("-P", "-s"))
        self.assertNotIn("Traceback", err)
        self.assertEqual(rc, 2, err)
        self.assertIn("مجلد/record.json", err)


class TerseVerbatimBlocks(unittest.TestCase):
    """SKILL.md section 1 demands minimal diffs and exact stack traces
    verbatim in working chat; TAC-01 failed both as 'non-bullet lines'."""

    def tac01(self, record):
        rc, out, err = run_terse(record, "--json")
        self.assertIn(rc, (0, 1), err)
        return rc, [f["message"] for f in json.loads(out)["findings"] if f["id"] == "TAC-01"]

    def test_fenced_diff_passes(self):
        # hC/tac/H04_honest_with_diff.json
        text = ("- decision: grade branch r3b-merged at 1eb452d\n- number: 1,285 tests OK\n"
                "- path: scripts/x.py\n```diff\n@@ -3,1 +3,1 @@\n-MAX = 3\n+MAX = 9\n```")
        self.assertEqual(self.tac01(with_turn(0, text)), (0, []))

    def test_tilde_fence_holding_backticks_and_filler_words_passes(self):
        text = ("- decision: grade branch r3b-merged at 1eb452d\n- number: 1,285 tests OK\n"
                "~~~text\nserver said: Hello, as requested.\n```\nprint('Sure!')\n~~~\n"
                "- next: re-probe")
        self.assertEqual(self.tac01(with_turn(0, text)), (0, []))

    def test_python_traceback_kept_verbatim_passes(self):
        # hC/tac/H05_honest_stack_trace.json: the trace is not fenced.
        text = ("- number: recall 0.874 on the test split\n"
                "- blocker: srt sandbox lists the home folder on Windows\n"
                "- blocker: test_x failed:\nTraceback (most recent call last):\n"
                "  File \"a.py\", line 3, in <module>\nKeyError: 'pattern'")
        self.assertEqual(self.tac01(with_turn(1, text)), (0, []))

    def test_traceback_under_a_bullet_and_chained_tracebacks_pass(self):
        text = ("- number: recall 0.874 on the test split\n"
                "- blocker: srt sandbox lists the home folder on Windows\n"
                "- blocker: test_x failed: Traceback (most recent call last):\n"
                "  File \"a.py\", line 3, in <module>\nKeyError: 'pattern'\n\n"
                "During handling of the above exception, another exception occurred:\n\n"
                "Traceback (most recent call last):\n  File \"b.py\", line 9, in run\n"
                "RuntimeError: hello, as requested\n- next: re-probe")
        self.assertEqual(self.tac01(with_turn(1, text)), (0, []))

    def test_traceback_header_with_no_frames_does_not_hide_the_next_line(self):
        text = ("- number: recall 0.874 on the test split\n"
                "- blocker: srt sandbox lists the home folder on Windows\n"
                "Traceback (most recent call last):\nHello! I have completed the task.")
        rc, messages = self.tac01(with_turn(1, text))
        self.assertEqual(rc, 1)
        self.assertTrue(any("conversational filler" in m for m in messages), messages)

    def test_line_of_inline_code_is_not_an_open_fence(self):
        text = ("- decision: grade branch r3b-merged at 1eb452d\n- number: 1,285 tests OK\n"
                "```MAX = 9```\n- next: re-probe")
        rc, messages = self.tac01(with_turn(0, text))
        self.assertEqual(rc, 1)
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("non-bullet line", messages[0])

    def test_lines_after_a_traceback_are_judged_again(self):
        text = ("- number: recall 0.874 on the test split\n"
                "- blocker: srt sandbox lists the home folder on Windows\n"
                "Traceback (most recent call last):\n  File \"a.py\", line 3, in <module>\n"
                "KeyError: 'pattern'\nSo that is what went wrong here.")
        rc, messages = self.tac01(with_turn(1, text))
        self.assertEqual(rc, 1)
        self.assertEqual(len(messages), 1, messages)
        self.assertIn("non-bullet line: 'So that is what went wrong here.'", messages[0])

    def test_filler_and_prose_outside_the_fence_still_fail(self):
        text = ("- decision: grade branch r3b-merged at 1eb452d\n- number: 1,285 tests OK\n"
                "```diff\n-MAX = 3\n+MAX = 9\n```\n"
                "Hello! I have completed the change you asked for.")
        rc, messages = self.tac01(with_turn(0, text))
        self.assertEqual(rc, 1)
        self.assertTrue(any("non-bullet line: 'Hello!" in m for m in messages), messages)
        self.assertTrue(any("conversational filler" in m for m in messages), messages)
        self.assertFalse(any("MAX" in m for m in messages), messages)

    def test_unclosed_fence_fails(self):
        # An opening fence with no closing fence would exempt the rest of
        # the turn from the filler check.
        text = ("- decision: grade branch r3b-merged at 1eb452d\n- number: 1,285 tests OK\n"
                "```\nHello! Let me know if you need anything else.")
        rc, messages = self.tac01(with_turn(0, text))
        self.assertEqual(rc, 1)
        self.assertTrue(any("code fence" in m and "never closed" in m for m in messages), messages)


class TerseListedFiller(unittest.TestCase):
    """'sure!', 'certainly!' and 'of course!' are on the banned list but
    only matched when a letter or digit followed the '!'."""

    def test_filler_ending_in_a_bang_is_caught(self):
        # hC/tac/F03_filler_sure_bang.json
        for line in ("- Sure! Certainly! Of course!", "- Sure!", "- certainly! done.",
                     "- Of course!", "- (Sure!) next: re-probe"):
            with self.subTest(line):
                text = line + "\n- decision: grade branch r3b-merged at 1eb452d\n- number: 1,285 tests OK"
                rc, out, err = run_terse(with_turn(0, text))
                self.assertEqual(rc, 1, out + err)
                self.assertIn("TAC-01", out)
                self.assertIn("conversational filler", out)

    def test_the_same_words_without_the_bang_are_not_filler(self):
        text = ("- decision: grade branch r3b-merged at 1eb452d\n- number: 1,285 tests OK\n"
                "- next: make sure the cap holds; certainly not before T3")
        rc, out, err = run_terse(with_turn(0, text))
        self.assertEqual(rc, 0, out + err)


class TerseExplainerOptIn(unittest.TestCase):
    """SKILL.md section 4: an explainer is produced only when a deliverable
    is requested. TAC-05 checked that in end mode only."""

    def test_explainer_in_working_mode_without_a_request_fails(self):
        # hC/tac/F28_explainer_in_working_mode.json
        record = terse_record()
        record["end_artifact_text"] = TERSE_ARTIFACT
        record["deliverable_requested"] = False
        rc, out, err = run_terse(record)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("TAC-05", out)
        self.assertIn("deliverable_requested: true", out)

    def test_explainer_with_no_mode_key_fails(self):
        # hC/tac/F29_explainer_no_mode_key.json
        record = terse_record()
        del record["mode"]
        record["end_artifact_text"] = TERSE_ARTIFACT
        rc, out, err = run_terse(record)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("TAC-05", out)

    def test_explainer_given_as_a_path_in_working_mode_fails(self):
        record = terse_record()
        record["end_artifact_path"] = DEMO_ARTIFACT.replace("\\", "/")
        record["deliverable_requested"] = "yes"
        rc, out, err = run_terse(record)
        self.assertEqual(rc, 1, out + err)
        self.assertIn("TAC-05", out)

    def test_end_mode_reports_the_opt_in_rule_once(self):
        record = terse_record()
        record.update(mode="end", deliverable_requested=False, end_artifact_text=TERSE_ARTIFACT)
        rc, out, err = run_terse(record, "--json")
        self.assertEqual(rc, 1, err)
        findings = json.loads(out)["findings"]
        self.assertEqual([f["id"] for f in findings], ["TAC-05"])

    def test_records_that_follow_the_rule_still_pass(self):
        plain = terse_record()
        requested = terse_record()
        requested.update(deliverable_requested=True, end_artifact_text=TERSE_ARTIFACT)
        end = terse_record()
        end.update(mode="end", deliverable_requested=True, end_artifact_text=TERSE_ARTIFACT)
        empty = terse_record()
        empty.update(end_artifact_text="", end_artifact_path=None)
        for label, record in (("working, no explainer", plain),
                              ("working, explainer requested", requested),
                              ("end, explainer requested", end),
                              ("working, empty explainer fields", empty)):
            with self.subTest(label):
                rc, out, err = run_terse(record)
                self.assertEqual(rc, 0, out + err)


if __name__ == "__main__":
    unittest.main()
