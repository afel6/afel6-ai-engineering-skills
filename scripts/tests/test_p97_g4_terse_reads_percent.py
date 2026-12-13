"""G4 p97: TAC-08 reads compare normalised paths (TC-P07); TAC-03 reads 'percent' (TC-P05) and 'less than' is no saving (TC-C03)."""
import unittest

import json
import subprocess
import sys
import tempfile
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parent.parent


def run_script(script, args, files):
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        for name, content in files.items():
            path = base / name
            path.parent.mkdir(parents=True, exist_ok=True)
            if not isinstance(content, str):
                content = json.dumps(content, ensure_ascii=False)
            path.write_text(content, encoding="utf-8")
        proc = subprocess.run([sys.executable, str(SCRIPTS / script)] + list(args), cwd=base,
                              capture_output=True, text=True, encoding="utf-8", errors="replace")
        return proc.returncode, proc.stdout + proc.stderr

TURN = "- decision: shard the invoice OCR queue by tenant\n- path: svc/ocr/queue.py"


def record(text=TURN, **extra):
    rec = {"working_turns": [{"id": "T1", "text": text}],
           "required_items": {"decisions": [], "blockers": [], "numbers": []}}
    rec.update(extra)
    return rec


class TerseReadsAndPercents(unittest.TestCase):
    def check(self, rec):
        return run_script("terse-chat-check.py", ["r.json"], {"r.json": rec})

    def test_same_file_through_dot_slash_is_a_second_read(self):
        reads = [{"path": "svc/ocr/queue.py", "scope": "range", "lines": "10-40"},
                 {"path": "./svc/ocr/queue.py", "scope": "range", "lines": "10-40"}]
        rc, out = self.check(record(reads=reads))
        self.assertEqual(rc, 1, out)
        self.assertIn("TAC-08", out)

    def test_same_file_through_windows_separators_is_a_second_read(self):
        reads = [{"path": "svc/ocr/queue.py", "scope": "grep", "pattern": "def shard"},
                 {"path": "svc\\ocr\\.\\queue.py", "scope": "grep", "pattern": "def shard"}]
        rc, out = self.check(record(reads=reads))
        self.assertEqual(rc, 1, out)

    def test_guard_two_different_files_are_two_reads(self):
        reads = [{"path": "svc/ocr/queue.py", "scope": "range", "lines": "10-40"},
                 {"path": "svc/ocr/queue_test.py", "scope": "range", "lines": "10-40"}]
        rc, out = self.check(record(reads=reads))
        self.assertEqual(rc, 0, out)

    def test_saving_in_percent_spelt_out_needs_a_source(self):
        rc, out = self.check(record("- result: the cache cut OCR latency by 37 percent"))
        self.assertEqual(rc, 1, out)
        self.assertIn("TAC-03", out)

    def test_guard_spelt_out_percent_with_a_source_passes(self):
        rc, out = self.check(record("- result: the cache cut OCR latency by 37 percent (measured, local run)"))
        self.assertEqual(rc, 0, out)

    def test_less_than_a_share_is_not_a_saving(self):
        rc, out = self.check(record("- result: less than 5% of rows are null in invoices.parquet"))
        self.assertEqual(rc, 0, out)

    def test_guard_percent_less_is_still_a_saving(self):
        rc, out = self.check(record("- result: the new parser uses 30% less memory"))
        self.assertEqual(rc, 1, out)


if __name__ == "__main__":
    unittest.main()
