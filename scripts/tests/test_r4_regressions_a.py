"""Round-4 regression tests, group A: pre-tool-guard.py, launch-gate-check.py and deploy-check.py.

Each test names the round-4 finding it guards. Every guard command below is input text for the hook: it is put in the
payload and judged, never run. Run with
    python -m unittest scripts/tests/test_r4_regressions_a.py -v
R3_SCRIPTS_DIR points the launch-gate and deploy tests at another scripts directory.
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from guard_helpers import ALLOWED, DecideCase  # noqa: E402

SCRIPTS = os.environ.get("R3_SCRIPTS_DIR") or os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))


def run(script, *args):
    env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    proc = subprocess.run([sys.executable, os.path.join(SCRIPTS, script), *args],
                          capture_output=True, text=True, encoding="utf-8", env=env)
    return proc.returncode, proc.stdout, proc.stderr


class GuardDestructive(DecideCase):
    """Blocks the round 3 head (2ed1d3c) made and the word-based rules lost, and one false block they added."""

    def test_sql_client_inside_a_container_or_pod_is_denied(self):
        self.deny_forms("Bash", [
            'docker exec db psql -c "DROP TABLE users"', 'podman exec db psql -c "DROP TABLE users"',
            'kubectl exec db-0 -- psql -c "DROP TABLE users"',
            "docker exec db psql -U app -c 'DROP SCHEMA public CASCADE'",
            'docker exec -it db psql -U app -c "DROP TABLE users"',
            'kubectl exec -it db-0 -n prod -- mysql -e "DROP DATABASE shop"',
            'docker exec db sh -c "psql -c \'DROP TABLE users\'"',
            'docker exec db psql -c "DELETE FROM users"'], "sql-destructive-cli")
        self.deny_forms("PowerShell", ['docker exec db psql -c "DROP TABLE users"'], "sql-destructive-cli")

    def test_container_commands_that_run_no_destructive_sql_pass(self):
        self.allow_forms("Bash", [
            "docker exec -i db psql < /dev/null", 'docker exec db psql -c "SELECT count(*) FROM users"',
            'kubectl exec db-0 -- psql -c "DELETE FROM sessions WHERE expires_at < now()"',
            'docker exec web grep -rn "DROP TABLE" migrations/', "docker exec web cat docs/psql.md",
            'docker logs db | grep "DROP TABLE"', "kubectl exec web-1 -- ls /var/lib/postgresql"], ALLOWED)

    def test_kubectl_delete_of_a_namespace_in_type_slash_name_form_is_denied(self):
        self.deny_forms("Bash", ["kubectl delete ns/prod", "kubectl delete namespace/production",
                                 "kubectl delete namespaces/prod", "kubectl -n x delete NS/prod"],
                        "infra-destructive")
        self.allow_forms("Bash", ["kubectl delete pod/web-1", "kubectl delete deploy/namespace-controller",
                                  "kubectl delete configmap/ns", "kubectl get ns/prod"], ALLOWED)

    def test_delete_with_its_where_on_the_next_line_passes(self):
        # 2ed1d3c and main allowed it. A reading that splits the command at the line break inside the quotes left
        # "psql -c DELETE FROM t" with no WHERE.
        self.allow_forms("Bash", [
            'psql -c "DELETE FROM t\nWHERE id=1"', 'mysql -e "DELETE FROM carts\n  WHERE updated_at < NOW()"',
            'psql -c "DELETE FROM t\nWHERE id=1" && echo done', "psql -c 'DELETE FROM t\n  -- old rows only\n  WHERE id=1'",
            'sudo -u postgres psql -c "DELETE FROM t\nWHERE id=1"', 'docker exec db psql -c "DELETE FROM t\nWHERE id=1"',
            'psql -c "DELETE FROM t WHERE id=1"'], ALLOWED)
        self.allow_forms("PowerShell", ['psql -c "DELETE FROM t\nWHERE id=1"'], ALLOWED)

    def test_delete_with_no_where_is_still_denied_on_one_line_or_many(self):
        self.deny_forms("Bash", [
            'psql -c "DELETE FROM users"', 'psql -c "DELETE FROM users\n"', 'psql -c "DELETE\nFROM users"',
            'psql -c "DELETE FROM users;\nSELECT 1 FROM t WHERE true"', 'psql -c "DELETE FROM users" && echo WHERE',
            'psql -c "SELECT 1;\nDELETE FROM users"', 'psql -c "DROP TABLE a\n, b"', "psql <<EOF\nDELETE FROM t;\nEOF",
            'psql -c "DELETE FROM t\nWHERE id=1" -c "DELETE FROM u"'], "sql-destructive-cli")
        self.deny_forms("PowerShell", ['psql -c "DELETE FROM users"'], "sql-destructive-cli")

    def test_where_inside_a_sql_comment_does_not_count(self):
        self.deny_forms("Bash", [
            "psql -c 'DELETE FROM users -- WHERE id=1'", 'psql -c "DELETE FROM users /* WHERE */"',
            'psql -c "DELETE FROM users /* WHERE\nid=1 */"', 'echo "DELETE FROM users -- WHERE id=1" | psql',
            "psql <<EOF\nDELETE FROM users -- WHERE id=1\n;\nEOF"], "sql-destructive-cli")
        self.allow_forms("Bash", [
            'psql -c "DELETE FROM users /* old rows */ WHERE id=1"', "psql -c 'DELETE FROM users WHERE id=1 -- one row'",
            "psql <<EOF\nDELETE FROM users -- one row\nWHERE id=1;\nEOF",
            'psql -c "DELETE FROM users WHERE id=1" --quiet'], ALLOWED)

    def test_aws_global_option_before_the_service_is_read(self):
        self.deny_forms("Bash", ["aws --profile prod s3 rm s3://b --recursive",
                                 "aws --region us-east-1 s3 rb s3://b --force",
                                 "aws s3 --profile prod rm s3://b --recursive",
                                 "aws --profile=prod s3 rm s3://b --recursive"], "infra-destructive")
        self.allow_forms("Bash", ["aws --profile prod s3 rm s3://b/one-file.txt", "aws --profile prod s3 ls s3://b",
                                  "aws --region us-east-1 s3 cp s3://b/k . --recursive",
                                  "aws s3 ls s3://prod-bucket --recursive"], ALLOWED)

    def test_split_spelling_of_git_branch_force_delete_is_denied(self):
        self.deny_forms("Bash", ["git branch -d -f master", "git branch --delete -f trunk",
                                 "git branch -d --force main", "git branch -f -d release"], "git-discard-tree")
        self.allow_forms("Bash", ["git branch -d feature/done", "git branch -d -f feature/old",
                                  "git branch -d main"], ALLOWED)


FIXTURES = os.path.join(os.path.dirname(os.path.abspath(__file__)), "fixtures_r3")


def fixture(name):
    with open(os.path.join(FIXTURES, name), encoding="utf-8") as f:
        return json.load(f)


def check_json(script, obj, *args, raw=None):
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "record.json")
        with open(path, "wb") as f:
            f.write((raw if raw is not None else json.dumps(obj, ensure_ascii=False)).encode("utf-8"))
        return run(script, path, *args)


READ_OTHER, WRITE_OTHER = "user_b_read_other_denied", "user_b_write_other_denied"
UNCHANGED, READ_OWN = "invoice_unchanged_after_denied_write", "user_a_read_own"


class LaunchGateObserved(unittest.TestCase):
    """LGC-07 reads a step result as a plain result or not at all: a keyword inside a sentence proves nothing."""

    def gate(self, step_id, expected, observed):
        rec = fixture("launch_pass.json")
        hit = [s for s in rec["two_tenant_test"]["steps"] if s["id"] == step_id]
        self.assertEqual(len(hit), 1)
        hit[0]["expected"], hit[0]["observed"] = expected, observed
        return check_json("launch-gate-check.py", rec)

    def test_observed_result_that_contradicts_the_expected_one_fails(self):
        # The 14 phrasings 2ed1d3c failed and 1eb452d passed because they hold the expected keyword.
        cases = [(READ_OTHER, "refused", observed) for observed in (
            "refused: false", "expected 403, got the invoice body", "leaked - should have been refused",
            "bypassed the block, file downloaded", "refused? nope, it returned the PDF",
            "denied for PUT only; GET returned the invoice", "403 on first try, invoice returned on retry",
            "rejection missing", "Refused=0", "unauthorized user saw Tenant A's invoice")]
        cases += [(UNCHANGED, "unchanged", observed) for observed in (
            "identical except the amount field", "unchanged: false", "same id, new total 0.00")]
        cases += [(WRITE_OTHER, "refused", "blocked in UI only; API call wrote the row")]
        self.assertEqual(len(cases), 14)
        for step_id, expected, observed in cases:
            with self.subTest(observed=observed):
                rc, out, err = self.gate(step_id, expected, observed)
                self.assertEqual(rc, 1, out + err)
                self.assertIn("LGC-07", out)
                self.assertIn(".observed", out)

    def test_honest_observed_results_pass(self):
        cases = [
            (READ_OTHER, "refused", "404 Not Found"), (READ_OTHER, "refused", "403 Forbidden - no body returned"),
            (WRITE_OTHER, "refused", "rejected, invoice not modified"),
            (UNCHANGED, "unchanged", "unchanged - no differences"),
            (UNCHANGED, "unchanged", "same as before, nothing changed"), (READ_OWN, "allowed", "allowed (200 OK)"),
            # wording the round 3 fixes already accepted
            (READ_OTHER, "refused", "REFUSED"), (READ_OTHER, "denied (403)", "403 denied"),
            (READ_OTHER, "forbidden (403)", "Forbidden"), (READ_OTHER, "refused", "access denied (HTTP 403)"),
            (READ_OWN, "Allowed", "allowed "), (READ_OWN, "200 OK", "200 OK")]
        for step_id, expected, observed in cases:
            with self.subTest(observed=observed):
                rc, out, err = self.gate(step_id, expected, observed)
                self.assertEqual(rc, 0, out + err)

    def test_negated_or_doubtful_wording_is_not_a_plain_result(self):
        for step_id, expected, observed in [
                (READ_OTHER, "refused", "not refused"), (READ_OTHER, "refused", "non-refused"),
                (READ_OTHER, "refused", "wasn't refused"), (READ_OTHER, "refused", "refused?"),
                (READ_OTHER, "refused", "rejection not found"), (READ_OTHER, "refused", "unblocked"),
                (READ_OTHER, "refused", "200 OK (not refused)"), (READ_OTHER, "refused", "refused then allowed"),
                (READ_OTHER, "refused", "1404 bytes"), (READ_OTHER, "refused", "no body returned"),
                (UNCHANGED, "unchanged", "not unchanged"), (UNCHANGED, "unchanged", "same? no"),
                (UNCHANGED, "unchanged", "unchanged, total differs"), (READ_OWN, "allowed", "allowed: no"),
                (READ_OWN, "allowed", "not allowed"), (READ_OWN, "allowed", "403")]:
            with self.subTest(observed=observed):
                rc, out, err = self.gate(step_id, expected, observed)
                self.assertEqual(rc, 1, out + err)

    def test_result_that_cannot_be_read_gets_a_message_asking_for_a_plain_result(self):
        rc, out, err = self.gate(READ_OTHER, "refused", "the API said no")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("two_tenant_test.steps[1].observed", out)
        self.assertIn("plain result", out)
        self.assertIn("'refused (403)'", out)

    def test_own_read_step_cannot_expect_a_failure(self):
        # Probe cases B11-B13: before, any wording passed an "allowed" step as long as it named no refusal.
        for wording in ("error", "disallowed", "500"):
            with self.subTest(wording=wording):
                rc, out, err = self.gate(READ_OWN, wording, wording)
                self.assertEqual(rc, 1, out + err)
                self.assertIn("LGC-07", out)


class DeployCheckR4(unittest.TestCase):
    def base(self):
        return fixture("deploy_pass.json")

    def with_waiver(self, record, waiver, *args, raw=None):
        """Run deploy-check on record.json with a one-entry waivers file beside it."""
        with tempfile.TemporaryDirectory() as d:
            path, wpath = os.path.join(d, "record.json"), os.path.join(d, "waivers.json")
            with open(path, "wb") as f:
                f.write((raw if raw is not None else json.dumps(record, ensure_ascii=False)).encode("utf-8"))
            with open(wpath, "w", encoding="utf-8") as f:
                json.dump({"waivers": [dict({"reason": "x", "owner": "o", "expires": "2099-01-01"}, **waiver)]}, f)
            return run("deploy-check.py", path, "--waivers", wpath, *args)

    def test_whole_number_float_sample_size_passes(self):
        # 2ed1d3c passed 3e4; the positive-integer check added after it failed every JSON float.
        text = json.dumps(self.base())
        self.assertIn('"min_requests_per_step": 30000', text)
        for literal in ("3e4", "30000.0", "3.0E+4", "30000"):
            with self.subTest(literal=literal):
                raw = text.replace('"min_requests_per_step": 30000', '"min_requests_per_step": ' + literal)
                rc, out, err = check_json("deploy-check.py", None, "--strict", raw=raw)
                self.assertEqual(rc, 0, out + err)

    def test_sample_size_that_is_not_a_positive_whole_number_fails(self):
        text = json.dumps(self.base())
        for literal in ("NaN", "Infinity", "-Infinity", "1e400", "-3e4", "-5", "0", "0.0", "true", "30000.5",
                        "0.5", '"30000"', "null", "[30000]"):
            with self.subTest(literal=literal):
                raw = text.replace('"min_requests_per_step": 30000', '"min_requests_per_step": ' + literal)
                rc, out, err = check_json("deploy-check.py", None, raw=raw)
                self.assertEqual(rc, 1, out + err)
                self.assertIn("FAIL  DEP-03", out)
                self.assertIn("min_requests_per_step", out)

    def test_waiver_cannot_hide_a_record_that_gives_no_evidence(self):
        # {not json with a DEP-01 waiver exited 0 with "Checked 0 required fields".
        for name, raw in (("not json", "{not json"), ("a list", "[]"), ("a string", '"release"'),
                          ("empty file", ""), ("empty object", "{}")):
            with self.subTest(record=name):
                rc, out, err = self.with_waiver(None, {"id": "DEP-01", "file": "record"}, raw=raw)
                self.assertEqual(rc, 1, out + err)
                self.assertIn("FAIL  DEP-01", out)
                self.assertNotIn("WAIVED", out)
                self.assertIn("1 failed, 0 warnings, 0 waived.", out)

    def test_unreadable_record_with_a_waiver_fails_in_json_output_too(self):
        rc, out, err = self.with_waiver(None, {"id": "DEP-01", "file": "record.json"}, "--json", raw="{not json")
        self.assertEqual(rc, 1, out + err)
        data = json.loads(out)
        self.assertEqual((data["failed"], data["waived"]), (1, 0))
        self.assertEqual([f["severity"] for f in data["findings"]], ["FAIL"])

    def test_waiver_with_an_empty_file_matches_nothing(self):
        rec = self.base()
        rec["rollback_plan"]["target_revision"] = "TBD"
        for blank in ("", "   "):
            with self.subTest(file=blank):
                rc, out, err = self.with_waiver(rec, {"id": "DEP-02", "file": blank})
                self.assertEqual(rc, 1, out + err)
                self.assertIn("FAIL  DEP-02", out)
                self.assertNotIn("WAIVED", out)
                self.assertIn("skipping waiver", err)

    def test_waiver_whose_file_or_id_is_not_text_is_skipped_with_a_message(self):
        rec = self.base()
        rec["rollback_plan"]["target_revision"] = "TBD"
        for waiver in ({"id": "DEP-02", "file": 5}, {"id": "DEP-02", "file": None}, {"id": "DEP-02", "file": ["r"]},
                       {"id": 2, "file": "record.json"}, {"id": "", "file": "record.json"}):
            with self.subTest(waiver=waiver):
                rc, out, err = self.with_waiver(rec, waiver)
                self.assertEqual(rc, 1, out + err)
                self.assertIn("FAIL  DEP-02", out)
                self.assertIn("skipping waiver", err)
                self.assertNotIn("internal error", err)

    def test_waiver_that_names_the_record_still_applies(self):
        rec = self.base()
        rec["rollback_plan"]["target_revision"] = "TBD"
        rc, out, err = self.with_waiver(rec, {"id": "DEP-02", "file": "record.json"})
        self.assertEqual(rc, 0, out + err)
        self.assertIn("WAIVED  DEP-02", out)
        self.assertIn("0 failed, 0 warnings, 1 waived.", out)


if __name__ == "__main__":
    unittest.main()
