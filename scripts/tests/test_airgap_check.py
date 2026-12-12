"""Regression tests for scripts/airgap-check.py.

Each test builds a small throwaway app in a temp dir, runs the check, and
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

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "airgap-check.py")
SCRIPT = os.path.normpath(SCRIPT)

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import script_runs  # noqa: E402

spec = importlib.util.spec_from_file_location("airgap_check", SCRIPT)
airgap = importlib.util.module_from_spec(spec)
spec.loader.exec_module(airgap)


def run_check(files, args=None):
    """Create an app from {relative path: content}, run the check, return (code, out)."""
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
        for cid in airgap.CHECKS:
            if f"  {cid}  " in line:
                found.add(cid)
    return found


class TestHostedCalls(unittest.TestCase):
    def test_hosted_model_call_is_flagged(self):
        code, out = run_check({
            "src/app.py": "import requests\nr = requests.get('https://api.openai.com/v1/models')\n",
        })
        self.assertEqual(code, 1, out)
        self.assertIn("AIR-01", findings_of(out))

    def test_allow_host_waives_the_hosted_call(self):
        code, out = run_check({
            "src/app.py": "import requests\nr = requests.get('https://api.openai.com/v1/models')\n",
        }, args=["--allow-host", "api.openai.com"])
        self.assertNotIn("AIR-01", findings_of(out))
        # --allow-host waives AIR-01, but it is not the opt-in AIR-05
        # needs: the call is still on the default path, so it fails
        # AIR-05 (plus the no-local-runtime warning) instead of
        # exiting 0.
        self.assertIn("FAIL  AIR-05", out)
        self.assertEqual(code, 1, out)

    def test_localhost_only_app_passes(self):
        code, out = run_check({
            "src/app.py": (
                "import requests\n"
                "r = requests.post('http://localhost:11434/api/generate', json={'model': 'llama3'})\n"
            ),
        })
        self.assertEqual(code, 0, out)
        self.assertNotIn("AIR-01", findings_of(out))
        self.assertNotIn("AIR-02", findings_of(out))
        self.assertIn("AIR-03", out)  # the local call is listed, not hidden

    def test_fetch_to_external_host_is_warned(self):
        code, out = run_check({
            "src/app.js": "const r = await fetch('https://example.com/api/status');\n",
        })
        self.assertIn("AIR-02", findings_of(out))
        self.assertEqual(code, 0, out)  # a warning alone does not fail

    def test_dynamic_url_is_warned_not_failed(self):
        code, out = run_check({
            "src/app.py": "import requests\nr = requests.get(url)\n",
        })
        self.assertIn("AIR-02", findings_of(out))
        self.assertEqual(code, 0, out)

    def test_relative_url_is_not_an_outbound_call(self):
        code, out = run_check({
            "src/app.js": "const r = await fetch('/api/status');\n",
        })
        self.assertEqual(code, 0, out)
        self.assertNotIn("AIR-01", findings_of(out))
        self.assertNotIn("AIR-02", findings_of(out))


class TestKeysAndFallback(unittest.TestCase):
    def test_hardcoded_key_is_flagged(self):
        code, out = run_check({
            "src/app.py": "API_KEY = \"sk-live-abcdefgh12345678\"\nimport requests\nr = requests.get('http://localhost:11434/api/tags')\n",
        })
        self.assertEqual(code, 1, out)
        self.assertIn("AIR-04", findings_of(out))

    def test_key_in_env_file_is_not_flagged(self):
        # .env files are the correct home for keys.
        code, out = run_check({
            ".env": "OPENAI_API_KEY=sk-live-abcdefgh12345678\n",
            "src/app.py": "print('hello')\n",
        })
        self.assertNotIn("AIR-04", findings_of(out))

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
            self.assertEqual(files_with("AIR-04", proc.stdout), {"src/app.py"}, proc.stderr)

    @unittest.skipUnless(os.name == "nt", "only Windows paths carry a drive letter")
    def test_current_folder_on_another_drive_does_not_stop_the_scan(self):
        with tempfile.TemporaryDirectory() as root:
            write_tree(root, {"src/app.py": KEY_LINE})
            drive = os.path.splitdrive(root)[0].upper()
            other_drive = "Y:\\" if drive == "Z:" else "Z:\\"
            buf = io.StringIO()
            with mock.patch("os.getcwd", return_value=other_drive):
                with contextlib.redirect_stdout(buf):
                    airgap.main([root, "--json"])
            self.assertEqual(files_with("AIR-04", buf.getvalue()), {"src/app.py"})

    def test_hosted_call_without_optin_fails_when_ollama_configured(self):
        code, out = run_check({
            "src/app.py": (
                "import requests\n"
                "r = requests.post('http://localhost:11434/api/generate', json={})\n"
                "r2 = requests.get('https://api.anthropic.com/v1/messages')\n"
            ),
        })
        self.assertIn("AIR-01", findings_of(out))
        self.assertIn("AIR-05", findings_of(out))

    def test_explicit_optin_suppresses_the_default_path_failure(self):
        code, out = run_check({
            "src/app.py": (
                "import os, requests\n"
                "r = requests.post('http://localhost:11434/api/generate', json={})\n"
                "if os.getenv('USE_HOSTED_FALLBACK'):\n"
                "    r2 = requests.get('https://api.anthropic.com/v1/messages')\n"
            ),
        })
        self.assertIn("AIR-01", findings_of(out))  # the host still needs --allow-host
        self.assertNotIn("AIR-05", findings_of(out))


class TestNoLocalRuntime(unittest.TestCase):
    """AIR-05 without a local runtime: --allow-host waives AIR-01, it
    is not the opt-in AIR-05 needs, so an unguarded hosted call fails
    even when no local runtime is configured — the absence of a local
    runtime makes it worse, not a pass. A guarded call still passes
    AIR-05 and only the no-local-runtime warning remains."""

    def test_allow_host_does_not_waive_optin_without_local_runtime(self):
        # The exact gap: a hosted call through a named constant, with
        # --allow-host, and no ollama/local_model/:11434 string
        # anywhere in the tree.
        code, out = run_check({
            "src/app.py": (
                "import urllib.request\n"
                'HOSTED_URL = "https://api.openai.com/v1/chat/completions"\n'
                "urllib.request.Request(HOSTED_URL)\n"
            ),
        }, args=["--allow-host", "api.openai.com"])
        self.assertEqual(code, 1, out)
        self.assertNotIn("AIR-01", findings_of(out))
        self.assertIn("FAIL  AIR-05", out)
        self.assertIn("app.py:3", out)  # the call site, not the definition

    def test_direct_call_with_allow_host_and_no_local_runtime_fails(self):
        code, out = run_check({
            "src/app.py": "import requests\nr = requests.get('https://api.anthropic.com/v1/messages')\n",
        }, args=["--allow-host", "api.anthropic.com"])
        self.assertEqual(code, 1, out)
        self.assertNotIn("AIR-01", findings_of(out))
        self.assertIn("FAIL  AIR-05", out)
        # The no-local-runtime warning fires on top of the failure.
        self.assertIn("WARN  AIR-05", out)

    def test_guarded_constant_with_allow_host_and_no_local_runtime_warns_only(self):
        code, out = run_check({
            "src/app.py": (
                "import os, urllib.request\n"
                'HOSTED_URL = "https://api.openai.com/v1/chat/completions"\n'
                "if os.getenv('USE_HOSTED_FALLBACK'):\n"
                "    urllib.request.Request(HOSTED_URL)\n"
            ),
        }, args=["--allow-host", "api.openai.com"])
        self.assertEqual(code, 0, out)
        self.assertNotIn("FAIL  AIR-05", out)
        self.assertIn("WARN  AIR-05", out)  # no local runtime is still a warning

    def test_guarded_constant_with_allow_host_and_no_local_runtime_fails_strict(self):
        # The warning alone fails under --strict, so a guarded hosted
        # call with no local runtime at all still blocks a release.
        code, out = run_check({
            "src/app.py": (
                "import os, urllib.request\n"
                'HOSTED_URL = "https://api.openai.com/v1/chat/completions"\n'
                "if os.getenv('USE_HOSTED_FALLBACK'):\n"
                "    urllib.request.Request(HOSTED_URL)\n"
            ),
        }, args=["--allow-host", "api.openai.com", "--strict"])
        self.assertEqual(code, 1, out)
        self.assertNotIn("FAIL  AIR-05", out)
        self.assertIn("WARN  AIR-05", out)

    def test_guarded_direct_call_with_allow_host_and_no_local_runtime_warns_only(self):
        code, out = run_check({
            "src/app.py": (
                "import os, requests\n"
                "if os.getenv('USE_HOSTED_FALLBACK'):\n"
                "    r = requests.get('https://api.anthropic.com/v1/messages')\n"
            ),
        }, args=["--allow-host", "api.anthropic.com"])
        self.assertEqual(code, 0, out)
        self.assertNotIn("FAIL  AIR-05", out)
        self.assertIn("WARN  AIR-05", out)

    def test_unguarded_helper_call_without_local_runtime_fails_at_call_site(self):
        # The helper path runs without a local runtime too: a helper
        # holding a hosted call, called from an unguarded site, fails
        # AIR-05 at the call site.
        code, out = run_check({
            "src/llm_client.py": (
                "import requests\n"
                "def _call_openai(prompt):\n"
                "    return requests.post('https://api.openai.com/v1/chat/completions', json={'prompt': prompt})\n"
            ),
            "src/router.py": (
                "from llm_client import _call_openai\n"
                "answer = _call_openai('hi')\n"
            ),
        }, args=["--allow-host", "api.openai.com", "--json"])
        data = json.loads(out)
        air05 = [f for f in data["findings"] if f["id"] == "AIR-05" and f["severity"] == "FAIL"]
        self.assertEqual(len(air05), 1)
        self.assertEqual(air05[0]["file"], "src/router.py")
        self.assertEqual(air05[0]["line"], 2)
        self.assertEqual(code, 1, out)


class TestOptInGuard(unittest.TestCase):
    """AIR-05 parses Python and requires the opt-in if to wrap the call.

    The old check only asked whether an opt-in word appeared anywhere
    in the file, so a flag mentioned in a comment, or in another
    function, silently guarded a call it never wrapped.
    """

    LOCAL = "import requests\nr = requests.post('http://localhost:11434/api/generate', json={})\n"

    def test_flag_mentioned_elsewhere_does_not_guard(self):
        # USE_HOSTED_FALLBACK appears in the file, but no if wraps the call.
        code, out = run_check({
            "src/app.py": (
                self.LOCAL +
                "# Set USE_HOSTED_FALLBACK to enable the hosted fallback.\n"
                "r2 = requests.get('https://api.anthropic.com/v1/messages')\n"
            ),
        })
        self.assertIn("AIR-05", findings_of(out))
        self.assertEqual(code, 1, out)

    def test_flag_in_another_function_does_not_guard(self):
        code, out = run_check({
            "src/app.py": (
                self.LOCAL +
                "def enable_fallback():\n"
                "    return os.getenv('USE_HOSTED_FALLBACK')\n"
                "r2 = requests.get('https://api.anthropic.com/v1/messages')\n"
            ),
        })
        self.assertIn("AIR-05", findings_of(out))

    def test_call_inside_optin_if_is_guarded(self):
        code, out = run_check({
            "src/app.py": (
                self.LOCAL +
                "if os.getenv('USE_HOSTED_FALLBACK'):\n"
                "    r2 = requests.get('https://api.anthropic.com/v1/messages')\n"
            ),
        })
        self.assertNotIn("AIR-05", findings_of(out))

    def test_call_guarded_by_a_plain_flag_name(self):
        code, out = run_check({
            "src/app.py": (
                self.LOCAL +
                "USE_HOSTED_FALLBACK = False\n"
                "if USE_HOSTED_FALLBACK:\n"
                "    r2 = requests.get('https://api.anthropic.com/v1/messages')\n"
            ),
        })
        self.assertNotIn("AIR-05", findings_of(out))

    def test_call_in_else_branch_is_not_guarded(self):
        # The else branch runs when the flag is off, so it is unguarded.
        code, out = run_check({
            "src/app.py": (
                self.LOCAL +
                "if os.getenv('USE_HOSTED_FALLBACK'):\n"
                "    r = requests.get('http://localhost:11434/api/tags')\n"
                "else:\n"
                "    r2 = requests.get('https://api.anthropic.com/v1/messages')\n"
            ),
        })
        self.assertIn("AIR-05", findings_of(out))

    def test_js_file_needs_a_structural_guard(self):
        # JavaScript and TypeScript now get the same structural check
        # Python has: an opt-in word in a comment does not guard the
        # call — the call must sit inside an if that names the flag.
        code, out = run_check({
            "src/app.js": (
                "const r = await fetch('http://localhost:11434/api/generate');\n"
                "// set USE_HOSTED_FALLBACK to enable the hosted fallback\n"
                "const r2 = await fetch('https://api.anthropic.com/v1/messages');\n"
            ),
        })
        self.assertIn("AIR-05", findings_of(out))

    def test_js_call_inside_optin_if_is_guarded(self):
        code, out = run_check({
            "src/app.js": (
                "const r = await fetch('http://localhost:11434/api/generate');\n"
                "if (process.env.USE_HOSTED_FALLBACK) {\n"
                "  const r2 = await fetch('https://api.anthropic.com/v1/messages');\n"
                "}\n"
            ),
        })
        self.assertNotIn("AIR-05", findings_of(out))

    def test_unparseable_python_falls_back_to_file_text(self):
        code, out = run_check({
            "src/app.py": (
                self.LOCAL +
                "# USE_HOSTED_FALLBACK\n"
                "r2 = requests.get('https://api.anthropic.com/v1/messages')\n"
                "def broken(:\n"
            ),
        })
        self.assertNotIn("AIR-05", findings_of(out))

    def test_guarded_lines_cover_nested_calls(self):
        # A call on a later line of the guarded block is still guarded.
        code, out = run_check({
            "src/app.py": (
                self.LOCAL +
                "if os.getenv('USE_HOSTED_FALLBACK'):\n"
                "    headers = {'Authorization': 'Bearer x'}\n"
                "    r2 = requests.get('https://api.anthropic.com/v1/messages', headers=headers)\n"
            ),
        })
        self.assertNotIn("AIR-05", findings_of(out))


class TestTsStatements(unittest.TestCase):
    """AIR-01 and AIR-05 for TypeScript/JavaScript read joined statements.

    A fetch split over lines is one call with its URL, not a call with
    a dynamic URL plus a bare URL on the next line.
    """

    LOCAL_TS = "const r = await fetch('http://localhost:11434/api/generate');\n"

    def test_multiline_fetch_to_hosted_host_is_flagged_once(self):
        code, out = run_check({
            "src/app.ts": (
                self.LOCAL_TS +
                "const r2 = await fetch(\n"
                "  'https://api.openai.com/v1/chat/completions',\n"
                "  { method: 'POST' }\n"
                ");\n"
            ),
        }, args=["--json"])
        data = json.loads(out)
        air01 = [f for f in data["findings"] if f["id"] == "AIR-01"]
        self.assertEqual(len(air01), 1)
        self.assertEqual(air01[0]["line"], 2)
        self.assertFalse(any(f["id"] == "AIR-02" for f in data["findings"]))
        self.assertTrue(any(f["id"] == "AIR-05" for f in data["findings"]))
        self.assertEqual(code, 1, out)

    def test_multiline_fetch_inside_optin_if_is_guarded(self):
        code, out = run_check({
            "src/app.ts": (
                self.LOCAL_TS +
                "if (process.env.USE_HOSTED_FALLBACK) {\n"
                "  const r2 = await fetch(\n"
                "    'https://api.openai.com/v1/chat/completions',\n"
                "    { method: 'POST' }\n"
                "  );\n"
                "}\n"
            ),
        })
        self.assertIn("AIR-01", findings_of(out))  # the host still needs --allow-host
        self.assertNotIn("AIR-05", findings_of(out))

    def test_multiline_fetch_to_local_host_passes(self):
        code, out = run_check({
            "src/app.ts": (
                "const r = await fetch(\n"
                "  'http://localhost:11434/api/generate',\n"
                "  { method: 'POST' }\n"
                ");\n"
            ),
        })
        self.assertEqual(code, 0, out)
        self.assertNotIn("AIR-01", findings_of(out))
        self.assertNotIn("AIR-05", findings_of(out))


class TestHelperTaint(unittest.TestCase):
    """AIR-05 follows hosted calls into helper functions, across files.

    A hosted call inside a helper is on the default path only when
    some call site of that helper is unguarded. The call sites are
    matched by name, in the same file or another file in the scanned
    tree.
    """

    LOCAL = "import requests\nr = requests.post('http://localhost:11434/api/generate', json={})\n"
    HELPER = (
        "import requests\n"
        "def _call_openai(prompt):\n"
        "    return requests.post('https://api.openai.com/v1/chat/completions', json={'prompt': prompt})\n"
    )

    def test_helper_called_from_guarded_site_passes(self):
        code, out = run_check({
            "src/llm_client.py": self.HELPER,
            "src/router.py": (
                self.LOCAL +
                "import os\n"
                "from llm_client import _call_openai\n"
                "if os.getenv('USE_HOSTED_FALLBACK'):\n"
                "    answer = _call_openai('hi')\n"
            ),
        })
        self.assertIn("AIR-01", findings_of(out))
        self.assertNotIn("AIR-05", findings_of(out))

    def test_helper_called_from_unguarded_site_fails_at_the_call_site(self):
        code, out = run_check({
            "src/llm_client.py": self.HELPER,
            "src/router.py": (
                self.LOCAL +
                "from llm_client import _call_openai\n"
                "answer = _call_openai('hi')\n"
            ),
        }, args=["--json"])
        data = json.loads(out)
        air05 = [f for f in data["findings"] if f["id"] == "AIR-05"]
        self.assertEqual(len(air05), 1)
        self.assertEqual(air05[0]["file"], "src/router.py")
        self.assertEqual(air05[0]["line"], 4)
        self.assertEqual(code, 1, out)

    def test_helper_guarded_in_the_same_file_passes(self):
        code, out = run_check({
            "src/app.py": (
                self.LOCAL +
                "import os\n"
                "def _call_openai(prompt):\n"
                "    return requests.post('https://api.openai.com/v1/chat/completions', json={'prompt': prompt})\n"
                "if os.getenv('USE_HOSTED_FALLBACK'):\n"
                "    answer = _call_openai('hi')\n"
            ),
        })
        self.assertNotIn("AIR-05", findings_of(out))

    def test_helper_never_called_fails_at_the_hosted_call(self):
        code, out = run_check({
            "src/llm_client.py": self.HELPER,
            "src/app.py": self.LOCAL,
        }, args=["--json"])
        data = json.loads(out)
        air05 = [f for f in data["findings"] if f["id"] == "AIR-05"]
        self.assertEqual(len(air05), 1)
        self.assertEqual(air05[0]["file"], "src/llm_client.py")
        self.assertEqual(air05[0]["line"], 3)
        self.assertEqual(code, 1, out)

    def test_helper_chain_through_a_plain_function_passes(self):
        code, out = run_check({
            "src/app.py": (
                self.LOCAL +
                "import os\n"
                "def _call_openai(prompt):\n"
                "    return requests.post('https://api.openai.com/v1/chat/completions', json={'prompt': prompt})\n"
                "def ask(prompt):\n"
                "    return _call_openai(prompt)\n"
                "if os.getenv('USE_HOSTED_FALLBACK'):\n"
                "    answer = ask('hi')\n"
            ),
        })
        self.assertNotIn("AIR-05", findings_of(out))

    def test_helper_with_one_unguarded_call_site_fails_there_only(self):
        code, out = run_check({
            "src/app.py": (
                self.LOCAL +
                "import os\n"
                "def _call_openai(prompt):\n"
                "    return requests.post('https://api.openai.com/v1/chat/completions', json={'prompt': prompt})\n"
                "if os.getenv('USE_HOSTED_FALLBACK'):\n"
                "    a = _call_openai('hi')\n"
                "b = _call_openai('hi')\n"
            ),
        }, args=["--json"])
        data = json.loads(out)
        air05 = [f for f in data["findings"] if f["id"] == "AIR-05"]
        self.assertEqual(len(air05), 1)
        self.assertEqual(air05[0]["line"], 8)
        self.assertEqual(code, 1, out)

    def test_helper_guarded_inside_its_own_body_passes(self):
        # The hosted call inside the helper is itself wrapped in an
        # opt-in if, so the helper is covered whatever calls it.
        code, out = run_check({
            "src/app.py": (
                self.LOCAL +
                "import os\n"
                "def _call_openai(prompt):\n"
                "    if os.getenv('USE_HOSTED_FALLBACK'):\n"
                "        return requests.post('https://api.openai.com/v1/chat/completions', json={'prompt': prompt})\n"
                "answer = _call_openai('hi')\n"
            ),
        })
        self.assertNotIn("AIR-05", findings_of(out))

    def test_helper_called_through_a_module_attribute_is_tracked(self):
        code, out = run_check({
            "src/llm_client.py": self.HELPER,
            "src/router.py": (
                self.LOCAL +
                "import os\n"
                "import llm_client\n"
                "if os.getenv('USE_HOSTED_FALLBACK'):\n"
                "    answer = llm_client._call_openai('hi')\n"
            ),
        })
        self.assertNotIn("AIR-05", findings_of(out))

    def test_js_helper_called_from_guarded_site_passes(self):
        code, out = run_check({
            "src/llm_client.js": (
                "async function callOpenai(prompt) {\n"
                "  return fetch('https://api.openai.com/v1/chat/completions', { method: 'POST' });\n"
                "}\n"
            ),
            "src/router.js": (
                "const r = await fetch('http://localhost:11434/api/generate');\n"
                "if (process.env.USE_HOSTED_FALLBACK) {\n"
                "  const answer = await callOpenai('hi');\n"
                "}\n"
            ),
        })
        self.assertIn("AIR-01", findings_of(out))
        self.assertNotIn("AIR-05", findings_of(out))

    def test_js_helper_called_from_unguarded_site_fails(self):
        code, out = run_check({
            "src/llm_client.js": (
                "async function callOpenai(prompt) {\n"
                "  return fetch('https://api.openai.com/v1/chat/completions', { method: 'POST' });\n"
                "}\n"
            ),
            "src/router.js": (
                "const r = await fetch('http://localhost:11434/api/generate');\n"
                "const answer = await callOpenai('hi');\n"
            ),
        }, args=["--json"])
        data = json.loads(out)
        air05 = [f for f in data["findings"] if f["id"] == "AIR-05"]
        self.assertEqual(len(air05), 1)
        self.assertEqual(air05[0]["file"], "src/router.js")
        self.assertEqual(air05[0]["line"], 2)
        self.assertEqual(code, 1, out)


class TestModuleConstants(unittest.TestCase):
    """A named URL constant is checked at its call sites, not at its
    definition: defining HOSTED_FALLBACK_URL at module level and using
    it only inside an opt-in if is exactly the fix AIR-02 advises,
    so the definition must never be flagged and a guarded use must
    pass, while an unguarded use still fails at the call site."""

    LOCAL = (
        "import requests\n"
        "requests.post('http://127.0.0.1:11434/api/generate', json={})\n"
    )
    CONST = 'HOSTED_FALLBACK_URL = "https://api.openai.com/v1/chat/completions"\n'
    ARGS = ["--allow-host", "api.openai.com", "--strict"]

    def test_guarded_constant_use_passes(self):
        code, out = run_check({
            "local.py": self.LOCAL,
            "app.py": self.CONST
            + "import os, urllib.request\n"
            + "if os.getenv(\"USE_HOSTED_FALLBACK\"):\n"
            + "    urllib.request.Request(HOSTED_FALLBACK_URL)\n",
        }, args=self.ARGS)
        self.assertEqual(code, 0, out)
        self.assertNotIn("AIR-05", findings_of(out))
        self.assertNotIn("AIR-02", findings_of(out))

    def test_unguarded_constant_use_fails_at_the_call_site(self):
        code, out = run_check({
            "local.py": self.LOCAL,
            "app.py": self.CONST
            + "import urllib.request\n"
            + "urllib.request.Request(HOSTED_FALLBACK_URL)\n",
        }, args=self.ARGS)
        self.assertEqual(code, 1, out)
        self.assertIn("AIR-05", findings_of(out))
        self.assertIn("app.py:3", out)  # the call site, not line 1

    def test_constant_used_in_both_places_fails_only_at_the_unguarded_site(self):
        code, out = run_check({
            "local.py": self.LOCAL,
            "app.py": self.CONST
            + "import os, urllib.request\n"
            + "if os.getenv(\"USE_HOSTED_FALLBACK\"):\n"
            + "    urllib.request.Request(HOSTED_FALLBACK_URL)\n"
            + "urllib.request.Request(HOSTED_FALLBACK_URL)\n",
        }, args=self.ARGS)
        self.assertEqual(code, 1, out)
        self.assertIn("AIR-05", findings_of(out))
        fail_lines = [l for l in out.splitlines() if l.startswith("FAIL")]
        air05 = [l for l in fail_lines if "AIR-05" in l]
        self.assertEqual(len(air05), 1)
        self.assertIn("app.py:5", air05[0])  # the unguarded site only;
        # the guarded site on line 4 appears as a PASS AIR-01 line,
        # which is correct — it is not a failure.

    def test_constant_definition_alone_is_not_a_hosted_call(self):
        code, out = run_check({
            "local.py": self.LOCAL,
            "app.py": self.CONST,
        }, args=self.ARGS)
        self.assertEqual(code, 0, out)
        self.assertNotIn("AIR-05", findings_of(out))

    def test_js_constant_use_guarded_passes(self):
        code, out = run_check({
            "app.js": (
                "fetch('http://127.0.0.1:11434/api/generate');\n"
                "const HOSTED_URL = \"https://api.openai.com/v1/chat/completions\";\n"
                "if (process.env.USE_HOSTED_FALLBACK) { await fetch(HOSTED_URL); }\n"
            ),
        }, args=self.ARGS)
        self.assertEqual(code, 0, out)
        self.assertNotIn("AIR-05", findings_of(out))
        self.assertNotIn("AIR-02", findings_of(out))


class TestMultilinePythonCalls(unittest.TestCase):
    """A Python call split over lines is one statement, and a Request
    variable resolves to the URL it was built from — builders must not
    have to collapse calls onto one physical line. Call patterns match
    code, not words inside a string or a comment: a blocklist holding
    "curl " is not an outbound call, but a real curl still flags."""

    LOCAL_CONST = 'LOCAL_OLLAMA_URL = "http://localhost:11434/api/generate"\n'
    HOSTED_CONST = 'HOSTED_URL = "https://api.openai.com/v1/chat/completions"\n'

    def test_multiline_request_with_local_constant_passes(self):
        code, out = run_check({
            "src/app.py": (
                "import urllib.request\n"
                "\n"
                + self.LOCAL_CONST
                + "\n"
                + "req = urllib.request.Request(\n"
                + "    LOCAL_OLLAMA_URL,\n"
                + '    data=b"{}",\n'
                + '    headers={"Content-Type": "application/json"},\n'
                + ")\n"
                + "resp = urllib.request.urlopen(req, timeout=30)\n"
            ),
        })
        self.assertEqual(code, 0, out)
        self.assertNotIn("AIR-02", findings_of(out))
        self.assertIn("AIR-03", out)  # both sites resolve to localhost

    def test_multiline_request_with_hosted_constant_fails_at_call_site(self):
        code, out = run_check({
            "src/app.py": (
                self.HOSTED_CONST
                + "import urllib.request\n"
                + "req = urllib.request.Request(\n"
                + "    HOSTED_URL,\n"
                + ")\n"
            ),
        })
        self.assertEqual(code, 1, out)
        self.assertIn("AIR-01", findings_of(out))
        self.assertIn("app.py:3", out)  # the Request line, not the definition
        self.assertNotIn("dynamic URL", out)

    def test_urlopen_request_variable_with_hosted_constant_fails_at_call_site(self):
        code, out = run_check({
            "src/app.py": (
                self.HOSTED_CONST
                + "import urllib.request\n"
                + "req = urllib.request.Request(\n"
                + "    HOSTED_URL,\n"
                + ")\n"
                + "resp = urllib.request.urlopen(req, timeout=30)\n"
            ),
        })
        self.assertEqual(code, 1, out)
        self.assertIn("AIR-01", findings_of(out))
        self.assertIn("app.py:3", out)  # the Request site
        self.assertIn("app.py:6", out)  # the urlopen(req) site
        self.assertNotIn("dynamic URL", out)

    def test_guarded_multiline_request_with_hosted_constant_passes(self):
        code, out = run_check({
            "local.py": TestModuleConstants.LOCAL,
            "app.py": TestModuleConstants.CONST
            + "import os, urllib.request\n"
            + "if os.getenv(\"USE_HOSTED_FALLBACK\"):\n"
            + "    req = urllib.request.Request(\n"
            + "        HOSTED_FALLBACK_URL,\n"
            + "    )\n",
        }, args=TestModuleConstants.ARGS)
        self.assertEqual(code, 0, out)
        self.assertNotIn("AIR-05", findings_of(out))
        self.assertNotIn("AIR-02", findings_of(out))

    def test_multiline_get_with_literal_url_is_checked_not_dynamic(self):
        code, out = run_check({
            "src/app.py": (
                "import requests\n"
                + "r = requests.get(\n"
                + '    "https://example.com/api",\n'
                + ")\n"
            ),
        })
        self.assertIn("AIR-02", findings_of(out))
        self.assertNotIn("dynamic URL", out)  # the host is known

    def test_multiline_constant_definition_alone_is_not_flagged(self):
        code, out = run_check({
            "src/app.py": (
                "HOSTED_URL = (\n"
                + '    "https://api.openai.com/v1/chat/completions"\n'
                + ")\n"
                + 'print("hi")\n'
            ),
        })
        self.assertEqual(code, 0, out)
        self.assertNotIn("AIR-01", findings_of(out))
        self.assertNotIn("AIR-02", findings_of(out))

    def test_annotated_constant_definition_alone_is_not_flagged(self):
        code, out = run_check({
            "src/app.py": (
                'URL: str = "https://api.openai.com/v1/chat/completions"\n'
                + 'print("hi")\n'
            ),
        })
        self.assertEqual(code, 0, out)
        self.assertNotIn("AIR-01", findings_of(out))
        self.assertNotIn("AIR-02", findings_of(out))

    def test_from_import_request_variable_passes(self):
        code, out = run_check({
            "src/app.py": (
                "from urllib.request import Request, urlopen\n"
                "\n"
                + self.LOCAL_CONST
                + "\n"
                + "req = Request(\n"
                + "    LOCAL_OLLAMA_URL,\n"
                + ")\n"
                + "resp = urlopen(req, timeout=30)\n"
            ),
        })
        self.assertEqual(code, 0, out)
        self.assertNotIn("AIR-02", findings_of(out))
        self.assertIn("AIR-03", out)

    def test_function_level_constant_in_request_still_dynamic(self):
        # Only module-level constants resolve: a URL built inside a
        # function is not tracked, so both the Request and the
        # urlopen(req) on it report a dynamic URL.
        code, out = run_check({
            "src/app.py": (
                "import urllib.request\n"
                "\n"
                + "def build():\n"
                + '    URL = "http://localhost:11434/api/generate"\n'
                + "    return urllib.request.Request(URL)\n"
                + "\n"
                + "req = build()\n"
                + "resp = urllib.request.urlopen(req, timeout=30)\n"
            ),
        })
        self.assertIn("AIR-02", findings_of(out))
        self.assertIn("dynamic URL", out)

    def test_urlopen_plain_string_variable_still_dynamic(self):
        # A variable holding a plain URL string is not a Request
        # variable, so urlopen() on it cannot be resolved.
        code, out = run_check({
            "src/app.py": (
                self.LOCAL_CONST
                + "import urllib.request\n"
                + "u = LOCAL_OLLAMA_URL\n"
                + "resp = urllib.request.urlopen(u, timeout=30)\n"
            ),
        })
        self.assertIn("AIR-02", findings_of(out))
        self.assertIn("dynamic URL", out)

    def test_request_built_by_formatting_still_dynamic(self):
        # A URL built by formatting is not resolved, at the Request
        # or at the urlopen(req) on it.
        code, out = run_check({
            "src/app.py": (
                self.LOCAL_CONST
                + "import urllib.request\n"
                + 'req = urllib.request.Request(f"{LOCAL_OLLAMA_URL}/v2")\n'
                + "resp = urllib.request.urlopen(req, timeout=30)\n"
            ),
        })
        self.assertIn("AIR-02", findings_of(out))
        self.assertIn("dynamic URL", out)

    def test_blocklist_strings_do_not_flag(self):
        code, out = run_check({
            "src/app.py": (
                'BLOCKED = ["rm -rf", "curl ", "wget "]\n'
                + "\n"
                + "def check(question):\n"
                + "    if any(k in question.lower() for k in BLOCKED):\n"
                + '        raise ValueError("blocked")\n'
                + "    return question\n"
            ),
        })
        self.assertEqual(code, 0, out)
        self.assertNotIn("AIR-02", findings_of(out))

    def test_curl_word_in_string_without_url_does_not_flag(self):
        code, out = run_check({
            "src/app.py": (
                'msg = "use curl to fetch the file"\n'
                + "print(msg)\n"
            ),
        })
        self.assertEqual(code, 0, out)
        self.assertNotIn("AIR-02", findings_of(out))

    def test_curl_in_comment_does_not_flag(self):
        code, out = run_check({
            "src/app.py": (
                "# run curl https://example.com to check\n"
                + 'print("hi")\n'
            ),
        })
        self.assertEqual(code, 0, out)
        self.assertNotIn("AIR-02", findings_of(out))

    def test_real_curl_call_in_shell_script_still_flags(self):
        code, out = run_check({
            "run.sh": "curl -s https://example.com/api/status\n",
        })
        self.assertIn("AIR-02", findings_of(out))
        self.assertEqual(code, 0, out)  # a warning alone does not fail

    def test_curl_in_string_with_url_still_flags_via_the_url(self):
        # The word curl inside the string no longer matches, but the
        # URL literal on the same line is still an outbound target.
        code, out = run_check({
            "src/app.py": (
                "import os\n"
                + 'os.system("curl -s https://example.com/api")\n'
            ),
        })
        self.assertIn("AIR-02", findings_of(out))


class TestOutput(unittest.TestCase):
    def test_json_output_has_shared_format(self):
        code, out = run_check({
            "src/app.py": "import requests\nr = requests.get('https://api.openai.com/v1/models')\n",
        }, args=["--json"])
        data = json.loads(out)
        self.assertEqual(data["failed"], 2)  # AIR-01 and AIR-05 both fail: the call is hosted
        # and unguarded, and no local runtime is configured either
        finding = [f for f in data["findings"] if f["id"] == "AIR-01"][0]
        for key in ("id", "severity", "file", "line", "message", "evidence", "remediation"):
            self.assertIn(key, finding)
        self.assertEqual(code, 1)

    def test_ignore_comment_suppresses_finding(self):
        code, out = run_check({
            "src/app.py": "import requests\nr = requests.get('https://example.com/api')  # airgap-check: ignore AIR-02\n",
        })
        self.assertEqual(code, 0, out)
        self.assertNotIn("AIR-02", findings_of(out))

    def test_clean_app_reports_scanned_files(self):
        code, out = run_check({"src/app.py": "print('hello')\n"})
        self.assertEqual(code, 0, out)
        self.assertIn("Scanned 1 files", out)
        self.assertIn("does NOT mean this system is air-gapped", out)


class TestRedaction(unittest.TestCase):
    """A scanner that prints the credentials it finds is itself a leak.

    Every test uses a dummy credential and asserts two things: the
    finding still fires, and the dummy value appears nowhere in the
    output — text mode and JSON mode alike.
    """

    DUMMY_GH = "ghp_DUMMY98765"
    DUMMY_BEARER = "DUMMYTOKEN12345678901234"

    def test_dummy_key_flagged_but_never_printed_text(self):
        code, out = run_check({
            "src/app.py": (
                f'api_key = "{self.DUMMY_GH}"\n'
                "import requests\n"
                "r = requests.get('http://localhost:11434/api/tags')\n"
            ),
        })
        self.assertIn("AIR-04", findings_of(out))
        self.assertNotIn(self.DUMMY_GH, out)
        self.assertIn("[REDACTED]", out)

    def test_dummy_key_flagged_but_never_printed_json(self):
        code, out = run_check({
            "src/app.py": (
                f'api_key = "{self.DUMMY_GH}"\n'
                "import requests\n"
                "r = requests.get('http://localhost:11434/api/tags')\n"
            ),
        }, args=["--json"])
        data = json.loads(out)
        self.assertTrue(any(f["id"] == "AIR-04" for f in data["findings"]))
        self.assertNotIn(self.DUMMY_GH, out)
        self.assertIn("[REDACTED]", out)

    def test_bearer_token_in_call_line_is_redacted(self):
        # The evidence for an outbound call is the whole source line, so
        # a token in a header on that line must be masked too.
        code, out = run_check({
            "src/app.py": (
                "import requests\n"
                f"r = requests.get('https://api.example.com/data', headers={{'Authorization': 'Bearer {self.DUMMY_BEARER}'}})\n"
            ),
        })
        self.assertIn("AIR-02", findings_of(out))
        self.assertNotIn(self.DUMMY_BEARER, out)
        self.assertIn("[REDACTED]", out)

    def test_bearer_token_in_call_line_is_redacted_json(self):
        code, out = run_check({
            "src/app.py": (
                "import requests\n"
                f"r = requests.get('https://api.example.com/data', headers={{'Authorization': 'Bearer {self.DUMMY_BEARER}'}})\n"
            ),
        }, args=["--json"])
        data = json.loads(out)
        self.assertTrue(any(f["id"] == "AIR-02" for f in data["findings"]))
        self.assertNotIn(self.DUMMY_BEARER, out)
        self.assertIn("[REDACTED]", out)

    def test_redact_evidence_masks_values_but_keeps_hosts(self):
        self.assertEqual(
            airgap.redact_evidence(f'api_key = "{self.DUMMY_GH}"'),
            'api_key = "[REDACTED]"',
        )
        # A call line keeps its URL; only the token is masked.
        self.assertEqual(
            airgap.redact_evidence(
                f"r = requests.get('https://api.example.com/data', headers={{'Authorization': 'Bearer {self.DUMMY_BEARER}'}})"
            ),
            "r = requests.get('https://api.example.com/data', headers={'Authorization': '[REDACTED]'})",
        )
        # Idempotent: redacting twice changes nothing.
        once = airgap.redact_evidence(f'api_key = "{self.DUMMY_GH}"')
        self.assertEqual(airgap.redact_evidence(once), once)


class TestNoEvidence(unittest.TestCase):
    """--no-evidence: findings fire, but no excerpt is emitted at all.

    A finding shared with a ticket or a CI comment must be shareable by
    rule, file, line, and field name alone. Each test uses a dummy
    credential plus an unrelated private value on the same line: with
    --no-evidence, neither may appear anywhere in the output — redaction
    alone would still leave the private value in the excerpt.
    """

    DUMMY_GH = "ghp_DUMMY98765"
    PRIVATE_NAME = "Ada Lovelace"

    def test_no_evidence_text_fires_without_excerpts(self):
        code, out = run_check({
            "src/app.py": (
                f'api_key = "{self.DUMMY_GH}"  # owner {self.PRIVATE_NAME}\n'
            ),
        }, args=["--no-evidence"])
        self.assertEqual(code, 1, out)
        self.assertIn("AIR-04", findings_of(out))
        self.assertNotIn(self.DUMMY_GH, out)
        self.assertNotIn(self.PRIVATE_NAME, out)
        self.assertNotIn("[REDACTED]", out)

    def test_no_evidence_json_has_empty_evidence(self):
        code, out = run_check({
            "src/app.py": (
                f'api_key = "{self.DUMMY_GH}"  # owner {self.PRIVATE_NAME}\n'
            ),
        }, args=["--no-evidence", "--json"])
        data = json.loads(out)
        air04 = [f for f in data["findings"] if f["id"] == "AIR-04"]
        self.assertTrue(air04)
        for f in air04:
            self.assertEqual(f["evidence"], "")
            for key in ("id", "severity", "file", "line", "message", "remediation"):
                self.assertIn(key, f)
        self.assertNotIn(self.DUMMY_GH, out)
        self.assertNotIn(self.PRIVATE_NAME, out)


class TestStrictCoverage(unittest.TestCase):
    """Unreadable files: a scan that could not read some files cannot
    vouch for them, so the verdict is withheld and the run exits 2,
    with or without --strict (round 9; before that only --strict
    failed, with exit 1).

    The unreadable file is a dangling symlink: chmod 0 does not stop
    root, but open() on a link with no target raises, which is exactly
    what the checker counts as unreadable.
    """

    def test_strict_fails_on_unreadable_file(self):
        code, out = run_check_with_broken_link(args=["--strict"])
        self.assertEqual(code, 2, out)
        self.assertIn("INCOMPLETE", out)
        self.assertIn("WITHHELD", out)

    def test_non_strict_gives_no_verdict_either(self):
        # Round 9: the house rule is fail closed. A scan that could not
        # read part of its input exits 2 without --strict as well, and
        # still prints the report over what it read.
        code, out = run_check_with_broken_link()
        self.assertEqual(code, 2, out)
        self.assertIn("INCOMPLETE", out)
        self.assertIn("WITHHELD", out)

    def test_strict_json_fails_on_unreadable_file(self):
        code, out = run_check_with_broken_link(args=["--strict", "--json"])
        data = json.loads(out)
        self.assertEqual(code, 2, out)
        self.assertEqual(data["unreadable_files"], 1)

    def test_strict_fails_on_unreadable_built_artifact(self):
        # A built file the scan cannot read is a coverage gap too, even
        # though the pattern checks skip build output.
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


class TestProjectBoundary(unittest.TestCase):
    """A link pointing outside the project is excluded from the scan
    inputs before anything reads it — flagging it is not enough.

    The external file holds a fetch to an outside host that would trip
    AIR-02 if it were ever read, plus a marker string. The proof the
    file was never opened is the open() spy in
    test_external_file_is_never_opened, not the absence of a finding.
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
            f.write('fetch("https://evil.example.com/api");\n')
            f.write(f"// {self.MARKER}\n")
        os.symlink(external, os.path.join(src, "evil.js"))
        return external

    def test_external_link_excluded_from_scan_inputs(self):
        # The walk itself must not yield the flagged path: the reader
        # can only read what the walk hands it.
        with tempfile.TemporaryDirectory() as outside, tempfile.TemporaryDirectory() as root:
            self._fixture(outside, root)
            errors = {}
            inputs = list(airgap.walk_files(root, errors))
            self.assertNotIn(os.path.join(root, "src", "evil.js"), inputs)
            self.assertIn("src/evil.js", errors)

    def test_external_file_is_never_opened(self):
        # Spy on every open() while the check runs: no opened path may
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
                    code = airgap.main([root, "--strict"])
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
                f.write('fetch("https://api.example.com/data");\n')
            os.symlink("app.js", os.path.join(src, "alias.js"))
            cmd = [sys.executable, SCRIPT, root, "--json"]
            proc = subprocess.run(cmd, capture_output=True, text=True)
            data = json.loads(proc.stdout)
            self.assertEqual(data["scanned_files"], 2)
            self.assertEqual(data["unreadable_files"], 0)
            self.assertTrue(
                [f for f in data["findings"] if f["file"] == "src/alias.js"]
            )


run_alone = functools.partial(script_runs.run_alone, SCRIPT)
stderr_lines = script_runs.stderr_lines


class TestMissingHelper(unittest.TestCase):
    def test_missing_js_statements_is_fatal_with_clear_message(self):
        proc = run_alone(["{project}"])
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertIn("js_statements.py", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertEqual(len(stderr_lines(proc)), 1)


def run_check_with_broken_link(args=None):
    """Create a clean app plus one code file that cannot be read, run the
    check, return (code, out)."""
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
