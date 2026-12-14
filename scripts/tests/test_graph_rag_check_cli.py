"""Command line, hostile input and skill-folder tests for scripts/graph-rag-check.py
and the graphrag-knowledge-graph skill. The per-check cases are in
test_graph_rag_check.py, whose helpers these tests reuse."""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from test_graph_rag_check import CHECKER, REPO_ROOT, good_eval, good_export, ids, run, write_file

SKILL_DIR = os.path.join(REPO_ROOT, "graphrag-knowledge-graph")
RUN_TIMEOUT_SECONDS = 120
MAX_FILE_LINES = 800


def run_process(args, env_extra=None, cwd=None):
    env = dict(os.environ, **(env_extra or {}))
    return subprocess.run([sys.executable, "-B", CHECKER, *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=RUN_TIMEOUT_SECONDS, env=env, cwd=cwd)


def read(path):
    with open(path, encoding="utf-8") as f:
        return f.read()


class ExitTwoTest(unittest.TestCase):
    """Input the checker cannot use exits 2 with one line on stderr and no report."""

    def assert_exit_two(self, payload, name="export.json", eval_rows=None):
        code, report, out, err = run(payload, eval_rows, export_name=name)
        self.assertEqual(code, 2, out + err)
        self.assertIsNone(report)
        self.assertEqual(len([ln for ln in err.splitlines() if ln.strip()]), 1, err)
        self.assertNotIn("Traceback", err)
        return err

    def test_empty_file(self):
        self.assert_exit_two(b"")

    def test_blank_jsonl_file(self):
        self.assert_exit_two(b"\n \n", name="export.jsonl")

    def test_bytes_that_are_not_utf8(self):
        self.assert_exit_two(b"\xff\xfe\x00{\x9c")

    def test_invalid_json(self):
        self.assert_exit_two('{"chunks": [')

    def test_root_that_is_a_list(self):
        self.assert_exit_two([good_export()])

    def test_section_that_is_not_a_list(self):
        self.assert_exit_two(dict(good_export(), entities={"e1": {}}))

    def test_jsonl_line_that_is_not_json_names_its_line(self):
        err = self.assert_exit_two('{"kind": "chunk", "id": "c1"}\n{oops\n', name="export.jsonl")
        self.assertIn("line 2", err)

    def test_key_stated_twice_in_one_object(self):
        self.assert_exit_two('{"chunks": [{"id": "c1"}], "entities": [], "entities": []}')

    def test_long_key_stated_twice_is_shortened_in_its_error_line(self):
        key = "k" * 200_000
        err = self.assert_exit_two('{"%s": 1, "%s": 2, "chunks": [], "entities": []}' % (key, key))
        self.assertLess(len(err.strip()), 2_000)
        self.assertTrue(err.startswith("error: "), err[:80])
        self.assertIn("stated twice", err)

    def test_number_too_long_to_read(self):
        self.assert_exit_two('{"graph_version": ' + "9" * 5000 + ', "chunks": [], "entities": []}')

    def test_nesting_too_deep_to_read(self):
        self.assert_exit_two("[" * 200000 + "]" * 200000)

    def test_export_with_no_entity_has_nothing_to_check(self):
        self.assert_exit_two({"chunks": [{"id": "c1"}], "entities": []})

    def test_eval_file_with_no_question(self):
        code, report, _, err = run(good_export(), [])
        self.assertEqual(code, 2)
        self.assertIsNone(report)
        self.assertNotIn("Traceback", err)

    def test_empty_eval_file(self):
        self.assert_exit_two(good_export(), eval_rows=b"")

    def test_eval_root_with_no_questions_list(self):
        self.assert_exit_two(good_export(), eval_rows={"q": []})

    def test_missing_path_and_folder_and_no_argument(self):
        with tempfile.TemporaryDirectory() as folder:
            for args in ([os.path.join(folder, "missing.json")], [folder], []):
                proc = run_process(args)
                self.assertEqual(proc.returncode, 2, args)
                self.assertNotIn("Traceback", proc.stderr)

    def test_empty_path_is_a_missing_file_not_an_absent_option(self):
        # a CI step written --eval "$EVAL" with the variable unset must not pass
        with tempfile.TemporaryDirectory() as folder:
            export_path = write_file(folder, "export.json", good_export())
            for args in ([export_path, "--eval", ""], [export_path, "--eval=", "--strict", "--json"], [""]):
                proc = run_process(args)
                self.assertEqual(proc.returncode, 2, args)
                self.assertEqual(proc.stdout, "", args)
                self.assertEqual(len(proc.stderr.splitlines()), 1, proc.stderr)
                self.assertNotIn("Traceback", proc.stderr)


class HostileValueTest(unittest.TestCase):
    def test_infinite_version_is_a_finding_not_a_crash(self):
        code, report, _, err = run('{"graph_version": 1e400, "chunks": [{"id": "c1"}], "entities": '
                                   '[{"id": "e1", "name": "A", "type": "t", "source_chunks": ["c1"]}]}')
        self.assertEqual(code, 1, err)
        self.assertIn("GRG-01", ids(report))

    def test_huge_integer_ids_and_levels_do_not_crash(self):
        big = 10 ** 40
        export = {"chunks": [{"id": big}],
                  "entities": [{"id": big + 1, "name": "A", "type": "t", "source_chunks": [big]}],
                  "communities": [{"id": "k", "level": big, "parent": None, "members": [big + 1]}]}
        code, report, _, err = run(export)
        self.assertEqual(code, 1, err)
        self.assertIn("GRG-06", ids(report))

    def test_wrong_json_types_in_records_are_findings(self):
        export = good_export()
        export["entities"][0]["source_chunks"] = "c1"
        export["relations"][0]["source"] = ["e2"]
        export["communities"][1]["members"] = None
        export["summaries"][0]["entities"] = {"e1": True}
        export["chunks"][0]["deleted"] = "no"
        code, report, _, err = run(export)
        self.assertEqual(code, 1, err)
        self.assertIn("GRG-01", ids(report))

    def test_rtl_and_cjk_names_pass_and_come_back_unchanged(self):
        export = good_export()
        export["entities"][0]["name"] = "شركة أكمي"
        export["entities"][1]["name"] = "田中 花子"
        export["entities"].append({"id": "e9", "name": "شركة أكمي",
                                   "type": "organization", "source_chunks": ["c1"]})
        code, report, _, err = run(export)
        self.assertEqual(code, 0, err)
        warn = [f for f in report["findings"] if f["id"] == "GRG-04"]
        self.assertTrue(warn and "شركة" in warn[0]["message"])

    def test_control_characters_in_an_id_stay_on_one_output_line(self):
        export = good_export()
        export["relations"][0]["target"] = "e9\nFAIL  GRG-99  forged\x1b[2J"
        with tempfile.TemporaryDirectory() as folder:
            proc = run_process([write_file(folder, "export.json", export)])
        self.assertEqual(proc.returncode, 1, proc.stderr)
        lines = proc.stdout.strip().splitlines()
        self.assertEqual(len(lines), 1, proc.stdout)
        self.assertNotIn("\x1b", proc.stdout)

    def test_bidi_and_zero_width_controls_are_escaped_in_text_output(self):
        hidden = "".join(map(chr, (0x202E, 0x2066, 0x2069, 0x200B, 0x200F, 0x061C, 0xFEFF,
                                   0xE0001, 0xE0049, 0xE0047, 0xE004E, 0xE007F, 0x00AD, 0x180E, 0x034F,
                                   0xFFF9, 0xFFFA, 0xFFFB, 0x2028, 0x2029, 0xFE0F, 0xE0100)))
        visible = ("café", "田中", "شركة")
        export = good_export()
        export["relations"][0]["target"] = "e9" + hidden + "gnp.exe " + " ".join(visible)
        with tempfile.TemporaryDirectory() as folder:
            proc = run_process([write_file(folder, "export.json", export)])
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertEqual([ch for ch in hidden if ch in proc.stdout], [])
        for escape in ("\\u202e", "\\U000e0049", "\\u034f", "\\u2028"):
            self.assertIn(escape, proc.stdout)
        for word in visible:
            self.assertIn(word, proc.stdout)

    def test_hidden_characters_in_a_path_are_escaped_in_text_output(self):
        hidden = "\u202e\U000e0041"
        with tempfile.TemporaryDirectory() as folder:
            sub = os.path.join(folder, "dir" + hidden)
            os.mkdir(sub)
            ok = run_process([write_file(sub, "export.json", good_export())])
            missing = run_process([os.path.join(sub, "missing.json")])
        self.assertEqual(ok.returncode, 0, ok.stderr)
        self.assertEqual(missing.returncode, 2, missing.stdout)
        for out in (ok.stdout, missing.stderr):
            self.assertIn("\\u202e", out)
            self.assertEqual([ch for ch in hidden if ch in out], [])

    def test_long_values_are_shortened_in_messages(self):
        rows = good_eval()
        rows[0]["scope"] = "x" * 200_000
        export = good_export()
        export["y" * 200_000] = []
        code, report, _, _ = run(export, rows)
        self.assertEqual(code, 1)
        self.assertLess(max(len(f["message"]) for f in report["findings"]), 2_000)
        self.assertTrue(any(f["message"].startswith("questions[0] scope") for f in report["findings"]))

    def test_deeply_nested_field_value_is_a_finding_not_an_internal_error(self):
        deep = "[" * 900 + "]" * 900
        text = json.dumps(good_export()).replace('"source_chunks": ["c1"]', '"source_chunks": ' + deep, 1)
        with tempfile.TemporaryDirectory() as folder:
            proc = run_process([write_file(folder, "export.json", text), "--json"])
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertIn("GRG-01", {f["id"] for f in json.loads(proc.stdout)["findings"]})

    def test_byte_order_mark_is_accepted(self):
        code, _, _, err = run(b"\xef\xbb\xbf" + json.dumps(good_export()).encode("utf-8"))
        self.assertEqual(code, 0, err)


class CommandLineTest(unittest.TestCase):
    def test_self_test_passes_with_ten_or_more_cases_on_one_line(self):
        proc = run_process(["--self-test"])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = proc.stdout.strip().splitlines()
        self.assertEqual(len(lines), 1, proc.stdout)
        found = re.search(r"(\d+)/(\d+)", lines[0])
        self.assertTrue(found and found.group(1) == found.group(2) and int(found.group(1)) >= 10, lines[0])

    def test_self_test_without_its_case_file_exits_two_with_one_line(self):
        with tempfile.TemporaryDirectory() as folder:
            alone = shutil.copyfile(CHECKER, os.path.join(folder, "graph-rag-check.py"))
            proc = subprocess.run([sys.executable, "-B", alone, "--self-test"], capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=RUN_TIMEOUT_SECONDS)
        self.assertEqual(proc.returncode, 2, proc.stdout)
        self.assertEqual(len(proc.stderr.strip().splitlines()), 1, proc.stderr)
        self.assertIn("graph_rag_selftest.py", proc.stderr)

    def test_help_names_every_option(self):
        proc = run_process(["--help"])
        self.assertEqual(proc.returncode, 0)
        for option in ("--eval", "--json", "--strict", "--self-test"):
            self.assertIn(option, proc.stdout)

    def test_bad_option_is_escaped_and_shortened_in_its_error_line(self):
        hidden = "\u202e\U000e0041"
        proc = run_process(["--x" + hidden + "y" * 5_000])
        self.assertEqual(proc.returncode, 2, proc.stdout)
        self.assertEqual(len(proc.stderr.strip().splitlines()), 1, proc.stderr)
        self.assertLess(len(proc.stderr), 2_000)
        self.assertIn("\\u202e", proc.stderr)
        self.assertEqual([ch for ch in hidden if ch in proc.stderr], [])

    def test_text_output_ends_with_one_ok_line(self):
        with tempfile.TemporaryDirectory() as folder:
            proc = run_process([write_file(folder, "export.json", good_export()),
                                "--eval", write_file(folder, "eval.json", good_eval())])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(len(proc.stdout.strip().splitlines()), 1)
        self.assertIn("OK", proc.stdout)

    def test_failure_lines_name_check_file_and_line(self):
        export = good_export()
        export["relations"][0]["target"] = "e9"
        with tempfile.TemporaryDirectory() as folder:
            proc = run_process([write_file(folder, "export.json", export)])
        self.assertEqual(proc.returncode, 1)
        self.assertRegex(proc.stdout, r"FAIL\s+GRG-03\s+\S*export\.json")

    def test_text_output_example_in_the_export_format_is_a_line_the_checker_prints(self):
        doc = read(os.path.join(SKILL_DIR, "references", "export-format.md"))
        example = re.search(r"`(FAIL  GRG-03  graph\.json  [^`]*)`", doc)
        self.assertIsNotNone(example, "export-format.md shows no GRG-03 text-output example")
        export = good_export()
        export["relations"][0]["target"] = "e9"
        with tempfile.TemporaryDirectory() as folder:
            write_file(folder, "graph.json", export)
            proc = run_process(["graph.json"], cwd=folder)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertIn(example.group(1), proc.stdout.splitlines())

    def test_json_findings_use_the_shared_finding_format(self):
        export = good_export()
        export["relations"][0]["target"] = "e9"
        code, report, _, _ = run(export)
        self.assertEqual(code, 1)
        for key in ("failed", "warnings", "not_checked", "findings"):
            self.assertIn(key, report)
        for finding in report["findings"]:
            self.assertEqual(set(finding), {"id", "severity", "file", "line", "message", "evidence", "remediation"})

    def test_non_ascii_path_on_a_cp1252_console(self):
        with tempfile.TemporaryDirectory() as folder:
            sub = os.path.join(folder, "ملف — graph")
            os.mkdir(sub)
            export = good_export()
            export["relations"][0]["target"] = "هدف"
            proc = subprocess.run([sys.executable, "-B", CHECKER, write_file(sub, "export.json", export)],
                                  capture_output=True, timeout=RUN_TIMEOUT_SECONDS,
                                  env=dict(os.environ, PYTHONIOENCODING="cp1252"))
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertNotIn(b"Traceback", proc.stderr)
        self.assertIn(b"GRG-03", proc.stdout)


class SkillFolderTest(unittest.TestCase):
    def frontmatter(self):
        text = read(os.path.join(SKILL_DIR, "SKILL.md"))
        match = re.match(r"---\n(.*?)\n---\n", text, re.S)
        self.assertIsNotNone(match)
        return dict(re.findall(r'^(\w+): "?(.*?)"?$', match.group(1), re.M)), text

    def test_name_and_description_match_skill_yaml(self):
        front, _ = self.frontmatter()
        yaml_fields = dict(re.findall(r'^(\w+): "?(.*?)"?$', read(os.path.join(SKILL_DIR, "skill.yaml")), re.M))
        self.assertEqual(front["name"], "graphrag-knowledge-graph")
        self.assertEqual(yaml_fields["name"], front["name"])
        self.assertEqual(yaml_fields["description"], front["description"])
        self.assertEqual(set(yaml_fields), {"name", "title", "description", "category", "include_in_prompt"})
        self.assertEqual(yaml_fields["category"], "Work and knowledge")
        self.assertEqual(yaml_fields["include_in_prompt"], "true")

    def test_description_says_when_and_when_not(self):
        front, _ = self.frontmatter()
        description = front["description"]
        self.assertLessEqual(len(description), 400)
        self.assertTrue(description.startswith("Use when"))
        self.assertIn("Not for", description)
        self.assertIn("rag-patterns", description)

    def test_every_documented_check_id_exists_and_every_check_is_documented(self):
        script_ids = set(re.findall(r"GRG-\d\d", read(CHECKER)))
        docs = read(os.path.join(SKILL_DIR, "SKILL.md"))
        references = os.path.join(SKILL_DIR, "references")
        for name in os.listdir(references):
            docs += read(os.path.join(references, name))
        doc_ids = set(re.findall(r"GRG-\d\d", docs))
        self.assertTrue(doc_ids, "the skill names no GRG check")
        self.assertLessEqual(doc_ids, script_ids)
        self.assertEqual(script_ids, set(re.findall(r"GRG-\d\d", read(os.path.join(references, "export-format.md")))))

    def test_checker_and_its_case_file_stay_within_the_file_size_limit(self):
        for path in (CHECKER, os.path.join(REPO_ROOT, "scripts", "graph_rag_selftest.py")):
            with open(path, encoding="utf-8") as f:
                self.assertLessEqual(len(f.read().splitlines()), MAX_FILE_LINES, path)

    def test_skill_runs_the_checker_from_the_skill_folder(self):
        _, text = self.frontmatter()
        self.assertIn('python "${CLAUDE_SKILL_DIR}/scripts/graph-rag-check.py"', text)
        options = set(re.findall(r"graph-rag-check\.py[^`\n]*?(--[a-z-]+)", text))
        help_text = run_process(["--help"]).stdout
        for option in options:
            self.assertIn(option, help_text)


if __name__ == "__main__":
    unittest.main()
