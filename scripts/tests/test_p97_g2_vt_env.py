"""P97 grader g2: verify-template.py must see a restating program behind
env. Before this fix ["env", "echo", "total 60"] passed as a claim,
though echo only restates the number."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[2] / "examples" / "ship-and-signal" / "verify-template.py"


def verify(command):
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "claims.json"
        p.write_text(json.dumps([{"id": "B-01", "statement": "stock adds up", "command": command}]), encoding="utf-8")
        r = subprocess.run([sys.executable, str(SCRIPT), str(p)], capture_output=True, text=True, encoding="utf-8")
        return r.returncode, r.stdout + r.stderr


class RestatingBehindEnv(unittest.TestCase):
    def test_env_echo_list(self):
        code, out = verify(["env", "echo", "loaves 60"])
        self.assertEqual(code, 1, out)
        self.assertIn("only prints or returns", out)

    def test_env_with_assignment_and_option_then_true(self):
        code, out = verify(["/usr/bin/env", "-i", "LANG=C", "true"])
        self.assertEqual(code, 1, out)
        self.assertIn("only prints or returns", out)

    def test_env_running_python_is_not_refused(self):
        code, out = verify(["env", "LANG=C", "{python}", "-c", "assert 12 + 30 + 18 == 60"])
        self.assertNotIn("only prints or returns", out)


if __name__ == "__main__":
    unittest.main()
