"""Max test, group gA: the TypeScript approval store demo runs from any folder.

examples/agent-harness-safety/approval_store.ts says "Run the demo with: node approval_store.ts" and
expects three lines. The demo decided whether it was the main module by comparing import.meta.url with
"file://" + process.argv[1] as text. A URL percent-encodes a space and any non-ASCII letter, and on
Windows it uses forward slashes and a third slash before the drive letter, so from such a folder the two
never matched: the demo printed nothing and exited 0.

The run needs a node that can run a .ts file directly. Where it cannot (no node, or an older node), the
run tests are skipped and say so; the text test below still runs everywhere. Standard library only, no
network. Run from the repo root:

    python3 -m unittest scripts.tests.test_max_gA_examples -v
"""

import os
import shutil
import subprocess
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
TS_PATH = os.path.join(REPO, "examples", "agent-harness-safety", "approval_store.ts")
EXPECTED = ["first use: true", "replay:   false", "amount:   false"]


def run_demo(folder_name):
    """Copy the port into <temp>/<folder_name> and run it there. Returns (exit code, stdout lines, stderr)."""
    with tempfile.TemporaryDirectory() as root:
        folder = os.path.join(root, folder_name)
        os.makedirs(folder)
        shutil.copy(TS_PATH, folder)
        proc = subprocess.run(["node", "approval_store.ts"], cwd=folder, capture_output=True, text=True,
                              encoding="utf-8", env={**os.environ, "NO_COLOR": "1"}, timeout=120)
    return proc.returncode, proc.stdout.splitlines(), proc.stderr


def node_runs_typescript():
    """True when this machine's node runs a .ts file directly (checked with a one-line file, not the port)."""
    if shutil.which("node") is None:
        return False
    with tempfile.TemporaryDirectory() as root:
        with open(os.path.join(root, "probe.ts"), "w", encoding="utf-8") as handle:
            handle.write("const n: number = 1;\nconsole.log('ts-ok', n);\n")
        try:
            proc = subprocess.run(["node", "probe.ts"], cwd=root, capture_output=True, text=True,
                                  encoding="utf-8", timeout=120)
        except (OSError, subprocess.SubprocessError):
            return False
    return proc.returncode == 0 and "ts-ok 1" in proc.stdout


NEEDS_NODE_TS = unittest.skipUnless(node_runs_typescript(), "not run: no node here that runs a .ts file directly")


class TypeScriptDemoRunsFromAnyFolder(unittest.TestCase):
    @NEEDS_NODE_TS
    def test_demo_prints_its_three_lines_from_a_folder_with_a_space(self):
        code, lines, err = run_demo("my project")
        self.assertEqual((code, lines), (0, EXPECTED), err)

    @NEEDS_NODE_TS
    def test_demo_prints_its_three_lines_from_a_folder_with_non_ascii_letters(self):
        for name in ("café-مشروع", "项目"):
            with self.subTest(name):
                code, lines, err = run_demo(name)
                self.assertEqual((code, lines), (0, EXPECTED), err)

    def test_main_check_does_not_compare_a_url_with_a_path_as_text(self):
        with open(TS_PATH, encoding="utf-8") as handle:
            text = handle.read()
        self.assertNotIn("`file://${process.argv[1]}`", text)
        self.assertIn("pathToFileURL", text)


class TypeScriptDemoGuard(unittest.TestCase):
    """Guard (green before the fix): the demo from a plain folder, and no output when the file is imported."""

    @NEEDS_NODE_TS
    def test_demo_prints_its_three_lines_from_a_plain_folder(self):
        code, lines, err = run_demo("plain")
        self.assertEqual((code, lines), (0, EXPECTED), err)

    @NEEDS_NODE_TS
    def test_importing_the_port_prints_nothing(self):
        with tempfile.TemporaryDirectory() as root:
            shutil.copy(TS_PATH, root)
            with open(os.path.join(root, "use.ts"), "w", encoding="utf-8") as handle:
                handle.write('import { ApprovalStore } from "./approval_store.ts";\n'
                             "const store = new ApprovalStore();\n"
                             'const id = store.issue("a", "t", "x", 1);\n'
                             'console.log("used-once:", store.consume(id, "a", "t", "x", 1), '
                             'store.consume(id, "a", "t", "x", 1));\n')
            proc = subprocess.run(["node", "use.ts"], cwd=root, capture_output=True, text=True,
                                  encoding="utf-8", timeout=120)
        self.assertEqual((proc.returncode, proc.stdout.splitlines()), (0, ["used-once: true false"]), proc.stderr)


if __name__ == "__main__":
    unittest.main()
