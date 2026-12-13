"""P97 grader g2: db-check.py must not let quoted text hide a statement.

An E'' string escapes a quote with a backslash (E'it\\'s'), and a
string may hold '--' or '/*'. Before this fix both made the lexer treat
the rest of the file as one string or comment, so a DROP TABLE after
them passed with exit 0.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "db-check.py"


def scan(sql):
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "0042_seed.sql").write_text(sql, encoding="utf-8")
        r = subprocess.run([sys.executable, str(SCRIPT), d, "--json"], capture_output=True,
                           text=True, encoding="utf-8")
        ids = {f["id"] for f in json.loads(r.stdout)["findings"] if f.get("severity") in ("FAIL", "WARN")}
        return r.returncode, ids


class QuotedTextHidesNothing(unittest.TestCase):
    def test_drop_after_e_string_with_escaped_quote(self):
        code, ids = scan("BEGIN;\nINSERT INTO notes VALUES (E'it\\'s fine');\nDROP TABLE readings;\nCOMMIT;\n")
        self.assertEqual(code, 1)
        self.assertIn("DB-01", ids)

    def test_drop_after_string_holding_double_dash(self):
        code, ids = scan("BEGIN;\nINSERT INTO notes VALUES ('-- separator --'); DROP TABLE readings;\nCOMMIT;\n")
        self.assertEqual(code, 1)
        self.assertIn("DB-01", ids)

    def test_drop_after_string_holding_block_comment_opener(self):
        code, ids = scan("BEGIN;\nINSERT INTO notes VALUES ('glob /*.csv');\nDROP TABLE readings;\nCOMMIT;\n")
        self.assertEqual(code, 1)
        self.assertIn("DB-01", ids)

    def test_plain_string_with_backslash_still_closes(self):
        # Outside an E'' string a backslash is an ordinary character.
        code, ids = scan("BEGIN;\nINSERT INTO paths VALUES ('C:\\data\\');\nDROP TABLE readings;\nCOMMIT;\n")
        self.assertIn("DB-01", ids)

    def test_words_inside_strings_and_comments_stay_clean(self):
        code, ids = scan("BEGIN;\nCOMMENT ON TABLE readings IS E'never DROP TABLE this\\'s data -- ok';\n"
                         "-- DROP TABLE readings;\nALTER TABLE readings ADD COLUMN note text;\nCOMMIT;\n")
        self.assertEqual((code, ids), (0, set()))


if __name__ == "__main__":
    unittest.main()
