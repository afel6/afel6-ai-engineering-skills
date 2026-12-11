"""Unit tests for scripts/terse-chat-check.py and the terse-agent-chat skill."""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", ".."))
CHECKER = os.path.join(REPO_ROOT, "scripts", "terse-chat-check.py")
SKILL_DIR = os.path.join(REPO_ROOT, "terse-agent-chat")
DEMO_ARTIFACT = os.path.join(SKILL_DIR, "references", "end-mode-demo.md")


def run_checker(args, cwd=None):
    return subprocess.run(
        [sys.executable, CHECKER] + args,
        cwd=cwd or tempfile.gettempdir(),
        capture_output=True,
        text=True,
        timeout=30,
    )


def valid_record(artifact_path=DEMO_ARTIFACT):
    return {
        "mode": "end",
        "deliverable_requested": True,
        "expected_turn_ids": ["T1", "T2", "T3"],
        "working_turns": [
            {
                "id": "T1",
                "text": (
                    "- decision: use stdlib-only Python validator; fail closed with exit 2\n"
                    "- path: scripts/validate_sample.py\n"
                    "- next: run on 40-row fixture"
                ),
            },
            {
                "id": "T2",
                "text": (
                    "- number: 40/40 rows passed; runtime 0.142 s\n"
                    "- blocker: Windows backslash in path broke manifest key\n"
                    "- decision: normalise all paths to POSIX /"
                ),
            },
            {
                "id": "T3",
                "text": (
                    "- number: 18 passed; 64-hex SHA-256 verified\n"
                    "- path: scripts/tests/test_validate_sample.py\n"
                    "- next: user requested handoff deliverable -> emit opt-in end-mode explainer"
                ),
            },
        ],
        "required_items": {
            "decisions": ["use stdlib-only Python validator; fail closed with exit 2"],
            "blockers": ["Windows backslash in path broke manifest key"],
            "numbers": ["40/40", "0.142 s", "18 passed"],
        },
        "verified_numbers": [
            {"exact": "0.142 s", "forbidden_rounded": ["0.1 s", "0.14 s"]},
            {"exact": "40/40", "forbidden_rounded": ["40 rows approx"]},
        ],
        "end_artifact_path": artifact_path.replace("\\", "/"),
        "before_after": {
            "before_text": (
                "Hello! I have completed the validation script you requested.\n"
                "First, I decided to use a stdlib-only Python validator that fails closed with exit 2.\n"
                "Then I ran it on the 40-row fixture and all 40/40 rows passed in 0.142 s.\n"
                "I hit a blocker where a Windows backslash in path broke manifest key, so I normalised all paths to POSIX /.\n"
                "Finally, all 18/18 unit tests passed and the 64-hex SHA-256 verified cleanly.\n"
                "Let me know if you need anything else!\n"
            ),
            "after_text": (
                "- decision: use stdlib-only Python validator; fail closed with exit 2\n"
                "- number: 40/40 rows passed (0.142 s); 18/18 tests passed\n"
                "- blocker: Windows backslash in path broke manifest key -> normalised to POSIX /\n"
                "- path: scripts/validate_sample.py, scripts/tests/test_validate_sample.py\n"
                "- next: ready for end-mode explainer\n"
            ),
            "before_lines": 6,
            "before_words": 81,
            "after_lines": 5,
            "after_words": 45,
        },
    }


class TerseChatCheckTest(unittest.TestCase):
    def _write_record(self, data):
        td = tempfile.mkdtemp(prefix="tac-test-")
        self.addCleanup(lambda: __import__("shutil").rmtree(td, ignore_errors=True))
        p = os.path.join(td, "record.json")
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(data, fh, indent=2)
        return p

    def test_self_test_passes(self):
        proc = run_checker(["--self-test"])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("OK", proc.stdout)

    def test_valid_record_and_demo_artifact_pass(self):
        p = self._write_record(valid_record())
        proc = run_checker([p, "--json"])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        out = json.loads(proc.stdout)
        self.assertEqual(out["failed"], 0)
        self.assertNotIn("\\", out["record"])

    def test_tac01_rejects_filler_and_non_bullet(self):
        rec = valid_record()
        rec["working_turns"][0]["text"] = "Hello! I have completed the task.\n- decision: use stdlib-only Python validator; fail closed with exit 2"
        p = self._write_record(rec)
        proc = run_checker([p, "--json"])
        self.assertEqual(proc.returncode, 1)
        ids = {f["id"] for f in json.loads(proc.stdout)["findings"]}
        self.assertIn("TAC-01", ids)

    def test_tac02_preservation_fails_when_decision_dropped(self):
        rec = valid_record()
        rec["working_turns"][0]["text"] = "- path: scripts/validate_sample.py\n- next: run"
        p = self._write_record(rec)
        proc = run_checker([p, "--json"])
        self.assertEqual(proc.returncode, 1)
        findings = json.loads(proc.stdout)["findings"]
        self.assertTrue(any(f["id"] == "TAC-02" and "decision" in f["message"] for f in findings))

    def test_tac02_preservation_fails_when_blocker_dropped(self):
        rec = valid_record()
        rec["working_turns"][1]["text"] = "- number: 40/40 rows passed; runtime 0.142 s"
        p = self._write_record(rec)
        proc = run_checker([p, "--json"])
        self.assertEqual(proc.returncode, 1)
        findings = json.loads(proc.stdout)["findings"]
        self.assertTrue(any(f["id"] == "TAC-02" and "blocker" in f["message"] for f in findings))

    def test_tac02_preservation_fails_when_number_dropped(self):
        rec = valid_record()
        rec["working_turns"][1]["text"] = "- blocker: Windows backslash in path broke manifest key"
        p = self._write_record(rec)
        proc = run_checker([p, "--json"])
        self.assertEqual(proc.returncode, 1)
        findings = json.loads(proc.stdout)["findings"]
        self.assertTrue(any(f["id"] == "TAC-02" and "number" in f["message"] for f in findings))

    def test_tac03_rejects_rounded_number(self):
        rec = valid_record()
        rec["working_turns"][1]["text"] = rec["working_turns"][1]["text"].replace("0.142 s", "0.14 s")
        p = self._write_record(rec)
        proc = run_checker([p, "--json"])
        self.assertEqual(proc.returncode, 1)
        ids = {f["id"] for f in json.loads(proc.stdout)["findings"]}
        self.assertIn("TAC-03", ids)

    def test_tac04_rejects_deleted_working_turn(self):
        rec = valid_record()
        rec["working_turns"] = [t for t in rec["working_turns"] if t["id"] != "T3"]
        p = self._write_record(rec)
        proc = run_checker([p, "--json"])
        self.assertEqual(proc.returncode, 1)
        ids = {f["id"] for f in json.loads(proc.stdout)["findings"]}
        self.assertIn("TAC-04", ids)

    def test_tac05_rejects_end_artifact_without_diagram(self):
        rec = valid_record()
        rec.pop("end_artifact_path")
        rec["end_artifact_text"] = (
            "# Demo\nPlain-language walkthrough.\nArchitecture, model, tool, data, verified number 0.142 s, 40/40, T1 T2 T3.\n"
        )
        p = self._write_record(rec)
        proc = run_checker([p, "--json"])
        self.assertEqual(proc.returncode, 1)
        ids = {f["id"] for f in json.loads(proc.stdout)["findings"]}
        self.assertIn("TAC-05", ids)

        # Opt-in gate: end mode without deliverable_requested=True must fail TAC-05
        rec_unrequested = valid_record()
        rec_unrequested["deliverable_requested"] = False
        p2 = self._write_record(rec_unrequested)
        proc2 = run_checker([p2, "--json"])
        self.assertEqual(proc2.returncode, 1)
        findings2 = json.loads(proc2.stdout)["findings"]
        self.assertTrue(any(f["id"] == "TAC-05" and "deliverable_requested" in f["message"] for f in findings2))

    def test_tac06_rejects_mismatched_before_after_counts(self):
        rec = valid_record()
        rec["before_after"]["after_words"] = 10  # wrong on purpose
        p = self._write_record(rec)
        proc = run_checker([p, "--json"])
        self.assertEqual(proc.returncode, 1)
        ids = {f["id"] for f in json.loads(proc.stdout)["findings"]}
        self.assertIn("TAC-06", ids)

    def test_measure_cli_recomputes_exact_lines_and_words(self):
        td = tempfile.mkdtemp(prefix="tac-measure-")
        self.addCleanup(lambda: __import__("shutil").rmtree(td, ignore_errors=True))
        b = os.path.join(td, "before.txt")
        a = os.path.join(td, "after.txt")
        rec = valid_record()
        with open(b, "w", encoding="utf-8") as fh:
            fh.write(rec["before_after"]["before_text"])
        with open(a, "w", encoding="utf-8") as fh:
            fh.write(rec["before_after"]["after_text"])
        proc = run_checker(["--measure", b, a, "--json"])
        self.assertEqual(proc.returncode, 0, proc.stderr)
        out = json.loads(proc.stdout)
        self.assertEqual(out["before"]["lines"], 6)
        self.assertEqual(out["before"]["words"], 81)
        self.assertEqual(out["after"]["lines"], 5)
        self.assertEqual(out["after"]["words"], 45)
        self.assertNotIn("\\", out["before"]["file"])

    def test_fail_closed_exit_2_on_missing_or_bad_json(self):
        missing = run_checker([os.path.join(tempfile.gettempdir(), "does-not-exist-tac.json")])
        self.assertEqual(missing.returncode, 2)
        self.assertNotIn("Traceback", missing.stderr)

        td = tempfile.mkdtemp(prefix="tac-bad-")
        self.addCleanup(lambda: __import__("shutil").rmtree(td, ignore_errors=True))
        bad = os.path.join(td, "bad.json")
        with open(bad, "w", encoding="utf-8") as fh:
            fh.write("{not valid json")
        proc = run_checker([bad])
        self.assertEqual(proc.returncode, 2)
        self.assertNotIn("Traceback", proc.stderr)

    def test_no_voice_or_narration_in_skill_or_demo(self):
        forbidden = re.compile(
            r"\b(voice|audio|narration|narrate|speak|adobe|zylos|mindstudio|openclaw)\b"
            r"|~?370[x×]|63\.6%|42\.9%|57\.2%|93\.6%|114k|1,160\s+input|70[x×]\s+harness|~700-token",
            re.IGNORECASE,
        )
        for rel in ("SKILL.md", "skill.yaml", os.path.join("references", "end-mode-demo.md")):
            full = os.path.join(SKILL_DIR, rel)
            with open(full, encoding="utf-8") as fh:
                text = fh.read()
            match = forbidden.search(text)
            if match is not None:
                self.fail(f"forbidden term/unverified claim {match.group(0)!r} found in {rel}")


if __name__ == "__main__":
    unittest.main()
