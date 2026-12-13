"""Max-test regressions for scripts/audit-vibecode.py (group gA).

Each case is a small project written to a temp dir; the script runs as
a subprocess with --json. Standard library only, no network. The
secret-looking values are made up for these tests. Run from the repo
root:

    python3 -m unittest scripts.tests.test_max_gA_audit -v

Classes named ...Guard hold behaviour that was already right before
this patch and must stay right.
"""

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

# Made-up values in the shapes real credentials have. None is a live credential.
STRIPE = "sk_live_" + "51N8xQ2LkT9vBz3mWc7RpYd4HfGa6JsU0eKi"
GITHUB = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
SLACK = "xoxb-" + "123456789012-1234567890123-AbCdEfGhIjKlMnOpQrStUvWx"
AWS_ID = "AKIA" + "IOSFODNN7EXAMPLQ"
AWS_SECRET = "wJalrXUtnFEMI/K7MDENG/bPxRfiCYz" + "EXAMPLQKEY"
HEX_TOKEN = "9f8e7d6c5b4a39281706f5e4d3c2b1a0"
DB_PASSWORD = "S3cr3tPassw0rd!"
SERVICE_JWT = ("eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
               "eyJzdWIiOiIxMjM0NTY3ODkwIiwicm9sZSI6InNlcnZpY2Vfcm9sZSJ9."
               "SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJVadQssw5c")
ANON_JWT = ("eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9."
            "eyJpc3MiOiJzdXBhYmFzZSIsInJvbGUiOiJhbm9uIn0."
            "SflKxwRJSMeKKF2QT4fwpMeJf36POk6yJVadQssw5c")
SECRETS = (STRIPE, GITHUB, SLACK, AWS_ID, AWS_SECRET, HEX_TOKEN, DB_PASSWORD, SERVICE_JWT)


def can_symlink():
    """False where this system cannot make a symbolic link (Windows without the privilege)."""
    with tempfile.TemporaryDirectory() as d:
        try:
            os.symlink("missing", os.path.join(d, "probe"))
        except (OSError, NotImplementedError, AttributeError):
            return False
    return True


NEEDS_LINKS = unittest.skipUnless(can_symlink(), "this system cannot make a symbolic link here")



def audit(files, args=(), links=()):
    """Write files (rel path -> text) and links (rel path -> target) to a temp dir, run the audit, and return
    (exit code, parsed JSON or None, stdout, stderr)."""
    with tempfile.TemporaryDirectory() as root:
        for rel, text in files.items():
            path = os.path.join(root, *rel.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="") as handle:
                handle.write(text)
        for rel, target in links:
            path = os.path.join(root, *rel.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            os.symlink(target, path)
        proc = subprocess.run([sys.executable, SCRIPT, root, *args], capture_output=True, text=True,
                              encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"}, timeout=120)
    try:
        parsed = json.loads(proc.stdout)
    except ValueError:
        parsed = None
    return proc.returncode, parsed, proc.stdout, proc.stderr


def ids(parsed):
    return sorted({entry["id"] for entry in parsed["findings"]})


class AuditCase(unittest.TestCase):
    def assert_flags(self, files, cid, strict_exit=1):
        code, parsed, out, err = audit(files, ("--json", "--strict"))
        self.assertIsNotNone(parsed, out + err)
        self.assertIn(cid, ids(parsed), out)
        self.assertEqual(code, strict_exit, out + err)
        return parsed

    def assert_clean(self, files):
        code, parsed, out, err = audit(files, ("--json", "--strict"))
        self.assertIsNotNone(parsed, out + err)
        self.assertEqual(parsed["findings"], [], out)
        self.assertEqual(code, 0, out + err)


class HardcodedSecretShapes(AuditCase):
    """VIB-09: credentials in the shapes people paste them, which the one name=value pattern did not read."""

    CASES = {
        "stripe key passed to a constructor": {
            "src/pay.ts": "import Stripe from 'stripe';\nexport const stripe = new Stripe('%s');\n" % STRIPE},
        "aws secret access key": {"app/aws.py": 'AWS_SECRET_ACCESS_KEY = "%s"\n' % AWS_SECRET},
        "aws access key id as an argument": {
            "app/s3.py": "import boto3\ns3 = boto3.client('s3', aws_access_key_id='%s')\n" % AWS_ID},
        "github token in a header": {
            "scripts/gh.js": "const headers = { Authorization: 'token %s' };\n" % GITHUB},
        "bearer token literal": {
            "src/b.ts": "fetch(url, { headers: { Authorization: 'Bearer %s' } });\n" % STRIPE},
        "auth token constant": {"src/twilio.js": "const authToken = '%s';\n" % HEX_TOKEN},
        "database url with a password": {
            "app/db.py": 'DATABASE_URL = "postgresql://app:%s@db.internal:5432/app"\n' % DB_PASSWORD},
        "mongodb srv url with a password": {
            "src/mongo.ts": "export const uri = 'mongodb+srv://svc:%s@cluster0.abcde.mongodb.net/app';\n"
                            % DB_PASSWORD},
        "redis url with a password and no user": {
            "app/cache.py": 'REDIS_URL = "redis://:%s@cache.internal:6379/0"\n' % DB_PASSWORD},
        "service-role jwt": {"src/sb.ts": "const supabase = createClient(url, '%s');\n" % SERVICE_JWT},
        "slack bot token": {"app/slack.py": "SLACK_BOT_TOKEN = '%s'\n" % SLACK},
        "django database password": {
            "app/settings.py": "DATABASES = {'default': {'PASSWORD': 'Tr0ub4dor&3xyz', 'USER': 'app'}}\n"},
        "nodemailer pass": {
            "server/mail.js": "const transporter = nodemailer.createTransport({ auth: { user: 'a@b.co', "
                              "pass: 'hunter2hunter2' } });\n"},
        "quoted header name": {
            "src/h.ts": "const headers = { 'X-Api-Key': 'a8f5f167f44f4964e6c998dee827110c' };\n"},
        "django secret key": {"app/conf.py": "SECRET_KEY = 'k3y-0f-fifty-chars-9d8s7f6g5h4j3k2l1'\n"},
        "live key as an env fallback": {
            "src/fallback.ts": "const key = process.env.STRIPE_KEY || '%s';\n" % STRIPE},
    }

    def test_each_shape_is_flagged(self):
        for name, files in self.CASES.items():
            with self.subTest(name):
                self.assert_flags(files, "VIB-09")

    def test_the_value_is_never_printed(self):
        extra = ("Tr0ub4dor&3xyz", "hunter2hunter2", "a8f5f167f44f4964e6c998dee827110c",
                 "k3y-0f-fifty-chars-9d8s7f6g5h4j3k2l1")
        for name, files in self.CASES.items():
            for args in (("--json",), ()):
                with self.subTest(name, args=args):
                    code, parsed, out, err = audit(files, args)
                    for value in SECRETS + extra:
                        self.assertNotIn(value, out + err)

    def test_one_secret_is_reported_once(self):
        for name, files in self.CASES.items():
            with self.subTest(name):
                code, parsed, out, err = audit(files, ("--json",))
                hits = [entry for entry in parsed["findings"] if entry["id"] in ("VIB-09", "VIB-12")]
                self.assertEqual(len(hits), 1, out)

    def test_ignore_comment_still_works(self):
        self.assert_clean({"src/pay.ts": "const stripe = new Stripe('%s'); // audit-vibecode: ignore VIB-09\n"
                                         % STRIPE})


class HardcodedSecretGuard(AuditCase):
    """Code that names a secret without holding one stays clean."""

    CASES = {
        "token endpoint url": "const tokenEndpoint = 'https://auth.example.com/oauth/token';\n",
        "token header name": "const token = 'csrf-token-header-name';\n",
        "storage key name": "const TOKEN_KEY = 'app.sidebar.state';\n",
        "zod schema": "const schema = z.object({ password: z.string().min(12) });\n",
        "bearer from a variable": "const h = { Authorization: `Bearer ${token}` };\nconst g = 'Bearer ' + token;\n",
        "bearer in a message": "throw new Error('Send the header Authorization: Bearer <token>');\n",
        "env read": "const authToken = process.env.TWILIO_AUTH_TOKEN;\nconst pass = process.env.SMTP_PASS;\n",
        "mailer from env": "createTransport({ auth: { user: process.env.SMTP_USER, pass: process.env.SMTP_PASS } });\n",
        "short pass word": "const opts = { pass: 'through' };\n",
        "secret name not value": "const secretName = 'prod/app/db-credentials';\n",
        "commit sha": "const commit = '9f8e7d6c5b4a39281706f5e4d3c2b1a09f8e7d6c';\n",
        "anon jwt is public by design": "const supabase = createClient(url, '%s');\n" % ANON_JWT,
        "url built from variables": "const url = `postgres://${user}:${pass}@${host}/app`;\n",
        "url with placeholder password": "const example = 'postgresql://user:password@host:5432/dbname';\n",
        "local dev database": "const url = 'postgresql://postgres:postgres@localhost:5432/app_dev';\n",
        "css class that starts with sk-": "const cls = 'sk-folding-cube-container-wrapper-large';\n",
        "aws documentation example id": "const sample = 'AKIAIOSFODNN7EXAMPLE';\n",
        "password label": "const labels = { password: 'Mot de passe oublie ?' };\n",
        "password pattern": "const rules = { password: '^(?=.*[A-Z])(?=.*[0-9]).{12,}$' };\n",
        "password from interpolation": "const cfg = { password: '$DB_PASSWORD' };\n",
    }

    def test_each_stays_clean(self):
        for name, text in self.CASES.items():
            with self.subTest(name):
                self.assert_clean({"src/a.ts": text})

    def test_python_shapes_stay_clean(self):
        cases = {
            "env read": "import os\nSECRET_KEY = os.environ['SECRET_KEY']\nAUTH_TOKEN = os.getenv('AUTH_TOKEN')\n",
            "url from parts": "def url(user, password, host):\n    return f'postgresql://{user}:{password}@{host}/app'\n",
            "empty default": "DB_PASSWORD = ''\nAPI_TOKEN = None\n",
            "password hasher setting": "PASSWORD_HASHERS = ['django.contrib.auth.hashers.Argon2PasswordHasher']\n",
        }
        for name, text in cases.items():
            with self.subTest(name):
                self.assert_clean({"app/conf.py": text})

    def test_test_files_and_env_example_stay_clean(self):
        self.assert_clean({"tests/test_pay.py": "STRIPE = '%s'\n" % STRIPE, "app/a.py": "x = 1\n",
                           ".env.example": "STRIPE_SECRET_KEY=%s\n" % STRIPE})


class PublicPrefixes(AuditCase):
    """VIB-02: the public build prefixes of Expo, Create React App, Nuxt and Gatsby bake a value into the bundle too."""

    def test_secret_behind_each_prefix_fails(self):
        # Each name is spelt in two halves so that this file passes the audit it tests.
        for name in ("EXPO_" "PUBLIC_OPENAI_API_KEY", "REACT_" "APP_STRIPE_SECRET_KEY", "NUXT_" "PUBLIC_DB_PASSWORD",
                     "GATSBY" "_GITHUB_TOKEN"):
            with self.subTest(name):
                parsed = self.assert_flags({"src/a.ts": "const v = process.env.%s;\n" % name}, "VIB-02")
                self.assertEqual([e["severity"] for e in parsed["findings"] if e["id"] == "VIB-02"], ["FAIL"])


class PublicPrefixesGuard(AuditCase):
    def test_public_values_behind_the_same_prefixes_pass(self):
        for name in ("EXPO_PUBLIC_API_URL", "REACT_APP_STRIPE_PUBLISHABLE_KEY", "NUXT_PUBLIC_SUPABASE_ANON_KEY",
                     "GATSBY_SITE_NAME", "EXPO_PUBLIC_FIREBASE_API_KEY", "MY_REACT_APPROVAL_TOKEN"):
            with self.subTest(name):
                self.assert_clean({"src/a.ts": "const v = process.env.%s;\n" % name})

    def test_next_and_vite_still_fail(self):
        for name in ("NEXT_" "PUBLIC_STRIPE_SECRET_KEY", "VITE" "_OPENAI_API_KEY"):
            with self.subTest(name):
                self.assert_flags({"src/a.ts": "const v = process.env.%s;\n" % name}, "VIB-02")


class StorageKeyHeldInAName(AuditCase):
    """VIB-01: the storage key is often a constant, so the token word is in the name, not in a string."""

    def test_token_named_key_fails(self):
        # The storage call is spelt in two halves so that this file passes the audit it tests.
        for line in ("localStorage.set" "Item(TOKEN_KEY, t);", "const t = localStorage.get" "Item(AUTH_TOKEN_KEY);",
                     "sessionStorage.set" "Item(jwtKey, value);", "window.localStorage.set" "Item(ACCESS_TOKEN, a);"):
            with self.subTest(line):
                self.assert_flags({"src/k.ts": line + "\n"}, "VIB-01")


class StorageKeyHeldInANameGuard(AuditCase):
    def test_other_named_keys_pass(self):
        for line in ("localStorage.setItem(THEME_KEY, t);", "localStorage.setItem(key, value);",
                     "const s = localStorage.getItem(SIDEBAR_STATE_KEY);", "localStorage.removeItem(TOKEN_KEY);",
                     "localStorage.setItem('theme', token ? 'dark' : 'light');"):
            with self.subTest(line):
                self.assert_clean({"src/k.ts": line + "\n"})


class PythonSqlCarriers(AuditCase):
    """VIB-03: a string-built query handed to SQLAlchemy text(), Django raw(), executescript() or pandas read_sql()."""

    def test_built_sql_in_each_carrier_fails(self):
        cases = {
            "text f-string": "from sqlalchemy import text\n\ndef f(conn, uid):\n"
                             "    return conn.execute(text(f\"SELECT * FROM users WHERE id = {uid}\"))\n",
            "sa.text concat": "import sqlalchemy as sa\n\ndef f(conn, name):\n"
                              "    conn.execute(sa.text(\"DELETE FROM users WHERE name = '\" + name + \"'\"))\n",
            "django raw": "def f(uid):\n    return User.objects.raw('SELECT * FROM auth_user WHERE id = %s' % uid)\n",
            "executescript": "def f(cur, t):\n    cur.executescript(f'DELETE FROM {t}; VACUUM;')\n",
            "pandas read_sql": "import pandas as pd\n\ndef f(conn, t):\n"
                               "    return pd.read_sql('SELECT * FROM {}'.format(t), conn)\n",
        }
        for name, text in cases.items():
            with self.subTest(name):
                self.assert_flags({"app/q.py": text}, "VIB-03")


class PythonSqlCarriersGuard(AuditCase):
    def test_bound_parameters_pass(self):
        cases = {
            "text with bind": "from sqlalchemy import text\n\ndef f(conn, uid):\n"
                              "    return conn.execute(text('SELECT * FROM users WHERE id = :id'), {'id': uid})\n",
            "raw with params": "def f(uid):\n    return User.objects.raw('SELECT * FROM auth_user WHERE id = %s', [uid])\n",
            "read_sql with params": "import pandas as pd\n\ndef f(conn, uid):\n"
                                    "    return pd.read_sql('SELECT * FROM t WHERE id = %(id)s', conn, params={'id': uid})\n",
            "text that is not sql": "def f(name):\n    return text(f'Hello {name}')\n",
        }
        for name, text in cases.items():
            with self.subTest(name):
                self.assert_clean({"app/q.py": text})


class JwtSignatureCheckOff(AuditCase):
    """VIB-05: PyJWT with the signature check switched off accepts any token, like alg none."""

    def test_verify_signature_false_warns(self):
        # OFF stands for the value False, so that this file passes the audit it tests.
        for line in ('jwt.decode(t, options={"verify_signature": OFF})',
                     "jwt.decode(t, key, algorithms=['HS256'], options={'verify_signature': OFF})",
                     "jwt.decode(t, verify=OFF)"):
            line = line.replace("OFF", str(False))
            with self.subTest(line):
                self.assert_flags({"app/j.py": "import jwt\n\ndef d(t, key=None):\n    return %s\n" % line}, "VIB-05")


class JwtSignatureCheckOffGuard(AuditCase):
    def test_verified_decode_passes(self):
        self.assert_clean({"app/j.py": "import jwt\n\ndef d(t, key):\n"
                                       "    return jwt.decode(t, key, algorithms=['HS256'], "
                                       "options={'verify_signature': True, 'require': ['exp']})\n"})


class ViteSourceMaps(AuditCase):
    """VIB-07: build.sourcemap in a Vite config ships source maps, like Next's productionBrowserSourceMaps."""

    def test_sourcemap_on_fails(self):
        for name, body in (("vite.config.ts", "export default { build: { sourcemap: true } };\n"),
                           ("vite.config.js", "export default defineConfig({\n  build: {\n    sourcemap: 'inline',\n  },\n});\n"),
                           ("apps/web/vite.config.mts", "export default { build: { sourcemap: true, outDir: 'dist' } };\n")):
            with self.subTest(name):
                self.assert_flags({name: body}, "VIB-07")


class ViteSourceMapsGuard(AuditCase):
    def test_sourcemap_off_or_elsewhere_passes(self):
        for name, body in (("vite.config.ts", "export default { build: { sourcemap: false } };\n"),
                           ("vite.config.ts", "export default { build: { sourcemap: mode !== 'production' } };\n"),
                           ("src/editor.ts", "const opts = { sourcemap: true };\n")):
            with self.subTest(name + body):
                self.assert_clean({name: body})


class VirtualenvsAndVendoredLinks(unittest.TestCase):
    """Round 9: a project with a virtualenv named env/ made the scan exit 2 as unreadable."""

    VENV = {"env/pyvenv.cfg": "home = /usr/bin\nversion = 3.12.0\n",
            "env/lib/python3.12/site-packages/pkg/mod.py": "API_KEY = 'abcdefgh12345678'\n",
            "env/bin/activate": "# activate\n"}
    VENV_LINKS = (("env/bin/python", "/usr/bin/python3"), ("env/lib64", "lib"))

    @NEEDS_LINKS
    def test_virtualenv_under_another_name_is_skipped_and_named(self):
        files = {"app/main.py": "print('hello')\n", **self.VENV}
        code, parsed, out, err = audit(files, ("--json", "--strict"), links=self.VENV_LINKS)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(parsed["findings"], [], out)
        self.assertEqual(parsed["unreadable_paths"], [], out)
        self.assertEqual(parsed["skipped_virtualenvs"], ["env"], out)
        code, parsed, out, err = audit(files, ("--strict",), links=self.VENV_LINKS)
        self.assertEqual(code, 0, out + err)
        self.assertIn("Skipped 1 virtualenv folder(s): env", out)

    def test_windows_layout_virtualenv_is_skipped(self):
        files = {"app/main.py": "print('hello')\n", "myenv/pyvenv.cfg": "home = C:\\Python312\n",
                 "myenv/Scripts/activate.bat": "@echo off\n",
                 "myenv/Lib/site-packages/pkg/mod.py": "API_KEY = 'abcdefgh12345678'\n"}
        code, parsed, out, err = audit(files, ("--json", "--strict"))
        self.assertEqual(code, 0, out + err)
        self.assertEqual(parsed["skipped_virtualenvs"], ["myenv"], out)

    @NEEDS_LINKS
    def test_symlinked_node_modules_is_not_a_coverage_gap(self):
        with tempfile.TemporaryDirectory() as store:
            files = {"src/a.ts": "export const a = 1;\n"}
            code, parsed, out, err = audit(files, ("--json", "--strict"), links=(("node_modules", store),))
        self.assertEqual(code, 0, out + err)
        self.assertEqual(parsed["unreadable_paths"], [], out)

    @NEEDS_LINKS
    def test_project_that_is_only_a_virtualenv_gives_no_verdict(self):
        code, parsed, out, err = audit(self.VENV, ("--json", "--strict"), links=self.VENV_LINKS)
        self.assertEqual(code, 2, out + err)
        self.assertIn("nothing was checked", err)


class VirtualenvsAndVendoredLinksGuard(unittest.TestCase):
    """The skip must not become a way to hide code or a link from the scan."""

    def test_folder_with_only_a_pyvenv_cfg_is_still_scanned(self):
        files = {"app/main.py": "print('hello')\n", "hidden/pyvenv.cfg": "home = /usr/bin\n",
                 "hidden/leak.py": "API_KEY = 'abcdefgh12345678'\n"}
        code, parsed, out, err = audit(files, ("--json", "--strict"))
        self.assertEqual(code, 1, out + err)
        self.assertEqual([entry["file"] for entry in parsed["findings"]], ["hidden/leak.py"], out)
        self.assertEqual(parsed.get("skipped_virtualenvs", []), [], out)

    def test_folder_with_only_a_bin_is_still_scanned(self):
        files = {"app/main.py": "print('hello')\n", "tools/bin/run.py": "API_KEY = 'abcdefgh12345678'\n"}
        code, parsed, out, err = audit(files, ("--json", "--strict"))
        self.assertEqual(code, 1, out + err)

    @NEEDS_LINKS
    def test_link_leaving_the_tree_in_an_ordinary_folder_still_gives_no_verdict(self):
        with tempfile.TemporaryDirectory() as outside:
            for rel in ("src/shared", "lib/vendor", "env/extra"):
                with self.subTest(rel):
                    files = {"src/a.ts": "export const a = 1;\n", "lib/b.ts": "export const b = 1;\n",
                             "env/c.ts": "export const c = 1;\n"}
                    code, parsed, out, err = audit(files, ("--json", "--strict"), links=((rel, outside),))
                    self.assertEqual(code, 2, out + err)
                    self.assertIn(rel, parsed["unreadable_paths"], out)

    @NEEDS_LINKS
    def test_dangling_link_still_gives_no_verdict(self):
        files = {"src/a.ts": "export const a = 1;\n"}
        code, parsed, out, err = audit(files, ("--json",), links=(("src/gone.ts", "/nonexistent/gA/x.ts"),))
        self.assertEqual(code, 2, out + err)

    def test_real_node_modules_and_dot_venv_are_still_skipped(self):
        files = {"src/a.ts": "export const a = 1;\n", "node_modules/x/index.js": "const apiKey = 'abcdefgh12345678';\n",
                 ".venv/lib/x.py": "API_KEY = 'abcdefgh12345678'\n"}
        code, parsed, out, err = audit(files, ("--json", "--strict"))
        self.assertEqual(code, 0, out + err)


class DocsNameWhatTheCodeDoes(unittest.TestCase):
    def test_skill_names_the_json_option(self):
        with open(SKILL, encoding="utf-8") as handle:
            self.assertIn("--json", handle.read())

    def test_reference_names_the_new_limits(self):
        with open(REFERENCE, encoding="utf-8") as handle:
            text = handle.read()
        for phrase in ("pyvenv.cfg", "VIB-09", "EXPO_PUBLIC_", "verify_signature", "sourcemap", "`.env`"):
            with self.subTest(phrase):
                self.assertIn(phrase, text)

    def test_docstring_names_the_new_shapes(self):
        with open(SCRIPT, encoding="utf-8") as handle:
            doc = handle.read().split('"""')[1]
        for phrase in ("EXPO_PUBLIC_", "REACT_APP_", "verify_signature", "pyvenv.cfg", "connection string"):
            with self.subTest(phrase):
                self.assertIn(phrase, doc)


if __name__ == "__main__":
    unittest.main()
