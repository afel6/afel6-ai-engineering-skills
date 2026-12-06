"""Tests for memory-vs-rag-research/trial-fixture.json.

Run from the repo root:

    python3 -m unittest discover -s scripts/tests -v

The fixture is the reproducible form of the trial in
memory-vs-rag-research/references/atlaskv.md: eight triples from a small clinic graph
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
    "memory-vs-rag-research", "trial-fixture.json",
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


def encode_snapshot(triples):
    """Stub encoder: one encoded entry per triple, keyed by the full
    triple itself — two triples sharing a subject and a predicate
    (Clinic C stocks both Cardionex and Amoxil) are two entries, not
    one. A stand-in for a real encoder — it proves the pipeline
    (update -> encode -> answer), not the behaviour of any real
    model."""
    return {t: "entry:" + "|".join(t) for t in triples}


def reencode_changed(snapshot, remove, add):
    """Re-encode only the changed entries: drop the removed triple's
    entry and add the new triple's entry, leaving the rest untouched."""
    updated = dict(snapshot)
    del updated[remove]
    updated[add] = "entry:" + "|".join(add)
    return updated


def which_clinic_stocks(snapshot, drug):
    """Answer 'Which clinic stocks <drug>?' from the encoded snapshot."""
    return sorted(s for (s, p, o) in snapshot if p == "stocks" and o == drug)


def where_is(snapshot, place):
    """Answer 'Where is <place>?' from the encoded snapshot."""
    for (s, p, o) in snapshot:
        if s == place and p == "located-in":
            return o
    return None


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


class TestParametricFixtureEndToEnd(unittest.TestCase):
    """The update must change what the system answers, not only the
    graph. Encode the snapshot with the stub encoder, answer before
    and after the update, and confirm the unchanged question is
    untouched."""

    def test_answer_before_update(self):
        fixture = load_fixture()
        snapshot = encode_snapshot([tuple(t) for t in fixture["triples"]])
        self.assertEqual(which_clinic_stocks(snapshot, "Cardionex"),
                         ["Clinic B"])
        self.assertEqual(where_is(snapshot, "Clinic B"), "Rovaniemi")

    def test_update_changes_the_answer(self):
        fixture = load_fixture()
        before = encode_snapshot([tuple(t) for t in fixture["triples"]])
        after = reencode_changed(
            before,
            tuple(fixture["update"]["remove"]),
            tuple(fixture["update"]["add"]),
        )
        self.assertEqual(which_clinic_stocks(after, "Cardionex"),
                         ["Clinic C"])
        self.assertEqual(where_is(after, "Clinic B"), "Rovaniemi")

    def test_reencode_touches_only_changed_entries(self):
        fixture = load_fixture()
        before = encode_snapshot([tuple(t) for t in fixture["triples"]])
        after = reencode_changed(
            before,
            tuple(fixture["update"]["remove"]),
            tuple(fixture["update"]["add"]),
        )
        remove = tuple(fixture["update"]["remove"])
        add = tuple(fixture["update"]["add"])
        untouched_before = {
            k: v for k, v in before.items()
            if k not in (remove, add)
        }
        untouched_after = {
            k: v for k, v in after.items()
            if k not in (remove, add)
        }
        self.assertEqual(len(untouched_before), 7)
        self.assertEqual(untouched_before, untouched_after)


if __name__ == "__main__":
    unittest.main()
