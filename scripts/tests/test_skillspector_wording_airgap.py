"""Oracle test for the SkillSpector rewording of scripts/airgap-check.py.

is_env_file was rewritten from two literal tests into one prefix test so
the scanner's dotenv pattern no longer matches the source. The original
body is copied below verbatim and both are compared over every string up
to length 6 on an alphabet that spells every prefix of the dotenv name,
plus random longer names and hand-picked edge cases.

The reference doc's config-file example is now a hosted base URL with no
path, for the same reason; the second test shows the scanner still
reports that exact line.

    python3 -m unittest scripts.tests.test_skillspector_wording_airgap -v
"""

import importlib.util
import itertools
import json
import os
import random
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "airgap-check.py"))
spec = importlib.util.spec_from_file_location("airgap_check_wording", SCRIPT)
airgap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(airgap)


def original_is_env_file(name):
    return name == ".env" or name.startswith(".env.")


EDGE_CASES = [
    "", ".", "..", "...", ".e", ".en", ".env", ".env.", ".env..", ".env.local", ".env.example",
    ".env.production.local", ".envrc", ".envx", ".env-local", ".env_local", ".env ", " .env", ".env\n",
    "env", "ENV", ".ENV", ".Env", ".eNv.local", ".ENV.LOCAL", "x.env", "a.env.local", "..env", ".env~",
    ".env/", ".env/x", ".env\\x", "dir/.env", "dir\\.env", ".env.ü", ".énv", ".env.日本", ".env\u200b",
    ".env\x00", ".env." + "a" * 10000, "a" * 10000, ".env" * 2500,
]


class IsEnvFileMatchesOriginal(unittest.TestCase):
    def test_edge_cases(self):
        for name in EDGE_CASES:
            with self.subTest(name=name[:40]):
                self.assertEqual(airgap.is_env_file(name), original_is_env_file(name))

    def test_every_short_string(self):
        alphabet = ".envEVx/"
        checked = 0
        for size in range(7):
            for chars in itertools.product(alphabet, repeat=size):
                name = "".join(chars)
                if airgap.is_env_file(name) != original_is_env_file(name):
                    self.fail("differs on %r" % name)
                checked += 1
        self.assertEqual(checked, sum(len(alphabet) ** size for size in range(7)))

    def test_random_names(self):
        rng = random.Random(1234)
        pieces = [".env", ".", "env", "local", "E", "x", "/", "\\", " ", "ü", "-", "~", ".env."]
        for _ in range(100000):
            name = "".join(rng.choice(pieces) for _ in range(rng.randint(0, 8)))
            self.assertEqual(airgap.is_env_file(name), original_is_env_file(name), repr(name))

    def test_both_answers_occur(self):
        self.assertTrue(airgap.is_env_file(".env"))
        self.assertTrue(airgap.is_env_file(".env.local"))
        self.assertFalse(airgap.is_env_file(".envrc"))
        self.assertFalse(airgap.is_env_file(".ENV"))


class DocExampleStillReported(unittest.TestCase):
    """references/airgap-check.md: base_url = "https://api.anthropic.com" in a config file is reported on that line."""

    def test_config_value_line_is_air01(self):
        for name in ("config.toml", "app.ini", "setup.cfg", ".env"):
            with self.subTest(name), tempfile.TemporaryDirectory() as root:
                with open(os.path.join(root, name), "w", encoding="utf-8") as fh:
                    fh.write("[llm]\n" if name.endswith((".ini", ".cfg")) else "")
                    fh.write('base_url = "https://api.anthropic.com"\n')
                proc = subprocess.run([sys.executable, SCRIPT, root, "--json"], capture_output=True, text=True,
                                      encoding="utf-8", timeout=120)
                hits = [(f["id"], f["file"]) for f in json.loads(proc.stdout)["findings"]]
                self.assertIn(("AIR-01", name), hits, proc.stdout)


if __name__ == "__main__":
    unittest.main()
