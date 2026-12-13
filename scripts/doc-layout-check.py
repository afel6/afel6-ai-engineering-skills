#!/usr/bin/env python3
"""Check a parsed document's layout the way document-ingestion-and-ocr says to.

This is the executable half of the document-ingestion-and-ocr skill:
the skill tells you to check layout parsing failures, multi-column
OCR corruption, bounding-box table extraction and figure-to-caption
linking before trusting an ingested document. This script checks those
four things against a JSON representation of the parsed layout, so a
broken parse fails in CI instead of silently corrupting the corpus.

Usage:
    python3 doc-layout-check.py /path/to/layout.json
    python3 doc-layout-check.py /path/to/layout.json --json
    python3 doc-layout-check.py --self-test
        # checks one clean document and one document with one of
        # each failure.

Input format (one JSON object):
    {"doc_id": "report-2024",
     "pages": [{"page": 1,
                "blocks": [{"id": "b1", "text": "...",
                            "x0": 72, "y0": 72, "x1": 280, "y1": 90,
                            "type": "text", "confidence": 0.97,
                            "column": 1}],
                "tables": [{"id": "t1",
                            "x0": 72, "y0": 200, "x1": 540, "y1": 300,
                            "cells": [{"row": 0, "col": 0,
                                       "x0": 72, "y0": 200,
                                       "x1": 200, "y1": 230,
                                       "text": "Item"}]}],
                "figures": [{"id": "f1",
                             "x0": 72, "y0": 400, "x1": 300, "y1": 500}],
                "captions": [{"id": "c1",
                              "text": "Figure 1: Revenue by year.",
                              "x0": 72, "y0": 505, "x1": 300, "y1": 520}]}]}

A cell may carry row_span and col_span (each default 1): a merged
cell is one cell with its full span recorded, and row widths are
compared after the spans are counted, so a merged header does not
read as a ragged row.

Coordinates are points in a page coordinate system where y grows
downwards, as in most PDF extractors. Blocks are read in file order
as the reading order: the order the blocks appear in the "blocks"
list is the order the parser claims the text reads in. A block's
"type" is one of text, table, figure, caption, header or footer; a
block with no type is read as text, and any other type fails as
DOC-06, because a type this script does not know would skip the
overlap check without saying so. "id" is optional: a block without
one is named by its position ("block 3"), and boxes are kept by
position, so blocks without ids or with a repeated id are each
checked on their own box. "column" is optional: when blocks carry a
column number, the reading order must finish one column before
starting the next. A block with no column that spans at least two of
the columns read so far and lies below all of their blocks (a
full-width heading, table or figure) ends a band, and the columns
may start again under it. A column that is not a JSON integer (1.0,
"1", true, 1.5) fails as DOC-06 instead of being read as no column.
"confidence" is optional: when present it
is the OCR confidence for that block, a number between 0 and 1;
anything else (97 on a 0-100 scale, -1, a string) fails as DOC-06.
A table needs a usable box of its own (DOC-03). A page number listed
more than once is a warning (DOC-06).

Thresholds are pre-registered in this script and overridable on the
command line: blocks overlap when the overlap covers more than 10%
of the smaller block; a caption counts as linked when its box lies
within 40 points of the figure's box; the OCR confidence floor is
0.80. Those defaults are floors in this script, not measured optima
— set them for your documents before the run and record them beside
the result.

Exit code 0 means no failing check; 1 means at least one check failed
(overlapping blocks, interleaved columns, a broken table, or a figure
with no caption). With --strict, warnings also fail the run. Exit code
2 means the input could not be used: no such file, no single .json
file in the folder, a file that is not UTF-8 text, or an option
outside its range (--min-confidence 0 to 1, --caption-distance zero
or more); the run prints one line saying so. A leading UTF-8 byte-order mark is accepted. A
block, table or cell that is not a JSON object is a finding, never a
crash. Standard library only.

A check never passes on zero items: a document with no pages, or a
page with no blocks, fails the gate, because there is nothing to
check and a pass would be a lie.

What this script does NOT do: it does not run OCR, parse a PDF, or
judge whether the extracted text is correct. It checks the layout a
parser already produced. A passing run means only that the
implemented checks passed — the text can still be wrong, the reading
order can still be wrong in ways this script cannot see, and a
caption can still describe the wrong figure.
"""

import argparse
import json
import math
import os
import re
import sys

CHECKS = {
    "DOC-01": ("FAIL", "text blocks overlap"),
    "DOC-02": ("FAIL", "multi-column reading order interleaved"),
    "DOC-03": ("FAIL", "table extraction broken"),
    "DOC-04": ("FAIL", "figure with no caption"),
    "DOC-05": ("WARN", "low OCR confidence"),
    "DOC-06": ("FAIL", "malformed layout input, or nothing to check"),
    "DOC-07": ("PASS", "layout summary"),
}

OVERLAP_FRACTION = 0.10
DEFAULT_CAPTION_DISTANCE = 40.0
DEFAULT_MIN_CONFIDENCE = 0.80
# "Fig." needs no word boundary after it: the dot ends the word, so
# "Fig. 3" and "Fig.3" both match, while "Figurehead" and a bare "fig"
# do not.
CAPTION_RE = re.compile(r"^\s*(figure\b|fig\.|(?:ال)?شكل\b)", re.IGNORECASE)


def _span(cell, key):
    """A cell's row_span or col_span, defaulting to 1. Anything that
    is not a positive integer counts as 1, so a misrecorded span can
    never inflate a row's width."""
    value = cell.get(key) if isinstance(cell, dict) else None
    if isinstance(value, int) and not isinstance(value, bool) and value >= 1:
        return value
    return 1


def finding(check_id, severity, message, evidence="", remediation="",
            line=0):
    return {
        "id": check_id,
        "severity": severity,
        "file": "layout.json",
        "line": line,
        "message": message,
        "evidence": evidence,
        "remediation": remediation,
    }


def _is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool) and math.isfinite(value)


BLOCK_TYPES = ("text", "table", "figure", "caption", "header", "footer")


def _text(item):
    """An item's text as a string: "" when it is missing, null or not
    a string, so a message can always quote it."""
    value = item.get("text") if isinstance(item, dict) else None
    return value if isinstance(value, str) else ""


def _label(block, index):
    """How a message names a block: its id when it has one, else its
    position in the page's blocks list ("block 3")."""
    if isinstance(block, dict) and block.get("id") is not None:
        return repr(block["id"])
    return f"block {index + 1}"


def _bbox(block):
    """A block's box as (x0, y0, x1, y1), or None when it has no
    usable box."""
    if not isinstance(block, dict):
        return None
    coords = [block.get(k) for k in ("x0", "y0", "x1", "y1")]
    if not all(_is_number(c) for c in coords):
        return None
    x0, y0, x1, y1 = coords
    if x1 <= x0 or y1 <= y0:
        return None
    return (x0, y0, x1, y1)


def _overlap_fraction(a, b):
    """The overlap of two boxes as a share of the smaller box's
    area, or 0 when they do not overlap."""
    x0 = max(a[0], b[0])
    y0 = max(a[1], b[1])
    x1 = min(a[2], b[2])
    y1 = min(a[3], b[3])
    if x1 <= x0 or y1 <= y0:
        return 0.0
    overlap = (x1 - x0) * (y1 - y0)
    smaller = min(
        (a[2] - a[0]) * (a[3] - a[1]),
        (b[2] - b[0]) * (b[3] - b[1]),
    )
    return overlap / smaller if smaller else 0.0


def _gap(a, b):
    """The gap between two boxes: 0 when they overlap or touch, else
    the smallest edge-to-edge distance."""
    dx = max(b[0] - a[2], a[0] - b[2], 0)
    dy = max(b[1] - a[3], a[1] - b[3], 0)
    return math.hypot(dx, dy)


def validate(doc, caption_distance=DEFAULT_CAPTION_DISTANCE,
             min_confidence=DEFAULT_MIN_CONFIDENCE):
    """Run the checks over a parsed layout document.

    Returns a list of findings. A document that is not an object,
    has no pages, or has a page with no blocks fails loudly — no
    layout is ever validated by silence.
    """
    findings = []
    if not isinstance(doc, dict) or not doc:
        findings.append(finding(
            "DOC-06", "FAIL",
            "layout document is empty or not a JSON object",
            "",
            "Write one JSON object with doc_id and a pages list, "
            "then re-run.",
        ))
        return findings

    pages = doc.get("pages")
    if not isinstance(pages, list) or not pages:
        findings.append(finding(
            "DOC-06", "FAIL",
            "layout document has no pages, so there is nothing to check",
            "",
            "Give the document at least one page with blocks, or "
            "do not claim the layout was checked.",
        ))
        return findings

    n_blocks = 0
    n_tables = 0
    n_figures = 0
    n_low_confidence = 0
    n_no_confidence = 0
    page_counts = {}

    for page in pages:
        if not isinstance(page, dict):
            findings.append(finding(
                "DOC-06", "FAIL",
                "a page is not a JSON object",
                f"page: {page!r}"[:200],
                "Fix the page so it is an object with blocks, "
                "tables, figures and captions lists.",
            ))
            continue
        page_no = page.get("page", "?")
        blocks = page.get("blocks")
        if not isinstance(blocks, list) or not blocks:
            findings.append(finding(
                "DOC-06", "FAIL",
                f"page {page_no} has no blocks, so there is nothing to check on it",
                "",
                "Give the page its blocks, or do not claim the "
                "layout was checked.",
            ))
            continue
        n_blocks += len(blocks)
        if isinstance(page_no, (int, str)) and not isinstance(page_no, bool):
            page_counts[page_no] = page_counts.get(page_no, 0) + 1

        # DOC-06 first: every block must be an object of a known type
        # with a usable box, or no later check can trust its geometry.
        # Boxes are kept by position in the list, never by id: blocks
        # without ids, or two blocks sharing one id, each keep their
        # own box.
        placed = []  # (index, block, box) for every usable block
        for index, block in enumerate(blocks):
            if not isinstance(block, dict):
                findings.append(finding(
                    "DOC-06", "FAIL",
                    f"block {index + 1} on page {page_no} is not a JSON object",
                    f"block: {block!r}"[:200],
                    "Write every block as an object with text, x0, y0, "
                    "x1, y1 and type.",
                ))
                continue
            block_id = block.get("id")
            if block_id is not None and (
                    isinstance(block_id, bool)
                    or not isinstance(block_id, (str, int, float))):
                findings.append(finding(
                    "DOC-06", "FAIL",
                    f"block {index + 1} on page {page_no} has an id that "
                    "is not a string or a number",
                    f"id: {block_id!r}"[:200],
                    "Write the block id as a string or a number, or "
                    "leave it out.",
                ))
            block_type = block.get("type", "text")
            if not isinstance(block_type, str) or block_type not in BLOCK_TYPES:
                findings.append(finding(
                    "DOC-06", "FAIL",
                    f"block {_label(block, index)} on page {page_no} has "
                    f"an unknown block type {block_type!r}",
                    "known types: " + ", ".join(BLOCK_TYPES),
                    "Map the parser's type to one of the known types "
                    "(a paragraph, title or list item is text). A type "
                    "this script does not know would skip the overlap "
                    "check without saying so.",
                ))
            # A column that is not a whole number (1.0, "1", true,
            # 1.5) would leave the block out of DOC-02 without a word,
            # so it is refused here rather than guessed.
            column = block.get("column")
            if column is not None and (
                    isinstance(column, bool) or not isinstance(column, int)):
                findings.append(finding(
                    "DOC-06", "FAIL",
                    f"block {_label(block, index)} on page {page_no} has "
                    f"a column that is not a whole number: {column!r}",
                    f"column: {column!r}"[:200],
                    "Write the column as a JSON integer (1, 2), or leave "
                    "it out. A column this script cannot read would skip "
                    "the reading-order check without saying so.",
                ))
            box = _bbox(block)
            if box is None:
                findings.append(finding(
                    "DOC-06", "FAIL",
                    f"block {_label(block, index)} on page {page_no} "
                    "has no usable bounding box",
                    f"block: {block!r}"[:200],
                    "Give every block x0, y0, x1, y1 with x1 > x0 "
                    "and y1 > y0, then re-run.",
                ))
            else:
                placed.append((index, block, box))

        text_boxes = [
            (index, b, box) for index, b, box in placed
            if b.get("type", "text") == "text"
        ]

        # DOC-01: two text blocks printed on top of each other mean
        # the layout parse failed — text on text is never a real
        # layout.
        for i, (index1, b1, box1) in enumerate(text_boxes):
            for index2, b2, box2 in text_boxes[i + 1:]:
                share = _overlap_fraction(box1, box2)
                if share > OVERLAP_FRACTION:
                    findings.append(finding(
                        "DOC-01", "FAIL",
                        f"text blocks {_label(b1, index1)} and "
                        f"{_label(b2, index2)} on page {page_no} overlap "
                        f"by {share:.0%} of the smaller block",
                        f"{_text(b1)[:80]!r} over "
                        f"{_text(b2)[:80]!r}",
                        "Fix the layout parse for this page: two "
                        "text blocks cannot occupy the same area. "
                        "Re-run the parser or drop the page.",
                    ))

        # DOC-02: multi-column reading order. When blocks carry a
        # column number, the reading order must finish one column
        # before starting the next: a column that reappears after
        # another column intervened means the columns were
        # interleaved into one flow. One layout is not interleaving:
        # a block with no column that spans at least two of the
        # columns read so far and lies below all of their blocks (a
        # full-width heading, table or figure) ends a band, and the
        # columns start again under it.
        def _column(b):
            col = b.get("column") if isinstance(b, dict) else None
            return col if isinstance(col, int) and not isinstance(col, bool) else None

        columns = [_column(b) for b in blocks if _column(b) is not None]
        if columns:
            seen = []
            band = []  # (column, box) of the column blocks in this band
            # The full-width block that ended the last band, if any. The
            # columns may start again only UNDER it: a column block that
            # begins above it went back to the band it closed, so the
            # columns were interleaved around it (a page footer read
            # between two columns, for example).
            separator = None
            for index, block, box in placed:
                col = _column(block)
                if col is None:
                    under = {
                        c for c, cbox in band
                        if min(box[2], cbox[2]) > max(box[0], cbox[0])
                    }
                    if len(under) >= 2 and all(box[1] >= cbox[3] - 1 for _c, cbox in band):
                        seen, band = [], []
                        separator = (index, block, box)
                    continue
                if separator is not None and box[1] < separator[2][3] - 1:
                    findings.append(finding(
                        "DOC-02", "FAIL",
                        f"multi-column reading order is interleaved on "
                        f"page {page_no}: column {col} resumes above the "
                        f"full-width block {_label(separator[1], separator[0])} "
                        "that ended its band",
                        f"column order: {columns}",
                        "Fix the reading order so each column reads "
                        "to its end before the next begins; a block "
                        "that spans the columns ends a band only for "
                        "the blocks under it.",
                    ))
                    break
                band.append((col, box))
                if col not in seen:
                    seen.append(col)
                elif seen[-1] != col:
                    findings.append(finding(
                        "DOC-02", "FAIL",
                        f"multi-column reading order is interleaved on "
                        f"page {page_no}: column {col} reappears after "
                        f"column {seen[-1]}",
                        f"column order: {columns}",
                        "Fix the reading order so each column reads "
                        "to its end before the next begins, or the "
                        "text of the two columns will be mixed.",
                    ))
                    break

        # DOC-03: table extraction. Cells must not overlap each
        # other, every row must hold the same effective number of
        # columns once spans are counted, and no cell may extend
        # outside the table box. A merged cell counts its full span:
        # a header with col_span 2 counts as two columns in its row,
        # and a cell with row_span 2 counts in the row below it too.
        tables = page.get("tables")
        if tables is not None and not isinstance(tables, list):
            findings.append(finding(
                "DOC-03", "FAIL",
                f"'tables' on page {page_no} is not a list",
                f"tables: {tables!r}"[:200],
                "Write the page's tables as a list of table objects.",
            ))
            tables = []
        for table in tables or []:
            n_tables += 1
            if not isinstance(table, dict):
                findings.append(finding(
                    "DOC-03", "FAIL",
                    f"a table on page {page_no} is not a JSON object",
                    f"table: {table!r}"[:200],
                    "Write every table as an object with id, a box "
                    "and a cells list.",
                ))
                continue
            cells = table.get("cells")
            if not isinstance(cells, list) or not cells:
                findings.append(finding(
                    "DOC-03", "FAIL",
                    f"table {table.get('id', '?')!r} on page {page_no} "
                    "has no cells",
                    "",
                    "Give the table its cells, or drop the table "
                    "from the layout.",
                ))
                continue
            table_box = _bbox(table)
            if table_box is None:
                findings.append(finding(
                    "DOC-03", "FAIL",
                    f"table {table.get('id', '?')!r} on page {page_no} "
                    "has no usable bounding box, so no cell can be "
                    "checked against the table's edges",
                    "",
                    "Give the table x0, y0, x1, y1 with x1 > x0 and "
                    "y1 > y0, then re-run.",
                ))
            cell_boxes = []
            widths = {}
            for cell in cells:
                box = _bbox(cell)
                if box is None:
                    findings.append(finding(
                        "DOC-03", "FAIL",
                        f"cell {cell!r} in table "
                        f"{table.get('id', '?')!r} on page {page_no} "
                        "has no usable bounding box",
                        "",
                        "Give every cell x0, y0, x1, y1, then re-run.",
                    ))
                    continue
                cell_boxes.append((cell, box))
                row = cell.get("row")
                col_span = _span(cell, "col_span")
                if isinstance(row, int) and not isinstance(row, bool):
                    for r in range(row, row + _span(cell, "row_span")):
                        widths[r] = widths.get(r, 0) + col_span
                else:
                    # A cell with no usable row still counts, in its
                    # own group, so a missing row cannot hide a
                    # ragged table by vanishing from the count. The
                    # group is named by the value's text, so a row
                    # written as a list or an object still counts.
                    group = f"no usable row: {row!r}"
                    widths[group] = widths.get(group, 0) + col_span
                if table_box is not None:
                    if (box[0] < table_box[0] or box[1] < table_box[1]
                            or box[2] > table_box[2]
                            or box[3] > table_box[3]):
                        findings.append(finding(
                            "DOC-03", "FAIL",
                            f"cell {_text(cell)[:40]!r} in table "
                            f"{table.get('id', '?')!r} on page {page_no} "
                            "extends outside the table box",
                            "",
                            "Fix the table box or the cell box: a "
                            "cell outside its table means the "
                            "extraction misread the table edges.",
                        ))
            for i, (c1, box1) in enumerate(cell_boxes):
                for c2, box2 in cell_boxes[i + 1:]:
                    if _overlap_fraction(box1, box2) > OVERLAP_FRACTION:
                        findings.append(finding(
                            "DOC-03", "FAIL",
                            f"cells {_text(c1)[:30]!r} and "
                            f"{_text(c2)[:30]!r} in table "
                            f"{table.get('id', '?')!r} on page {page_no} "
                            "overlap",
                            "",
                            "Fix the table extraction: two cells "
                            "cannot occupy the same area.",
                        ))
            counts = set(widths.values())
            if len(counts) > 1:
                findings.append(finding(
                    "DOC-03", "FAIL",
                    f"table {table.get('id', '?')!r} on page {page_no} "
                    f"has ragged rows: row column counts are {sorted(counts)}",
                    "",
                    "Fix the table extraction: rows that disagree in "
                    "effective column count usually mean a merged "
                    "cell was missed, a span was misrecorded, or a "
                    "row was split.",
                ))

        # DOC-04: figure-to-caption linking. Every figure needs a
        # caption on the same page: a caption block whose text
        # starts with "Figure", "Fig." or the Arabic "شكل" and whose
        # box lies within the caption distance of the figure's box,
        # or one linked by caption_id. The link is checked first: a
        # caption linked by caption_id passes whatever its text
        # says, because the link is explicit and the text pattern is
        # only a fallback for unlinked captions.
        for name in ("captions", "figures"):
            if page.get(name) is not None and not isinstance(page[name], list):
                findings.append(finding(
                    "DOC-06", "FAIL",
                    f"'{name}' on page {page_no} is not a list",
                    f"{name}: {page[name]!r}"[:200],
                    f"Write the page's {name} as a list of objects.",
                ))
        captions = page.get("captions") if isinstance(page.get("captions"), list) else []
        caption_boxes = [
            (c, _bbox(c)) for c in captions
            if isinstance(c, dict) and _bbox(c) is not None
        ]
        figures = page.get("figures") if isinstance(page.get("figures"), list) else []
        n_figures += len(figures)
        figure_boxes = [_bbox(f) for f in figures]
        linked = [False] * len(figures)
        # Step 1, explicit links. A caption_id link wins over any
        # distance match, and panels of one figure may share one
        # caption this way: the link is recorded, not guessed.
        explicit = set()
        for fig_idx, figure in enumerate(figures):
            if figure_boxes[fig_idx] is None or figure.get("caption_id") is None:
                continue
            for cap_idx, (caption, _box) in enumerate(caption_boxes):
                if caption.get("id") == figure["caption_id"]:
                    linked[fig_idx] = True
                    explicit.add(cap_idx)
                    break
        # Step 2, distance links: one caption serves one figure. The
        # pairing is a maximum matching (nearest caption tried first),
        # so the order of the lists can never fail a page that has a
        # valid pairing.
        options = {}
        for fig_idx, figure_box in enumerate(figure_boxes):
            if linked[fig_idx] or figure_box is None:
                continue
            near = []
            for cap_idx, (caption, caption_box) in enumerate(caption_boxes):
                if cap_idx in explicit:
                    continue
                if not CAPTION_RE.match(str(caption.get("text", ""))):
                    continue
                gap = _gap(figure_box, caption_box)
                if gap <= caption_distance:
                    near.append((gap, cap_idx))
            options[fig_idx] = [cap_idx for _gap_value, cap_idx in sorted(near)]
        owner = {}

        def _assign(fig_idx, seen):
            for cap_idx in options[fig_idx]:
                if cap_idx in seen:
                    continue
                seen.add(cap_idx)
                if cap_idx not in owner or _assign(owner[cap_idx], seen):
                    owner[cap_idx] = fig_idx
                    return True
            return False

        for fig_idx in options:
            if _assign(fig_idx, set()):
                linked[fig_idx] = True
        for fig_idx, figure in enumerate(figures):
            if not linked[fig_idx]:
                figure_id = figure.get("id", "?") if isinstance(figure, dict) else "?"
                findings.append(finding(
                    "DOC-04", "FAIL",
                    f"figure {figure_id!r} on page {page_no} "
                    "has no caption linked to it",
                    "",
                    "Link the figure to its caption, or record that "
                    "the figure has none: an uncaptioned figure "
                    "cannot be cited or checked.",
                ))

        # DOC-05: OCR confidence. Blocks below the floor are listed;
        # blocks with no confidence at all are listed separately,
        # because a missing confidence is not a passing confidence.
        for index, block in enumerate(blocks):
            if not isinstance(block, dict):
                continue
            confidence = block.get("confidence")
            if confidence is None:
                n_no_confidence += 1
            elif not _is_number(confidence) or not 0 <= confidence <= 1:
                # 97 (a 0-100 scale), -1 (Tesseract's "not a word"
                # rows), "0.97" and true are not confidences. Read as
                # numbers, 97 would pass any floor and hide a block
                # nobody should trust.
                findings.append(finding(
                    "DOC-06", "FAIL",
                    f"block {_label(block, index)} on page {page_no} has "
                    f"OCR confidence {confidence!r}, which is not a number "
                    "between 0 and 1",
                    "",
                    "Write confidence as a number between 0 and 1 "
                    "(divide a 0-100 score by 100), or leave it out "
                    "when the parser gives none.",
                ))
            elif confidence < min_confidence:
                n_low_confidence += 1
                findings.append(finding(
                    "DOC-05", "WARN",
                    f"block {_label(block, index)} on page {page_no} "
                    f"has OCR confidence {confidence:.2f}, below the "
                    f"pre-registered floor {min_confidence:.2f}",
                    f"text: {_text(block)[:120]!r}",
                    "Re-run OCR on this block, or have a human read "
                    "it: low-confidence text is where OCR errors hide.",
                ))

    for page_no, count in page_counts.items():
        if count > 1:
            findings.append(finding(
                "DOC-06", "WARN",
                f"page {page_no} is listed {count} times",
                "",
                "A page parsed twice puts its text in the index twice. "
                "Keep one copy, or give each page its own number.",
            ))

    if n_no_confidence:
        findings.append(finding(
            "DOC-05", "WARN",
            f"{n_no_confidence} blocks carry no OCR confidence, so their quality cannot be judged",
            "",
            "Record a confidence for every block, or treat the "
            "blocks as unchecked.",
        ))

    # DOC-07: the summary, so the JSON output carries the counts.
    if not any(f["severity"] == "FAIL" for f in findings):
        findings.append(finding(
            "DOC-07", "PASS",
            f"layout checked: {n_blocks} blocks on {len(pages)} pages, "
            f"{n_tables} tables, {n_figures} figures, "
            f"{n_low_confidence} blocks below the confidence floor",
            f"doc id: {doc.get('doc_id', 'not recorded')}",
            "No action. Keep the layout file beside the document it describes.",
        ))
    return findings


def self_test():
    """Check one clean document and one document with one of each
    failure. The figures are synthetic, built only to exercise the
    checks — they prove the script reads a layout the way the skill
    defines it. Returns (findings, failed, warned).
    """
    findings = []

    clean = {
        "doc_id": "clean",
        "pages": [{
            "page": 1,
            "blocks": [
                {"id": "b1", "text": "Introduction", "x0": 72, "y0": 72,
                 "x1": 280, "y1": 90, "type": "text", "confidence": 0.99},
                {"id": "b2", "text": "The method works.",
                 "x0": 72, "y0": 100, "x1": 280, "y1": 118,
                 "type": "text", "confidence": 0.98},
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
    broken = {
        "doc_id": "broken",
        "pages": [{
            "page": 1,
            "blocks": [
                {"id": "b1", "text": "Left column first line.",
                 "x0": 72, "y0": 72, "x1": 250, "y1": 90,
                 "type": "text", "confidence": 0.99, "column": 1},
                {"id": "b2", "text": "Right column first line.",
                 "x0": 300, "y0": 72, "x1": 480, "y1": 90,
                 "type": "text", "confidence": 0.99, "column": 2},
                {"id": "b3", "text": "Left column second line.",
                 "x0": 72, "y0": 100, "x1": 250, "y1": 118,
                 "type": "text", "confidence": 0.99, "column": 1},
                {"id": "b4", "text": "Overlapping text.",
                 "x0": 72, "y0": 100, "x1": 250, "y1": 118,
                 "type": "text", "confidence": 0.4},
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
                ],
            }],
            "figures": [{"id": "f1", "x0": 72, "y0": 300,
                         "x1": 300, "y1": 400}],
            "captions": [],
        }],
    }

    clean_result = validate(clean)
    if not any(f["severity"] == "FAIL" for f in clean_result) and any(
        f["id"] == "DOC-07" for f in clean_result
    ):
        findings.append(finding(
            "DOC-S1", "PASS",
            "clean layout accepted: 2 blocks, 1 table, 1 captioned figure",
            "", "No action.",
        ))
    else:
        findings.append(finding(
            "DOC-S1", "FAIL",
            "clean layout was rejected, but it carries no failure",
            "", "Fix the layout validation in this script.",
        ))

    broken_result = validate(broken)
    seen = {f["id"] for f in broken_result if f["severity"] == "FAIL"}
    want = {"DOC-01", "DOC-02", "DOC-03", "DOC-04"}
    if want <= seen:
        findings.append(finding(
            "DOC-S2", "PASS",
            "broken layout caught all four failures: overlapping blocks, interleaved columns, ragged table, uncaptioned figure",
            f"failed checks: {sorted(seen)}",
            "No action.",
        ))
    else:
        findings.append(finding(
            "DOC-S2", "FAIL",
            f"broken layout missed failures: caught {sorted(seen)}, want {sorted(want)}",
            "", "Fix the layout validation in this script.",
        ))
    if any(f["id"] == "DOC-05" and f["severity"] == "WARN"
           for f in broken_result):
        findings.append(finding(
            "DOC-S3", "PASS",
            "low-confidence block warned: confidence 0.40 is below the 0.80 floor",
            "", "No action.",
        ))
    else:
        findings.append(finding(
            "DOC-S3", "FAIL",
            "low-confidence block was not warned about",
            "", "Fix the confidence check in this script.",
        ))

    failed = sum(1 for f in findings if f["severity"] == "FAIL")
    warned = sum(1 for f in findings if f["severity"] == "WARN")
    return findings, failed, warned


def print_text(findings, scanned, unreadable):
    order = {"FAIL": 0, "WARN": 1, "PASS": 2, "SKIP": 3}
    for f in sorted(findings, key=lambda x: (order[x["severity"]], x["id"], x["line"])):
        loc = f["file"] if f["line"] == 0 else f"{f['file']}:{f['line']}"
        print(f"{f['severity']}  {f['id']}  {loc}  {f['message']}")
        if f["evidence"]:
            print(f"        {f['evidence'][:200]}")
    failed = sum(1 for f in findings if f["severity"] == "FAIL")
    warned = sum(1 for f in findings if f["severity"] == "WARN")
    skipped = sum(1 for f in findings if f["severity"] == "SKIP")
    print(f"\nScanned {scanned} files ({unreadable} could not be read).")
    print(f"{failed} failed, {warned} warnings, {skipped} skipped.")
    print("Still needs a human: whether the extracted text is correct,")
    print("whether the reading order is right in ways this script cannot")
    print("see, and whether a caption describes the right figure — see")
    print("document-ingestion-and-ocr/SKILL.md. A passing run means only")
    print("that the implemented checks passed.")


def _confidence_floor(text):
    """argparse type for --min-confidence: a number between 0 and 1.
    NaN would silence every warning and 80 (for 0.80) would warn on
    every block."""
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a number") from None
    if not (0.0 <= value <= 1.0):
        raise argparse.ArgumentTypeError(
            f"{text!r} is not a number between 0 and 1 (write 0.80, not 80)")
    return value


def _distance(text):
    """argparse type for --caption-distance: a finite number of points,
    zero or more. Infinity would link any caption to any figure."""
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError(f"{text!r} is not a number") from None
    if not math.isfinite(value) or value < 0:
        raise argparse.ArgumentTypeError(
            f"{text!r} is not a finite number of points, zero or more")
    return value


def main(argv=None):
    for _stream in (sys.stdout, sys.stderr):
        if hasattr(_stream, "reconfigure"):
            try:
                _stream.reconfigure(encoding="utf-8", errors="backslashreplace")
            except (OSError, ValueError):
                pass
    parser = argparse.ArgumentParser(
        description="Check a parsed document's layout against the document-ingestion-and-ocr skill."
    )
    parser.add_argument("path", nargs="?", default=".", help="JSON layout file, or a directory containing one .json file (default: current directory)")
    parser.add_argument("--min-confidence", type=_confidence_floor, default=DEFAULT_MIN_CONFIDENCE, help="pre-registered OCR confidence floor (default 0.80)")
    parser.add_argument("--caption-distance", type=_distance, default=DEFAULT_CAPTION_DISTANCE, help="pre-registered maximum gap in points between a figure and its caption (default 40)")
    parser.add_argument("--strict", action="store_true", help="warnings also fail the run")
    parser.add_argument("--json", action="store_true", help="print findings as JSON instead of text")
    parser.add_argument("--self-test", action="store_true", help="check one clean and one broken synthetic layout")
    args = parser.parse_args(argv)

    if args.self_test:
        findings, failed, warned = self_test()
        if args.json:
            print(json.dumps({"findings": findings, "failed": failed, "warnings": warned}, indent=2))
        else:
            print_text(findings, 0, 0)
        return 1 if failed or (args.strict and warned) else 0

    path = os.path.abspath(args.path)
    if os.path.isdir(path):
        candidates = sorted(f for f in os.listdir(path) if f.endswith(".json"))
        if len(candidates) != 1:
            print(f"expected exactly one .json file in {path}, found {len(candidates)}", file=sys.stderr)
            return 2
        layout_path = os.path.join(path, candidates[0])
    else:
        layout_path = path
    if not os.path.exists(layout_path):
        print(f"no such file: {layout_path}", file=sys.stderr)
        return 2

    try:
        # utf-8-sig: a leading byte-order mark is not part of the JSON.
        with open(layout_path, "r", encoding="utf-8-sig") as f:
            doc = json.load(f)
    except UnicodeDecodeError:
        print(f"doc-layout-check: {layout_path} is not UTF-8 text; save it as UTF-8 JSON and re-run", file=sys.stderr)
        return 2
    except (OSError, json.JSONDecodeError, RecursionError) as exc:
        doc = None
        findings = [finding(
            "DOC-06", "FAIL",
            f"layout file could not be read: {exc}",
            "",
            "Fix the file so it is one valid JSON object, then re-run.",
        )]
        scanned, unreadable = 1, 1
    else:
        findings = validate(
            doc, caption_distance=args.caption_distance,
            min_confidence=args.min_confidence,
        )
        scanned, unreadable = 1, 0

    failed = sum(1 for f in findings if f["severity"] == "FAIL")
    warned = sum(1 for f in findings if f["severity"] == "WARN")
    skipped = sum(1 for f in findings if f["severity"] == "SKIP")

    if args.json:
        print(json.dumps({
            "root": layout_path,
            "scanned_files": scanned,
            "unreadable_files": unreadable,
            "failed": failed,
            "warnings": warned,
            "skipped": skipped,
            "findings": findings,
        }, indent=2))
        return 1 if failed or (args.strict and warned) else 0

    print_text(findings, scanned, unreadable)
    return 1 if failed or (args.strict and warned) else 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except SystemExit:
        raise
    except Exception as _exc:
        sys.stderr.write(f"internal error: {type(_exc).__name__}: {_exc}\n")
        raise SystemExit(3)
