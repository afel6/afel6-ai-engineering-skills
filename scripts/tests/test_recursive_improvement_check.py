"""Tests for scripts/recursive-improvement-check.py (RIL-01 through RIL-06)."""

import copy
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
SCRIPT = REPO_ROOT / "scripts" / "recursive-improvement-check.py"


def _valid_record():
    return {
        "run_id": "ledger-001",
        "mode": "parallel",
        "k": 2,
        "live_harness_dir": "harness/live",
        "editable_surface": [
            "systemprompt.md",
            "guardrails.md",
            "scripts_dir/summarize.py",
        ],
        "budget_ceiling": 5.0,
        "spent": 1.5,
        "scoring_set": {
            "path": "splits/ledger_v1.json",
            "sha256": "a" * 64,
            "frozen_before_round_1": True,
            "edit_ids": ["e1", "e2"],
            "select_ids": ["s1", "s2"],
            "holdout_ids": ["h1", "h2"],
        },
        "rounds": [
            {
                "round": 1,
                "staging_dir": "runs/ledger-001/stage-r1",
                "base_snapshot_sha256": "b" * 64,
                "base_score": 0.5,
                "min_margin": 0.05,
                "kept_base": False,
                "candidates": [
                    {
                        "id": "inv1",
                        "patches": [{"op": "replace", "path": "scripts_dir/summarize.py"}],
                        "staged_sha256": "c" * 64,
                        "reversible": True,
                        "restored_to_base": False,
                        "scored_count": 2,
                        "score": 1.0,
                        "promoted": True,
                    },
                    {
                        "id": "dom1",
                        "patches": [{"op": "replace", "path": "guardrails.md"}],
                        "staged_sha256": "d" * 64,
                        "reversible": True,
                        "restored_to_base": True,
                        "scored_count": 2,
                        "score": 0.5,
                        "promoted": False,
                    },
                ],
                "experience": {
                    "cue": "signed amounts",
                    "lesson": "sum credits and debits",
                    "evidence": "s1 and s2 passed",
                },
            }
        ],
        "final_eval": {
            "holdout_read_during_search": False,
            "item_count": 2,
            "baseline_score": 0.5,
            "winner_score": 1.0,
        },
    }


def _run(args, cwd=None):
    return subprocess.run(
        [sys.executable, str(SCRIPT)] + list(args),
        cwd=str(cwd) if cwd else None,
        capture_output=True,
        text=True,
        check=False,
    )


class TestRecursiveImprovementCheck(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="ril-test-")).resolve()
        self.addCleanup(shutil.rmtree, str(self.tmp), True)

    def _write(self, record, name="run.json"):
        p = self.tmp / name
        p.write_text(json.dumps(record), encoding="utf-8")
        return p

    def test_self_test_passes(self):
        proc = _run(["--self-test"])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("self-test OK", proc.stdout)

    def test_valid_record_passes_file_and_dir_and_json(self):
        p = self._write(_valid_record())
        proc_file = _run([str(p)])
        self.assertEqual(proc_file.returncode, 0, proc_file.stderr)
        self.assertIn("PASS", proc_file.stdout)

        proc_dir = _run([str(self.tmp), "--json"])
        self.assertEqual(proc_dir.returncode, 0, proc_dir.stderr)
        data = json.loads(proc_dir.stdout)
        self.assertEqual(data["status"], "PASS")
        self.assertEqual(data["findings"], [])

    def test_ril_01_overlapping_splits_fail(self):
        rec = _valid_record()
        rec["scoring_set"]["holdout_ids"] = ["s1", "h2"]
        p = self._write(rec)
        proc = _run([str(p), "--json"])
        self.assertEqual(proc.returncode, 1)
        ids = {f["id"] for f in json.loads(proc.stdout)["findings"]}
        self.assertIn("RIL-01", ids)

    def test_ril_01_unfrozen_or_bad_sha_fail(self):
        rec = _valid_record()
        rec["scoring_set"]["frozen_before_round_1"] = False
        rec["scoring_set"]["sha256"] = "not-a-hash"
        p = self._write(rec)
        proc = _run([str(p), "--json"])
        self.assertEqual(proc.returncode, 1)
        findings = json.loads(proc.stdout)["findings"]
        self.assertGreaterEqual(sum(1 for f in findings if f["id"] == "RIL-01"), 2)

    def test_ril_02_patch_escape_and_reserved_and_off_surface_fail(self):
        rec = _valid_record()
        rec["rounds"][0]["candidates"][0]["patches"] = [
            {"op": "replace", "path": "../outside.py"},
            {"op": "replace", "path": "scripts_dir/read_doc.py"},
            {"op": "replace", "path": "unlisted.md"},
        ]
        p = self._write(rec)
        proc = _run([str(p), "--json"])
        self.assertEqual(proc.returncode, 1)
        h2_02 = [f for f in json.loads(proc.stdout)["findings"] if f["id"] == "RIL-02"]
        self.assertEqual(len(h2_02), 3)

    def test_ril_02_windows_backslash_patch_path_normalised(self):
        rec = _valid_record()
        rec["rounds"][0]["candidates"][0]["patches"] = [
            {"op": "replace", "path": r"scripts_dir\summarize.py"}
        ]
        p = self._write(rec)
        proc = _run([str(p), "--json"])
        self.assertEqual(proc.returncode, 0, proc.stdout)

    def test_ril_03_in_place_staging_and_unrestored_rejected_fail(self):
        rec = _valid_record()
        rec["rounds"][0]["staging_dir"] = "harness/live"
        rec["rounds"][0]["candidates"][1]["restored_to_base"] = False
        p = self._write(rec)
        proc = _run([str(p), "--json"])
        self.assertEqual(proc.returncode, 1)
        h2_03 = [f for f in json.loads(proc.stdout)["findings"] if f["id"] == "RIL-03"]
        self.assertGreaterEqual(len(h2_03), 2)

    def test_ril_04_tie_promoted_or_multiple_winners_fail(self):
        rec = _valid_record()
        rec["rounds"][0]["candidates"][0]["score"] = 0.55  # equals base + min_margin, not strictly greater
        rec["rounds"][0]["candidates"][1]["promoted"] = True
        rec["rounds"][0]["candidates"][1]["score"] = 0.9
        p = self._write(rec)
        proc = _run([str(p), "--json"])
        self.assertEqual(proc.returncode, 1)
        h2_04 = [f for f in json.loads(proc.stdout)["findings"] if f["id"] == "RIL-04"]
        self.assertGreaterEqual(len(h2_04), 2)

    def test_ril_04_kept_base_round_passes(self):
        rec = _valid_record()
        rec["rounds"][0]["kept_base"] = True
        for cand in rec["rounds"][0]["candidates"]:
            cand["promoted"] = False
            cand["restored_to_base"] = True
            cand["score"] = 0.5
        p = self._write(rec)
        proc = _run([str(p), "--json"])
        self.assertEqual(proc.returncode, 0, proc.stdout)

    def test_ril_05_leak_marker_and_budget_overrun_fail(self):
        rec = _valid_record()
        rec["spent"] = 9.5
        rec["rounds"][0]["experience"]["lesson"] = "Copied from RUBRICS.json"
        p = self._write(rec)
        proc = _run([str(p), "--json"])
        self.assertEqual(proc.returncode, 1)
        h2_05 = [f for f in json.loads(proc.stdout)["findings"] if f["id"] == "RIL-05"]
        self.assertGreaterEqual(len(h2_05), 2)

    def test_ril_05_missing_budget_warns_and_strict_fails(self):
        rec = _valid_record()
        del rec["budget_ceiling"]
        p = self._write(rec)
        proc_ok = _run([str(p)])
        self.assertEqual(proc_ok.returncode, 0, proc_ok.stdout)
        proc_strict = _run([str(p), "--strict"])
        self.assertEqual(proc_strict.returncode, 1)

    def test_ril_06_holdout_touched_during_search_fails(self):
        rec = _valid_record()
        rec["final_eval"]["holdout_read_during_search"] = True
        p = self._write(rec)
        proc = _run([str(p), "--json"])
        self.assertEqual(proc.returncode, 1)
        ids = {f["id"] for f in json.loads(proc.stdout)["findings"]}
        self.assertIn("RIL-06", ids)

    def test_ril_06_empty_holdout_or_missing_final_eval_fails(self):
        for change in ("empty_holdout", "no_final_eval", "null_final_eval"):
            with self.subTest(change=change):
                rec = _valid_record()
                if change == "empty_holdout":
                    rec["scoring_set"]["holdout_ids"] = []
                    rec["final_eval"]["item_count"] = 0
                elif change == "no_final_eval":
                    del rec["final_eval"]
                else:
                    rec["final_eval"] = None
                proc = _run([str(self._write(rec)), "--json"])
                self.assertEqual(proc.returncode, 1, proc.stdout)
                ids = {f["id"] for f in json.loads(proc.stdout)["findings"]}
                self.assertIn("RIL-06", ids)

    def test_ril_01_repeated_or_case_variant_ids_fail(self):
        for holdout in (["h1", "h1"], ["S1", "h2"], ["s1 ", "h2"]):
            with self.subTest(holdout=holdout):
                rec = _valid_record()
                rec["scoring_set"]["holdout_ids"] = holdout
                rec["final_eval"]["item_count"] = len(holdout)
                proc = _run([str(self._write(rec)), "--json"])
                self.assertEqual(proc.returncode, 1, proc.stdout)
                ids = {f["id"] for f in json.loads(proc.stdout)["findings"]}
                self.assertIn("RIL-01", ids)

    def test_fail_closed_exit_2_on_missing_or_malformed_or_deep_json(self):
        missing = _run([str(self.tmp / "nope.json")])
        self.assertEqual(missing.returncode, 2)
        self.assertNotIn("Traceback", missing.stderr)

        bad_json = self.tmp / "bad.json"
        bad_json.write_text("{not json", encoding="utf-8")
        proc_bad = _run([str(bad_json)])
        self.assertEqual(proc_bad.returncode, 2)
        self.assertNotIn("Traceback", proc_bad.stderr)

        deep_json = self.tmp / "deep.json"
        deep_json.write_text("[" * 80 + "1" + "]" * 80, encoding="utf-8")
        proc_deep = _run([str(deep_json)])
        self.assertEqual(proc_deep.returncode, 2)
        self.assertNotIn("Traceback", proc_deep.stderr)

        no_arg = _run([])
        self.assertEqual(no_arg.returncode, 2)
        self.assertNotIn("Traceback", no_arg.stderr)

    def test_paths_reported_with_forward_slashes_from_other_cwd(self):
        other_cwd = Path(tempfile.mkdtemp(prefix="ril-cwd-")).resolve()
        self.addCleanup(shutil.rmtree, str(other_cwd), True)
        rec = _valid_record()
        rec["scoring_set"]["frozen_before_round_1"] = False
        self._write(rec)
        proc = _run([str(self.tmp), "--json"], cwd=other_cwd)
        self.assertEqual(proc.returncode, 1)
        data = json.loads(proc.stdout)
        for finding in data["findings"]:
            self.assertNotIn("\\", finding["file"])
            self.assertEqual(finding["file"], "run.json")


if __name__ == "__main__":
    unittest.main()
