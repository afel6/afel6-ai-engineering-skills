"""Regrade fix B4: a block "column" that is not a whole number fails DOC-06.

doc-layout-check.py read only an int column; a column written as 1.0
or "1" was treated as no column, so an interleaved two-column page
passed DOC-02 with exit 0 and no finding. The script refuses what it
cannot check instead of skipping silently (DOC-06), as it already does
for an unknown block type or an out-of-range confidence, so such a
column now fails DOC-06 and is not guessed.
"""

import json
import math
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "doc-layout-check.py"))


def block(block_id, x0, y0, x1, y1, column):
    item = {"id": block_id, "text": f"Text of {block_id}.", "x0": x0, "y0": y0,
            "x1": x1, "y1": y1, "type": "text", "confidence": 0.99}
    if column is not None:
        item["column"] = column
    return item


def run_doc(doc):
    with tempfile.TemporaryDirectory() as root:
        with open(os.path.join(root, "layout.json"), "w", encoding="utf-8", newline="") as f:
            f.write(json.dumps(doc))
        proc = subprocess.run([sys.executable, SCRIPT, root, "--json"],
                              capture_output=True, text=True)
        return proc.returncode, json.loads(proc.stdout)


def page(left, right, interleaved=True):
    blocks = ([block("b1", 72, 72, 250, 90, left), block("b2", 300, 72, 480, 90, right),
               block("b3", 72, 100, 250, 118, left)] if interleaved else
              [block("b1", 72, 72, 250, 90, left), block("b3", 72, 100, 250, 118, left),
               block("b2", 300, 72, 480, 90, right)])
    return {"doc_id": "two-col", "pages": [{"page": 1, "blocks": blocks,
                                             "tables": [], "figures": [], "captions": []}]}


def ids(data, severity="FAIL"):
    return {f["id"] for f in data["findings"] if f.get("severity") == severity}


class ColumnTypeTest(unittest.TestCase):
    def test_interleaved_columns_written_as_float_or_text_do_not_pass(self):
        for left, right in ((1.0, 2.0), ("1", "2")):
            with self.subTest(left=left):
                rc, data = run_doc(page(left, right))
                self.assertEqual(rc, 1, data)
                self.assertIn("DOC-06", ids(data))

    def test_unusable_column_values_fail_doc06(self):
        for bad in (True, False, math.nan, 1.5, "one", [1], {"n": 1}):
            with self.subTest(bad=repr(bad)):
                rc, data = run_doc(page(bad, 2, interleaved=False))
                self.assertEqual(rc, 1, data)
                self.assertIn("DOC-06", ids(data))
                self.assertTrue(any("column" in f["message"] for f in data["findings"]
                                    if f["id"] == "DOC-06"), data)

    def test_integer_columns_unchanged(self):
        rc, data = run_doc(page(1, 2))
        self.assertEqual(rc, 1)
        self.assertIn("DOC-02", ids(data))
        self.assertNotIn("DOC-06", ids(data))
        rc, data = run_doc(page(1, 2, interleaved=False))
        self.assertEqual(rc, 0, data)

    def test_no_column_or_null_column_is_still_optional(self):
        rc, data = run_doc(page(None, None))
        self.assertEqual(rc, 0, data)


if __name__ == "__main__":
    unittest.main()
