"""Max test, real-job A (a FastAPI + React app built with the skills):
regression tests for the checker faults that showed up on the app's
real artefacts.

- db-check.py DB-02 warned on every CREATE INDEX in a first migration,
  on tables the same file had just created, and its only advice
  (CREATE INDEX CONCURRENTLY) cannot be followed inside the transaction
  that DB-07 asks for.
- loadtest-check.py printed its headline line as PASS on a run that
  failed its thresholds.
- launch-gate-check.py told the reader to set a mandatory item to
  "passed, waived or inapplicable", although a mandatory item may never
  be inapplicable (and the reverse for an item whose surface is absent).
- safe-deployment/references/release-record.md did not explain DEP-07,
  a line deploy-check.py prints on every run.

Every test runs the script as a subprocess in a temp folder with
PYTHONIOENCODING=utf-8, standard library only, no network. A class
named ...Guard holds tests that were already green before the fix they
sit beside; every other test failed on the tree before this patch.

Run from the repo root:

    python3 -m unittest scripts/tests/test_max_jobA.py -v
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


def run(script, files, args):
    """Write {relative path: text or object} into a temp folder, run the
    script there, return (exit code, stdout, stderr)."""
    with tempfile.TemporaryDirectory() as root:
        for rel, content in files.items():
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(content if isinstance(content, str) else json.dumps(content))
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        proc = subprocess.run([sys.executable, os.path.join(SCRIPTS, script), *args],
                              capture_output=True, cwd=root, env=env, timeout=120)
        return (proc.returncode, proc.stdout.decode("utf-8", "replace"),
                proc.stderr.decode("utf-8", "replace"))


def read(rel):
    with open(os.path.join(REPO, rel), encoding="utf-8") as f:
        return f.read()


# ------------------------------------------------------------------ db-check

def db(files, *args):
    return run("db-check.py", {"migrations/" + name: sql for name, sql in files.items()},
               ["migrations", *args])


def lines_with(out, check_id, severity):
    return [line for line in out.splitlines() if line.startswith(severity) and check_id in line]


# The shape of a real first migration: tables and their indexes together.
FIRST_MIGRATION = """\
-- 0001: core schema.
CREATE TABLE users (
    id       INTEGER PRIMARY KEY,
    username TEXT NOT NULL UNIQUE
);

CREATE TABLE batches (
    id       INTEGER PRIMARY KEY,
    owner_id INTEGER NOT NULL REFERENCES users (id) ON DELETE RESTRICT,
    made_on  TEXT NOT NULL
);

CREATE INDEX batches_owner_made_on_idx ON batches (owner_id, made_on DESC, id DESC);
CREATE UNIQUE INDEX users_lower_username_idx ON users (lower(username));
"""


class DbIndexOnTableCreatedInSameFile(unittest.TestCase):
    def test_first_migration_in_a_transaction_is_clean_under_strict(self):
        rc, out, err = db({"0001_core.sql": "BEGIN;\n" + FIRST_MIGRATION + "COMMIT;\n"}, "--strict")
        self.assertEqual(lines_with(out, "DB-02", "WARN"), [], out)
        self.assertEqual(rc, 0, out + err)

    def test_first_migration_without_a_wrapper_warns_only_about_the_wrapper(self):
        rc, out, err = db({"0001_core.sql": FIRST_MIGRATION})
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(lines_with(out, "DB-02", "WARN"), [], out)
        self.assertEqual(len(lines_with(out, "DB-07", "WARN")), 1, out)

    def test_schema_qualified_quoted_and_if_not_exists_forms(self):
        sql = ("BEGIN;\n"
               "CREATE TABLE IF NOT EXISTS app.\"Orders\" (id bigint PRIMARY KEY, email text);\n"
               "CREATE INDEX IF NOT EXISTS orders_email_idx ON app.\"Orders\" (email);\n"
               "CREATE UNIQUE INDEX orders_email_key ON ONLY \"Orders\" USING btree (email);\n"
               "COMMIT;\n")
        rc, out, err = db({"0001_orders.sql": sql}, "--strict")
        self.assertEqual(lines_with(out, "DB-02", "WARN"), [], out)
        self.assertEqual(rc, 0, out + err)

    def test_only_the_index_on_the_table_that_already_existed_warns(self):
        files = {"0003_mixed.sql": "BEGIN;\nCREATE TABLE refunds (id bigint PRIMARY KEY);\n"
                                   "CREATE INDEX orders_email_idx ON orders (email);\n"
                                   "CREATE INDEX refunds_id_idx ON refunds (id);\nCOMMIT;\n"}
        rc, out, err = db(files)
        self.assertEqual(rc, 0, out + err)
        warned = lines_with(out, "DB-02", "WARN")
        self.assertEqual(len(warned), 1, out)
        self.assertIn("0003_mixed.sql:3", warned[0])
        rc, out, err = db(files, "--strict")
        self.assertEqual(rc, 1, out + err)

    def test_json_output_has_no_db02_finding(self):
        rc, out, err = db({"0001_core.sql": "BEGIN;\n" + FIRST_MIGRATION + "COMMIT;\n"}, "--json")
        self.assertEqual(rc, 0, out + err)
        self.assertEqual([f for f in json.loads(out)["findings"] if f["id"] == "DB-02"], [])

    def test_reference_states_the_same_file_rule_for_db02(self):
        text = read("database-design/references/db-check.md")
        entry = [line for line in text.splitlines() if line.startswith("- DB-02")]
        self.assertEqual(len(entry), 1, entry)
        self.assertIn("same file", entry[0])
        doc = read("scripts/db-check.py").split('"""')[1]
        self.assertNotIn("DB-02 flags plain CREATE INDEX in initial-schema migrations too", doc)


class DbIndexOnExistingTableGuard(unittest.TestCase):
    def warns(self, files, expected=1):
        rc, out, err = db(files)
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(len(lines_with(out, "DB-02", "WARN")), expected, out)
        rc, out, err = db(files, "--strict")
        self.assertEqual(rc, 1, out + err)

    def test_index_on_a_table_no_file_creates_still_warns(self):
        self.warns({"0002_idx.sql": "BEGIN;\nCREATE INDEX orders_email_idx ON orders (email);\nCOMMIT;\n"})

    def test_index_on_a_table_another_file_creates_still_warns(self):
        self.warns({"0001_orders.sql": "BEGIN;\nCREATE TABLE orders (id bigint PRIMARY KEY, email text);\nCOMMIT;\n",
                    "0002_idx.sql": "BEGIN;\nCREATE INDEX orders_email_idx ON orders (email);\nCOMMIT;\n"})

    def test_index_written_before_its_table_still_warns(self):
        self.warns({"0004_order.sql": "BEGIN;\nCREATE INDEX refunds_id_idx ON refunds (id);\n"
                                      "CREATE TABLE refunds (id bigint PRIMARY KEY);\nCOMMIT;\n"})

    def test_table_name_only_inside_a_comment_or_string_does_not_exempt(self):
        self.warns({"0005_text.sql": "BEGIN;\n-- CREATE TABLE orders (id bigint);\n"
                                     "INSERT INTO notes (body) VALUES ('CREATE TABLE orders (id bigint);');\n"
                                     "CREATE INDEX orders_email_idx ON orders (email);\nCOMMIT;\n"})


# ------------------------------------------------------------ loadtest-check

def load_result(**change):
    body = {"tool": "stdlib generator", "duration_s": 60.0, "requests": 1200, "errors": 0,
            "p50_ms": 5.2, "p99_ms": 14.9, "p999_ms": 23.0, "mean_ms": 6.4,
            "thresholds": {"p99_ms_max": 500, "max_error_rate": 0.01}}
    body.update(change)
    return body


def load(body, *args):
    return run("loadtest-check.py", {"results.json": body}, ["results.json", *args])


class LoadHeadlineOnAFailingRun(unittest.TestCase):
    def test_headline_of_a_run_over_its_thresholds_is_not_labelled_pass(self):
        rc, out, err = load(load_result(requests=3000, errors=258, p50_ms=7603.65, p99_ms=12639.66,
                                        p999_ms=13078.2, mean_ms=7249.32))
        self.assertEqual(rc, 1, out + err)
        self.assertEqual(len(lines_with(out, "LOAD-04", "FAIL")), 1, out)
        self.assertEqual(len(lines_with(out, "LOAD-05", "FAIL")), 1, out)
        self.assertEqual([line for line in out.splitlines() if line.startswith("PASS")], [], out)
        headline = lines_with(out, "LOAD-08", "INFO")
        self.assertEqual(len(headline), 1, out)
        self.assertIn("3000 requests", headline[0])

    def test_json_headline_of_a_failing_run_is_info(self):
        rc, out, err = load(load_result(p99_ms=900.0, p999_ms=950.0), "--json")
        self.assertEqual(rc, 1, out + err)
        severities = {f["id"]: f["severity"] for f in json.loads(out)["findings"]}
        self.assertEqual(severities.get("LOAD-05"), "FAIL")
        self.assertEqual(severities.get("LOAD-08"), "INFO")

    def test_docs_say_when_the_headline_is_pass_and_when_info(self):
        doc = read("scripts/loadtest-check.py").split('"""')[1]
        entry = [line for line in doc.splitlines() if line.startswith("- LOAD-08")]
        self.assertEqual(len(entry), 1, doc)
        self.assertIn("INFO", doc[doc.index("- LOAD-08"):doc.index("- LOAD-08") + 400])
        self.assertIn("LOAD-08", read("load-testing/references/loadtest-check.md"))


class LoadHeadlineGuard(unittest.TestCase):
    def test_passing_run_keeps_the_pass_headline(self):
        rc, out, err = load(load_result())
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(len(lines_with(out, "LOAD-08", "PASS")), 1, out)
        self.assertIn("1200 requests", out)

    def test_warning_only_run_keeps_the_pass_headline(self):
        body = load_result()
        del body["p999_ms"]
        rc, out, err = load(body)
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(len(lines_with(out, "LOAD-06", "WARN")), 1, out)
        self.assertEqual(len(lines_with(out, "LOAD-08", "PASS")), 1, out)

    def test_failing_run_still_exits_1_and_never_3(self):
        rc, out, err = load(load_result(errors=600))
        self.assertEqual(rc, 1, out + err)
        self.assertNotIn("Traceback", out + err)


# --------------------------------------------------------- launch-gate-check

MANDATORY = ("confirm-emails", "login-rate-limit", "restrict-api-keys", "secret-scanning",
             "protect-main-branch", "outdated-package-alerts", "dependency-audit", "key-list",
             "own-login-per-teammate", "least-access", "remove-access-on-leaving",
             "encryption-at-rest", "backup-restore-test", "security-headers", "privacy-policy",
             "data-collection-statement")
BY_SURFACE = {"leaked-passwords": "passwords", "min-password-length": "passwords",
              "captcha-signup": "public_signup", "signup-spike-alert": "public_signup",
              "auto-logout": "user_sessions", "restrict-redirects": "redirects",
              "lock-storage-buckets": "storage_buckets", "two-user-storage-test": "storage_buckets",
              "cap-upload-sizes": "uploads", "lock-registrar": "custom_domain",
              "payment-fraud-checks": "payments"}
HAS = {"passwords": True, "user_sessions": True, "public_signup": False, "redirects": False,
       "uploads": False, "storage_buckets": False, "payments": False, "custom_domain": False}


def gate_record(**status_of):
    """An internal tool: passwords and sessions, no other surface."""
    items = []
    for item_id in MANDATORY + tuple(BY_SURFACE):
        surface = BY_SURFACE.get(item_id)
        if surface and not HAS[surface]:
            item = {"id": item_id, "status": "inapplicable", "reason": "The product has no such surface."}
        else:
            item = {"id": item_id, "status": "passed"}
        if item_id in status_of:
            item = {"id": item_id, "status": status_of[item_id]}
        items.append(item)
    return {"product": "Blend batch log", "version": "1.0.0", "date": "2099-01-01", "surfaces": dict(HAS),
            "items": items,
            "launch_night": {"build_frozen": True, "rollback_ready": True, "privacy_policy_live": True,
                             "session_test_passed": True, "payment_test_passed": False,
                             "refusal_tests_passed": False}}


def gate(record):
    rc, out, err = run("launch-gate-check.py", {"launch-gate.json": record}, ["launch-gate.json", "--json"])
    return rc, json.loads(out)["findings"], out + err


class LaunchGateFixTextForAStatusThatIsNotOne(unittest.TestCase):
    def fix_for(self, item_id):
        rc, findings, text = gate(gate_record(**{item_id: "open"}))
        self.assertEqual(rc, 1, text)
        found = [f for f in findings if f["id"] == "LGC-04"]
        self.assertEqual(len(found), 1, text)
        self.assertIn(item_id, found[0]["message"])
        return found[0]["remediation"]

    def test_mandatory_item_is_not_told_it_may_be_inapplicable(self):
        fix = self.fix_for("confirm-emails")
        self.assertIn("passed", fix)
        self.assertIn("waive", fix)
        self.assertFalse(re.search(r"\bor inapplicable\b", fix), fix)
        self.assertIn("mandatory", fix)

    def test_item_whose_surface_the_product_has_is_not_told_it_may_be_inapplicable(self):
        fix = self.fix_for("auto-logout")
        self.assertIn("passed", fix)
        self.assertFalse(re.search(r"\bor inapplicable\b", fix), fix)
        self.assertIn("user_sessions", fix)

    def test_item_whose_surface_the_product_lacks_is_told_inapplicable_only(self):
        fix = self.fix_for("cap-upload-sizes")
        self.assertIn("inapplicable", fix)
        self.assertNotIn("passed", fix)
        self.assertNotIn("waive", fix)

    def test_following_the_fix_text_passes_the_gate(self):
        # The advice must lead to a passing record, not to a second failure.
        for item_id, status in (("confirm-emails", "passed"), ("auto-logout", "passed")):
            with self.subTest(item=item_id):
                rc, findings, text = gate(gate_record(**{item_id: status}))
                self.assertEqual(rc, 0, text)


class LaunchGateStatusGuard(unittest.TestCase):
    def test_unknown_status_still_fails_and_names_the_value(self):
        rc, findings, text = gate(gate_record(**{"key-list": "open"}))
        self.assertEqual(rc, 1, text)
        found = [f for f in findings if f["id"] == "LGC-04"]
        self.assertEqual(len(found), 1, text)
        self.assertIn("open", found[0]["message"])

    def test_surface_not_recorded_keeps_the_three_way_fix_text(self):
        record = gate_record(**{"cap-upload-sizes": "open"})
        del record["surfaces"]["uploads"]
        rc, findings, text = gate(record)
        self.assertEqual(rc, 1, text)
        fix = [f["remediation"] for f in findings if f["id"] == "LGC-04"]
        self.assertEqual(len(fix), 1, text)
        self.assertIn("passed, waived or inapplicable", fix[0])

    def test_internal_tool_record_passes(self):
        rc, findings, text = gate(gate_record())
        self.assertEqual(rc, 0, text)


# ------------------------------------------------------------- deploy-check

class DeployReferenceNamesEveryCheckTheScriptPrints(unittest.TestCase):
    def test_every_check_id_is_explained_in_the_reference(self):
        ids = sorted(set(re.findall(r'"(DEP-\d\d)": \("', read("scripts/deploy-check.py"))))
        self.assertGreaterEqual(len(ids), 7, ids)
        reference = read("safe-deployment/references/release-record.md")
        self.assertEqual([check for check in ids if check not in reference], [])


class DeploySummaryLineGuard(unittest.TestCase):
    def test_single_instance_record_prints_the_summary_line(self):
        record = {"version": "1.0.0",
                  "rollback_plan": {"mechanism": "stop the service and restore the backup",
                                    "target_revision": "service stopped, pre-deploy backup restored"},
                  "canary": {"steps": [100], "promote_error_rate": 0.005, "rollback_error_rate": 0.01,
                             "min_requests_per_step": 1000,
                             "thresholds_registered_at": "2026-12-12T21:26:51Z"},
                  "migration": {"has_migration": True, "destructive": False, "backward_compatible": True,
                                "same_release_as_dependent_code": True, "old_code_retired": False},
                  "flags": [], "freeze": {"in_freeze": False, "exception": None}}
        rc, out, err = run("deploy-check.py", {"release.json": record}, ["release.json"])
        self.assertEqual(rc, 0, out + err)
        self.assertEqual(len(lines_with(out, "DEP-07", "PASS")), 1, out)
        self.assertEqual(len(lines_with(out, "DEP-03", "WARN")), 2, out)
        rc, out, err = run("deploy-check.py", {"release.json": record}, ["release.json", "--strict"])
        self.assertEqual(rc, 1, out + err)


# ---------------------------------------------------------- verify-template

VERIFY = os.path.join(REPO, "examples", "ship-and-signal", "verify-template.py")


def verify(claims, *args):
    with tempfile.TemporaryDirectory() as root:
        path = os.path.join(root, "claims.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(claims, f)
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        proc = subprocess.run([sys.executable, VERIFY, path, *args], capture_output=True,
                              cwd=root, env=env, timeout=120)
        return (proc.returncode, proc.stdout.decode("utf-8", "replace"),
                proc.stderr.decode("utf-8", "replace"))


def counting_claim(contains, lines=1):
    """A claim whose command recomputes a count and prints it."""
    code = ("values = [10, 20, 31]; "
            + ("print('noise line'); " * (lines - 1))
            + "print('total', sum(values))")
    return {"id": "V-01", "statement": "the values add up to 60",
            "command": ["{python}", "-c", code], "contains": contains}


class VerifyShowsWhatTheCommandPrintedWhenContainsIsMissed(unittest.TestCase):
    def test_text_output_shows_the_output_that_did_not_match(self):
        rc, out, err = verify([counting_claim("total 60")])
        self.assertEqual(rc, 1, out + err)
        line = [l for l in out.splitlines() if l.startswith("FAIL V-01")]
        self.assertEqual(len(line), 1, out)
        self.assertIn("did not contain 'total 60'", line[0])
        self.assertIn("total 61", line[0])

    def test_json_reason_carries_the_output_too(self):
        rc, out, err = verify([counting_claim("total 60")], "--json")
        self.assertEqual(rc, 1, out + err)
        reason = json.loads(out)["results"][0]["reason"]
        self.assertIn("did not contain 'total 60'", reason)
        self.assertIn("total 61", reason)

    def test_long_output_is_cut_to_its_last_part_on_one_line(self):
        rc, out, err = verify([counting_claim("total 60", lines=200)])
        self.assertEqual(rc, 1, out + err)
        line = [l for l in out.splitlines() if l.startswith("FAIL V-01")]
        self.assertEqual(len(line), 1, out)
        self.assertIn("total 61", line[0])
        self.assertLess(len(line[0]), 500)

    def test_a_command_that_printed_nothing_says_so(self):
        claim = {"id": "V-02", "statement": "the file compiles", "contains": "ok",
                 "command": ["{python}", "-c", "compile('x = 1', 'x.py', 'exec')"]}
        rc, out, err = verify([claim])
        self.assertEqual(rc, 1, out + err)
        self.assertIn("the command printed nothing", out)

    def test_readme_says_a_failed_claim_shows_the_output(self):
        text = read("examples/ship-and-signal/README.md")
        self.assertIn("last 200 characters", text)


class VerifyContainsGuard(unittest.TestCase):
    def test_matching_output_still_passes(self):
        rc, out, err = verify([counting_claim("total 61")])
        self.assertEqual(rc, 0, out + err)
        self.assertIn("PASS V-01", out)
        self.assertIn("1 of 1 claims passed", out)

    def test_failing_exit_code_still_shows_its_error(self):
        claim = {"id": "V-03", "statement": "the sum is 60",
                 "command": ["{python}", "-c", "assert sum([10, 20, 31]) == 60, 'sum is 61'"]}
        rc, out, err = verify([claim])
        self.assertEqual(rc, 1, out + err)
        self.assertIn("exit 1", out)
        self.assertIn("sum is 61", out)


if __name__ == "__main__":
    unittest.main()
