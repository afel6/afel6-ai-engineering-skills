#!/usr/bin/env python3
"""Check what leaves the machine: a network-egress verifier.

This is the executable half of the air-gapped-deployment skill. The skill
says to run the model with a local runtime such as Ollama and no hosted
model in the default path, to confirm the hosted fallback is off by default
and only ever an explicit opt-in, and to search the code for any outbound
request. This script does that search: it lists every outbound call site
it can find by reading the code, and reports which host each one reaches.

Usage:
    python3 airgap-check.py /path/to/your/app
    python3 airgap-check.py /path/to/your/app --allow-host api.openai.com
    python3 airgap-check.py /path/to/your/app --allow-host api.openai.com --allow-host api.anthropic.com
    python3 airgap-check.py /path/to/your/app --json
    python3 airgap-check.py /path/to/your/app --strict   # warnings also fail
    python3 airgap-check.py /path/to/your/app --no-evidence   # findings without excerpts

Exit code 0 means no failing check; 1 means at least one check failed.
With --strict, any warning also fails the run. Exit code 2 means the
input could not be used, with or without --strict, and the run prints
one line on stderr saying so: the path is not a directory; or it holds
no readable code or config file, so nothing was checked; or the scan
could not read part of it — a source file, a built artifact in an
output directory, or a path the walk could not traverse. A scan with
incomplete coverage cannot vouch for what it never saw, so it gives no
verdict: the report over the files that were read is still printed,
but the exit code is 2 even when that report has failures. A file that
is not UTF-8 text (UTF-16, random bytes) counts as a path the scan
could not read. Standard library only.

Checks:
    AIR-01  FAIL  outbound call to a known hosted-model/API host,
                  unless that host was passed with --allow-host
    AIR-02  WARN  outbound call to any other external host
                  (it may be a legitimate local service — you decide).
                  A call through a module-level string constant is
                  resolved to the constant's URL, so a named constant
                  is checked at its call sites, not at its definition.
                  A call split over lines is read as one statement,
                  and a urlopen(req) call resolves through a Request
                  variable built from such a constant. Call patterns
                  match code, not words inside a string or a comment,
                  so a blocklist holding "curl " is not an outbound call.
    AIR-03  PASS  outbound call to a local host (localhost, private IP,
                  or a bare service name) — listed, not a problem
    AIR-04  FAIL  hardcoded key in code that could leave the machine
                  with the app's outbound calls: a key-named name with
                  a quoted value, the same name as a quoted string
                  ("api_key": "...", 'x-api-key': '...'; the value must
                  then be 16+ characters with a letter and a digit), or
                  a key written into the environment in code
                  (os.environ["X_API_KEY"] = "..."). The stand-in a
                  local server accepts (not-needed, lm-studio,
                  sk-no-key-required and the like, as the whole value)
                  is not a key.
    AIR-05  FAIL  hosted call on the default path: no explicit opt-in
                  flag wraps the call. For Python files the check
                  parses the file (ast module) and requires the call
                  to sit inside an if whose condition names an opt-in
                  flag — a flag mentioned anywhere else in the file
                  does not guard the call. The check runs whether or
                  not a local runtime is configured: a hosted call
                  with no local runtime behind it is still on the
                  default path unless an opt-in wraps it, so it fails
                  instead of warning only — the absence of a local
                  runtime makes an unguarded hosted call worse, not a
                  pass. --allow-host waives AIR-01 for that host; it
                  is not the opt-in this check needs, so an allowed
                  but unguarded call still fails here. Python files
                  are read as logical lines and JavaScript and TypeScript files as
                  joined statements (see js_statements.py), so a call
                  split over lines is one statement with its URL in
                  either language, and a multiline fetch is no longer
                  reported as a call with a dynamic URL. A hosted call inside a
                  helper function passes only when every call site of
                  that helper sits inside such an if, in the same file
                  or another file in the scanned tree. A named constant
                  holding a hosted URL is not a call site: the call
                  sites that use the constant are checked instead, with
                  the constant's URL resolved at each site. A
                  definition that no call in its file resolved is
                  reported on its own line (AIR-01 or AIR-02) when the
                  tree uses it through a name the scanner cannot
                  follow: a local variable, an attribute, or a
                  module-level constant another file names together
                  with its module. One nothing names again is not
                  reported. Other files,
                  and Python files that cannot be parsed, keep the old
                  check: an opt-in word anywhere in the file. WARN,
                  in addition to any AIR-05 failure above, when hosted
                  calls exist but no local runtime is configured at
                  all — a hosted-only app has no local path to fall
                  back to. Limits: a guard by early return
                  is not recognised; helpers are matched by name, not
                  by import, so two helpers sharing a name count as
                  one; dynamic dispatch, decorators, and re-exports
                  across packages are not tracked; only module-level
                  string constants are resolved — a URL built inside a
                  function, by concatenation, or by formatting is
                  reported as a dynamic URL (BASE + "/chat" resolves
                  when BASE is such a constant; a host that is a
                  placeholder, as in f"https://{host}/v1", is dynamic
                  and never a local service name). A urlopen() call resolves
                  only through a variable built by a direct
                  urllib.request.Request(...) call with a literal or
                  module-level-constant URL; a variable holding a plain
                  URL string, or a Request built another way, still
                  reports a dynamic URL. A Python file the scanner
                  cannot tokenize falls back to line-by-line reading,
                  where a call split over lines, and a word inside a
                  string, are read as before.

What is read, and what is left out:
    Comments are not code: a URL in a # comment (Python, shell, YAML,
    TOML, INI, .env), a ; line (INI), a // or /* */ comment
    (JavaScript, TypeScript, Go, Rust) or a Python docstring names no
    call and is not reported. A # is a comment only at the start of a
    line or after a space, outside quotes; a // right after a colon is
    part of a URL. A URL in an ordinary string literal (help text, a
    log message) is still reported: put one ignore comment per
    finding id on that line (see below).
    Hosted clients that name no URL are reported with their SDK's
    default host: OpenAI, Anthropic, Mistral, Groq, Cohere, Google
    Generative AI, AWS Bedrock (boto3.client("bedrock-runtime"),
    BedrockRuntimeClient, ChatBedrock), Vertex AI, the Hugging Face
    InferenceClient and hub downloads, Replicate, Pinecone, and in
    JavaScript and TypeScript a provider imported from
    @ai-sdk/<provider> and then called. A client built with an explicit
    base URL or endpoint is judged by that URL instead.
    A named URL constant is checked at its call sites in Python and in
    JavaScript or TypeScript only. In any other file (a .toml, .ini,
    .cfg or dotenv value, a shell variable, a Go or Rust constant) the
    line holding the URL is reported, because no call site there
    resolves the name. In a .sh or .bash file a call such as
    curl "$OLLAMA_URL/api/tags" is read with the variable's URL when
    the file sets that variable once to a plain URL and every variable
    on the line is one of those; any other variable ($1, a name set
    twice, read or looped over) leaves the call a dynamic URL.
    Vendored folders (node_modules, .git, .venv, venv, __pycache__,
    .tox, .pytest_cache, coverage) are not entered, and a link under
    one of those names (except .git) is left out the same way. A
    virtualenv under any other name - a real pyvenv.cfg file beside a
    real bin or Scripts folder - is left out with its links and named
    in the report ("Skipped N virtualenv folder(s)", and
    skipped_virtualenvs in the JSON). A link that leaves the scanned
    folder anywhere else still gives exit code 2.

A finding is a signal to look, not a verdict. A call the script cannot
classify — a dynamic URL, a host built from variables — is reported as a
warning, not silently passed. To record a justified exception, put an
ignore comment on the flagged line, for example:
    # airgap-check: ignore AIR-01
    // airgap-check: ignore AIR-02

Every finding's evidence is redacted at creation (see redact_evidence):
a matched credential is flagged, never printed. But redaction is not a
promise that an excerpt is safe to share: an evidence line can still
contain unrelated private data from the same line (another value, a
name, an address). A finding is shareable using its rule, file, line,
and field name alone. Excerpts are for local debugging — never paste
them into a ticket or a CI comment. When you share output, run with
--no-evidence: findings still fire with id, severity, file, line,
message, and remediation, and no evidence is emitted at all.

A passing run means only that no outbound calls were found by these
patterns. It does NOT mean the system is air-gapped: a call built at
runtime, a dependency phoning home, or traffic the patterns miss will
not show up here. Prove air-gapped the way the skill says — run the
network-off test and read the egress logs.
Every finding's evidence is redacted at creation (see redact_evidence):
a matched credential is flagged, never printed — not in text output
and not in JSON.
"""

import argparse
import ast
import io
import ipaddress
import json
import os
import pathlib
import re
import sys
import tokenize
import unicodedata

# A run from an installed skill must leave the skill folder as it was
# installed. Python would write a __pycache__ folder beside the Python
# files this script loads, so bytecode writing is switched off first.
sys.dont_write_bytecode = True

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
try:
    from js_statements import (
        function_frames,
        guarded_lines,
        js_string_spans,
        normalize_js_statements,
        source_lines,
        strip_js_strings,
    )
except ModuleNotFoundError as exc:
    if exc.name != "js_statements":
        raise
    sys.stderr.write(
        "airgap-check: js_statements.py is missing; it must sit beside this script.\n"
    )
    sys.exit(2)


def _report_path(path, root):
    """Path relative to the scanned folder, with / on every OS."""
    return pathlib.PurePath(os.path.relpath(path, root)).as_posix()


CODE_EXTS = {".py", ".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs", ".go", ".rs", ".sh", ".bash"}
JS_TS_EXTS = {".js", ".jsx", ".ts", ".tsx", ".mjs", ".cjs"}
CONFIG_EXTS = {".json", ".yaml", ".yml", ".toml", ".ini", ".cfg"}
SKIP_DIRS = {
    "node_modules", ".git", ".venv", "venv", "__pycache__",
    ".tox", ".pytest_cache", "coverage", ".next",
    "dist", "build", "out", "target", "vendor",
}

# Hosts of hosted model and AI API providers. A call to one of these is a
# hosted call: the question, the snippets, or the key leaves the machine.
HOSTED_EXACT = {
    "api.openai.com",
    "api.anthropic.com",
    "generativelanguage.googleapis.com",
    "aiplatform.googleapis.com",
    "api.cohere.ai",
    "api.cohere.com",
    "api.groq.com",
    "api.mistral.ai",
    "api.deepseek.com",
    "api.perplexity.ai",
    "api.openrouter.ai",
    "openrouter.ai",
    "api.together.xyz",
    "api.fireworks.ai",
    "api.replicate.com",
    "api-inference.huggingface.co",
    "huggingface.co",
    "api.stability.ai",
    "api.assemblyai.com",
    "api.elevenlabs.io",
    "api.nvidia.com",
    "api.nvcf.nvidia.com",
    "api.runpod.ai",
    "api.x.ai",
    "api.voyageai.com",
    "api.pinecone.io",
    "api.cerebras.ai",
    "api.ai21.com",
}
# Any subdomain of these is also a hosted-model/API host.
HOSTED_SUFFIXES = (
    "openai.com",
    "anthropic.com",
    "cohere.ai",
    "groq.com",
    "mistral.ai",
    "deepseek.com",
    "perplexity.ai",
    "openrouter.ai",
    "together.xyz",
    "fireworks.ai",
    "replicate.com",
    "huggingface.co",
    "stability.ai",
    "elevenlabs.io",
    "nvidia.com",
    "openai.azure.com",
    "x.ai",
    "voyageai.com",
    "pinecone.io",
    "cerebras.ai",
    "ai21.com",
)

# Words that mark an explicit opt-in to a hosted fallback, per the skill:
# the fallback needs an explicit action, not a missing setting.
OPT_IN_WORDS = (
    "USE_HOSTED", "HOSTED_FALLBACK", "ENABLE_HOSTED", "ALLOW_HOSTED",
    "FALLBACK_ENABLED", "USE_REMOTE", "ALLOW_REMOTE", "ENABLE_CLOUD",
    "USE_CLOUD", "HOSTED_MODEL", "ALLOW_HOSTED_FALLBACK",
)
# An underscore may be missing or a hyphen, so useHosted and use-hosted read like USE_HOSTED.
OPT_IN_RE = re.compile("|".join(w.replace("_", "[_-]?") for w in OPT_IN_WORDS), re.IGNORECASE)

# Patterns for outbound calls. A line matching one of these is a call site;
# the host then comes from the URL literal on the same line, if any.
CALL_PATTERNS = (
    re.compile(r"\brequests\s*\.\s*(get|post|put|delete|patch|head|request)\s*\("),
    re.compile(r"\bhttpx\s*\.\s*(get|post|put|delete|patch|head|request)\s*\("),
    re.compile(r"\burllib\.request\s*\.\s*(urlopen|Request)\s*\("),
    re.compile(r"\burlopen\s*\("),
    re.compile(r"\bHTTPS?Connection\s*\("),
    re.compile(r"\baiohttp\b"),
    re.compile(r"\bopenai\s*\.\s*(ChatCompletion|Completion|Embedding|Audio|images|chat)\b"),
    re.compile(r"\banthropic\s*\.\s*(messages|completions)\b"),
    re.compile(r"\blitellm\s*\.\s*a?(?:completion|embedding)\s*\("),
    re.compile(r"\binit_chat_model\s*\("),
    re.compile(r"\bfetch\s*\("),
    re.compile(r"\baxios\s*\.\s*(get|post|put|delete|patch|request)\s*\("),
    re.compile(r"\baxios\s*\("),
    re.compile(r"\bhttps?\s*\.\s*(get|request)\s*\("),
    re.compile(r"\bXMLHttpRequest\s*\("),
    re.compile(r"\bgot\s*\("),
    re.compile(r"\bhttp\s*\.\s*(Get|Post|PostForm|NewRequest)\s*\("),
    re.compile(r"\bclient\s*\.\s*Do\s*\("),
    re.compile(r"\breqwest\b"),
    re.compile(r"\bureq\s*::"),
    re.compile(r"\bcurl\s+"),
    re.compile(r"\bwget\s+"),
)

# SDK client constructors. A hosted SDK client reaches its provider's
# host unless the constructor is given another base URL, so the
# constructor is the call site: with no URL in the statement the call
# goes to the default host below. A constructor given a literal URL
# (base_url="http://localhost:11434/v1") is read by that URL like any
# other call; one given a base URL the scanner cannot read stays a
# dynamic-URL warning.
SDK_DEFAULT_HOSTS = (
    (re.compile(r"\b(?:Async)?AzureOpenAI\s*\(|\bAzureChatOpenAI\s*\(|\bAzureOpenAIEmbeddings\s*\("), "openai.azure.com"),
    (re.compile(r"\b(?:Async)?OpenAI\s*\(|\bChatOpenAI\s*\(|\bOpenAIEmbeddings\s*\("), "api.openai.com"),
    (re.compile(r"\b(?:Async)?Anthropic\s*\(|\bChatAnthropic\s*\("), "api.anthropic.com"),
    (re.compile(r"\bChatGoogleGenerativeAI\s*\(|\bgenai\s*\.\s*(?:GenerativeModel|Client)\s*\("), "generativelanguage.googleapis.com"),
    (re.compile(r"\b(?:Async)?Groq\s*\(|\bChatGroq\s*\("), "api.groq.com"),
    (re.compile(r"\bMistral(?:Client)?\s*\(|\bChatMistralAI\s*\("), "api.mistral.ai"),
    (re.compile(r"\bcohere\s*\.\s*(?:Async)?Client(?:V2)?\s*\(|\bChatCohere\s*\("), "api.cohere.com"),
    (re.compile(r"\bBedrock(?:Agent)?(?:Runtime)?Client\s*\(|\bChatBedrock(?:Converse)?\s*\(|\bBedrockChat\s*\("
                r"|\bBedrockEmbeddings\s*\(|\bBedrockLLM\s*\("), "bedrock-runtime.amazonaws.com"),
    (re.compile(r"\bGoogleGenerativeAI\s*\("), "generativelanguage.googleapis.com"),
    (re.compile(r"\bvertexai\s*\.\s*init\s*\(|\bChatVertexAI\s*\(|\bVertexAI(?:Embeddings)?\s*\("),
     "aiplatform.googleapis.com"),
    (re.compile(r"\b(?:Async)?InferenceClient\s*\(|\bHuggingFaceEndpoint\s*\("), "api-inference.huggingface.co"),
    (re.compile(r"\bsnapshot_download\s*\(|\bhf_hub_download\s*\("), "huggingface.co"),
    (re.compile(r"\breplicate\s*\.\s*(?:run|stream|async_run)\s*\("), "api.replicate.com"),
    (re.compile(r"\bPinecone(?:GRPC)?\s*\("), "api.pinecone.io"),
)
_SDK_BASE_URL_RE = re.compile(
    r"\b(?:base_url|baseURL|azure_endpoint|endpoint|endpoint_url|api_base|openai_api_base)\b")
# boto3 names its service in a string: boto3.client("bedrock-runtime"), session.client(service_name="bedrock").
# The call is matched in code (strings blanked) and the service name in the statement's text.
_BOTO_CLIENT_RE = re.compile(r"\b(?:client|resource)\s*\(")
_BOTO_BEDROCK_RE = re.compile(r"""\b(?:client|resource)\s*\(\s*(?:service_name\s*=\s*)?['"]bedrock[a-z-]*['"]""")
# The AI SDK (Vercel): a provider imported from @ai-sdk/<provider> and called is a hosted client of that provider.
AI_SDK_HOSTS = {
    "openai": "api.openai.com", "anthropic": "api.anthropic.com", "google": "generativelanguage.googleapis.com",
    "google-vertex": "aiplatform.googleapis.com", "mistral": "api.mistral.ai", "groq": "api.groq.com",
    "cohere": "api.cohere.com", "xai": "api.x.ai", "amazon-bedrock": "bedrock-runtime.amazonaws.com",
    "azure": "openai.azure.com", "deepseek": "api.deepseek.com", "togetherai": "api.together.xyz",
    "fireworks": "api.fireworks.ai", "perplexity": "api.perplexity.ai", "cerebras": "api.cerebras.ai",
}
_AI_SDK_IMPORT_RE = re.compile(
    r"""\bimport\s*(type\s*)?\{([^}]*)\}\s*from\s*['"]@ai-sdk/([a-z0-9-]+)['"]"""
    r"""|\b(?:const|let|var)\s*()\{([^}]*)\}\s*=\s*require\s*\(\s*['"]@ai-sdk/([a-z0-9-]+)['"]\s*\)""")


def _ai_sdk_names(text):
    """{local name: host} for the providers a JavaScript or TypeScript file imports from @ai-sdk/<provider>."""
    names = {}
    for m in _AI_SDK_IMPORT_RE.finditer(text):
        type_only, body, provider = (m.group(1), m.group(2), m.group(3)) if m.group(3) else (
            m.group(4), m.group(5), m.group(6))
        host = AI_SDK_HOSTS.get(provider)
        if host is None or type_only:
            continue
        for part in body.split(","):
            part = part.strip()
            if not part or part.startswith("type "):
                continue
            local = re.split(r"\s+as\s+|\s*:\s*", part)[-1].strip()
            if re.fullmatch(r"[A-Za-z_$][\w$]*", local):
                names[local] = host
    return names


def _named_sdk_host(code_text, unit_text, ai_sdk_names):
    """Host of a hosted client the constructor table cannot name: a boto3 Bedrock client, or an AI SDK provider."""
    if _BOTO_CLIENT_RE.search(code_text) and _BOTO_BEDROCK_RE.search(unit_text):
        return "bedrock-runtime.amazonaws.com"
    for name, host in ai_sdk_names.items():
        if re.search(r"(?<![\w$.])" + re.escape(name) + r"\s*\(", code_text):
            return host
    return None
# A method call on a client built elsewhere (client.chat.completions.create).
# Reported only in a file with no SDK constructor of its own, where the
# constructor finding cannot stand in for it.
SDK_METHOD_RE = re.compile(
    r"\b\w+\s*\.\s*(?:chat\s*\.\s*completions|responses|embeddings)\s*\.\s*(?:create|parse|stream)\s*\("
)


def _sdk_default_host(code_text):
    """Default host of an SDK constructor in the code, or None."""
    for pattern, host in SDK_DEFAULT_HOSTS:
        if pattern.search(code_text):
            return host
    return None


# A host may hold non-ASCII letters and the three full stops IDNA reads as "." (U+3002, U+FF0E,
# U+FF61), so api.openai\uff0ecom is read as api.openai.com (host_of folds them).
URL_RE = re.compile(r"https?://([\w.\[\]:\-\u3002\uff0e\uff61]+)", re.IGNORECASE)
WSS_RE = re.compile(r"wss?://([\w.\[\]:\-\u3002\uff0e\uff61]+)", re.IGNORECASE)
HTTP_CONN_RE = re.compile(r"HTTPS?Connection\s*\(\s*['\"]([^'\"]+)['\"]")
FIRST_STRING_RE = re.compile(r"""['"]([^'"]+)['"]""")
_HOSTNAME_RE = re.compile(r"[A-Za-z0-9._\[\]:-]+\Z")
_STRING_CLEANER_RE = re.compile(
    r"\.\s*(?:[rl]?strip|removesuffix|removeprefix|trim|trimEnd|trimStart|replace|replaceAll|trim_end_matches|TrimSuffix|TrimRight)"
    r"\s*\(\s*\Z")

# Files a package manager writes: one URL per package, nearly all on one registry host.
LOCK_FILE_NAMES = frozenset((
    "package-lock.json", "npm-shrinkwrap.json", "yarn.lock", "pnpm-lock.yaml", "bun.lock", "deno.lock",
    "poetry.lock", "pipfile.lock", "uv.lock", "pdm.lock", "cargo.lock", "composer.lock", "gemfile.lock",
    "go.sum", "flake.lock",
))

CHECKS = {
    "AIR-01": ("FAIL", "outbound call to a hosted-model/API host"),
    "AIR-02": ("WARN", "outbound call to another external host"),
    "AIR-03": ("PASS", "outbound call to a local host"),
    "AIR-04": ("FAIL", "hardcoded key in code"),
    "AIR-05": ("FAIL", "hosted fallback on the default path"),
}


def _test_references_opt_in(node):
    """True when an if condition names an opt-in flag.

    The flag can appear as a name (if USE_HOSTED_FALLBACK:), an
    attribute (if settings.hosted_fallback:), or a string passed to a
    lookup (if os.getenv("USE_HOSTED_FALLBACK"):). A condition that
    only holds the flag in a variable with another name does not
    count: the check reads the condition, not the data flow.
    """
    for child in ast.walk(node):
        if isinstance(child, ast.Name) and OPT_IN_RE.search(child.id):
            return True
        if isinstance(child, ast.Attribute) and OPT_IN_RE.search(child.attr):
            return True
        if isinstance(child, ast.Constant) and isinstance(child.value, str) and OPT_IN_RE.search(child.value):
            return True
    return False


_FALSY_CONSTS = (False, 0, "", "0", "false", "False", "no", "off", None)
_TRUTHY_CONSTS = (True, 1, "1", "true", "True", "yes", "on")


def _opt_in_polarity(node):
    """Which branch of an if is reached only with the opt-in flag on.

    Returns "body" when the condition can only be true with the flag on
    (if USE_HOSTED:, if USE_HOSTED and consent:), "else" when it can only
    be false with the flag on (if not USE_HOSTED:, if offline or not
    USE_HOSTED:, if FLAG == "0":, if FLAG in ("0", "false"):), "none"
    when the condition names the flag but neither branch is tied to it
    (if consent and not USE_HOSTED:), and None when it does not name
    the flag at all.
    """
    if not _test_references_opt_in(node):
        return None
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
        inner = _opt_in_polarity(node.operand)
        return {"body": "else", "else": "body"}.get(inner, inner)
    if isinstance(node, ast.BoolOp):
        parts = [_opt_in_polarity(v) for v in node.values]
        if isinstance(node.op, ast.And):
            return "body" if "body" in parts else "none"
        if "else" in parts:
            return "else"
        return "body" if all(p == "body" for p in parts) else "none"
    if isinstance(node, ast.Compare) and len(node.ops) == 1 and _test_references_opt_in(node.left):
        op, comp = node.ops[0], node.comparators[0]
        values = None
        if isinstance(comp, ast.Constant):
            values = [comp.value]
        elif isinstance(comp, (ast.Tuple, ast.List, ast.Set)) and all(
            isinstance(e, ast.Constant) for e in comp.elts
        ):
            values = [e.value for e in comp.elts]
        if values:
            falsy = all(any(v is c or (type(v) is type(c) and v == c) for c in _FALSY_CONSTS) for v in values)
            truthy = all(any(v is c or (type(v) is type(c) and v == c) for c in _TRUTHY_CONSTS) for v in values)
            if isinstance(op, (ast.Eq, ast.Is, ast.In)):
                return "else" if falsy else "body"
            if isinstance(op, (ast.NotEq, ast.IsNot, ast.NotIn)):
                return "body" if falsy else ("else" if truthy else "none")
    return "body"


def _terminates(stmts):
    """True when a block always leaves the enclosing function or loop."""
    return bool(stmts) and isinstance(stmts[-1], (ast.Return, ast.Raise, ast.Continue, ast.Break))


def guarded_lines_for_python(text):
    """Line numbers covered by an opt-in-guarded if body, or None.

    Parses the file and returns the set of lines that sit inside the
    body of an if whose condition names an opt-in flag — the body only,
    not the else branch, which runs when the flag is off. An inverted
    guard (if not FLAG:) is unguarded in its body (only its else branch
    runs when the flag is on). Returns None when the file cannot be
    parsed, so the caller can fall back to the file-text check.
    """
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return None
    guarded = set()

    def mark(stmts):
        for stmt in stmts:
            guarded.update(range(stmt.lineno, (stmt.end_lineno or stmt.lineno) + 1))

    for node in ast.walk(tree):
        if isinstance(node, ast.If):
            polarity = _opt_in_polarity(node.test)
            if polarity == "body":
                mark(node.body)
            elif polarity == "else":
                mark(node.orelse)
        # A guard by early exit: "if not FLAG: return ..." with no else
        # guards every statement after it in the same block.
        for field in ("body", "orelse", "finalbody"):
            block = getattr(node, field, None)
            if not isinstance(block, list):
                continue
            for i, stmt in enumerate(block):
                if (
                    isinstance(stmt, ast.If)
                    and not stmt.orelse
                    and _opt_in_polarity(stmt.test) == "else"
                    and _terminates(stmt.body)
                ):
                    mark(block[i + 1:])
                    break
    return guarded


def _python_view(text):
    """(units, stripped_lines) for a Python file, or (None, None).

    One tokenize pass does two things. First, it joins statements:
    a NEWLINE token ends a logical line, so a call split over lines
    is one unit with its URL, and a comment-only or blank line is no
    unit at all — a URL in a comment is not a call site. Second, it
    blanks string-literal and comment contents in stripped_lines,
    which parallels source_lines(text), so call patterns can match
    code without matching words inside a string: a blocklist holding
    "curl " is not an outbound call. Positions are kept — every
    blanked character becomes one space — so a stripped line still
    lines up with the source line it came from. Returns (None, None)
    when the text cannot be tokenized, so the caller falls back to
    reading it line by line.
    """
    raw_lines = source_lines(text, keepends=True)
    lines = source_lines(text)
    if not lines:
        return [], []
    try:
        tokens = list(tokenize.generate_tokens(io.StringIO(text).readline))
    except (tokenize.TokenError, SyntaxError):
        return None, None
    # Line start offsets, so a token's (row, col) maps to an index.
    starts = [0]
    for line in raw_lines:
        starts.append(starts[-1] + len(line))
    blanked = list(text)
    uncommented = list(text)
    for tok in tokens:
        if tok.type not in (tokenize.STRING, tokenize.COMMENT):
            continue
        (srow, scol), (erow, ecol) = tok.start, tok.end
        start = starts[srow - 1] + scol
        end = starts[erow - 1] + ecol
        for i in range(start, end):
            if blanked[i] != "\n":
                blanked[i] = " "
                if tok.type == tokenize.COMMENT:
                    uncommented[i] = " "
    stripped = source_lines("".join(blanked))
    stripped += [""] * (len(lines) - len(stripped))
    # The unit text keeps its strings (a URL is read from them) but not its comments: a URL in a comment
    # names no call.
    lines = source_lines("".join(uncommented))
    lines += [""] * (len(stripped) - len(lines))
    # Logical lines: a NEWLINE token ends one; NL tokens (blank
    # lines, lines inside brackets, comment-only lines) do not.
    units = []
    cur_start = None
    cur_end = None
    # A statement made of string literals alone is a docstring (or a stray string): it runs nothing, so it
    # is no unit, and a URL quoted in it is not a call site.
    only_strings = True
    for tok in tokens:
        if tok.type in (tokenize.NL, tokenize.COMMENT, tokenize.ENDMARKER):
            continue
        if tok.type == tokenize.NEWLINE:
            if cur_start is not None and not only_strings:
                units.append((
                    cur_start,
                    "\n".join(lines[cur_start - 1:tok.start[0]]),
                    cur_start,
                    tok.start[0],
                ))
            cur_start = None
            only_strings = True
            continue
        if tok.type in (tokenize.INDENT, tokenize.DEDENT):
            continue
        if cur_start is None:
            cur_start = tok.start[0]
        if tok.type != tokenize.STRING or "f" in tok.string[:3].split(tok.string[-1])[0].lower():
            # Before Python 3.12 an f-string is one STRING token, and its {...} parts are code.
            only_strings = False
        cur_end = tok.end[0]
    if cur_start is not None and not only_strings:
        # No trailing newline: the last statement is still a unit.
        units.append((
            cur_start,
            "\n".join(lines[cur_start - 1:cur_end]),
            cur_start,
            cur_end,
        ))
    return units, stripped


def _js_without_comments(text):
    """JavaScript or TypeScript text with its comments blanked and everything else kept. Positions are kept.

    strip_js_strings blanks strings, comments and regex bodies alike. Only a blanked run that starts with
    // or /* is a comment, and only that is blanked here: strings are put back (a URL is read from them),
    and so is a run that starts any other way (a regex body, or a division the lexer took for one), so a
    doubt is settled toward reading more. A // right after a colon is the middle of a URL (JSX text such
    as <p>see https://host</p>), not a comment.
    """
    code = strip_js_strings(text)
    keep = bytearray(len(text))
    for start, end in js_string_spans(text):
        for i in range(start, min(end, len(text))):
            keep[i] = 1
    out = []
    in_run = False
    comment = False
    for i, ch in enumerate(text):
        if keep[i]:
            in_run = False
            out.append(ch)
        elif code[i] != ch:
            starts_comment = text.startswith(("//", "/*"), i) and not (i and text[i - 1] == ":")
            if not in_run or (not comment and starts_comment):
                in_run = True
                comment = starts_comment
            out.append(" " if comment else ch)
        elif ch.isspace():
            out.append(ch)
        else:
            in_run = False
            out.append(ch)
    return "".join(out)


HASH_COMMENT_EXTS = (".sh", ".bash", ".yaml", ".yml", ".toml", ".ini", ".cfg", ".py")
SLASH_COMMENT_EXTS = (".go", ".rs")


def _strip_hash_comment(line, semicolon=False):
    """A line without its # comment (shell, YAML, TOML, INI, .env, and Python the tokenizer cannot read).

    A # starts a comment at the start of the line or after whitespace, outside quotes. A line whose quotes
    do not close is left whole, so the scan errs toward reading more, not less. With semicolon, a line that
    starts with ; is a comment too (INI).
    """
    if semicolon and line.lstrip().startswith(";"):
        return ""
    quote = None
    i = 0
    while i < len(line):
        ch = line[i]
        if quote:
            if ch == "\\" and quote == '"':
                i += 1
            elif ch == quote:
                quote = None
        elif ch in "'\"":
            quote = ch
        elif ch == "#" and (i == 0 or line[i - 1].isspace()):
            return line[:i]
        i += 1
    return line


def _strip_slash_comments(lines):
    """Go or Rust lines without // and /* */ comments.

    Read with care for what could hide a call: a // right after a colon is a URL, not a comment; a // or
    /* inside a "..." or `...` string on the same line is text; and a /* opens a comment that runs over
    lines only when it starts its line, otherwise only when it closes on the same line.
    """
    out = []
    in_block = False
    for line in lines:
        res = []
        i = 0
        quote = None
        while i < len(line):
            ch = line[i]
            if in_block:
                if line.startswith("*/", i):
                    in_block = False
                    res.append("  ")
                    i += 2
                else:
                    res.append(" ")
                    i += 1
                continue
            if quote:
                res.append(ch)
                if ch == "\\" and quote == '"' and i + 1 < len(line):
                    res.append(line[i + 1])
                    i += 2
                    continue
                if ch == quote:
                    quote = None
                i += 1
                continue
            if ch in "\"`":
                quote = ch
            elif line.startswith("//", i) and (i == 0 or line[i - 1] != ":"):
                break
            elif line.startswith("/*", i):
                close = line.find("*/", i + 2)
                if close != -1:
                    res.append(" " * (close + 2 - i))
                    i = close + 2
                    continue
                if not line[:i].strip():
                    in_block = True
                    res.append("  ")
                    i += 2
                    continue
            res.append(ch)
            i += 1
        out.append("".join(res))
    return out


def _call_units(path, text):
    """(units, is_js, stripped_lines) the call scan reads.

    JavaScript and TypeScript files are read as joined statements, so a call split over lines is one
    unit with its URL; Python files are read as logical lines from
    _python_view, so a call split over lines is one unit there too,
    and stripped_lines holds the same lines with string-literal and
    comment contents blanked, for code-pattern matching. Other files,
    and Python files that cannot be tokenized, are read line by line,
    with stripped_lines None — the raw line is matched, as before.
    first_line and end_line are the unit's line range, for ignore
    comments that sit on a line other than the one the call starts on.
    """
    if path.endswith(tuple(JS_TS_EXTS)):
        units = []
        for stmt in normalize_js_statements(text):
            units.append((stmt.start_line, _js_without_comments(stmt.text), stmt.first_line, stmt.end_line))
        return units, True, None
    if path.endswith(".py"):
        units, stripped = _python_view(text)
        if units is not None:
            return units, False, stripped
    lines = source_lines(text)
    name = os.path.basename(path).lower()
    if name.endswith(SLASH_COMMENT_EXTS):
        lines = _strip_slash_comments(lines)
    elif name.endswith(HASH_COMMENT_EXTS) or is_env_file(name):
        lines = [_strip_hash_comment(line, semicolon=name.endswith((".ini", ".cfg"))) for line in lines]
    return [(i, line, i, i) for i, line in enumerate(lines, 1)], False, None


def _site_guarded(rel, line_no, file_guards, files_text):
    """True when a call site at line_no sits inside a guarded if.

    file_guards holds, per file, the set of guarded lines from the
    structural check (Python AST, or joined statements for
    JavaScript and TypeScript), or None when the file has no
    structural check — an unparseable Python file or any other
    language — in which case an opt-in word anywhere in the file still guards,
    as before.
    """
    guarded = file_guards.get(rel)
    if guarded is not None:
        return line_no in guarded
    return bool(OPT_IN_RE.search(files_text.get(rel, "")))


def _innermost(ranges, line):
    """Name of the innermost (start, end, name) range holding line, or None."""
    best = None
    for start, end, name in ranges:
        if start <= line <= end and (best is None or start > best[0]):
            best = (start, end, name)
    return best[2] if best else None


# A whole word followed by "(": every plain function name a statement calls.
_CALLED_WORD_RE = re.compile(r"(\w+)\s*\(")


def _index_helpers(files_text, hosted_sites):
    """Index helper functions that contain hosted calls, and their call sites.

    Returns (helpers, call_sites, internal, all_names):
    - helpers: name -> {"defs": [(rel, start, end)], "hosted": [(rel, line)]}
    - call_sites: [(name, rel, line, enclosing_name_or_None, first_line, end_line)]
    - internal: {(rel, line)} hosted-site keys inside a helper definition.
    - all_names: every function name defined in the scanned tree, so
      coverage can follow a chain through a plain function that holds
      no hosted call of its own.

    A helper is a function definition whose body holds a hosted call.
    Call sites are matched by the callee's name, not by its import:
    two helpers sharing a name count as one, and a call through a
    module attribute (llm_client._call_openai) counts the same as a
    bare call. What is not tracked: dynamic dispatch (a function held
    in a variable, getattr), decorators that wrap the call, and
    re-exports across packages. A file that cannot be parsed (Python)
    contributes no definitions and no call sites, so a helper called only from
    such a file is reported as never called.
    """
    defs_by_name = {}
    for rel, text in files_text.items():
        if rel.endswith(".py"):
            try:
                tree = ast.parse(text)
            except SyntaxError:
                continue
            for node in ast.walk(tree):
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    defs_by_name.setdefault(node.name, []).append(
                        (rel, node.lineno, node.end_lineno or node.lineno)
                    )
        elif rel.endswith(tuple(JS_TS_EXTS)):
            for frame in function_frames(normalize_js_statements(text)):
                defs_by_name.setdefault(frame.name, []).append(
                    (rel, frame.start_line, frame.end_line)
                )

    # Per file, the (start, end, name) of every function in it, built once. Building it again for
    # each hosted call and each file made a 4 MB tree with many functions take minutes.
    ranges_by_file = {}
    for name, defs in defs_by_name.items():
        for drel, start, end in defs:
            ranges_by_file.setdefault(drel, []).append((start, end, name))

    helpers = {}
    internal = set()
    for rel, line_no, host in hosted_sites:
        enclosing = _innermost(ranges_by_file.get(rel, []), line_no)
        if enclosing is None:
            continue
        helpers.setdefault(enclosing, {"defs": [], "hosted": []})
        helpers[enclosing]["hosted"].append((rel, line_no))
        internal.add((rel, line_no))
    for name, defs in defs_by_name.items():
        if name in helpers:
            helpers[name]["defs"] = defs

    call_sites = []
    # A name made of word characters is called where it stands as a whole word before "(": one pass
    # over a statement finds every such word. A name with another character (a $) keeps its own search.
    plain_names = {name for name in defs_by_name if re.fullmatch(r"\w+", name)}
    other_names = [name for name in defs_by_name if name not in plain_names]
    name_order = {name: n for n, name in enumerate(defs_by_name)}
    for rel, text in files_text.items():
        file_ranges = ranges_by_file.get(rel, [])
        if rel.endswith(".py"):
            try:
                tree = ast.parse(text)
            except SyntaxError:
                continue
            enclosing_at = {}
            for node in ast.walk(tree):
                if not isinstance(node, ast.Call):
                    continue
                func = node.func
                callee = None
                if isinstance(func, ast.Name):
                    callee = func.id
                elif isinstance(func, ast.Attribute):
                    callee = func.attr
                if callee is None or callee not in defs_by_name:
                    continue
                if node.lineno not in enclosing_at:
                    enclosing_at[node.lineno] = _innermost(file_ranges, node.lineno)
                call_sites.append((
                    callee, rel, node.lineno,
                    enclosing_at[node.lineno],
                    node.lineno, node.end_lineno or node.lineno,
                ))
        elif rel.endswith(tuple(JS_TS_EXTS)):
            stmts = normalize_js_statements(text)
            frames = function_frames(stmts)
            frame_ranges = [(f.start_line, f.end_line, f.name) for f in frames]
            defined_at = {(f.name, f.start_line) for f in frames}
            for stmt in stmts:
                code = strip_js_strings(stmt.text)
                called = plain_names.intersection(_CALLED_WORD_RE.findall(code))
                called.update(name for name in other_names
                              if re.search(r"\b" + re.escape(name) + r"\s*\(", code))
                for name in sorted(called, key=name_order.__getitem__):
                    # The statement that defines the helper is not a
                    # call site of it.
                    if (name, stmt.start_line) in defined_at:
                        continue
                    call_sites.append((
                        name, rel, stmt.start_line,
                        _innermost(frame_ranges, stmt.start_line),
                        stmt.first_line, stmt.end_line,
                    ))
    return helpers, call_sites, internal, set(defs_by_name)


def _covered_helpers(all_names, helpers, call_sites, file_guards, files_text):
    """Names of functions whose hosted calls cannot run on the default path.

    A function is covered when it has at least one call site and every
    call site is covered — directly guarded by an opt-in if, or sitting
    inside a covered function — or, for a helper, when every hosted
    call inside it is itself wrapped in an opt-in if. The rule is
    applied to a fixed point, so a chain (a guarded call into one
    function, which calls the next) is covered end to end, including a
    chain through a plain function that holds no hosted call of its
    own. A function with no call sites is not covered: nothing in the
    scanned tree shows it guarded, so a helper that is never called is
    reported at the hosted call inside it.
    """
    by_name = {}
    for site in call_sites:
        by_name.setdefault(site[0], []).append(site)

    def site_covered(site):
        _, rel, line_no, enclosing, _, _ = site
        if _site_guarded(rel, line_no, file_guards, files_text):
            return True
        return enclosing is not None and enclosing in covered

    covered = set()
    changed = True
    while changed:
        changed = False
        for name in all_names:
            if name in covered:
                continue
            sites = by_name.get(name, [])
            if sites and all(site_covered(site) for site in sites):
                covered.add(name)
                changed = True
                continue
            helper = helpers.get(name)
            if helper and helper["hosted"] and all(
                _site_guarded(rel, line_no, file_guards, files_text)
                for rel, line_no in helper["hosted"]
            ):
                covered.add(name)
                changed = True
    return covered


# A credential value must never reach the output: not in text mode, not in
# JSON, not in a waived finding. Every finding's evidence passes through
# redact_evidence() at creation, so the scanner can flag a secret without
# printing it into logs, CI output, or a JSON file. The variable name and
# the fact a value was present are kept; only the value is masked. The
# helper is idempotent, so applying it twice (at creation and again at
# assembly) changes nothing.
_SENSITIVE_NAME = (
    r"[A-Za-z0-9_.\-]*?(?:key|secret|password|passwd|pwd|token|auth|"
    r"private|credential|bearer)[A-Za-z0-9_.\-]*"
)
_TOKEN_PREFIXES = (
    r"sk[-_][A-Za-z0-9_\-]{8,}",  # OpenAI / Stripe-style sk_ keys
    r"(?:ghp|gho|ghu|ghs|ghr)_[A-Za-z0-9]{8,}",  # GitHub personal tokens
    r"github_pat_[A-Za-z0-9_]{8,}",
    r"xox[baprs]-[A-Za-z0-9\-]{10,}",  # Slack tokens
    r"AKIA[0-9A-Z]{16}",  # AWS access key id
    # A JWT: three base64url segments separated by dots.
    r"eyJ[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}\.[A-Za-z0-9_\-]{10,}",
)


def redact_evidence(text):
    """Mask credential values in a source-line snippet.

    Keeps the variable name and the fact a value was present; never the
    value itself. Covers, in order: known token prefixes anywhere in the
    line, Bearer/Basic tokens, values assigned to a sensitive-named
    variable (quoted or bare), and any other long high-entropy quoted
    string. URLs, paths and SQL contain slashes or spaces, so they
    survive; a value the patterns do not recognise is NOT masked — the
    skill states that limit plainly.
    """
    if not text:
        return text
    for pattern in _TOKEN_PREFIXES:
        text = re.sub(pattern, "[REDACTED]", text)
    text = re.sub(r"(Bearer\s+)[A-Za-z0-9_\-./+=]{8,}", r"\1[REDACTED]", text, flags=re.IGNORECASE)
    text = re.sub(r"(Basic\s+)[A-Za-z0-9+/=]{8,}", r"\1[REDACTED]", text, flags=re.IGNORECASE)
    # Quoted value after a sensitive-named variable:
    #   OPENAI_API_KEY = "sk-..."  /  "api_key": 'ghp_...'  /  NEXT_PUBLIC_X="..."
    text = re.sub(
        r"(" + _SENSITIVE_NAME + r"[\"']?\s*[:=]\s*)([\"'])([^\"']+)\2",
        r"\1\2[REDACTED]\2",
        text,
        flags=re.IGNORECASE,
    )
    # Bare value after a sensitive-named variable:  api_key = sk-...
    text = re.sub(
        r"(" + _SENSITIVE_NAME + r"[\"']?\s*[:=]\s*)([^\s,;\)\]\}\"']+)",
        r"\1[REDACTED]",
        text,
        flags=re.IGNORECASE,
    )
    # Any other long high-entropy quoted string (a token with no name
    # nearby). Slashes and spaces are excluded, so URLs, paths and SQL
    # are left alone.
    text = re.sub(r"([\"'])[A-Za-z0-9_\-+=]{24,}\1", r"\1[REDACTED]\1", text)
    return text


def is_env_file(name):
    """True for a dotenv file: one named exactly .env, or .env. plus a
    suffix (.env.local). The dot added to the name lets one prefix test
    cover both."""
    return (name + ".").startswith(".env.")


def is_scanned_file(path):
    _, ext = os.path.splitext(path)
    return ext.lower() in CODE_EXTS or ext.lower() in CONFIG_EXTS or is_env_file(os.path.basename(path))


def is_test_file(rel):
    """True for test files: a test folder inside the scanned folder, or
    a test/spec filename. rel is the path inside the scanned folder,
    with /, so folders above it never count."""
    parts = [p.lower() for p in rel.split("/")]
    if any(p in ("test", "tests", "__tests__", "spec", "specs") for p in parts):
        return True
    name = parts[-1]
    return (
        name.startswith("test_")
        or name.endswith("_test.py")
        or ".test." in name
        or ".spec." in name
    )


def read_text(path):
    """The file's text, or None when it cannot be read as UTF-8 text
    (permission denied, UTF-16, random bytes): such a file is counted
    and named as unreadable, never skipped in silence. A NUL character
    marks UTF-16 without a BOM, which decodes as UTF-8 but is not text."""
    try:
        # utf-8-sig drops a leading byte order mark (Windows editors and
        # PowerShell write one). Left in, the mark made the Python parse
        # fail, so the file fell back to the file-wide opt-in check and
        # its URL constants stopped resolving.
        with open(path, "r", encoding="utf-8-sig") as f:
            text = f.read()
    except (OSError, UnicodeDecodeError):
        return None
    return None if "\x00" in text else text


def _readable(path):
    """True when the file can be opened for reading (one byte)."""
    try:
        with open(path, "rb") as f:
            f.read(1)
        return True
    except OSError:
        return False


def _is_virtualenv(path):
    """True for a Python virtualenv under any name: a real pyvenv.cfg file beside a real bin or Scripts folder.

    python -m venv env and virtualenv write exactly that. Both marks are needed, and neither may be a link, so
    a folder with only a pyvenv.cfg, or only a bin, is still scanned.
    """
    marker = os.path.join(path, "pyvenv.cfg")
    if os.path.islink(marker) or not os.path.isfile(marker):
        return False
    return any(os.path.isdir(os.path.join(path, name)) and not os.path.islink(os.path.join(path, name))
               for name in ("bin", "Scripts"))


def _walk(root, traversal_errors, skipped_venvs=None):
    """os.walk that records the paths it could not traverse — and
    removes them from the walk's own inputs before yielding.

    Two kinds of folder are left out without counting as a gap. A link
    named like a vendored folder the scan never enters (node_modules,
    .venv, venv and the rest of NEVER_ENTERED_DIRS) is dropped like
    the folder itself. A virtualenv under any other name (env/, a
    folder with pyvenv.cfg beside bin or Scripts) is installed
    packages, not this project's source: it is left out with its
    links, and its path is added to skipped_venvs so the run names it.

    traversal_errors is a dict rel-path -> reason, shared across the
    walks of one run so a path is recorded once. Two gaps are recorded:
    a directory os.walk cannot list (reported via onerror), and a
    symlinked path os.walk never follows — a dangling link, or a link
    whose target escapes the scanned tree. A link whose target stays
    inside the tree is not a problem: the target is walked by its real
    path.

    The boundary is enforced here, at walk time, not by the reader:
    a flagged link is removed from dirnames/filenames before the
    yield, so no consumer of this walk — the pattern checks, the
    build-artifact count — ever sees the path and the file is never
    opened. The exclusion is still recorded in traversal_errors, so
    the run reports the gap and --strict fails it instead of silently
    scanning a partial tree. Paths are stored relative to root, so the
    unreadable count and the unreadable list agree.
    """
    root_real = os.path.realpath(root)

    def on_error(exc):
        traversal_errors.setdefault(
            _report_path(getattr(exc, "filename", root), root), str(exc)
        )

    for dirpath, dirnames, filenames in os.walk(root, onerror=on_error):
        flagged_dirs = set()
        flagged_files = set()
        for entry in list(dirnames):
            full = os.path.join(dirpath, entry)
            if os.path.islink(full):
                if entry in NEVER_ENTERED_DIRS:
                    dirnames.remove(entry)
            elif entry not in SKIP_DIRS and _is_virtualenv(full):
                dirnames.remove(entry)
                if skipped_venvs is not None:
                    skipped_venvs.add(_report_path(full, root))
        for entry in list(dirnames) + list(filenames):
            full = os.path.join(dirpath, entry)
            if os.path.islink(full):
                target = os.path.realpath(full)
                if not os.path.exists(full):
                    reason = "symlinked path excluded from the scan (dangling link — target does not exist)"
                elif not (
                    target == root_real or target.startswith(root_real + os.sep)
                ):
                    reason = "symlinked path excluded from the scan (target outside the scanned tree)"
                else:
                    continue
                traversal_errors.setdefault(_report_path(full, root), reason)
                if entry in dirnames:
                    flagged_dirs.add(entry)
                else:
                    flagged_files.add(entry)
        # Exclude flagged links from the scan inputs before yielding:
        # nothing downstream may open a file outside the project tree,
        # even one that was already flagged.
        dirnames[:] = [d for d in dirnames if d not in flagged_dirs]
        filenames[:] = [f for f in filenames if f not in flagged_files]
        yield dirpath, dirnames, filenames


def walk_files(root, traversal_errors, skipped_venvs=None):
    for dirpath, dirnames, filenames in _walk(root, traversal_errors, skipped_venvs):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS]
        for name in filenames:
            if name.startswith("airgap-check") or name.startswith("test_airgap_check"):
                continue
            path = os.path.join(dirpath, name)
            if is_scanned_file(path):
                yield path


# Directories whose contents are build output, not source. The pattern
# checks skip them, but a file the scan cannot read is still a gap.
BUILD_DIRS = {"dist", "build", "out", "target", "vendor", ".next"}
# Extensions checked for readability under build output dirs.
BUILD_EXTS = CODE_EXTS | CONFIG_EXTS | {".css", ".map"}
# Vendored folders no walk of this script ever enters. A link under one of these names is dropped like the
# folder itself, so a node_modules that is a link into a package store is not a coverage gap.
NEVER_ENTERED_DIRS = SKIP_DIRS - BUILD_DIRS - {".git"}


def count_unreadable_build_artifacts(root, traversal_errors):
    """Count built files that cannot be read; return (count, [rel paths]).

    Build output is skipped by the pattern checks, but a file the scan
    cannot read is still a gap: the scan cannot vouch for it. Only
    readability is tested here — no pattern check runs on built code.
    Vendored dirs (node_modules, .git, virtualenvs) are never
    descended into.
    """
    count = 0
    paths = []
    prune = SKIP_DIRS - BUILD_DIRS
    for dirpath, dirnames, filenames in _walk(root, traversal_errors):
        dirnames[:] = [d for d in dirnames if d not in prune]
        parts = set(os.path.relpath(dirpath, root).split(os.sep))
        if not (parts & BUILD_DIRS):
            continue
        for name in filenames:
            _, ext = os.path.splitext(name)
            if ext.lower() in BUILD_EXTS:
                path = os.path.join(dirpath, name)
                if not _readable(path):
                    count += 1
                    paths.append(_report_path(path, root))
    return count, paths


def ignored(line, check_id):
    return f"airgap-check: ignore {check_id}" in line


def host_of(raw):
    """Normalise a host string: fold compatibility letters and IDNA full stops as IDNA does,
    lower-case, strip brackets and port."""
    host = unicodedata.normalize("NFKC", raw).replace("\u3002", ".").strip()
    # Text in another script written straight after an ASCII host is not part of it.
    ascii_run = re.match(r"[A-Za-z0-9._\[\]:-]+", host)
    if ascii_run:
        host = ascii_run.group(0)
    host = host.lower().strip("[]")
    if ":" in host:
        host = host.rsplit(":", 1)[0]
    return host


def is_local_host(host):
    if not host:
        return False
    if host in ("localhost", "0.0.0.0", "::1"):
        return True
    if host.endswith(".local") or host.endswith(".localhost"):
        return True
    if "." not in host:
        # A bare name such as ollama or qdrant is a container/service name.
        return True
    try:
        return ipaddress.ip_address(host).is_private or ipaddress.ip_address(host).is_loopback
    except ValueError:
        return False


def is_hosted_host(host):
    if not host:
        return False
    if host in HOSTED_EXACT:
        return True
    if "bedrock" in host and host.endswith(".amazonaws.com"):
        return True
    return any(host == s or host.endswith("." + s) for s in HOSTED_SUFFIXES)


def extract_host(line):
    """Return (host, kind) for an outbound call line.

    kind is "literal" when the host came from a URL on the line,
    "relative" for a same-origin path, "dynamic" when the target is a
    variable and cannot be checked statically, or None when the line
    carries no target at all.
    """
    m = URL_RE.search(line) or WSS_RE.search(line)
    if m:
        return host_of(m.group(1)), "literal"
    m = HTTP_CONN_RE.search(line)
    if m:
        return host_of(m.group(1)), "literal"
    m = FIRST_STRING_RE.search(line)
    if m:
        target = m.group(1)
        if target.startswith("/") and not target.startswith("//"):
            # A path is same-origin only when nothing comes before it. `BASE + "/chat"` and
            # `BASE.rstrip("/") + "/chat"` are URLs built from a name: the call is dynamic, and it
            # resolves at this site when BASE is a module-level URL constant.
            before = line[:m.start()].rstrip()
            if before.endswith("+") or _STRING_CLEANER_RE.search(before):
                return "", "dynamic"
            return "", "relative"
        if target.startswith("http"):
            parts = target.split("/")
            host = parts[2] if len(parts) > 2 else ""
            # "https://" + host, f"https://{host}/v1", "https://%s/v1" % host: the host is filled in at
            # run time. A placeholder is not a bare service name, and an empty host is not "no call".
            if host and _HOSTNAME_RE.match(host):
                return host_of(host), "literal"
    return "", "dynamic"


def _module_constants_py(text):
    """{name: str} for module-level NAME = "string" assignments.

    Only a plain string constant assigned at module level. A value
    built by concatenation, formatting, or a call is not resolved:
    the scanner says so instead of guessing what it holds.
    """
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return {}
    constants = {}
    for node in tree.body:
        target, value = None, None
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target, value = node.targets[0], node.value
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            target, value = node.target, node.value
        if (
            isinstance(target, ast.Name)
            and isinstance(value, ast.Constant)
            and isinstance(value.value, str)
        ):
            constants[target.id] = value.value
    return constants


_JS_CONST_RE = re.compile(
    r"""^\s*(?:export\s+)?(?:const|let|var)\s+([A-Za-z_$][A-Za-z0-9_$]*)\s*=\s*(["'])(.*?)\2""",
    re.DOTALL,
)


def _module_constants_js(statements):
    """{name: str} for top-level const/let/var NAME = "string" statements.

    Only a plain quoted string on the same joined statement. Template
    literals and concatenated values are not resolved.
    """
    constants = {}
    for stmt in statements:
        m = _JS_CONST_RE.match(stmt.text)
        if m:
            constants[m.group(1)] = m.group(3)
    return constants


# A line that only defines a named URL constant is not a call site:
# HOSTED_FALLBACK_URL = "https://api.openai.com" defines the
# target, it does not call it. Flagging the definition as a hosted
# call would punish the exact fix AIR-02 advises. The value may be
# parenthesised over lines, or the name annotated (URL: str = ...).
_URL_ASSIGN_RE = re.compile(
    r"""^\s*(?:(?:export\s+)?(?:const|let|var)\s+)?([A-Za-z_$][A-Za-z0-9_$.]*)\s*(?::[^=\n]*)?=\s*\(?\s*['"]https?://"""
)
# Request(NAME, ...): a request object built from a named constant; urlopen(req) reports it.
_REQUEST_FROM_NAME_RE = re.compile(r"\bRequest\s*\(\s*([A-Za-z_][A-Za-z0-9_]*)")


def _resolve_constant_host(code_text, constants):
    """Host of a module-level string constant named in code_text, or "".

    code_text must already have string literals stripped, so only
    identifiers that are actually code can resolve. The first named
    constant holding a URL wins.
    """
    for name in re.findall(r"[A-Za-z_][A-Za-z0-9_]*", code_text):
        value = constants.get(name)
        if isinstance(value, str) and value.startswith(("http://", "https://")):
            m = URL_RE.search(value)
            if m:
                return host_of(m.group(1))
    return ""


_SH_URL_ASSIGN_RE = re.compile(
    r"""^\s*(?:export\s+|readonly\s+)?([A-Za-z_][A-Za-z0-9_]*)="""
    r"""(?:"(https?://[^"$`\\]*)"|'(https?://[^']*)'|(https?://[^\s"'$`;|&<>()]*))\s*;?\s*$""")
_SH_VAR_RE = re.compile(r"\$\{?([A-Za-z_][A-Za-z0-9_]*|[0-9@*#?!-])")


def _shell_constants(lines):
    """{name: URL} for shell variables set once, to a plain URL, in a .sh or .bash file.

    A variable counts only when the file gives it a value in exactly one place and nothing else can change
    it: a second NAME= anywhere, a read NAME, a for NAME in loop, or a getopts NAME drops the name. A value
    holding a $ or a backquote (a default from the environment, a command) is not a plain URL.
    """
    found = {}
    text = "\n".join(lines)
    for line in lines:
        m = _SH_URL_ASSIGN_RE.match(line)
        if m:
            found.setdefault(m.group(1), []).append(m.group(2) or m.group(3) or m.group(4))
    constants = {}
    for name, values in found.items():
        if len(values) != 1:
            continue
        if len(re.findall(r"(?<![A-Za-z0-9_])" + name + r"\+?=", text)) != 1:
            continue
        if re.search(r"\b(?:read|for|select|getopts|unset|local|declare|typeset)\b[^\n]*(?<![A-Za-z0-9_$])"
                     + name + r"(?![A-Za-z0-9_=])", text):
            continue
        constants[name] = values[0]
    return constants


def _resolve_shell_host(unit_text, constants):
    """Host of a shell call whose every $variable is a URL constant of the file, or "".

    Every variable on the line must resolve; one unknown ($1, a name set elsewhere) leaves the call dynamic.
    When the line names several hosts, one that is not local wins, so a local variable cannot hide another.
    """
    names = _SH_VAR_RE.findall(unit_text)
    if not names or any(name not in constants for name in names):
        return ""
    hosts = []
    for name in names:
        m = URL_RE.search(constants[name])
        if not m:
            return ""
        hosts.append(host_of(m.group(1)))
    for host in hosts:
        if not is_local_host(host):
            return host
    return hosts[0]


def _is_request_call(func):
    """True when func is urllib.request.Request or a bare Request.

    A bare Request is the from-import form (from urllib.request
    import Request). Any other dotted name — requests.Request,
    flask.Request — is a different object, and its first argument
    is not necessarily the URL, so it is not tracked.
    """
    if isinstance(func, ast.Name):
        return func.id == "Request"
    if isinstance(func, ast.Attribute) and func.attr == "Request":
        value = func.value
        if isinstance(value, ast.Attribute) and value.attr == "request":
            base = value.value
            return isinstance(base, ast.Name) and base.id == "urllib"
    return False


def _request_url_arg(node, constants):
    """The URL string a Request argument holds, or None.

    A plain string literal, or a name holding a module-level string
    constant. Anything else — a concatenation, a format, a call —
    is not resolved.
    """
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.Name):
        value = constants.get(node.id)
        if isinstance(value, str):
            return value
    return None


def _request_variables_py(text, constants):
    """{name: host} for VAR = urllib.request.Request(URL, ...) assignments.

    The URL is the first positional argument, or the url= keyword,
    as a string literal or a module-level string constant. Only the
    host is kept — the variable is a handle for a request that is
    already built, so urlopen() on it reaches the same host. A later
    assignment to the same name wins. What is not tracked: a Request
    built by concatenation or formatting, a Request that reaches the
    variable through a helper or an alias, and a variable first given
    a plain URL string — urlopen() on that still reports a dynamic URL.
    """
    try:
        tree = ast.parse(text)
    except SyntaxError:
        return {}
    variables = {}
    for node in ast.walk(tree):
        target, value = None, None
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            target, value = node.targets[0], node.value
        elif isinstance(node, ast.AnnAssign) and node.value is not None:
            target, value = node.target, node.value
        if not isinstance(target, ast.Name) or not isinstance(value, ast.Call):
            continue
        if not _is_request_call(value.func):
            continue
        url = None
        if value.args:
            url = _request_url_arg(value.args[0], constants)
        else:
            for kw in value.keywords:
                if kw.arg == "url":
                    url = _request_url_arg(kw.value, constants)
                    break
        if isinstance(url, str) and url.startswith(("http://", "https://")):
            m = URL_RE.search(url)
            if m:
                variables[target.id] = host_of(m.group(1))
    return variables


_URLOPEN_ARG_RE = re.compile(
    r"\burllib\.request\s*\.\s*urlopen\s*\(\s*([A-Za-z_][A-Za-z0-9_]*)"
    r"|\burlopen\s*\(\s*([A-Za-z_][A-Za-z0-9_]*)"
)


def _urlopen_request_arg(code_text):
    """Name passed to urlopen(...), when it is a bare name, or None."""
    m = _URLOPEN_ARG_RE.search(code_text)
    if m:
        return m.group(1) or m.group(2)
    return None


_KEY_NAME = r"(?:api[_-]?key|secret|password|passwd|pwd|private[_-]?key)"
_KEY_VALUE = r"[A-Za-z0-9_\-./+=]"
# name = "value" or name: "value" (the first form this check had).
_KEY_ASSIGN_RE = re.compile(_KEY_NAME + r"\s*[:=]\s*['\"](" + _KEY_VALUE + r"{8,})['\"]", re.IGNORECASE)
# "name": "value", 'x-api-key': '...', cfg["api_key"] = "...": the name is itself a quoted string. Interface
# text sits under such names too (a form label under the name password), so this form asks for a key-shaped value.
_KEY_QUOTED_NAME_RE = re.compile(
    _KEY_NAME + r"['\"]\s*\]?\s*[:=]\s*['\"](" + _KEY_VALUE + r"{16,})['\"]", re.IGNORECASE)
# A key written into the environment in code: os.environ["X_API_KEY"] = "...", os.environ.setdefault(...),
# os.putenv(...), process.env.X_API_KEY = "..." and its bracket form (the quoted name in [] after process.env).
_KEY_ENV_WRITE_RE = re.compile(
    r"(?:os\.environ\s*\[\s*|os\.environ\.setdefault\s*\(\s*|os\.putenv\s*\(\s*|process\.env\s*\[\s*)"
    r"['\"][A-Za-z0-9_]*" + _KEY_NAME + r"[A-Za-z0-9_]*['\"]\s*(?:\]\s*=|,)\s*['\"](" + _KEY_VALUE + r"{8,})['\"]"
    r"|process\.env\.[A-Za-z0-9_]*" + _KEY_NAME + r"[A-Za-z0-9_]*\s*=\s*['\"](" + _KEY_VALUE + r"{8,})['\"]",
    re.IGNORECASE,
)
# What a client passes to a local OpenAI-compatible server that takes any key. The whole value must be one
# of these: a longer value that only starts with one is still reported.
_LOCAL_STAND_IN_KEYS = frozenset((
    "not-needed", "not_needed", "notneeded", "not-required", "not_required", "not-used", "no-key", "no_key",
    "no-key-required", "sk-no-key-required", "no-api-key", "lm-studio", "lmstudio", "local-key", "localhost",
    "dummy-key", "dummy_key", "dummykey", "fake-key", "fake_key", "token-abc123",
))


def _key_values(line):
    """Values on the line that sit where a hardcoded key would. The quoted-name form asks for a letter and
    a digit in the value; a value read from the environment never matches (no quote follows the = or :)."""
    low = line.lower()
    env_read = any(p in low for p in ("process.env", "os.environ", "os.getenv", "getenv(", "environ["))
    values = []
    for m in _KEY_ENV_WRITE_RE.finditer(line):
        values.append(m.group(1) or m.group(2))
    if not env_read:
        values += [m.group(1) for m in _KEY_ASSIGN_RE.finditer(line)]
        for m in _KEY_QUOTED_NAME_RE.finditer(line):
            value = m.group(1)
            if re.search(r"[A-Za-z]", value) and re.search(r"[0-9]", value):
                values.append(value)
    return values


def check_keys(path, text):
    """AIR-04: hardcoded key-like values in code (not in dotenv files,
    where keys belong, and not in tests)."""
    findings = []
    if is_env_file(os.path.basename(path)) or is_test_file(path):
        return findings
    if os.path.basename(path) == ".env.example":
        return findings
    placeholders = ("your-", "xxx", "change-me", "example", "placeholder", "***", "todo")
    for i, line in enumerate(source_lines(text), 1):
        if ignored(line, "AIR-04"):
            continue
        values = [v for v in _key_values(line) if v.lower() not in _LOCAL_STAND_IN_KEYS]
        if not values:
            continue
        if any(p in line.lower() for p in placeholders):
            continue
        findings.append((i, "hardcoded key in code — it can leave the machine with the app's outbound calls; move it to a server-side environment variable", redact_evidence(line.strip())))
    return findings


def _external_host_findings(rel, line_no, first_line, end_line, host, lines, evidence, allow_hosts):
    """The AIR-01 or AIR-02 finding for a host that is not local, or none when an ignore comment covers it."""
    span = range(first_line, end_line + 1)
    if is_hosted_host(host):
        if host in allow_hosts:
            return [{
                "id": "AIR-01", "severity": "PASS", "file": rel, "line": line_no,
                "message": f"outbound call to hosted host {host} — allowed with --allow-host",
                "evidence": evidence,
                "remediation": "",
            }]
        if any(ignored(lines[n - 1], "AIR-01") for n in span):
            return []
        return [{
            "id": "AIR-01", "severity": "FAIL", "file": rel, "line": line_no,
            "message": f"outbound call to hosted-model/API host {host} — the question, the snippets or the key leaves the machine",
            "evidence": evidence,
            "remediation": f"remove the call, point it at the local runtime, or pass --allow-host {host} only if the call is intended",
        }]
    if any(ignored(lines[n - 1], "AIR-02") for n in span):
        return []
    return [{
        "id": "AIR-02", "severity": "WARN", "file": rel, "line": line_no,
        "message": f"outbound call to external host {host}",
        "evidence": evidence,
        "remediation": "confirm the host is an intended service; if it is a model API, add it to the hosted list or allow it explicitly",
    }]


def _definition_is_used(rel, name, indented, code_of, files_text):
    """True when the tree uses a URL definition that no call site resolved.

    In its own file: the name appears again in code (requests.post(url), httpx.Client(base_url=API),
    self.base). In another file, for a module-level name: that file holds both the name and the
    defining module's name (from app.config import OPENAI_URL, config.OPENAI_URL, './config'). A
    definition nothing names again is dead code, not a call.
    """
    leaf = name.split(".")[-1]
    word = re.compile(r"(?<![A-Za-z0-9_$])" + re.escape(leaf) + r"(?![A-Za-z0-9_$])")
    if len(word.findall(code_of.get(rel, ""))) >= 2:
        return True
    if indented or "." in name:
        return False
    parts = rel.replace("\\", "/").split("/")
    stem = parts[-1].rsplit(".", 1)[0]
    if stem in ("__init__", "index") and len(parts) > 1:
        stem = parts[-2]
    module = re.compile(r"(?<![A-Za-z0-9_$])" + re.escape(stem) + r"(?![A-Za-z0-9_$])")
    return any(other != rel and word.search(text) and module.search(text) for other, text in files_text.items())


def scan(root, allow_hosts):
    """Return (findings, stats). A finding is a dict with the shared keys."""
    findings = []
    scanned = 0
    # Unreadable paths are a SET: one path can be both an unreadable
    # file and a traversal problem (a dangling symlink), and it must
    # count once, not twice.
    unreadable_paths = set()
    traversal_errors = {}
    local_runtime = False
    hosted_sites = []  # (rel path, line no, host) for AIR-05
    open_definitions = []  # (rel path, line no, unit text, first line, end line): URL definitions no call resolved
    code_of = {}  # rel path -> the file's code with string literals blanked, where the scanner can do that
    files_text = {}
    # Per file, the set of guarded lines from the structural check
    # (Python AST, or joined statements for JavaScript and TypeScript),
    # or None when the file has no structural check. See _site_guarded.
    file_guards = {}

    skipped_venvs = set()
    for path in walk_files(root, traversal_errors, skipped_venvs):
        text = read_text(path)
        if text is None:
            unreadable_paths.add(_report_path(path, root))
            continue
        scanned += 1
        rel = _report_path(path, root)
        files_text[rel] = text
        lines = source_lines(text)

        low = text.lower()
        if "ollama" in low or "ollama_host" in low or "local_model" in low:
            local_runtime = True

        units, is_js, stripped_lines = _call_units(path, text)
        file_has_sdk_client = _sdk_default_host(
            strip_js_strings(text) if is_js else "\n".join(stripped_lines) if stripped_lines is not None else text
        ) is not None
        ai_sdk_names = {}
        # A named URL constant is checked at its call sites only where the scanner can resolve it there: in
        # Python it parsed and in JavaScript or TypeScript. In any other file (a config file, a shell script,
        # Go, Rust) the definition is the only place the URL shows, so it is reported there.
        resolves_constants = False
        if rel.endswith(".py"):
            file_guards[rel] = guarded_lines_for_python(text)
            constants = _module_constants_py(text)
            request_vars = _request_variables_py(text, constants)
            resolves_constants = stripped_lines is not None
        elif is_js:
            stmts = normalize_js_statements(text)
            file_guards[rel] = guarded_lines(stmts, OPT_IN_RE)
            constants = _module_constants_js(stmts)
            request_vars = {}
            ai_sdk_names = _ai_sdk_names(text)
            resolves_constants = True
        else:
            constants = {}
            request_vars = {}
        shell_constants = (_shell_constants([u[1] for u in units])
                           if rel.lower().endswith((".sh", ".bash")) else {})

        # A line that only defines a URL (NAME = "https://...") is left to its call sites, which carry
        # the finding with the constant's host. A definition no call site in this file resolved is kept
        # for a second look after the whole tree is read: see _definition_is_used.
        used_names = set(_REQUEST_FROM_NAME_RE.findall("\n".join(stripped_lines))) if stripped_lines is not None else set()
        lock_file = os.path.basename(rel).lower() in LOCK_FILE_NAMES
        lock_hosts = {}
        file_definitions = []
        for line_no, unit_text, first_line, end_line in units:
            # Call patterns match code, not words inside a string:
            # a string that mentions fetch( is not a call, and a
            # blocklist holding "curl " is not an outbound call.
            # Python units come with their lines pre-stripped from
            # _python_view; other files fall back to the raw unit.
            if is_js:
                code_text = strip_js_strings(unit_text)
            elif stripped_lines is not None:
                code_text = "\n".join(stripped_lines[first_line - 1:end_line])
            else:
                code_text = unit_text
            is_call = any(p.search(code_text) for p in CALL_PATTERNS)
            sdk_host = _sdk_default_host(code_text) or _named_sdk_host(code_text, unit_text, ai_sdk_names)
            if sdk_host:
                is_call = True
            elif not is_call and SDK_METHOD_RE.search(code_text) and not file_has_sdk_client:
                is_call = True
            if not is_call and resolves_constants and _URL_ASSIGN_RE.match(unit_text):
                file_definitions.append((line_no, unit_text, first_line, end_line))
                continue  # a named URL constant definition, not a call site
            has_url = bool(URL_RE.search(unit_text) or WSS_RE.search(unit_text))
            if not is_call and not has_url:
                continue
            host, kind = extract_host(unit_text)
            if is_call and kind == "dynamic":
                # A call through a module-level string constant resolves
                # to the constant's URL: the call is checked at this
                # site with the real host, and is no longer "dynamic".
                # A urlopen(req) call resolves through a Request
                # variable built from such a constant.
                resolved = (_resolve_constant_host(code_text, constants)
                            or (shell_constants and _resolve_shell_host(unit_text, shell_constants)))
                if resolved:
                    host, kind = resolved, "literal"
                    used_names.update(name for name in re.findall(r"[A-Za-z_$][A-Za-z0-9_$]*", code_text) if name in constants)
                else:
                    req_name = _urlopen_request_arg(code_text)
                    if req_name is not None and req_name in request_vars:
                        host, kind = request_vars[req_name], "literal"
                    elif sdk_host and not has_url and not _SDK_BASE_URL_RE.search(code_text):
                        host, kind = sdk_host, "literal"
            evidence = redact_evidence(lines[line_no - 1].strip())[:160]
            if kind == "relative":
                continue  # same-origin path, not an outbound call
            if is_call and kind == "dynamic" and not has_url:
                if not any(ignored(lines[n - 1], "AIR-02") for n in range(first_line, end_line + 1)):
                    findings.append({
                        "id": "AIR-02", "severity": "WARN", "file": rel, "line": line_no,
                        "message": "outbound call with a dynamic URL — the target cannot be checked statically; confirm it is local",
                        "evidence": evidence,
                        "remediation": "make the target explicit (a named constant or config value) so it can be audited — the scanner resolves a module-level string constant at its call sites — or waive it in writing",
                    })
                continue
            if not host:
                continue
            if is_local_host(host):
                if host in ("localhost", "127.0.0.1") and ":11434" in unit_text:
                    local_runtime = True
                findings.append({
                    "id": "AIR-03", "severity": "PASS", "file": rel, "line": line_no,
                    "message": f"outbound call to local host {host}",
                    "evidence": evidence,
                    "remediation": "",
                })
                continue
            if is_hosted_host(host):
                hosted_sites.append((rel, line_no, host))
            new_findings = _external_host_findings(rel, line_no, first_line, end_line, host, lines, evidence, allow_hosts)
            if lock_file and new_findings:
                # A lock file names its registry once per package. One finding per host, with the count.
                first = lock_hosts.setdefault((new_findings[0]["id"], new_findings[0]["severity"], host), new_findings[0])
                first["lock_lines"] = first.get("lock_lines", 0) + 1
                if first is not new_findings[0]:
                    continue
            findings.extend(new_findings)

        for finding in lock_hosts.values():
            count = finding.pop("lock_lines")
            if count > 1:
                finding["message"] += (f"; it is on {count} lines of this lock file: a package URL here is fetched at "
                                       "install time, so install from a local mirror or an offline cache")
        code_of[rel] = (strip_js_strings(text) if is_js
                        else "\n".join(stripped_lines) if stripped_lines is not None else text)
        open_definitions.extend((rel,) + d for d in file_definitions
                                if _URL_ASSIGN_RE.match(d[1]).group(1) not in used_names)

        for line_no, msg, snippet in check_keys(rel, text):
            findings.append({
                "id": "AIR-04", "severity": "FAIL", "file": rel, "line": line_no,
                "message": msg, "evidence": redact_evidence(snippet),
                "remediation": "move the key to a server-side environment variable and rotate it",
            })

    # URL definitions no call site resolved. One the tree uses through a name the scanner cannot follow
    # (a local variable, an attribute, a constant imported from another file) is reported on its own
    # line; one nothing uses stays a definition and not a call.
    for rel, line_no, unit_text, first_line, end_line in open_definitions:
        m = URL_RE.search(unit_text)
        host = host_of(m.group(1)) if m else ""
        if not host or is_local_host(host):
            continue
        indented = unit_text[:1] in (" ", "\t")
        name = _URL_ASSIGN_RE.match(unit_text).group(1)
        if not _definition_is_used(rel, name, indented, code_of, files_text):
            continue
        lines = source_lines(files_text[rel])
        evidence = redact_evidence(lines[line_no - 1].strip())[:160]
        # The opt-in wrap (AIR-05) is checked where a call could sit. A module-level definition is
        # not such a place: its call is in a function or in another file.
        if is_hosted_host(host) and indented:
            hosted_sites.append((rel, line_no, host))
        findings.extend(_external_host_findings(rel, line_no, first_line, end_line, host, lines, evidence, allow_hosts))

    # AIR-05: the hosted fallback must be off by default. A hosted call
    # is on the default path unless an explicit opt-in wraps it. A
    # direct call is checked where it sits: inside an if whose
    # condition names the opt-in flag (Python AST, or joined statements
    # for JavaScript and TypeScript), or an opt-in word anywhere in
    # the file for other files and unparseable Python. A hosted call
    # inside a helper function is checked at the helper's call sites
    # instead: it passes only when every call site is itself guarded,
    # in the same file or another file in the scanned tree, following
    # chains of helpers to a fixed point. A helper that is never
    # called in the scanned tree is reported at the hosted call inside
    # it, because nothing in the tree shows it guarded.
    # The check runs whether or not a local runtime is configured:
    # --allow-host waives AIR-01 for a host, it is not the opt-in this
    # check needs, and the absence of a local runtime makes an
    # unguarded hosted call worse, not a pass — so an unguarded call
    # fails AIR-05 here even when no local runtime exists. The
    # no-local-runtime warning still fires on top of any failure,
    # because a hosted call with no local path at all is a second
    # problem, not the same one.
    if hosted_sites:
        helpers, call_sites, internal, all_names = _index_helpers(files_text, hosted_sites)
        by_file = {}
        for rel, line_no, host in hosted_sites:
            if (rel, line_no) in internal:
                continue  # checked at the helper's call sites, below
            by_file.setdefault(rel, []).append((line_no, host))
        for rel, sites in by_file.items():
            text = files_text.get(rel, "")
            lines = source_lines(text)
            for line_no, host in sites:
                if _site_guarded(rel, line_no, file_guards, files_text):
                    continue
                if ignored(lines[line_no - 1], "AIR-05"):
                    continue
                findings.append({
                    "id": "AIR-05", "severity": "FAIL", "file": rel, "line": line_no,
                    "message": f"hosted call to {host} on the default path — no if naming an explicit opt-in flag wraps this call; the skill requires the hosted fallback to be off by default",
                    "evidence": redact_evidence(lines[line_no - 1].strip())[:160],
                    "remediation": "wrap the call in an if that checks an explicit opt-in (for example if os.getenv('USE_HOSTED_FALLBACK'):) and keep it off by default",
                })
        covered = _covered_helpers(all_names, helpers, call_sites, file_guards, files_text)
        sites_by_helper = {}
        for site in call_sites:
            sites_by_helper.setdefault(site[0], []).append(site)
        for name, helper in helpers.items():
            if name in covered:
                continue
            sites = sites_by_helper.get(name, [])
            if sites:
                def_files = sorted({drel for drel, _, _ in helper["defs"]})
                for _, rel, line_no, enclosing, first_line, end_line in sites:
                    if _site_guarded(rel, line_no, file_guards, files_text):
                        continue
                    if enclosing is not None and enclosing in covered:
                        continue
                    lines = source_lines(files_text[rel])
                    if any(ignored(lines[n - 1], "AIR-05") for n in range(first_line, end_line + 1)):
                        continue
                    findings.append({
                        "id": "AIR-05", "severity": "FAIL", "file": rel, "line": line_no,
                        "message": f"hosted call inside helper {name} ({', '.join(def_files)}) reaches the default path through this unguarded call site — no if naming an explicit opt-in flag wraps this call",
                        "evidence": redact_evidence(lines[line_no - 1].strip())[:160],
                        "remediation": "wrap this call site in an if that checks an explicit opt-in (for example if os.getenv('USE_HOSTED_FALLBACK'):), or guard every call site of the helper",
                    })
            else:
                for rel, line_no in helper["hosted"]:
                    if _site_guarded(rel, line_no, file_guards, files_text):
                        continue
                    lines = source_lines(files_text[rel])
                    if ignored(lines[line_no - 1], "AIR-05"):
                        continue
                    findings.append({
                        "id": "AIR-05", "severity": "FAIL", "file": rel, "line": line_no,
                        "message": f"hosted call inside helper {name}, which is never called inside the scanned tree — nothing in the tree shows it guarded; the skill requires the hosted fallback to be off by default",
                        "evidence": redact_evidence(lines[line_no - 1].strip())[:160],
                        "remediation": "wrap the call in an if that checks an explicit opt-in (for example if os.getenv('USE_HOSTED_FALLBACK'):), or remove the helper",
                    })
        if not local_runtime:
            rel, line_no, host = hosted_sites[0]
            findings.append({
                "id": "AIR-05", "severity": "WARN", "file": rel, "line": line_no,
                "message": "no local runtime (Ollama/localhost) configured — every model call leaves the machine; the skill says run the model with a local runtime and no hosted model in the default path",
                "evidence": "",
                "remediation": "configure a local runtime and make the hosted call an explicit opt-in fallback",
            })

    _, built_paths = count_unreadable_build_artifacts(root, traversal_errors)
    unreadable_paths.update(built_paths)
    unreadable_paths.update(traversal_errors)
    unreadable = len(unreadable_paths)

    stats = {"scanned_files": scanned, "unreadable_files": unreadable, "unreadable_paths": sorted(unreadable_paths),
             "allowlist": sorted(allow_hosts), "skipped_virtualenvs": sorted(skipped_venvs)}
    return findings, stats


def incomplete_scan_line(name, paths, scanned):
    """The one stderr line for a scan that read some files but not all.

    House rule: fail closed. A scan that could not read part of its
    input gives no verdict, so the run exits 2 with this line, with or
    without --strict. The report over the files that were read is still
    printed on stdout, so a real finding is not hidden.
    """
    shown = ", ".join(paths[:5]) + (" ..." if len(paths) > 5 else "")
    return (f"{name}: incomplete scan, no verdict: {len(paths)} path(s) could not be read: {shown}; "
            f"the report covers only the {scanned} file(s) that were read; fix or remove each path "
            "(a file must be readable UTF-8 text, a link must point inside the scanned folder), then run again")


def main(argv=None):
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(encoding="utf-8", errors="backslashreplace")
            except (OSError, ValueError):
                pass
    parser = argparse.ArgumentParser(
        description="Check what leaves the machine: list outbound call sites and flag hosted-model calls."
    )
    parser.add_argument("path", nargs="?", default=".", help="directory to audit (default: current directory)")
    parser.add_argument("--allow-host", action="append", default=[], help="hosted host to allow (repeatable)")
    parser.add_argument("--strict", action="store_true", help="warnings also fail the run")
    parser.add_argument("--json", action="store_true", help="print findings as JSON instead of text")
    parser.add_argument("--no-evidence", action="store_true", help="omit evidence excerpts from text and JSON output (findings still fire)")
    args = parser.parse_args(argv)

    root = os.path.abspath(args.path)
    if not os.path.isdir(root):
        print(f"not a directory: {root}", file=sys.stderr)
        return 2

    allow_hosts = {h.strip().lower() for h in args.allow_host}
    findings, stats = scan(root, allow_hosts)
    if stats["scanned_files"] == 0:
        # Nothing was read, so no check ran: that is not a pass.
        paths = stats["unreadable_paths"]
        gap = (f"; {len(paths)} path(s) could not be read: " + ", ".join(paths[:5])
               + (" ..." if len(paths) > 5 else "")) if paths else ""
        print(f"airgap-check: nothing was checked: no readable code or config file "
              f"({', '.join(sorted(CODE_EXTS | CONFIG_EXTS))} or .env) in {root}{gap}", file=sys.stderr)
        return 2
    if args.no_evidence:
        # Strip excerpts at output time, in one place, so both the text
        # and JSON paths emit findings with no evidence at all.
        for f in findings:
            f["evidence"] = ""
    failed = sum(1 for f in findings if f["severity"] == "FAIL")
    warned = sum(1 for f in findings if f["severity"] == "WARN")

    if args.json:
        out = {
            "root": root,
            "scanned_files": stats["scanned_files"],
            "unreadable_files": stats["unreadable_files"],
            "unreadable_paths": stats["unreadable_paths"],
            "skipped_virtualenvs": stats["skipped_virtualenvs"],
            "allowlist": stats["allowlist"],
            "failed": failed,
            "warnings": warned,
            "findings": findings,
        }
        print(json.dumps(out, indent=2))
        if stats["unreadable_files"]:
            print(incomplete_scan_line("airgap-check", stats["unreadable_paths"], stats["scanned_files"]), file=sys.stderr)
            return 2
        return 1 if failed or (args.strict and warned) else 0

    print(f"airgap check — {root}")
    if allow_hosts:
        print(f"allowed hosts: {', '.join(sorted(allow_hosts))}")
    print()
    for f in sorted(findings, key=lambda x: (x["file"], x["line"])):
        loc = f"{f['file']}:{f['line']}" if f["line"] else f["file"]
        print(f"{f['severity']}  {f['id']}  {loc}  {f['message']}")
        if f["evidence"]:
            print(f"        {f['evidence'][:160]}")
        if f["remediation"]:
            print(f"        fix: {f['remediation']}")
    if not findings:
        print("No outbound call sites found.")
    print(f"\nScanned {stats['scanned_files']} files ({stats['unreadable_files']} path(s) could not be read).")
    if stats["skipped_virtualenvs"]:
        shown = stats["skipped_virtualenvs"]
        print(f"Skipped {len(shown)} virtualenv folder(s): " + ", ".join(shown[:5]) + (" ..." if len(shown) > 5 else "")
              + " (installed packages, not this project's source).")
    print(f"{failed} failed, {warned} warnings.")
    if stats["unreadable_files"]:
        print("INCOMPLETE — some files could not be read; a clean result does not cover them.")
        shown = stats["unreadable_paths"][:5]
        print("Unreadable: " + ", ".join(shown) + (" ..." if len(stats["unreadable_paths"]) > 5 else ""))
        print(f"WITHHELD — no verdict: {stats['unreadable_files']} path(s) could not be read, so coverage is incomplete and this run exits 2. Fix or remove each path, then run again.")
    print("A clean result means only that no outbound calls were found by these patterns.")
    print("It does NOT mean this system is air-gapped — run the network-off test and")
    print("read the egress logs, as the air-gapped-deployment skill says.")
    if stats["unreadable_files"]:
        print(incomplete_scan_line("airgap-check", stats["unreadable_paths"], stats["scanned_files"]), file=sys.stderr)
        return 2
    if failed or (args.strict and warned):
        return 1
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as _exc:
        sys.stderr.write(f"internal error: {type(_exc).__name__}: {_exc}\n")
        raise SystemExit(3)
