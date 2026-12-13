"""The database-design waiver example is a DB waiver that db-check accepts.

Antigravity's test of 0.27.2 found that database-design pointed at the shared
scripts/waivers.example.json, whose only entry is a vibecode-security VIB-02
waiver. The skill now names scripts/db-waivers.example.json; these tests show
that file is installed with the skill and waives the DB-02 finding of the
migration file it names.

    python -m unittest scripts.tests.test_db_waivers_example -v
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta

REPO_ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
EXAMPLE = os.path.join(REPO_ROOT, "scripts", "db-waivers.example.json")
DB_CHECK = os.path.join(REPO_ROOT, "scripts", "db-check.py")
# An index on a table this file does not create, so DB-02 fires; the BEGIN and
# COMMIT keep DB-07 quiet, so DB-02 is the only finding.
MIGRATION = "BEGIN;\nCREATE INDEX idx_orders_status ON orders (status);\nCOMMIT;\n"


def run(*args):
    return subprocess.run([sys.executable, *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", timeout=120)


def load_example():
    with open(EXAMPLE, encoding="utf-8") as fh:
        return json.load(fh)["waivers"]


class DbWaiverExample(unittest.TestCase):
    def test_every_entry_is_a_complete_db_waiver(self):
        waivers = load_example()
        self.assertTrue(waivers)
        for waiver in waivers:
            with self.subTest(waiver=waiver.get("id")):
                self.assertRegex(waiver["id"], r"^DB-\d\d$")
                for key in ("file", "owner", "reason"):
                    self.assertIsInstance(waiver[key], str)
                    self.assertTrue(waiver[key].strip(), key)
                self.assertNotIn("\\", waiver["file"])
                date.fromisoformat(waiver["expires"])

    def test_it_waives_the_db02_finding_of_the_file_it_names(self):
        waiver = load_example()[0]
        # The example's own expiry, or tomorrow once that has passed: this checks
        # that its id and file match a real finding, not the calendar.
        tomorrow = (date.today() + timedelta(days=1)).isoformat()
        waiver = dict(waiver, expires=max(waiver["expires"], tomorrow))
        with tempfile.TemporaryDirectory() as tmp:
            migrations = os.path.join(tmp, "migrations")
            os.makedirs(migrations)
            with open(os.path.join(migrations, waiver["file"]), "w", encoding="utf-8", newline="\n") as fh:
                fh.write(MIGRATION)
            waivers_file = os.path.join(tmp, "waivers.json")
            with open(waivers_file, "w", encoding="utf-8") as fh:
                json.dump({"waivers": [waiver]}, fh)
            bare = run(DB_CHECK, "--strict", migrations)
            waived = run(DB_CHECK, "--strict", "--waivers", waivers_file, migrations)
        self.assertEqual(bare.returncode, 1, bare.stdout + bare.stderr)
        self.assertRegex(bare.stdout, r"WARN\s+%s\s+%s:" % (waiver["id"], waiver["file"]))
        self.assertEqual(waived.returncode, 0, waived.stdout + waived.stderr)
        self.assertRegex(waived.stdout, r"WAIVED\s+%s\s+%s:" % (waiver["id"], waiver["file"]))

    def test_the_skill_names_it_and_the_installer_copies_it(self):
        with open(os.path.join(REPO_ROOT, "database-design", "SKILL.md"), encoding="utf-8") as fh:
            self.assertIn("${CLAUDE_SKILL_DIR}/scripts/db-waivers.example.json", fh.read())
        with tempfile.TemporaryDirectory() as tmp:
            target = os.path.join(tmp, "skills")
            proc = run(os.path.join(REPO_ROOT, "install.py"), "--target", target, "--skills", "database-design")
            self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
            installed = os.path.join(target, "database-design", "scripts", "db-waivers.example.json")
            with open(installed, encoding="utf-8") as fh, open(EXAMPLE, encoding="utf-8") as src:
                self.assertEqual(fh.read(), src.read())


if __name__ == "__main__":
    unittest.main()
