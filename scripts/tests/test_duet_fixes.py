"""Regression tests for the faults an external grader (Duet) named at 8f9f0e6.

Each test failed on that head and passes on the fix.
"""

import importlib.util
import os
import sys
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPTS = os.path.normpath(os.path.join(HERE, ".."))
ROOT = os.path.normpath(os.path.join(SCRIPTS, ".."))
sys.path.insert(0, HERE)
import script_runs  # noqa: E402


def load(name, filename):
    spec = importlib.util.spec_from_file_location(name, os.path.join(SCRIPTS, filename))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


audit = load("audit_vibecode_duet", "audit-vibecode.py")
AUDIT = os.path.join(SCRIPTS, "audit-vibecode.py")
CONCAT_SQL_JS = 'const q = "SELECT * FROM users WHERE id = " + userId;\n'


class TestVib04TokenFunctions(unittest.TestCase):
    def test_python_token_generators_beyond_choice_are_flagged(self):
        lines = {
            "choices": "token = ''.join(random.choices(string.ascii_letters, k=32))",
            "getrandbits": "session_id = random.getrandbits(64)",
            "randbytes": "reset_token = random.randbytes(16).hex()",
        }
        for label, line in lines.items():
            with self.subTest(label):
                found = audit.check_vib04("app.py", line + "\n")
                self.assertEqual([f[0] for f in found], [1])

    def test_secrets_module_is_not_flagged(self):
        self.assertEqual(audit.check_vib04("app.py", "token = secrets.token_hex(16)\n"), [])


class TestWaiverPathForms(unittest.TestCase):
    def severities(self, waiver_file):
        proc, data = script_runs.run_with_waiver(
            AUDIT, {"src/config.js": CONCAT_SQL_JS}, "VIB-03", waiver_file)
        return [f["severity"] for f in data["findings"] if f["id"] == "VIB-03"]

    def test_dot_slash_prefix_matches(self):
        self.assertEqual(self.severities("./src/config.js"), ["WAIVED"])

    def test_doubled_slash_matches(self):
        self.assertEqual(self.severities("src//config.js"), ["WAIVED"])

    def test_surrounding_spaces_match(self):
        self.assertEqual(self.severities(" src/config.js "), ["WAIVED"])

    def test_parent_escape_still_waives_nothing(self):
        self.assertEqual(self.severities("../src/config.js"), ["FAIL"])


harness = load("harness_audit_duet", "harness-audit.py")


class TestHar12TextPrompts(unittest.TestCase):
    def har12_files(self, files):
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            for rel, content in files.items():
                path = os.path.join(root, rel)
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w") as f:
                    f.write(content)
            return {f["file"].replace("\\", "/") for f in harness.audit(root) if f["id"] == "HAR-12"}

    def test_txt_system_prompt_is_found(self):
        self.assertEqual(self.har12_files({"system_prompt.txt": "You are helpful.\n"}), {"system_prompt.txt"})

    def test_txt_file_in_prompts_folder_is_found(self):
        self.assertEqual(self.har12_files({"prompts/triage.txt": "Triage.\n"}), {"prompts/triage.txt"})

    def test_unrelated_txt_file_is_not_a_prompt(self):
        self.assertEqual(self.har12_files({"notes.txt": "hello\n"}), set())


class TestAirgapCamelCaseOptIn(unittest.TestCase):
    def air05(self, name, text):
        import json
        import subprocess
        import tempfile
        with tempfile.TemporaryDirectory() as root:
            with open(os.path.join(root, name), "w") as f:
                f.write(text)
            proc = subprocess.run([sys.executable, os.path.join(SCRIPTS, "airgap-check.py"), root, "--json"],
                                  capture_output=True, text=True)
            return [f["id"] for f in json.loads(proc.stdout)["findings"]]

    def test_camel_case_opt_in_flag_in_python(self):
        ids = self.air05("app.py", (
            "import requests\n"
            "r = requests.post('http://localhost:11434/api/generate', json={})\n"
            "if cfg.allowHosted:\n"
            "    r2 = requests.get('https://api.anthropic.com/v1/messages')\n"))
        self.assertNotIn("AIR-05", ids)

    def test_camel_case_opt_in_flag_in_javascript(self):
        ids = self.air05("app.js", (
            "await fetch('http://localhost:11434/api/generate');\n"
            "if (config.useHosted) {\n"
            "  await fetch('https://api.anthropic.com/v1/messages');\n"
            "}\n"))
        self.assertNotIn("AIR-05", ids)

    def test_unguarded_hosted_call_still_fails_air05(self):
        ids = self.air05("app.js", (
            "await fetch('http://localhost:11434/api/generate');\n"
            "await fetch('https://api.anthropic.com/v1/messages');\n"))
        self.assertIn("AIR-05", ids)


if __name__ == "__main__":
    unittest.main()
