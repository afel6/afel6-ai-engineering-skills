"""Round-9 regression tests: a scan that could not read part of its input
gives no verdict.

airgap-check.py, audit-vibecode.py and db-check.py used to exit 0 when
they read some files and could not read others, unless --strict was
given. The house rule is fail closed: one clear line, exit 2, never a
silent fallback to a weaker check. These tests pin that for every mode:
plain, --strict, --json and --strict --json. The report over the files
that were read is still printed, so a real finding is not hidden, but
the exit code is 2 and one line on stderr says the scan is incomplete.
Run with
    python -m unittest scripts/tests/test_r9_partly_unreadable.py -v
R9_SCRIPTS_DIR points the tests at another scripts directory.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = os.environ.get("R9_SCRIPTS_DIR") or os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

SCANNERS = ("airgap-check.py", "audit-vibecode.py", "db-check.py")
MODES = ((), ("--strict",), ("--json",), ("--strict", "--json"))
# One readable file each scanner reads with nothing to report.
GOOD = {
    "airgap-check.py": ("app.py", "print('hello')\n"),
    "audit-vibecode.py": ("app.py", "print('hello')\n"),
    "db-check.py": ("0001_init.sql", "BEGIN;\nCREATE TABLE t (id int);\nCOMMIT;\n"),
}
# One readable file each scanner fails, and the check that fails it.
FAILING = {
    "airgap-check.py": ("src/call.py",
                        "import requests\n"
                        "r = requests.get('https://api.anthropic.com/v1/messages')\n", "AIR-0"),
    "audit-vibecode.py": ("src/login.js", "localStorage.setItem('token', jwt);\n", "VIB-01"),  # audit-vibecode: ignore VIB-01 (fixture text, not app code)
    "db-check.py": ("0002_drop.sql", "BEGIN;\nDROP TABLE old_audit;\nCOMMIT;\n", "DB-01"),
}
UNREADABLE = {
    "UTF-16 with BOM": "x = 'hello'\n".encode("utf-16"),
    "UTF-16 without BOM": "x = 'hello'\n".encode("utf-16-le"),
    "random bytes": b"\xff\xfe\x00\xd8\x81\x9d\x80\x81",
    "text with a NUL": b"x = 1\x00\n",
}


def run(script, *args):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    proc = subprocess.run([sys.executable, os.path.join(SCRIPTS, script), *args],
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=env, timeout=300)
    return proc.returncode, proc.stdout, proc.stderr


def write_tree(root, files):
    for rel, content in files.items():
        path = os.path.join(root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(content if isinstance(content, bytes) else content.encode("utf-8"))


def scan(script, files, *args):
    with tempfile.TemporaryDirectory() as d:
        write_tree(d, files)
        return run(script, d, *args)


def lines(text):
    return [ln for ln in text.splitlines() if ln.strip()]


def bad_name(script):
    return "bad.sql" if script == "db-check.py" else "bad.py"


def partly_unreadable(script, content=UNREADABLE["UTF-16 with BOM"]):
    good_name, good_text = GOOD[script]
    return {good_name: good_text, bad_name(script): content}


def can_symlink():
    with tempfile.TemporaryDirectory() as d:
        try:
            os.symlink("missing", os.path.join(d, "probe"))
        except (OSError, NotImplementedError, AttributeError):
            return False
    return True


class PartlyUnreadableGivesNoVerdict(unittest.TestCase):
    """Some files read, at least one not: exit 2 and one clear line."""

    def assert_incomplete(self, script, rc, out, err, count, label):
        self.assertEqual(rc, 2, f"{label}: expected exit 2\n{out}{err}")
        self.assertEqual(len(lines(err)), 1, f"{label}: expected one line on stderr\n{err}")
        line = lines(err)[0]
        stem = script[:-3]
        self.assertTrue(line.startswith(f"{stem}: incomplete scan"), f"{label}\n{line}")
        self.assertIn("no verdict", line, label)
        self.assertIn(f"{count} path(s) could not be read", line, label)
        self.assertNotIn("Traceback", err)

    def test_exit_2_and_one_line_in_every_mode(self):
        for script in SCANNERS:
            for args in MODES:
                with self.subTest(script=script, args=args):
                    rc, out, err = scan(script, partly_unreadable(script), *args)
                    self.assert_incomplete(script, rc, out, err, 1, f"{script} {args}")
                    self.assertIn(bad_name(script), err)

    def test_every_kind_of_unreadable_file_stops_a_plain_run(self):
        for script in SCANNERS:
            for label, content in UNREADABLE.items():
                with self.subTest(script=script, file=label):
                    rc, out, err = scan(script, partly_unreadable(script, content))
                    self.assert_incomplete(script, rc, out, err, 1, f"{script} {label}")

    def test_the_text_report_is_still_printed_and_says_the_verdict_is_withheld(self):
        for script in SCANNERS:
            for args in ((), ("--strict",)):
                with self.subTest(script=script, args=args):
                    rc, out, err = scan(script, partly_unreadable(script), *args)
                    self.assertEqual(rc, 2, out + err)
                    self.assertIn("Scanned 1 files (1 path(s) could not be read).", out)
                    self.assertIn("INCOMPLETE", out)
                    self.assertIn("WITHHELD", out)
                    self.assertIn(bad_name(script), out)

    def test_the_json_report_is_still_printed_and_names_the_path(self):
        for script in SCANNERS:
            for args in (("--json",), ("--strict", "--json")):
                with self.subTest(script=script, args=args):
                    rc, out, err = scan(script, partly_unreadable(script), *args)
                    self.assertEqual(rc, 2, out + err)
                    data = json.loads(out)
                    self.assertEqual(data["scanned_files"], 1)
                    self.assertEqual(data["unreadable_files"], 1)
                    self.assertEqual(data["unreadable_paths"], [bad_name(script)])

    def test_a_real_finding_is_still_shown_but_the_exit_code_is_2(self):
        for script in SCANNERS:
            name, text, check = FAILING[script]
            with self.subTest(script=script):
                rc, out, err = scan(script, {name: text})
                self.assertEqual(rc, 1, f"fixture should fail on its own\n{out}{err}")
                self.assertIn(check, out)
                self.assertEqual(err, "")
                rc, out, err = scan(script, {name: text, bad_name(script): UNREADABLE["random bytes"]})
                self.assert_incomplete(script, rc, out, err, 1, script)
                self.assertIn(f"FAIL  {check}", out)

    def test_more_than_five_paths_still_give_one_line_with_the_full_count(self):
        for script in SCANNERS:
            ext = ".sql" if script == "db-check.py" else ".py"
            with self.subTest(script=script):
                good_name, good_text = GOOD[script]
                files = {good_name: good_text}
                files.update({f"bad{i}{ext}": UNREADABLE["random bytes"] for i in range(7)})
                rc, out, err = scan(script, files)
                self.assert_incomplete(script, rc, out, err, 7, script)
                self.assertIn(f"bad0{ext}", err)
                self.assertIn(" ...", err)
                self.assertNotIn(f"bad6{ext}", err)

    @unittest.skipUnless(can_symlink(), "this system cannot make a symbolic link here")
    def test_a_link_with_no_target_stops_a_plain_run(self):
        for script in SCANNERS:
            with self.subTest(script=script), tempfile.TemporaryDirectory() as d:
                good_name, good_text = GOOD[script]
                write_tree(d, {good_name: good_text})
                os.symlink("missing-target", os.path.join(d, bad_name(script)))
                rc, out, err = run(script, d)
                self.assert_incomplete(script, rc, out, err, 1, script)
                self.assertIn(bad_name(script), err)

    @unittest.skipUnless(can_symlink(), "this system cannot make a symbolic link here")
    def test_a_link_that_leaves_the_folder_stops_a_plain_run(self):
        for script in SCANNERS:
            with self.subTest(script=script), tempfile.TemporaryDirectory() as outside, \
                    tempfile.TemporaryDirectory() as d:
                good_name, good_text = GOOD[script]
                write_tree(d, {good_name: good_text})
                write_tree(outside, {bad_name(script): good_text})
                os.symlink(os.path.join(outside, bad_name(script)), os.path.join(d, bad_name(script)))
                rc, out, err = run(script, d, "--json")
                self.assert_incomplete(script, rc, out, err, 1, script)
                self.assertEqual(json.loads(out)["scanned_files"], 1)


class FullyReadableIsUnchanged(unittest.TestCase):
    """The new rule must not touch a scan that read everything."""

    def test_clean_folder_exits_0_with_nothing_on_stderr(self):
        for script in SCANNERS:
            for args in MODES:
                with self.subTest(script=script, args=args):
                    good_name, good_text = GOOD[script]
                    rc, out, err = scan(script, {good_name: good_text}, *args)
                    self.assertEqual(rc, 0, out + err)
                    self.assertEqual(err, "")
                    self.assertNotIn("WITHHELD", out)
                    self.assertNotIn("INCOMPLETE", out)

    def test_a_failing_file_alone_still_exits_1(self):
        for script in SCANNERS:
            name, text, check = FAILING[script]
            for args in MODES:
                with self.subTest(script=script, args=args):
                    rc, out, err = scan(script, {name: text}, *args)
                    self.assertEqual(rc, 1, out + err)
                    self.assertEqual(err, "")


if __name__ == "__main__":
    unittest.main()
