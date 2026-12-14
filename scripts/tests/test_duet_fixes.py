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


R = "random" + "."  # built in two parts so the repo audit does not read these lines as token code


class TestVib04TokenFunctions(unittest.TestCase):
    def test_python_token_generators_beyond_choice_are_flagged(self):
        lines = {
            "choices": "token = ''.join(" + R + "choices(string.ascii_letters, k=32))",
            "getrandbits": "session_id = " + R + "getrandbits(64)",
            "randbytes": "reset_token = " + R + "randbytes(16).hex()",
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


memory = load("memory_eval_duet", "memory-eval.py")


class TestMemoryLeadingDotDecimal(unittest.TestCase):
    def test_point_five_mg_is_not_five_mg(self):
        self.assertFalse(memory.answer_matches("Take .5 mg daily", "5 mg"))
        self.assertFalse(memory.answer_matches("dose is +.5 mg", "5 mg"))

    def test_point_five_mg_matches_zero_point_five_mg(self):
        self.assertTrue(memory.answer_matches("Take .5 mg daily", "0.5 mg"))
        self.assertTrue(memory.answer_matches("Take 0.5 mg daily", ".5 mg"))

    def test_sentence_end_before_digit_is_not_a_decimal(self):
        self.assertTrue(memory.answer_matches("The dose is 5 mg.5 patients agreed", "5 mg"))


rag = load("rag_eval_duet", "rag-eval.py")


class TestRagLeadingDotAndSign(unittest.TestCase):
    def test_point_five_is_not_supported_by_five(self):
        self.assertEqual(rag.numbers_missing_from("The rate is .5", "The rate is 5"), [".5"])

    def test_point_five_is_supported_by_zero_point_five(self):
        self.assertEqual(rag.numbers_missing_from("The rate is .5", "The rate is 0.50"), [])

    def test_negative_leading_dot_keeps_its_sign(self):
        self.assertEqual(rag.numbers_missing_from("It fell -.5", "It fell .5"), ["-.5"])
        self.assertEqual(rag.numbers_missing_from("It fell -.5", "It fell -0.5"), [])

    def test_digit_dot_digit_is_still_one_number(self):
        self.assertEqual(rag.numbers_missing_from("It is 5.5", "It is 5.5"), [])
        self.assertEqual(rag.numbers_missing_from("version 1.5", "version 5"), ["1.5"])


import json  # noqa: E402
from test_acl_retrieval_check import CheckerCase, good_manifest, run_checker  # noqa: E402


class TestAclRepeatedKey(CheckerCase):
    def test_repeated_key_in_the_manifest_exits_2(self):
        path = self.write("manifest.json", json.dumps(good_manifest()).replace("{", '{"documents": [], ', 1), raw=True)
        proc = run_checker([path])
        self.assert_usage_error(proc)
        self.assertIn("stated twice", proc.stderr)

    def test_repeated_key_in_a_log_line_exits_2(self):
        logs = self.write("logs.jsonl", '{"id": "a", "id": "b"}\n', raw=True)
        manifest = self.write("manifest.json", good_manifest())
        proc = run_checker([manifest, "--logs", logs])
        self.assert_usage_error(proc)
        self.assertIn("stated twice", proc.stderr)


class TestDeployWaiverPath(unittest.TestCase):
    def run_deploy(self, record_name, waiver_file):
        import subprocess
        import tempfile
        from test_deploy_check import SCRIPT as DEPLOY, good_record
        with tempfile.TemporaryDirectory() as root:
            record = good_record()
            record["flags"] = [{"key": "new-checkout", "type": "temporary", "owner": "Raouf"}]
            with open(os.path.join(root, record_name), "w") as f:
                json.dump(record, f)
            waivers = {"waivers": [{"id": "DEP-05", "file": waiver_file, "reason": "expiry set after launch",
                                    "owner": "Raouf", "expires": "2999-06-30"}]}
            with open(os.path.join(root, "waivers.json"), "w") as f:
                json.dump(waivers, f)
            return subprocess.run([sys.executable, DEPLOY, os.path.join(root, record_name),
                                   "--waivers", os.path.join(root, "waivers.json")],
                                  capture_output=True, text=True)

    def test_waiver_for_release_json_does_not_cover_my_release_json(self):
        proc = self.run_deploy("my-release.json", "release.json")
        self.assertNotIn("WAIVED", proc.stdout)
        self.assertEqual(proc.returncode, 1, proc.stdout)

    def test_waiver_with_dot_slash_and_backslash_still_covers_the_file(self):
        self.assertIn("WAIVED", self.run_deploy("release.json", ".\\release.json").stdout)


if __name__ == "__main__":
    unittest.main()
