"""Max test, wave 2, grader W2: regression tests for db-check.py,
deploy-check.py and cost-check.py.

Every test runs the script as a subprocess in a temp folder with
PYTHONIOENCODING=utf-8, standard library only, no network. A class
named ...Guard holds tests that were already green before the fix
they sit beside; every other test failed on the tree before this patch.

Run from the repo root:

    python3 -m unittest scripts/tests/test_max_w2.py -v
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))
REPO = os.path.normpath(os.path.join(SCRIPTS, ".."))


def run(script, files, args, env=None):
    """Write {relative path: str or bytes} into a temp folder, run the
    script there, return (exit code, stdout, stderr)."""
    with tempfile.TemporaryDirectory() as root:
        for rel, content in files.items():
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            if isinstance(content, bytes):
                with open(path, "wb") as f:
                    f.write(content)
            else:
                with open(path, "w", encoding="utf-8", newline="") as f:
                    f.write(content if isinstance(content, str) else json.dumps(content))
        full_env = dict(os.environ, PYTHONIOENCODING="utf-8")
        full_env.update(env or {})
        proc = subprocess.run([sys.executable, os.path.join(SCRIPTS, script), *args],
                              capture_output=True, cwd=root, env=full_env, timeout=120)
        return (proc.returncode, proc.stdout.decode("utf-8", "replace"),
                proc.stderr.decode("utf-8", "replace"))


def no_traceback(test, rc, err):
    test.assertIn(rc, (0, 1, 2), err)
    test.assertNotIn("Traceback", err)


def read(rel):
    with open(os.path.join(REPO, rel), "r", encoding="utf-8") as f:
        return f.read()


# ------------------------------------------------------------------ db-check

def db(files, args=("--strict",)):
    return run("db-check.py", files, ["migrations", *args])


def tx(body):
    return "BEGIN;\n" + body.strip() + "\nCOMMIT;\n"


def lines_for(out, check_id):
    return [ln for ln in out.splitlines() if re.match(r"(FAIL|WARN)\s+" + check_id + r"\b", ln)]


USERS = "CREATE TABLE users (\n    id bigint PRIMARY KEY,\n    email text NOT NULL UNIQUE\n);\n"


class DbMissingForeignKey(unittest.TestCase):
    """DB-14: a column named after a table the scanned migrations create
    (user_id beside a users table) with no REFERENCES and no FOREIGN KEY
    is a pointer the database does not check."""

    def test_same_file_pointer_without_reference(self):
        rc, out, err = db({"migrations/0001_init.sql": tx(
            USERS + "CREATE TABLE orders (\n    id bigint PRIMARY KEY,\n"
            "    user_id bigint NOT NULL,\n    total_cents bigint NOT NULL\n);")})
        hits = lines_for(out, "DB-14")
        self.assertEqual(len(hits), 1, out + err)
        self.assertIn("0001_init.sql:8", hits[0])
        self.assertIn("orders.user_id", hits[0])
        self.assertIn("users", hits[0])
        self.assertEqual(rc, 1, out + err)

    def test_default_mode_warns_and_exits_zero(self):
        rc, out, err = db({"migrations/0001_init.sql": tx(
            USERS + "CREATE TABLE orders (id bigint PRIMARY KEY, user_id bigint NOT NULL);")}, args=())
        self.assertEqual(len(lines_for(out, "DB-14")), 1, out + err)
        self.assertTrue(lines_for(out, "DB-14")[0].startswith("WARN"), out)
        self.assertEqual(rc, 0, out + err)

    def test_pointer_to_a_table_from_an_earlier_file(self):
        rc, out, err = db({
            "migrations/0001_products.sql": tx("CREATE TABLE products (id bigint PRIMARY KEY, sku text NOT NULL);"),
            "migrations/0002_stock.sql": tx("CREATE TABLE stock_moves (\n    id bigint PRIMARY KEY,\n"
                                            "    product_id bigint NOT NULL,\n    qty integer NOT NULL\n);"),
        })
        hits = lines_for(out, "DB-14")
        self.assertEqual(len(hits), 1, out + err)
        self.assertIn("0002_stock.sql:4", hits[0])
        self.assertEqual(rc, 1, out + err)

    def test_plural_forms_es_and_ies(self):
        rc, out, err = db({"migrations/0001_init.sql": tx(
            "CREATE TABLE categories (id bigint PRIMARY KEY);\n"
            "CREATE TABLE boxes (id bigint PRIMARY KEY);\n"
            "CREATE TABLE items (id bigint PRIMARY KEY, category_id bigint, box_id bigint);")})
        self.assertEqual(len(lines_for(out, "DB-14")), 2, out + err)

    def test_added_column_without_reference(self):
        rc, out, err = db({
            "migrations/0001_init.sql": tx(USERS + "CREATE TABLE notes (id bigint PRIMARY KEY, body text);"),
            "migrations/0002_owner.sql": tx("ALTER TABLE notes ADD COLUMN user_id bigint;"),
        })
        hits = lines_for(out, "DB-14")
        self.assertEqual(len(hits), 1, out + err)
        self.assertIn("0002_owner.sql:2", hits[0])

    def test_json_names_the_check(self):
        rc, out, err = db({"migrations/0001_init.sql": tx(
            USERS + "CREATE TABLE orders (id bigint PRIMARY KEY, user_id bigint NOT NULL);")},
            args=("--json",))
        data = json.loads(out)
        hits = [f for f in data["findings"] if f["id"] == "DB-14"]
        self.assertEqual(len(hits), 1, out)
        self.assertEqual(hits[0]["severity"], "WARN")
        self.assertTrue(hits[0]["remediation"], hits[0])

    def test_waiver_file_covers_it(self):
        rc, out, err = db({
            "migrations/0001_init.sql": tx(
                USERS + "CREATE TABLE orders (id bigint PRIMARY KEY, user_id bigint NOT NULL);"),
            "waivers.json": {"waivers": [{"id": "DB-14", "file": "0001_init.sql", "owner": "Raouf",
                                          "reason": "orders is range partitioned; the pointer is checked in the app",
                                          "expires": "2099-01-01"}]},
        }, args=("--strict", "--waivers", "waivers.json"))
        self.assertEqual(lines_for(out, "DB-14"), [], out + err)
        self.assertIn("WAIVED  DB-14", out)
        self.assertEqual(rc, 0, out + err)


class DbMissingForeignKeyGuard(unittest.TestCase):
    """DB-14 must stay quiet on schemas that are right. These were green
    before the rule existed and must stay green with it."""

    def clean(self, files):
        rc, out, err = db(files)
        self.assertEqual(lines_for(out, "DB-14"), [], out + err)
        self.assertEqual(rc, 0, out + err)

    def test_inline_references(self):
        self.clean({"migrations/0001_init.sql": tx(
            USERS + "CREATE TABLE orders (id bigint PRIMARY KEY, user_id bigint NOT NULL REFERENCES users (id));")})

    def test_table_level_foreign_key(self):
        self.clean({"migrations/0001_init.sql": tx(
            USERS + "CREATE TABLE orders (\n    id bigint PRIMARY KEY,\n    user_id bigint NOT NULL,\n"
            "    CONSTRAINT orders_user_fk FOREIGN KEY (user_id) REFERENCES users (id)\n);")})

    def test_foreign_key_added_later_in_the_dump_style(self):
        rc, out, err = db({"migrations/schema.sql": tx(
            USERS + "CREATE TABLE orders (id bigint PRIMARY KEY, user_id bigint NOT NULL);\n"
            "ALTER TABLE ONLY orders\n    ADD CONSTRAINT orders_user_fk FOREIGN KEY (user_id) REFERENCES users(id);")})
        self.assertEqual(lines_for(out, "DB-14"), [], out + err)

    def test_foreign_key_added_by_a_later_file(self):
        self.clean({
            "migrations/0001_init.sql": tx(
                USERS + "CREATE TABLE orders (id bigint PRIMARY KEY, user_id bigint NOT NULL);"),
            "migrations/0002_fk.sql": tx(
                "ALTER TABLE orders ADD CONSTRAINT orders_user_fk FOREIGN KEY (user_id) "
                "REFERENCES users (id) NOT VALID;"),
        })

    def test_polymorphic_and_external_ids_are_not_pointers_to_a_scanned_table(self):
        # The shape of the web app's audit_log: entity_id points at a row of
        # whatever table entity_type names, so it cannot carry a foreign key.
        self.clean({"migrations/0001_init.sql": tx(
            USERS + "CREATE TABLE audit_log (\n    id bigint PRIMARY KEY,\n"
            "    user_id bigint REFERENCES users (id) ON DELETE SET NULL,\n"
            "    entity_type text NOT NULL,\n    entity_id bigint,\n"
            "    request_id text,\n    stripe_customer_id text\n);")})

    def test_own_key_named_after_the_table(self):
        self.clean({"migrations/0001_init.sql": tx(
            "CREATE TABLE accounts (\n    account_id bigint PRIMARY KEY,\n    name text NOT NULL\n);")})

    def test_ignore_comment_with_the_reason(self):
        self.clean({"migrations/0001_init.sql": tx(
            USERS + "CREATE TABLE events (\n    id bigint PRIMARY KEY,\n"
            "    user_id bigint NOT NULL -- db-check: ignore DB-14 (append-only firehose, rows outlive users)\n);")})

    def test_temporary_table(self):
        self.clean({"migrations/0001_init.sql": tx(
            USERS + "CREATE TEMP TABLE staging_rows (user_id bigint, email text);")})


class DbWholeTableWriteWithSubqueryWhere(unittest.TestCase):
    """DB-13: a WHERE inside a subquery does not limit the rows the
    outer UPDATE or DELETE touches."""

    def test_update_whose_only_where_is_in_a_subquery(self):
        rc, out, err = db({"migrations/0007_backfill.sql": tx(
            "UPDATE accounts SET plan = (SELECT name FROM plans WHERE plans.is_default);")})
        self.assertEqual(len(lines_for(out, "DB-13")), 1, out + err)
        self.assertEqual(rc, 1, out + err)

    def test_delete_using_a_subquery_with_where(self):
        rc, out, err = db({"migrations/0007_purge.sql": tx(
            "DELETE FROM sessions USING (SELECT id FROM users WHERE disabled) AS gone;")})
        self.assertEqual(len(lines_for(out, "DB-13")), 1, out + err)


class DbWholeTableWriteGuard(unittest.TestCase):
    def test_outer_where_with_a_subquery_stays_clean(self):
        rc, out, err = db({"migrations/0007_backfill.sql": tx(
            "UPDATE accounts SET plan = (SELECT name FROM plans WHERE plans.is_default)\n"
            "WHERE plan IS NULL AND id IN (SELECT account_id FROM trial_accounts);\n"
            "DELETE FROM sessions WHERE user_id IN (SELECT id FROM users WHERE disabled);")})
        self.assertEqual(lines_for(out, "DB-13"), [], out + err)
        self.assertEqual(rc, 0, out + err)


class DbSameFileFalseAlarms(unittest.TestCase):
    """A table, or a materialized view, that the same file creates has no
    rows to lose, no readers and no traffic: three rules flagged it."""

    def test_drop_of_a_staging_table_the_file_created(self):
        rc, out, err = db({"migrations/0009_import.sql": tx(
            "CREATE TABLE import_staging (sku text, qty integer);\n"
            "INSERT INTO import_staging VALUES ('a', 1);\n"
            "INSERT INTO stock (sku, qty) SELECT sku, qty FROM import_staging;\n"
            "DROP TABLE import_staging;")})
        self.assertEqual(lines_for(out, "DB-01"), [], out + err)
        self.assertEqual(rc, 0, out + err)

    def test_drop_of_a_temp_table_the_file_created(self):
        rc, out, err = db({"migrations/0009_import.sql": tx(
            "CREATE TEMPORARY TABLE scratch (id bigint);\nDROP TABLE IF EXISTS scratch;")})
        self.assertEqual(lines_for(out, "DB-01"), [], out + err)
        self.assertEqual(rc, 0, out + err)

    def test_unique_index_on_a_materialized_view_the_file_created(self):
        rc, out, err = db({"migrations/0010_daily_totals.sql": tx(
            "CREATE MATERIALIZED VIEW daily_totals AS\n"
            "    SELECT day, sum(total_cents) AS total_cents FROM orders GROUP BY day;\n"
            "CREATE UNIQUE INDEX daily_totals_day_idx ON daily_totals (day);")})
        self.assertEqual(lines_for(out, "DB-02"), [], out + err)
        self.assertEqual(rc, 0, out + err)

    def test_foreign_key_added_to_a_table_the_file_created(self):
        rc, out, err = db({"migrations/schema.sql": tx(
            "CREATE TABLE teams (id bigint PRIMARY KEY);\n"
            "CREATE TABLE members (id bigint PRIMARY KEY, team_id bigint NOT NULL);\n"
            "ALTER TABLE ONLY members\n"
            "    ADD CONSTRAINT members_team_fk FOREIGN KEY (team_id) REFERENCES teams(id);")})
        self.assertEqual(lines_for(out, "DB-08"), [], out + err)
        self.assertEqual(rc, 0, out + err)


class DbSameFileGuard(unittest.TestCase):
    """The same three rules must still fire on a table the file did not
    create, and on a table made with IF NOT EXISTS (it may already hold rows)."""

    def test_drop_of_an_existing_table_still_fails(self):
        rc, out, err = db({"migrations/0009_swap.sql": tx(
            "CREATE TABLE users_new (id bigint PRIMARY KEY);\nDROP TABLE users;")})
        self.assertEqual(len(lines_for(out, "DB-01")), 1, out + err)
        self.assertEqual(rc, 1, out + err)

    def test_drop_after_create_if_not_exists_still_fails(self):
        rc, out, err = db({"migrations/0009_reset.sql": tx(
            "CREATE TABLE IF NOT EXISTS ledger (id bigint PRIMARY KEY);\nDROP TABLE ledger;")})
        self.assertEqual(len(lines_for(out, "DB-01")), 1, out + err)
        self.assertEqual(rc, 1, out + err)

    def test_drop_of_two_tables_one_of_them_old_still_fails(self):
        rc, out, err = db({"migrations/0009_two.sql": tx(
            "CREATE TABLE scratch (id bigint);\nDROP TABLE scratch, invoices;")})
        self.assertEqual(len(lines_for(out, "DB-01")), 1, out + err)

    def test_index_on_an_existing_materialized_view_still_warns(self):
        rc, out, err = db({"migrations/0011_idx.sql": tx(
            "CREATE UNIQUE INDEX daily_totals_day_idx ON daily_totals (day);")})
        self.assertEqual(len(lines_for(out, "DB-02")), 1, out + err)

    def test_foreign_key_on_an_existing_table_still_warns(self):
        rc, out, err = db({"migrations/0012_fk.sql": tx(
            "ALTER TABLE members ADD CONSTRAINT members_team_fk FOREIGN KEY (team_id) REFERENCES teams(id);")})
        self.assertEqual(len(lines_for(out, "DB-08")), 1, out + err)


class DbJsonRemediation(unittest.TestCase):
    """--json: DB-09 to DB-13 put the fix inside 'message' and left
    'remediation' empty, unlike DB-01 to DB-08."""

    def test_lock_rule_findings_carry_a_remediation(self):
        rc, out, err = db({"migrations/0005_locks.sql": tx(
            "ALTER TABLE orders RENAME COLUMN total TO total_cents;\n"
            "ALTER TABLE orders ALTER COLUMN note SET NOT NULL;\n"
            "REINDEX TABLE orders;\nVACUUM FULL orders;\nDELETE FROM carts;\nTRUNCATE audit_rows;")},
            args=("--json",))
        data = json.loads(out)
        ids = sorted({f["id"] for f in data["findings"]})
        self.assertEqual(ids, ["DB-01", "DB-09", "DB-10", "DB-11", "DB-12", "DB-13"], out)
        for f in data["findings"]:
            self.assertTrue(f["remediation"], f)
            self.assertNotIn(f["remediation"], f["message"], f)


class DbDocsAgreeWithCode(unittest.TestCase):
    """The skill's own files name every check id the script can print."""

    def ids_in_script(self):
        rc, out, err = db({"migrations/0001.sql": tx("ALTER TABLE t ADD COLUMN c text;")}, args=())
        return sorted(set(re.findall(r"^(?:PASS|WARN|FAIL)\s+(DB-\d+)", out, re.MULTILINE)))

    def test_skill_and_reference_name_the_full_range(self):
        ids = self.ids_in_script()
        self.assertEqual(ids[0], "DB-01")
        last = ids[-1]
        self.assertEqual(last, "DB-14", ids)
        skill = read("database-design/SKILL.md")
        ref = read("database-design/references/db-check.md")
        self.assertIn("DB-01 to " + last, skill)
        self.assertNotIn("DB-01 to DB-13", skill)
        for cid in ids:
            self.assertIn(cid, ref, cid + " is not in references/db-check.md")
            self.assertIn(cid, read("scripts/db-check.py").split('"""')[1], cid + " is not in the docstring")

    def test_skill_says_what_schema_quality_the_script_reads(self):
        skill = read("database-design/SKILL.md")
        self.assertIn("DB-14", skill)
        self.assertIn("does not check that a foreign key column has an index", skill)
        self.assertNotIn("says so in its title", skill)
        self.assertIn("SQLite", skill)


# -------------------------------------------------------------- deploy-check

def release(**canary):
    c = {"steps": [5, 25, 50, 100], "promote_error_rate": 0.001, "rollback_error_rate": 0.005,
         "min_requests_per_step": 30000, "thresholds_registered_at": "2026-12-01T08:00:00Z",
         "deploy_started_at": "2026-12-01T09:00:00Z"}
    c.update(canary)
    return {"version": "api@4.2.0", "rollback_plan": {"mechanism": "helm rollback api 41", "target_revision": 41},
            "canary": c, "migration": {"has_migration": False}, "flags": [],
            "freeze": {"in_freeze": False, "exception": None}}


class DeployHugeMinimumSample(unittest.TestCase):
    """A whole number too large for a float crashed the minimum-sample
    warning with OverflowError (exit 3). Wave 1 added that warning."""

    def test_400_digit_minimum_sample_does_not_crash(self):
        text = json.dumps(release()).replace("30000", "1" + "0" * 400)
        rc, out, err = run("deploy-check.py", {"release.json": text}, ["release.json"])
        no_traceback(self, rc, err)
        self.assertNotIn("internal error", err)
        self.assertEqual(rc, 0, out + err)


class DeployMinimumSampleGuard(unittest.TestCase):
    def test_too_small_sample_still_warns(self):
        rc, out, err = run("deploy-check.py", {"release.json": release(min_requests_per_step=100)},
                           ["release.json", "--strict"])
        self.assertIn("too small to show the rollback threshold", out)
        self.assertEqual(rc, 1, out + err)

    def test_sample_exactly_at_one_expected_failure_is_clean(self):
        rc, out, err = run("deploy-check.py", {"release.json": release(min_requests_per_step=200)},
                           ["release.json", "--strict"])
        self.assertNotIn("too small", out)
        self.assertEqual(rc, 0, out + err)


# ---------------------------------------------------------------- cost-check

PRICES = {"input_per_1k": 2.0, "output_per_1k": 8.0, "cached_input_per_1k": 0.2, "cache_write_per_1k": 2.5}
ROW = {"task": "triage", "model": "hosted-large", "input_tokens": 3000, "output_tokens": 600, "cost": 10.8}


class CostBadPriceTable(unittest.TestCase):
    """A price table the script cannot use as written is refused with
    exit 2, never used in part."""

    def test_negative_price_is_refused(self):
        row = dict(ROW, cost=-1.2)
        rc, out, err = run("cost-check.py", {"costs.json": [row]},
                           ["costs.json", "--prices", json.dumps(dict(PRICES, input_per_1k=-2.0))])
        self.assertEqual(rc, 2, out + err)
        self.assertIn("bad prices", err)
        self.assertIn("input_per_1k", err)
        self.assertEqual(len(err.strip().splitlines()), 1, err)

    def test_misspelt_price_key_is_refused_by_name(self):
        # input_per_1K is not input_per_1k: before the fix the stated price
        # was dropped and the default 1.0 was used without a word.
        prices = {"input_per_1K": 2.0, "output_per_1k": 8.0}
        rc, out, err = run("cost-check.py", {"costs.json": [dict(ROW, cost=7.8)]},
                           ["costs.json", "--prices", json.dumps(prices)])
        self.assertEqual(rc, 2, out + err)
        self.assertIn("bad prices", err)
        self.assertIn("input_per_1K", err)
        self.assertIn("input_per_1k", err)

    def test_unknown_key_in_a_prices_file_is_refused(self):
        rc, out, err = run("cost-check.py",
                           {"costs.json": [ROW], "prices.json": dict(PRICES, batch_discount=0.5)},
                           ["costs.json", "--prices-file", "prices.json"])
        self.assertEqual(rc, 2, out + err)
        self.assertIn("batch_discount", err)

    def test_true_is_not_a_price(self):
        rc, out, err = run("cost-check.py", {"costs.json": [ROW]},
                           ["costs.json", "--prices", json.dumps(dict(PRICES, output_per_1k=True))])
        self.assertEqual(rc, 2, out + err)
        self.assertIn("output_per_1k", err)


class CostPriceTableGuard(unittest.TestCase):
    def test_all_six_known_keys_are_accepted(self):
        prices = dict(PRICES, local_input_per_1k=0.1, local_output_per_1k=0.1)
        rc, out, err = run("cost-check.py", {"costs.json": [ROW]},
                           ["costs.json", "--strict", "--prices", json.dumps(prices)])
        self.assertEqual(rc, 0, out + err)

    def test_zero_price_is_accepted(self):
        prices = dict(PRICES, cached_input_per_1k=0)
        rc, out, err = run("cost-check.py", {"costs.json": [ROW]},
                           ["costs.json", "--strict", "--prices", json.dumps(prices)])
        self.assertEqual(rc, 0, out + err)

    def test_skill_names_the_price_keys(self):
        skill = read("token-economics-and-caching/SKILL.md")
        doc = read("scripts/cost-check.py").split('"""')[1]
        for key in ("input_per_1k", "output_per_1k", "cached_input_per_1k", "cache_write_per_1k",
                    "local_input_per_1k", "local_output_per_1k"):
            self.assertIn(key, skill + doc, key)


# ----------------------------------------------------- the same key twice

def twice(obj, key, second):
    """The JSON text of obj with key written a second time at the end."""
    return json.dumps(obj)[:-1] + ", " + json.dumps(key) + ": " + json.dumps(second) + "}"


MANIFEST = {
    "pipeline": "orders-nightly", "run_id": "orders-2026-12-10-a1", "code_version": "git:4be2a90",
    "schema_version": 7, "source_snapshot": "s3://raw/orders/2026-12-10#etag=9f2c",
    "window_start": "2026-12-10T00:00:00Z", "window_end": "2026-12-11T00:00:00Z",
    "rows_read": 1000, "rows_written": 1000, "rows_deduped": 0, "rows_quarantined": 0,
    "row_count_tolerance": 0.0, "status": "success",
    "checks": [{"name": "order_id_unique", "status": "pass", "rows_checked": 1000, "failures": 0, "threshold": 0}],
}
LOADTEST = {"tool": "locust, constant_throughput", "scenario": "checkout", "duration_s": 900,
            "requests": 270000, "errors": 81, "p50_ms": 142.0, "p99_ms": 2400.0, "p999_ms": 3900.0,
            "mean_ms": 171.3, "thresholds": {"p99_ms_max": 800, "max_error_rate": 0.001}}


class DuplicateKeyIsRefused(unittest.TestCase):
    """A JSON reader keeps the last of two equal keys without a word, so a
    record could state a failing value and a passing value and pass."""

    def test_deploy_record_with_two_freeze_sections(self):
        record = release()
        record["freeze"] = {"in_freeze": True, "exception": None}
        text = twice(record, "freeze", {"in_freeze": False, "exception": None})
        rc, out, err = run("deploy-check.py", {"release.json": text}, ["release.json"])
        no_traceback(self, rc, err)
        self.assertNotEqual(rc, 0, out + err)
        self.assertIn("duplicate key", out + err)
        self.assertIn("freeze", out + err)

    def test_loadtest_result_with_a_second_looser_thresholds_object(self):
        text = twice(LOADTEST, "thresholds", {"p99_ms_max": 5000, "max_error_rate": 0.5})
        rc, out, err = run("loadtest-check.py", {"results.json": text}, ["results.json"])
        no_traceback(self, rc, err)
        self.assertNotEqual(rc, 0, out + err)
        self.assertIn("duplicate key", out + err)
        self.assertIn("thresholds", out + err)

    def test_pipeline_manifest_with_two_statuses(self):
        text = twice(dict(MANIFEST, status="failed"), "status", "success")
        rc, out, err = run("pipeline-check.py", {"manifest.json": text}, ["manifest.json"])
        no_traceback(self, rc, err)
        self.assertNotEqual(rc, 0, out + err)
        self.assertIn("duplicate key", out + err)
        self.assertIn("status", out + err)

    def test_cost_row_with_two_costs(self):
        text = "[" + twice(dict(ROW, cost=99.0), "cost", 10.8) + "]"
        rc, out, err = run("cost-check.py", {"costs.json": text},
                           ["costs.json", "--prices", json.dumps(PRICES)])
        no_traceback(self, rc, err)
        self.assertNotEqual(rc, 0, out + err)
        self.assertIn("duplicate key", out + err)
        self.assertIn("cost", out + err)


class DuplicateKeyGuard(unittest.TestCase):
    """The same key in two different objects is ordinary JSON."""

    def test_same_key_in_sibling_objects_is_fine(self):
        rc, out, err = run("pipeline-check.py", {"manifest.json": dict(MANIFEST, checks=[
            {"name": "a", "status": "pass", "rows_checked": 1000, "failures": 0, "threshold": 0},
            {"name": "b", "status": "pass", "rows_checked": 1000, "failures": 0, "threshold": 0}])},
            ["manifest.json", "--strict"])
        self.assertEqual(rc, 0, out + err)
        rc, out, err = run("cost-check.py", {"costs.json": [ROW, ROW]},
                           ["costs.json", "--strict", "--prices", json.dumps(PRICES)])
        self.assertEqual(rc, 0, out + err)
        rc, out, err = run("deploy-check.py", {"release.json": release()}, ["release.json", "--strict"])
        self.assertEqual(rc, 0, out + err)
        rc, out, err = run("loadtest-check.py", {"results.json": dict(LOADTEST, p99_ms=688.0, p999_ms=1410.0)},
                           ["results.json", "--strict"])
        self.assertEqual(rc, 0, out + err)


# ------------------------------------------------- skill docs name the code

SKILL_OF = {"pipeline-check.py": ("data-pipelines", "PIP"), "db-check.py": ("database-design", "DB"),
            "deploy-check.py": ("safe-deployment", "DEP"), "loadtest-check.py": ("load-testing", "LOAD"),
            "cost-check.py": ("token-economics-and-caching", "COST")}


def skill_docs(skill):
    text = ""
    for folder, _, names in os.walk(os.path.join(REPO, skill)):
        for name in sorted(names):
            if name.endswith(".md"):
                with open(os.path.join(folder, name), "r", encoding="utf-8") as f:
                    text += f.read() + "\n"
    return text


class SkillDocsNameEveryIdAndFlag(unittest.TestCase):
    """Every check id a script can print and every flag it takes is named
    in the skill's own SKILL.md or references, so a reader who sees
    'FAIL  LOAD-05' can look it up without opening the script."""

    def test_every_check_id_is_in_the_skill_docs(self):
        missing = []
        for script, (skill, prefix) in sorted(SKILL_OF.items()):
            code = read("scripts/" + script)
            ids = sorted(set(re.findall(r'"(%s-S?\d+)"' % prefix, code)))
            self.assertTrue(ids, script)
            docs = skill_docs(skill)
            missing += [f"{skill}: {cid}" for cid in ids if not re.search(r"\b%s\b" % re.escape(cid), docs)]
        self.assertEqual(missing, [])

    def test_every_flag_is_in_the_skill_docs(self):
        missing = []
        for script, (skill, _) in sorted(SKILL_OF.items()):
            flags = sorted(set(re.findall(r'add_argument\(\s*"(--[a-z-]+)"', read("scripts/" + script))))
            self.assertTrue(flags, script)
            docs = skill_docs(skill)
            missing += [f"{skill}: {flag}" for flag in flags if not re.search(r"(?<![\w-])%s(?![\w-])" % flag, docs)]
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
