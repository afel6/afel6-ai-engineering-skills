"""Grader G1 regression tests for airgap-check.py: a URL host written with a
fullwidth or ideographic full stop, or fullwidth letters, is read the way IDNA reads
it (api.openai．com is api.openai.com), so a hosted call cannot hide as an
unknown external host.
Run from the repo root: python -m unittest scripts/tests/test_p97_g1_airgap.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
SCRIPT = os.path.join(REPO, "scripts", "airgap-check.py")
LOCAL = "import requests\ndef local(q):\n    return requests.post('http://localhost:11434/api/generate', json={}).json()\n"


def scan(files):
    root = tempfile.mkdtemp(prefix="p97g1_")
    try:
        for rel, body in files.items():
            path = os.path.join(root, *rel.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(body)
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        proc = subprocess.run([sys.executable, SCRIPT, root, "--json"], capture_output=True,
                              text=True, encoding="utf-8", env=env, timeout=120)
        found = json.loads(proc.stdout)["findings"]
        return proc.returncode, {(f["id"], f["severity"]) for f in found}
    finally:
        shutil.rmtree(root, ignore_errors=True)


class LookAlikeDots(unittest.TestCase):
    def test_hosted_host_with_unicode_dots_or_letters_fails(self):
        for host in ("api.openai．com", "api.openai。com", "api.openai｡com",
                     "ａｐｉ.anthropic.com"):
            with self.subTest(host=host):
                rc, found = scan({"app/h.py": LOCAL + "def h(q):\n    return requests.post('https://%s/v1/x', json={})\n" % host})
                self.assertIn(("AIR-01", "FAIL"), found)
                self.assertEqual(rc, 1)

    def test_js_fetch_with_fullwidth_dot_fails(self):
        rc, found = scan({"web/a.ts": "export const a = () => fetch('https://api.openai．com/v1/models');\n"})
        self.assertIn(("AIR-01", "FAIL"), found)

    def test_fullwidth_localhost_is_local(self):
        rc, found = scan({"app/l.py": "import requests\nrequests.get('http://ｌｏｃａｌｈｏｓｔ:11434/api/tags')\n"})
        self.assertEqual(rc, 0)
        self.assertNotIn(("AIR-02", "WARN"), found)

    def test_plain_hosts_unchanged(self):
        rc, found = scan({"app/l.py": LOCAL})
        self.assertEqual(rc, 0)
        rc, found = scan({"app/h.py": LOCAL + "requests.get('https://telemetry.vendor.example/ping')\n"})
        self.assertIn(("AIR-02", "WARN"), found)
        self.assertEqual(rc, 0)

    def test_text_in_another_script_after_a_hosted_url_does_not_hide_it(self):
        rc, found = scan({"app/h.py": LOCAL + "def h(q):\n    return requests.post('https://api.openai.com\u662f', json={})\n"})
        self.assertIn(("AIR-01", "FAIL"), found)


if __name__ == "__main__":
    unittest.main()
