"""Tests that examples/real-world-testing/wcag-deslop-check.mjs runs when node
starts it, wherever the file sits, and runs nothing when it is imported.

Skipped when node is not on PATH. Started with no page, the script prints its
usage line and exits 2 (no Playwright needed): from the repo, from a copy
install.py made, from a folder whose name needs URL escaping, and through a
linked folder. Run from the repo root:

    python -m unittest discover -s scripts/tests -p "test_wcag_deslop_check.py" -v
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import script_runs  # noqa: E402
from test_install import run_installer  # noqa: E402

NODE = shutil.which("node")
REPO = Path(__file__).resolve().parents[2]
SCRIPT_REL = Path("examples", "real-world-testing", "wcag-deslop-check.mjs")
USAGE = "usage: node wcag-deslop-check.mjs <url> [--json]"
USAGE_EXIT = 2


def run_node(*args):
    return subprocess.run([NODE, *map(str, args)], capture_output=True, text=True,
                          encoding="utf-8", timeout=script_runs.RUN_TIMEOUT_SECONDS)


def link_folder(target, link):
    """A symbolic link to target, or a junction where Windows refuses links."""
    try:
        os.symlink(target, link, target_is_directory=True)
    except OSError:
        if os.name != "nt":
            raise
        import _winapi
        _winapi.CreateJunction(str(target), str(link))


@unittest.skipIf(NODE is None, "node is not on PATH")
class TestStartedByNode(unittest.TestCase):
    def tmp(self):
        path = Path(tempfile.mkdtemp(prefix="wcag-entry-"))
        self.addCleanup(shutil.rmtree, str(path), True)
        return path

    def copy_into(self, folder):
        folder.mkdir()
        shutil.copy(REPO / SCRIPT_REL, folder)
        return folder / SCRIPT_REL.name

    def assert_usage(self, script):
        proc = run_node(script)
        self.assertEqual((proc.returncode, proc.stdout, proc.stderr.strip()),
                         (USAGE_EXIT, "", USAGE))

    def test_repo_copy_prints_usage(self):
        self.assert_usage(REPO / SCRIPT_REL)

    def test_installed_copy_prints_usage(self):
        root = self.tmp()
        target = root / "skills"
        code, out, err = run_installer(
            REPO, ["--agent", "dir", "--target", str(target),
                   "--skills", "real-world-testing"], root, root)
        self.assertEqual(code, 0, out + err)
        self.assert_usage(target / "real-world-testing" / SCRIPT_REL)

    def test_folder_name_needing_url_escapes_prints_usage(self):
        self.assert_usage(self.copy_into(self.tmp() / "a b#%c"))

    def test_linked_folder_prints_usage(self):
        root = self.tmp()
        self.copy_into(root / "real")
        link_folder(root / "real", root / "link")
        self.assert_usage(root / "link" / SCRIPT_REL.name)

    def test_import_runs_nothing(self):
        url = (REPO / SCRIPT_REL).as_uri()
        code = "import(%s).then((m) => console.log(typeof m.isPurpleGradient));" % json.dumps(url)
        for extra in ([], ["not-a-file"]):
            with self.subTest(extra=extra):
                proc = run_node("--input-type=module", "-e", code, *extra)
                self.assertEqual((proc.returncode, proc.stdout, proc.stderr),
                                 (0, "function\n", ""))


if __name__ == "__main__":
    unittest.main()
