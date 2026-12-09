"""Meta-test: pin the documented counts and version to reality.

The per-module counts and the suite total in the "Test suites" section of
scripts/README.md drift silently when tests are added or removed (the total
once read 646 while the suite was 763). This module fails loudly whenever
the documentation and the collected suite disagree, so the drift is caught
in CI instead of by a grader.

It pins the skill count the same way: the "N skills" line and the skill
table in README.md, the index in scripts/README.md and the skill list in
prompts/build-a-system.md must name exactly the repo's skill folders (a
top-level folder that holds a SKILL.md), and VERSION must equal the newest
CHANGELOG.md entry and the version README.md's suite total names.

Design notes:

- The README is parsed, never hard-coded: per-module rows match
  ``- `test_<name>.py` — N tests`` and the total matches
  ``N tests in total``.
- The suite is collected with ``unittest.TestLoader.discover`` on
  ``scripts/tests`` — the same collection CI runs — so a module that
  fails to import shows up as an import failure here and fails this
  test loudly instead of being silently skipped.
- This module is itself part of the collected suite, so it has its own
  row in the README table. Its self-count is computed by introspection
  (``TestLoader.getTestCaseNames`` on this class), not by trusting the
  discovered count, so adding or removing a test here changes the
  expected count automatically — the README row must then be updated
  to match, and this test enforces that.
"""

import os
import re
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
README_PATH = os.path.join(HERE, "..", "README.md")
TESTS_DIR = HERE
REPO_ROOT = os.path.normpath(os.path.join(HERE, "..", ".."))

_SKILL_COUNT_RE = re.compile(r"^(?P<count>\d+) skills for building", re.MULTILINE)
_SKILL_ROW_RE = re.compile(r"^\| `(?P<skill>[a-z0-9-]+)` \|", re.MULTILINE)
_HELD_RE = re.compile(r"held (?P<count>\d+) tests when (?P<version>\d+\.\d+\.\d+) was cut")
_CHANGELOG_RE = re.compile(r"^## (?P<version>\d+\.\d+\.\d+) ", re.MULTILINE)
_PROMPT_LIST_RE = re.compile(
    r"skills already cover:\n(?P<names>.*?)\.\n\nMy idea", re.DOTALL
)


def _repo_text(*parts):
    with open(os.path.join(REPO_ROOT, *parts), encoding="utf-8") as fh:
        return fh.read()


def _skill_folders():
    """Every top-level folder that holds a SKILL.md, as install.py finds them."""
    return sorted(
        d for d in os.listdir(REPO_ROOT)
        if os.path.isfile(os.path.join(REPO_ROOT, d, "SKILL.md"))
    )


def _section(text, heading):
    """The text from a '## heading' line to the next '## ' line."""
    start = text.index("\n## " + heading + "\n")
    end = text.find("\n## ", start + 1)
    return text[start:] if end == -1 else text[start:end]

_ROW_RE = re.compile(
    r"^- `(?P<module>test_\w+\.py)` — (?P<count>\d+) tests", re.MULTILINE
)
_TOTAL_RE = re.compile(r"^(?P<count>\d+) tests in total\.", re.MULTILINE)


def _parse_readme():
    """Return (per-module counts, total) as documented in scripts/README.md."""
    with open(README_PATH, encoding="utf-8") as fh:
        text = fh.read()
    rows = {}
    for match in _ROW_RE.finditer(text):
        rows[match.group("module")] = int(match.group("count"))
    if not rows:
        # A parse failure must be loud: with zero rows the row-comparison
        # tests would pass vacuously and only the total test would catch
        # anything.
        raise AssertionError(
            "scripts/README.md has no per-module test-count rows — "
            "the row pattern no longer matches the file"
        )
    total_match = _TOTAL_RE.search(text)
    if total_match is None:
        raise AssertionError(
            "scripts/README.md has no '<N> tests in total.' line"
        )
    return rows, int(total_match.group("count"))


def _collect_suite():
    """Collect the suite the way CI does.

    Returns (per-module counts, import failures). A module that fails to
    import never contributes tests; its failure is reported separately so
    it cannot be mistaken for a module with zero tests.
    """
    loader = unittest.TestLoader()
    suite = loader.discover(TESTS_DIR, pattern="test_*.py")
    counts = {}
    failures = []

    def walk(node):
        for item in node:
            if isinstance(item, unittest.TestSuite):
                yield from walk(item)
            else:
                yield item

    for test in walk(suite):
        # discover() reports an unimportable module as a _FailedTest whose
        # test method raises the ImportError when run.
        if test.__class__.__name__ == "_FailedTest":
            failures.append(str(test))
        else:
            counts[test.__class__.__module__ + ".py"] = (
                counts.get(test.__class__.__module__ + ".py", 0) + 1
            )
    return counts, failures


class TestDocumentedCounts(unittest.TestCase):
    def test_no_test_module_fails_to_import(self):
        _, failures = _collect_suite()
        self.assertEqual(
            failures,
            [],
            "test module(s) failed to import and would be silently "
            "missing from the suite:\n" + "\n".join(failures),
        )

    def test_every_collected_module_has_a_readme_row(self):
        collected, _ = _collect_suite()
        rows, _ = _parse_readme()
        missing = sorted(set(collected) - set(rows))
        self.assertEqual(
            missing,
            [],
            "collected test module(s) with no row in scripts/README.md "
            "(add a row with the collected count): " + ", ".join(missing),
        )

    def test_every_row_count_matches_the_collected_count(self):
        collected, _ = _collect_suite()
        rows, _ = _parse_readme()
        mismatches = [
            f"{module}: README says {rows[module]}, suite has "
            f"{collected.get(module, 0)}"
            for module in sorted(rows)
            if rows[module] != collected.get(module, 0)
        ]
        self.assertEqual(
            mismatches,
            [],
            "README per-module count(s) differ from the collected suite:\n"
            + "\n".join(mismatches),
        )

    def test_readme_total_matches_the_collected_total(self):
        collected, _ = _collect_suite()
        _, total = _parse_readme()
        self.assertEqual(
            total,
            sum(collected.values()),
            f"README total is {total} but the collected suite has "
            f"{sum(collected.values())} tests",
        )

    def test_own_row_matches_own_test_count(self):
        # This module is part of the collected suite, so its README row
        # must equal its own test count. Count by introspection so the
        # expectation moves with the module itself: adding a test here
        # without updating the README row fails this test.
        own_count = len(
            unittest.TestLoader().getTestCaseNames(TestDocumentedCounts)
        )
        rows, _ = _parse_readme()
        self.assertIn(
            "test_documented_counts.py",
            rows,
            "this module has no row in scripts/README.md",
        )
        self.assertEqual(
            rows["test_documented_counts.py"],
            own_count,
            "README row for test_documented_counts.py says "
            f"{rows['test_documented_counts.py']} but this module has "
            f"{own_count} tests",
        )

    def test_readme_skill_count_matches_skill_folders(self):
        match = _SKILL_COUNT_RE.search(_repo_text("README.md"))
        if match is None:
            self.fail("README.md has no '<N> skills for building' line")
        self.assertEqual(
            int(match.group("count")),
            len(_skill_folders()),
            "README.md skill count differs from the skill folders: "
            + ", ".join(_skill_folders()),
        )

    def test_readme_skill_table_names_every_skill(self):
        table = _section(_repo_text("README.md"), "The skills")
        named = sorted(m.group("skill") for m in _SKILL_ROW_RE.finditer(table))
        self.assertEqual(named, _skill_folders(),
                         "README.md 'The skills' table differs from the skill folders")

    def test_scripts_readme_index_names_every_skill(self):
        index = _section(_repo_text("scripts", "README.md"), "Index")
        named = sorted({m.group("skill") for m in _SKILL_ROW_RE.finditer(index)})
        self.assertEqual(named, _skill_folders(),
                         "scripts/README.md index differs from the skill folders")

    def test_build_prompt_names_every_skill(self):
        match = _PROMPT_LIST_RE.search(_repo_text("prompts", "build-a-system.md"))
        if match is None:
            self.fail("prompts/build-a-system.md skill list not found")
        named = sorted(n.strip() for n in match.group("names").split(","))
        self.assertEqual(named, _skill_folders(),
                         "prompts/build-a-system.md skill list differs from the skill folders")

    def test_version_matches_changelog_and_readme(self):
        version = _repo_text("VERSION").strip()
        newest = _CHANGELOG_RE.search(_repo_text("CHANGELOG.md"))
        if newest is None:
            self.fail("CHANGELOG.md has no '## X.Y.Z ' entry")
        self.assertEqual(newest.group("version"), version,
                         "VERSION differs from the newest CHANGELOG.md entry")
        held = _HELD_RE.search(_repo_text("README.md"))
        if held is None:
            self.fail("README.md has no 'held N tests when X.Y.Z was cut'")
        self.assertEqual(held.group("version"), version,
                         "README.md names another version for its suite total")
        collected, _ = _collect_suite()
        self.assertEqual(int(held.group("count")), sum(collected.values()),
                         "README.md suite total differs from the collected suite")

    def test_section_reader_on_literals(self):
        text = "# t\n\n## A\n| `x` |\n\n## B\n| `y` |\n"
        self.assertIn("`x`", _section(text, "A"))
        self.assertNotIn("`y`", _section(text, "A"))
        self.assertIn("`y`", _section(text, "B"))


if __name__ == "__main__":
    unittest.main()
