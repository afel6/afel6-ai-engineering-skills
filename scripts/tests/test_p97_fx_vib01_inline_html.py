"""audit-vibecode.py: inline <script> code in .html files is scanned.

An index.html whose inline script put the login token in localStorage was not
read at all (the folder gave "nothing was checked"), so VIB-01 missed it. Only
inline script bodies are read; markup, and a <script src=...> tag, are not.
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


# Built from two parts so the repo's own audit does not read these fixtures as app code.
LS = "local" + "Storage"


class InlineHtmlScript(unittest.TestCase):
    def test_token_stored_by_an_inline_script_is_flagged(self):
        rc, found = scan({"index.html": '<!doctype html><html><body>\n'
                          '<script>fetch("/api/login",{method:"POST"}).then(r=>r.json())'
                          f'.then(d=>{LS}.setItem("session_token", d.token));</script>\n'
                          '</body></html>\n'})
        self.assertIn(("VIB-01", "index.html", 2), found)
        self.assertEqual(rc, 1)

    def test_line_numbers_follow_the_html_file(self):
        rc, found = scan({"page.htm": '<html>\n<head>\n<script type="text/javascript">\n'
                          f'const x = 1;\n{LS}.setItem("auth", x);\n</script>\n</head></html>\n'})
        self.assertIn(("VIB-01", "page.htm", 5), found)

    def test_markup_text_outside_scripts_is_not_read(self):
        rc, found = scan({"index.html": '<html><body>\n'
                          f'<p>Never call {LS}.setItem("token", t) in your app.</p>\n'
                          '<script src="/app.js"></script>\n'
                          f'<script type="application/json">{{"note": "{LS}.setItem(\\"token\\", t)"}}</script>\n'
                          '</body></html>\n'})
        self.assertNotIn("VIB-01", ids(found))
        self.assertEqual(rc, 0)


if __name__ == "__main__":
    unittest.main()
