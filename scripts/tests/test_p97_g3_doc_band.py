"""g3 p97: DOC-02 must catch columns interleaved around a full-width block (probe DL-P3)."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SCRIPT = os.path.join(HERE, "..", "doc-layout-check.py")


def blk(i, x0, y0, x1, y1, col=None, typ="text"):
    b = {"id": i, "text": i, "x0": x0, "y0": y0, "x1": x1, "y1": y1, "type": typ, "confidence": 0.95}
    if col is not None:
        b["column"] = col
    return b


L1, L2 = blk("L1", 72, 100, 300, 300, 1), blk("L2", 72, 310, 300, 500, 1)
R1, R2 = blk("R1", 312, 100, 540, 300, 2), blk("R2", 312, 310, 540, 500, 2)
WIDE = blk("wide", 72, 510, 540, 540)
L3, R3 = blk("L3", 72, 550, 300, 700, 1), blk("R3", 312, 550, 540, 700, 2)
FOOT = blk("foot", 72, 740, 540, 760, typ="footer")


def run(blocks):
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, "layout.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"doc_id": "d", "pages": [{"page": 1, "blocks": blocks}]}, f)
        p = subprocess.run([sys.executable, SCRIPT, path, "--json"],
                           capture_output=True, text=True, encoding="utf-8")
        return p.returncode, json.loads(p.stdout)


class BandReset(unittest.TestCase):
    def test_footer_read_between_columns_does_not_hide_interleaving(self):
        rc, data = run([L1, R1, R2, FOOT, L2, WIDE, L3, R3])
        self.assertIn("DOC-02", [f["id"] for f in data["findings"] if f["severity"] == "FAIL"])
        self.assertEqual(rc, 1)

    def test_wide_block_between_bands_still_restarts_columns(self):
        rc, data = run([L1, L2, R1, R2, WIDE, L3, R3, FOOT])
        self.assertEqual(rc, 0, data["findings"])


if __name__ == "__main__":
    unittest.main()
