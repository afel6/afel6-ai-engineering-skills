"""Regression tests for scripts/audit-vibecode.py.

Each test builds a small throwaway app in a temp dir, runs the audit, and
checks the findings. Run from the repo root:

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

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "audit-vibecode.py")
SCRIPT = os.path.normpath(SCRIPT)

spec = importlib.util.spec_from_file_location("audit_vibecode", SCRIPT)
audit = importlib.util.module_from_spec(spec)
spec.loader.exec_module(audit)


def run_audit(files, args=None):
    """Create an app from {relative path: content}, run the audit, return (code, out)."""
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
        for cid in audit.CHECKS:
            if f"  {cid}  " in line:
                found.add(cid)
    return found


class TestPrismaSql(unittest.TestCase):
    def test_safe_queryraw_template_is_not_flagged(self):
        # Prisma's $queryRaw tagged template parameterises values — safe.
        code, out = run_audit({
            "src/db.js": "const rows = await prisma.$queryRaw`SELECT * FROM users WHERE email = ${email}`;\n",
        })
        self.assertEqual(code, 0, out)
        self.assertNotIn("VIB-03", findings_of(out))

    def test_queryraw_unsafe_with_interpolation_is_flagged(self):
        code, out = run_audit({
            "src/db.js": "const rows = await prisma.$queryRawUnsafe`SELECT * FROM users WHERE id = ${userId}`;\n",
        })
        self.assertEqual(code, 1, out)
        self.assertIn("VIB-03", findings_of(out))

    def test_prisma_raw_is_flagged(self):
        code, out = run_audit({
            "src/db.js": "const frag = Prisma.raw(`ORDER BY ${sort}`);\n",
        })
        self.assertIn("VIB-03", findings_of(out))
        self.assertEqual(code, 1, out)  # raw fragments fail until waived or removed

    def test_js_concatenated_sql_is_flagged(self):
        code, out = run_audit({
            "src/db.js": "const q = \"SELECT * FROM users WHERE id = \" + userId;\n",
        })
        self.assertEqual(code, 1, out)
        self.assertIn("VIB-03", findings_of(out))

    def test_python_fstring_sql_through_variable_is_flagged(self):
        code, out = run_audit({
            "src/db.py": "sql = f\"SELECT * FROM users WHERE id = {user_id}\"\ncursor.execute(sql)\n",
        })
        self.assertEqual(code, 1, out)
        self.assertIn("VIB-03", findings_of(out))

    def test_python_parameterised_query_is_not_flagged(self):
        code, out = run_audit({
            "src/db.py": "cursor.execute(\"SELECT * FROM users WHERE id = %s\", (user_id,))\n",
        })
        self.assertEqual(code, 0, out)
        self.assertNotIn("VIB-03", findings_of(out))


class TestSecrets(unittest.TestCase):
    def test_firebase_public_key_is_not_flagged(self):
        code, out = run_audit({
            "src/config.js": "const firebaseConfig = { apiKey: import.meta.env.VITE_FIREBASE_API_KEY };\n",
        })
        self.assertEqual(code, 0, out)
        self.assertNotIn("VIB-02", findings_of(out))

    def test_real_frontend_secret_is_flagged(self):
        code, out = run_audit({
            "src/config.js": "const key = process.env.NEXT_PUBLIC_STRIPE_SECRET_KEY;\n",
        })
        self.assertEqual(code, 1, out)
        self.assertIn("VIB-02", findings_of(out))

    def test_hardcoded_secret_in_contest_file_is_not_skipped(self):
        # A file named contest.ts is production code, not a test file.
        code, out = run_audit({
            "src/contest.ts": "const API_KEY = \"sk-live-abcdefgh12345678\";\n",
        })
        self.assertIn("VIB-09", findings_of(out))

    def test_hardcoded_secret_in_test_file_is_skipped(self):
        code, out = run_audit({
            "tests/test_auth.py": "API_KEY = \"sk-live-abcdefgh12345678\"\n",
        })
        self.assertNotIn("VIB-09", findings_of(out))


class TestArtifactsAndOutput(unittest.TestCase):
    def test_css_map_is_flagged(self):
        code, out = run_audit({"dist/app.css.map": "{}\n"})
        self.assertEqual(code, 1, out)
        self.assertIn("VIB-07", findings_of(out))

    def test_inline_source_map_is_flagged(self):
        code, out = run_audit({
            "dist/app.js": "console.log(1);\n//# sourceMappingURL=data:application/json;base64,eyJ2ZXJzaW9uIjozfQ==\n",
        })
        self.assertEqual(code, 1, out)
        self.assertIn("VIB-07", findings_of(out))

    def test_jwt_alg_none_is_warning_only(self):
        code, out = run_audit({
            "src/auth.js": "const d = jwt.verify(t, s, { algorithms: ['none'] });\n",
        })
        self.assertIn("VIB-05", findings_of(out))
        self.assertEqual(code, 0, out)

    def test_json_output_parses(self):
        code, out = run_audit(
            {"src/auth.js": "const t = localStorage.getItem('access_token');\n"},
            args=["--json"],
        )
        data = json.loads(out)
        self.assertEqual(data["failed"], 1)
        self.assertEqual(data["findings"][0]["id"], "VIB-01")
        self.assertEqual(code, 1)

    def test_ignore_comment_suppresses_finding(self):
        code, out = run_audit({
            "src/auth.js": "const t = localStorage.getItem('access_token'); // audit-vibecode: ignore VIB-01\n",
        })
        self.assertEqual(code, 0, out)
        self.assertNotIn("VIB-01", findings_of(out))

    def test_clean_app_reports_scanned_files(self):
        code, out = run_audit({
            "src/app.py": "print('hello')\n",
        })
        self.assertEqual(code, 0, out)
        self.assertIn("Scanned 1 files", out)


if __name__ == "__main__":
    unittest.main()
