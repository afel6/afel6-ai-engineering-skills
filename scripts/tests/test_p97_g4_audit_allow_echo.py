"""G4 p97: harness-audit reads an explicit allow decision as no denial (HA-P02) and an echo-only npm test as no check (HA-P06)."""
import json
import unittest

import json
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent


def run_script(script, args, files):
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        for name, content in files.items():
            path = base / name
            path.parent.mkdir(parents=True, exist_ok=True)
            if not isinstance(content, str):
                content = json.dumps(content, ensure_ascii=False)
            path.write_text(content, encoding="utf-8")
        proc = subprocess.run([sys.executable, str(SCRIPTS / script)] + list(args), cwd=base,
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        return proc.returncode, proc.stdout + proc.stderr

SETTINGS = {"permissions": {"defaultMode": "default"},
            "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [{"type": "command", "command": "python3 .claude/hooks/pre-tool-guard.py"}]}]}}
BASE = {"CLAUDE.md": "# rules\n- x\n", ".claude/settings.json": SETTINGS, ".claude/hooks/pre-tool-guard.py": "pass\n",
        "GOAL.md": "g\n", "PROGRESS.md": "p\n", "scripts/check.sh": "pytest -q\n"}


def audit(**over):
    files = dict(BASE)
    for k, v in over.items():
        if v is None:
            files.pop(k, None)
        else:
            files[k] = v
    rc, out = run_script("harness-audit.py", [".", "--json"], {k.replace("__", "/"): v for k, v in files.items()})
    js = json.loads(out[out.index("{"):])
    return {f["id"]: f["severity"] for f in js["findings"]}, out


class AllowIsNotADenial(unittest.TestCase):
    def test_permission_decision_allow_is_not_a_denial(self):
        line = '{"hook":"pre-tool-guard","permissionDecision":"allow","reason":"path outside blocked dirs"}\n'
        sev, out = audit(**{"logs/hooks.log": line})
        self.assertNotEqual(sev.get("HAR-08"), "PASS", out)

    def test_decision_approve_is_not_a_denial(self):
        sev, out = audit(**{"logs/hooks.log": "pre-tool-guard decision=approve note=rm blocked list checked\n"})
        self.assertNotEqual(sev.get("HAR-08"), "PASS", out)

    def test_guard_permission_decision_deny_still_counts(self):
        line = '{"hook":"pre-tool-guard","permissionDecision":"deny","reason":"rm -rf outside workspace"}\n'
        sev, out = audit(**{"logs/hooks.log": line})
        self.assertEqual(sev.get("HAR-08"), "PASS", out)


class EchoIsNotATest(unittest.TestCase):
    def test_npm_test_that_only_echoes_is_not_a_check(self):
        for cmd in ("echo ok", "echo 'tests pass' && exit 0", "true", "exit 0", ":"):
            with self.subTest(cmd=cmd):
                sev, out = audit(**{"scripts/check.sh": None, "package.json": {"scripts": {"test": cmd}}})
                self.assertEqual(sev.get("HAR-11"), "WARN", out)

    def test_guard_real_npm_test_commands_count(self):
        for cmd in ("vitest run", "echo running && jest --ci", "node --test", "npm run lint && tsc --noEmit"):
            with self.subTest(cmd=cmd):
                sev, out = audit(**{"scripts/check.sh": None, "package.json": {"scripts": {"test": cmd}}})
                self.assertEqual(sev.get("HAR-11"), "PASS", out)


if __name__ == "__main__":
    unittest.main()
