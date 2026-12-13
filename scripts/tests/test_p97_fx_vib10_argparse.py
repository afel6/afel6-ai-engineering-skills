"""audit-vibecode.py VIB-10: a bind-all default given through argparse is flagged.

ap.add_argument("--host", default="0.0.0.0") then serving on a.host bound
every interface, but VIB-10 passed: the default was not read as a bind.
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


SERVER_TAIL = ('a = ap.parse_args()\n'
               'ThreadingHTTPServer((a.host, 8765), BaseHTTPRequestHandler).serve_forever()\n')
HEAD = ('import argparse\nfrom http.server import ThreadingHTTPServer, BaseHTTPRequestHandler\n'
        'ap = argparse.ArgumentParser()\n')


class ArgparseDefault(unittest.TestCase):
    def test_host_default_all_interfaces_is_flagged(self):
        rc, found = scan({"srv.py": HEAD + 'ap.add_argument("--host", default="0.0.0.0")\n' + SERVER_TAIL})
        self.assertIn(("VIB-10", "srv.py", 4), found)

    def test_bind_option_with_other_arguments_is_flagged(self):
        rc, found = scan({"srv.py": HEAD + "ap.add_argument('-b', '--bind', type=str, default='0.0.0.0', help='x')\n"
                          + SERVER_TAIL})
        self.assertIn(("VIB-10", "srv.py", 4), found)

    def test_loopback_default_is_not_flagged(self):
        rc, found = scan({"srv.py": HEAD + 'ap.add_argument("--host", default="127.0.0.1")\n' + SERVER_TAIL})
        self.assertNotIn("VIB-10", ids(found))

    def test_allowlist_option_is_not_flagged(self):
        rc, found = scan({"srv.py": HEAD + 'ap.add_argument("--allowed-hosts", default="0.0.0.0")\n' + SERVER_TAIL})
        self.assertNotIn("VIB-10", ids(found))


if __name__ == "__main__":
    unittest.main()
