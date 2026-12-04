"""Regression tests for scripts/db-check.py.

Each test builds a small throwaway migrations directory in a temp dir,
runs the checker, and checks the findings. Run from the repo root:

    python3 -m unittest discover -s scripts/tests -v

The suite proves what the scanner catches and what it deliberately does
not catch — a scanner that cannot show its own false positives and false
negatives cannot be trusted as a CI gate.
"""

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "db-check.py")
SCRIPT = os.path.normpath(SCRIPT)

spec = importlib.util.spec_from_file_location("db_check", SCRIPT)
db_check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(db_check)


def run_scan(files, args=None):
    """Create a migrations dir from {relative path: content}, run the scan, return (code, out)."""
    with tempfile.TemporaryDirectory() as root:
        for rel, content in files.items():
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write(content)
        cmd = [sys.executable, SCRIPT, root] + (args or [])
        proc = subprocess.run(cmd, capture_output=True, text=True)
        return proc.returncode, proc.stdout


def findings_of(out):
    """Return the set of check IDs present as FAIL/WARN findings in text output."""
    found = set()
    for line in out.splitlines():
        if not line.startswith(("FAIL", "WARN")):
            continue
        for cid in db_check.CHECKS:
            if f"  {cid}  " in line:
                found.add(cid)
    return found


class TestDropColumnTable(unittest.TestCase):
    def test_drop_column_flagged(self):
        code, out = run_scan({
            "0001.sql": "BEGIN;\nALTER TABLE orders DROP COLUMN legacy_code;\nCOMMIT;\n",
        })
        self.assertEqual(code, 1)
        self.assertIn("DB-01", findings_of(out))

    def test_drop_table_flagged(self):
        code, out = run_scan({
            "0001.sql": "BEGIN;\nDROP TABLE old_audit;\nCOMMIT;\n",
        })
        self.assertEqual(code, 1)
        self.assertIn("DB-01", findings_of(out))

    def test_drop_in_string_literal_not_flagged(self):
        code, out = run_scan({
            "0001.sql": "BEGIN;\nINSERT INTO notes (body) VALUES ('never DROP TABLE users');\nCOMMIT;\n",
        })
        self.assertNotIn("DB-01", findings_of(out))

    def test_drop_in_comment_not_flagged(self):
        code, out = run_scan({
            "0001.sql": "BEGIN;\n-- TODO: DROP COLUMN legacy_code once the old code is gone\nALTER TABLE orders ADD COLUMN note TEXT;\nCOMMIT;\n",
        })
        self.assertNotIn("DB-01", findings_of(out))

    def test_ignore_comment_suppresses(self):
        code, out = run_scan({
            "0001.sql": "BEGIN;\nALTER TABLE orders DROP COLUMN legacy_code; -- db-check: ignore DB-01\nCOMMIT;\n",
        })
        self.assertNotIn("DB-01", findings_of(out))


class TestCreateIndex(unittest.TestCase):
    def test_plain_create_index_warned(self):
        code, out = run_scan({
            "0001.sql": "BEGIN;\nCREATE INDEX idx_orders_customer ON orders (customer_id);\nCOMMIT;\n",
        })
        self.assertEqual(code, 0)  # WARN alone does not fail without --strict
        self.assertIn("DB-02", findings_of(out))

    def test_plain_create_unique_index_warned(self):
        code, out = run_scan({
            "0001.sql": "BEGIN;\nCREATE UNIQUE INDEX idx_users_email ON users (email);\nCOMMIT;\n",
        })
        self.assertIn("DB-02", findings_of(out))

    def test_concurrently_not_flagged_for_db02(self):
        code, out = run_scan({
            "0001.sql": "CREATE INDEX CONCURRENTLY idx_orders_customer ON orders (customer_id);\n",
        })
        self.assertNotIn("DB-02", findings_of(out))
        self.assertNotIn("DB-05", findings_of(out))

    def test_concurrently_standalone_file_fully_clean(self):
        # A file holding only a statement that cannot run in a transaction
        # must not be flagged for having no transaction wrapper either.
        code, out = run_scan({
            "0001.sql": "CREATE INDEX CONCURRENTLY idx_orders_customer ON orders (customer_id);\n",
        })
        self.assertEqual(code, 0)
        self.assertEqual(findings_of(out), set())

    def test_concurrently_inside_transaction_flagged(self):
        code, out = run_scan({
            "0001.sql": "BEGIN;\nCREATE INDEX CONCURRENTLY idx_orders_customer ON orders (customer_id);\nCOMMIT;\n",
        })
        self.assertIn("DB-05", findings_of(out))
        self.assertNotIn("DB-02", findings_of(out))


class TestAlterColumnType(unittest.TestCase):
    def test_alter_column_type_flagged(self):
        code, out = run_scan({
            "0001.sql": "BEGIN;\nALTER TABLE orders ALTER COLUMN total TYPE NUMERIC(12, 2);\nCOMMIT;\n",
        })
        self.assertEqual(code, 1)
        self.assertIn("DB-03", findings_of(out))

    def test_set_data_type_flagged(self):
        code, out = run_scan({
            "0001.sql": "BEGIN;\nALTER TABLE orders ALTER COLUMN total SET DATA TYPE NUMERIC(12, 2);\nCOMMIT;\n",
        })
        self.assertIn("DB-03", findings_of(out))

    def test_alter_column_default_not_flagged(self):
        code, out = run_scan({
            "0001.sql": "BEGIN;\nALTER TABLE orders ALTER COLUMN status SET DEFAULT 'pending';\nCOMMIT;\n",
        })
        self.assertNotIn("DB-03", findings_of(out))


class TestAddColumnNotNull(unittest.TestCase):
    def test_not_null_without_default_flagged(self):
        code, out = run_scan({
            "0001.sql": "BEGIN;\nALTER TABLE orders ADD COLUMN status TEXT NOT NULL;\nCOMMIT;\n",
        })
        self.assertEqual(code, 1)
        self.assertIn("DB-04", findings_of(out))

    def test_not_null_with_default_safe(self):
        code, out = run_scan({
            "0001.sql": "BEGIN;\nALTER TABLE orders ADD COLUMN status TEXT NOT NULL DEFAULT 'pending';\nCOMMIT;\n",
        })
        self.assertNotIn("DB-04", findings_of(out))

    def test_nullable_add_column_safe(self):
        code, out = run_scan({
            "0001.sql": "BEGIN;\nALTER TABLE orders ADD COLUMN note TEXT;\nCOMMIT;\n",
        })
        self.assertNotIn("DB-04", findings_of(out))


class TestTransactionBlockStatements(unittest.TestCase):
    def test_add_value_inside_transaction_flagged(self):
        code, out = run_scan({
            "0001.sql": "BEGIN;\nALTER TYPE order_status ADD VALUE 'shipped';\nCOMMIT;\n",
        })
        self.assertIn("DB-06", findings_of(out))

    def test_add_value_without_transaction_safe(self):
        code, out = run_scan({
            "0001.sql": "ALTER TYPE order_status ADD VALUE 'shipped';\n",
        })
        self.assertNotIn("DB-06", findings_of(out))


class TestTransactionWrapper(unittest.TestCase):
    def test_no_wrapper_warned(self):
        code, out = run_scan({
            "0001.sql": "ALTER TABLE orders ADD COLUMN note TEXT;\n",
        })
        self.assertIn("DB-07", findings_of(out))

    def test_with_begin_safe(self):
        code, out = run_scan({
            "0001.sql": "BEGIN;\nALTER TABLE orders ADD COLUMN note TEXT;\nCOMMIT;\n",
        })
        self.assertNotIn("DB-07", findings_of(out))

    def test_no_ddl_no_warning(self):
        code, out = run_scan({
            "0001.sql": "-- just a comment\nSELECT 1;\n",
        })
        self.assertNotIn("DB-07", findings_of(out))


class TestForeignKey(unittest.TestCase):
    def test_fk_without_not_valid_flagged(self):
        code, out = run_scan({
            "0001.sql": "BEGIN;\nALTER TABLE orders ADD CONSTRAINT fk_orders_customer FOREIGN KEY (customer_id) REFERENCES customers (id);\nCOMMIT;\n",
        })
        self.assertIn("DB-08", findings_of(out))

    def test_fk_not_valid_safe(self):
        code, out = run_scan({
            "0001.sql": "BEGIN;\nALTER TABLE orders ADD CONSTRAINT fk_orders_customer FOREIGN KEY (customer_id) REFERENCES customers (id) NOT VALID;\nCOMMIT;\n",
        })
        self.assertNotIn("DB-08", findings_of(out))


class TestSafeMigration(unittest.TestCase):
    def test_safe_migration_passes(self):
        code, out = run_scan({
            "0001.sql": (
                "BEGIN;\n"
                "ALTER TABLE orders ADD COLUMN note TEXT;\n"
                "ALTER TABLE orders ADD COLUMN status TEXT NOT NULL DEFAULT 'pending';\n"
                "COMMIT;\n"
            ),
        })
        self.assertEqual(code, 0)
        self.assertEqual(findings_of(out), set())

    def test_strict_makes_warnings_fail(self):
        _, out = run_scan({
            "0001.sql": "BEGIN;\nCREATE INDEX idx_orders_customer ON orders (customer_id);\nCOMMIT;\n",
        })
        self.assertEqual(findings_of(out), {"DB-02"})
        code, _ = run_scan({
            "0001.sql": "BEGIN;\nCREATE INDEX idx_orders_customer ON orders (customer_id);\nCOMMIT;\n",
        }, args=["--strict"])
        self.assertEqual(code, 1)


class TestJsonAndWaivers(unittest.TestCase):
    def test_json_output_shape(self):
        _, out = run_scan({
            "0001.sql": "BEGIN;\nALTER TABLE orders DROP COLUMN legacy_code;\nCOMMIT;\n",
        }, args=["--json"])
        data = json.loads(out)
        self.assertEqual(data["failed"], 1)
        self.assertEqual(len(data["findings"]), 1)
        entry = data["findings"][0]
        self.assertEqual(entry["id"], "DB-01")
        self.assertEqual(entry["severity"], "FAIL")
        self.assertEqual(entry["file"], "0001.sql")
        self.assertEqual(entry["line"], 2)
        for key in ("message", "evidence", "remediation"):
            self.assertIn(key, entry)
            self.assertTrue(entry[key])

    def test_waiver_suppresses_failure(self):
        with tempfile.TemporaryDirectory() as root:
            mig = os.path.join(root, "migrations")
            os.makedirs(mig)
            with open(os.path.join(mig, "0001.sql"), "w") as f:
                f.write("BEGIN;\nALTER TABLE orders DROP COLUMN legacy_code;\nCOMMIT;\n")
            waiver_path = os.path.join(root, "waivers.json")
            with open(waiver_path, "w") as f:
                json.dump({"waivers": [{"id": "DB-01", "file": "0001.sql",
                                        "reason": "deprecated two releases ago, confirmed unused",
                                        "owner": "Raouf", "expires": "2099-01-01"}]}, f)
            proc = subprocess.run(
                [sys.executable, SCRIPT, mig, "--waivers", waiver_path],
                capture_output=True, text=True,
            )
            self.assertEqual(proc.returncode, 0)
            self.assertIn("WAIVED", proc.stdout)

    def test_no_sql_files_passes(self):
        code, out = run_scan({"README.md": "nothing to see here\n"})
        self.assertEqual(code, 0)
        self.assertEqual(findings_of(out), set())

    def test_single_file_argument(self):
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "0001.sql")
            with open(path, "w") as f:
                f.write("BEGIN;\nALTER TABLE orders DROP COLUMN legacy_code;\nCOMMIT;\n")
            proc = subprocess.run(
                [sys.executable, SCRIPT, path], capture_output=True, text=True
            )
            self.assertEqual(proc.returncode, 1)
            self.assertIn("DB-01", findings_of(proc.stdout))


class TestStatementSplitting(unittest.TestCase):
    def test_dollar_quoted_body_not_split(self):
        code, out = run_scan({
            "0001.sql": (
                "BEGIN;\n"
                "CREATE OR REPLACE FUNCTION log_note() RETURNS trigger AS $$\n"
                "BEGIN\n"
                "  RAISE NOTICE 'a; b';\n"
                "  RETURN NEW;\n"
                "END;\n"
                "$$ LANGUAGE plpgsql;\n"
                "COMMIT;\n"
            ),
        })
        self.assertEqual(code, 0)
        self.assertNotIn("DB-01", findings_of(out))

    def test_multiline_statement_line_number(self):
        _, out = run_scan({
            "0001.sql": (
                "BEGIN;\n"
                "ALTER TABLE orders\n"
                "  DROP COLUMN legacy_code;\n"
                "COMMIT;\n"
            ),
        }, args=["--json"])
        data = json.loads(out)
        self.assertEqual(data["findings"][0]["line"], 2)


class TestSelfTest(unittest.TestCase):
    def test_self_test_passes(self):
        proc = subprocess.run(
            [sys.executable, SCRIPT, "--self-test"],
            capture_output=True, text=True,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout)
        self.assertIn("DB-S1", proc.stdout)
        self.assertIn("DB-S2", proc.stdout)


if __name__ == "__main__":
    unittest.main()
