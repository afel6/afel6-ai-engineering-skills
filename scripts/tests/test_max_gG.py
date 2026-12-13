"""Max-test regression tests, group gG: the ship-and-signal verify template.

Each test runs examples/ship-and-signal/verify-template.py as a subprocess
on a claims file in a temp folder. Before the max-test fixes the template
ended with a traceback on seven malformed claims files and on
--timeout nan, refused a claims file saved with a UTF-8 byte order mark,
and passed claims whose check was silently not applied: a misspelt
"contains" key, an empty "contains", a command string with shell operators
(no shell is run), a command that only echoes the number, and a claim that
read the verify run's own standard input. Run from the repo root:

    python -m unittest discover -s scripts/tests -p "test_max_gG.py" -v
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
TEMPLATE = REPO / "examples" / "ship-and-signal" / "verify-template.py"
EXAMPLES = REPO / "examples" / "ship-and-signal"
PY = sys.executable
OK = [PY, "-c", "print('total 60')"]
RUN_TIMEOUT_SECONDS = 120


def claim(command=None, **extra):
    item = {"id": "V-01", "statement": "the total is 60", "command": OK if command is None else command}
    item.update(extra)
    return item


class VerifyCase(unittest.TestCase):
    def run_claims(self, content, args=(), stdin_text=None, env_extra=None, name="claims.json"):
        """Write content (bytes, text or a JSON value) as the claims file and
        run the template on it. Returns (exit code, stdout, stderr)."""
        root = Path(tempfile.mkdtemp(prefix="max-gG-verify-"))
        self.addCleanup(shutil.rmtree, str(root), True)
        if isinstance(content, bytes):
            data = content
        elif isinstance(content, str):
            data = content.encode("utf-8")
        else:
            data = json.dumps(content).encode("utf-8")
        (root / name).write_bytes(data)
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
        env.update(env_extra or {})
        proc = subprocess.run(
            [PY, str(TEMPLATE), name, *args], cwd=str(root), env=env, capture_output=True,
            input=None if stdin_text is None else stdin_text.encode("utf-8"),
            stdin=subprocess.DEVNULL if stdin_text is None else None,
            timeout=RUN_TIMEOUT_SECONDS)
        return proc.returncode, proc.stdout.decode("utf-8", "replace"), proc.stderr.decode("utf-8", "replace")

    def assert_unusable(self, content, needle, args=()):
        """Exit 2, one line on stderr that holds needle, no traceback, no PASS line."""
        code, out, err = self.run_claims(content, args)
        self.assertNotIn("Traceback", err)
        self.assertEqual(code, 2, out + err)
        self.assertEqual(len(err.strip().splitlines()), 1, err)
        self.assertTrue(err.startswith("verify: "), err)
        self.assertIn(needle, err)
        self.assertNotIn("PASS", out)

    def assert_claim_fails(self, content, needle, **kwargs):
        """Exit 1, a FAIL line that holds needle, no traceback."""
        code, out, err = self.run_claims(content, **kwargs)
        self.assertNotIn("Traceback", err)
        self.assertEqual(code, 1, out + err)
        self.assertIn("FAIL V-01", out)
        self.assertIn(needle, out)
        self.assertIn("0 of 1 claims passed", out)


class TestMalformedClaimsExitTwoWithOneLine(VerifyCase):
    """Seven malformed claims files ended with a Python traceback."""

    def test_command_empty_list(self):
        self.assert_unusable([claim([])], "'command'")

    def test_command_empty_string(self):
        self.assert_unusable([claim("   ")], "'command'")

    def test_command_null(self):
        self.assert_unusable([dict(claim(), command=None)], "'command'")

    def test_command_number(self):
        self.assert_unusable([claim(5)], "'command'")

    def test_command_object_or_nested_list(self):
        for command in ({"argv": OK}, [OK], [PY, None], [PY, True]):
            with self.subTest(command=command):
                self.assert_unusable([claim(command)], "'command'")

    def test_id_list(self):
        self.assert_unusable([claim(id=["V-01"])], "'id'")

    def test_contains_number(self):
        self.assert_unusable([claim(contains=60)], "'contains'")

    def test_cwd_number(self):
        self.assert_unusable([claim(cwd=3)], "'cwd'")

    def test_json_nested_too_deeply(self):
        """Added after the first fix round: 100,000 open brackets gave a RecursionError and exit 1."""
        for text in ("[" * 100000, '{"claims": ' + "[" * 100000, "[" * 100000 + "\n" + "[" * 100000):
            with self.subTest(start=text[:12]):
                self.assert_unusable(text, "nested")

    def test_timeout_nan_zero_and_negative(self):
        for value in ("nan", "inf", "0", "-5"):
            with self.subTest(timeout=value):
                self.assert_unusable([claim()], "--timeout", args=("--timeout", value))


class TestEmptyFieldsAreRefused(VerifyCase):
    """A claim with a blank id or statement, or a null statement, passed."""

    def test_blank_or_null_statement(self):
        for statement in ("", "   ", None, 7):
            with self.subTest(statement=statement):
                self.assert_unusable([claim(statement=statement)], "'statement'")

    def test_blank_id(self):
        for value in ("", "  ", None, True, 1.5):
            with self.subTest(id=value):
                self.assert_unusable([claim(id=value)], "'id'")

    def test_whole_number_id_is_still_accepted(self):
        code, out, err = self.run_claims([claim(id=1), claim(id=2)])
        self.assertEqual(code, 0, out + err)
        self.assertIn("2 of 2 claims passed", out)

    def test_ids_that_differ_only_by_outer_spaces_are_duplicates(self):
        self.assert_unusable([claim(), claim(id="V-01 ")], "duplicate claim id")


class TestChecksThatWereSilentlySkipped(VerifyCase):
    def test_misspelt_contains_key_is_refused_and_named(self):
        self.assert_unusable([claim(contain="total 61")], "'contain'")

    def test_any_unknown_key_is_refused(self):
        self.assert_unusable([claim([PY, "-c", "pass"], comand=OK)], "'comand'")

    def test_empty_contains_is_refused(self):
        self.assert_unusable([claim(contains="")], "'contains'")

    def test_string_command_with_and_and_is_not_run(self):
        self.assert_claim_fails([claim(f'"{PY}" -c "print(\'total 60\')" && false', contains="total 60")],
                                "no shell is run")

    def test_string_command_with_pipe_redirect_or_semicolon_is_not_run(self):
        for tail in ("| grep 61", "> out.txt", "2>&1", "; true", ">out.txt", "|| true"):
            with self.subTest(tail=tail):
                self.assert_claim_fails([claim(f'"{PY}" -c "print(1)" {tail}')], "no shell is run")

    def test_operator_characters_inside_quotes_or_inside_a_word_still_run(self):
        commands = (f'"{PY}" -c "print(3 > 2)"',
                    f'"{PY}" -c "print(1 if 2 | 1 else 0); print(\'a;b\')"',
                    f'"{PY}" -c "import sys; print(sys.argv[1])" http://x.test/?a=1&b=2')
        for command in commands:
            with self.subTest(command=command):
                code, out, err = self.run_claims([claim(command)])
                self.assertEqual(code, 0, out + err)

    def test_argv_list_may_hold_operator_words(self):
        code, out, err = self.run_claims([claim([PY, "-c", "import sys; print(sys.argv[1:])", "|", ">", "&&"],
                                               contains="'|', '>', '&&'")])
        self.assertEqual(code, 0, out + err)

    @unittest.skipIf(shutil.which("echo") is None, "no echo program on PATH")
    def test_command_that_only_echoes_the_number_fails(self):
        for command in (["echo", "total 60"], "echo total 60", ["printf", "total 60"], ["true"]):
            with self.subTest(command=command):
                self.assert_claim_fails([claim(command, contains="total 60") if command != ["true"]
                                         else claim(command)], "restates")

    def test_claim_cannot_read_the_verify_runs_stdin(self):
        reads_stdin = [PY, "-c", "import sys; print(sys.stdin.read())"]
        self.assert_claim_fails([claim(reads_stdin, contains="total 60")], "did not contain",
                                stdin_text="total 60\n")


class TestClaimsFileEncodings(VerifyCase):
    def test_utf8_byte_order_mark_is_accepted(self):
        code, out, err = self.run_claims(b"\xef\xbb\xbf" + json.dumps([claim()]).encode("utf-8"))
        self.assertEqual(code, 0, out + err)
        self.assertIn("1 of 1 claims passed", out)

    def test_utf8_byte_order_mark_in_jsonl_is_accepted(self):
        text = json.dumps(claim()) + "\n" + json.dumps(claim(id="V-02")) + "\n"
        code, out, err = self.run_claims(b"\xef\xbb\xbf" + text.encode("utf-8"), name="claims.jsonl")
        self.assertEqual(code, 0, out + err)

    def test_utf16_and_cp1252_files_exit_two_and_say_utf8(self):
        cp1252 = json.dumps([claim(statement="café total")], ensure_ascii=False).encode("cp1252")
        for data in (json.dumps([claim()]).encode("utf-16"), cp1252):
            with self.subTest(data=data[:8]):
                self.assert_unusable(data, "UTF-8")


class TestMessagesAreAscii(VerifyCase):
    """The template's own words must survive a cp1252 console unchanged."""

    def test_failure_lines_and_file_errors_hold_no_non_ascii_character(self):
        failing = [claim([PY, "-c", "import sys; sys.exit(3)"])]
        for content in (failing, [], [claim(contains="")]):
            with self.subTest(content=content):
                code, out, err = self.run_claims(content, env_extra={"PYTHONIOENCODING": "cp1252"})
                self.assertIn(code, (1, 2))
                (out + err).encode("ascii")  # raises on a non-ASCII character


class TestPythonPlaceholder(VerifyCase):
    """"python3" is not a command on every machine; {python} always is."""

    def test_placeholder_runs_the_interpreter_running_the_template(self):
        code, out, err = self.run_claims(
            [claim(["{python}", "-c", "import sys; print(sys.executable)"]),
             claim("{python} -c \"print('total 60')\"", id="V-02", contains="total 60")],
            env_extra={"PATH": ""})
        self.assertEqual(code, 0, out + err)
        self.assertIn("2 of 2 claims passed", out)

    def test_shipped_example_passes_where_python3_is_not_a_command(self):
        root = Path(tempfile.mkdtemp(prefix="max-gG-example-"))
        self.addCleanup(shutil.rmtree, str(root), True)
        copy = root / "ship-and-signal"
        shutil.copytree(EXAMPLES, copy, ignore=shutil.ignore_patterns("__pycache__"))
        env = dict(os.environ, PATH=str(root / "empty-bin"), PYTHONIOENCODING="utf-8",
                   PYTHONDONTWRITEBYTECODE="1")
        proc = subprocess.run([PY, "verify-template.py", "example-claims.json"], cwd=str(copy), env=env,
                              capture_output=True, text=True, timeout=RUN_TIMEOUT_SECONDS)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("3 of 3 claims passed", proc.stdout)


class TestExampleFilesInstallWithTheSkill(unittest.TestCase):
    """The example claims, data and README were not installed with the skill."""

    @classmethod
    def setUpClass(cls):
        cls.root = Path(tempfile.mkdtemp(prefix="max-gG-inst-"))
        env = dict(os.environ, HOME=str(cls.root), USERPROFILE=str(cls.root),
                   PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
        cls.proc = subprocess.run(
            [PY, str(REPO / "install.py"), "--target", str(cls.root / "skills"), "--skills", "ship-and-signal"],
            stdin=subprocess.DEVNULL, capture_output=True, text=True, env=env, cwd=str(cls.root),
            timeout=RUN_TIMEOUT_SECONDS)
        cls.folder = cls.root / "skills" / "ship-and-signal" / "examples" / "ship-and-signal"

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(str(cls.root), True)

    def test_installed_folder_holds_the_four_example_files(self):
        self.assertEqual(self.proc.returncode, 0, self.proc.stderr)
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()),
                         ["README.md", "example-claims.json", "example-data.json", "verify-template.py"])

    def test_installed_example_passes_three_of_three_and_writes_nothing(self):
        before = sorted(p.name for p in self.folder.iterdir()) if self.folder.is_dir() else []
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
        proc = subprocess.run([PY, "-B", str(self.folder / "verify-template.py"),
                               str(self.folder / "example-claims.json")],
                              cwd=str(self.root), env=env, capture_output=True, text=True,
                              timeout=RUN_TIMEOUT_SECONDS)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("3 of 3 claims passed", proc.stdout)
        self.assertEqual(sorted(p.name for p in self.folder.iterdir()), before)

    def test_readme_failure_walkthrough_is_true(self):
        """README: change the total to 61 -> V-01 fails, 2 of 3, exit 1."""
        copy = self.root / "walkthrough"
        shutil.copytree(EXAMPLES, copy, ignore=shutil.ignore_patterns("__pycache__"))
        data = copy / "example-data.json"
        data.write_text(data.read_text(encoding="utf-8").replace("60", "61", 1), encoding="utf-8")
        env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
        proc = subprocess.run([PY, "-B", "verify-template.py", "example-claims.json"], cwd=str(copy), env=env,
                              capture_output=True, text=True, timeout=RUN_TIMEOUT_SECONDS)
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("FAIL V-01", proc.stdout)
        self.assertIn("2 of 3 claims passed", proc.stdout)


if __name__ == "__main__":
    unittest.main()
