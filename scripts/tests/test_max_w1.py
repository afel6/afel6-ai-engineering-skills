"""Max-test wave 2 regressions for scripts/audit-vibecode.py (grader W1).

Five kinds of fault that a real FastAPI + React job found no rule for
(CORS open to every origin with credentials, raw HTML in React, debug
mode left on, passwords hashed with a fast hash, a session cookie
without its flags) are now checks VIB-13 to VIB-17. Each case is a small
project written to a temp dir; the script runs as a subprocess. Standard
library only, no network. Every credential-looking value is made up.

    python3 -m unittest scripts.tests.test_max_w1 -v

Classes named ...Guard hold behaviour that was already right before this
patch and must stay right: they are guards, not failing-first tests.
"""

import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
SCRIPT = os.path.join(REPO, "scripts", "audit-vibecode.py")
SKILL = os.path.join(REPO, "vibecode-security", "SKILL.md")
REFERENCE = os.path.join(REPO, "vibecode-security", "references", "audit-script.md")

sys.path.insert(0, HERE)
from test_max_w1_cases import HONEST, NEW_BAD  # noqa: E402

NEW_IDS = ("VIB-13", "VIB-14", "VIB-15", "VIB-16", "VIB-17")


def audit(files, args=("--json", "--strict")):
    """Write files (rel path -> text), run the audit, return (exit code, parsed JSON or None, stdout, stderr)."""
    with tempfile.TemporaryDirectory() as root:
        for rel, text in files.items():
            path = os.path.join(root, *rel.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="") as handle:
                handle.write(text)
        proc = subprocess.run([sys.executable, SCRIPT, root, *args], capture_output=True, text=True,
                              encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"}, timeout=120)
    try:
        parsed = json.loads(proc.stdout)
    except ValueError:
        parsed = None
    return proc.returncode, parsed, proc.stdout, proc.stderr


def ids(parsed):
    return sorted({entry["id"] for entry in parsed["findings"]})


def load_script():
    spec = importlib.util.spec_from_file_location("audit_vibecode_w1", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class AuditCase(unittest.TestCase):
    def assert_flags(self, files, cid):
        code, parsed, out, err = audit(files)
        self.assertIsNotNone(parsed, out + err)
        self.assertIn(cid, ids(parsed), out)
        self.assertEqual(code, 1, out + err)
        return parsed

    def assert_clean(self, files):
        code, parsed, out, err = audit(files)
        self.assertIsNotNone(parsed, out + err)
        self.assertEqual([(e["id"], e["file"], e["line"]) for e in parsed["findings"]], [], out)
        self.assertEqual(code, 0, out + err)


class PlantedFaultsOfTheFiveNewKinds(AuditCase):
    """One planted fault per project; the named check must fire and --strict must exit 1."""

    def test_each_planted_fault_is_reported_under_its_check(self):
        for name, (files, cid) in NEW_BAD.items():
            with self.subTest(case=name, check=cid):
                self.assert_flags(files, cid)

    def test_the_two_failing_kinds_fail_without_strict(self):
        # CORS open with credentials, a fast password hash and a session cookie without its flags are
        # failures: the run exits 1 with no --strict.
        for name in ("cors-fastapi-star-credentials", "md5-password", "cookie-flags-off"):
            with self.subTest(case=name):
                code, parsed, out, err = audit(NEW_BAD[name][0], ("--json",))
                self.assertEqual(code, 1, out + err)
                self.assertEqual(parsed["failed"], 1, out)

    def test_the_two_warning_kinds_pass_without_strict(self):
        # Raw HTML and debug mode are warnings ("look at this"): exit 0 without --strict, 1 with it.
        for name in ("inner-html-user-notes", "fastapi-debug-true"):
            with self.subTest(case=name):
                code, parsed, out, err = audit(NEW_BAD[name][0], ("--json",))
                self.assertEqual(code, 0, out + err)
                self.assertEqual((parsed["failed"], parsed["warnings"]), (0, 1), out)

    def test_a_finding_names_the_line_of_the_fault(self):
        parsed = self.assert_flags(NEW_BAD["inner-html-markdown"][0], "VIB-14")
        hit = [e for e in parsed["findings"] if e["id"] == "VIB-14"][0]
        self.assertEqual((hit["file"], hit["line"]), ("src/components/Comment.tsx", 6))
        parsed = self.assert_flags(NEW_BAD["cookie-flags-off"][0], "VIB-17")
        hit = [e for e in parsed["findings"] if e["id"] == "VIB-17"][0]
        self.assertEqual((hit["file"], hit["line"]), ("backend/main.py", 4))

    def test_an_ignore_comment_on_the_flagged_line_waives_a_new_check(self):
        files = {"backend/security.py": (
            "import hashlib\n\n"
            "def legacy_hash(password):\n"
            "    return hashlib.md5(password.encode()).hexdigest()  # audit-vibecode: ignore VIB-16\n")}
        self.assert_clean(files)
        files = {"src/Page.jsx": (
            "export const Page = ({ html }) => (\n"
            "  <div dangerouslySetInnerHTML={{ __html: html }} /> // audit-vibecode: ignore VIB-14\n"
            ");\n")}
        self.assert_clean(files)


class HonestProjectsGuard(AuditCase):
    """Sixteen honest projects (the shapes of a real FastAPI + React app among them) stay clean under --strict.

    Guard: all sixteen were clean before the new checks and must stay clean with them."""

    def test_every_honest_project_is_clean_under_strict(self):
        for name, files in HONEST.items():
            with self.subTest(case=name):
                self.assert_clean(files)


class NewChecksLeaveHonestCodeAlone(AuditCase):
    """The near misses of each new check: code that looks like the fault and is not one.

    Guard on the old script (no rule, so nothing fires); with the new rules these are the cases that
    decide whether a rule is worth having."""

    def test_cors_with_a_wildcard_and_no_credentials_passes(self):
        self.assert_clean({"api.py": (
            "from fastapi.middleware.cors import CORSMiddleware\n"
            "def wire(app):\n"
            "    app.add_middleware(CORSMiddleware, allow_origins=['*'], allow_credentials=False)\n")})

    def test_cors_with_credentials_and_named_origins_passes(self):
        self.assert_clean({"api.py": (
            "from fastapi.middleware.cors import CORSMiddleware\n"
            "def wire(app, settings):\n"
            "    app.add_middleware(CORSMiddleware, allow_origins=['https://app.example.org'], allow_credentials=True)\n"
            "    app.add_middleware(CORSMiddleware, allow_origins=settings.origins, allow_credentials=True)\n")})
        self.assert_clean({"server.js": (
            "app.use(cors({ origin: ['https://app.example.org'], credentials: true }));\n"
            "app.use(cors({ origin: (o, cb) => cb(null, allowed.has(o)), credentials: true }));\n"
            "fetch('/api/me', { credentials: 'include' });\n")})

    def test_raw_html_from_a_constant_or_a_sanitiser_passes(self):
        self.assert_clean({"src/A.tsx": (
            "import sanitizeHtml from 'sanitize-html';\n"
            "import { THEME_INIT_SCRIPT } from './theme';\n"
            "const NOTICE = `<b>Maintenance</b> tonight`;\n"
            "export const A = ({ body }) => (\n"
            "  <>\n"
            "    <script dangerouslySetInnerHTML={{ __html: THEME_INIT_SCRIPT }} />\n"
            "    <p dangerouslySetInnerHTML={{ __html: NOTICE }} />\n"
            "    <div dangerouslySetInnerHTML={{ __html: sanitizeHtml(body) }} />\n"
            "    <span dangerouslySetInnerHTML={{ __html: '&nbsp;' }} />\n"
            "  </>\n"
            ");\n")})

    def test_reading_the_html_property_in_a_ternary_is_not_a_raw_html_value(self):
        # React DOM's own code reads the property this way; a member access before a ternary's colon is
        # not an object key.
        self.assert_clean({"src/diff.js": (
            "export function changed(prevValue, key) {\n"
            "  return (null != prevValue ? prevValue.__html : void 0) !== key;\n"
            "}\n")})

    def test_debug_read_from_a_setting_and_a_dev_only_file_pass(self):
        self.assert_clean({"app.py": (
            "import os\nfrom flask import Flask\napp = Flask(__name__)\n"
            "app.run(debug=os.environ.get('FLASK_DEBUG') == '1')\n"
            "app.run(debug=False)\n")})
        self.assert_clean({"settings/dev.py": "DEBUG = True\n", "settings/base.py": "DEBUG = False\n"})
        self.assert_clean({"config.py": (
            "class Config:\n    DEBUG = False\n\n"
            "class DevelopmentConfig(Config):\n    DEBUG = True\n\n"
            "class TestingConfig(Config):\n    DEBUG = True\n")})
        # A verbosity switch in a command-line tool is not a web debug mode.
        self.assert_clean({"tools/convert.py": "DEBUG = True\n\ndef log(msg):\n    if DEBUG:\n        print(msg)\n"})

    def test_interactive_docs_alone_are_not_flagged(self):
        # A public API documents itself on purpose, and FastAPI() switches the docs on by default: a rule
        # for docs_url would flag every honest FastAPI app.
        self.assert_clean({"main.py": (
            "from fastapi import FastAPI\n"
            "app = FastAPI(title='Open tide tables', docs_url='/docs', openapi_url='/openapi.json')\n"
            "other = FastAPI()\n")})

    def test_a_fast_hash_of_something_that_is_not_a_password_passes(self):
        self.assert_clean({"a.py": (
            "import hashlib\n"
            "def etag(body):\n    return hashlib.md5(body).hexdigest()\n"
            "def digest(session_token):\n    return hashlib.sha256(session_token.encode()).hexdigest()\n")})

    def test_a_password_stretched_by_a_slow_function_passes(self):
        self.assert_clean({"a.py": (
            "import base64, hashlib, bcrypt\n"
            "def hash_password(password, salt):\n"
            "    return hashlib.pbkdf2_hmac('sha256', password.encode(), salt, 600000)\n"
            "def hash_long_password(password):\n"
            "    # bcrypt reads 72 bytes, so a long password is pre-hashed first (the bcrypt docs' own advice)\n"
            "    return bcrypt.hashpw(base64.b64encode(hashlib.sha256(password.encode()).digest()), bcrypt.gensalt())\n")})

    def test_the_pwned_passwords_range_lookup_passes(self):
        self.assert_clean({"a.js": (
            "const crypto = require('crypto');\n"
            "async function isPwned(password) {\n"
            "  const sha1 = crypto.createHash('sha1').update(password).digest('hex').toUpperCase();\n"
            "  const res = await fetch('https://api.pwnedpasswords.com/range/' + sha1.slice(0, 5));\n"
            "  return (await res.text()).includes(sha1.slice(5));\n"
            "}\n")})

    def test_a_weak_django_hasher_kept_only_to_upgrade_old_hashes_passes(self):
        self.assert_clean({"settings.py": (
            "PASSWORD_HASHERS = [\n"
            "    'django.contrib.auth.hashers.Argon2PasswordHasher',\n"
            "    'django.contrib.auth.hashers.MD5PasswordHasher',\n"
            "]\n")})

    def test_a_cookie_with_its_flags_or_flags_from_a_setting_passes(self):
        self.assert_clean({"a.py": (
            "def a(response, sid, settings):\n"
            "    response.set_cookie('session', sid, httponly=True, secure=True, samesite='lax')\n"
            "    response.set_cookie('session', sid, httponly=True, secure=settings.cookie_secure)\n"
            "    response.set_cookie('session', sid, **settings.cookie_flags)\n")})
        self.assert_clean({"a.js": (
            "res.cookie('session', sid, { httpOnly: true, secure: isProd, sameSite: 'lax' });\n"
            "res.cookie('session', sid, cookieOptions);\n"
            "res.setHeader('Set-Cookie', `session=${sid}; Path=/; HttpOnly; Secure; SameSite=Lax`);\n")})

    def test_a_cookie_that_is_not_a_session_cookie_passes(self):
        self.assert_clean({"a.py": (
            "def a(response, csrf_token):\n"
            "    response.set_cookie('theme', 'dark')\n"
            "    response.set_cookie('csrf_token', csrf_token, secure=True, samesite='strict')\n")})
        self.assert_clean({"a.js": "res.cookie('locale', 'ar');\ndocument.cookie = 'consent=1; path=/';\n"})

    def test_a_test_file_is_not_read_by_the_new_checks(self):
        self.assert_clean({"tests/test_app.py": (
            "import hashlib\n"
            "def make_user(client, password):\n"
            "    client.set_cookie('session', 'x')\n"
            "    return hashlib.md5(password.encode()).hexdigest()\n"),
            "app/a.py": "x = 1\n"})


class NewChecksAreDocumented(unittest.TestCase):
    """The skill's own files name each new check, with its severity, and say what is not read."""

    @classmethod
    def setUpClass(cls):
        cls.module = load_script()
        with open(SKILL, encoding="utf-8") as handle:
            cls.skill = handle.read()
        with open(REFERENCE, encoding="utf-8") as handle:
            cls.reference = handle.read()

    def test_the_script_has_the_five_new_checks(self):
        checks = self.module.CHECKS
        self.assertEqual([cid for cid in NEW_IDS if cid in checks], list(NEW_IDS))
        self.assertEqual([checks[cid][0] for cid in NEW_IDS], ["FAIL", "WARN", "WARN", "FAIL", "FAIL"])
        self.assertEqual(len(checks), 16)
        self.assertNotIn("VIB-11", checks)

    def test_the_docstring_lists_each_new_check_with_its_severity(self):
        doc = self.module.__doc__
        for cid in NEW_IDS:
            with self.subTest(check=cid):
                severity = self.module.CHECKS[cid][0]
                self.assertRegex(doc, r"%s\s+%s\b" % (cid, severity))

    def test_the_reference_has_a_bullet_for_each_new_check(self):
        for cid in NEW_IDS:
            with self.subTest(check=cid):
                self.assertTrue(any(line.startswith("- " + cid) for line in self.reference.splitlines()),
                                cid + " has no bullet in references/audit-script.md")

    def test_the_reference_names_the_whole_id_range(self):
        self.assertIn("VIB-01 to VIB-10 and VIB-12 to VIB-17", self.reference)
        self.assertIn("There is no VIB-11", self.reference)

    def test_the_reference_says_why_interactive_docs_are_not_flagged(self):
        line = next(ln for ln in self.reference.splitlines() if ln.startswith("- VIB-15"))
        self.assertIn("docs_url", line)

    def test_the_skill_names_the_new_items_the_script_checks(self):
        run_section = self.skill.split("## Run the audit", 1)[1]
        for phrase in ("CORS", "dangerouslySetInnerHTML", "debug", "password hash", "cookie"):
            with self.subTest(phrase=phrase):
                self.assertIn(phrase, run_section)


class WarningsAreSaidPlainly(AuditCase):
    """A hardcoded secret is a warning: the run exits 0 without --strict. The text and the run both say so."""

    SECRET_FILES = {"backend/config.py": 'PAYMENT_API_KEY = "sk_live_' + '4eC39HqLyjWDarjtT1zdp7dc9XkQ"\n'}

    def test_the_run_says_that_warnings_did_not_fail_it(self):
        code, _, out, err = audit(self.SECRET_FILES, ())
        self.assertEqual(code, 0, out + err)
        self.assertIn("0 failed, 1 warnings.", out)
        self.assertIn("Warnings do not fail this run", out)
        self.assertIn("--strict", out.split("Warnings do not fail this run", 1)[1].splitlines()[0])

    def test_the_line_is_absent_when_strict_or_when_there_is_no_warning(self):
        code, _, out, err = audit(self.SECRET_FILES, ("--strict",))
        self.assertEqual(code, 1, out + err)
        self.assertNotIn("Warnings do not fail this run", out)
        code, _, out, err = audit({"a.py": "x = 1\n"}, ())
        self.assertEqual(code, 0, out + err)
        self.assertNotIn("Warnings do not fail this run", out)

    def test_the_skill_says_which_checks_are_warnings(self):
        module = load_script()
        with open(SKILL, encoding="utf-8") as handle:
            run_section = handle.read().split("## Run the audit", 1)[1]
        warn_ids = sorted(cid for cid, (severity, _) in module.CHECKS.items() if severity == "WARN")
        line = next((ln for ln in run_section.splitlines() if "warning" in ln and "exit" in ln and "VIB-09" in ln), "")
        self.assertTrue(line, "no line in Run the audit says that a hardcoded secret is a warning and what the exit code is")
        for cid in warn_ids:
            with self.subTest(check=cid):
                self.assertIn(cid, line)
        self.assertIn("--strict", line)

    def test_a_secret_stays_a_warning_guard(self):
        # Guard: the repo's own CI runs the audit without --strict over a demo app with a planted key and
        # relies on VIB-09 being a warning.
        code, parsed, out, err = audit(self.SECRET_FILES, ("--json",))
        self.assertEqual(code, 0, out + err)
        self.assertEqual([(e["id"], e["severity"]) for e in parsed["findings"]], [("VIB-09", "WARN")])


class StaticSqlInsideGeneratedCode(AuditCase):
    """VIB-03: a template literal that holds program text, with a static query in a quoted string inside it.

    The repo's own CI step (audit the repo itself) failed on a test that builds a code string this way."""

    def test_static_sql_in_a_quoted_string_inside_a_code_template_is_not_flagged(self):
        self.assert_clean({"tools/gen.mjs": (
            "export function makeProbe(dbFile) {\n"
            "  const code = `\n"
            "    const db = new mod.DatabaseSync(${JSON.stringify(dbFile)});\n"
            "    db.exec(\"create table t(x); insert into t values ('planted')\");\n"
            "    db.close();`;\n"
            "  return code;\n"
            "}\n")})

    def test_the_repo_audits_itself_without_a_failure(self):
        proc = subprocess.run([sys.executable, SCRIPT, REPO, "--json"], capture_output=True, text=True,
                              encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"}, timeout=300)
        parsed = json.loads(proc.stdout)
        failures = [(e["id"], e["file"], e["line"]) for e in parsed["findings"] if e["severity"] == "FAIL"]
        self.assertEqual(failures, [], "the CI step 'Audit the repo itself' would fail")
        self.assertEqual(proc.returncode, 0, proc.stderr)


class InterpolatedSqlInATemplateGuard(AuditCase):
    """Guard: SQL with an interpolated value is still flagged, quoted or not."""

    def test_interpolation_inside_the_statement_is_still_flagged(self):
        for name, text in {
            "plain": "const rows = await db.query(`SELECT * FROM users WHERE id = ${id}`);\n",
            "value in single quotes": "const q = `SELECT * FROM users WHERE name = '${name}'`;\n",
            "identifier in double quotes": "const q = `SELECT \"id\" FROM \"users\" WHERE \"tenant\" = ${tenant}`;\n",
            "query after a semicolon in a quoted string, with a value": (
                "const code = `db.exec(\"create table t(x); DELETE FROM t WHERE id = ${id}\")`;\n"),
            "stacked statement after a quoted one": "const code = `run(\"x\"); DELETE FROM logs WHERE day < ${day}`;\n",
        }.items():
            with self.subTest(case=name):
                self.assert_flags({"src/q.js": text}, "VIB-03")


class BindThroughTheEnvironment(AuditCase):
    """VIB-10: OLLAMA_HOST set to 0.0.0.0 through os.environ, the case the skill itself names."""

    def test_an_environment_key_set_to_all_interfaces_is_flagged(self):
        for name, text in {
            "subscript": "import os\nos.environ['OLLAMA_HOST'] = '0.0.0.0'\n",
            "setdefault": "import os\nos.environ.setdefault(\"HOST\", \"0.0.0.0\")\n",
            "process.env": "process.env.HOST = '0.0.0.0';\n",
            "process.env subscript": "process.env['BIND_ADDRESS'] = \"0.0.0.0\";\n",
        }.items():
            with self.subTest(case=name):
                self.assert_flags({"scripts/start." + ("js" if "process" in name else "py"): text}, "VIB-10")

    def test_an_allowlist_key_is_still_not_a_bind_guard(self):
        self.assert_clean({"a.py": "import os\nos.environ['ALLOWED_HOSTS'] = '0.0.0.0'\nconf = {}\nconf['label'] = '0.0.0.0'\n"})


if __name__ == "__main__":
    unittest.main()
