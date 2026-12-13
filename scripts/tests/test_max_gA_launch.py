"""Max-test regressions for scripts/launch-gate-check.py (group gA).

Each record is written to a temp dir and the validator runs as a
subprocess with --json. Standard library only, no network. Run from the
repo root:

    python3 -m unittest scripts.tests.test_max_gA_launch -v

Classes named ...Guard hold behaviour that was already right before
this patch and must stay right.
"""

import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
from datetime import date, timedelta

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
SCRIPT = os.path.join(REPO, "scripts", "launch-gate-check.py")
SCHEMA = os.path.join(REPO, "launch-security-checklist", "references", "launch-gate-schema.md")
TODAY = date.today()

SURFACES = ("public_signup", "user_sessions", "redirects", "uploads", "storage_buckets", "payments",
            "custom_domain", "passwords")
MANDATORY = ("confirm-emails", "restrict-api-keys", "secret-scanning", "protect-main-branch",
             "outdated-package-alerts", "key-list", "own-login-per-teammate", "remove-access-on-leaving",
             "privacy-policy", "data-collection-statement", "login-rate-limit", "dependency-audit", "least-access",
             "encryption-at-rest", "backup-restore-test", "security-headers")
BY_SURFACE = {"leaked-passwords": "passwords", "min-password-length": "passwords",
              "captcha-signup": "public_signup", "auto-logout": "user_sessions",
              "restrict-redirects": "redirects", "signup-spike-alert": "public_signup",
              "lock-storage-buckets": "storage_buckets", "two-user-storage-test": "storage_buckets",
              "cap-upload-sizes": "uploads", "lock-registrar": "custom_domain",
              "payment-fraud-checks": "payments"}
STEPS = (("user_a_read_own", "allowed"), ("user_b_read_other_denied", "refused"), ("user_b_read_own", "allowed"),
         ("user_b_write_other_denied", "refused"), ("invoice_unchanged_after_denied_write", "unchanged"))


def record():
    """A passing record for a product with every surface, launching in 30 days."""
    return {
        "product": "Invoice Desk",
        "version": "1.4.0",
        "date": (TODAY + timedelta(days=30)).isoformat(),
        "surfaces": {key: True for key in SURFACES},
        "items": [{"id": item_id, "status": "passed"} for item_id in MANDATORY + tuple(BY_SURFACE)],
        "two_tenant_test": {"steps": [{"id": step_id, "expected": outcome, "observed": outcome, "passed": True}
                                      for step_id, outcome in STEPS]},
        "launch_night": {"build_frozen": True, "rollback_ready": True, "privacy_policy_live": True,
                         "session_test_passed": True, "payment_test_passed": True, "refusal_tests_passed": True},
    }


def item(rec, item_id):
    return next(entry for entry in rec["items"] if entry["id"] == item_id)


def waive(rec, item_id="backup-restore-test", **fields):
    waiver = {"reason": "restore drill is booked for the week after launch",
              "risk": "an untested restore may fail when it is needed",
              "approver": "Dana Okafor, CTO",
              "expires": (TODAY + timedelta(days=60)).isoformat()}
    waiver.update(fields)
    item(rec, item_id).update(status="waived", waiver=waiver)
    return rec


def run(rec=None, raw=None, args=()):
    """Run the validator on a record (or raw text); return (exit code, parsed JSON or None, stdout, stderr)."""
    with tempfile.TemporaryDirectory() as root:
        path = os.path.join(root, "launch-gate.json")
        with open(path, "w", encoding="utf-8") as handle:
            handle.write(raw if raw is not None else json.dumps(rec))
        proc = subprocess.run([sys.executable, SCRIPT, path, "--json", *args], capture_output=True, text=True,
                              encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"}, timeout=120)
    try:
        parsed = json.loads(proc.stdout)
    except ValueError:
        parsed = None
    return proc.returncode, parsed, proc.stdout, proc.stderr


def findings(parsed, cid):
    return [entry for entry in parsed["findings"] if entry["id"] == cid]


class GateCase(unittest.TestCase):
    def assert_fails(self, rec, cid, field=None, raw=None):
        code, parsed, out, err = run(rec, raw=raw)
        self.assertEqual(code, 1, out + err)
        hits = findings(parsed, cid)
        self.assertTrue(hits, f"no {cid} finding: {out}")
        if field is not None:
            self.assertIn(field, [entry["field"] for entry in hits], out)
        return hits

    def assert_passes(self, rec, raw=None, args=("--strict",)):
        code, parsed, out, err = run(rec, raw=raw, args=args)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(parsed["findings"], [], out)


class PlaceholderText(GateCase):
    """A waiver or a reason that only holds a placeholder is not a written reason."""

    PLACEHOLDERS = ("TBD", "tbd.", "n/a", "N/A", "-", "--", "?", "TODO", "todo: fill in", "none", "null", "xxx",
                    "tba", "...", "FIXME", "placeholder", "unknown")

    def test_waiver_fields_holding_a_placeholder_fail(self):
        for key in ("reason", "risk", "approver"):
            for value in self.PLACEHOLDERS:
                with self.subTest(key=key, value=value):
                    rec = waive(record(), **{key: value})
                    index = rec["items"].index(item(rec, "backup-restore-test"))
                    self.assert_fails(rec, "LGC-05", f"items[{index}].waiver.{key}")

    def test_inapplicable_reason_holding_a_placeholder_fails(self):
        for value in self.PLACEHOLDERS:
            with self.subTest(value=value):
                rec = record()
                rec["surfaces"]["payments"] = False
                rec["launch_night"]["payment_test_passed"] = False
                item(rec, "payment-fraud-checks").update(status="inapplicable", reason=value)
                self.assert_fails(rec, "LGC-06")

    def test_product_or_version_holding_a_placeholder_fails(self):
        for key in ("product", "version"):
            for value in ("TODO", "tbd", "n/a", "-", "xxx"):
                with self.subTest(key=key, value=value):
                    rec = record()
                    rec[key] = value
                    self.assert_fails(rec, "LGC-01", key)

    def test_the_placeholder_finding_says_what_to_write(self):
        rec = waive(record(), reason="TBD")
        hit = self.assert_fails(rec, "LGC-05")[0]
        self.assertIn("placeholder", hit["message"])
        self.assertIn("reason", hit["remediation"])


class PlaceholderTextGuard(GateCase):
    """Real text that merely contains such a word still passes."""

    def test_real_waiver_text_passes(self):
        for key, value in (("reason", "restore drill is booked for 2027-01-10, after launch"),
                           ("reason", "No backup exists yet: the database is recreated from seed data"),
                           ("risk", "none of the uploads are scanned until the vendor contract starts"),
                           ("risk", "Unknown restore time if the primary region is lost"),
                           ("approver", "N. A. Haddad"),
                           ("approver", "Todd Null (Head of Engineering)"),
                           ("approver", "CTO")):
            with self.subTest(key=key, value=value):
                self.assert_passes(waive(record(), **{key: value}))

    def test_real_inapplicable_reason_passes(self):
        for value in ("the product takes no payments", "Not applicable: billing is handled by the reseller",
                      "no payments (n/a for the free tier)"):
            with self.subTest(value=value):
                rec = record()
                rec["surfaces"]["payments"] = False
                rec["launch_night"]["payment_test_passed"] = False
                item(rec, "payment-fraud-checks").update(status="inapplicable", reason=value)
                self.assert_passes(rec)

    def test_real_product_names_and_versions_pass(self):
        for key, value in (("product", "Todo List Pro"), ("product", "NA Logistics"), ("product", "X"),
                           ("version", "0.1.0-rc.1"), ("version", "2026.12"), ("version", "v1")):
            with self.subTest(key=key, value=value):
                rec = record()
                rec[key] = value
                self.assert_passes(rec)


class WaiverAndLaunchDate(GateCase):
    def test_waiver_that_runs_out_before_the_launch_date_fails(self):
        rec = waive(record(), expires=(TODAY + timedelta(days=5)).isoformat())
        index = rec["items"].index(item(rec, "backup-restore-test"))
        hit = self.assert_fails(rec, "LGC-05", f"items[{index}].waiver.expires")[0]
        self.assertIn("before the launch date", hit["message"])

    def test_waiver_that_runs_out_the_day_before_launch_fails(self):
        rec = waive(record(), expires=(TODAY + timedelta(days=29)).isoformat())
        self.assert_fails(rec, "LGC-05")


class WaiverAndLaunchDateGuard(GateCase):
    def test_waiver_valid_on_the_launch_date_passes(self):
        for days in (30, 31, 90):
            with self.subTest(days=days):
                self.assert_passes(waive(record(), expires=(TODAY + timedelta(days=days)).isoformat()))

    def test_expired_waiver_still_fails_as_expired(self):
        rec = waive(record(), expires=(TODAY - timedelta(days=1)).isoformat())
        hit = self.assert_fails(rec, "LGC-05")[0]
        self.assertIn("expired", hit["message"])

    def test_record_without_a_valid_date_reports_the_date_not_the_waiver(self):
        rec = waive(record())
        rec["date"] = "next Friday"
        code, parsed, out, err = run(rec)
        self.assertEqual(code, 1, out + err)
        self.assertTrue(findings(parsed, "LGC-01"), out)
        self.assertFalse(findings(parsed, "LGC-05"), out)


class UnknownSurface(GateCase):
    """A surface key the skill does not define is not silently dropped."""

    def test_unknown_surface_key_warns(self):
        rec = record()
        rec["surfaces"]["mobile_app"] = True
        code, parsed, out, err = run(rec)
        self.assertEqual(code, 0, out + err)
        hits = findings(parsed, "LGC-09")
        self.assertEqual([entry["field"] for entry in hits], ["surfaces.mobile_app"], out)
        self.assertEqual(hits[0]["severity"], "WARN")

    def test_unknown_surface_key_fails_under_strict(self):
        rec = record()
        rec["surfaces"]["storage_bucket"] = False
        code, parsed, out, err = run(rec, args=("--strict",))
        self.assertEqual(code, 1, out + err)
        self.assertTrue(findings(parsed, "LGC-09"), out)


class DuplicateKeys(GateCase):
    """JSON keeps the last of two equal keys, so a record could show one value to a reader and another to the check."""

    def _raw(self, mutate):
        return mutate(json.dumps(record(), indent=1))

    def test_item_with_two_status_keys_fails(self):
        raw = self._raw(lambda text: text.replace(
            '"id": "backup-restore-test",\n   "status": "passed"',
            '"id": "backup-restore-test",\n   "status": "waived",\n   "status": "passed"', 1))
        self.assertIn('"status": "waived"', raw)
        hit = self.assert_fails(None, "LGC-01", raw=raw)[0]
        self.assertIn("status", hit["message"])
        self.assertIn("twice", hit["message"])

    def test_surface_named_twice_fails(self):
        raw = self._raw(lambda text: text.replace('"payments": true', '"payments": true,\n  "payments": false', 1))
        self.assertIn('"payments": false', raw)
        self.assert_fails(None, "LGC-01", raw=raw)

    def test_top_level_key_named_twice_fails(self):
        raw = self._raw(lambda text: text.replace('"launch_night": {', '"launch_night": {"build_frozen": false},\n '
                                                  '"launch_night": {', 1))
        self.assert_fails(None, "LGC-01", raw=raw)

    def test_step_with_two_passed_keys_fails(self):
        raw = self._raw(lambda text: text.replace('"passed": true', '"passed": false,\n    "passed": true', 1))
        self.assert_fails(None, "LGC-01", raw=raw)


class DuplicateKeysGuard(GateCase):
    def test_the_same_key_in_different_objects_passes(self):
        self.assert_passes(None, raw=json.dumps(record(), indent=1))


class UnreadableInput(unittest.TestCase):
    def test_deeply_nested_json_exits_2_with_one_line(self):
        for raw in ("[" * 100000, "[" * 100000 + "]" * 100000, '{"a":' * 50000 + "1" + "}" * 50000):
            with self.subTest(length=len(raw)):
                code, parsed, out, err = run(raw=raw)
                self.assertEqual(code, 2, err[-300:])
                self.assertEqual(out, "")
                self.assertEqual(len(err.strip().splitlines()), 1, err[-300:])
                self.assertNotIn("Traceback", err)
                self.assertNotIn("internal error", err)


class LongTextIsNotEchoedWhole(GateCase):
    """The check names field paths; a long free-text value is cut, so a pasted response body is not copied out."""

    def test_long_observed_text_is_cut_in_the_finding(self):
        rec = record()
        body = "the invoice body came back with " + "customer-data " * 40 + "END-OF-BODY-7c1e"
        step = rec["two_tenant_test"]["steps"][1]
        step["observed"] = body
        code, parsed, out, err = run(rec)
        self.assertEqual(code, 1, out + err)
        self.assertTrue(findings(parsed, "LGC-07"), out)
        self.assertNotIn("END-OF-BODY-7c1e", out)

    def test_long_status_and_item_id_are_cut(self):
        rec = record()
        rec["items"][0]["status"] = "passed " + "x" * 400 + " END-STATUS-51aa"
        rec["items"].append({"id": "made-up-" + "y" * 400 + "-END-ID-88d0", "status": "passed"})
        code, parsed, out, err = run(rec)
        self.assertEqual(code, 1, out + err)
        self.assertNotIn("END-STATUS-51aa", out)
        self.assertNotIn("END-ID-88d0", out)


class LongTextGuard(GateCase):
    def test_short_observed_text_is_still_shown(self):
        rec = record()
        rec["two_tenant_test"]["steps"][1]["observed"] = "allowed (200)"
        hit = self.assert_fails(rec, "LGC-07")[0]
        self.assertIn("allowed (200)", hit["message"])


class DocsNameTheNewRules(unittest.TestCase):
    def test_schema_reference_names_them(self):
        with open(SCHEMA, encoding="utf-8") as handle:
            text = handle.read()
        for phrase in ("placeholder", "`TBD`", "before the launch date", "twice", "LGC-09"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, text)

    def test_docstring_no_longer_says_it_prints_nothing_of_the_record(self):
        with open(SCRIPT, encoding="utf-8") as handle:
            text = handle.read()
        self.assertNotIn("never prints the record's contents beyond a", text)
        self.assertIn("placeholder", text.split('"""')[1])


if __name__ == "__main__":
    unittest.main()
