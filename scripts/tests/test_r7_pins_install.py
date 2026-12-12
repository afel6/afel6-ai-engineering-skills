"""The installed mcp-code-mode skill carries its pin file and the files it pins.

The fault the 0.27.1 tree carried: install.py copies a skill folder plus the
repo files its Markdown names as ${CLAUDE_SKILL_DIR}/<path>. mcp-code-mode
named only the two scripts, so the repo's servers/ catalogue and
servers/.pins.json were left behind. The installed bridge takes its own
folder as the root when --root is not given, so there `verify`, `call` and
`exec` could only answer MISSING_PINS: the installed copy had a pin check
and nothing to check.

These tests install the skill into a scratch folder and then use only the
installed copy:

- the pin file and every file it pins are there, byte for byte;
- `verify` with no --root passes on the installed copy;
- a changed installed tool file is reported by `verify` and refused by
  `call` with HASH_DRIFT;
- a skill that does not name the catalogue does not get it.

The Node tests are skipped when node is not on PATH. The child processes get
a home folder of their own, so a caller's ~/.claude.json plays no part.
"""

import hashlib
import importlib.util
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.dont_write_bytecode = True

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
INSTALLER = os.path.join(REPO_ROOT, "install.py")
SKILL = "mcp-code-mode"
PIN_REL = "servers/.pins.json"
NODE = shutil.which("node")


def load_installer():
    spec = importlib.util.spec_from_file_location("install_under_test_r7", INSTALLER)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def sha256_of(path):
    with open(path, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def repo_catalogue():
    """Posix paths, relative to the repo, of every file under servers/."""
    found = []
    for base, _dirs, files in os.walk(os.path.join(REPO_ROOT, "servers")):
        for name in files:
            found.append(os.path.relpath(os.path.join(base, name), REPO_ROOT).replace(os.sep, "/"))
    return sorted(found)


class InstalledPinsTest(unittest.TestCase):
    def setUp(self):
        self.work = tempfile.mkdtemp(prefix="r7-pins-install-")
        self.addCleanup(shutil.rmtree, self.work, True)
        self.target = os.path.join(self.work, "skills")
        self.home = os.path.join(self.work, "home")
        os.makedirs(self.home)
        proc = subprocess.run(
            [sys.executable, INSTALLER, "--target", self.target, "--skills", SKILL],
            cwd=self.work, capture_output=True, text=True, timeout=120,
        )
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.installed = os.path.join(self.target, SKILL)
        self.bridge = os.path.join(self.installed, "scripts", "codemode.mjs")

    def run_bridge(self, *args):
        env = dict(os.environ, HOME=self.home, USERPROFILE=self.home)
        return subprocess.run(
            [NODE, self.bridge, *args],
            cwd=self.work, env=env, capture_output=True, text=True, timeout=60,
        )

    def installed_manifest(self):
        path = os.path.join(self.installed, *PIN_REL.split("/"))
        self.assertTrue(os.path.isfile(path), f"{PIN_REL} was not installed with the skill")
        with open(path, encoding="utf-8") as handle:
            return json.load(handle)

    def first_pinned_tool(self):
        rel = sorted(self.installed_manifest()["files"])[0]
        _servers, server, tool_file = rel.split("/")
        return rel, server, tool_file[: -len(".ts")]

    def test_pin_file_and_every_pinned_file_are_installed(self):
        manifest = self.installed_manifest()
        self.assertGreater(len(manifest["files"]), 0)
        missing = [rel for rel in manifest["files"]
                   if not os.path.isfile(os.path.join(self.installed, *rel.split("/")))]
        self.assertEqual(missing, [], "pinned files that were not installed")

    def test_installed_catalogue_is_the_repo_catalogue_byte_for_byte(self):
        for rel in repo_catalogue():
            copy = os.path.join(self.installed, *rel.split("/"))
            self.assertTrue(os.path.isfile(copy), f"{rel} was not installed")
            self.assertEqual(sha256_of(copy), sha256_of(os.path.join(REPO_ROOT, *rel.split("/"))), rel)

    @unittest.skipUnless(NODE, "node is not on PATH")
    def test_installed_copy_verifies_its_own_pins_without_root(self):
        proc = self.run_bridge("verify", "--json")
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        result = json.loads(proc.stdout)
        self.assertTrue(result["ok"])
        self.assertEqual(result["checked"], len(self.installed_manifest()["files"]))

    @unittest.skipUnless(NODE, "node is not on PATH")
    def test_verify_reports_a_changed_installed_tool_file(self):
        rel, _server, _tool = self.first_pinned_tool()
        with open(os.path.join(self.installed, *rel.split("/")), "a", encoding="utf-8") as handle:
            handle.write("// changed after install\n")
        proc = self.run_bridge("verify")
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("HASH_DRIFT", proc.stderr)
        self.assertIn(rel, proc.stderr)

    @unittest.skipUnless(NODE, "node is not on PATH")
    def test_call_refuses_a_changed_installed_tool_file(self):
        rel, server, tool = self.first_pinned_tool()
        with open(os.path.join(self.installed, *rel.split("/")), "a", encoding="utf-8") as handle:
            handle.write("// changed after install\n")
        proc = self.run_bridge("call", server, tool)
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertIn("HASH_DRIFT", proc.stderr)
        self.assertEqual(proc.stdout.strip(), "")

    @unittest.skipUnless(NODE, "node is not on PATH")
    def test_call_on_an_unchanged_install_gets_past_the_pin_check(self):
        _rel, server, tool = self.first_pinned_tool()
        proc = self.run_bridge("call", server, tool)
        self.assertNotIn("MISSING_PINS", proc.stderr)
        self.assertNotIn("HASH_DRIFT", proc.stderr)
        # No server is configured in the scratch home, so the call stops later, at the server lookup.
        self.assertIn("UNKNOWN_SERVER", proc.stderr)


class CataloguePlanTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.install = load_installer()

    def test_plan_for_the_bridge_skill_brings_the_whole_catalogue(self):
        _own, bundled = self.install.plan_skill(self.install.REPO, SKILL)
        self.assertIn(PIN_REL, bundled)
        self.assertEqual(sorted(f for f in bundled if f.startswith("servers/")), repo_catalogue())

    def test_no_other_skill_brings_the_catalogue(self):
        for name in self.install.list_skills(self.install.REPO):
            if name == SKILL:
                continue
            _own, bundled = self.install.plan_skill(self.install.REPO, name)
            self.assertEqual([f for f in bundled if f.startswith("servers/")], [], name)


if __name__ == "__main__":
    unittest.main()
