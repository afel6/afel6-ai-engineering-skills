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

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import script_runs  # noqa: E402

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


DROP_SQL = "BEGIN;\nALTER TABLE orders DROP COLUMN legacy_code;\nCOMMIT;\n"


def scan_with_waiver(files, waiver_file):
    return script_runs.run_with_waiver(SCRIPT, files, "DB-01", waiver_file)


def severities(data):
    return [f["severity"] for f in data["findings"] if f["id"] == "DB-01"]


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
    def db06(self, sql):
        code, out = run_scan({"0001.sql": sql})
        return code, out, "DB-06" in findings_of(out)

    def test_add_value_alone_inside_transaction_safe(self):
        _, _, flagged = self.db06(
            "BEGIN;\nALTER TYPE order_status ADD VALUE 'shipped';\nCOMMIT;\n")
        self.assertFalse(flagged)

    def test_add_value_then_use_in_same_transaction_flagged(self):
        code, out, flagged = self.db06(
            "BEGIN;\nALTER TYPE order_status ADD VALUE 'shipped';\n"
            "UPDATE orders SET status = 'shipped';\nCOMMIT;\n")
        self.assertTrue(flagged)
        self.assertEqual(code, 0)  # WARN alone does not fail
        self.assertIn(":3", out)  # reported on the line of the use

    def test_add_value_if_not_exists_then_use_flagged(self):
        _, _, flagged = self.db06(
            "BEGIN;\nALTER TYPE order_status ADD VALUE IF NOT EXISTS 'shipped';\n"
            "ALTER TABLE orders ALTER COLUMN status SET DEFAULT 'shipped';\nCOMMIT;\n")
        self.assertTrue(flagged)

    def test_use_in_later_transaction_safe(self):
        _, _, flagged = self.db06(
            "BEGIN;\nALTER TYPE order_status ADD VALUE 'shipped';\nCOMMIT;\n"
            "BEGIN;\nUPDATE orders SET status = 'shipped';\nCOMMIT;\n")
        self.assertFalse(flagged)

    def test_use_after_commit_outside_transaction_safe(self):
        _, _, flagged = self.db06(
            "BEGIN;\nALTER TYPE order_status ADD VALUE 'shipped';\nCOMMIT;\n"
            "UPDATE orders SET status = 'shipped';\n")
        self.assertFalse(flagged)

    def test_add_value_without_transaction_then_use_safe(self):
        _, _, flagged = self.db06(
            "ALTER TYPE order_status ADD VALUE 'shipped';\n"
            "UPDATE orders SET status = 'shipped';\n")
        self.assertFalse(flagged)

    def test_different_literal_in_same_transaction_safe(self):
        _, _, flagged = self.db06(
            "BEGIN;\nALTER TYPE order_status ADD VALUE 'shipped';\n"
            "UPDATE orders SET status = 'pending';\nCOMMIT;\n")
        self.assertFalse(flagged)

    def test_ignore_comment_suppresses_add_value_use(self):
        _, _, flagged = self.db06(
            "BEGIN;\nALTER TYPE order_status ADD VALUE 'shipped';\n"
            "UPDATE orders SET status = 'shipped'; -- db-check: ignore DB-06\nCOMMIT;\n")
        self.assertFalse(flagged)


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

    def test_add_value_without_wrapper_warned(self):
        # ADD VALUE may run inside a transaction, so a file holding it is
        # not exempt from the wrapper warning.
        code, out = run_scan({
            "0001.sql": "ALTER TYPE order_status ADD VALUE 'shipped';\n",
        })
        self.assertIn("DB-07", findings_of(out))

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

    def test_finding_path_in_subfolder_uses_forward_slash(self):
        _, out = run_scan({"migrations/0001_init.sql": DROP_SQL}, args=["--json"])
        files = [f["file"] for f in json.loads(out)["findings"]]
        self.assertEqual(files, ["migrations/0001_init.sql"])

    def test_waiver_file_must_equal_path_not_be_a_substring(self):
        proc, data = scan_with_waiver({"src/admin/userdb.sql": DROP_SQL}, "db.sql")
        self.assertEqual(severities(data), ["FAIL"])
        self.assertEqual(proc.returncode, 1)

    def test_waiver_file_with_backslashes_matches_forward_slash_path(self):
        proc, data = scan_with_waiver(
            {"migrations/0001_init.sql": DROP_SQL}, "migrations\\0001_init.sql")
        self.assertEqual(severities(data), ["WAIVED"])
        self.assertEqual(proc.returncode, 0)

    def test_waiver_file_equal_to_relative_path_waives(self):
        proc, data = scan_with_waiver(
            {"migrations/0001_init.sql": DROP_SQL}, "migrations/0001_init.sql")
        self.assertEqual(severities(data), ["WAIVED"])

    def test_malformed_waivers_file_is_one_line_error_naming_waivers(self):
        bad_files = {
            "top level array": [],
            "waivers is a string": {"waivers": "none"},
            "not UTF-8": b"\xff\xfe{",
        }
        for label, content in bad_files.items():
            with self.subTest(label):
                proc, _ = script_runs.run_with_waivers_file(
                    SCRIPT, {"0001.sql": DROP_SQL}, content)
                self.assertEqual(proc.returncode, 2, proc.stderr)
                lines = script_runs.stderr_lines(proc)
                self.assertEqual(len(lines), 1, proc.stderr)
                self.assertIn("waivers", lines[0])
                self.assertNotIn("Traceback", proc.stderr)

    def test_waiver_with_empty_file_is_skipped_with_warning(self):
        proc, data = scan_with_waiver({"0001.sql": DROP_SQL}, "")
        self.assertEqual(severities(data), ["FAIL"])
        self.assertIn("warning", proc.stderr.lower())
        self.assertNotIn("Traceback", proc.stderr)

    def test_waiver_with_non_string_file_is_skipped_with_warning(self):
        proc, data = scan_with_waiver({"0001.sql": DROP_SQL}, 5)
        self.assertEqual(severities(data), ["FAIL"])
        self.assertIn("warning", proc.stderr.lower())
        self.assertNotIn("Traceback", proc.stderr)

    def test_no_sql_files_is_not_a_pass(self):
        # Round 5: a folder with no .sql file checked nothing, so it
        # exits 2 (input could not be used) instead of passing.
        code, out = run_scan({"README.md": "nothing to see here\n"})
        self.assertEqual(code, 2)
        self.assertEqual(out.strip(), "")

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
