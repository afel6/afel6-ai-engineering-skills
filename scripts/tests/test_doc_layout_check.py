"""Regression tests for scripts/doc-layout-check.py.

Each test builds its inputs in a temp dir and runs the script. Run from
the repo root:

    python3 -m unittest discover -s scripts/tests -v

The suite proves the checker catches the four layout failures the
skill names — overlapping text blocks, interleaved multi-column
reading order, broken table extraction, and a figure with no caption —
plus low OCR confidence, and that it accepts a clean layout and fails
loudly on an empty or malformed one instead of passing on nothing.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.join(os.path.dirname(__file__), "..", "doc-layout-check.py")
SCRIPT = os.path.normpath(SCRIPT)


def run_layout(files, args=None):
    """Create a dir from {relative path: content}, run the script,
    return (returncode, stdout, stderr)."""
    with tempfile.TemporaryDirectory() as root:
        for rel, content in files.items():
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write(content)
        cmd = [sys.executable, SCRIPT, root] + (args or [])
        proc = subprocess.run(cmd, capture_output=True, text=True)
        return proc.returncode, proc.stdout, proc.stderr


def run_layout_doc(doc, args=None):
    return run_layout({"layout.json": json.dumps(doc)}, args=args)


def run_self_test(args=None):
    cmd = [sys.executable, SCRIPT, "--self-test"] + (args or [])
    proc = subprocess.run(cmd, capture_output=True, text=True)
    return proc.returncode, proc.stdout, proc.stderr


def block(block_id, text, x0, y0, x1, y1, **extra):
    item = {"id": block_id, "text": text, "x0": x0, "y0": y0,
            "x1": x1, "y1": y1, "type": "text", "confidence": 0.99}
    item.update(extra)
    return item


def clean_doc():
    return {
        "doc_id": "clean",
        "pages": [{
            "page": 1,
            "blocks": [
                block("b1", "Introduction", 72, 72, 280, 90),
                block("b2", "The method works.", 72, 100, 280, 118),
            ],
            "tables": [{
                "id": "t1", "x0": 72, "y0": 200, "x1": 300, "y1": 260,
                "cells": [
                    {"row": 0, "col": 0, "x0": 72, "y0": 200,
                     "x1": 180, "y1": 230, "text": "Item"},
                    {"row": 0, "col": 1, "x0": 180, "y0": 200,
                     "x1": 300, "y1": 230, "text": "Value"},
                    {"row": 1, "col": 0, "x0": 72, "y0": 230,
                     "x1": 180, "y1": 260, "text": "A"},
                    {"row": 1, "col": 1, "x0": 180, "y0": 230,
                     "x1": 300, "y1": 260, "text": "1"},
                ],
            }],
            "figures": [{"id": "f1", "x0": 72, "y0": 300,
                         "x1": 300, "y1": 400}],
            "captions": [{"id": "c1", "text": "Figure 1: The table.",
                          "x0": 72, "y0": 405, "x1": 300, "y1": 420}],
        }],
    }


class TestCleanLayout(unittest.TestCase):
    def test_clean_layout_passes(self):
        code, out, _ = run_layout_doc(clean_doc(), args=["--json"])
        data = json.loads(out)
        self.assertEqual(code, 0, out)
        self.assertTrue(any(
            f["id"] == "DOC-07" and f["severity"] == "PASS"
            for f in data["findings"]
        ))

    def test_json_output_has_shared_finding_format(self):
        code, out, _ = run_layout_doc(clean_doc(), args=["--json"])
        data = json.loads(out)
        for finding in data["findings"]:
            for key in ("id", "severity", "file", "line", "message", "evidence", "remediation"):
                self.assertIn(key, finding)


class TestOverlappingBlocks(unittest.TestCase):
    def test_overlapping_text_blocks_fail(self):
        doc = clean_doc()
        doc["pages"][0]["blocks"].append(
            block("b3", "Printed on top.", 72, 100, 280, 118)
        )
        code, out, _ = run_layout_doc(doc)
        self.assertEqual(code, 1, out)
        self.assertIn("DOC-01", out)
        self.assertIn("overlap", out)

    def test_adjacent_blocks_do_not_fail(self):
        # Blocks that touch but do not overlap are a normal layout.
        doc = clean_doc()
        doc["pages"][0]["blocks"].append(
            block("b3", "Next line.", 72, 118, 280, 136)
        )
        code, out, _ = run_layout_doc(doc)
        self.assertEqual(code, 0, out)
        self.assertNotIn("DOC-01", out)


class TestMultiColumnOrder(unittest.TestCase):
    def test_interleaved_columns_fail(self):
        doc = {"doc_id": "two-col", "pages": [{
            "page": 1,
            "blocks": [
                block("b1", "Left one.", 72, 72, 250, 90, column=1),
                block("b2", "Right one.", 300, 72, 480, 90, column=2),
                block("b3", "Left two.", 72, 100, 250, 118, column=1),
            ],
            "tables": [], "figures": [], "captions": [],
        }]}
        code, out, _ = run_layout_doc(doc)
        self.assertEqual(code, 1, out)
        self.assertIn("DOC-02", out)
        self.assertIn("interleaved", out)

    def test_column_by_column_order_passes(self):
        doc = {"doc_id": "two-col", "pages": [{
            "page": 1,
            "blocks": [
                block("b1", "Left one.", 72, 72, 250, 90, column=1),
                block("b2", "Left two.", 72, 100, 250, 118, column=1),
                block("b3", "Right one.", 300, 72, 480, 90, column=2),
            ],
            "tables": [], "figures": [], "captions": [],
        }]}
        code, out, _ = run_layout_doc(doc)
        self.assertEqual(code, 0, out)
        self.assertNotIn("DOC-02", out)


class TestTables(unittest.TestCase):
    def test_ragged_rows_fail(self):
        doc = clean_doc()
        del doc["pages"][0]["tables"][0]["cells"][-1]
        code, out, _ = run_layout_doc(doc)
        self.assertEqual(code, 1, out)
        self.assertIn("DOC-03", out)
        self.assertIn("ragged", out)

    def test_overlapping_cells_fail(self):
        doc = clean_doc()
        cells = doc["pages"][0]["tables"][0]["cells"]
        cells[1]["x0"] = 100
        code, out, _ = run_layout_doc(doc)
        self.assertEqual(code, 1, out)
        self.assertIn("DOC-03", out)

    def test_cell_outside_table_box_fails(self):
        doc = clean_doc()
        cells = doc["pages"][0]["tables"][0]["cells"]
        cells[0]["x1"] = 400
        code, out, _ = run_layout_doc(doc)
        self.assertEqual(code, 1, out)
        self.assertIn("DOC-03", out)

    def test_merged_header_cell_passes(self):
        # One header cell with col_span 2 counts as two columns, so
        # the header row and the two-cell body row agree.
        doc = clean_doc()
        doc["pages"][0]["tables"][0]["cells"] = [
            {"row": 0, "col": 0, "col_span": 2, "x0": 72, "y0": 200,
             "x1": 300, "y1": 230, "text": "Header"},
            {"row": 1, "col": 0, "x0": 72, "y0": 230,
             "x1": 180, "y1": 260, "text": "A"},
            {"row": 1, "col": 1, "x0": 180, "y0": 230,
             "x1": 300, "y1": 260, "text": "1"},
        ]
        code, out, _ = run_layout_doc(doc)
        self.assertEqual(code, 0, out)
        self.assertNotIn("DOC-03", out)

    def test_row_span_cell_passes(self):
        # A cell with row_span 2 counts in the row below it too, so
        # the row it spans into is not short a column.
        doc = clean_doc()
        doc["pages"][0]["tables"][0]["cells"] = [
            {"row": 0, "col": 0, "row_span": 2, "x0": 72, "y0": 200,
             "x1": 180, "y1": 260, "text": "Side"},
            {"row": 0, "col": 1, "x0": 180, "y0": 200,
             "x1": 300, "y1": 230, "text": "Value"},
            {"row": 1, "col": 1, "x0": 180, "y0": 230,
             "x1": 300, "y1": 260, "text": "1"},
        ]
        code, out, _ = run_layout_doc(doc)
        self.assertEqual(code, 0, out)
        self.assertNotIn("DOC-03", out)

    def test_merged_cell_with_wrong_span_still_fails(self):
        # A header claiming col_span 3 in a two-column table is a
        # ragged row, not a merged cell.
        doc = clean_doc()
        doc["pages"][0]["tables"][0]["cells"] = [
            {"row": 0, "col": 0, "col_span": 3, "x0": 72, "y0": 200,
             "x1": 300, "y1": 230, "text": "Header"},
            {"row": 1, "col": 0, "x0": 72, "y0": 230,
             "x1": 180, "y1": 260, "text": "A"},
            {"row": 1, "col": 1, "x0": 180, "y0": 230,
             "x1": 300, "y1": 260, "text": "1"},
        ]
        code, out, _ = run_layout_doc(doc)
        self.assertEqual(code, 1, out)
        self.assertIn("DOC-03", out)
        self.assertIn("ragged", out)


class TestFigureCaptions(unittest.TestCase):
    def test_figure_without_caption_fails(self):
        doc = clean_doc()
        doc["pages"][0]["captions"] = []
        code, out, _ = run_layout_doc(doc)
        self.assertEqual(code, 1, out)
        self.assertIn("DOC-04", out)

    def test_caption_too_far_away_fails(self):
        doc = clean_doc()
        doc["pages"][0]["captions"][0]["y0"] = 500
        doc["pages"][0]["captions"][0]["y1"] = 515
        code, out, _ = run_layout_doc(doc)
        self.assertEqual(code, 1, out)
        self.assertIn("DOC-04", out)

    def test_caption_linked_by_id_passes_at_distance(self):
        # A caption linked by caption_id counts even when it sits
        # further than the distance threshold from the figure.
        doc = clean_doc()
        doc["pages"][0]["captions"][0]["y0"] = 500
        doc["pages"][0]["captions"][0]["y1"] = 515
        doc["pages"][0]["figures"][0]["caption_id"] = "c1"
        code, out, _ = run_layout_doc(doc)
        self.assertEqual(code, 0, out)
        self.assertNotIn("DOC-04", out)

    def test_arabic_caption_linked_by_id_passes(self):
        # The caption_id link is checked before the caption text, so
        # an Arabic caption passes even though its text does not
        # start with an English figure word.
        doc = clean_doc()
        doc["pages"][0]["captions"][0]["text"] = "شكل 1: الجدول."
        doc["pages"][0]["captions"][0]["y0"] = 500
        doc["pages"][0]["captions"][0]["y1"] = 515
        doc["pages"][0]["figures"][0]["caption_id"] = "c1"
        code, out, _ = run_layout_doc(doc)
        self.assertEqual(code, 0, out)
        self.assertNotIn("DOC-04", out)

    def test_arabic_caption_near_figure_passes(self):
        # An Arabic figure caption next to its figure passes on the
        # text pattern, without any caption_id link.
        doc = clean_doc()
        doc["pages"][0]["captions"][0]["text"] = "شكل 1: الجدول."
        code, out, _ = run_layout_doc(doc)
        self.assertEqual(code, 0, out)
        self.assertNotIn("DOC-04", out)

    def test_arabic_caption_unlinked_and_far_still_fails(self):
        # Broadening the caption pattern does not blanket-pass Arabic
        # captions: one with no caption_id link, sitting further than
        # the distance threshold, still fails DOC-04.
        doc = clean_doc()
        doc["pages"][0]["captions"][0]["text"] = "شكل 1: الجدول."
        doc["pages"][0]["captions"][0]["y0"] = 500
        doc["pages"][0]["captions"][0]["y1"] = 515
        code, out, _ = run_layout_doc(doc)
        self.assertEqual(code, 1, out)
        self.assertIn("DOC-04", out)

    def test_caption_words_the_skill_accepts_pass(self):
        # The skill accepts a caption that starts with "Figure",
        # "Fig." or "شكل", with or without a space before the number.
        for text in ("Figure 3: The table.", "Fig. 3: The table.",
                     "Fig.3: The table.", "شكل 3: الجدول."):
            with self.subTest(text=text):
                doc = clean_doc()
                doc["pages"][0]["captions"][0]["text"] = text
                code, out, _ = run_layout_doc(doc)
                self.assertEqual(code, 0, out)
                self.assertNotIn("DOC-04", out)

    def test_words_that_only_look_like_a_caption_fail(self):
        # "Figurehead" is not "Figure", and "fig" without the dot is
        # not "Fig.", so none of these starts a caption.
        for text in ("Figurehead of the board.", "fig", "Fig 3: The table."):
            with self.subTest(text=text):
                doc = clean_doc()
                doc["pages"][0]["captions"][0]["text"] = text
                code, out, _ = run_layout_doc(doc)
                self.assertEqual(code, 1, out)
                self.assertIn("DOC-04", out)


class TestConfidence(unittest.TestCase):
    def test_low_confidence_warns_not_fails(self):
        doc = clean_doc()
        doc["pages"][0]["blocks"][0]["confidence"] = 0.4
        code, out, _ = run_layout_doc(doc)
        self.assertEqual(code, 0, out)
        self.assertIn("DOC-05", out)

    def test_low_confidence_fails_strict(self):
        doc = clean_doc()
        doc["pages"][0]["blocks"][0]["confidence"] = 0.4
        code, out, _ = run_layout_doc(doc, args=["--strict"])
        self.assertEqual(code, 1, out)

    def test_confidence_floor_is_pre_registered_and_honoured(self):
        doc = clean_doc()
        doc["pages"][0]["blocks"][0]["confidence"] = 0.85
        code, out, _ = run_layout_doc(doc)
        self.assertNotIn("DOC-05", out)
        code, out, _ = run_layout_doc(
            doc, args=["--min-confidence", "0.9"]
        )
        self.assertIn("DOC-05", out)

    def test_missing_confidence_warns(self):
        doc = clean_doc()
        del doc["pages"][0]["blocks"][0]["confidence"]
        del doc["pages"][0]["blocks"][1]["confidence"]
        code, out, _ = run_layout_doc(doc)
        self.assertEqual(code, 0, out)
        self.assertIn("DOC-05", out)
        self.assertIn("no OCR confidence", out)


class TestEmptyAndMalformed(unittest.TestCase):
    def test_empty_document_fails(self):
        code, out, _ = run_layout_doc({})
        self.assertEqual(code, 1, out)
        self.assertIn("DOC-06", out)

    def test_no_pages_fails(self):
        code, out, _ = run_layout_doc({"doc_id": "x", "pages": []})
        self.assertEqual(code, 1, out)
        self.assertIn("DOC-06", out)

    def test_page_without_blocks_fails(self):
        code, out, _ = run_layout_doc(
            {"doc_id": "x", "pages": [{"page": 1, "blocks": []}]}
        )
        self.assertEqual(code, 1, out)
        self.assertIn("DOC-06", out)

    def test_block_without_bbox_fails(self):
        doc = clean_doc()
        del doc["pages"][0]["blocks"][0]["x1"]
        code, out, _ = run_layout_doc(doc)
        self.assertEqual(code, 1, out)
        self.assertIn("DOC-06", out)

    def test_invalid_json_fails(self):
        code, out, _ = run_layout({"layout.json": "{not json"})
        self.assertEqual(code, 1, out)
        self.assertIn("DOC-06", out)


class TestSelfTest(unittest.TestCase):
    def test_self_test_passes(self):
        code, out, _ = run_self_test()
        self.assertEqual(code, 0, out)
        for check_id in ("DOC-S1", "DOC-S2", "DOC-S3"):
            self.assertIn(check_id, out)


if __name__ == "__main__":
    unittest.main()
