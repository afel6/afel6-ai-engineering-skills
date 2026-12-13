"""Docs that match the code, licences that are stated, and a help text the install can honour.

Three faults the 0.27.0 tree carried:

- the vibecode-security notes named a check id the audit script does not have
  and said `--help` lists the checks;
- two repositories and two packages a skill points at had no stated licence
  in SOURCES.md or THIRD_PARTY_NOTICES.md;
- two scripts' `--help` named scripts/waivers.example.json, which the
  installed skill did not carry.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPTS = os.path.join(REPO_ROOT, "scripts")
WAIVERS = "scripts/waivers.example.json"


def read(*parts):
    with open(os.path.join(REPO_ROOT, *parts), encoding="utf-8") as handle:
        return handle.read()


def run(*argv):
    return subprocess.run([sys.executable] + list(argv), capture_output=True, timeout=300)


def out(proc):
    return (proc.stdout + proc.stderr).decode("utf-8", "replace")


class AuditDocCheckIdsTest(unittest.TestCase):
    """What the vibecode-security docs say about the audit's checks is true of the script."""

    def setUp(self):
        self.script_ids = set(re.findall(r"VIB-\d\d", read("scripts", "audit-vibecode.py")))
        self.docs = {}
        for folder, _dirs, files in os.walk(os.path.join(REPO_ROOT, "vibecode-security")):
            for name in files:
                if name.endswith(".md"):
                    rel = os.path.relpath(os.path.join(folder, name), REPO_ROOT).replace(os.sep, "/")
                    self.docs[rel] = read(rel)

    def test_the_script_still_has_no_check_eleven(self):
        # If VIB-11 is ever added, the doc sentence that says there is none must go.
        self.assertNotIn("VIB-11", self.script_ids)

    def test_no_doc_names_a_check_id_range_with_a_hole(self):
        for rel, text in sorted(self.docs.items()):
            for first, last in re.findall(r"VIB-(\d\d) (?:to|through|-|–) VIB-(\d\d)", text):
                for number in range(int(first), int(last) + 1):
                    with self.subTest(doc=rel, check="VIB-%02d" % number):
                        self.assertIn("VIB-%02d" % number, self.script_ids,
                                      "the doc's range covers a check the script does not have")

    def test_no_doc_names_a_single_check_id_the_script_lacks(self):
        for rel, text in sorted(self.docs.items()):
            for found in sorted(set(re.findall(r"VIB-\d\d", text))):
                if re.search(r"\bno %s\b" % found, text):
                    continue  # "there is no VIB-11" is a true statement
                with self.subTest(doc=rel, check=found):
                    self.assertIn(found, self.script_ids)

    def test_a_doc_that_says_help_lists_the_checks_is_right(self):
        proc = run(os.path.join(SCRIPTS, "audit-vibecode.py"), "--help")
        self.assertEqual(proc.returncode, 0, out(proc))
        help_ids = set(re.findall(r"VIB-\d\d", out(proc)))
        for rel, text in sorted(self.docs.items()):
            if re.search(r"--help`?(?: and docstring)? lists? every check", text):
                with self.subTest(doc=rel):
                    self.assertEqual(help_ids, self.script_ids,
                                     "the doc says --help lists every check; it does not")


class LicenceEntriesTest(unittest.TestCase):
    """A repository or package a skill points at has an entry that states its licence."""

    def entries(self, name):
        text = read("SOURCES.md") + "\n" + read("THIRD_PARTY_NOTICES.md")
        blocks = re.split(r"\n(?=- \*\*|## )", text)
        return [block for block in blocks if name.lower() in block.lower()]

    def test_the_checker_finds_no_missing_or_unstated_licence(self):
        proc = run(os.path.join(SCRIPTS, "skill-build-check.py"), "--repo", REPO_ROOT, "--all",
                   "--only", "SBC-11", "--json", "--no-run")
        report = json.loads(proc.stdout.decode("utf-8"))
        failed = [(f["file"], f["line"], f["message"]) for f in report["findings"] if f["severity"] == "FAIL"]
        self.assertEqual(failed, [])

    def test_each_cited_repository_and_package_states_a_licence(self):
        wanted = {
            "microsoft/HarnessMinusMinus": "Apache",
            "YuhuaJiang2002/HarnessMM": "Apache",
            "@anthropic-ai/sandbox-runtime": "Apache",
            "playwright": "Apache",
        }
        for name, licence in sorted(wanted.items()):
            with self.subTest(name=name):
                found = self.entries(name)
                self.assertTrue(found, "no SOURCES.md or THIRD_PARTY_NOTICES.md entry names it")
                self.assertTrue(any(licence in block for block in found),
                                "no entry that names it states its licence")

    def test_no_recommended_source_is_recorded_without_a_licence_and_still_installed(self):
        # A package entry must never say NOASSERTION or "no licence".
        for name in ("@anthropic-ai/sandbox-runtime", "playwright"):
            for block in self.entries(name):
                with self.subTest(name=name):
                    self.assertIsNone(re.search(r"NOASSERTION|\bno licen[cs]e\b|\bunlicensed\b", block, re.I))


class WaiversExampleInstallTest(unittest.TestCase):
    """A script whose --help names the waivers example gets that file in its installed skill."""

    SKILLS = {
        "vibecode-security": ("audit-vibecode.py", WAIVERS),
        "safe-deployment": ("deploy-check.py", WAIVERS),
        # Since 0.27.2 db-check names a DB-02 example of its own.
        "database-design": ("db-check.py", "scripts/db-waivers.example.json"),
    }

    @classmethod
    def setUpClass(cls):
        cls.target = tempfile.mkdtemp(prefix="r5_waivers_")
        cls.proc = run(os.path.join(REPO_ROOT, "install.py"), "--target", cls.target,
                       "--skills", ",".join(sorted(cls.SKILLS)))

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.target, True)

    def test_install_worked(self):
        self.assertEqual(self.proc.returncode, 0, out(self.proc))

    def test_help_names_the_example_and_the_installed_skill_has_it(self):
        for skill, (script, named) in sorted(self.SKILLS.items()):
            with self.subTest(skill=skill):
                installed = os.path.join(self.target, skill, "scripts", script)
                proc = run(installed, "--help")
                self.assertEqual(proc.returncode, 0, out(proc))
                self.assertIn(named, " ".join(out(proc).split()))
                example = os.path.join(self.target, skill, *named.split("/"))
                self.assertTrue(os.path.isfile(example), "--help names %s; the installed skill lacks it" % named)
                with open(example, encoding="utf-8") as handle:
                    self.assertIn("waivers", json.load(handle))

    def test_the_checker_finds_no_help_text_the_install_cannot_honour(self):
        proc = run(os.path.join(SCRIPTS, "skill-build-check.py"), "--repo", REPO_ROOT, "--all",
                   "--only", "SBC-12", "--json")
        report = json.loads(proc.stdout.decode("utf-8"))
        named = [(f["file"], f["message"]) for f in report["findings"]
                 if f["severity"] == "FAIL" and "waivers.example.json" in f["message"]]
        self.assertEqual(named, [])


if __name__ == "__main__":
    unittest.main()
