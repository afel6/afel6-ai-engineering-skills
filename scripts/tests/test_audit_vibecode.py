"""Regression tests for scripts/audit-vibecode.py.

Each test builds a small throwaway app in a temp dir, runs the audit, and
checks the findings. Run from the repo root:

    python3 -m unittest discover -s scripts/tests -v

The suite proves what the scanner catches and what it deliberately does
not catch — a scanner that cannot show its own false positives and false
negatives cannot be trusted as a CI gate.
"""

import contextlib
import functools
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "audit-vibecode.py")
SCRIPT = os.path.normpath(SCRIPT)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import script_runs  # noqa: E402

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


KEY_LINE = "API_KEY = \"sk-live-abcdefgh12345678\"\n"


def write_tree(root, files):
    """Write {relative path: content} under root."""
    for rel, content in files.items():
        path = os.path.join(root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w") as f:
            f.write(content)


def files_with(check_id, out):
    """Files the --json output names for check_id."""
    return {f["file"] for f in json.loads(out)["findings"] if f["id"] == check_id}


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

    def test_test_folders_are_judged_inside_the_scanned_folder(self):
        # A project kept under a folder named tests is still checked;
        # its own tests/ folder is still skipped. The run starts from
        # the folder above, so tests/ sits between it and the files.
        with tempfile.TemporaryDirectory() as outer:
            root = os.path.join(outer, "tests", "app")
            write_tree(root, {"src/app.py": KEY_LINE, "tests/fixtures.py": KEY_LINE})
            proc = subprocess.run(
                [sys.executable, os.path.abspath(SCRIPT), root, "--json"],
                capture_output=True, text=True, cwd=outer,
                timeout=script_runs.RUN_TIMEOUT_SECONDS,
            )
            self.assertEqual(files_with("VIB-09", proc.stdout), {"src/app.py"}, proc.stderr)

    @unittest.skipUnless(os.name == "nt", "only Windows paths carry a drive letter")
    def test_current_folder_on_another_drive_does_not_stop_the_scan(self):
        with tempfile.TemporaryDirectory() as root:
            write_tree(root, {"src/app.py": KEY_LINE})
            drive = os.path.splitdrive(root)[0].upper()
            other_drive = "Y:\\" if drive == "Z:" else "Z:\\"
            buf = io.StringIO()
            with mock.patch("os.getcwd", return_value=other_drive):
                with contextlib.redirect_stdout(buf):
                    audit.main([root, "--json"])
            self.assertEqual(files_with("VIB-09", buf.getvalue()), {"src/app.py"})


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


class TestRedaction(unittest.TestCase):
    """A scanner that prints the credentials it finds is itself a leak.

    Every test uses a dummy credential and asserts two things: the
    finding still fires, and the dummy value appears nowhere in the
    output — text mode, JSON mode, and waived findings alike.
    """

    DUMMY_KEY = "sk-test-DUMMY-12345"
    DUMMY_GH = "ghp_DUMMY98765"
    DUMMY_LIVE = "sk_live_DUMMY11111"

    def test_dummy_credentials_flagged_but_never_printed_text(self):
        code, out = run_audit({
            "src/config.py": (
                f'OPENAI_API_KEY = "{self.DUMMY_KEY}"\n'
                f'api_key = "{self.DUMMY_GH}"\n'
            ),
        })
        self.assertIn("VIB-09", findings_of(out))
        self.assertNotIn(self.DUMMY_KEY, out)
        self.assertNotIn(self.DUMMY_GH, out)
        self.assertIn("[REDACTED]", out)

    def test_dummy_credentials_flagged_but_never_printed_json(self):
        code, out = run_audit({
            "src/config.py": (
                f'OPENAI_API_KEY = "{self.DUMMY_KEY}"\n'
                f'api_key = "{self.DUMMY_GH}"\n'
            ),
        }, args=["--json"])
        data = json.loads(out)
        self.assertTrue(any(f["id"] == "VIB-09" for f in data["findings"]))
        self.assertNotIn(self.DUMMY_KEY, out)
        self.assertNotIn(self.DUMMY_GH, out)
        self.assertIn("[REDACTED]", out)

    def test_next_public_secret_value_is_redacted(self):
        code, out = run_audit({
            "src/config.js": f'NEXT_PUBLIC_STRIPE_KEY="{self.DUMMY_LIVE}"\n',
        })
        self.assertIn("VIB-02", findings_of(out))
        self.assertNotIn(self.DUMMY_LIVE, out)
        self.assertIn("[REDACTED]", out)

    def test_next_public_secret_value_is_redacted_json(self):
        code, out = run_audit({
            "src/config.js": f'NEXT_PUBLIC_STRIPE_KEY="{self.DUMMY_LIVE}"\n',
        }, args=["--json"])
        data = json.loads(out)
        self.assertTrue(any(f["id"] == "VIB-02" for f in data["findings"]))
        self.assertNotIn(self.DUMMY_LIVE, out)
        self.assertIn("[REDACTED]", out)

    def test_waived_finding_is_redacted_in_json(self):
        # The waiver path carries the finding's evidence too — it must
        # be redacted just like the active findings.
        with tempfile.TemporaryDirectory() as root:
            app = os.path.join(root, "src", "config.py")
            os.makedirs(os.path.dirname(app), exist_ok=True)
            with open(app, "w") as f:
                f.write(f'OPENAI_API_KEY = "{self.DUMMY_KEY}"\n')
            waivers = os.path.join(root, "waivers.json")
            with open(waivers, "w") as f:
                json.dump({"waivers": [{"id": "VIB-09", "file": "src/config.py",
                                        "reason": "test waiver", "owner": "test",
                                        "expires": "2999-01-31"}]}, f)
            proc = subprocess.run(
                [sys.executable, SCRIPT, root, "--json", "--waivers", waivers],
                capture_output=True, text=True,
            )
            data = json.loads(proc.stdout)
            self.assertTrue(any(
                f["id"] == "VIB-09" and f["severity"] == "WAIVED"
                for f in data["findings"]
            ))
            self.assertNotIn(self.DUMMY_KEY, proc.stdout)

    def test_redact_evidence_masks_values_but_keeps_names_and_urls(self):
        self.assertEqual(
            audit.redact_evidence(f'OPENAI_API_KEY = "{self.DUMMY_KEY}"'),
            'OPENAI_API_KEY = "[REDACTED]"',
        )
        self.assertEqual(
            audit.redact_evidence(f'api_key = "{self.DUMMY_GH}"'),
            'api_key = "[REDACTED]"',
        )
        # A URL and a SQL line survive: they carry no credential value.
        self.assertEqual(
            audit.redact_evidence("r = requests.get('https://api.example.com/v1/models')"),
            "r = requests.get('https://api.example.com/v1/models')",
        )
        self.assertEqual(
            audit.redact_evidence('q = "SELECT * FROM users WHERE id = " + user_id'),
            'q = "SELECT * FROM users WHERE id = " + user_id',
        )
        # Idempotent: redacting twice changes nothing.
        once = audit.redact_evidence(f'OPENAI_API_KEY = "{self.DUMMY_KEY}"')
        self.assertEqual(audit.redact_evidence(once), once)

    def test_redact_evidence_keeps_brackets_balanced(self):
        # A bare value that is a call or a bracketed expression used to
        # lose its opening bracket: api_key = get_key() came out as
        # api_key = [REDACTED]) with a dangling closer.
        self.assertEqual(
            audit.redact_evidence("api_key = get_key()"),
            "api_key = [REDACTED]()",
        )
        self.assertEqual(
            audit.redact_evidence('token = get_token("x")'),
            'token = [REDACTED]("x")',
        )
        self.assertEqual(
            audit.redact_evidence('API_KEY = ("sk-live-abcdef" "gh12345678")'),
            'API_KEY = ("[REDACTED]" "gh12345678")',
        )
        # A bracketed value that holds no credential is left alone.
        self.assertEqual(
            audit.redact_evidence("key = [1, 2, 3]"),
            "key = [1, 2, 3]",
        )


class TestNoEvidence(unittest.TestCase):
    """--no-evidence: findings fire, but no excerpt is emitted at all.

    A finding shared with a ticket or a CI comment must be shareable by
    rule, file, line, and field name alone. Each test uses a dummy
    credential plus an unrelated private value on the same line: with
    --no-evidence, neither may appear anywhere in the output — redaction
    alone would still leave the private value in the excerpt.
    """

    DUMMY_KEY = "sk-test-DUMMY-12345"
    DUMMY_GH = "ghp_DUMMY98765"
    PRIVATE_NAME = "Ada Lovelace"

    def test_no_evidence_text_fires_without_excerpts(self):
        code, out = run_audit({
            "src/config.py": (
                f'OPENAI_API_KEY = "{self.DUMMY_KEY}"  # owner {self.PRIVATE_NAME}\n'
                f'api_key = "{self.DUMMY_GH}"\n'
            ),
        }, args=["--no-evidence"])
        self.assertIn("VIB-09", findings_of(out))
        self.assertNotIn(self.DUMMY_KEY, out)
        self.assertNotIn(self.DUMMY_GH, out)
        self.assertNotIn(self.PRIVATE_NAME, out)
        self.assertNotIn("[REDACTED]", out)

    def test_no_evidence_json_has_empty_evidence(self):
        code, out = run_audit({
            "src/config.py": (
                f'OPENAI_API_KEY = "{self.DUMMY_KEY}"  # owner {self.PRIVATE_NAME}\n'
            ),
        }, args=["--no-evidence", "--json"])
        data = json.loads(out)
        vib09 = [f for f in data["findings"] if f["id"] == "VIB-09"]
        self.assertTrue(vib09)
        for f in vib09:
            self.assertEqual(f["evidence"], "")
            for key in ("id", "severity", "file", "line", "message", "remediation"):
                self.assertIn(key, f)
        self.assertNotIn(self.DUMMY_KEY, out)
        self.assertNotIn(self.PRIVATE_NAME, out)


class TestStrictCoverage(unittest.TestCase):
    """Unreadable files: a scan that could not read some files cannot
    vouch for them, so the verdict is withheld and the run exits 2,
    with or without --strict (round 9; before that only --strict
    failed, with exit 1).

    The unreadable file is a dangling symlink: chmod 0 does not stop
    root, but open() on a link with no target raises, which is exactly
    what the scanner counts as unreadable.
    """

    def test_strict_fails_on_unreadable_file(self):
        code, out = run_audit_with_broken_link(args=["--strict"])
        self.assertEqual(code, 2, out)
        self.assertIn("INCOMPLETE", out)
        self.assertIn("WITHHELD", out)

    def test_non_strict_gives_no_verdict_either(self):
        # Round 9: the house rule is fail closed. A scan that could not
        # read part of its input exits 2 without --strict as well, and
        # still prints the report over what it read.
        code, out = run_audit_with_broken_link()
        self.assertEqual(code, 2, out)
        self.assertIn("INCOMPLETE", out)
        self.assertIn("WITHHELD", out)

    def test_strict_json_fails_on_unreadable_file(self):
        code, out = run_audit_with_broken_link(args=["--strict", "--json"])
        data = json.loads(out)
        self.assertEqual(code, 2, out)
        self.assertEqual(data["unreadable_files"], 1)

    def test_strict_fails_on_unreadable_built_artifact(self):
        # A built file the scan cannot read is a coverage gap too, even
        # though the pattern checks skip build output: the scan cannot
        # vouch for dist/bundle.js, so the verdict is withheld. The
        # dangling link is both an unreadable file and a traversal
        # problem, and it must count once, not twice.
        with tempfile.TemporaryDirectory() as root:
            src = os.path.join(root, "src")
            dist = os.path.join(root, "dist")
            os.makedirs(src)
            os.makedirs(dist)
            with open(os.path.join(src, "app.js"), "w") as f:
                f.write("console.log('hello');\n")
            os.symlink("missing-bundle.js", os.path.join(dist, "bundle.js"))
            cmd = [sys.executable, SCRIPT, root, "--strict", "--json"]
            proc = subprocess.run(cmd, capture_output=True, text=True)
            data = json.loads(proc.stdout)
            self.assertEqual(proc.returncode, 2, proc.stdout)
            self.assertEqual(data["unreadable_files"], 1)
            self.assertIn("dist/bundle.js", data["unreadable_paths"])

    def test_strict_fails_on_directory_it_cannot_traverse(self):
        # A dangling symlinked directory is a path the walk never
        # enters: its contents escape the scan silently unless the
        # traversal error counts.
        with tempfile.TemporaryDirectory() as root:
            src = os.path.join(root, "src")
            os.makedirs(src)
            with open(os.path.join(src, "app.js"), "w") as f:
                f.write("console.log('hello');\n")
            os.symlink("missing-dir", os.path.join(src, "broken-dir"))
            cmd = [sys.executable, SCRIPT, root, "--strict"]
            proc = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 2, proc.stdout)
            self.assertIn("INCOMPLETE", proc.stdout)
            self.assertIn("WITHHELD", proc.stdout)
            self.assertIn("src/broken-dir", proc.stdout)

    def test_strict_fails_on_link_escaping_the_tree(self):
        # A symlink to a directory outside the scanned tree hides files
        # the scan never sees: the walk never follows it.
        with tempfile.TemporaryDirectory() as root:
            src = os.path.join(root, "src")
            os.makedirs(src)
            with open(os.path.join(src, "app.js"), "w") as f:
                f.write("console.log('hello');\n")
            os.symlink("/etc", os.path.join(src, "escape"))
            cmd = [sys.executable, SCRIPT, root, "--strict"]
            proc = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(proc.returncode, 2, proc.stdout)
            self.assertIn("WITHHELD", proc.stdout)
            self.assertIn("src/escape", proc.stdout)


class TestProjectBoundary(unittest.TestCase):
    """A link pointing outside the project is excluded from the scan
    inputs before anything reads it — flagging it is not enough.

    The external file holds a line that would trip VIB-01 if it were
    ever read, plus a marker string. The proof the file was never
    opened is the open() spy in test_external_file_is_never_opened,
    not the absence of a finding: redaction could hide the marker
    even from a file that was read.
    """

    MARKER = "EXTERNAL_MARKER_7f3a"

    def _fixture(self, outside, root):
        """Clean app plus one code file linked to outside the tree."""
        src = os.path.join(root, "src")
        os.makedirs(src)
        with open(os.path.join(src, "app.js"), "w") as f:
            f.write("console.log('hello');\n")
        external = os.path.join(outside, "secret.js")
        with open(external, "w") as f:
            f.write(f"localStorage.setItem('authToken', '{self.MARKER}');\n")
        os.symlink(external, os.path.join(src, "evil.js"))
        return external

    def test_external_link_excluded_from_scan_inputs(self):
        # The walk itself must not yield the flagged path: the reader
        # can only read what the walk hands it.
        with tempfile.TemporaryDirectory() as outside, tempfile.TemporaryDirectory() as root:
            self._fixture(outside, root)
            errors = {}
            inputs = list(audit.walk_source(root, errors))
            self.assertNotIn(os.path.join(root, "src", "evil.js"), inputs)
            self.assertIn("src/evil.js", errors)

    def test_external_file_is_never_opened(self):
        # Spy on every open() while the audit runs: no opened path may
        # resolve outside the project tree, and the external file's
        # marker must not appear in the output.
        with tempfile.TemporaryDirectory() as outside, tempfile.TemporaryDirectory() as root:
            external = self._fixture(outside, root)
            external_real = os.path.realpath(external)
            root_real = os.path.realpath(root)
            opened = []
            real_open = open

            def spy(*args, **kwargs):
                if args and isinstance(args[0], (str, os.PathLike)):
                    opened.append(os.path.realpath(args[0]))
                return real_open(*args, **kwargs)

            buf = io.StringIO()
            with mock.patch("builtins.open", spy):
                with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
                    code = audit.main([root, "--strict"])
            out = buf.getvalue()
            self.assertEqual(code, 2, out)
            self.assertIn("WITHHELD", out)
            self.assertIn("src/evil.js", out)
            self.assertNotIn(external_real, opened)
            self.assertTrue(
                all(p == root_real or p.startswith(root_real + os.sep) for p in opened),
                f"opened a path outside the tree: {opened}",
            )
            self.assertNotIn(self.MARKER, out)

    def test_external_link_fails_strict_with_coverage_finding(self):
        # The exclusion is still recorded: --strict fails with the
        # verdict withheld, and the link is named in the coverage list.
        with tempfile.TemporaryDirectory() as outside, tempfile.TemporaryDirectory() as root:
            self._fixture(outside, root)
            cmd = [sys.executable, SCRIPT, root, "--strict", "--json"]
            proc = subprocess.run(cmd, capture_output=True, text=True)
            data = json.loads(proc.stdout)
            self.assertEqual(proc.returncode, 2, proc.stdout)
            self.assertEqual(data["unreadable_files"], 1)
            self.assertIn("src/evil.js", data["unreadable_paths"])
            self.assertEqual(data["scanned_files"], 1)
            self.assertFalse(
                [f for f in data["findings"] if f["file"] == "src/evil.js"]
            )

    def test_in_project_symlink_is_still_scanned(self):
        # Boundary enforcement must not break legitimate links: a
        # symlink to a file inside the tree is still scanned.
        with tempfile.TemporaryDirectory() as root:
            src = os.path.join(root, "src")
            os.makedirs(src)
            with open(os.path.join(src, "app.js"), "w") as f:
                f.write("localStorage.setItem('authToken', 'abc');\n")
            os.symlink("app.js", os.path.join(src, "alias.js"))
            cmd = [sys.executable, SCRIPT, root, "--json"]
            proc = subprocess.run(cmd, capture_output=True, text=True)
            data = json.loads(proc.stdout)
            self.assertEqual(data["scanned_files"], 2)
            self.assertEqual(data["unreadable_files"], 0)
            self.assertTrue(
                [f for f in data["findings"] if f["file"] == "src/alias.js"]
            )


class TestAstSql(unittest.TestCase):
    """VIB-03 for Python parses the file instead of matching lines.

    The old line regex missed multiline SQL and falsely flagged a
    static f-string with no interpolation; the AST check must catch
    the first two and stay quiet on the third.
    """

    def test_multiline_concatenated_sql_is_flagged(self):
        code, out = run_audit({
            "src/db.py": (
                'sql = ("SELECT * FROM users WHERE id = "\n'
                "       + str(user_id))\n"
                "cursor.execute(sql)\n"
            ),
        })
        self.assertEqual(code, 1, out)
        self.assertIn("VIB-03", findings_of(out))

    def test_triple_quoted_fstring_sql_is_flagged(self):
        code, out = run_audit({
            "src/db.py": (
                'query = f"""SELECT * FROM orders\n'
                "            WHERE user_id = {user_id}\n"
                '            AND status = \'open\'"""\n'
                "cursor.execute(query)\n"
            ),
        })
        self.assertEqual(code, 1, out)
        self.assertIn("VIB-03", findings_of(out))

    def test_static_fstring_sql_is_not_flagged(self):
        # A static f-string has no interpolation: it is the query text
        # a parameterised call needs, and the old regex flagged it.
        code, out = run_audit({
            "src/db.py": (
                'safe = f"SELECT * FROM users WHERE active = 1"\n'
                "cursor.execute(safe)\n"
            ),
        })
        self.assertEqual(code, 0, out)
        self.assertNotIn("VIB-03", findings_of(out))

    def test_percent_format_sql_is_flagged(self):
        code, out = run_audit({
            "src/db.py": 'cursor.execute("SELECT * FROM users WHERE id = %s" % user_id)\n',
        })
        self.assertEqual(code, 1, out)
        self.assertIn("VIB-03", findings_of(out))

    def test_format_method_sql_is_flagged(self):
        code, out = run_audit({
            "src/db.py": 'cursor.execute("SELECT * FROM users WHERE id = {}".format(user_id))\n',
        })
        self.assertEqual(code, 1, out)
        self.assertIn("VIB-03", findings_of(out))

    def test_concatenation_inside_execute_is_flagged(self):
        code, out = run_audit({
            "src/db.py": 'cursor.execute("SELECT * FROM users WHERE id = " + user_id)\n',
        })
        self.assertEqual(code, 1, out)
        self.assertIn("VIB-03", findings_of(out))

    def test_static_sql_extended_with_variable_is_flagged(self):
        code, out = run_audit({
            "src/db.py": (
                'sql = "SELECT * FROM users WHERE active = 1"\n'
                "sql += str(user_id)\n"
                "cursor.execute(sql)\n"
            ),
        })
        self.assertEqual(code, 1, out)
        self.assertIn("VIB-03", findings_of(out))

    def test_multiline_static_sql_with_parameters_is_not_flagged(self):
        code, out = run_audit({
            "src/db.py": (
                'sql = ("SELECT * FROM users "\n'
                '       "WHERE id = %s")\n'
                "cursor.execute(sql, (user_id,))\n"
            ),
        })
        self.assertEqual(code, 0, out)
        self.assertNotIn("VIB-03", findings_of(out))

    def test_ignore_comment_suppresses_ast_finding(self):
        code, out = run_audit({
            "src/db.py": (
                'sql = f"SELECT * FROM users WHERE id = {user_id}"  # audit-vibecode: ignore VIB-03\n'
                "cursor.execute(sql)\n"
            ),
        })
        self.assertEqual(code, 0, out)
        self.assertNotIn("VIB-03", findings_of(out))

    def test_unparseable_file_falls_back_to_line_regex(self):
        # A syntax error must not silence the check: the old regex
        # still catches the f-string SQL on the readable lines.
        code, out = run_audit({
            "src/db.py": (
                'sql = f"SELECT * FROM users WHERE id = {user_id}"\n'
                "cursor.execute(sql)\n"
                "def broken(:\n"
            ),
        })
        self.assertEqual(code, 1, out)
        self.assertIn("VIB-03", findings_of(out))


class TestBindAddress(unittest.TestCase):
    """VIB-10: a server bound to 0.0.0.0 is public on the local network."""

    def test_app_run_on_all_interfaces_is_flagged(self):
        code, out = run_audit({
            "src/server.py": 'app.run(host="0.0.0.0", port=8000)\n',
        })
        self.assertIn("VIB-10", findings_of(out))
        self.assertEqual(code, 0, out)  # a warning alone does not fail

    def test_ollama_host_in_env_is_flagged(self):
        code, out = run_audit({
            ".env": "OLLAMA_HOST=0.0.0.0\n",
            "src/app.py": "print('hello')\n",
        })
        self.assertIn("VIB-10", findings_of(out))

    def test_cli_host_flag_is_flagged(self):
        code, out = run_audit({
            "src/run.py": 'subprocess.run(["uvicorn", "main:app", "--host=0.0.0.0"])\n',
        })
        self.assertIn("VIB-10", findings_of(out))

    def test_loopback_bind_is_not_flagged(self):
        code, out = run_audit({
            "src/server.py": 'app.run(host="127.0.0.1", port=8000)\n',
        })
        self.assertEqual(code, 0, out)
        self.assertNotIn("VIB-10", findings_of(out))

    def test_allowlist_naming_all_interfaces_is_not_flagged(self):
        # An allowlist is not a bind, even when it names 0.0.0.0.
        code, out = run_audit({
            "src/server.py": 'allowed_hosts = ["0.0.0.0"]\n',
        })
        self.assertNotIn("VIB-10", findings_of(out))

    def test_ignore_comment_suppresses_finding(self):
        code, out = run_audit({
            "src/server.py": 'app.run(host="0.0.0.0", port=8000)  # audit-vibecode: ignore VIB-10\n',
        })
        self.assertNotIn("VIB-10", findings_of(out))


class TestAstSecrets(unittest.TestCase):
    """VIB-12: a secret the VIB-09 line regex cannot see whole."""

    def test_split_implicit_concatenation_is_flagged(self):
        code, out = run_audit({
            "src/config.py": (
                'API_KEY = ("sk-li"\n'
                '           "ve-abcdefgh12345678")\n'
            ),
        })
        self.assertIn("VIB-12", findings_of(out))
        self.assertEqual(code, 0, out)  # a warning alone does not fail

    def test_plus_concatenated_secret_is_flagged(self):
        code, out = run_audit({
            "src/config.py": 'api_key = "sk-" + "live-abcdefgh12345678"\n',
        })
        self.assertIn("VIB-12", findings_of(out))

    def test_secret_in_dict_value_split_over_lines_is_flagged(self):
        code, out = run_audit({
            "src/config.py": (
                'holder = {"api_key": ("sk-li"\n'
                '                      "ve-abcdefgh12345678")}\n'
            ),
        })
        self.assertIn("VIB-12", findings_of(out))

    def test_plain_single_line_secret_is_vib09_only(self):
        # One secret, one finding: VIB-12 must not duplicate VIB-09.
        code, out = run_audit({
            "src/config.py": 'API_KEY = "sk-live-abcdefgh12345678"\n',
        }, args=["--json"])
        data = json.loads(out)
        self.assertTrue(any(f["id"] == "VIB-09" for f in data["findings"]))
        self.assertFalse(any(f["id"] == "VIB-12" for f in data["findings"]))

    def test_env_default_secret_is_not_flagged(self):
        code, out = run_audit({
            "src/config.py": (
                'import os\n'
                'API_KEY = os.getenv("API_KEY", "sk-li" "ve-abcdefgh12345678")\n'
            ),
        })
        self.assertNotIn("VIB-12", findings_of(out))

    def test_placeholder_split_secret_is_not_flagged(self):
        code, out = run_audit({
            "src/config.py": (
                'API_KEY = ("your-"\n'
                '           "key-here-12345678")\n'
            ),
        })
        self.assertNotIn("VIB-12", findings_of(out))


class TestTsStatements(unittest.TestCase):
    """VIB-03 and VIB-12 for TypeScript/JavaScript read joined statements.

    Python gets a real parser; TypeScript and JavaScript get the
    statement normalizer, so a query or a secret split over lines is
    read as one statement with the line it starts on.
    """

    def test_multiline_ts_sql_concat_is_flagged(self):
        code, out = run_audit({
            "src/db.ts": (
                'const q = "SELECT * FROM users WHERE id = " +\n'
                "  userId;\n"
                "await db.query(q);\n"
            ),
        })
        self.assertEqual(code, 1, out)
        self.assertIn("VIB-03", findings_of(out))

    def test_multiline_ts_sql_concat_plus_on_next_line_is_flagged(self):
        code, out = run_audit({
            "src/db.ts": (
                'const q = "SELECT * FROM users WHERE id = "\n'
                "  + userId;\n"
                "await db.query(q);\n"
            ),
        })
        self.assertEqual(code, 1, out)
        self.assertIn("VIB-03", findings_of(out))

    def test_template_literal_sql_with_interpolation_is_flagged(self):
        code, out = run_audit({
            "src/db.ts": "const q = `SELECT * FROM users WHERE id = ${userId}`;\n",
        })
        self.assertEqual(code, 1, out)
        self.assertIn("VIB-03", findings_of(out))

    def test_multiline_template_literal_sql_is_flagged(self):
        code, out = run_audit({
            "src/db.ts": (
                "const q = `SELECT * FROM users\n"
                "  WHERE id = ${userId}`;\n"
            ),
        })
        self.assertEqual(code, 1, out)
        self.assertIn("VIB-03", findings_of(out))

    def test_static_template_literal_sql_is_not_flagged(self):
        # A static template literal has no interpolation: it is the
        # query text a parameterised call needs.
        code, out = run_audit({
            "src/db.ts": "const q = `SELECT * FROM users WHERE active = 1`;\n",
        })
        self.assertEqual(code, 0, out)
        self.assertNotIn("VIB-03", findings_of(out))

    def test_static_concatenated_sql_is_not_flagged(self):
        # Two string literals joined by + hold no value from outside.
        code, out = run_audit({
            "src/db.ts": (
                'const q = "SELECT * FROM users "\n'
                '  + "WHERE active = 1";\n'
            ),
        })
        self.assertEqual(code, 0, out)
        self.assertNotIn("VIB-03", findings_of(out))

    def test_multiline_ts_secret_is_flagged(self):
        code, out = run_audit({
            "src/config.ts": (
                'const API_KEY = "sk-" +\n'
                '  "live-abcdefgh12345678";\n'
            ),
        })
        self.assertIn("VIB-12", findings_of(out))
        self.assertEqual(code, 0, out)  # a warning alone does not fail

    def test_template_literal_secret_is_flagged(self):
        # VIB-09 cannot see backticks at all, so a template secret is
        # VIB-12's, even on one line.
        code, out = run_audit({
            "src/config.ts": "const API_KEY = `sk-live-abcdefgh12345678`;\n",
        })
        self.assertIn("VIB-12", findings_of(out))
        self.assertNotIn("VIB-09", findings_of(out))

    def test_secret_in_object_literal_is_flagged(self):
        code, out = run_audit({
            "src/config.ts": (
                "const cfg = {\n"
                '  "api_key": "sk-" +\n'
                '    "live-abcdefgh12345678",\n'
                "};\n"
            ),
        })
        self.assertIn("VIB-12", findings_of(out))

    def test_plain_single_line_secret_is_vib09_only(self):
        # One secret, one finding: VIB-12 must not duplicate VIB-09.
        code, out = run_audit({
            "src/config.ts": 'const API_KEY = "sk-live-abcdefgh12345678";\n',
        }, args=["--json"])
        data = json.loads(out)
        self.assertTrue(any(f["id"] == "VIB-09" for f in data["findings"]))
        self.assertFalse(any(f["id"] == "VIB-12" for f in data["findings"]))

    def test_env_secret_is_not_flagged(self):
        code, out = run_audit({
            "src/config.ts": (
                "const API_KEY = process.env.API_KEY\n"
                "  || \"sk-live-abcdefgh12345678\";\n"
            ),
        })
        self.assertNotIn("VIB-12", findings_of(out))

    def test_interpolated_template_secret_is_not_flagged(self):
        # A template with an interpolated value is not purely hardcoded.
        code, out = run_audit({
            "src/config.ts": "const API_KEY = `sk-live-${suffix}12345678`;\n",
        })
        self.assertNotIn("VIB-12", findings_of(out))

    def test_json_text_in_a_string_is_not_a_secret_assignment(self):
        # {"api_key": ...} inside a string is text, not a key.
        code, out = run_audit({
            "src/config.ts": (
                "const s = `{\"api_key\": \"sk-live-abcdefgh12345678\"}`;\n"
            ),
        })
        self.assertNotIn("VIB-12", findings_of(out))

    def test_ignore_comment_on_first_line_suppresses_finding(self):
        code, out = run_audit({
            "src/db.ts": (
                'const q = "SELECT * FROM users WHERE id = " +  // audit-vibecode: ignore VIB-03\n'
                "  userId;\n"
            ),
        })
        self.assertEqual(code, 0, out)
        self.assertNotIn("VIB-03", findings_of(out))

    def test_finding_points_at_the_statement_start_line(self):
        code, out = run_audit({
            "src/db.ts": (
                'const q = "SELECT * FROM users WHERE id = " +\n'
                "  userId;\n"
            ),
        }, args=["--json"])
        data = json.loads(out)
        vib03 = [f for f in data["findings"] if f["id"] == "VIB-03"]
        self.assertTrue(vib03)
        self.assertEqual(vib03[0]["line"], 1)


CONCAT_SQL_JS = 'const q = "SELECT * FROM users WHERE id = " + userId;\n'


def audit_with_waiver(files, waiver_file):
    return script_runs.run_with_waiver(SCRIPT, files, "VIB-03", waiver_file)


def vib03_severities(data):
    return [f["severity"] for f in data["findings"] if f["id"] == "VIB-03"]


class TestWaiverFileMatching(unittest.TestCase):
    def test_waiver_file_must_equal_path_not_be_a_substring(self):
        proc, data = audit_with_waiver({"src/admin/userdb.js": CONCAT_SQL_JS}, "db.js")
        self.assertEqual(vib03_severities(data), ["FAIL"])
        self.assertEqual(proc.returncode, 1)

    def test_waiver_file_with_backslashes_matches_forward_slash_path(self):
        proc, data = audit_with_waiver({"src/config.js": CONCAT_SQL_JS}, "src\\config.js")
        self.assertEqual(vib03_severities(data), ["WAIVED"])
        self.assertEqual(proc.returncode, 0)

    def test_waiver_file_equal_to_relative_path_waives(self):
        proc, data = audit_with_waiver({"src/config.js": CONCAT_SQL_JS}, "src/config.js")
        self.assertEqual(vib03_severities(data), ["WAIVED"])

    def test_malformed_waivers_file_is_one_line_error_naming_waivers(self):
        bad_files = {
            "top level array": [],
            "waivers is a string": {"waivers": "none"},
            "not UTF-8": b"\xff\xfe{",
        }
        for label, content in bad_files.items():
            with self.subTest(label):
                proc, _ = script_runs.run_with_waivers_file(
                    SCRIPT, {"src/config.js": CONCAT_SQL_JS}, content)
                self.assertEqual(proc.returncode, 2, proc.stderr)
                lines = script_runs.stderr_lines(proc)
                self.assertEqual(len(lines), 1, proc.stderr)
                self.assertIn("waivers", lines[0])
                self.assertNotIn("Traceback", proc.stderr)

    def test_waiver_with_empty_file_is_skipped_with_warning(self):
        proc, data = audit_with_waiver({"src/config.js": CONCAT_SQL_JS}, "")
        self.assertEqual(vib03_severities(data), ["FAIL"])
        self.assertIn("warning", proc.stderr.lower())
        self.assertNotIn("Traceback", proc.stderr)

    def test_waiver_with_non_string_file_is_skipped_with_warning(self):
        proc, data = audit_with_waiver({"src/config.js": CONCAT_SQL_JS}, 5)
        self.assertEqual(vib03_severities(data), ["FAIL"])
        self.assertIn("warning", proc.stderr.lower())
        self.assertNotIn("Traceback", proc.stderr)


run_alone = functools.partial(script_runs.run_alone, SCRIPT)
stderr_lines = script_runs.stderr_lines


class TestMissingHelper(unittest.TestCase):
    def test_missing_js_statements_is_fatal_with_clear_message(self):
        proc = run_alone(["{project}"])
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertIn("js_statements.py", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertEqual(len(stderr_lines(proc)), 1)

    def test_with_js_statements_beside_it_the_script_runs(self):
        proc = run_alone(
            ["{project}"], siblings=("js_statements.py",),
            project_files={"src/db.ts": (
                'const q = "SELECT * FROM users WHERE id = " +\n'
                "  userId;\n"
                "await db.query(q);\n"
            )},
        )
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertIn("VIB-03", findings_of(proc.stdout))


def run_audit_with_broken_link(args=None):
    """Create a clean app plus one code file that cannot be read, run the
    audit, return (code, out)."""
    with tempfile.TemporaryDirectory() as root:
        src = os.path.join(root, "src")
        os.makedirs(src)
        with open(os.path.join(src, "app.js"), "w") as f:
            f.write("console.log('hello');\n")
        os.symlink("missing-target.js", os.path.join(src, "broken.js"))
        cmd = [sys.executable, SCRIPT, root] + (args or [])
        proc = subprocess.run(cmd, capture_output=True, text=True)
        return proc.returncode, proc.stdout


if __name__ == "__main__":
    unittest.main()
