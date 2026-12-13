"""Unittest wrapper for the Node MCP Code Mode bridge (scripts/codemode.mjs).

Runs scripts/tests/codemode.test.mjs via `node --test` (skipped only if node
is absent from PATH) and verifies scripts/mcp-schema-check.py exits 0 on the
generated ./servers/ catalogue.
"""

import os
import shutil
import subprocess
import sys
import unittest

REPO_ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", ".."))
NODE_TEST_FILE = os.path.join(REPO_ROOT, "scripts", "tests", "codemode.test.mjs")
SCHEMA_CHECK = os.path.join(REPO_ROOT, "scripts", "mcp-schema-check.py")


class CodemodeBridgeTest(unittest.TestCase):
    @unittest.skipUnless(shutil.which("node"), "node is not on PATH")
    def test_node_bridge_suite(self):
        proc = subprocess.run(
            ["node", "--test", NODE_TEST_FILE],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            # With srt installed the suite also runs its srt tests (14, 24, 112 to 114) and
            # took about 50 s on the machine of the max test; 60 s left no room.
            timeout=300,
        )
        self.assertEqual(
            proc.returncode,
            0,
            f"node --test failed (rc={proc.returncode}):\n{proc.stdout}\n{proc.stderr}",
        )

    def test_servers_catalogue_passes_schema_checker(self):
        proc = subprocess.run(
            [sys.executable, SCHEMA_CHECK, REPO_ROOT],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            timeout=30,
        )
        self.assertEqual(
            proc.returncode,
            0,
            f"mcp-schema-check.py failed (rc={proc.returncode}):\n{proc.stdout}\n{proc.stderr}",
        )


if __name__ == "__main__":
    unittest.main()
