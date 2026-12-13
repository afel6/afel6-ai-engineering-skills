"""Max test, wave 1, group gB: regression tests for cost-check.py,
deploy-check.py, db-check.py, pipeline-check.py and loadtest-check.py.

Every test runs the script as a subprocess in a temp folder with
PYTHONIOENCODING=utf-8, standard library only, no network. A class
named ...Guard holds tests that were already green before the fix
they sit beside; every other test failed on the tree before this patch.

Run from the repo root:

    python3 -m unittest scripts/tests/test_max_gB.py -v
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = os.path.normpath(os.path.join(os.path.dirname(__file__), ".."))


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


DEEP_JSON = "[" * 10000 + "]" * 10000


# ---------------------------------------------------------------- cost-check

PRICES = {"input_per_1k": 0.003, "output_per_1k": 0.015,
          "cached_input_per_1k": 0.0003, "cache_write_per_1k": 0.00375}


def cost_row(inp=2000, out=400, model="claude-sonnet", task="reply", **extra):
    cached = extra.get("cached_input_tokens", 0)
    written = extra.get("cache_write_tokens", 0)
    cost = ((inp - cached - written) * 0.003 + cached * 0.0003
            + written * 0.00375 + out * 0.015) / 1000.0
    row = {"task": task, "model": model, "input_tokens": inp, "output_tokens": out, "cost": cost}
    row.update(extra)
    return row


def cost(files, args):
    return run("cost-check.py", files, [*args, "--prices", json.dumps(PRICES)])


class CostEmptyLogIsNotAPass(unittest.TestCase):
    """A log with no rows checked nothing, so it cannot exit 0."""

    def test_empty_list_fails(self):
        rc, out, err = cost({"costs.json": "[]"}, ["costs.json"])
        self.assertEqual(rc, 1, out + err)
        self.assertIn("COST-05", out)
        self.assertIn("no rows", out)

    def test_empty_rows_object_fails(self):
        rc, out, err = cost({"costs.json": {"rows": []}}, ["costs.json"])
        self.assertEqual(rc, 1, out + err)
        self.assertIn("no rows", out)

    def test_empty_list_fails_in_json_mode_too(self):
        rc, out, err = cost({"costs.json": "[]"}, ["costs.json", "--json"])
        self.assertEqual(rc, 1, out + err)
        data = json.loads(out)
        self.assertEqual(data["rows_checked"], 0)
        self.assertGreaterEqual(data["failed"], 1)

    def test_one_empty_log_in_a_folder_fails_the_run(self):
        rc, out, err = cost({"logs/a.json": [cost_row()], "logs/b.json": "[]"}, ["logs"])
        self.assertEqual(rc, 1, out + err)
        self.assertIn("b.json", out)

    def test_empty_after_log_blocks_the_savings_verdict(self):
        rc, out, err = cost({"before.json": [cost_row()], "after.json": "[]"},
                            ["--before", "before.json", "--after", "after.json"])
        self.assertEqual(rc, 1, out + err)
        self.assertIn("COST-04", out)
        self.assertNotIn("Savings:", out)


class CostUnverifiableRowsAreNotAPass(unittest.TestCase):
    """A single-log audit that had to skip a row gives no pass: a wrong
    row could hide behind a malformed value (a cost written '$0.01')."""

    def test_dollar_string_costs_fail_the_audit(self):
        rows = [dict(cost_row(), cost="$0.0120") for _ in range(5)]
        rc, out, err = cost({"costs.json": rows}, ["costs.json"])
        self.assertEqual(rc, 1, out + err)
        self.assertIn("incomplete coverage", out)
        self.assertIn("5 of 5", out)

    def test_one_skipped_row_among_good_rows_fails_the_audit(self):
        rows = [cost_row() for _ in range(9)] + [dict(cost_row(), cost="$0.0001")]
        rc, out, err = cost({"costs.json": rows}, ["costs.json"])
        self.assertEqual(rc, 1, out + err)
        self.assertIn("1 of 10", out)
        self.assertIn("COST-05", out)

    def test_nan_cost_fails_the_audit(self):
        raw = "[" + json.dumps(cost_row()).replace(json.dumps(cost_row()["cost"]), "NaN") + "]"
        rc, out, err = cost({"costs.json": raw}, ["costs.json"])
        self.assertEqual(rc, 1, out + err)
        self.assertIn("not a finite number", out)

    def test_infinity_cost_among_good_rows_fails_the_audit(self):
        bad = json.dumps(cost_row()).replace(json.dumps(cost_row()["cost"]), "Infinity")
        raw = "[" + json.dumps(cost_row()) + "," + bad + "]"
        rc, out, err = cost({"costs.json": raw}, ["costs.json"])
        self.assertEqual(rc, 1, out + err)
        self.assertIn("1 of 2", out)

    def test_json_counts_the_coverage_failure(self):
        rows = [cost_row(), {"task": "x", "model": "m"}]
        rc, out, err = cost({"costs.json": rows}, ["costs.json", "--json"])
        self.assertEqual(rc, 1, out + err)
        data = json.loads(out)
        self.assertEqual((data["rows_checked"], data["rows_skipped"]), (1, 1))
        self.assertGreaterEqual(data["failed"], 1)


class CostLocalNameRule(unittest.TestCase):
    """'local' or 'ollama' must be a whole part of the model name, not
    any run of letters inside it."""

    def test_hosted_model_named_localization_is_priced_as_hosted(self):
        rows = [cost_row(model="ft:gpt-6-astra:acme:localization-v2") for _ in range(4)]
        rc, out, err = cost({"costs.json": rows}, ["costs.json"])
        self.assertEqual(rc, 0, out + err)

    def test_hosted_model_named_localized_logged_at_zero_fails(self):
        rows = [dict(cost_row(model="acme-localized-gpt"), cost=0.0) for _ in range(4)]
        rc, out, err = cost({"costs.json": rows}, ["costs.json"])
        self.assertEqual(rc, 1, out + err)
        self.assertIn("COST-01", out)

    def test_report_names_the_models_priced_at_the_local_rate(self):
        rows = [dict(cost_row(model="ollama/llama3.3"), cost=0.0), cost_row()]
        rc, out, err = cost({"costs.json": rows}, ["costs.json"])
        self.assertEqual(rc, 0, out + err)
        self.assertIn("Priced at the local rate", out)
        self.assertIn("ollama/llama3.3", out)


class CostLocalNameRuleGuard(unittest.TestCase):
    def test_usual_local_names_are_still_priced_at_the_local_rate(self):
        for model in ("ollama/llama3.3", "local-llama", "llama3:local", "LOCAL_gpu-1", "vllm.local"):
            with self.subTest(model=model):
                rows = [dict(cost_row(model=model), cost=0.0)]
                rc, out, err = cost({"costs.json": rows}, ["costs.json"])
                self.assertEqual(rc, 0, out + err)


class CostDecimalsInAComparison(unittest.TestCase):
    """--cost-decimals was read for a single log and ignored for
    --before/--after, so an honest rounded pair could not be compared."""

    def pair(self, factor=1.0):
        before = [cost_row(inp=1000 + 37 * i, out=100 + 3 * i) for i in range(40)]
        after = [cost_row(inp=1000 + 37 * i, out=100 + 3 * i,
                          cached_input_tokens=600 if i % 5 else 0,
                          cache_write_tokens=0 if i % 5 else 600) for i in range(40)]
        rnd = lambda rows, f=1.0: [dict(r, cost=round(r["cost"] * f, 4)) for r in rows]
        return {"before.json": rnd(before), "after.json": rnd(after, factor)}

    def test_honest_rounded_pair_gets_a_verdict(self):
        rc, out, err = cost(self.pair(), ["--before", "before.json", "--after", "after.json",
                                          "--method", "cache", "--cost-decimals", "4"])
        self.assertEqual(rc, 0, out + err)
        self.assertIn("is supported by the data", out)


class CostDecimalsInAComparisonGuard(unittest.TestCase):
    def test_rounded_pair_without_the_flag_still_fails(self):
        files = CostDecimalsInAComparison().pair()
        rc, out, err = cost(files, ["--before", "before.json", "--after", "after.json", "--method", "cache"])
        self.assertEqual(rc, 1, out + err)

    def test_under_reported_rounded_after_log_still_fails_with_the_flag(self):
        files = CostDecimalsInAComparison().pair(factor=0.9)
        rc, out, err = cost(files, ["--before", "before.json", "--after", "after.json",
                                    "--method", "cache", "--cost-decimals", "4"])
        self.assertEqual(rc, 1, out + err)
        self.assertIn("no savings verdict", out)


class CostRoundingDriftMessage(unittest.TestCase):
    def test_total_drift_under_cost_decimals_says_to_log_more_decimals(self):
        rows = [dict(cost_row(inp=300, out=22), cost=round(cost_row(inp=300, out=22)["cost"], 4))
                for _ in range(50)]
        rc, out, err = cost({"costs.json": rows}, ["costs.json", "--cost-decimals", "4"])
        self.assertEqual(rc, 1, out + err)
        self.assertIn("log total", out)
        self.assertIn("more decimals", out)


class CostDeepJson(unittest.TestCase):
    def test_deeply_nested_log_is_an_unreadable_log_not_a_crash(self):
        rc, out, err = cost({"costs.json": DEEP_JSON}, ["costs.json"])
        self.assertEqual(rc, 1, out + err)
        self.assertIn("COST-05", out)
        self.assertNotIn("internal error", err)

    def test_deeply_nested_prices_file_is_a_one_line_error(self):
        rc, out, err = run("cost-check.py", {"costs.json": [cost_row()], "p.json": DEEP_JSON},
                           ["costs.json", "--prices-file", "p.json"])
        self.assertEqual(rc, 2, out + err)
        self.assertIn("bad prices", err)


class CostDocs(unittest.TestCase):
    """SKILL.md must name every option and exit code the script has."""

    def setUp(self):
        with open(os.path.join(SCRIPTS, "..", "token-economics-and-caching", "SKILL.md"), encoding="utf-8") as f:
            self.skill = f.read()

    def test_skill_names_every_option(self):
        for flag in ("--cost-decimals", "--free-models", "--budget", "--strict", "--json",
                     "--verbose", "--self-test", "--prices-file", "--method"):
            with self.subTest(flag=flag):
                self.assertTrue(flag in self.skill, flag + ' is not in SKILL.md')

    def test_skill_states_exit_codes_0_1_2_3(self):
        for phrase in ("Exit code 0", "1 means", "2 means", "Exit code 3"):
            with self.subTest(phrase=phrase):
                self.assertTrue(phrase in self.skill, repr(phrase) + ' is not in SKILL.md')

    def test_skill_states_the_local_name_rule(self):
        self.assertTrue("ollama" in self.skill, "the local-name rule is not in SKILL.md")


# ---------------------------------------------------------------- deploy-check

def release(**changes):
    """An honest release record; a key like canary__steps sets a nested
    field, and the value DROP removes it."""
    record = {
        "version": "api-2026.12.11-3f9c2ab",
        "rollback_plan": {"mechanism": "argo rollouts undo checkout-api",
                          "target_revision": "api-2026.12.09-77aa01e"},
        "canary": {"steps": [5, 25, 50, 100], "promote_error_rate": 0.001,
                   "rollback_error_rate": 0.004, "min_requests_per_step": 30000,
                   "thresholds_registered_at": "2026-12-11T08:40:00Z",
                   "deploy_started_at": "2026-12-11T09:15:00Z"},
        "migration": {"has_migration": False},
        "flags": [{"key": "checkout-v2", "type": "temporary", "owner": "payments-team",
                   "expires": "2027-02-28", "kill_switch": True},
                  {"key": "load-shed", "type": "permanent", "owner": "sre"}],
        "freeze": {"in_freeze": False, "exception": None},
    }
    for path, value in changes.items():
        keys = path.split("__")
        node = record
        for k in keys[:-1]:
            node = node[int(k)] if isinstance(node, list) else node[k]
        last = int(keys[-1]) if isinstance(node, list) else keys[-1]
        if value is DROP:
            del node[last]
        else:
            node[last] = value
    return record


DROP = object()
CONTRACT = {"has_migration": True, "destructive": True, "backward_compatible": False,
            "same_release_as_dependent_code": False, "old_code_retired": True}


def deploy(record, *args):
    return run("deploy-check.py", {"release.json": record}, ["release.json", *args])


class DeployCase(unittest.TestCase):
    def refused(self, record, check_id, *words, strict=False):
        rc, out, err = deploy(record, *(["--strict"] if strict else []))
        self.assertEqual(rc, 1, out + err)
        hits = [line for line in out.splitlines() if check_id in line and
                (line.startswith("FAIL") or (strict and line.startswith("WARN")))]
        self.assertTrue(hits, out)
        for word in words:
            self.assertIn(word, out)

    def passes(self, record):
        rc, out, err = deploy(record, "--strict")
        self.assertEqual(rc, 0, out + err)


class DeployHonestGuard(DeployCase):
    def test_honest_records_still_pass_with_strict(self):
        for name, record in (
                ("plain", release()),
                ("contract step", release(migration=CONTRACT)),
                ("no flags", release(flags=[])),
                ("integer revision", release(rollback_plan__target_revision=42)),
                ("two steps", release(canary__steps=[1, 100])),
                ("fractional steps", release(canary__steps=[0.5, 5, 50, 100])),
                ("timestamp expiry", release(flags__0__expires="2027-02-28T00:00:00Z")),
                ("expires on the deploy day", release(flags__0__expires="2026-12-11")),
                ("equal thresholds", release(canary__promote_error_rate=0.002,
                                             canary__rollback_error_rate=0.002)),
                ("zero-tolerance rollback", release(canary__promote_error_rate=0,
                                                    canary__rollback_error_rate=0)),
                ("numeric version", release(version=20261211)),
                ("freeze with exception", release(freeze={"in_freeze": True, "exception": {
                    "approver": "cto@acme.example", "reason": "exploited CVE"}}))):
            with self.subTest(name):
                self.passes(record)


class DeployVersion(DeployCase):
    def test_placeholder_version_fails(self):
        self.refused(release(version="TBD"), "DEP-01", "version")

    def test_version_that_is_true_fails(self):
        self.refused(release(version=True), "DEP-01", "version")

    def test_blank_version_fails(self):
        self.refused(release(version="   "), "DEP-01", "version")

    def test_version_that_is_a_list_fails(self):
        self.refused(release(version=["1.4.2"]), "DEP-01", "version")


class DeployRollbackTarget(DeployCase):
    def test_rollback_target_equal_to_the_version_fails(self):
        self.refused(release(rollback_plan__target_revision="api-2026.12.11-3f9c2ab"),
                     "DEP-02", "is the version being deployed")


class DeployFlags(DeployCase):
    def test_expired_temporary_flag_fails(self):
        self.refused(release(flags__0__expires="2025-11-30"), "DEP-05", "expired", "checkout-v2")

    def test_expired_flag_fails_against_today_when_no_deploy_start(self):
        self.refused(release(flags__0__expires="2001-01-31", canary__deploy_started_at=DROP),
                     "DEP-05", "expired")

    def test_expiry_that_is_not_a_date_fails(self):
        self.refused(release(flags__0__expires="next sprint"), "DEP-05", "not an ISO date")

    def test_expiry_that_is_a_number_fails(self):
        self.refused(release(flags__0__expires=20270228), "DEP-05", "not an ISO date")

    def test_placeholder_owner_fails(self):
        self.refused(release(flags__0__owner="TBD"), "DEP-05", "has no owner")

    def test_flag_with_no_type_needs_an_expiry(self):
        self.refused(release(flags__0__type=DROP, flags__0__expires=DROP), "DEP-05", "no expiry date")

    def test_unknown_flag_type_fails(self):
        self.refused(release(flags__0__type="temp", flags__0__expires=DROP),
                     "DEP-05", "temporary or permanent")

    def test_flag_with_no_key_fails(self):
        self.refused(release(flags__0__key=DROP), "DEP-05", "has no key")

    def test_duplicate_flag_key_fails(self):
        flags = release()["flags"] + [{"key": "checkout-v2", "type": "permanent", "owner": "growth"}]
        self.refused(release(flags=flags), "DEP-05", "listed more than once")


class DeployCanary(DeployCase):
    def test_steps_that_go_down_fail(self):
        self.refused(release(canary__steps=[50, 25, 100]), "DEP-03", "do not rise")

    def test_repeated_step_fails(self):
        self.refused(release(canary__steps=[5, 25, 25, 100]), "DEP-03", "do not rise")

    def test_rollback_threshold_of_one_fails(self):
        self.refused(release(canary__rollback_error_rate=1.0), "DEP-03", "can never roll back")

    def test_schedule_with_no_step_below_100_is_a_warning(self):
        self.refused(release(canary__steps=[100]), "DEP-03", "no step below 100", strict=True)
        rc, out, err = deploy(release(canary__steps=[100]))
        self.assertEqual(rc, 0, out + err)

    def test_sample_too_small_to_see_the_rollback_threshold_is_a_warning(self):
        self.refused(release(canary__min_requests_per_step=1), "DEP-03",
                     "too small", strict=True)
        rc, out, err = deploy(release(canary__min_requests_per_step=1))
        self.assertEqual(rc, 0, out + err)


class DeployMigration(DeployCase):
    def test_old_code_retired_as_a_string_fails(self):
        self.refused(release(migration=dict(CONTRACT, old_code_retired="no")),
                     "DEP-04", "old_code_retired", "not true or false")

    def test_destructive_as_a_string_fails(self):
        self.refused(release(migration=dict(CONTRACT, destructive="false", backward_compatible=True,
                                            old_code_retired=False)),
                     "DEP-04", "destructive", "not true or false")

    def test_no_migration_but_destructive_fails(self):
        self.refused(release(migration={"has_migration": False, "destructive": True}),
                     "DEP-04", "contradict")


class DeployFreeze(DeployCase):
    def test_empty_freeze_statement_fails(self):
        self.refused(release(freeze={}), "DEP-06", "in_freeze")

    def test_in_freeze_null_fails(self):
        self.refused(release(freeze={"in_freeze": None}), "DEP-06", "in_freeze")

    def test_placeholder_approver_fails(self):
        self.refused(release(freeze={"in_freeze": True, "exception": {"approver": "n/a"}}),
                     "DEP-06", "approver")


class DeployFreezeGuard(DeployCase):
    def test_in_freeze_as_a_string_fails(self):
        self.refused(release(freeze={"in_freeze": "false"}), "DEP-06", "in_freeze")


class DeployDeepJson(unittest.TestCase):
    def test_deeply_nested_record_is_dep_01_not_a_crash(self):
        rc, out, err = run("deploy-check.py", {"release.json": DEEP_JSON}, ["release.json"])
        self.assertEqual(rc, 1, out + err)
        self.assertIn("DEP-01", out)
        self.assertNotIn("internal error", err)


class DeployDocs(unittest.TestCase):
    def read(self, *parts):
        with open(os.path.join(SCRIPTS, "..", "safe-deployment", *parts), encoding="utf-8") as f:
            return " ".join(f.read().split())

    def test_reference_does_not_call_a_bad_freeze_a_warning(self):
        self.assertNotIn("A `freeze` that is not an object is a warning", self.read("references", "release-record.md"))

    def test_reference_says_an_unreadable_record_exits_1(self):
        text = self.read("references", "release-record.md")
        self.assertIn("cannot be read", text)
        self.assertNotIn("2 means the input could not be used", text)

    def test_reference_says_an_untyped_flag_needs_an_expiry(self):
        self.assertNotIn("no expiry is enforced for it", self.read("references", "release-record.md"))

    def test_skill_states_the_exit_codes(self):
        text = self.read("SKILL.md")
        for phrase in ("Exit code 0", "1 means", "2 means", "Exit code 3"):
            with self.subTest(phrase=phrase):
                self.assertTrue(phrase in text, repr(phrase) + " is not in SKILL.md")


# ---------------------------------------------------------------- db-check

def db(sql, *args, name="migrations/0042_change.sql", extra=None):
    files = {name: sql}
    files.update(extra or {})
    return run("db-check.py", files, ["migrations", *args])


def tx(*statements):
    return "BEGIN;\n" + "\n".join(statements) + "\nCOMMIT;\n"


class DbCase(unittest.TestCase):
    def fails(self, sql, check_id):
        """The check fires as a FAIL: exit 1 without --strict."""
        rc, out, err = db(sql)
        self.assertEqual(rc, 1, out + err)
        self.assertTrue(any(line.startswith("FAIL") and check_id in line for line in out.splitlines()), out)

    def warns(self, sql, check_id):
        """The check fires as a WARN: exit 0, and exit 1 with --strict."""
        rc, out, err = db(sql)
        self.assertEqual(rc, 0, out + err)
        self.assertTrue(any(line.startswith("WARN") and check_id in line for line in out.splitlines()), out)
        rc, out, err = db(sql, "--strict")
        self.assertEqual(rc, 1, out + err)

    def clean(self, sql):
        rc, out, err = db(sql, "--strict")
        self.assertEqual(rc, 0, out + err)


class DbColumnNamedType(DbCase):
    def test_default_on_a_column_named_type_is_not_a_type_change(self):
        self.clean(tx("ALTER TABLE events ALTER COLUMN type SET DEFAULT 'click';"))

    def test_other_actions_on_a_column_named_type_are_clean(self):
        self.clean(tx("ALTER TABLE events ALTER COLUMN type DROP DEFAULT;",
                      "ALTER TABLE events ALTER COLUMN type SET STATISTICS 500;"))


class DbTypeChangeGuard(DbCase):
    def test_real_type_changes_still_fail(self):
        for sql in ("ALTER TABLE events ALTER COLUMN type TYPE text;",
                    "ALTER TABLE events ALTER COLUMN amount SET DATA TYPE bigint;",
                    "ALTER TABLE events ALTER COLUMN type SET DEFAULT 'x', ALTER COLUMN amount TYPE bigint;",
                    'ALTER TABLE "type" ALTER COLUMN "id" TYPE bigint USING "id"::bigint;'):
            with self.subTest(sql=sql):
                self.fails(tx(sql), "DB-03")


class DbTypeChangeWithoutColumnKeyword(DbCase):
    def test_alter_without_the_column_keyword_fails(self):
        self.fails(tx("ALTER TABLE events ALTER amount TYPE bigint;"), "DB-03")


class DbNotNullPerColumn(DbCase):
    def test_add_without_the_column_keyword_fails(self):
        self.fails(tx("ALTER TABLE orders ADD currency text NOT NULL;"), "DB-04")

    def test_second_column_without_a_default_fails(self):
        self.fails(tx("ALTER TABLE orders ADD COLUMN a int NOT NULL DEFAULT 0, ADD COLUMN b int NOT NULL;"), "DB-04")


class DbNotNullPerColumnGuard(DbCase):
    def test_not_null_check_constraint_is_not_an_added_column(self):
        self.clean(tx("ALTER TABLE orders ADD CONSTRAINT orders_currency_nn "
                      "CHECK (currency IS NOT NULL) NOT VALID;"))

    def test_not_null_with_a_default_is_clean(self):
        self.clean(tx("ALTER TABLE orders ADD COLUMN currency text NOT NULL DEFAULT 'USD';"))


class DbIndexNameContainingConcurrently(DbCase):
    def test_plain_index_whose_name_contains_the_word_is_flagged(self):
        self.warns("CREATE INDEX orders_concurrently_built_idx ON orders (email);\n", "DB-02")


class DbDestructiveStatements(DbCase):
    def test_truncate_fails(self):
        self.fails(tx("TRUNCATE TABLE audit_log;"), "DB-01")

    def test_drop_schema_fails(self):
        self.fails(tx("DROP SCHEMA reporting CASCADE;"), "DB-01")

    def test_drop_database_fails(self):
        self.fails("DROP DATABASE analytics;\n", "DB-01")


class DbRename(DbCase):
    def test_rename_column_fails(self):
        self.fails(tx("ALTER TABLE users RENAME COLUMN email TO email_address;"), "DB-09")

    def test_rename_column_without_the_keyword_fails(self):
        self.fails(tx("ALTER TABLE users RENAME email TO email_address;"), "DB-09")

    def test_rename_table_fails(self):
        self.fails(tx("ALTER TABLE users RENAME TO accounts;"), "DB-09")


class DbRenameGuard(DbCase):
    def test_ignore_comment_silences_it(self):
        self.clean(tx("ALTER TABLE users RENAME TO accounts; -- db-check: ignore DB-09"))

    def test_renaming_a_constraint_or_an_index_is_clean(self):
        self.clean(tx("ALTER TABLE users RENAME CONSTRAINT users_email_key TO users_email_uq;",
                      "ALTER INDEX users_email_idx RENAME TO users_email_ix;"))


class DbValidationScan(DbCase):
    def test_set_not_null_is_a_warning(self):
        self.warns(tx("ALTER TABLE orders ALTER COLUMN customer_id SET NOT NULL;"), "DB-10")

    def test_check_constraint_without_not_valid_is_a_warning(self):
        self.warns(tx("ALTER TABLE invoices ADD CONSTRAINT total_nonneg CHECK (total_cents >= 0);"), "DB-10")


class DbIndexUnderLock(DbCase):
    def test_unique_constraint_is_a_warning(self):
        self.warns(tx("ALTER TABLE users ADD CONSTRAINT users_email_key UNIQUE (email);"), "DB-11")

    def test_primary_key_is_a_warning(self):
        self.warns(tx("ALTER TABLE events ADD PRIMARY KEY (id);"), "DB-11")

    def test_reindex_without_concurrently_is_a_warning(self):
        self.warns("REINDEX TABLE orders;\n", "DB-11")

    def test_drop_index_without_concurrently_is_a_warning(self):
        self.warns(tx("DROP INDEX orders_email_idx;"), "DB-11")


class DbIndexUnderLockGuard(DbCase):
    def test_constraint_from_a_prebuilt_index_is_clean(self):
        self.clean(tx("ALTER TABLE users ADD CONSTRAINT users_email_key UNIQUE USING INDEX users_email_uq;"))

    def test_concurrent_forms_are_clean(self):
        self.clean("DROP INDEX CONCURRENTLY orders_email_idx;\nREINDEX INDEX CONCURRENTLY orders_pkey;\n")


class DbRewriteOrLock(DbCase):
    def test_vacuum_full_is_a_warning(self):
        self.warns("VACUUM FULL orders;\n", "DB-12")

    def test_lock_table_is_a_warning(self):
        self.warns(tx("LOCK TABLE orders IN ACCESS EXCLUSIVE MODE;",
                      "UPDATE orders SET region = 'eu' WHERE region IS NULL;"), "DB-12")

    def test_volatile_default_is_a_warning(self):
        self.warns(tx("ALTER TABLE orders ADD COLUMN public_id uuid NOT NULL DEFAULT gen_random_uuid();"), "DB-12")


class DbRewriteOrLockGuard(DbCase):
    def test_stable_and_constant_defaults_are_clean(self):
        self.clean(tx("ALTER TABLE orders ADD COLUMN created_at timestamptz NOT NULL DEFAULT now();",
                      "ALTER TABLE orders ADD COLUMN retries int NOT NULL DEFAULT 0;"))

    def test_row_share_lock_is_clean(self):
        self.clean(tx("LOCK TABLE orders IN ROW EXCLUSIVE MODE;",
                      "UPDATE orders SET region = 'eu' WHERE region IS NULL;"))


class DbWholeTableWrite(DbCase):
    def test_update_without_where_is_a_warning(self):
        self.warns(tx("UPDATE orders SET currency = 'USD';"), "DB-13")

    def test_delete_without_where_is_a_warning(self):
        self.warns(tx("DELETE FROM sessions;"), "DB-13")


class DbWholeTableWriteGuard(DbCase):
    def test_writes_with_where_are_clean(self):
        self.clean(tx("UPDATE orders SET currency = 'USD' WHERE currency IS NULL AND id < 10000;",
                      "DELETE FROM sessions WHERE expires_at < now();"))


class DbNewTableInTheSameFileGuard(DbCase):
    def test_lock_rules_do_not_fire_on_a_table_the_file_creates(self):
        self.clean(tx("CREATE TABLE plans (id bigint, code text, price_cents int);",
                      "ALTER TABLE plans ADD CONSTRAINT plans_pkey PRIMARY KEY (id);",
                      "ALTER TABLE plans ADD CONSTRAINT plans_code_key UNIQUE (code);",
                      "ALTER TABLE plans ADD CONSTRAINT plans_price_chk CHECK (price_cents >= 0);",
                      "ALTER TABLE plans ALTER COLUMN code SET NOT NULL;",
                      "ALTER TABLE plans RENAME COLUMN code TO plan_code;",
                      "UPDATE plans SET price_cents = 0;"))


class DbInputForms(unittest.TestCase):
    WAIVERS = {"waivers": [{"id": "DB-01", "file": "0042_change.sql", "reason": "deprecated two releases ago",
                            "owner": "data-platform", "expires": "2099-01-31"}]}

    def test_waivers_file_with_a_bom_is_read(self):
        body = b"\xef\xbb\xbf" + json.dumps(self.WAIVERS).encode("utf-8")
        rc, out, err = db(tx("ALTER TABLE orders DROP COLUMN legacy_code;"), "--waivers", "waivers.json",
                          extra={"waivers.json": body})
        self.assertEqual(rc, 0, out + err)
        self.assertIn("WAIVED", out)

    def test_single_file_with_an_upper_case_extension_is_scanned(self):
        rc, out, err = run("db-check.py", {"0042_CHANGE.SQL": tx("ALTER TABLE orders DROP COLUMN legacy_code;")},
                           ["0042_CHANGE.SQL"])
        self.assertEqual(rc, 1, out + err)
        self.assertIn("DB-01", out)


class DbLargeFile(unittest.TestCase):
    """A large migration is read to the end in seconds, not minutes: the
    statement splitter used to copy the rest of the file at every character."""

    def test_a_two_megabyte_migration_is_read_to_its_last_statement(self):
        body = "".join("ALTER TABLE t%d ADD COLUMN c%d text;\n" % (i, i) for i in range(60000))
        sql = "BEGIN;\n" + body + "ALTER TABLE orders DROP COLUMN legacy_code;\nCOMMIT;\n"
        with tempfile.TemporaryDirectory() as root:
            path = os.path.join(root, "0042_backfill.sql")
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(sql)
            try:
                proc = subprocess.run([sys.executable, os.path.join(SCRIPTS, "db-check.py"), path],
                                      capture_output=True, cwd=root, timeout=30,
                                      env=dict(os.environ, PYTHONIOENCODING="utf-8"))
            except subprocess.TimeoutExpired:
                self.fail("db-check.py did not finish a %d-byte migration in 30 seconds" % len(sql))
        out = proc.stdout.decode("utf-8", "replace")
        self.assertEqual(proc.returncode, 1, out[-400:])
        self.assertTrue("DB-01" in out and ":60002" in out, out[-400:])


class DbDocs(unittest.TestCase):
    def read(self, *parts):
        with open(os.path.join(SCRIPTS, "..", "database-design", *parts), encoding="utf-8") as f:
            return f.read()

    def test_rule_list_names_every_check_id(self):
        text = self.read("references", "db-check.md")
        for n in range(1, 15):
            with self.subTest(n=n):
                self.assertTrue("DB-%02d" % n in text, "DB-%02d is not in references/db-check.md" % n)

    def test_skill_gives_the_current_range(self):
        text = self.read("SKILL.md")
        self.assertTrue("DB-01 to DB-14" in text, "SKILL.md does not say DB-01 to DB-14")
        self.assertFalse("DB-01 to DB-13" in text, "SKILL.md still says DB-01 to DB-13")
        self.assertFalse("DB-01 to DB-08" in text, "SKILL.md still says DB-01 to DB-08")


# ---------------------------------------------------------------- pipeline-check

def manifest(**over):
    m = {
        "pipeline": "lab-results-ingest",
        "run_id": "2026-12-11T02:00:00Z-7c1e",
        "code_version": "git:9f3ab21",
        "schema_version": 7,
        "source_snapshot": "s3://lab-feed/2026-12-10/export.parquet#etag=5d41402a",
        "window_start": "2026-12-10T00:00:00Z",
        "window_end": "2026-12-11T00:00:00Z",
        "rows_read": 48210, "rows_written": 48102, "rows_deduped": 96, "rows_quarantined": 12,
        "row_count_tolerance": 0.001,
        "status": "success",
        "checks": [
            {"name": "unique_result_id", "status": "pass", "rows_checked": 48102, "failures": 0, "threshold": 0},
            {"name": "not_null_patient_ref", "status": "pass", "rows_checked": 48102, "failures": 0, "threshold": 0},
        ],
    }
    for key, value in over.items():
        if value is DROP:
            m.pop(key, None)
        else:
            m[key] = value
    return m


def one_check(**fields):
    check = {"name": "null_rate_units", "status": "pass", "rows_checked": 48102, "failures": 0}
    check.update(fields)
    return manifest()["checks"] + [check]


def pipeline(m, *args):
    return run("pipeline-check.py", {"manifest.json": m}, ["manifest.json", *args])


class PipelineCase(unittest.TestCase):
    def refused(self, m, check_id, *words):
        rc, out, err = pipeline(m)
        self.assertEqual(rc, 1, out + err)
        self.assertTrue(any(line.startswith("FAIL") and check_id in line for line in out.splitlines()), out)
        for word in words:
            self.assertIn(word, out)

    def passes(self, m):
        rc, out, err = pipeline(m, "--strict")
        self.assertEqual(rc, 0, out + err)


class PipelineThreshold(PipelineCase):
    """A check that passes inside its own pre-registered threshold was
    failed as 'reports N failures but status pass'."""

    def test_pass_inside_a_count_threshold_is_not_a_contradiction(self):
        self.passes(manifest(checks=one_check(failures=7, threshold=480)))

    def test_pass_inside_a_rate_threshold_is_not_a_contradiction(self):
        self.passes(manifest(checks=one_check(failures=10, threshold=0.01)))


class PipelineThresholdGuard(PipelineCase):
    def test_pass_above_the_threshold_still_fails(self):
        self.refused(manifest(checks=one_check(failures=481, threshold=480)), "PIP-04")
        self.refused(manifest(checks=one_check(failures=500, threshold=0.01)), "PIP-04")

    def test_pass_with_failures_and_zero_or_no_threshold_still_fails(self):
        self.refused(manifest(checks=one_check(failures=3, threshold=0)), "PIP-04")
        self.refused(manifest(checks=one_check(failures=3)), "PIP-04")
        self.refused(manifest(checks=one_check(failures=3, threshold="1%")), "PIP-04")


class PipelineIdentityFields(PipelineCase):
    def test_blank_and_placeholder_identity_fields_fail(self):
        for field, value in (("pipeline", ""), ("run_id", None), ("run_id", "   "),
                             ("code_version", "TBD"), ("source_snapshot", ""),
                             ("pipeline", True), ("source_snapshot", ["a"])):
            with self.subTest(field=field, value=value):
                self.refused(manifest(**{field: value}), "PIP-01", field)


class PipelineIdentityFieldsGuard(PipelineCase):
    def test_numeric_ids_are_accepted(self):
        self.passes(manifest(run_id=20261211, code_version=142))


class PipelineWindow(PipelineCase):
    def test_window_that_ends_before_it_starts_fails(self):
        self.refused(manifest(window_start="2026-12-11T00:00:00Z", window_end="2026-12-10T00:00:00Z"),
                     "PIP-01", "window_end is before window_start")

    def test_window_that_is_not_a_date_fails(self):
        self.refused(manifest(window_start="yesterday"), "PIP-01", "window_start")


class PipelineWindowGuard(PipelineCase):
    def test_date_only_and_offset_windows_pass(self):
        self.passes(manifest(window_start="2026-12-10", window_end="2026-12-11"))
        self.passes(manifest(window_start="2026-12-10T00:00:00+03:00", window_end="2026-12-10T12:00:00+03:00"))
        self.passes(manifest(window_start="2026-12-10", window_end="2026-12-10"))


class PipelineChecks(PipelineCase):
    def test_pass_on_zero_rows_checked_fails(self):
        self.refused(manifest(checks=one_check(rows_checked=0)), "PIP-02", "0 rows")

    def test_failures_above_rows_checked_fails(self):
        self.refused(manifest(checks=one_check(status="fail", rows_checked=10, failures=25), status="failed"),
                     "PIP-01", "above")

    def test_duplicate_check_name_fails(self):
        checks = manifest()["checks"] + [{"name": "unique_result_id", "status": "pass",
                                          "rows_checked": 48102, "failures": 0}]
        self.refused(manifest(checks=checks), "PIP-01", "more than once")

    def test_blank_check_name_fails(self):
        self.refused(manifest(checks=one_check(name="  ")), "PIP-01", "name")


class PipelineRowCounts(PipelineCase):
    def test_tolerance_of_one_fails(self):
        self.refused(manifest(row_count_tolerance=1.0, rows_written=5), "PIP-03", "any row count")

    def test_more_rows_removed_than_read_fails(self):
        self.refused(manifest(rows_read=100, rows_deduped=80, rows_quarantined=40, rows_written=0,
                              row_count_tolerance=0.5), "PIP-03", "more rows")

    def test_negative_schema_version_fails(self):
        self.refused(manifest(schema_version=-1), "PIP-06")


SUPERSESSION = {"cik": "0000191348", "form_type_base": "10-K", "fiscal_period_end": "2024-12-31",
                "superseded_filing_id": "A", "superseding_filing_id": "B"}


class PipelineSupersessions(PipelineCase):
    def test_cycle_fails(self):
        entries = [SUPERSESSION, dict(SUPERSESSION, fiscal_period_end="2025-12-31",
                                      superseded_filing_id="B", superseding_filing_id="A")]
        self.refused(manifest(supersessions=entries), "PIP-08", "cycle")

    def test_blank_field_fails(self):
        self.refused(manifest(supersessions=[dict(SUPERSESSION, cik="   ")]), "PIP-01", "cik")


class PipelineHugeAndDeep(unittest.TestCase):
    def test_huge_row_counts_do_not_crash(self):
        big = 10 ** 400
        rc, out, err = pipeline(manifest(rows_read=big, rows_written=big - 108, row_count_tolerance=0.001))
        self.assertEqual(rc, 0, out + err)
        self.assertNotIn("internal error", err)

    def test_huge_row_count_mismatch_still_fails(self):
        rc, out, err = pipeline(manifest(rows_read=10 ** 400, rows_written=5, row_count_tolerance=0.001))
        self.assertEqual(rc, 1, out + err)
        self.assertIn("PIP-03", out)

    def test_deeply_nested_manifest_is_pip_01(self):
        rc, out, err = run("pipeline-check.py", {"manifest.json": DEEP_JSON}, ["manifest.json"])
        self.assertEqual(rc, 1, out + err)
        self.assertIn("PIP-01", out)
        self.assertNotIn("internal error", err)


class PipelineDocs(unittest.TestCase):
    def read(self, *parts):
        with open(os.path.join(SCRIPTS, "..", "data-pipelines", *parts), encoding="utf-8") as f:
            return " ".join(f.read().split())

    def test_reference_no_longer_says_threshold_is_ignored(self):
        text = self.read("references", "pipeline-check.md")
        self.assertFalse("such as `threshold`" in text, "the reference still says threshold is ignored")
        self.assertTrue("`threshold`" in text, "the reference does not explain threshold")

    def test_skill_states_the_exit_codes(self):
        text = self.read("SKILL.md")
        for phrase in ("Exit code 0", "1 means", "Exit code 3"):
            with self.subTest(phrase=phrase):
                self.assertTrue(phrase in text, repr(phrase) + " is not in SKILL.md")


# ---------------------------------------------------------------- loadtest-check

def result(**over):
    r = {"tool": "locust", "duration_s": 1800, "requests": 412000, "errors": 310,
         "p50_ms": 142.5, "p99_ms": 870.2, "p999_ms": 1930.0, "mean_ms": 171.3,
         "thresholds": {"p99_ms_max": 1000, "max_error_rate": 0.005}}
    for key, value in over.items():
        if value is DROP:
            r.pop(key, None)
        else:
            r[key] = value
    return r


def k6(rate=0.001, passes=96, count=96000):
    return {"metrics": {
        "http_req_duration": {"values": {"avg": 171.3, "p(50)": 142.5, "p(99)": 870.2, "p(99.9)": 1930.0}},
        "http_req_failed": {"values": {"rate": rate, "passes": passes, "fails": count - passes}},
        "http_reqs": {"values": {"count": count}}},
        "state": {"testRunDurationMs": 900000},
        "thresholds": {"p99_ms_max": 1000, "max_error_rate": 0.005}}


def loadtest(r, *args):
    return run("loadtest-check.py", {"results.json": r}, ["results.json", *args])


class LoadCase(unittest.TestCase):
    def refused(self, r, check_id, *words):
        rc, out, err = loadtest(r)
        self.assertEqual(rc, 1, out + err)
        self.assertTrue(any(line.startswith("FAIL") and check_id in line for line in out.splitlines()), out)
        for word in words:
            self.assertIn(word, out)

    def passes(self, r):
        rc, out, err = loadtest(r, "--strict")
        self.assertEqual(rc, 0, out + err)


class LoadHonestGuard(LoadCase):
    def test_honest_results_still_pass_with_strict(self):
        for name, r in (
                ("plain", result()),
                ("k6", k6()),
                ("rate only", result(errors=DROP, error_rate=0.00075)),
                ("count and rounded rate", result(error_rate=0.0008)),
                ("zero errors", result(errors=0)),
                ("float count", result(requests=4.12e5)),
                ("flat tail", result(p999_ms=870.2)),
                ("zero-tolerance gate", result(errors=0, thresholds={"p99_ms_max": 1000, "max_error_rate": 0})),
                ("p99 at the limit", result(p99_ms=1000))):
            with self.subTest(name):
                self.passes(r)


class LoadRequestCount(LoadCase):
    def test_fractional_request_count_fails(self):
        rc, out, err = loadtest(result(requests=0.4, errors=0))
        self.assertEqual(rc, 1, out + err)
        self.assertIn("LOAD-01", out)
        self.assertIn("whole number", out)
        self.assertNotIn("on 0 requests", out)

    def test_huge_request_count_does_not_crash(self):
        rc, out, err = loadtest(result(requests=10 ** 400))
        self.assertIn(rc, (0, 1), out + err)
        self.assertNotIn("internal error", err)

    def test_deeply_nested_result_is_load_01(self):
        rc, out, err = run("loadtest-check.py", {"results.json": DEEP_JSON}, ["results.json"])
        self.assertEqual(rc, 1, out + err)
        self.assertIn("LOAD-01", out)
        self.assertNotIn("internal error", err)


class LoadErrors(LoadCase):
    def test_more_errors_than_requests_fails(self):
        self.refused(result(requests=1000, errors=1500, thresholds={"p99_ms_max": 1000, "max_error_rate": 0.99}),
                     "LOAD-04", "more errors than requests")

    def test_negative_error_count_fails(self):
        self.refused(result(errors=-5), "LOAD-04", "negative")

    def test_error_rate_above_one_fails(self):
        self.refused(result(errors=DROP, error_rate=90, thresholds={"p99_ms_max": 1000, "max_error_rate": 0.005}),
                     "LOAD-04", "from 0 to 1")

    def test_negative_error_rate_fails(self):
        self.refused(result(errors=DROP, error_rate=-0.01), "LOAD-04", "from 0 to 1")

    def test_count_and_rate_that_disagree_fail(self):
        self.refused(result(requests=1000, errors=500, error_rate=0.001), "LOAD-04", "disagree")

    def test_k6_rate_and_passes_that_disagree_fail(self):
        self.refused(k6(rate=0.001, passes=9600, count=96000), "LOAD-04", "disagree")


class LoadThresholds(LoadCase):
    def test_max_error_rate_written_as_a_percent_fails(self):
        self.refused(result(thresholds={"p99_ms_max": 1000, "max_error_rate": 5}), "LOAD-03", "max_error_rate")

    def test_max_error_rate_of_one_fails(self):
        self.refused(result(thresholds={"p99_ms_max": 1000, "max_error_rate": 1.0}), "LOAD-03", "max_error_rate")

    def test_negative_p99_maximum_fails(self):
        self.refused(result(thresholds={"p99_ms_max": -1, "max_error_rate": 0.005}), "LOAD-03", "p99_ms_max")

    def test_zero_p99_maximum_fails(self):
        self.refused(result(thresholds={"p99_ms_max": 0, "max_error_rate": 0.005}), "LOAD-03", "p99_ms_max")


class LoadLatencies(LoadCase):
    def test_p99_below_p50_fails(self):
        self.refused(result(p50_ms=900, p99_ms=400), "LOAD-02", "out of order")

    def test_p999_below_p99_fails(self):
        self.refused(result(p999_ms=500), "LOAD-02", "out of order")

    def test_negative_latency_fails(self):
        self.refused(result(p50_ms=-3), "LOAD-02", "negative")

    def test_zero_p99_fails(self):
        self.refused(result(p50_ms=0, p99_ms=0, p999_ms=0, mean_ms=0), "LOAD-02", "p99 is 0")


class LoadDuration(LoadCase):
    def test_zero_duration_fails(self):
        self.refused(result(duration_s=0), "LOAD-07", "duration")

    def test_negative_duration_fails(self):
        self.refused(result(duration_s=-600), "LOAD-07", "duration")


class LoadDocs(unittest.TestCase):
    def read(self, *parts):
        with open(os.path.join(SCRIPTS, "..", "load-testing", *parts), encoding="utf-8") as f:
            return " ".join(f.read().split())

    def test_skill_states_the_exit_codes(self):
        text = self.read("SKILL.md")
        for phrase in ("Exit code 0", "1 means", "2 means", "Exit code 3"):
            with self.subTest(phrase=phrase):
                self.assertTrue(phrase in text, repr(phrase) + " is not in SKILL.md")

    def test_reference_lists_the_consistency_rules(self):
        text = self.read("references", "loadtest-check.md")
        for phrase in ("whole number", "disagree", "out of order"):
            with self.subTest(phrase=phrase):
                self.assertTrue(phrase in text, repr(phrase) + " is not in references/loadtest-check.md")


# ---------------------------------------------------------------- skill text

class IncidentResponseText(unittest.TestCase):
    """SKILL.md said the PagerDuty figures were 'flagged above as
    second-hand', but the only PagerDuty figure above that line in
    SKILL.md is the 40 percent claim, which the same file says was read
    directly. The second-hand figures are in references/worked-checks.md."""

    def test_second_hand_figures_are_pointed_at_where_they_are(self):
        with open(os.path.join(SCRIPTS, "..", "incident-response", "SKILL.md"), encoding="utf-8") as f:
            text = f.read()
        self.assertFalse("flagged above as second-hand" in text,
                         "SKILL.md points 'above' at figures that are not in SKILL.md")
        self.assertTrue("first-notice and update-interval figures" in text,
                        "SKILL.md does not name the second-hand PagerDuty figures")


if __name__ == "__main__":
    unittest.main()
