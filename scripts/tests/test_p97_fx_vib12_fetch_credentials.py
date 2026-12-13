"""audit-vibecode.py VIB-12: fetch credentials modes are not secrets.

fetch(p, { method: "GET", credentials: "same-origin",\n headers: {} }) was
reported as a hardcoded secret assigned across lines: the key name holds
"credential" and the statement spans lines. The values "same-origin",
"include" and "omit" are the fetch credentials modes, not secrets.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parent.parent / "audit-vibecode.py"


def scan(files):
    """Write {relative path: text} to a temp folder, run the audit with --json,
    return (exit code, [(id, file, line)])."""
    root = Path(tempfile.mkdtemp(prefix="p97fx_"))
    try:
        for rel, body in files.items():
            path = root.joinpath(*rel.split("/"))
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(body, encoding="utf-8")
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        proc = subprocess.run([sys.executable, str(SCRIPT), str(root), "--json"], capture_output=True,
                              text=True, encoding="utf-8", env=env, timeout=120)
        data = json.loads(proc.stdout)
        return proc.returncode, [(f["id"], f.get("file"), f.get("line")) for f in data["findings"]]
    finally:
        shutil.rmtree(root, ignore_errors=True)


def ids(found):
    return [cid for cid, _, _ in found]


class FetchCredentialsMode(unittest.TestCase):
    def test_modes_are_not_flagged(self):
        for mode in ("same-origin", "include", "omit"):
            with self.subTest(mode=mode):
                rc, found = scan({"app.js": 'async function get(p) {\n'
                                  f'  const res = await fetch(p, {{ method: "GET", credentials: "{mode}",\n'
                                  '    headers: {} });\n  return res.json();\n}\n'})
                self.assertNotIn("VIB-12", ids(found))
                self.assertEqual(rc, 0, found)

    def test_template_literal_mode_is_not_flagged(self):
        rc, found = scan({"app.js": 'fetch(u, { credentials: `same-origin` });\n'})
        self.assertNotIn("VIB-12", ids(found))

    def test_a_real_secret_under_a_credentials_key_is_still_flagged(self):
        rc, found = scan({"app.js": 'const cfg = { credentials: "sk_live_" +\n'
                          '  "Zq81mXvP0aLw3RtY" };\n'})
        self.assertIn("VIB-12", ids(found))


if __name__ == "__main__":
    unittest.main()
