"""Tests for scripts/acl-retrieval-check.py: count limits, wide ACLs, text field names,
principal and group ids that collide, the worked example the skill ships, and the skill's docs.

The expected values come from permission-aware-retrieval/references/input-format.md.
"""

import json
import os
import re
import subprocess
import unittest

from test_acl_retrieval_check import (CHECKER, RUN_TIMEOUT_SECONDS, SKILL_DIR, CheckerCase, entry, good_logs,
                                      good_manifest, run_checker)

MAX_COUNT = 10 ** 18
COUNT_TEXT = "must be a whole number from 0 to 10^18"
DIGIT_LIMIT = 4300  # Python's default int-string limit; a number this long is still read
WIDE_ACL_IDS = 100_000
NEW_TEXT_FIELDS = ("page_content", "messages", "response", "completion", "output")
EXAMPLE_FILES = ("example-manifest.json", "example-logs.jsonl", "example-tests.json")


def read_doc(*parts):
    with open(os.path.join(SKILL_DIR, *parts), encoding="utf-8") as handle:
        return handle.read()


class CountLimitTest(CheckerCase):
    def assert_count_error(self, logs, field):
        for extra in ([], ["--json"]):
            with self.subTest(extra=extra):
                proc = self.run_all(good_manifest(), logs, extra=extra)
                self.assert_usage_error(proc)
                self.assertNotIn("internal error", proc.stderr)
                self.assertIn("log entry [1].%s %s" % (field, COUNT_TEXT), proc.stderr)

    def test_two_k_values_of_4300_digits_exit_2_naming_the_field(self):
        logs = good_logs()
        logs[1]["k"] = int("9" * DIGIT_LIMIT)
        logs.append(entry("q-5", "u-bob", "t-acme", ["d-pub#0"], ["d-pub#0"], mode="post",
                          k=int("9" * DIGIT_LIMIT), trimmed=2, considered=3))
        self.assert_count_error(logs, "k")

    def test_trimmed_of_4300_digits_with_considered_0_exits_2(self):
        logs = good_logs()
        logs[1]["trimmed"] = int("9" * DIGIT_LIMIT)
        logs[1]["considered"] = 0
        self.assert_count_error(logs, "trimmed")

    def test_each_count_one_above_the_maximum_exits_2(self):
        for field in ("k", "considered", "trimmed"):
            with self.subTest(field=field):
                logs = good_logs()
                logs[1][field] = MAX_COUNT + 1
                proc = self.run_all(good_manifest(), logs)
                self.assert_usage_error(proc)
                self.assertIn("log entry [1].%s %s" % (field, COUNT_TEXT), proc.stderr)


class ScaleTest(CheckerCase):
    def test_wide_acl_and_long_returned_list_finish_inside_the_run_limit(self):
        groups = ["g-%d" % n for n in range(WIDE_ACL_IDS)]
        manifest = {"principals": {"u-1": {"tenant": "t", "groups": ["g-0"]}},
                    "documents": [{"id": "d", "tenant": "t", "allow": groups, "acl_version": 1}],
                    "chunks": [{"id": "d#0", "document": "d", "tenant": "t", "allow": groups, "acl_version": 1}]}
        logs = [{"query_id": "q", "at": "2026-12-01T10:00:00Z", "principal": "u-1", "tenant": "t",
                 "filter_mode": "pre", "returned": ["d#0"] * WIDE_ACL_IDS, "cited": []}]
        try:
            proc = self.run_all(manifest, logs)
        except subprocess.TimeoutExpired:
            self.fail("a %d-id ACL did not finish within %d s" % (WIDE_ACL_IDS, RUN_TIMEOUT_SECONDS))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("acl-retrieval-check OK", proc.stdout)


class TextFieldNamesTest(CheckerCase):
    def test_par08_text_under_common_trace_field_names_is_a_warning(self):
        logs = good_logs()
        logs[0]["docs"] = [{"page_content": "Q3 payroll"}]
        logs[1]["messages"] = [{"role": "user", "content_str": "Q3 payroll"}]
        logs[2]["response"] = "Q3 payroll"
        logs[3]["completion"] = "Q3 payroll"
        logs[3]["output"] = {"value": "Q3 payroll"}
        proc = self.run_all(good_manifest(), logs)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        for path in (r"docs\[0\]\.page_content", r"\bmessages\b", r"\bresponse\b", r"\bcompletion\b", r"\boutput\b"):
            self.assertRegex(proc.stdout, r"WARN\s+PAR-08.*" + path)
        self.assert_strict_fails_warning(self.run_all(good_manifest(), logs, extra=["--strict"]), "PAR-08")

    def test_input_format_lists_every_text_field_name(self):
        with open(CHECKER, encoding="utf-8") as handle:
            source = handle.read()
        found = re.search(r"^TEXT_FIELDS = \((.*?)\)", source, re.S | re.M)
        self.assertIsNotNone(found)
        names = re.findall(r'"([^"]+)"', found.group(1))
        for name in NEW_TEXT_FIELDS:
            self.assertIn(name, names)
        doc = read_doc("references", "input-format.md")
        for name in names:
            self.assertIn("`%s`" % name, doc)


class PrincipalGroupIdTest(CheckerCase):
    def test_par01_principal_id_equal_to_a_group_id_is_a_warning(self):
        manifest = good_manifest()
        manifest["principals"]["g-fin"] = {"tenant": "t-acme", "groups": []}
        logs = good_logs() + [entry("q-9", "g-fin", "t-acme", ["d-fin#0"], ["d-fin"])]
        proc = self.run_all(manifest, logs)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertRegex(proc.stdout, r"WARN\s+PAR-01\b.*\bg-fin\b")
        self.assertNotRegex(proc.stdout, r"FAIL\s+PAR-04")
        self.assert_strict_fails_warning(self.run_all(manifest, logs, extra=["--strict"]), "PAR-01")


class WorkedExampleTest(unittest.TestCase):
    def example_args(self):
        manifest, logs, tests = (os.path.join(SKILL_DIR, "references", name) for name in EXAMPLE_FILES)
        return [manifest, "--logs", logs, "--tests", tests, "--strict"]

    def test_worked_example_passes_every_check_under_strict(self):
        proc = run_checker(self.example_args())
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertRegex(proc.stdout, r"(?m)^acl-retrieval-check OK")
        self.assertNotIn("not run", proc.stdout)
        self.assertNotRegex(proc.stdout, r"\b(WARN|FAIL)\b")
        proc = run_checker(self.example_args() + ["--json"])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        result = json.loads(proc.stdout)
        self.assertEqual((result["failed"], result["warnings"], result["not_run"]), (0, 0, []))
        self.assertGreaterEqual(result["post_filter"]["queries"], 1)

    def test_input_format_names_each_example_file(self):
        doc = read_doc("references", "input-format.md")
        for name in EXAMPLE_FILES:
            self.assertIn("${CLAUDE_SKILL_DIR}/references/" + name, doc)


class SkillDocsTest(unittest.TestCase):
    def read(self, *parts):
        with open(os.path.join(*parts), encoding="utf-8") as handle:
            return handle.read()

    def test_every_check_id_is_documented_and_every_documented_id_exists(self):
        script_ids = set(re.findall(r"PAR-\d\d", self.read(CHECKER)))
        self.assertEqual(script_ids, {"PAR-%02d" % n for n in range(1, 10)})
        for doc in (("SKILL.md",), ("references", "input-format.md")):
            with self.subTest(doc=doc):
                doc_ids = set(re.findall(r"PAR-\d\d", self.read(SKILL_DIR, *doc)))
                range_ids = re.findall(r"PAR-(\d\d)\W+PAR-(\d\d)", self.read(SKILL_DIR, *doc))
                for low, high in range_ids:
                    doc_ids |= {"PAR-%02d" % n for n in range(int(low), int(high) + 1)}
                self.assertEqual(doc_ids, script_ids)

    def test_skill_md_and_skill_yaml_agree(self):
        skill = self.read(SKILL_DIR, "SKILL.md")
        yaml_text = self.read(SKILL_DIR, "skill.yaml")
        front = re.search(r'^---\nname: permission-aware-retrieval\ndescription: "([^"]+)"\n---\n', skill)
        self.assertIsNotNone(front)
        description = front.group(1)
        self.assertTrue(description.startswith("Use when"))
        self.assertLessEqual(len(description), 400)
        self.assertIn('description: "%s"' % description, yaml_text)
        self.assertIn('category: "Work and knowledge"', yaml_text)
        self.assertIn("include_in_prompt: true", yaml_text)
        self.assertIn('python "${CLAUDE_SKILL_DIR}/scripts/acl-retrieval-check.py"', skill)


if __name__ == "__main__":
    unittest.main()
