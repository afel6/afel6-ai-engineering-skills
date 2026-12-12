"""Round-5 regression tests, group 1: scanners fail closed on an empty or
unreadable target.

airgap-check.py, audit-vibecode.py and db-check.py must not report a pass
over a folder in which they read nothing, and must count and name a
candidate file they could not read as text. rag-eval.py must not pass an
evaluation file that holds no record. Run with
    python -m unittest scripts/tests/test_r5_fail_closed.py -v
R5_SCRIPTS_DIR points the tests at another scripts directory.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = os.environ.get("R5_SCRIPTS_DIR") or os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

SCANNERS = ("airgap-check.py", "audit-vibecode.py", "db-check.py")
# One readable file each scanner reads, and the name it is read under.
GOOD = {
    "airgap-check.py": ("app.py", "print('hello')\n"),
    "audit-vibecode.py": ("app.py", "print('hello')\n"),
    "db-check.py": ("0001_init.sql", "BEGIN;\nCREATE TABLE t (id int);\nCOMMIT;\n"),
}
UNREADABLE = {
    "UTF-16 with BOM": "x = 'hello'\n".encode("utf-16"),
    "UTF-16 without BOM": "x = 'hello'\n".encode("utf-16-le"),
    "random bytes": b"\xff\xfe\x00\xd8\x81\x9d\x80\x81",
}


def run(script, *args, env=None):
    full_env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    full_env.update(env or {})
    proc = subprocess.run([sys.executable, os.path.join(SCRIPTS, script), *args],
                          capture_output=True, text=True, encoding="utf-8",
                          errors="replace", env=full_env, timeout=300)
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


class NothingChecked(unittest.TestCase):
    """An empty target, or one holding no file of a kind the script reads,
    is not a pass."""

    def assert_nothing_checked(self, rc, out, err, label):
        self.assertNotEqual(rc, 0, f"{label}: exit 0 on a target where nothing was read\n{out}{err}")
        self.assertEqual(rc, 2, f"{label}: expected the input-error exit code\n{out}{err}")
        self.assertIn("nothing was checked", (out + err).lower(), label)
        self.assertFalse([ln for ln in lines(out + err) if ln.startswith("PASS")],
                         f"{label}: PASS lines on a run that checked nothing\n{out}")
        self.assertEqual(len(lines(out + err)), 1, f"{label}: expected one line\n{out}{err}")
        self.assertNotIn("Traceback", err)

    def test_empty_folder_fails_with_and_without_strict(self):
        for script in SCANNERS:
            for args in ((), ("--strict",), ("--json",), ("--strict", "--json")):
                with self.subTest(script=script, args=args):
                    self.assert_nothing_checked(*scan(script, {}, *args), f"{script} {args}")

    def test_folder_with_no_file_of_a_read_kind_fails(self):
        for script in ("airgap-check.py", "audit-vibecode.py"):
            with self.subTest(script=script):
                self.assert_nothing_checked(
                    *scan(script, {"README.md": "# notes\n", "data/x.csv": "a,b\n"}, "--strict"), script)

    def test_db_check_on_python_migrations_only_names_the_kinds_it_reads(self):
        files = {"migrations/0001_init.py": "def upgrade():\n    op.drop_table('users')\n"}
        rc, out, err = scan("db-check.py", files, "--strict")
        self.assert_nothing_checked(rc, out, err, "db-check python migrations")
        self.assertIn(".sql", out + err)

    def test_folder_holding_only_unreadable_files_checks_nothing_and_names_them(self):
        for script in SCANNERS:
            for label, content in UNREADABLE.items():
                with self.subTest(script=script, file=label):
                    rc, out, err = scan(script, {bad_name(script): content}, "--strict")
                    self.assert_nothing_checked(rc, out, err, f"{script} {label}")
                    self.assertIn(bad_name(script), out + err)


class UnreadableIsCounted(unittest.TestCase):
    """A candidate file that is not readable as text is counted and named,
    and the run gives no verdict (exit 2) even when other files were
    read, with or without --strict (round 9)."""

    def test_strict_fails_and_names_a_file_that_is_not_text(self):
        for script in SCANNERS:
            good_name, good_text = GOOD[script]
            for label, content in UNREADABLE.items():
                with self.subTest(script=script, file=label):
                    files = {good_name: good_text, bad_name(script): content}
                    rc, out, err = scan(script, files, "--strict", "--json")
                    data = json.loads(out)
                    self.assertEqual(data["scanned_files"], 1, out)
                    self.assertEqual(data["unreadable_files"], 1, out)
                    self.assertIn(bad_name(script), data["unreadable_paths"])
                    self.assertEqual(rc, 2, out + err)
                    rc, out, err = scan(script, files, "--strict")
                    self.assertEqual(rc, 2, out + err)
                    self.assertIn("1 path(s) could not be read", out)
                    self.assertIn(bad_name(script), out)

    def test_without_strict_the_file_is_still_named(self):
        for script in SCANNERS:
            good_name, good_text = GOOD[script]
            with self.subTest(script=script):
                files = {good_name: good_text, bad_name(script): UNREADABLE["UTF-16 with BOM"]}
                rc, out, err = scan(script, files)
                self.assertEqual(rc, 2, out + err)
                self.assertIn("INCOMPLETE", out)
                self.assertIn(bad_name(script), out)

    @unittest.skipIf(not hasattr(os, "geteuid") or os.geteuid() == 0,
                     "permission bits do not stop root")
    def test_strict_fails_on_a_file_it_has_no_permission_to_read(self):
        for script in SCANNERS:
            good_name, good_text = GOOD[script]
            with self.subTest(script=script), tempfile.TemporaryDirectory() as d:
                write_tree(d, {good_name: good_text, bad_name(script): "x = 1\n"})
                os.chmod(os.path.join(d, bad_name(script)), 0)
                try:
                    rc, out, err = run(script, d, "--strict")
                finally:
                    os.chmod(os.path.join(d, bad_name(script)), 0o600)
                self.assertEqual(rc, 2, out + err)
                self.assertIn(bad_name(script), out)


class RagEvalNoRecords(unittest.TestCase):
    """rag-eval.py on a file with no record, or bytes that are not text,
    stops with one clean line and the input-error exit code."""

    CASES = {
        "empty file": b"",
        "blank lines only": b"\n\n   \n",
        "empty JSON array": b"[]\n",
        "unreadable bytes": b"\xff\xfe\x00\xd8\x81\x9d",
        "UTF-16": json.dumps({"query": "q", "retrieved": [], "relevant": [],
                              "answer": "", "cited": []}).encode("utf-16"),
    }

    def test_no_records_or_unreadable_bytes_exit_2_with_one_line(self):
        for label, content in self.CASES.items():
            for args in ((), ("--json",), ("--min-recall5", "0.8")):
                with self.subTest(file=label, args=args), tempfile.TemporaryDirectory() as d:
                    path = os.path.join(d, "eval.jsonl")
                    with open(path, "wb") as f:
                        f.write(content)
                    rc, out, err = run("rag-eval.py", path, *args)
                    self.assertEqual(rc, 2, f"{label} {args}\n{out}{err}")
                    self.assertEqual(out.strip(), "", f"{label}: report printed\n{out}")
                    self.assertEqual(len(lines(err)), 1, f"{label}\n{err}")
                    self.assertIn("eval.jsonl", err)
                    self.assertNotIn("internal error", err)
                    self.assertNotIn("Traceback", err)

    def test_directory_holding_one_empty_jsonl_file_exits_2(self):
        with tempfile.TemporaryDirectory() as d:
            open(os.path.join(d, "eval.jsonl"), "wb").close()
            rc, out, err = run("rag-eval.py", d)
            self.assertEqual(rc, 2, out + err)
            self.assertEqual(len(lines(err)), 1, err)


if __name__ == "__main__":
    unittest.main()
