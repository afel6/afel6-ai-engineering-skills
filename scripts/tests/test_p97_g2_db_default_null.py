"""P97 grader g2: DB-04 must treat DEFAULT NULL as no default.

ADD COLUMN ... NOT NULL DEFAULT NULL fails on a table with rows exactly
like NOT NULL with no DEFAULT; before this fix the word DEFAULT alone
excused it.
"""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "db-check.py"


def ids_for(stmt):
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "0043_add.sql").write_text(f"BEGIN;\n{stmt}\nCOMMIT;\n", encoding="utf-8")
        r = subprocess.run([sys.executable, str(SCRIPT), d, "--json"], capture_output=True,
                           text=True, encoding="utf-8")
        return {f["id"] for f in json.loads(r.stdout)["findings"] if f.get("severity") == "FAIL"}


class DefaultNullIsNoDefault(unittest.TestCase):
    def test_default_null_fails(self):
        self.assertIn("DB-04", ids_for("ALTER TABLE readings ADD COLUMN rev int NOT NULL DEFAULT NULL;"))

    def test_default_null_cast_fails(self):
        self.assertIn("DB-04", ids_for("ALTER TABLE readings ADD COLUMN rev int DEFAULT NULL::int NOT NULL;"))

    def test_default_parenthesised_null_fails(self):
        self.assertIn("DB-04", ids_for("ALTER TABLE readings ADD rev int NOT NULL DEFAULT (NULL);"))

    def test_real_defaults_still_pass(self):
        for stmt in ("ALTER TABLE readings ADD COLUMN rev int NOT NULL DEFAULT 0;",
                     "ALTER TABLE readings ADD COLUMN label text NOT NULL DEFAULT 'NULL';",
                     "ALTER TABLE readings ADD COLUMN nullable_flag boolean NOT NULL DEFAULT false;"):
            self.assertNotIn("DB-04", ids_for(stmt), stmt)


if __name__ == "__main__":
    unittest.main()
