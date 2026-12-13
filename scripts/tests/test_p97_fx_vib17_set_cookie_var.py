"""audit-vibecode.py VIB-17: a Set-Cookie value built in a variable is read.

self.send_header("Set-Cookie", f"sid={tok}; Path=/") was flagged, but the
same cookie built first in a variable (cookie = f"sid={tok}; ...") and then
sent with self.send_header("Set-Cookie", cookie) was missed.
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


def handler(body):
    return ("from http.server import BaseHTTPRequestHandler\n"
            "class H(BaseHTTPRequestHandler):\n"
            "    def ok(self, tok):\n" + body)


class SetCookieVariable(unittest.TestCase):
    def test_fstring_variable_without_flags_is_flagged(self):
        rc, found = scan({"srv.py": handler(
            '        cookie = f"sid={tok}; Path=/; Max-Age=28800"\n'
            '        self.send_response(200)\n'
            '        self.send_header("Set-Cookie", cookie)\n'
            '        self.end_headers()\n')})
        self.assertIn(("VIB-17", "srv.py", 6), found)
        self.assertEqual(rc, 1)

    def test_variable_with_both_flags_is_not_flagged(self):
        rc, found = scan({"srv.py": handler(
            '        cookie = f"sid={tok}; Path=/; HttpOnly; Secure; SameSite=Lax"\n'
            '        self.send_header("Set-Cookie", cookie)\n')})
        self.assertNotIn("VIB-17", ids(found))

    def test_variable_holding_a_csrf_cookie_is_not_flagged(self):
        rc, found = scan({"srv.py": handler(
            '        cookie = f"csrftoken={tok}; Path=/"\n'
            '        self.send_header("Set-Cookie", cookie)\n')})
        self.assertNotIn("VIB-17", ids(found))

    def test_variable_from_another_function_is_not_read(self):
        rc, found = scan({"srv.py": handler(
            '        self.send_header("Set-Cookie", cookie)\n'
            '    def other(self, tok):\n'
            '        cookie = f"sid={tok}; Path=/"\n'
            '        return cookie\n')})
        self.assertNotIn("VIB-17", ids(found))


if __name__ == "__main__":
    unittest.main()
