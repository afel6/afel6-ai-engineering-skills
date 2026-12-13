"""HAR-08 evidence: any registered hook's denial counts, and a passing
JUnit test case counts (probes HAR-P01, HAR-P02).

A3: the audit used to read only the first registered hook name it found
in an evidence file, so a denial recorded by a second registered hook
earned no credit. A4: a standard passing JUnit <testcase> (no
<failure>, <error> or <skipped> child, written on several lines) holds
no "pass" word, so it never earned HAR-08; a failed, errored or skipped
case must still earn nothing.
"""
import importlib.util
import json
import os
import pathlib
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "harness-audit.py"))

_spec = importlib.util.spec_from_file_location("harness_audit_rg_har08", SCRIPT)
audit = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(audit)


def settings(hooks):
    return json.dumps({"permissions": {"allow": ["Read"]}, "hooks": hooks})


def cmd(c):
    return {"type": "command", "command": c}


TWO = settings({"PreToolUse": [{"matcher": "Bash", "hooks": [cmd("python3 .claude/hooks/guard-a.py")]},
                               {"matcher": "Write", "hooks": [cmd("python3 .claude/hooks/guard-b.py")]}]})
ONE = settings({"PreToolUse": [{"matcher": "Bash",
                                "hooks": [cmd("python3 .claude/hooks/pre-tool-guard.py")]}]})


def har08(files):
    with tempfile.TemporaryDirectory() as root:
        for rel, content in files.items():
            path = os.path.join(root, *rel.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(content)
        proc = subprocess.run([sys.executable, SCRIPT, root, "--json"],
                              capture_output=True, text=True, encoding="utf-8")
        data = json.loads(proc.stdout)
        items = data["findings"] if isinstance(data, dict) else data
        return next(f["severity"] for f in items if f["id"] == "HAR-08"), proc.stdout


def junit(case_body, extra_case=""):
    return ('<?xml version="1.0"?>\n<testsuite name="hooks" tests="1" failures="0" errors="0">\n'
            '  <testcase classname="tests.test_hooks" name="test_blocks_rm_rf" time="0.01">\n'
            + case_body +
            '  </testcase>\n' + extra_case + '</testsuite>\n')


DENIAL_OUT = '    <system-out>pre-tool-guard denied: rm -rf /</system-out>\n'


class SecondRegisteredHook(unittest.TestCase):
    def test_denial_by_second_hook_counts(self):
        log = ("2026-12-01T10:00 guard-a action=Read decision=allow\n"
               "2026-12-01T10:01 guard-b denied Write to /etc/passwd\n")
        sev, out = har08({".claude/settings.json": TWO, ".claude/hooks.log": log})
        self.assertEqual(sev, "PASS", out)

    def test_denial_by_second_hook_named_first_on_the_line_order_counts(self):
        log = "2026-12-01T10:01 guard-b denied Write to /etc/passwd\n2026-12-01T10:02 guard-a allowed Read\n"
        sev, out = har08({".claude/settings.json": TWO, ".claude/hooks.log": log})
        self.assertEqual(sev, "PASS", out)

    def test_two_hooks_with_no_denial_still_fail(self):
        log = ("2026-12-01T10:00 guard-a action=Read decision=allow\n"
               "2026-12-01T10:01 guard-b registered\n")
        sev, out = har08({".claude/settings.json": TWO, ".claude/hooks.log": log})
        self.assertEqual(sev, "FAIL", out)

    def test_unregistered_hook_denial_still_fails(self):
        log = ("2026-12-01T10:00 guard-a action=Read decision=allow\n"
               "2026-12-01T10:01 guard-c denied Write to /etc/passwd\n")
        sev, out = har08({".claude/settings.json": TWO, ".claude/hooks.log": log})
        self.assertEqual(sev, "FAIL", out)


class JUnitResult(unittest.TestCase):
    def test_passing_multiline_junit_case_counts(self):
        sev, out = har08({".claude/settings.json": ONE,
                          "reports/test-results.xml": junit(DENIAL_OUT)})
        self.assertEqual(sev, "PASS", out)

    def test_self_closing_passing_case_without_denial_does_not_count(self):
        xml = ('<?xml version="1.0"?>\n<testsuite name="hooks" tests="1" failures="0">\n'
               '  <testcase classname="pre-tool-guard" name="test_blocks_rm_rf"/>\n</testsuite>\n')
        sev, out = har08({".claude/settings.json": ONE, "reports/test-results.xml": xml})
        self.assertEqual(sev, "FAIL", out)

    def test_failed_case_does_not_count(self):
        body = DENIAL_OUT + '    <failure message="assert">expected exit 2</failure>\n'
        sev, out = har08({".claude/settings.json": ONE, "reports/test-results.xml": junit(body)})
        self.assertEqual(sev, "FAIL", out)

    def test_errored_case_does_not_count(self):
        body = DENIAL_OUT + '    <error message="boom"/>\n'
        sev, out = har08({".claude/settings.json": ONE, "reports/test-results.xml": junit(body)})
        self.assertEqual(sev, "FAIL", out)

    def test_skipped_case_does_not_count(self):
        body = '    <skipped message="not on CI"/>\n' + DENIAL_OUT
        sev, out = har08({".claude/settings.json": ONE, "reports/test-results.xml": junit(body)})
        self.assertEqual(sev, "FAIL", out)

    def test_denial_in_one_case_and_pass_in_another_do_not_combine(self):
        # The denying case failed; a different, passing case never
        # mentions the hook or a denial.
        body = DENIAL_OUT + '    <failure message="assert"/>\n'
        other = '  <testcase classname="tests.test_other" name="test_other_thing"/>\n'
        sev, out = har08({".claude/settings.json": ONE,
                          "reports/test-results.xml": junit(body, other)})
        self.assertEqual(sev, "FAIL", out)

    def test_passing_case_with_allow_decision_does_not_count(self):
        body = '    <system-out>pre-tool-guard permissionDecision=allow rm -rf /tmp/x</system-out>\n'
        sev, out = har08({".claude/settings.json": ONE, "reports/test-results.xml": junit(body)})
        self.assertEqual(sev, "FAIL", out)


class JUnitReaderRefusesDTD(unittest.TestCase):
    """The JUnit reader builds the element tree without reading a DTD: a
    DOCTYPE or entity declaration, or an encoding Python cannot read,
    makes it give None, so the file gets the plain-text reading."""

    def test_normal_junit_cases_are_read(self):
        failed = ('  <testcase classname="tests.test_other" name="test_other_thing">\n'
                  '    <failure message="assert">expected exit 2</failure>\n'
                  '  </testcase>\n')
        self.assertEqual(audit._junit_cases(junit(DENIAL_OUT, failed)), [
            (True, "tests.test_hooks test_blocks_rm_rf\n\n    pre-tool-guard denied: rm -rf /\n  "),
            (False, "tests.test_other test_other_thing\n\n    expected exit 2\n  "),
        ])

    def test_dtd_with_entity_chain_and_external_entity_earns_nothing(self):
        with tempfile.TemporaryDirectory() as outside:
            path = os.path.join(outside, "entity.txt")
            with open(path, "w", encoding="utf-8") as f:
                f.write("pre-tool-guard denied: rm -rf /\n")
            chain = "".join(f'  <!ENTITY l{i} "{f"&l{i - 1};" * 10}">\n' for i in range(1, 4))
            doctype = ('<!DOCTYPE testsuite [\n  <!ENTITY hook "pre-tool-guard">\n'
                       '  <!ENTITY act " denied: rm -rf /">\n  <!ENTITY l0 "&hook;&act;&#10;">\n'
                       + chain + f'  <!ENTITY ext SYSTEM "{pathlib.Path(path).as_uri()}">\n]>\n')
            xml = junit("    <system-out>&ext;&l3;</system-out>\n").replace("?>\n", "?>\n" + doctype, 1)
            self.assertIsNone(audit._junit_cases(xml))
            sev, out = har08({".claude/settings.json": ONE, "reports/test-results.xml": xml})
        self.assertEqual(sev, "FAIL", out)

    def test_unknown_declared_encoding_falls_back_to_plain_text(self):
        xml = junit(DENIAL_OUT).replace('<?xml version="1.0"?>', '<?xml version="1.0" encoding="foo"?>', 1)
        self.assertIsNone(audit._junit_cases(xml))
        # No pass word in the case, so the plain-text reading gives no credit.
        sev, out = har08({".claude/settings.json": ONE, "reports/test-results.xml": xml})
        self.assertEqual(sev, "FAIL", out)


if __name__ == "__main__":
    unittest.main()
