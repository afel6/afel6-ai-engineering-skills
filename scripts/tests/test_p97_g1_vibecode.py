"""Grader G1 regression tests for audit-vibecode.py.

- VIB-17 reads document.cookie = "session=..." as the docs say (it used to flag none).
- VIB-15 treats a class as development-only by its name's words, not by a substring
  (DeviceSyncConfig is not a development class).
Run from the repo root: python -m unittest scripts/tests/test_p97_g1_vibecode.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
SCRIPT = os.path.join(REPO, "scripts", "audit-vibecode.py")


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
        return proc.returncode, [f["id"] for f in json.loads(proc.stdout)["findings"]]
    finally:
        shutil.rmtree(root, ignore_errors=True)


class DocumentCookie(unittest.TestCase):
    def test_doc_form_verbatim_is_flagged(self):
        rc, ids = scan({"web/a.js": 'document.cookie = "session=abc";\n'})
        self.assertIn("VIB-17", ids)
        self.assertEqual(rc, 1)

    def test_concatenated_and_template_forms_are_flagged(self):
        for line in ("document.cookie = 'session=' + t + '; path=/';",
                     "document.cookie = `auth=${t}; path=/`;",
                     "window.document.cookie='sid='+t;"):
            with self.subTest(line=line):
                rc, ids = scan({"web/a.js": "export function k(t) {\n  %s\n}\n" % line})
                self.assertIn("VIB-17", ids)

    def test_non_session_cookies_pass(self):
        rc, ids = scan({"web/a.js": "document.cookie = 'consent=1; path=/';\n"
                                    "document.cookie = 'csrftoken=' + t;\n"
                                    "document.cookie = `theme=${mode}`;\n"
                                    "if (document.cookie == 'session=x') {}\n"})
        self.assertNotIn("VIB-17", ids)
        self.assertEqual(rc, 0)


class DevClassByWord(unittest.TestCase):
    def test_device_config_debug_is_flagged(self):
        rc, ids = scan({"api/config.py": "class DeviceSyncConfig:\n    DEBUG = True\n"})
        self.assertIn("VIB-15", ids)

    def test_words_that_only_contain_dev_local_test_are_not_dev(self):
        for name in ("DeviceConfig", "LocaleSettings", "ContestConfig", "AttestationSettings"):
            with self.subTest(name=name):
                rc, ids = scan({"api/config.py": "class %s:\n    DEBUG = True\n" % name})
                self.assertIn("VIB-15", ids)

    def test_development_classes_still_pass(self):
        for name in ("DevelopmentConfig", "DevConfig", "LocalSettings", "TestingConfig", "TestConfig",
                     "Dev_Settings", "LOCAL_CONFIG", "LocalDevSettings"):
            with self.subTest(name=name):
                rc, ids = scan({"api/config.py": "class %s:\n    DEBUG = True\n" % name})
                self.assertNotIn("VIB-15", ids)

    def test_session_cookie_setting_in_device_class_is_flagged(self):
        rc, ids = scan({"api/config.py": "class DeviceSettings:\n    SESSION_COOKIE_SECURE = False\n"})
        self.assertIn("VIB-17", ids)


if __name__ == "__main__":
    unittest.main()
