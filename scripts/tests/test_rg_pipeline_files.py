"""Regrade fix B5: pipeline-check.py and a silently dropped file.

(a) A run that lists its input files in "source_files" must account for
each one as loaded ("files_loaded"), rejected ("files_rejected") or
quarantined ("files_quarantined"). An input file in none of them was
dropped without a trace, which is the silent partial load the skill
names, so it fails PIP-03 (rows in against rows out, at file level).
(b) A folder is read only when it holds exactly one manifest, and the
.json extension is matched whatever its case, so a folder with a.json
and b.JSON exits 2 instead of checking a.json alone.
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", "pipeline-check.py"))


def manifest(**overrides):
    m = {
        "pipeline": "filings-ingest",
        "run_id": "2026-12-04T06:00:00Z",
        "code_version": "1.4.2",
        "schema_version": 3,
        "source_snapshot": "edgar-2026-12-04",
        "window_start": "2026-12-03",
        "window_end": "2026-12-04",
        "rows_read": 1200,
        "rows_written": 1195,
        "rows_deduped": 5,
        "rows_quarantined": 0,
        "row_count_tolerance": 0.01,
        "status": "success",
        "checks": [
            {"name": "unique_filing_id", "status": "pass", "rows_checked": 1200, "failures": 0, "threshold": 0},
        ],
    }
    m.update(overrides)
    return m


def run_files(files, *args):
    with tempfile.TemporaryDirectory() as root:
        for name, content in files.items():
            with open(os.path.join(root, name), "w", encoding="utf-8", newline="") as f:
                f.write(content)
        proc = subprocess.run([sys.executable, SCRIPT, root, "--json", *args],
                              capture_output=True, text=True)
        data = json.loads(proc.stdout) if proc.stdout.strip() else None
        return proc, data


def run(m, *args):
    return run_files({"manifest.json": json.dumps(m)}, *args)


def fails(data, check_id):
    return [f for f in data["findings"] if f["id"] == check_id and f["severity"] == "FAIL"]


SOURCES = ["2026-12-03.csv", "2026-12-04.csv", "2026-12-04.resend.csv"]


class DroppedFileTest(unittest.TestCase):
    def test_every_input_accounted_for_passes_strict(self):
        proc, data = run(manifest(source_files=SOURCES,
                                  files_loaded=["2026-12-03.csv", "2026-12-04.resend.csv"],
                                  files_quarantined=["2026-12-04.csv"]), "--strict")
        self.assertEqual(proc.returncode, 0, proc.stdout)

    def test_rejected_counts_as_accounted_for(self):
        proc, _ = run(manifest(source_files=SOURCES, files_loaded=SOURCES[:2],
                               files_rejected=[SOURCES[2]]), "--strict")
        self.assertEqual(proc.returncode, 0, proc.stdout)

    def test_silently_dropped_input_file_fails_strict(self):
        proc, data = run(manifest(source_files=SOURCES,
                                  files_loaded=["2026-12-03.csv", "2026-12-04.resend.csv"],
                                  files_quarantined=[]), "--strict")
        self.assertEqual(proc.returncode, 1, proc.stdout)
        found = fails(data, "PIP-03")
        self.assertTrue(found, data)
        self.assertIn("2026-12-04.csv", found[0]["message"])

    def test_dropped_file_fails_without_strict_and_with_no_outcome_lists(self):
        proc, data = run(manifest(source_files=["a.csv"]))
        self.assertEqual(proc.returncode, 1, proc.stdout)
        self.assertTrue(fails(data, "PIP-03"))

    def test_names_compared_as_a_reader_sees_them(self):
        proc, _ = run(manifest(source_files=["a.csv"], files_loaded=[" a.csv​"]))
        self.assertEqual(proc.returncode, 0, proc.stdout)

    def test_malformed_file_lists_fail_pip01(self):
        for key, value in (("source_files", "a.csv"), ("source_files", ["a.csv", ""]),
                           ("files_loaded", "a.csv"), ("files_rejected", [3]),
                           ("files_quarantined", [None])):
            with self.subTest(key=key, value=value):
                m = manifest(source_files=["a.csv"], files_loaded=["a.csv"])
                m[key] = value
                proc, data = run(m)
                self.assertEqual(proc.returncode, 1, proc.stdout)
                self.assertTrue(fails(data, "PIP-01"), data)

    def test_manifest_without_source_files_is_unchanged(self):
        # files_quarantined alone, in any shape, is a key the checker
        # does not read without source_files.
        proc, _ = run(manifest(files_read=14, files_quarantined=[{"file": "x.csv"}]), "--strict")
        self.assertEqual(proc.returncode, 0, proc.stdout)


class ManifestCountTest(unittest.TestCase):
    def test_two_manifests_with_mixed_case_extension_exit_2(self):
        body = json.dumps(manifest())
        proc, _ = run_files({"a.json": body, "b.JSON": body})
        self.assertEqual(proc.returncode, 2, proc.stdout)
        self.assertIn("found 2", proc.stderr)

    def test_one_manifest_with_upper_case_extension_is_read(self):
        proc, data = run_files({"manifest.JSON": json.dumps(manifest())})
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual(os.path.basename(data["root"]), "manifest.JSON")


if __name__ == "__main__":
    unittest.main()
