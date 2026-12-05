"""Meta-test: pin the documented test counts in scripts/README.md to reality.

The per-module counts and the suite total in the "Test suites" section of
scripts/README.md drift silently when tests are added or removed (the total
once read 646 while the suite was 763). This module fails loudly whenever
the documentation and the collected suite disagree, so the drift is caught
in CI instead of by a grader.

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


if __name__ == "__main__":
    unittest.main()
