"""Tests for scripts/memory-eval.py.

Run from the repo root:

    python3 -m unittest discover -s scripts/tests -v

The tests prove the baseline measures something real: it scores perfectly
when the supporting fact is distinctive, it can be fooled by a distractor
that shares more keywords with the question, and its held-out split is
deterministic.
"""

import importlib.util
import os
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "memory-eval.py")
SCRIPT = os.path.normpath(SCRIPT)

spec = importlib.util.spec_from_file_location("memory_eval", SCRIPT)
memory_eval = importlib.util.module_from_spec(spec)
spec.loader.exec_module(memory_eval)


def write_factset(items):
    """Write items as JSONL to a temp file. Returns the path."""
    import json

    fd, path = tempfile.mkstemp(suffix=".jsonl")
    with os.fdopen(fd, "w") as f:
        for item in items:
            f.write(json.dumps(item) + "\n")
    return path


def items_with_split(n, held_out_at=4):
    """n items; the item at index held_out_at is held out, rest train."""
    items = []
    for i in range(n):
        items.append({
            "question": f"What is the capital of country{i}?",
            "answer": f"City{i}",
            "facts": [f"The capital of country{i} is City{i}."],
            "split": "held_out" if i == held_out_at else "train",
        })
    return items


class TestBaselineScoring(unittest.TestCase):
    def test_distinctive_facts_score_perfectly(self):
        path = write_factset(items_with_split(5))
        try:
            items = memory_eval.load_factset(path)
            report = memory_eval.run_baseline(items)
            self.assertEqual(report["held_out"], 1)
            self.assertEqual(report["top1_accuracy"], 1.0)
            self.assertEqual(report["topk_accuracy"], 1.0)
        finally:
            os.unlink(path)

    def test_distractor_can_fool_the_baseline(self):
        # The question shares more keywords with the distractor fact than
        # with the supporting fact, so the baseline retrieves the wrong one.
        # This is the point of the baseline: it is beatable, and it proves
        # the fact set is not trivially easy. The supporting fact is long
        # (many extra tokens dilute its Jaccard score); the distractor is
        # short and shares both question keywords.
        path = write_factset([{
            "question": "What is the capital of Zorvia?",
            "answer": "Northport",
            "facts": [
                "The capital of Zorvia is Northport, a busy port city on the northern coast.",
                "The Zorvia capital region elects its own council.",
            ],
            "split": "held_out",
        }])
        try:
            items = memory_eval.load_factset(path)
            report = memory_eval.run_baseline(items)
            self.assertEqual(report["top1_accuracy"], 0.0)
            self.assertEqual(report["topk_accuracy"], 1.0)
        finally:
            os.unlink(path)

    def test_split_rules_and_bad_lines(self):
        # Without an explicit split, every 5th item is held out.
        items = [
            {"question": f"Q{i}?", "answer": f"A{i}",
             "facts": [f"Fact {i} is A{i}."]}
            for i in range(10)
        ]
        _, held_out = memory_eval.split_items(items)
        self.assertEqual(len(held_out), 2)  # items 5 and 10
        # An explicit split wins over the default rule.
        items[4]["split"] = "train"
        _, held_out = memory_eval.split_items(items)
        self.assertEqual(len(held_out), 1)
        # A bad line fails loudly with a line number.
        fd, path = tempfile.mkstemp(suffix=".jsonl")
        with os.fdopen(fd, "w") as f:
            f.write('{"question": "Q?", "answer": "A", "facts": ["F."]}\n')
            f.write("{not json}\n")
        try:
            with self.assertRaises(SystemExit) as ctx:
                memory_eval.load_factset(path)
            self.assertIn(":2:", str(ctx.exception))
        finally:
            os.unlink(path)


if __name__ == "__main__":
    unittest.main()
