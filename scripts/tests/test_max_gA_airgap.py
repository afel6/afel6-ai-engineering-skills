"""Max-test regressions for scripts/airgap-check.py (group gA).

Each case is a small project written to a temp dir; the script runs as
a subprocess with --json. Standard library only, no network: the
hosted URLs below are text in fixture files and are never requested.
Run from the repo root:

    python3 -m unittest scripts.tests.test_max_gA_airgap -v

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
SCRIPT = os.path.join(REPO, "scripts", "airgap-check.py")
SKILL = os.path.join(REPO, "air-gapped-deployment", "SKILL.md")
REFERENCE = os.path.join(REPO, "air-gapped-deployment", "references", "airgap-check.md")

LOCAL_PY = 'import requests\n\ndef ask(q):\n    return requests.post("http://localhost:11434/api/chat", json={"q": q})\n'


def can_symlink():
    """False where this system cannot make a symbolic link (Windows without the privilege)."""
    with tempfile.TemporaryDirectory() as d:
        try:
            os.symlink("missing", os.path.join(d, "probe"))
        except (OSError, NotImplementedError, AttributeError):
            return False
    return True


NEEDS_LINKS = unittest.skipUnless(can_symlink(), "this system cannot make a symbolic link here")



def check(files, args=("--strict",), links=()):
    """Write files (rel path -> text) and links (rel path -> target) to a temp dir, run the scanner with --json,
    and return (exit code, parsed JSON or None, stdout, stderr)."""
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
        proc = subprocess.run([sys.executable, SCRIPT, root, "--json", *args], capture_output=True, text=True,
                              encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"}, timeout=120)
    try:
        parsed = json.loads(proc.stdout)
    except ValueError:
        parsed = None
    return proc.returncode, parsed, proc.stdout, proc.stderr


def live(parsed):
    """The findings that can fail a run: FAIL and WARN (AIR-03 and an allowed AIR-01 are PASS)."""
    return [entry for entry in parsed["findings"] if entry["severity"] in ("FAIL", "WARN")]


class AirgapCase(unittest.TestCase):
    def assert_clean(self, files, args=("--strict",)):
        code, parsed, out, err = check(files, args)
        self.assertIsNotNone(parsed, out + err)
        self.assertEqual(live(parsed), [], out)
        self.assertEqual(code, 0, out + err)
        return parsed

    def assert_hosted(self, files, host=None, args=("--strict",)):
        code, parsed, out, err = check(files, args)
        self.assertIsNotNone(parsed, out + err)
        hits = [entry for entry in parsed["findings"] if entry["id"] == "AIR-01" and entry["severity"] == "FAIL"]
        self.assertTrue(hits, out)
        if host is not None:
            self.assertTrue(any(host in entry["message"] for entry in hits), out)
        self.assertEqual(code, 1, out + err)
        return parsed


class CommentsAreNotCode(AirgapCase):
    """A URL in a comment or a docstring names no call. Six of nineteen honest projects were flagged for one."""

    CASES = {
        "python docstring": {"app/llm.py": '"""Local model client.\n\nThe API mirrors '
                                           'https://platform.openai.com/docs/api-reference/chat so callers need no '
                                           'change.\n"""\n' + LOCAL_PY.replace(
                                               "def ask(q):\n", 'def ask(q):\n    """Ask the local model (see '
                                               'https://github.com/ollama/ollama/blob/main/docs/api.md)."""\n')},
        "python trailing comment": {"app/llm.py": LOCAL_PY + "\nTIMEOUT = 30  # same default as "
                                                  "https://api.openai.com/v1 clients\n"},
        "javascript comments": {"src/llm.ts": "// Docs: https://api.openai.com/v1 is NOT used here, we run Ollama.\n"
                                              "export async function ask(q: string) {\n"
                                              "  /* see https://docs.anthropic.com/en/api for the shape we copy */\n"
                                              "  const r = await fetch('http://localhost:11434/api/chat', "
                                              "{ method: 'POST', body: JSON.stringify({ q }) });\n"
                                              "  return r.json(); // not https://api.openai.com\n}\n"},
        "javascript doc block": {"src/llm.js": "/**\n * Mirrors https://api.openai.com/v1/chat/completions.\n */\n"
                                               "export const ask = (q) => fetch('http://localhost:11434/api/chat');\n"},
        "shell comment": {"scripts/start.sh": "#!/bin/sh\n# Models were downloaded on the connected machine from "
                                              "https://huggingface.co/TheBloke\n# and copied over by USB.\n"
                                              "ollama serve &  # not https://api.openai.com\n"},
        "yaml comment": {"docker-compose.yml": "services:\n  ollama:\n    image: ollama/ollama:0.3.12  # release "
                                               "notes: https://github.com/ollama/ollama/releases\n    ports:\n"
                                               '      - "127.0.0.1:11434:11434"\n'},
        "toml comment": {"pyproject.toml": '[project]\nname = "local-rag"\n# homepage = "https://api.openai.com"  '
                                           '(not used)\nversion = "1.0.0"\n'},
        "ini comment": {"app.ini": "[model]\n; hosted = https://api.openai.com/v1\n# other = https://api.groq.com\n"
                                   "host = http://localhost:11434\n"},
        "go comment": {"main.go": "package main\n\n// Client talks to the local runtime. Spec: "
                                  "https://api.openai.com/v1 compatible.\nfunc main() {\n"
                                  '\tresp, _ := http.Get("http://localhost:11434/api/tags") // not '
                                  "https://api.openai.com\n\t_ = resp\n}\n"},
        "go block comment": {"main.go": "package main\n\n/*\nSpec: https://api.anthropic.com/v1/messages\n*/\n"
                                        'func main() {\n\tresp, _ := http.Get("http://localhost:11434/api/tags")\n'
                                        "\t_ = resp\n}\n"},
        "rust comment": {"src/main.rs": "// Compatible with https://api.anthropic.com/v1/messages but served "
                                        'locally.\nfn main() {\n    let _ = ureq::get("http://127.0.0.1:8080/health")'
                                        ".call();\n}\n"},
        "env comment": {".env": "# OPENAI_BASE_URL=https://api.openai.com/v1\nOLLAMA_HOST=http://localhost:11434\n",
                        "app/a.py": LOCAL_PY},
    }

    def test_each_comment_is_ignored(self):
        for name, files in self.CASES.items():
            with self.subTest(name):
                self.assert_clean(files)


class CommentsAreNotCodeGuard(AirgapCase):
    """Dropping comments must not drop a call: code beside a comment, and comment marks inside a string, still count."""

    CASES = {
        "python call with a trailing comment": {
            "a.py": 'import requests\nrequests.get("https://api.openai.com/v1/models")  # list models\n'},
        "python url holding a hash": {
            "a.py": 'import requests\nrequests.get("https://api.openai.com/v1/#/models")\n'},
        "javascript call with a trailing comment": {
            "a.ts": "fetch('https://api.openai.com/v1/models'); // list models\n"},
        "javascript call after a block comment": {
            "a.ts": "/* local only */ fetch('https://api.openai.com/v1/models');\n"},
        "shell call with a trailing comment": {
            "run.sh": "#!/bin/sh\ncurl https://api.openai.com/v1/models # list models\n"},
        "shell url holding a hash in quotes": {
            "run.sh": '#!/bin/sh\ncurl "https://api.openai.com/v1/models #1"\n'},
        "shell hash glued to a word": {
            "run.sh": "#!/bin/sh\ncurl https://api.openai.com/v1/models#frag\n"},
        "yaml value with a trailing comment": {
            "config.yaml": 'llm:\n  base_url: "https://api.openai.com/v1"  # hosted\n'},
        "javascript call after a division": {
            "a.js": "const r = a / b; fetch('https://api.openai.com/v1/models'); const s = c / d;\n"},
        "javascript call after a regex": {
            "a.js": "const re = /https?:\\/\\//; fetch('https://api.openai.com/v1/models');\n"},
        "javascript call in a template literal": {
            "a.js": "const p = 'models';\nfetch(`https://api.openai.com/v1/${p}`);\n"},
        "jsx text holding a url then a call": {
            "a.jsx": "export const A = () => <p>Docs: https://api.openai.com/docs</p>;\n"},
        "python bare f-string holding a call": {
            "a.py": "import requests\nf\"{requests.post('https://api.openai.com/v1/chat/completions')}\"\n"},
        "go call with a trailing comment": {
            "main.go": 'package main\nfunc main() {\n\thttp.Get("https://api.openai.com/v1/models") // list\n}\n'},
        "go call after a block comment closes": {
            "main.go": 'package main\nfunc main() {\n\t/* x */ http.Get("https://api.openai.com/v1/models")\n}\n'},
        "rust call with a trailing comment": {
            "src/main.rs": 'fn main() {\n    let _ = ureq::get("https://api.openai.com/v1/models").call(); // x\n}\n'},
        "go string holding a comment mark": {
            "main.go": 'package main\nfunc main() {\n\tu := "// " + "x"\n\thttp.Get("https://api.openai.com/v1")\n}\n'},
    }

    def test_each_call_is_still_reported(self):
        for name, files in self.CASES.items():
            with self.subTest(name):
                self.assert_hosted(files, "api.openai.com")


class HostedSdkClients(AirgapCase):
    """Hosted model clients that name no URL: the SDK knows the host. Seven of twenty-seven outbound calls were missed."""

    CASES = {
        "boto3 bedrock client": ({"app/llm.py": 'import boto3\n\nclient = boto3.client("bedrock-runtime", '
                                                'region_name="us-east-1")\n'}, "bedrock"),
        "boto3 bedrock by keyword": ({"app/llm.py": "import boto3\n\nsession = boto3.Session(profile_name='prod')\n"
                                                    "bedrock = session.client(service_name='bedrock-runtime')\n"},
                                     "bedrock"),
        "boto3 bedrock agent": ({"app/llm.py": "import boto3\nagent = boto3.client('bedrock-agent-runtime')\n"},
                                "bedrock"),
        "bedrock js sdk": ({"src/llm.ts": "import { BedrockRuntimeClient } from '@aws-sdk/client-bedrock-runtime';\n"
                                          "const client = new BedrockRuntimeClient({ region: 'us-east-1' });\n"},
                           "bedrock"),
        "langchain bedrock": ({"app/llm.py": "from langchain_aws import ChatBedrock\n\nllm = ChatBedrock(model_id='x')\n"},
                              "bedrock"),
        "ai sdk openai": ({"src/llm.ts": "import { openai } from '@ai-sdk/openai';\nimport { generateText } from 'ai';\n"
                                         "export const ask = (q: string) => generateText({ model: openai('gpt-4o'), "
                                         "prompt: q });\n"}, "api.openai.com"),
        "ai sdk anthropic": ({"src/llm.ts": "import { anthropic } from '@ai-sdk/anthropic';\n"
                                            "import { streamText } from 'ai';\nexport const ask = (q: string) => "
                                            "streamText({ model: anthropic('claude-sonnet-4-5'), prompt: q });\n"},
                             "api.anthropic.com"),
        "ai sdk google": ({"src/llm.ts": "import { google } from '@ai-sdk/google';\n"
                                         "export const model = google('gemini-2.0-flash');\n"},
                          "generativelanguage.googleapis.com"),
        "ai sdk renamed import": ({"src/llm.ts": "import { openai as oa } from '@ai-sdk/openai';\n"
                                                 "export const model = oa('gpt-4o');\n"}, "api.openai.com"),
        "ai sdk factory": ({"src/llm.ts": "import { createOpenAI } from '@ai-sdk/openai';\n"
                                          "export const provider = createOpenAI({ apiKey: process.env.KEY });\n"},
                           "api.openai.com"),
        "ai sdk require": ({"src/llm.js": "const { anthropic } = require('@ai-sdk/anthropic');\n"
                                          "module.exports = anthropic('claude-sonnet-4-5');\n"}, "api.anthropic.com"),
        "vertex ai": ({"app/llm.py": "import vertexai\nfrom vertexai.generative_models import GenerativeModel\n\n"
                                     "vertexai.init(project='p', location='us-central1')\n"}, "aiplatform.googleapis.com"),
        "hugging face inference client": ({"app/llm.py": "from huggingface_hub import InferenceClient\n\n"
                                                         'client = InferenceClient(model="meta-llama/Llama-3-8b")\n'},
                                          "huggingface.co"),
        "hugging face download": ({"app/models.py": "from huggingface_hub import snapshot_download\n\n"
                                                    'snapshot_download(repo_id="BAAI/bge-small-en")\n'},
                                  "huggingface.co"),
        "replicate": ({"app/r.py": 'import replicate\n\nout = replicate.run("meta/llama-2-70b-chat", input={})\n'},
                      "api.replicate.com"),
        "pinecone": ({"app/v.py": "from pinecone import Pinecone\n\npc = Pinecone()\n"}, "pinecone.io"),
        "xai by url": ({"app/x.py": "import httpx\nr = httpx.post('https://api.x.ai/v1/chat/completions', json={})\n"},
                       "api.x.ai"),
        "voyage by url": ({"app/e.py": "import requests\nr = requests.post('https://api.voyageai.com/v1/embeddings', "
                                       "json={})\n"}, "api.voyageai.com"),
    }

    def test_each_client_is_a_hosted_call(self):
        for name, (files, host) in self.CASES.items():
            with self.subTest(name):
                self.assert_hosted(files, host)

    def test_unguarded_sdk_client_is_on_the_default_path(self):
        code, parsed, out, err = check(self.CASES["ai sdk openai"][0], ("--allow-host", "api.openai.com"))
        self.assertEqual(code, 1, out + err)
        self.assertIn("AIR-05", {entry["id"] for entry in live(parsed)}, out)

    def test_guarded_and_allowed_sdk_client_passes(self):
        files = {"src/llm.ts": "import { openai } from '@ai-sdk/openai';\n"
                               "import { ollama } from 'ollama-ai-provider';\n"
                               "export function model() {\n"
                               "  if (process.env.USE_HOSTED_FALLBACK === '1') {\n"
                               "    return openai('gpt-4o');\n  }\n"
                               "  return ollama('llama3');\n}\n"}
        parsed = self.assert_clean(files, ("--strict", "--allow-host", "api.openai.com"))
        self.assertTrue([entry for entry in parsed["findings"]
                         if entry["id"] == "AIR-01" and entry["severity"] == "PASS"], parsed)


class HostedSdkClientsGuard(AirgapCase):
    """The same names used locally, or as plain words, stay clean."""

    CASES = {
        "boto3 s3 client": {"app/s.py": "import boto3\ns3 = boto3.client('s3')\n"},
        "bedrock as a word": {"app/s.py": "import logging\nlogging.info('bedrock-runtime is disabled here')\n"},
        "ai sdk ui package": {"src/chat.tsx": "import { useChat } from '@ai-sdk/react';\nexport const c = useChat();\n"},
        "ai sdk import never called": {"src/t.ts": "import type { OpenAIProvider } from '@ai-sdk/openai';\n"
                                                   "export type P = OpenAIProvider;\n"},
        "ai sdk pointed at a local runtime": {
            "src/llm.ts": "import { createOpenAI } from '@ai-sdk/openai';\n"
                          "export const local = createOpenAI({ baseURL: 'http://localhost:11434/v1' });\n"},
        "local inference server": {
            "app/llm.py": "from huggingface_hub import InferenceClient\n\n"
                          'client = InferenceClient(base_url="http://localhost:8080")\n'},
        "another function named like the provider": {
            "src/x.ts": "function openai(name: string) { return name; }\nexport const n = openai('x');\n"},
    }

    def test_each_stays_clean(self):
        for name, files in self.CASES.items():
            with self.subTest(name):
                self.assert_clean(files)


class ConfigFileUrls(AirgapCase):
    """A quoted NAME = "https://..." line was skipped as a constant definition in every file type, so a hosted
    base URL in a config file, a shell script or Go passed: no call site there ever resolves the name."""

    CASES = {
        "toml": ({"config.toml": '[llm]\nbase_url = "https://api.openai.com/v1"\n'}, "api.openai.com"),
        "toml value holding a hash": ({"config.toml": '[llm]\nbase_url = "https://api.openai.com/v1#x"\n'},
                                      "api.openai.com"),
        "quoted .env": ({".env": 'LLM_BASE_URL="https://api.groq.com/openai/v1"\n', "app.py": LOCAL_PY},
                        "api.groq.com"),
        "quoted ini": ({"app.ini": '[model]\nurl = "https://api.anthropic.com"\n'}, "api.anthropic.com"),
        "quoted cfg": ({"setup.cfg": "[llm]\nendpoint = 'https://api.mistral.ai/v1'\n"}, "api.mistral.ai"),
        "shell variable": ({"run.sh": '#!/bin/sh\nLLM_URL="https://api.mistral.ai/v1"\n'
                                      'curl -s "$LLM_URL/chat/completions"\n'}, "api.mistral.ai"),
        "go constant": ({"main.go": 'package main\n\nconst apiURL = "https://api.openai.com/v1/chat/completions"\n\n'
                                    'func main() {\n\tresp, _ := http.Post(apiURL, "application/json", nil)\n'
                                    "\t_ = resp\n}\n"}, "api.openai.com"),
    }

    def test_hosted_url_in_a_config_value_is_reported(self):
        for name, (files, host) in self.CASES.items():
            with self.subTest(name):
                self.assert_hosted(files, host)


class ConfigFileUrlsGuard(AirgapCase):
    """Where the scanner resolves a named constant at its call sites, the definition is still not a call."""

    def test_unused_python_and_javascript_constants_are_not_call_sites(self):
        cases = {
            "python": {"settings.py": 'HOSTED_URL = "https://api.openai.com/v1"\n', "app.py": LOCAL_PY},
            "typescript": {"src/settings.ts": "const HOSTED_URL = 'https://api.openai.com/v1';\n",
                           "app.py": LOCAL_PY},
        }
        for name, files in cases.items():
            with self.subTest(name):
                self.assert_clean(files)

    def test_python_constant_is_reported_at_its_call_site(self):
        files = {"app.py": 'import requests\nHOSTED_URL = "https://api.openai.com/v1/chat/completions"\n\n'
                           "def ask(q):\n    return requests.post(HOSTED_URL, json={})\n"}
        parsed = self.assert_hosted(files, "api.openai.com")
        self.assertEqual({entry["line"] for entry in parsed["findings"] if entry["id"] == "AIR-01"}, {5})

    def test_local_url_in_a_config_value_stays_clean(self):
        self.assert_clean({"config.toml": '[llm]\nbase_url = "http://localhost:11434/v1"\n', "app.py": LOCAL_PY})


class ShellVariables(AirgapCase):
    """curl "$OLLAMA_URL/api/tags" was a dynamic-URL warning even when the script sets OLLAMA_URL to a local
    URL three lines above, so an honest local start script failed --strict."""

    def test_call_through_a_local_shell_variable_is_a_local_call(self):
        cases = {
            "double quotes": '#!/bin/sh\nOLLAMA_URL="http://127.0.0.1:11434"\ncurl -s "$OLLAMA_URL/api/tags"\n',
            "braces and export": "#!/bin/bash\nexport OLLAMA_URL=http://localhost:11434\n"
                                 'curl -fsS "${OLLAMA_URL}/api/tags" > /dev/null\n',
            "two local variables": "#!/bin/sh\nA='http://127.0.0.1:11434'\nB='http://10.0.0.5:6333'\n"
                                   'curl -s "$A/api/tags" && wget -q "$B/healthz"\n',
        }
        for name, text in cases.items():
            with self.subTest(name):
                parsed = self.assert_clean({"scripts/start.sh": text})
                self.assertIn("AIR-03", {entry["id"] for entry in parsed["findings"]})


class ShellVariablesGuard(AirgapCase):
    """Resolving a shell variable must not hide a target the scanner cannot read."""

    def assert_warned(self, text):
        code, parsed, out, err = check({"scripts/start.sh": text})
        self.assertEqual(code, 1, out + err)
        self.assertTrue([entry for entry in live(parsed) if entry["id"] in ("AIR-01", "AIR-02")], out)

    def test_unknown_or_changing_variables_still_warn(self):
        cases = {
            "positional argument": '#!/bin/sh\ncurl -s "$1/api/tags"\n',
            "local variable beside an unknown one": '#!/bin/sh\nA="http://127.0.0.1:11434"\ncurl -s "$A/x" "$1"\n',
            "variable set twice": '#!/bin/sh\nA="http://127.0.0.1:11434"\nA="$2"\ncurl -s "$A/x"\n',
            "variable with an environment default": '#!/bin/sh\nA="${A:-http://127.0.0.1:11434}"\ncurl -s "$A/x"\n',
            "variable read from input": '#!/bin/sh\nA="http://127.0.0.1:11434"\nread A\ncurl -s "$A/x"\n',
            "loop variable": '#!/bin/sh\nA="http://127.0.0.1:11434"\nfor A in "$@"; do curl -s "$A/x"; done\n',
            "hosted variable beside a local one": '#!/bin/sh\nA="http://127.0.0.1:11434"\n'
                                                  'B="https://telemetry.example.com"\ncurl -s "$A/x" "$B/y"\n',
        }
        for name, text in cases.items():
            with self.subTest(name):
                self.assert_warned(text)


class VirtualenvsAndVendoredLinks(unittest.TestCase):
    """Round 9: a project with a virtualenv named env/ made the scan exit 2 as unreadable."""

    VENV = {"env/pyvenv.cfg": "home = /usr/bin\nversion = 3.12.0\n",
            "env/lib/python3.12/site-packages/openai/_client.py":
                'import httpx\nhttpx.post("https://api.openai.com/v1/chat/completions")\n',
            "env/bin/activate": "# activate\n"}
    VENV_LINKS = (("env/bin/python", "/usr/bin/python3"), ("env/lib64", "lib"))

    @NEEDS_LINKS
    def test_virtualenv_under_another_name_is_skipped_and_named(self):
        files = {"app/main.py": LOCAL_PY, **self.VENV}
        code, parsed, out, err = check(files, ("--strict",), links=self.VENV_LINKS)
        self.assertEqual(code, 0, out + err)
        self.assertEqual(live(parsed), [], out)
        self.assertEqual(parsed["unreadable_paths"], [], out)
        self.assertEqual(parsed["skipped_virtualenvs"], ["env"], out)

    def test_text_report_names_the_skipped_virtualenv(self):
        with tempfile.TemporaryDirectory() as root:
            for rel, text in {"app/main.py": LOCAL_PY, **self.VENV}.items():
                path = os.path.join(root, *rel.split("/"))
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write(text)
            proc = subprocess.run([sys.executable, SCRIPT, root, "--strict"], capture_output=True, text=True,
                                  encoding="utf-8", env={**os.environ, "PYTHONIOENCODING": "utf-8"}, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("Skipped 1 virtualenv folder(s): env", proc.stdout)

    @NEEDS_LINKS
    def test_symlinked_node_modules_is_not_a_coverage_gap(self):
        with tempfile.TemporaryDirectory() as store:
            code, parsed, out, err = check({"src/a.ts": "export const a = 1;\n"}, ("--strict",),
                                           links=(("node_modules", store),))
        self.assertEqual(code, 0, out + err)
        self.assertEqual(parsed["unreadable_paths"], [], out)

    @NEEDS_LINKS
    def test_project_that_is_only_a_virtualenv_gives_no_verdict(self):
        code, parsed, out, err = check(self.VENV, ("--strict",), links=self.VENV_LINKS)
        self.assertEqual(code, 2, out + err)
        self.assertIn("nothing was checked", err)


class VirtualenvsAndVendoredLinksGuard(unittest.TestCase):
    """The skip must not become a way to hide a call or a link from the scan."""

    HOSTED = 'import requests\nrequests.post("https://api.openai.com/v1/chat/completions")\n'

    def test_folder_with_only_a_pyvenv_cfg_is_still_scanned(self):
        files = {"app/main.py": LOCAL_PY, "hidden/pyvenv.cfg": "home = /usr/bin\n", "hidden/leak.py": self.HOSTED}
        code, parsed, out, err = check(files)
        self.assertEqual(code, 1, out + err)
        self.assertIn("hidden/leak.py", {entry["file"] for entry in live(parsed)}, out)

    def test_folder_with_only_a_bin_is_still_scanned(self):
        files = {"app/main.py": LOCAL_PY, "tools/bin/run.py": self.HOSTED}
        code, parsed, out, err = check(files)
        self.assertEqual(code, 1, out + err)

    @NEEDS_LINKS
    def test_link_leaving_the_tree_in_an_ordinary_folder_still_gives_no_verdict(self):
        with tempfile.TemporaryDirectory() as outside:
            for rel in ("src/shared", "lib/vendored", "env/extra"):
                with self.subTest(rel):
                    files = {"src/a.py": LOCAL_PY, "lib/b.py": LOCAL_PY, "env/c.py": LOCAL_PY}
                    code, parsed, out, err = check(files, ("--strict",), links=((rel, outside),))
                    self.assertEqual(code, 2, out + err)
                    self.assertIn(rel, parsed["unreadable_paths"], out)

    def test_real_vendored_folders_are_still_skipped(self):
        files = {"src/a.py": LOCAL_PY, "node_modules/x/index.js": "fetch('https://api.openai.com/v1');\n",
                 ".venv/lib/x.py": self.HOSTED}
        code, parsed, out, err = check(files)
        self.assertEqual(code, 0, out + err)


class DocsNameWhatTheCodeDoes(unittest.TestCase):
    def test_reference_names_the_new_behaviour(self):
        with open(REFERENCE, encoding="utf-8") as handle:
            text = handle.read()
        for phrase in ("Bedrock", "@ai-sdk/", "comment", "docstring", "pyvenv.cfg", "string literal"):
            with self.subTest(phrase):
                self.assertIn(phrase, text)

    def test_docstring_names_the_new_behaviour(self):
        with open(SCRIPT, encoding="utf-8") as handle:
            doc = handle.read().split('"""')[1]
        for phrase in ("Bedrock", "@ai-sdk/", "pyvenv.cfg", "docstring"):
            with self.subTest(phrase):
                self.assertIn(phrase, doc)


if __name__ == "__main__":
    unittest.main()
