"""Max-test wave 2 regressions for scripts/airgap-check.py (grader W1).

Four faults a new probe set found, each with a small project written to
a temp dir and the script run as a subprocess. Standard library only, no
network. Every key-looking value is made up.

    python3 -m unittest scripts.tests.test_max_w1_airgap -v

Classes named ...Guard hold behaviour that was already right before this
patch and must stay right: they are guards, not failing-first tests.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
SCRIPT = os.path.join(REPO, "scripts", "airgap-check.py")
REFERENCE = os.path.join(REPO, "air-gapped-deployment", "references", "airgap-check.md")

BOM = "﻿"
MADE_UP_KEY = "sk-proj-" + "Zq8Lm2Xv9Kt4Rb7Wn1Yc6Hd3Jf5Pg0Sa"
LOCAL_CALL = (
    "import json\nimport urllib.request\n\nOLLAMA_CHAT = \"http://127.0.0.1:11434/api/chat\"\n\n\n"
    "def chat(messages):\n"
    "    body = json.dumps({\"model\": \"qwen2.5:14b\", \"messages\": messages}).encode()\n"
    "    req = urllib.request.Request(OLLAMA_CHAT, data=body)\n"
    "    with urllib.request.urlopen(req, timeout=120) as resp:\n"
    "        return json.load(resp)\n"
)
UNGUARDED = (
    "import os\nimport requests\n\nUSE_HOSTED = os.environ.get(\"USE_HOSTED\") == \"1\"\n\n\n"
    "def ask(q):\n"
    "    return requests.post(\"https://api.openai.com/v1/chat/completions\", json={\"q\": q})\n"
)


def check(files, args=("--json", "--strict")):
    """Write files (rel path -> text), run the scan, return (exit code, findings that are FAIL or WARN, stdout + stderr)."""
    with tempfile.TemporaryDirectory() as root:
        for rel, text in files.items():
            path = os.path.join(root, *rel.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="") as handle:
                handle.write(text)
        proc = subprocess.run([sys.executable, SCRIPT, root, *args], capture_output=True, text=True,
                              encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"}, timeout=120)
    try:
        findings = [f for f in json.loads(proc.stdout)["findings"] if f["severity"] in ("FAIL", "WARN")]
    except (ValueError, KeyError):
        findings = []
    return proc.returncode, findings, proc.stdout + proc.stderr


def found(findings):
    return sorted({f["id"] + " " + f["severity"] for f in findings})


class ByteOrderMarkOnAPythonFile(unittest.TestCase):
    """Windows editors and PowerShell write UTF-8 with a byte order mark. The mark made the Python parse
    fail, so the file fell back to the file-wide opt-in check: a flag named anywhere passed every call."""

    def test_unguarded_hosted_call_is_not_passed_by_a_flag_named_elsewhere(self):
        code, findings, text = check({"rag/llm.py": BOM + UNGUARDED})
        self.assertEqual(code, 1, text)
        self.assertIn("AIR-05 FAIL", found(findings), text)

    def test_the_same_file_without_the_mark_Guard(self):
        code, findings, text = check({"rag/llm.py": UNGUARDED})
        self.assertEqual(code, 1, text)
        self.assertIn("AIR-05 FAIL", found(findings), text)

    def test_local_call_through_a_constant_still_resolves(self):
        code, findings, text = check({"rag/llm.py": BOM + LOCAL_CALL})
        self.assertEqual((code, found(findings)), (0, []), text)

    def test_guarded_call_with_the_mark_Guard(self):
        guarded = (
            "import os\nimport requests\n\n\ndef ask(q):\n    if os.environ.get(\"USE_HOSTED\") == \"1\":\n"
            "        return requests.post(\"https://api.openai.com/v1/chat/completions\", json={\"q\": q})\n    return None\n"
        )
        code, findings, text = check({"rag/llm.py": BOM + guarded, "rag/local.py": LOCAL_CALL},
                                     args=("--json", "--strict", "--allow-host", "api.openai.com"))
        self.assertEqual((code, found(findings)), (0, []), text)


class KeyUnderAQuotedName(unittest.TestCase):
    """AIR-04 matched `api_key = "..."` but not the same key under a quoted name (a dict, a JSON config,
    a header map) or written into the environment in code."""

    def assert_key_found(self, files):
        code, findings, text = check(files)
        self.assertEqual(code, 1, text)
        self.assertIn("AIR-04 FAIL", found(findings), text)
        self.assertNotIn(MADE_UP_KEY, text, "the key itself must not be printed")

    def test_python_dict(self):
        self.assert_key_found({"app/cfg.py": "CONFIG = {\"api_key\": \"" + MADE_UP_KEY + "\", \"model\": \"local\"}\n"})

    def test_json_config(self):
        self.assert_key_found({"config/settings.json": "{\n  \"apiKey\": \"" + MADE_UP_KEY + "\"\n}\n", "app/a.py": "VALUE = 1\n"})

    def test_typescript_header_map(self):
        self.assert_key_found({"src/client.ts": (
            "const headers = { 'x-api-key': '" + MADE_UP_KEY + "' };\n"
            "export const ask = (q: string) => fetch('http://localhost:8000/ask', { method: 'POST', headers, body: q });\n")})

    def test_subscript_assignment(self):
        self.assert_key_found({"app/cfg.py": "settings = {}\nsettings[\"api_key\"] = \"" + MADE_UP_KEY + "\"\n"})

    def test_key_written_into_the_environment_python(self):
        self.assert_key_found({"app/boot.py": "import os\n\nos.environ[\"OPENAI_API_KEY\"] = \"" + MADE_UP_KEY + "\"\n"})

    def test_key_written_with_setdefault(self):
        self.assert_key_found({"app/boot.py": "import os\n\nos.environ.setdefault(\"OPENAI_API_KEY\", \"" + MADE_UP_KEY + "\")\n"})

    def test_key_written_into_the_environment_javascript(self):
        self.assert_key_found({"src/boot.js": "process.env.OPENAI_API_KEY = '" + MADE_UP_KEY + "';\n"})


class QuotedNamesThatAreNotKeysGuard(unittest.TestCase):
    """The quoted-name form asks for a key-shaped value (16 or more characters with a letter and a digit),
    so interface text and field names stay quiet."""

    def assert_quiet(self, files):
        code, findings, text = check(files)
        self.assertEqual((code, found(findings)), (0, []), text)

    def test_translation_file(self):
        self.assert_quiet({"web/locales/en.json": (
            "{\n  \"password\": \"Password\",\n  \"secret\": \"required\",\n  \"apiKey\": \"password_confirmation\",\n"
            "  \"passwd\": \"/account/reset-password/confirm\"\n}\n"), "app/a.py": "VALUE = 1\n"})

    def test_value_read_from_the_environment(self):
        self.assert_quiet({"app/cfg.py": (
            "import os\n\nCONFIG = {\"api_key\": os.environ[\"LOCAL_API_KEY\"], \"password\": os.getenv(\"DB_PASSWORD\")}\n"
            "os.environ[\"HF_HUB_OFFLINE\"] = \"1\"\nos.environ.setdefault(\"TOKENIZERS_PARALLELISM\", \"false\")\n")})

    def test_documented_placeholder(self):
        self.assert_quiet({"config/settings.json": "{\n  \"apiKey\": \"your-api-key-goes-here-1234\"\n}\n", "app/a.py": "VALUE = 1\n"})


class PlaceholderKeyForALocalServer(unittest.TestCase):
    """A local OpenAI-compatible server (vLLM, llama.cpp, LM Studio) takes any key; clients must still pass
    one. The usual stand-ins are not keys, and a FAIL on them was a false alarm on the skill's own target."""

    def test_usual_stand_ins_pass(self):
        for value in ("not-needed", "lm-studio", "sk-no-key-required", "no-key-required", "not-required", "dummy-key"):
            with self.subTest(value=value):
                code, findings, text = check({"serve/client.py": (
                    "from openai import OpenAI\n\n"
                    "client = OpenAI(base_url=\"http://192.168.10.20:8000/v1\", api_key=\"" + value + "\")\n")})
                self.assertEqual((code, found(findings)), (0, []), text)

    def test_stand_in_written_into_the_environment_passes(self):
        code, findings, text = check({"serve/boot.py": "import os\n\nos.environ[\"OPENAI_API_KEY\"] = \"not-needed\"\n"})
        self.assertEqual((code, found(findings)), (0, []), text)

    def test_a_real_looking_key_beside_a_local_url_still_fails_Guard(self):
        code, findings, text = check({"serve/client.py": (
            "from openai import OpenAI\n\n"
            "client = OpenAI(base_url=\"http://192.168.10.20:8000/v1\", api_key=\"" + MADE_UP_KEY + "\")\n")})
        self.assertEqual(code, 1, text)
        self.assertIn("AIR-04 FAIL", found(findings), text)

    def test_a_stand_in_word_inside_a_longer_value_still_fails_Guard(self):
        code, findings, text = check({"serve/client.py": "api_key = \"dummy-key-Ab3dEf6hIj9kLm2nOp5q\"\n"})
        self.assertEqual(code, 1, text)
        self.assertIn("AIR-04 FAIL", found(findings), text)


class UrlBuiltFromANameAndAPath(unittest.TestCase):
    """`BASE + "/chat"` was read as a same-origin path because its first string starts with a slash, so the
    call was dropped without a word: a hosted call through a base-URL constant gave a clean report."""

    def test_python_constant_plus_path_is_the_hosted_call_it_is(self):
        code, findings, text = check({"rag/llm.py": (
            "import requests\n\nOPENAI_BASE = \"https://api.openai.com/v1\"\n\n\n"
            "def ask(q):\n    return requests.post(OPENAI_BASE + \"/chat/completions\", json={\"q\": q})\n")})
        self.assertEqual(code, 1, text)
        self.assertIn("AIR-01 FAIL", found(findings), text)

    def test_typescript_constant_plus_path(self):
        code, findings, text = check({"src/llm.ts": (
            "const API = 'https://api.openai.com/v1';\n"
            "export const ask = (q: string) => fetch(API + '/chat/completions', { method: 'POST', body: q });\n")})
        self.assertEqual(code, 1, text)
        self.assertIn("AIR-01 FAIL", found(findings), text)

    def test_constant_cleaned_with_rstrip_plus_path(self):
        code, findings, text = check({"rag/llm.py": (
            "import requests\n\nOPENAI_BASE = \"https://api.openai.com/v1/\"\n\n\n"
            "def ask(q):\n    return requests.post(OPENAI_BASE.rstrip(\"/\") + \"/chat/completions\", json={\"q\": q})\n")})
        self.assertEqual(code, 1, text)
        self.assertIn("AIR-01 FAIL", found(findings), text)

    def test_unknown_name_plus_path_is_a_dynamic_url_warning(self):
        code, findings, text = check({"rag/llm.py": (
            "import requests\n\n\ndef ask(base, q):\n    return requests.post(base + \"/chat/completions\", json={\"q\": q})\n")})
        self.assertEqual((code, found(findings)), (1, ["AIR-02 WARN"]), text)

    def test_local_constant_plus_path_passes_and_is_listed(self):
        code, _, text = check({"rag/llm.py": (
            "import requests\n\nOLLAMA = \"http://127.0.0.1:11434\"\n\n\n"
            "def ask(q):\n    return requests.post(OLLAMA + \"/api/chat\", json={\"q\": q})\n")}, args=("--strict",))
        self.assertEqual(code, 0, text)
        self.assertIn("AIR-03", text)


class HostBuiltAtRunTime(unittest.TestCase):
    """A host that is a placeholder ({host}, %s) was read as a bare service name and passed as local; a
    URL that starts with a bare "https://" and adds the host was dropped. Both are dynamic URLs."""

    CASES = {
        "python f-string": ("a.py", "import requests\n\n\ndef models(host):\n    return requests.get(f\"https://{host}/v1/models\")\n"),
        "python percent format": ("a.py", "import httpx\n\n\ndef models(host):\n    return httpx.post(\"https://%s/v1\" % host)\n"),
        "python scheme plus host": ("a.py", "import requests\n\n\ndef call(host, path):\n    return requests.post(\"https://\" + host + path, json={})\n"),
        "typescript scheme plus host": ("a.ts", "export const call = (host: string) => fetch('https://' + host + '/v1');\n"),
    }

    def test_each_is_a_dynamic_url_warning(self):
        for name, (rel, source) in self.CASES.items():
            with self.subTest(name=name):
                code, findings, text = check({rel: source})
                self.assertEqual((code, found(findings)), (1, ["AIR-02 WARN"]), text)
                self.assertNotIn("AIR-03", text)


class SameOriginPathsGuard(unittest.TestCase):
    """A path that is the whole first argument is still a same-origin call and not a finding."""

    def test_browser_calls(self):
        code, findings, text = check({"web/src/api.ts": (
            "export const ask = (q: string) => fetch('/api/ask', { method: 'POST', body: q });\n"
            "export const comments = (id: string) => fetch('/api/items/' + id + '/comments');\n"
            "export const search = (qs: string) => fetch(\"/api/search?\" + qs);\n"
            "export const del = (id: string) => axios.delete('/api/items/' + encodeURIComponent(id));\n")})
        self.assertEqual((code, found(findings)), (0, []), text)

    def test_exported_local_constant_plus_path(self):
        code, findings, text = check({"web/src/cfg.ts": (
            "export const base = 'http://localhost:8000';\nexport const ping = () => fetch(base + '/healthz');\n")})
        self.assertEqual((code, found(findings)), (0, []), text)


class HostedUrlHeldInANameTheCallCannotResolve(unittest.TestCase):
    """A line that only defines a URL was never reported in Python, JavaScript or TypeScript: the call
    site was to carry the finding. When the call site cannot resolve the name (a local variable, an
    attribute, a constant imported from config.py) the hosted host was named nowhere, and the run ended
    with a dynamic-URL warning and exit 0."""

    def fails(self, files, where, args=("--json",)):
        code, findings, text = check(files, args=args)
        self.assertEqual(code, 1, text)
        hits = [(f["file"], f["line"]) for f in findings if f["id"] == "AIR-01" and f["severity"] == "FAIL"]
        self.assertIn(where, hits, text)

    def test_python_local_variable(self):
        self.fails({"rag/llm.py": (
            "import requests\n\n\ndef ask(q):\n    url = \"https://api.openai.com/v1/chat/completions\"\n"
            "    return requests.post(url, json={\"q\": q})\n")}, ("rag/llm.py", 5))

    def test_python_attribute(self):
        self.fails({"rag/llm.py": (
            "import requests\n\n\nclass Client:\n    def __init__(self):\n"
            "        self.base = \"https://api.anthropic.com/v1/messages\"\n\n"
            "    def ask(self, q):\n        return requests.post(self.base, json={\"q\": q})\n")}, ("rag/llm.py", 6))

    def test_python_constant_imported_by_another_file(self):
        self.fails({
            "app/config.py": "OPENAI_URL = \"https://api.openai.com/v1/chat/completions\"\n",
            "app/llm.py": "import requests\nfrom app.config import OPENAI_URL\n\n\ndef ask(q):\n    return requests.post(OPENAI_URL, json={\"q\": q})\n",
        }, ("app/config.py", 1))

    def test_typescript_constant_exported_to_another_file(self):
        self.fails({
            "src/config.ts": "export const OPENAI_URL = 'https://api.openai.com/v1/chat/completions';\n",
            "src/llm.ts": "import { OPENAI_URL } from './config';\nexport const ask = (q: string) => fetch(OPENAI_URL, { method: 'POST', body: q });\n",
        }, ("src/config.ts", 1))

    def test_constant_handed_to_a_client_the_scanner_does_not_know(self):
        self.fails({"rag/llm.py": (
            "import httpx\n\nAPI = \"https://api.mistral.ai/v1\"\nclient = httpx.Client(base_url=API)\n")}, ("rag/llm.py", 3))


class UrlDefinitionsGuard(unittest.TestCase):
    """What the definition rule must leave alone."""

    def test_constant_resolved_at_a_call_in_its_own_file_is_reported_once_at_the_call(self):
        code, findings, text = check({"rag/llm.py": (
            "import requests\n\nOPENAI_URL = \"https://api.openai.com/v1/chat/completions\"\n\n\n"
            "def ask(q):\n    return requests.post(OPENAI_URL, json={\"q\": q})\n")})
        self.assertEqual(code, 1, text)
        self.assertEqual([f["line"] for f in findings if f["id"] == "AIR-01"], [7], text)

    def test_exported_typescript_constant_used_in_its_own_file_is_reported_once(self):
        code, findings, text = check({"src/llm.ts": (
            "export const OPENAI_URL = 'https://api.openai.com/v1/chat/completions';\n"
            "export const ask = (q: string) => fetch(OPENAI_URL, { method: 'POST', body: q });\n")})
        self.assertEqual(code, 1, text)
        self.assertEqual(len([f for f in findings if f["id"] == "AIR-01"]), 1, text)

    def test_local_constants_in_a_config_module_are_quiet(self):
        code, findings, text = check({"app/config.py": (
            "LLM_URL = \"http://vllm:8000/v1\"\nQDRANT_URL: str = \"http://qdrant:6333\"\nOLLAMA = \"http://127.0.0.1:11434\"\n")})
        self.assertEqual((code, found(findings)), (0, []), text)

    def test_request_built_from_a_constant_is_not_reported_twice(self):
        code, findings, text = check({"rag/llm.py": (
            "from urllib.request import Request, urlopen\n\nOPENAI_URL = \"https://api.openai.com/v1/chat/completions\"\n\n\n"
            "def ask(body):\n    req = Request(OPENAI_URL, data=body)\n    return urlopen(req)\n")})
        self.assertEqual(code, 1, text)
        self.assertEqual(len([f for f in findings if f["id"] == "AIR-01"]), 1, text)

    def test_guarded_fallback_with_its_url_in_config_passes_once_the_host_is_allowed(self):
        files = {
            "app/config.py": "HOSTED_FALLBACK_URL = \"https://api.openai.com/v1/chat/completions\"\nOLLAMA = \"http://127.0.0.1:11434\"\n",
            "app/llm.py": (
                "import os\nimport requests\nfrom app import config\n\n\ndef ask(q, consent):\n"
                "    if os.environ.get(\"USE_HOSTED\") == \"1\" and consent:\n"
                "        return requests.post(config.HOSTED_FALLBACK_URL, json={\"q\": q})\n    return None\n"),
        }
        code, findings, text = check(files, args=("--json", "--allow-host", "api.openai.com"))
        self.assertEqual(code, 0, text)
        self.assertEqual([f for f in findings if f["severity"] == "FAIL"], [], text)

    def test_guarded_local_variable_passes_once_the_host_is_allowed(self):
        files = {"app/llm.py": (
            "import os\nimport requests\n\nOLLAMA = \"http://127.0.0.1:11434\"\n\n\ndef ask(q, consent):\n"
            "    if os.environ.get(\"USE_HOSTED\") == \"1\" and consent:\n"
            "        url = \"https://api.openai.com/v1/chat/completions\"\n"
            "        return requests.post(url, json={\"q\": q})\n"
            "    return requests.post(OLLAMA + \"/api/chat\", json={\"q\": q})\n\n\nask(\"q\", False)\n")}
        code, findings, text = check(files, args=("--json", "--allow-host", "api.openai.com"))
        self.assertEqual(code, 0, text)
        self.assertEqual([f for f in findings if f["severity"] == "FAIL"], [], text)


class LockFileHostsAreListedOnce(unittest.TestCase):
    """A real React app's package-lock.json gave 66 of the run's 71 warnings: one line per package, all
    naming the same registry. A lock file now gives one finding per host, with the count in its message."""

    LOCK = json.dumps({
        "name": "web", "lockfileVersion": 3, "packages": {
            "node_modules/a": {"version": "1.0.0", "resolved": "https://registry.npmjs.org/a/-/a-1.0.0.tgz"},
            "node_modules/b": {"version": "1.0.0", "resolved": "https://registry.npmjs.org/b/-/b-1.0.0.tgz",
                               "funding": {"url": "https://github.com/sponsors/b"}},
            "node_modules/c": {"version": "1.0.0", "resolved": "https://registry.npmjs.org/c/-/c-1.0.0.tgz"},
            "node_modules/d": {"version": "1.0.0", "resolved": "https://registry.npmjs.org/d/-/d-1.0.0.tgz"},
        }}, indent=2) + "\n"

    def test_one_finding_per_host_with_the_count(self):
        code, findings, text = check({"web/package-lock.json": self.LOCK, "web/src/a.js": "export const a = 1;\n"}, args=("--json",))
        self.assertEqual(code, 0, text)
        messages = sorted(f["message"] for f in findings if f["file"] == "web/package-lock.json")
        self.assertEqual(len(messages), 2, text)
        self.assertIn("github.com", messages[0])
        self.assertIn("registry.npmjs.org", messages[1])
        self.assertIn("4 lines of this lock file", messages[1])

    def test_strict_still_fails_on_the_lock_file_hosts_Guard(self):
        code, findings, text = check({"web/package-lock.json": self.LOCK, "web/src/a.js": "export const a = 1;\n"})
        self.assertEqual(code, 1, text)
        self.assertEqual(found(findings), ["AIR-02 WARN"], text)

    def test_a_source_file_keeps_one_finding_per_line_Guard(self):
        code, findings, text = check({"web/src/a.js": (
            "export const a = () => fetch('https://metrics.example.org/a');\n"
            "export const b = () => fetch('https://metrics.example.org/b');\n")})
        self.assertEqual(len([f for f in findings if f["id"] == "AIR-02"]), 2, text)


class ManyFunctionsDoNotMakeTheScanCrawl(unittest.TestCase):
    """The opt-in check looked for every function name of the tree in every JavaScript statement, one
    regular expression search each. The repo's own scripts folder (4 MB) took 3 min 45 s; this tree
    (3,000 Python functions, 3,000 JavaScript statements, one hosted call) took more than 2 minutes.
    The limit here is 60 seconds, far above what the scan needs now (about 1 second on the test machine)."""

    def test_scan_ends_well_inside_a_minute_with_the_same_findings(self):
        files = {
            "helpers.py": "".join(f"def helper_{n}(x):\n    return x + {n}\n\n\n" for n in range(3000)),
            "app.js": "".join(f"const value_{n} = compute_{n % 7}(input_{n}, {n});\n" for n in range(3000)),
            "llm.py": "import requests\n\n\ndef ask(q):\n    return requests.post(\"https://api.openai.com/v1/chat/completions\", json={\"q\": q})\n",
        }
        with tempfile.TemporaryDirectory() as root:
            for rel, text in files.items():
                with open(os.path.join(root, rel), "w", encoding="utf-8") as handle:
                    handle.write(text)
            try:
                proc = subprocess.run([sys.executable, SCRIPT, root, "--json"], capture_output=True, text=True,
                                      encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"}, timeout=60)
            except subprocess.TimeoutExpired:
                self.fail("the scan of 3 files did not end within 60 seconds")
        self.assertEqual(proc.returncode, 1, proc.stdout[-400:] + proc.stderr[-400:])
        got = sorted((f["id"], f["severity"], f["file"], f["line"]) for f in json.loads(proc.stdout)["findings"])
        self.assertEqual(got, [("AIR-01", "FAIL", "llm.py", 5), ("AIR-05", "FAIL", "llm.py", 5), ("AIR-05", "WARN", "llm.py", 5)])


class HelperCallSitesAreFoundAsBeforeGuard(unittest.TestCase):
    """The faster search must find the same call sites: a helper called inside an opt-in if passes, the
    same helper called outside one fails, and a name that only ends with the helper's name is not a call."""

    HELPER = ("async function hosted(q) {\n  return fetch('https://api.openai.com/v1/chat/completions', { method: 'POST', body: q });\n}\n"
              "const local = (q) => fetch('http://localhost:11434/api/generate', { method: 'POST', body: q });\n")

    def run_js(self, tail):
        return check({"src/llm.js": self.HELPER + tail}, args=("--json", "--allow-host", "api.openai.com"))

    def test_called_only_inside_the_opt_in(self):
        code, findings, text = self.run_js("export async function answer(q) {\n  if (process.env.USE_HOSTED === '1') {\n    return hosted (q);\n  }\n  return local(q);\n}\n")
        self.assertEqual((code, found(findings)), (0, []), text)

    def test_called_outside_the_opt_in(self):
        code, findings, text = self.run_js("export async function answer(q) {\n  if (process.env.USE_HOSTED === '1') {\n    return hosted(q);\n  }\n  return hosted(q);\n}\n")
        self.assertEqual(code, 1, text)
        self.assertIn("AIR-05 FAIL", found(findings), text)

    def test_a_longer_name_is_not_a_call_of_the_helper(self):
        code, findings, text = self.run_js("const unhosted = (q) => local(q);\nexport async function answer(q) {\n"
                                           "  if (process.env.USE_HOSTED === '1') {\n    return hosted(q);\n  }\n  return unhosted(q);\n}\n")
        self.assertEqual((code, found(findings)), (0, []), text)


class EveryFindingIdIsExplainedInTheSkill(unittest.TestCase):
    """A reader who sees AIR-02 or AIR-04 in a report had no line in the skill's files saying what it is."""

    def test_reference_names_each_id_with_its_severity(self):
        with open(REFERENCE, encoding="utf-8") as handle:
            reference = handle.read()
        with open(SCRIPT, encoding="utf-8") as handle:
            source = handle.read()
        for check_id, severity in (("AIR-01", "FAIL"), ("AIR-02", "WARN"), ("AIR-03", "PASS"), ("AIR-04", "FAIL"), ("AIR-05", "FAIL")):
            with self.subTest(check_id=check_id):
                self.assertIn('"%s": ("%s"' % (check_id, severity), source, "the script changed; update this test and the reference")
                self.assertRegex(reference, r"%s \(%s\)" % (check_id, severity))

    def test_reference_says_which_stand_ins_and_names_count(self):
        with open(REFERENCE, encoding="utf-8") as handle:
            reference = handle.read()
        for words in ("sk-no-key-required", "lm-studio", "os.environ[", "byte order mark", "`BASE + \"/chat\"`", "{host}", "imported from config.py", "package-lock.json"):
            with self.subTest(words=words):
                self.assertIn(words, reference)


if __name__ == "__main__":
    unittest.main()
