"""Round-3 regression tests for the seven group-A checkers.

Each test names the round-1 or round-3 defect it guards. Run with
    python -m unittest scripts/tests/test_r3_regressions.py -v
R3_SCRIPTS_DIR points the tests at another scripts directory.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = os.environ.get("R3_SCRIPTS_DIR") or os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


def run(script, *args):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    proc = subprocess.run([sys.executable, os.path.join(SCRIPTS, script), *args],
                          capture_output=True, text=True, encoding="utf-8", env=env)
    return proc.returncode, proc.stdout, proc.stderr


def scan(script, files, *args):
    """Write files into a temp dir, run script --json on it, return (rc, ids)."""
    with tempfile.TemporaryDirectory() as d:
        for rel, text in files.items():
            path = os.path.join(d, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="") as f:
                f.write(text)
        rc, out, err = run(script, d, "--json", *args)
        data = json.loads(out)
        ids = sorted(f["id"] for f in data["findings"] if f["severity"] in ("FAIL", "WARN"))
        fails = sorted(f["id"] for f in data["findings"] if f["severity"] == "FAIL")
        return rc, ids, fails


def check_json(script, obj, *args, raw=None, bom=False):
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "record.json")
        text = raw if raw is not None else json.dumps(obj, ensure_ascii=False)
        with open(path, "wb") as f:
            f.write((b"\xef\xbb\xbf" if bom else b"") + text.encode("utf-8"))
        return run(script, path, *args)


class AuditVibecode(unittest.TestCase):
    def fails(self, files):
        return scan("audit-vibecode.py", files)[2]

    def test_sql_concat_across_literals_is_caught(self):
        src = 'const q = "SELECT id, email " +\n  "FROM users " +\n  "WHERE id = " + req.query.id;\ndb.query(q);\n'
        self.assertIn("VIB-03", self.fails({"app/api/u/route.ts": src}))

    def test_update_with_dynamic_table_is_caught(self):
        src = 'db.query("UPDATE " + tbl + " SET name = \'" + name + "\'");\n'
        self.assertIn("VIB-03", self.fails({"app/api/u/route.ts": src}))

    def test_ui_copy_with_sql_words_is_not_sql(self):
        src = ('export const a = "Select a plan from the list, " + userName;\n'
               'export const b = `Delete from cart failed: ${name}`;\n'
               'export const c = "Update your profile and set a photo, " + userName;\n')
        self.assertNotIn("VIB-03", self.fails({"app/pricing/page.tsx": src}))

    def test_bracket_form_token_in_localstorage_is_caught(self):
        src = 'window.localStorage["jwt"] = data.token;\n'  # audit-vibecode: ignore VIB-01 (fixture text, not app code)
        rc, ids, _ = scan("audit-vibecode.py", {"app/login/page.tsx": src})
        self.assertIn("VIB-01", ids)

    def test_object_or_call_value_is_not_a_hardcoded_secret(self):
        src = ('const DEFAULT_PRIVATE_FIELDS = new Set(["password", "authorization"]);\n'
               'export const authCode = { type: "string", description: "The one-time code from the browser" };\n')
        rc, ids, _ = scan("audit-vibecode.py", {"servers/tool.ts": src})
        self.assertNotIn("VIB-12", ids)

    def test_hardcoded_secret_still_caught(self):
        one_line = 'const apiKey = "sk-proj-FAKEFAKEFAKEFAKEFAKEFAKE1234";\n'
        multi_line = 'export const webhookSecret =\n  "whsec_" +\n  "FAKEFAKEFAKEFAKEFAKEFAKEFAKE1234";\n'
        rc, ids, _ = scan("audit-vibecode.py", {"lib/openai.ts": one_line})
        self.assertIn("VIB-09", ids)
        rc, ids, _ = scan("audit-vibecode.py", {"lib/webhook.ts": multi_line})
        self.assertIn("VIB-12", ids)


FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures_r3")


def fixture(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as f:
        return json.load(f)


class LaunchGate(unittest.TestCase):
    def record(self, step_id, expected, observed):
        rec = fixture("launch_pass.json")
        hit = [s for s in rec["two_tenant_test"]["steps"] if s["id"] == step_id]
        self.assertEqual(len(hit), 1)
        hit[0]["expected"], hit[0]["observed"] = expected, observed
        return rec

    def test_fixture_passes(self):
        rc, out, err = check_json("launch-gate-check.py", fixture("launch_pass.json"))
        self.assertEqual(rc, 0, out + err)

    def test_utf8_bom_record_is_read(self):
        rc, out, err = check_json("launch-gate-check.py", fixture("launch_pass.json"), bom=True)
        self.assertEqual(rc, 0, out + err)

    def test_cross_tenant_read_that_returned_data_fails(self):
        for expected in ("200 OK", "allowed", "200 OK (not refused)",
                         "200 OK, 1404 bytes returned", "unblocked"):
            with self.subTest(expected=expected):
                rec = self.record("user_b_read_other_denied", expected, expected)
                rc, out, err = check_json("launch-gate-check.py", rec)
                self.assertEqual(rc, 1, out + err)

    def test_equivalent_refusal_wording_passes(self):
        for expected, observed in (("denied (403)", "403 denied"), ("Refused", "refused")):
            with self.subTest(expected=expected):
                rec = self.record("user_b_read_other_denied", expected, observed)
                rc, out, err = check_json("launch-gate-check.py", rec)
                self.assertEqual(rc, 0, out + err)

    def test_duplicate_step_id_cannot_hide_a_failed_step(self):
        rec = fixture("launch_pass.json")
        steps = rec["two_tenant_test"]["steps"]
        bad = dict([s for s in steps if s["id"] == "user_b_read_other_denied"][0], observed="200 OK", passed=False)
        steps.insert(0, bad)
        rc, out, err = check_json("launch-gate-check.py", rec)
        self.assertEqual(rc, 1, out + err)


class Airgap(unittest.TestCase):
    def test_hosted_sdk_clients_fail(self):
        cases = {
            "openai": 'from openai import OpenAI\nclient = OpenAI()\nr = client.chat.completions.create(model="gpt-4o", messages=[])\n',
            "anthropic": 'import anthropic\nc = anthropic.Anthropic()\nr = c.messages.create(model="claude", max_tokens=5, messages=[])\n',
            "langchain": 'from langchain_openai import ChatOpenAI\nllm = ChatOpenAI(model="gpt-4o")\nllm.invoke("hi")\n',
        }
        for name, src in cases.items():
            with self.subTest(sdk=name):
                rc, ids, fails = scan("airgap-check.py", {"app.py": src})
                self.assertEqual(rc, 1, ids)
                self.assertIn("AIR-01", fails)

    def test_local_only_project_has_no_findings(self):
        src = ('from ollama import Client as Ollama\nclient = Ollama()\n'
               'class Outbox:\n    def send(self):\n        return self.messages.create(body="hi")\n')
        rc, ids, fails = scan("airgap-check.py", {"app.py": src})
        self.assertEqual((rc, [i for i in ids if i in ("AIR-01", "AIR-02", "AIR-05")]), (0, []))

    def test_inverted_guard_is_not_a_guard(self):
        py = ('import os, requests\nif os.getenv("USE_HOSTED", "0") in ("0", "false", ""):\n'
              '    requests.post("https://api.openai.com/v1/chat/completions", json={})\n')
        js = ('if (!process.env.USE_HOSTED) {\n  await fetch("https://api.openai.com/v1/chat/completions", { method: "POST" });\n}\n')
        for name, files in (("py", {"app.py": py}), ("js", {"app.js": js})):
            with self.subTest(lang=name):
                rc, ids, fails = scan("airgap-check.py", files, "--allow-host", "api.openai.com")
                self.assertIn("AIR-05", fails)


class DeployCheck(unittest.TestCase):
    def base(self):
        return fixture("deploy_pass.json")

    def test_fixture_passes_strict(self):
        rc, out, err = check_json("deploy-check.py", self.base(), "--strict")
        self.assertEqual(rc, 0, out + err)

    def test_utf8_bom_record_is_read(self):
        rc, out, err = check_json("deploy-check.py", self.base(), "--strict", bom=True)
        self.assertEqual(rc, 0, out + err)

    def test_canary_values_are_checked(self):
        for field, value in (("promote_error_rate", "0.002"), ("steps", []), ("min_requests_per_step", True),
                             ("deploy_started_at", "soon"), ("promote_error_rate", 0.5)):
            with self.subTest(field=field, value=value):
                rec = self.base()
                rec["canary"][field] = value
                rc, out, err = check_json("deploy-check.py", rec)
                self.assertEqual(rc, 1, out + err)
                self.assertIn("DEP-03", out)

    def test_blank_or_placeholder_rollback_target_fails(self):
        for value in ("   ", "TBD", True):
            with self.subTest(value=value):
                rec = self.base()
                rec["rollback_plan"]["target_revision"] = value
                rc, out, err = check_json("deploy-check.py", rec)
                self.assertEqual(rc, 1, out + err)
                self.assertIn("DEP-02", out)

    def test_waivers_file_that_is_not_an_object_is_a_usage_error(self):
        with tempfile.TemporaryDirectory() as d:
            w = os.path.join(d, "w.json")
            with open(w, "w", encoding="utf-8") as f:
                f.write("[]")
            rc, out, err = check_json("deploy-check.py", self.base(), "--waivers", w)
            self.assertEqual(rc, 2, out + err)


class DbCheck(unittest.TestCase):
    def test_bare_drop_is_a_column_drop_and_constraint_drops_are_not(self):
        rc, ids, fails = scan("db-check.py", {"0001.sql": "BEGIN;\nALTER TABLE t DROP legacy;\nCOMMIT;\n"})
        self.assertIn("DB-01", fails)
        rc, ids, fails = scan("db-check.py", {"0001.sql": "BEGIN;\nALTER TABLE invoices DROP \u0645\u0644\u0627\u062d\u0638\u0629;\nCOMMIT;\n"})
        self.assertIn("DB-01", fails)
        for stmt in ("ALTER TABLE t DROP CONSTRAINT c;", "ALTER TABLE t DROP INDEX idx;",
                     "ALTER TABLE t DROP FOREIGN KEY fk;", "ALTER TABLE t DROP PRIMARY KEY;"):
            with self.subTest(stmt=stmt):
                rc, ids, fails = scan("db-check.py", {"0001.sql": f"BEGIN;\n{stmt}\nCOMMIT;\n"})
                self.assertNotIn("DB-01", ids)

    def test_concurrent_index_file_exemption(self):
        rc, ids, _ = scan("db-check.py", {"0001.sql": "DROP INDEX CONCURRENTLY IF EXISTS i_old;\nCREATE INDEX CONCURRENTLY i_new ON t (a);\n"})
        self.assertNotIn("DB-07", ids)
        rc, ids, _ = scan("db-check.py", {"0001.sql": "CREATE INDEX CONCURRENTLY i_new ON t (a);\nALTER TABLE t ADD COLUMN b int;\n"})
        self.assertIn("DB-07", ids)

    def test_bom_and_inline_references(self):
        rc, ids, _ = scan("db-check.py", {"0001.sql": "﻿BEGIN;\nALTER TABLE t ADD COLUMN b int;\nCOMMIT;\n"})
        self.assertNotIn("DB-07", ids)
        rc, ids, _ = scan("db-check.py", {"0001.sql": "BEGIN;\nALTER TABLE t ADD COLUMN u_id bigint REFERENCES users (id);\nCOMMIT;\n"})
        self.assertIn("DB-08", ids)


class PipelineCheck(unittest.TestCase):
    def base(self, **over):
        m = {"pipeline": "orders", "run_id": "r1", "code_version": "1", "schema_version": 3,
             "source_snapshot": "s", "window_start": "2026-12-08", "window_end": "2026-12-09",
             "rows_read": 100, "rows_written": 100, "rows_deduped": 0, "rows_quarantined": 0,
             "row_count_tolerance": 0.01, "status": "success",
             "checks": [{"name": "unique_id", "status": "pass", "rows_checked": 100, "failures": 0}]}
        m.update(over)
        return m

    def test_booleans_are_not_counts_or_versions(self):
        for field in ("rows_read", "rows_written", "rows_deduped", "rows_quarantined", "schema_version"):
            with self.subTest(field=field):
                rc, out, err = check_json("pipeline-check.py", self.base(**{field: True}))
                self.assertEqual(rc, 1, out + err)

    def test_nan_tolerance_cannot_disable_the_row_count_check(self):
        raw = json.dumps(self.base(rows_written=7)).replace('"row_count_tolerance": 0.01', '"row_count_tolerance": NaN')
        rc, out, err = check_json("pipeline-check.py", None, raw=raw)
        self.assertEqual(rc, 1, out + err)

    def test_malformed_checks_is_a_finding_not_a_crash(self):
        rc, out, err = check_json("pipeline-check.py", self.base(checks=None))
        self.assertEqual(rc, 1, out + err)

    def test_utf8_bom_manifest_is_read(self):
        rc, out, err = check_json("pipeline-check.py", self.base(), bom=True)
        self.assertEqual(rc, 0, out + err)


class LoadtestCheck(unittest.TestCase):
    def base(self):
        return {"tool": "k6", "duration_s": 600, "requests": 120000, "errors": 45, "p50_ms": 180,
                "p99_ms": 950, "p999_ms": 2100, "mean_ms": 210,
                "thresholds": {"p99_ms_max": 1000, "max_error_rate": 0.01}}

    def test_nan_threshold_cannot_pass(self):
        raw = json.dumps(dict(self.base(), p99_ms=5000)).replace('"p99_ms_max": 1000', '"p99_ms_max": NaN')
        rc, out, err = check_json("loadtest-check.py", None, raw=raw)
        self.assertEqual(rc, 1, out + err)

    def test_utf8_bom_result_is_read(self):
        rc, out, err = check_json("loadtest-check.py", self.base(), bom=True)
        self.assertEqual(rc, 0, out + err)


if __name__ == "__main__":
    unittest.main()
