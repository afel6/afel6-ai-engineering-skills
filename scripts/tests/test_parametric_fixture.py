"""Tests for parametric-knowledge/trial-fixture.json.

Run from the repo root:

    python3 -m unittest discover -s scripts/tests -v

The fixture is the reproducible form of the trial in
parametric-knowledge/SKILL.md: eight triples from a small clinic graph
and one update that replaces a single triple. The tests prove the
fixture's own arithmetic: replacing one of eight triples leaves seven
unchanged, one replaced, and the new triple present — and the total
stays eight.
"""

import json
import os
import unittest

FIXTURE = os.path.join(
    os.path.dirname(__file__), "..", "..",
    "parametric-knowledge", "trial-fixture.json",
)
FIXTURE = os.path.normpath(FIXTURE)


def load_fixture():
    with open(FIXTURE) as f:
        return json.load(f)


def apply_update(fixture):
    triples = [tuple(t) for t in fixture["triples"]]
    remove = tuple(fixture["update"]["remove"])
    add = tuple(fixture["update"]["add"])
    assert remove in triples
    return [add if t == remove else t for t in triples]


class TestParametricFixture(unittest.TestCase):
    def test_eight_triples_to_start(self):
        self.assertEqual(len(load_fixture()["triples"]), 8)

    def test_update_replaces_one_leaves_seven(self):
        fixture = load_fixture()
        before = [tuple(t) for t in fixture["triples"]]
        after = apply_update(fixture)
        self.assertEqual(len(after), 8)
        unchanged = [t for t in before if t in after]
        self.assertEqual(len(unchanged), 7)
        self.assertIn(tuple(fixture["update"]["add"]), after)
        self.assertNotIn(tuple(fixture["update"]["remove"]), after)

    def test_after_matches_expected(self):
        fixture = load_fixture()
        after = apply_update(fixture)
        expected = [tuple(t) for t in fixture["expected_after"]]
        self.assertEqual(after, expected)


if __name__ == "__main__":
    unittest.main()
