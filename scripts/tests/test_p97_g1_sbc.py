"""Grader G1 regression test for skill-build-check.py SBC-12: the skill says a doc
command must never run a repo script by a path that lacks ${CLAUDE_SKILL_DIR}/. A
plain `python scripts/x.py` fails even when another line names the same file with the
prefix (install.py then copies it, but the plain path still does not reach it from the
user's folder).
Run from the repo root: python -m unittest scripts/tests/test_p97_g1_sbc.py
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
SCRIPT = os.path.join(REPO, "scripts", "skill-build-check.py")
MD = ('---\nname: shelf-life-check\ndescription: "Check a batch record. Use before release."\n---\n\n'
      '# Shelf Life Check\n\nRun `python "${CLAUDE_SKILL_DIR}/scripts/shelf-life-check.py" batch.json`.\n')
YAML = ('name: "shelf-life-check"\ntitle: "Shelf Life Check"\ndescription: "Check a batch record. Use before release."\n'
        'category: "Work and knowledge"\ninclude_in_prompt: true\n')
PY = 'import sys\nprint("ok")\nsys.exit(0)\n'


def check(md):
    root = tempfile.mkdtemp(prefix="p97g1_")
    try:
        files = {"shelf-life-check/SKILL.md": md, "shelf-life-check/skill.yaml": YAML,
                 "scripts/shelf-life-check.py": PY, "SOURCES.md": "# Sources\n"}
        for rel, body in files.items():
            path = os.path.join(root, *rel.split("/"))
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(body)
        env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
        proc = subprocess.run([sys.executable, SCRIPT, os.path.join(root, "shelf-life-check"), "--repo", root,
                               "--only", "SBC-12", "--no-run", "--json"], capture_output=True, text=True,
                              encoding="utf-8", env=env, timeout=300)
        data = json.loads(proc.stdout)
        return proc.returncode, [f for f in data["findings"] if f.get("severity") == "FAIL"]
    finally:
        shutil.rmtree(root, ignore_errors=True)


class PlainRun(unittest.TestCase):
    def test_plain_run_fails_even_when_the_file_is_named_with_the_prefix(self):
        rc, fails = check(MD + "\nOr run `python scripts/shelf-life-check.py batch.json`.\n")
        self.assertEqual(rc, 1)
        self.assertTrue(any("scripts/shelf-life-check.py" in json.dumps(f) for f in fails))

    def test_prefixed_run_alone_passes(self):
        rc, fails = check(MD)
        self.assertEqual(rc, 0)
        self.assertEqual(fails, [])


if __name__ == "__main__":
    unittest.main()
