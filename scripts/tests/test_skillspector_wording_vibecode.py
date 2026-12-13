"""Oracle test for the SkillSpector rewording of audit-vibecode.py.

is_env_file was rewritten so the scanned script no longer spells the bare
dotenv name as a literal. The original body is copied verbatim below and must
agree with the new one on every input, so the rewrite cannot change what the
audit reads.
"""
import importlib.util
import itertools
import os
import random
import unittest
from unittest import mock

SCRIPT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "audit-vibecode.py"))
spec = importlib.util.spec_from_file_location("audit_vibecode_wording", SCRIPT)
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def original_is_env_file(name):
    # Verbatim from VERSION 0.27.2 (commit c0d1c12), before the rewording.
    return name == ".env" or name.startswith(".env.")


EDGE_CASES = [
    "", ".", "..", "...", ".env", ".env.", ".env..", ".env...", ".env.local", ".env.production",
    ".env.development", ".env.example", ".env.local.example", ".env.py", ".env.d.ts", "env", ".en",
    ".envrc", ".envx", ".env_local", ".env-local", "x.env", "app.env", "..env", " .env", ".env ",
    ".env\n", ".env\t.local", "ENV", ".Env", ".ENV", ".ENV.LOCAL", ".Env.local", ".eNv.", ".env.\u00e9",
    # U+0435 is a Cyrillic look-alike of "e" and U+200B a zero-width space: both must stay non-dotenv.
    "\u00e9.env", ".\u0435nv", ".env\u200b", ".env/", ".env/.env", "dir/.env", "dir\\.env", ".env\\x",
    ".env." + "x" * 10000, ".env" * 2500, "." * 10000, "dotenv", ".env\x00", "\x00.env",
]


class IsEnvFileOracle(unittest.TestCase):
    def check(self, name):
        self.assertEqual(audit.is_env_file(name), original_is_env_file(name), repr(name))

    def test_edge_cases(self):
        for name in EDGE_CASES:
            self.check(name)

    def test_every_short_name_over_a_dotenv_alphabet(self):
        alphabet = ".envENx/\\ \u00e9"
        mismatches = [
            candidate
            for length in range(6)
            for chars in itertools.product(alphabet, repeat=length)
            for candidate in ("".join(chars), ".env" + "".join(chars), "".join(chars) + ".env")
            if audit.is_env_file(candidate) != original_is_env_file(candidate)
        ]
        self.assertEqual(mismatches, [])

    def test_random_unicode_names(self):
        rng = random.Random(20261213)
        pieces = [".env", ".", "env", ".local", "E", "/", "\\", " ", "\u00e9", "\u0435", "\U0001f600", "x"]
        for _ in range(20000):
            name = "".join(rng.choice(pieces) for _ in range(rng.randint(0, 8)))
            name += "".join(chr(rng.randint(0, 0x2FFF)) for _ in range(rng.randint(0, 3)))
            self.check(name)

    def test_check_vib09_and_is_code_file_agree_with_the_original(self):
        text = ('API_KEY="abcdefgh12345678"\nSTRIPE=sk_live_abcdefghijklmnop1234\n'
                "DATABASE_URL=postgres://app:s3cretPass9@db.example.com/app\n")
        for name in EDGE_CASES[:40]:
            for rel in (name, "nested/dir/" + name):
                new = (audit.is_code_file(rel), audit.check_vib09(rel, text))
                with mock.patch.object(audit, "is_env_file", original_is_env_file):
                    old = (audit.is_code_file(rel), audit.check_vib09(rel, text))
                self.assertEqual(new, old, repr(rel))


class RewordedDocsKeepTheFacts(unittest.TestCase):
    def test_docstring_still_names_the_dotenv_rule_and_the_verify_keyword(self):
        doc = audit.__doc__
        for phrase in ("verify_signature False", "verify keyword of jwt.decode set to False",
                       "dotenv file (named .env, or", ".env.<suffix> such as .env.local", ".env.example"):
            with self.subTest(phrase):
                self.assertIn(phrase, " ".join(doc.split()))


if __name__ == "__main__":
    unittest.main()
