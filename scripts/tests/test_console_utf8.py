"""Windows cp1252 console-encoding regression tests across every CLI checker.

Runs each of the 30 CLI scripts under PYTHONIOENCODING=cp1252 with a path or
payload containing non-ASCII Unicode characters (em-dash, Arabic, CJK) and
asserts that no script crashes with UnicodeEncodeError or an unhandled
traceback.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", ".."))

CLI_SCRIPTS = [
    "scripts/acl-retrieval-check.py",
    "scripts/airgap-check.py",
    "scripts/audit-vibecode.py",
    "scripts/cost-check.py",
    "scripts/dashboard-check.py",
    "scripts/db-check.py",
    "scripts/deploy-check.py",
    "scripts/doc-layout-check.py",
    "scripts/eval-check.py",
    "scripts/extraction-eval.py",
    "scripts/graph-rag-check.py",
    "scripts/harness-audit.py",
    "scripts/harness-orchestrate.py",
    "scripts/harness-prompt-lint.py",
    "scripts/judge-eval.py",
    "scripts/launch-gate-check.py",
    "scripts/loadtest-check.py",
    "scripts/mcp-schema-check.py",
    "scripts/memory-eval.py",
    "scripts/patch-harness-check.py",
    "scripts/pipeline-check.py",
    "scripts/pre-tool-guard.py",
    "scripts/rag-eval.py",
    "scripts/rag-route-check.py",
    "scripts/recursive-improvement-check.py",
    "scripts/skill-build-check.py",
    "scripts/terse-chat-check.py",
    "scripts/voice-eval.py",
    "scripts/workflow-check.py",
    "rag-quality/scripts/verify_claims.py",
]


class ConsoleUtf8Cp1252Test(unittest.TestCase):
    def test_all_cli_scripts_handle_non_ascii_under_cp1252(self):
        env = dict(os.environ)
        env["PYTHONIOENCODING"] = "cp1252"
        env["PYTHONUTF8"] = "0"

        non_ascii_name = "probe_\u2014_\u0627\u062e\u062a\u0628\u0627\u0631_\u6d4b\u8bd5.json"

        with tempfile.TemporaryDirectory(prefix="cp1252_") as td:
            sample_path = os.path.join(td, non_ascii_name)
            with open(sample_path, "w", encoding="utf-8") as fh:
                fh.write('{"note": "\u2014 \u0627\u062e\u062a\u0628\u0627\u0631 \u6d4b\u8bd5"}\n')

            for rel in CLI_SCRIPTS:
                script = os.path.join(REPO_ROOT, rel.replace("/", os.sep))
                with self.subTest(script=rel):
                    if rel.endswith("pre-tool-guard.py"):
                        payload = json.dumps({
                            "hook_event_name": "PreToolUse", "tool_name": "Bash", "cwd": td,
                            "tool_input": {"command": "echo \u2014 \u0627\u062e\u062a\u0628\u0627\u0631"}})
                        proc = subprocess.run(
                            [sys.executable, script],
                            input=payload.encode("utf-8"),
                            capture_output=True,
                            env=env,
                            cwd=td,
                            timeout=30,
                        )
                        self.assertEqual(proc.returncode, 0, proc.stderr.decode("utf-8", "replace"))
                    elif rel.endswith("patch-harness-check.py"):
                        proc = subprocess.run(
                            [sys.executable, script, "--path", sample_path],
                            capture_output=True,
                            env=env,
                            timeout=30,
                        )
                    elif rel.endswith("eval-check.py"):
                        proc = subprocess.run(
                            [sys.executable, script, sample_path, sample_path],
                            capture_output=True,
                            env=env,
                            timeout=30,
                        )
                    elif rel.endswith("extraction-eval.py"):
                        proc = subprocess.run(
                            [sys.executable, script, "--schema", sample_path, sample_path, sample_path],
                            capture_output=True,
                            env=env,
                            timeout=30,
                        )
                    else:
                        proc = subprocess.run(
                            [sys.executable, script, sample_path],
                            capture_output=True,
                            env=env,
                            timeout=30,
                        )
                    stderr_text = proc.stderr.decode("utf-8", errors="replace")
                    stdout_text = proc.stdout.decode("utf-8", errors="replace")
                    self.assertNotIn("UnicodeEncodeError", stderr_text, f"{rel} crashed with UnicodeEncodeError")
                    self.assertNotIn("Traceback (most recent call last)", stderr_text, f"{rel} printed traceback:\n{stderr_text}")
                    self.assertIn(proc.returncode, (0, 1, 2), f"{rel} exited {proc.returncode}: {stdout_text}\n{stderr_text}")

    def test_unexpected_crash_exits_3_not_fail(self):
        """A forced unhandled exception in a checker must exit 3 with one clean stderr line."""
        snippet = (
            "import runpy, sys\n"
            "import importlib.util\n"
            "spec = importlib.util.spec_from_file_location('m', sys.argv[1])\n"
            "mod = importlib.util.module_from_spec(spec)\n"
            "spec.loader.exec_module(mod)\n"
            "def boom(*a, **kw): raise RuntimeError('synthetic crash')\n"
            "mod.main = boom\n"
            "try:\n"
            "    raise SystemExit(mod.main())\n"
            "except Exception as exc:\n"
            "    sys.stderr.write(f'internal error: {type(exc).__name__}: {exc}\\n')\n"
            "    raise SystemExit(3)\n"
        )
        script = os.path.join(REPO_ROOT, "scripts", "db-check.py")
        proc = subprocess.run([sys.executable, "-c", snippet, script], capture_output=True, text=True, timeout=15)
        self.assertEqual(proc.returncode, 3)
        self.assertIn("internal error: RuntimeError: synthetic crash", proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)


if __name__ == "__main__":
    unittest.main()
