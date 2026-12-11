"""Tests for examples/ship-and-signal/verify-template.py.

The template is generic: it reads a claims file (JSON or JSONL with
claim id, statement and recomputation command), recomputes each claim,
prints PASS/FAIL per claim with a count, and exits non-zero on any
failure. No project's own claims are hard-coded into it. Run from the
repo root:

    python3 -m unittest discover -s scripts/tests -v
"""

import importlib.util
import json
import os
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest

TEMPLATE = os.path.join(os.path.dirname(__file__), "..", "..",
                        "examples", "ship-and-signal", "verify-template.py")
TEMPLATE = os.path.normpath(TEMPLATE)

spec = importlib.util.spec_from_file_location("verify_template", TEMPLATE)
verify = importlib.util.module_from_spec(spec)
spec.loader.exec_module(verify)

EXAMPLES_DIR = os.path.join(os.path.dirname(__file__), "..", "..",
                            "examples", "ship-and-signal")
EXAMPLES_DIR = os.path.normpath(EXAMPLES_DIR)

# Claims run the interpreter running the tests: "python3" is not a command
# on every machine (native Windows has none by default).
PASS = [sys.executable, "-c", "print('ok')"]
FAIL = [sys.executable, "-c", "import sys; sys.exit(1)"]


def claims(*items):
    return [{"id": f"C-{n:02d}", "statement": f"claim {n}",
             "command": cmd} for n, cmd in enumerate(items, 1)]


def run_template(files, args):
    """Create files in a temp dir, run the template, return (code, out)."""
    with tempfile.TemporaryDirectory() as root:
        for rel, content in files.items():
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write(content if isinstance(content, str) else json.dumps(content))
        cmd = [sys.executable, TEMPLATE] + args
        proc = subprocess.run(cmd, capture_output=True, text=True, cwd=root)
        return proc.returncode, proc.stdout + proc.stderr


class TestLoadClaims(unittest.TestCase):
    def test_json_list_loads(self):
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "claims.json")
            with open(path, "w") as f:
                json.dump(claims(PASS, FAIL), f)
            loaded = verify.load_claims(path)
        self.assertEqual([c["id"] for c in loaded], ["C-01", "C-02"])

    def test_json_object_with_claims_key_loads(self):
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "claims.json")
            with open(path, "w") as f:
                json.dump({"claims": claims(PASS)}, f)
            self.assertEqual(len(verify.load_claims(path)), 1)

    def test_jsonl_loads(self):
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "claims.jsonl")
            with open(path, "w") as f:
                for c in claims(PASS, FAIL):
                    f.write(json.dumps(c) + "\n")
            self.assertEqual(len(verify.load_claims(path)), 2)

    def test_missing_file_raises(self):
        with self.assertRaises(ValueError) as ctx:
            verify.load_claims("/nonexistent/claims.json")
        self.assertIn("cannot read", str(ctx.exception))

    def test_zero_claims_raises(self):
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "claims.json")
            with open(path, "w") as f:
                json.dump([], f)
            with self.assertRaises(ValueError) as ctx:
                verify.load_claims(path)
        self.assertIn("zero claims", str(ctx.exception))

    def test_duplicate_id_raises(self):
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "claims.json")
            with open(path, "w") as f:
                json.dump([{"id": "C-01", "statement": "a", "command": PASS},
                           {"id": "C-01", "statement": "b", "command": PASS}], f)
            with self.assertRaises(ValueError) as ctx:
                verify.load_claims(path)
        self.assertIn("duplicate claim id", str(ctx.exception))

    def test_claim_missing_command_raises(self):
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "claims.json")
            with open(path, "w") as f:
                json.dump([{"id": "C-01", "statement": "no command"}], f)
            with self.assertRaises(ValueError) as ctx:
                verify.load_claims(path)
        self.assertIn("missing 'command'", str(ctx.exception))


class TestRunClaim(unittest.TestCase):
    def test_passing_command_passes(self):
        result = verify.run_claim(
            {"id": "C-01", "statement": "ok", "command": PASS}, 60, ".")
        self.assertTrue(result["passed"])

    def test_failing_exit_code_fails_with_reason(self):
        result = verify.run_claim(
            {"id": "C-01", "statement": "bad", "command": FAIL}, 60, ".")
        self.assertFalse(result["passed"])
        self.assertIn("exit 1", result["reason"])

    def test_contains_mismatch_fails(self):
        result = verify.run_claim(
            {"id": "C-01", "statement": "ok", "command": PASS,
             "contains": "not there"}, 60, ".")
        self.assertFalse(result["passed"])
        self.assertIn("did not contain", result["reason"])

    def test_contains_match_passes(self):
        result = verify.run_claim(
            {"id": "C-01", "statement": "ok", "command": PASS,
             "contains": "ok"}, 60, ".")
        self.assertTrue(result["passed"])

    def test_contains_match_in_stderr_passes(self):
        # python3 -m unittest writes its "OK" summary to stderr, not
        # stdout: a contains check that reads stdout alone would fail
        # a claim whose command is a passing test run.
        result = verify.run_claim(
            {"id": "C-01", "statement": "tests pass",
             "command": [sys.executable, "-c",
                         "import sys; sys.stderr.write('OK\\n')"],
             "contains": "OK"}, 60, ".")
        self.assertTrue(result["passed"])

    def test_string_command_is_split(self):
        result = verify.run_claim(
            {"id": "C-01", "statement": "ok",
             "command": shlex.quote(sys.executable) + " -c \"print('ok')\""}, 60, ".")
        self.assertTrue(result["passed"])

    def test_timeout_fails(self):
        result = verify.run_claim(
            {"id": "C-01", "statement": "slow",
             "command": [sys.executable, "-c", "import time; time.sleep(2)"]},
            0.2, ".")
        self.assertFalse(result["passed"])
        self.assertIn("timed out", result["reason"])

    def test_missing_command_fails_with_reason(self):
        result = verify.run_claim(
            {"id": "C-01", "statement": "gone",
             "command": ["no-such-binary-xyz"]}, 60, ".")
        self.assertFalse(result["passed"])
        self.assertIn("could not run command", result["reason"])


class TestVerifyCounting(unittest.TestCase):
    def test_counts_pass_and_fail(self):
        outcome = verify.verify(claims(PASS, FAIL, PASS), base_dir=".")
        self.assertEqual(outcome["passed"], 2)
        self.assertEqual(outcome["failed"], 1)
        self.assertEqual([r["passed"] for r in outcome["results"]],
                         [True, False, True])

    def test_all_pass(self):
        outcome = verify.verify(claims(PASS, PASS), base_dir=".")
        self.assertEqual(outcome["failed"], 0)

    def test_all_fail(self):
        outcome = verify.verify(claims(FAIL, FAIL), base_dir=".")
        self.assertEqual(outcome["passed"], 0)
        self.assertEqual(outcome["failed"], 2)


class TestMainExitCodes(unittest.TestCase):
    def test_all_pass_exits_zero(self):
        code, out = run_template(
            {"claims.json": claims(PASS, PASS)}, ["claims.json"])
        self.assertEqual(code, 0, out)
        self.assertIn("PASS C-01", out)
        self.assertIn("2 of 2 claims passed", out)

    def test_one_failure_exits_one(self):
        code, out = run_template(
            {"claims.json": claims(PASS, FAIL)}, ["claims.json"])
        self.assertEqual(code, 1, out)
        self.assertIn("FAIL C-02", out)
        self.assertIn("1 of 2 claims passed", out)

    def test_zero_claims_exits_two(self):
        code, out = run_template({"claims.json": []}, ["claims.json"])
        self.assertEqual(code, 2, out)
        self.assertIn("zero claims", out)

    def test_json_output_carries_counts(self):
        code, out = run_template(
            {"claims.json": claims(PASS, FAIL)},
            ["claims.json", "--json"])
        data = json.loads(out)
        self.assertEqual(code, 1, out)
        self.assertEqual(data["passed"], 1)
        self.assertEqual(data["failed"], 1)


class TestExampleFiles(unittest.TestCase):
    def test_template_has_no_hard_coded_project_claims(self):
        with open(TEMPLATE, encoding="utf-8") as f:
            source = f.read()
        self.assertNotIn("SovereignFin", source)
        self.assertNotIn("72 of 72", source)
        self.assertNotIn("Recall", source)


class TestShippedClaims(unittest.TestCase):
    def test_shipped_claims_pass_and_leave_no_pycache(self):
        with tempfile.TemporaryDirectory() as root:
            copy = os.path.join(root, "ship-and-signal")
            shutil.copytree(EXAMPLES_DIR, copy,
                            ignore=shutil.ignore_patterns("__pycache__"))
            claims_path = os.path.join(copy, "example-claims.json")
            with open(claims_path, encoding="utf-8") as f:
                text = f.read()
            # Run the claims with the interpreter running the tests, so
            # the compile claim runs wherever "python3" is not a command.
            with open(claims_path, "w", encoding="utf-8") as f:
                f.write(text.replace('"python3"', json.dumps(sys.executable)))
            proc = subprocess.run(
                [sys.executable, "verify-template.py", "example-claims.json"],
                capture_output=True, text=True, cwd=copy, timeout=120)
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            self.assertIn("3 of 3 claims passed", proc.stdout)
            self.assertFalse(os.path.exists(os.path.join(copy, "__pycache__")))


class TestWindowsSplit(unittest.TestCase):
    """A string command is split the way Windows programs read their
    command line: backslashes stay, quotes group and are removed."""

    CASES = [
        (r"""C:\Users\x\python.exe -c "print('ok')" """.strip(), [r"C:\Users\x\python.exe", "-c", "print('ok')"]),
        (r'"C:\Program Files\Python312\python.exe" script.py --name="a b"',
         [r"C:\Program Files\Python312\python.exe", "script.py", "--name=a b"]),
        (r'python -c "print(\"hi\")"', ["python", "-c", 'print("hi")']),
        ("python -c 'print(\"a b\")'", ["python", "-c", 'print("a b")']),
        (r'python tools\count.py --in "data\my file.csv"', ["python", r"tools\count.py", "--in", r"data\my file.csv"]),
        (r'python script.py --path="C:\data dir\x.csv" --flag', ["python", "script.py", r"--path=C:\data dir\x.csv", "--flag"]),
    ]

    def test_split_windows_cases(self):
        for command, want in self.CASES:
            with self.subTest(command=command):
                self.assertEqual(verify.split_windows(command), want)

    def test_run_claim_uses_the_windows_split_on_nt(self):
        seen = {}

        def fake_run(argv, **kwargs):
            seen["argv"] = argv
            return subprocess.CompletedProcess(argv, 0, "ok", "")

        real_os, real_run = verify.os, verify.subprocess.run
        fake_os = type("FakeOs", (), {"name": "nt", "path": os.path, "environ": os.environ})()
        verify.os, verify.subprocess.run = fake_os, fake_run
        try:
            verify.run_claim({"id": "C-01", "statement": "s", "command": self.CASES[1][0]}, 60, ".")
        finally:
            verify.os, verify.subprocess.run = real_os, real_run
        self.assertEqual(seen["argv"], self.CASES[1][1])

    def test_unclosed_quote_is_a_failed_claim_not_a_crash(self):
        result = verify.run_claim({"id": "C-01", "statement": "s", "command": 'python -c "print(1)'}, 60, ".")
        self.assertFalse(result["passed"])
        self.assertIn("split", result["reason"])

    def test_non_ascii_statement_prints_on_a_cp1252_console(self):
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "claims.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump([{"id": "C-01", "statement": "\u0627\u0644\u0639\u062f\u062f \U0001f4da", "command": PASS}], f)
            env = dict(os.environ, PYTHONIOENCODING="cp1252", PYTHONUTF8="0")
            proc = subprocess.run([sys.executable, TEMPLATE, path], capture_output=True, env=env, cwd=root)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertIn("\u0627\u0644\u0639\u062f\u062f", proc.stdout.decode("utf-8"))


if __name__ == "__main__":
    unittest.main()
