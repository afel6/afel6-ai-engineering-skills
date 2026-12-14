"""Tests for scripts/dashboard-check.py: exit codes, hostile input, text
output, --strict, --max-pie-slices and --self-test.

Expected behaviour comes from data-dashboards/references/dashboard-check.md.
"""

import contextlib
import importlib.util
import io
import json
import os
import re
import sys
import tempfile
import unicodedata
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import script_runs  # noqa: E402
from test_dashboard_check import CHECKER, good_spec, run_args, run_raw, run_spec  # noqa: E402


def load_checker():
    """Import dashboard-check.py as a module, to drive main() in this process."""
    spec = importlib.util.spec_from_file_location("dashboard_check", CHECKER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def fail_ids(out):
    return {f["id"] for f in out["findings"] if f["severity"] == "FAIL"}


class CliCase(unittest.TestCase):
    def assertCleanExit2(self, proc):
        self.assertEqual(proc.returncode, 2, f"stdout {proc.stdout!r} stderr {proc.stderr!r}")
        self.assertNotIn("Traceback", proc.stderr + proc.stdout)
        self.assertEqual(len(script_runs.stderr_lines(proc)), 1, proc.stderr)

    def assertNoCrash(self, proc):
        self.assertIn(proc.returncode, (0, 1), proc.stderr)
        self.assertNotIn("Traceback", proc.stderr + proc.stdout)


class UsageAndPaths(CliCase):
    def test_no_arguments(self):
        self.assertCleanExit2(run_args([]))

    def test_missing_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertCleanExit2(run_args([os.path.join(tmp, "absent.json")]))

    def test_directory_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.assertCleanExit2(run_args([tmp]))

    def test_special_file_is_refused_before_it_is_opened(self):
        checker = load_checker()
        devices = [os.devnull] + (["CON", "CONIN$"] if os.name == "nt" else [])
        opened = AssertionError("the checker opened a device, which can wait on the console")
        for device in devices:
            err = io.StringIO()
            with self.subTest(device=device), mock.patch.object(checker, "open", side_effect=opened, create=True), \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
                code = checker.main([device])
                self.assertEqual(code, 2)
                self.assertEqual(err.getvalue().count("\n"), 1, err.getvalue())
                self.assertIn("is not a regular file", err.getvalue())

    def test_bad_pie_maximum_is_a_usage_error(self):
        spec = json.dumps(good_spec())
        for value in ("0", "abc", "-3"):
            with self.subTest(value=value):
                self.assertCleanExit2(run_raw(spec, "--max-pie-slices", value))


class MalformedInput(CliCase):
    def test_unreadable_or_malformed_files_exit_2(self):
        cases = {
            "empty file": "",
            "not json": "{not json",
            "top-level list": "[]",
            "dashboard not an object": '{"dashboard": [], "metrics": {}}',
            "panels missing": '{"dashboard": {}, "metrics": {}}',
            "panels an object": '{"dashboard": {"panels": {}}, "metrics": {}}',
            "panels empty": '{"dashboard": {"panels": []}, "metrics": {}}',
            "panel a string": '{"dashboard": {"panels": ["p"]}, "metrics": {}}',
            "metrics a list": '{"dashboard": {"panels": [{}]}, "metrics": []}',
            "metrics missing": '{"dashboard": {"panels": [{}]}}',
            "catalogue entry a string": '{"dashboard": {"panels": [{}]}, "metrics": {"m": "x"}}',
            "duplicate key": '{"dashboard": {"panels": [{}]}, "dashboard": {"panels": [{}]}, "metrics": {}}',
            "NaN": '{"dashboard": {"panels": [{}], "refresh_seconds": NaN}, "metrics": {}}',
            "Infinity": '{"dashboard": {"panels": [{}], "refresh_seconds": Infinity}, "metrics": {}}',
            "float overflow": '{"dashboard": {"panels": [{}], "refresh_seconds": 1e999}, "metrics": {}}',
            "integer beyond float range": '{"dashboard": {"panels": [{}], "refresh_seconds": 1' + "0" * 400 + '}, "metrics": {}}',
            "5000-digit integer": '{"dashboard": {"panels": [{}], "refresh_seconds": ' + "9" * 5000 + '}, "metrics": {}}',
            "deep nesting": "[" * 100000,
        }
        for name, text in cases.items():
            with self.subTest(name=name):
                self.assertCleanExit2(run_raw(text))

    def test_bytes_that_are_not_utf8_exit_2(self):
        self.assertCleanExit2(run_raw(b"\xff\xfe\x00bad"))

    def test_byte_order_mark_is_accepted(self):
        proc = run_raw(b"\xef\xbb\xbf" + json.dumps(good_spec()).encode("utf-8"))
        self.assertEqual(proc.returncode, 0, proc.stderr)

    def test_checker_source_holds_no_invisible_characters(self):
        with open(CHECKER, "r", encoding="utf-8") as f:
            source = f.read()
        hidden = sorted({f"U+{ord(c):04X}" for c in source if unicodedata.category(c) == "Cf"})
        self.assertEqual(hidden, [], "write invisible characters as escapes, which an editor cannot strip")

    def test_read_error_exits_2_with_one_line(self):
        checker = load_checker()
        out, err = io.StringIO(), io.StringIO()
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "spec.json")
            with open(path, "w", encoding="utf-8") as f:
                f.write(json.dumps(good_spec()))
            denied = PermissionError(13, "Permission denied")
            with mock.patch.object(checker, "open", side_effect=denied, create=True), \
                    contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
                code = checker.main([path])
        self.assertEqual(code, 2)
        self.assertEqual(err.getvalue().count("\n"), 1, err.getvalue())
        self.assertIn("cannot read spec.json", err.getvalue())
        self.assertNotIn("Traceback", err.getvalue())


class HostileValues(CliCase):
    def test_non_ascii_and_rtl_names(self):
        spec = good_spec()
        names = ("مؤشر", "לוח", "仪表板", "📊")
        spec["dashboard"]["title"] = " ".join(names)
        spec["metrics"]["المعدل"] = spec["metrics"].pop("ticket_resolution_rate")
        p = spec["dashboard"]["panels"][0]
        p["metric"] = "المعدل"
        p["id"] = "לוח-📊"
        proc, out = run_spec(spec)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        p["id"] = "مؤشر"
        p["metric"] = "仪表板"
        proc, out = run_spec(spec)
        self.assertEqual(proc.returncode, 1)
        messages = [f["message"] for f in out["findings"] if f["id"] == "DSH-02"]
        self.assertTrue(any("مؤشر" in m for m in messages), messages)

    def test_non_ascii_on_a_cp1252_console(self):
        spec = good_spec()
        spec["dashboard"]["panels"][0].update(id="مؤشر-仪表板", metric="לוח")
        env = dict(os.environ, PYTHONIOENCODING="cp1252")
        proc = run_raw(json.dumps(spec, ensure_ascii=False), env=env)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertNotIn("UnicodeEncodeError", proc.stderr)

    def test_bidi_controls_are_escaped_in_output(self):
        rlo = chr(0x202E)
        escaped = rlo.encode("unicode_escape").decode("ascii")
        spec = good_spec()
        spec["dashboard"]["panels"][0].update(id=rlo + "rate", metric="absent")
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, rlo + "spec.json")
            with open(path, "w", encoding="utf-8") as f:
                f.write(json.dumps(spec))
            proc = run_args([path], cwd=tmp)
            missing = run_args([os.path.join(tmp, rlo + "absent.json")], cwd=tmp)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertNotIn(rlo, proc.stdout)
        self.assertIn(escaped + "rate", proc.stdout)
        self.assertIn(escaped + "spec.json", proc.stdout)
        self.assertCleanExit2(missing)
        self.assertNotIn(rlo, missing.stderr)

    def test_line_and_paragraph_separators_are_escaped(self):
        sep_line, sep_para = chr(0x2028), chr(0x2029)
        spec = good_spec()
        spec["dashboard"]["panels"][0].update(id="a" + sep_line + "FAKE  DSH-00  ok" + sep_para + "b", metric="absent")
        proc = run_raw(json.dumps(spec, ensure_ascii=False))
        with tempfile.TemporaryDirectory() as tmp:
            missing = run_args([os.path.join(tmp, sep_line + "absent.json")], cwd=tmp)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertEqual(len(proc.stdout.splitlines()), proc.stdout.count("\n"), proc.stdout)
        self.assertIn("\\u2028FAKE  DSH-00  ok\\u2029b", proc.stdout)
        self.assertCleanExit2(missing)
        self.assertNotIn(sep_line, missing.stderr)

    def test_huge_numbers_do_not_crash(self):
        spec = good_spec()
        spec["dashboard"]["panels"][0]["threshold"]["value"] = 10 ** 300
        proc, out = run_spec(spec)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertIn("DSH-07", [f["id"] for f in out["findings"] if f["severity"] == "FAIL"])

        spec = good_spec()
        spec["dashboard"]["panels"][1].update(chart="pie", slices=10 ** 30, question="part_to_whole")
        proc, out = run_spec(spec)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertIn("DSH-08", [f["id"] for f in out["findings"] if f["severity"] == "FAIL"])

        spec = good_spec()
        spec["dashboard"]["refresh_seconds"] = 10 ** 30
        self.assertNoCrash(run_spec(spec)[0])

    def test_wrong_types_inside_panels_are_findings(self):
        spec = good_spec()
        spec["dashboard"]["panels"][0].update(
            chart=7, time_window="28d", threshold="0.9", redundant_cues=5)
        proc, out = run_spec(spec)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertLessEqual({"DSH-07", "DSH-09", "DSH-12"}, fail_ids(out))

    def test_wrong_types_in_dashboard_fields_are_findings(self):
        spec = good_spec()
        spec["dashboard"].update(freshness="yes", tenant_filter=[], palette=3, timezone=0)
        proc, out = run_spec(spec)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertLessEqual({"DSH-06", "DSH-10", "DSH-11", "DSH-12"}, fail_ids(out))


class OutputModes(CliCase):
    def test_text_mode_failing_line_format(self):
        spec = good_spec()
        spec["dashboard"]["panels"][0]["metric"] = "nope"
        proc = run_raw(json.dumps(spec))
        self.assertEqual(proc.returncode, 1)
        self.assertTrue(any(re.match(r"^FAIL  DSH-02  ", ln) for ln in proc.stdout.splitlines()), proc.stdout)

    def test_text_mode_good_spec_exits_0(self):
        self.assertEqual(run_raw(json.dumps(good_spec())).returncode, 0)

    def test_json_output_parses_for_good_and_failing_specs(self):
        bad = good_spec()
        del bad["dashboard"]["decision"]
        for spec, code in ((good_spec(), 0), (bad, 1)):
            with self.subTest(code=code):
                proc, out = run_spec(spec)
                self.assertEqual(proc.returncode, code)
                self.assertIsNotNone(out)
                self.assertEqual(set(out) >= {"file", "panels", "metrics_checked", "failed", "warnings", "findings"}, True)

    def test_strict_fails_on_a_warning(self):
        spec = good_spec()
        del spec["dashboard"]["palette"]
        self.assertEqual(run_spec(spec)[0].returncode, 0)
        self.assertEqual(run_spec(spec, "--strict")[0].returncode, 1)


class SelfTest(CliCase):
    def test_self_test_passes_with_a_count_line(self):
        proc = run_args(["--self-test"])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = [ln for ln in proc.stdout.splitlines() if ln.strip()]
        self.assertLessEqual(len(lines), 3, lines)
        counts = [int(n) for ln in lines for n in re.findall(r"\d+", ln)]
        self.assertTrue(any(n >= 10 for n in counts), lines)


if __name__ == "__main__":
    unittest.main()
