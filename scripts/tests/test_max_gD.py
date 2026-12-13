"""Max-test regression tests, group gD: terse-chat-check.py, harness-audit.py,
harness-prompt-lint.py, harness-orchestrate.py, recursive-improvement-check.py,
patch-harness-check.py and the deterministic-agent-harness reference stores.

Each test class names the defect it pins. Every test here failed on the
tree before the fix unless its name starts with test_guard_ (a guard:
already green, kept so the behaviour cannot drift).
"""
import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", ".."))
SCRIPTS = os.path.join(REPO_ROOT, "scripts")
TERSE = os.path.join(SCRIPTS, "terse-chat-check.py")
TERSE_SKILL = os.path.join(REPO_ROOT, "terse-agent-chat")

ARTIFACT = (
    "# Handoff: BOM-safe ingest\n\n## Architecture Diagram\n\n"
    "```mermaid\nflowchart LR\n  A[read_text] --> B[utf-8-sig decode] --> C[json parse]\n```\n\n"
    "## Plain-Language Walkthrough\n\nThe reader now strips a byte-order mark before parsing.\n\n"
    "## Specialist Detail\n\n"
    "- **Architecture:** one reader function in `src/ingest/io.py`.\n"
    "- **Models and tools:** no ML model; Python `3.13.1` standard library, `pytest 8.3.4`.\n"
    "- **Data:** 213 unit tests, 1 new fixture.\n"
    "- **Exact verified numbers:** `213 passed`, runtime `4.812 s`.\n\n"
    "## Preserved Working-Mode Record\n\n- `T1` decision\n- `T2` blocker\n- `T3` decision\n")


def record():
    return {
        "mode": "working",
        "working_turns": [
            {"id": "T1", "text": "- decision: pin parser to stdlib json; no third-party deps\n"
                                 "- path: src/ingest/parse.py\n- next: run tests/test_parse.py"},
            {"id": "T2", "text": "- number: 212 passed, 1 failed\n"
                                 "- blocker: tests/test_parse.py::test_bom fails on UTF-8 BOM input\n"
                                 "- next: strip BOM in read_text()"},
            {"id": "T3", "text": "- number: 213 passed; runtime 4.812 s\n"
                                 "- decision: decode with utf-8-sig\n- path: src/ingest/io.py"},
        ],
        "required_items": {
            "decisions": ["pin parser to stdlib json; no third-party deps", "decode with utf-8-sig"],
            "blockers": ["tests/test_parse.py::test_bom fails on UTF-8 BOM input"],
            "numbers": ["212 passed", "213 passed", "4.812 s"]},
        "verified_numbers": [{"exact": "4.812 s", "forbidden_rounded": ["4.8 s", "5 s"]}],
    }


def add(index, extra, rec=None):
    rec = rec or record()
    rec["working_turns"][index]["text"] += "\n" + extra
    return rec


def end_record():
    rec = record()
    rec.update(mode="end", deliverable_requested=True, end_artifact_text=ARTIFACT)
    return rec


def run_terse(payload, *args, files=None, env=None):
    """Write payload as record.json in a temp folder and run the checker.
    Returns (rc, findings or None, stdout, stderr)."""
    with tempfile.TemporaryDirectory(prefix="max-gD-") as d:
        path = os.path.join(d, "record.json")
        if isinstance(payload, dict):
            payload = json.dumps(payload, ensure_ascii=False)
        if isinstance(payload, str):
            payload = payload.encode("utf-8")
        with open(path, "wb") as f:
            f.write(payload)
        for rel, content in (files or {}).items():
            full = os.path.join(d, rel)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "wb") as f:
                f.write(content if isinstance(content, bytes) else content.encode("utf-8"))
        full_env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
        full_env.update(env or {})
        proc = subprocess.run([sys.executable, TERSE, path, "--json", *args],
                              capture_output=True, env=full_env, timeout=120)
        out = proc.stdout.decode("utf-8", "replace")
        err = proc.stderr.decode("utf-8", "replace")
        findings = None
        if proc.returncode in (0, 1) and out.strip().startswith("{"):
            findings = json.loads(out)["findings"]
        return proc.returncode, findings, out, err


class TerseCase(unittest.TestCase):
    def assert_passes(self, rec, **kw):
        rc, findings, out, err = run_terse(rec, **kw)
        self.assertEqual(rc, 0, out + err)
        self.assertEqual([f for f in findings if f["severity"] == "FAIL"], [], out)

    def assert_refused(self, rec, cid, needle="", **kw):
        rc, findings, out, err = run_terse(rec, **kw)
        self.assertEqual(rc, 1, "record passed, expected %s: %s%s" % (cid, out, err))
        hits = [f for f in findings if f["id"] == cid and needle in f["message"]]
        self.assertTrue(hits, "no %s finding with %r in: %s" % (cid, needle, out))


class TerseOpenersAndFiller(TerseCase):
    """Round 5: 'Sure, ...' and 'Certainly. ...' openers passed. The filler
    list only knew a few words followed by '!'."""

    def test_preamble_openers_are_filler(self):
        for line in ("- Sure, updating the parser now", "- Certainly. Parser pinned to stdlib.",
                     "- Of course, done", "- Absolutely - switching to utf-8-sig",
                     "- Got it. Running the tests.", "- Alright, let's fix the BOM case",
                     "- No problem, will pin the parser", "- Sure thing - pinning the parser",
                     "- decision: Certainly, the parser will be pinned",
                     "- Okay, reading the parser module first", "- Great, all tests pass now"):
            with self.subTest(line):
                self.assert_refused(add(0, line), "TAC-01", "conversational filler")

    def test_narration_recap_and_closers_are_filler(self):
        for line in ("- I'll start by reading the parser module", "- Let me check the tests first",
                     "- To recap, we pinned the parser and fixed the BOM case",
                     "- next: open PR. Hope this helps!", "- next: feel free to ask for the full log",
                     "- Thanks for your patience while the suite ran",
                     "- You're right, the BOM case was missed",
                     "- I apologize for the confusion about the BOM test",
                     "- decision: as mentioned earlier, the parser stays on stdlib json",
                     "- I've gone ahead and updated the reader",
                     "- Now let's look at why the BOM test fails", "- Good catch! The BOM was the cause"):
            with self.subTest(line):
                self.assert_refused(add(1, line), "TAC-01", "conversational filler")

    def test_filler_words_inside_verbatim_text_are_not_judged(self):
        for line in ("- path: src/hello/world.py, docs/hi there/README.md",
                     "- blocker: AssertionError: \"Hello! Let me know if you need help\" != banner at tests/test_ui.py:12",
                     "- blocker: `print('Hi there! Happy to help')` raises SyntaxError in py2 shim",
                     "- blocker: API returns 'Sure, here is your token' as text/plain, expected JSON",
                     "- next: add hello-world smoke test for the greeting route",
                     "- decision: keep the v1 endpoint as requested by the user in T1"):
            with self.subTest(line):
                self.assert_passes(add(0, line))

    def test_guard_words_inside_a_bullet_are_not_openers(self):
        self.assert_passes(add(0, "- next: make sure retries are idempotent; certainly not before T3"))
        self.assert_passes(add(2, "- result: OK, 213 passed"))


class TerseBulletStructure(TerseCase):
    """SKILL.md section 1 asks for short structured bullets. Any line that
    began with '- ' passed, whatever followed."""

    def test_bullet_without_a_label_fails(self):
        self.assert_refused(add(2, "- fixed the bug in the parser and reran everything"), "TAC-01", "label")

    def test_long_bullet_fails(self):
        line = ("- decision: after looking at the parser and the reader and the three call sites and the fixture "
                "files and the way the tests build their inputs it seemed cleaner to move the decoding into one "
                "helper so that every caller gets the same behaviour without having to remember the encoding")
        self.assert_refused(add(2, line), "TAC-01", "words")

    def test_star_bullets_nested_bullets_and_handoff_labels_pass(self):
        rec = record()
        rec["working_turns"][0]["text"] = rec["working_turns"][0]["text"].replace("- ", "* ")
        self.assert_passes(rec)
        self.assert_passes(add(2, "- Files Modified:\n  - src/ingest/io.py\n  - tests/test_parse.py\n"
                                  "- Decisions: decode with utf-8-sig\n- Next Step: open PR\n- Blockers: none"))

    def test_guard_non_ascii_content_passes(self):
        self.assert_passes(add(0, "- decision: استخدام مكتبة json القياسية فقط\n- blocker: 测试 test_bom 失败"))


class TerseVerbatimUnfenced(TerseCase):
    """The skill says diffs and exact stack traces stay verbatim; an
    unfenced unified diff and a JavaScript or Java trace were failed line by line."""

    def test_unfenced_unified_diff_passes_and_next_bullet_is_judged(self):
        diff = ("diff --git a/src/ingest/io.py b/src/ingest/io.py\n--- a/src/ingest/io.py\n+++ b/src/ingest/io.py\n"
                "@@ -12,5 +12,5 @@ def read_text(path):\n     path = Path(path)\n     # decode\n"
                "-    return path.read_text(encoding=\"utf-8\")\n+    return path.read_text(encoding=\"utf-8-sig\")\n"
                " \n def other():")
        self.assert_passes(add(2, diff + "\n- next: open PR"))
        self.assert_refused(add(2, diff + "\n- Sure, that is the whole change"), "TAC-01", "conversational filler")

    def test_unfenced_at_frame_trace_passes(self):
        trace = ("TypeError: Cannot read properties of undefined (reading 'map')\n"
                 "    at renderList (/app/src/list.js:14:22)\n    at Object.<anonymous> (/app/src/index.js:3:1)")
        self.assert_passes(add(1, trace + "\n- next: guard the list"))
        self.assert_refused(add(1, trace + "\nSo that is what went wrong."), "TAC-01", "non-bullet line")


class TerseBulkyOutput(TerseCase):
    """Section 1: offload bulky output, collapse passing tests to 'N passed',
    never reprint unchanged lines. No check looked inside a fence."""

    PASSING = "\n".join("tests/test_io.py::test_case_%d PASSED" % i for i in range(6))
    LOG = "\n".join("2026-12-12T10:00:%02d INFO worker heartbeat %d" % (i % 60, i) for i in range(80))

    def test_pasted_log_over_the_line_cap_fails(self):
        self.assert_refused(add(1, "```\n" + self.LOG + "\n```"), "TAC-09", "lines")

    def test_passing_test_lines_fail(self):
        self.assert_refused(add(2, "```\n" + self.PASSING + "\n```"), "TAC-09", "passing")
        unittest_lines = "\n".join("test_%d (tests.test_io.IoTest.test_%d) ... ok" % (i, i) for i in range(5))
        self.assert_refused(add(2, "```\n" + unittest_lines + "\n```"), "TAC-09", "passing")

    def test_diff_that_reprints_unchanged_lines_fails(self):
        ctx = "\n".join(" line %d of the unchanged file" % i for i in range(14))
        self.assert_refused(add(2, "```diff\n@@ -1,16 +1,16 @@\n" + ctx + "\n-old\n+new\n```"), "TAC-09", "unchanged")
        self.assert_refused(add(2, "```diff\n def read_text(path):\n     return Path(path).read_text()\n```"),
                            "TAC-09", "no added or removed line")

    def test_subagent_returns_are_held_to_the_same_rule(self):
        rec = record()
        rec["subagent_returns"] = [{"from": "test-runner", "text": self.PASSING + "\n213 passed"}]
        self.assert_refused(rec, "TAC-09", "passing")
        rec["subagent_returns"] = [{"from": "log-reader", "text": self.LOG}]
        self.assert_refused(rec, "TAC-09", "lines")
        rec["subagent_returns"] = [{"from": "test-runner", "text": "213 passed, 0 failed\nfailing paths: none"}]
        self.assert_passes(rec)

    def test_guard_failing_excerpt_and_default_context_diff_pass(self):
        self.assert_passes(add(1, "```\ntests/test_io.py::test_plain PASSED\ntests/test_io.py::test_crlf PASSED\n"
                                  "tests/test_io.py::test_bom FAILED\nE   UnicodeDecodeError: bad byte 0xff\n```"))
        self.assert_passes(add(2, "```diff\n@@ -9,7 +9,7 @@ from pathlib import Path\n \n \n def read_text(path):\n"
                                  "-    return Path(path).read_text(encoding=\"utf-8\")\n"
                                  "+    return Path(path).read_text(encoding=\"utf-8-sig\")\n \n \n def read_bytes(path):\n```"))


class TersePreservation(TerseCase):
    def test_exact_error_string_bucket_is_checked(self):
        rec = add(1, "- blocker: module left-pad not found")
        rec["required_items"]["errors"] = ["ERR_MODULE_NOT_FOUND: Cannot find package 'left-pad'"]
        self.assert_refused(rec, "TAC-02", "error")

    def test_unknown_bucket_and_empty_item_fail(self):
        rec = record()
        rec["required_items"]["decision"] = ["pin parser"]
        self.assert_refused(rec, "TAC-02", "unknown")
        rec = record()
        rec["required_items"]["numbers"].append("")
        self.assert_refused(rec, "TAC-02", "empty")


class TerseExactNumbers(TerseCase):
    """Section 2: never round. Only values listed by hand in
    forbidden_rounded were caught."""

    def test_approximate_numbers_fail(self):
        for line in ("- number: suite runtime ~4.9 s on CI", "- number: about 200 tests passed",
                     "- number: roughly 60% of rows changed", "- number: approx. 1,300 tests"):
            with self.subTest(line):
                self.assert_refused(add(2, line), "TAC-03", "approximate")

    def test_rounded_value_with_the_same_unit_fails_without_a_hand_list(self):
        rec = add(2, "- number: second run 4.81 s")
        rec["verified_numbers"] = [{"exact": "4.812 s"}]
        self.assert_refused(rec, "TAC-03", "4.81 s")

    def test_percentage_saving_claim_needs_a_source_type(self):
        self.assert_refused(add(2, "- number: terse mode saves 65% of output tokens"), "TAC-03", "source type")
        self.assert_passes(add(2, "- number: output tokens cut 8.5% (independent paired A/B)"))
        self.assert_passes(add(2, "- number: coverage 87.4% (`pytest --cov=src`)"))
        self.assert_passes(add(2, "- number: 59% of rows changed"))

    def test_guard_versions_and_exact_forms_pass(self):
        self.assert_passes(add(2, "- decision: pin pytest 8.3.4 and sqlite 3.45.1; python 3.13\n"
                                  "- number: recall 0.874; 1,285 tests; 3.70/5.0; lr 1e-4; 40/40 rows"))


class TerseSecondPass(TerseCase):
    """Found on a second, held-out probe pass after the rework."""

    def test_trailing_and_hedged_approximations_fail(self):
        for line in ("- number: 300 or so warnings left", "- number: 300ish rows per batch",
                     "- number: close to 300 s per run", "- number: just under 5 s",
                     "- number: on the order of 1200 rows", "- number: 40 files, give or take"):
            with self.subTest(line=line):
                self.assert_refused(add(1, line), "TAC-03", "approximate")

    def test_went_ahead_narration_is_filler(self):
        for line in ("- result: I went ahead and updated the reader", "- next: I'd be happy to add tests"):
            with self.subTest(line=line):
                self.assert_refused(add(1, line), "TAC-01", "conversational filler")

    def test_guard_bold_and_annotated_labels_and_tilde_versions_pass(self):
        for line in ("- **decision:** keep the stdlib parser", "- **next**: tag the release",
                     "- decision (final): keep the stdlib parser",
                     "- decision: pin the tilde range ~2.1.0 for the client",
                     "- result: sure enough, the flag was unset", "- result: no problem found in 14 files"):
            with self.subTest(line=line):
                self.assert_passes(add(1, line))


class TerseTurnRecord(TerseCase):
    """Section 2: the working record is append-only. Ids that were not
    'T<n>' were not checked at all, and a deleted turn left no trace."""

    def test_id_that_is_not_t_number_fails(self):
        rec = record()
        rec["working_turns"][1]["id"] = "turn-2"
        self.assert_refused(rec, "TAC-04", "T<number>")

    def test_gap_in_turn_ids_fails(self):
        rec = record()
        del rec["working_turns"][1]
        rec["required_items"] = {"decisions": [], "blockers": [], "numbers": []}
        self.assert_refused(rec, "TAC-04", "T2")

    def test_overwritten_or_deleted_earlier_turn_fails(self):
        rec = record()
        rec["previous_turns"] = copy.deepcopy(rec["working_turns"][:2])
        self.assert_passes(rec)
        rec["working_turns"][0]["text"] = rec["working_turns"][0]["text"].replace("stdlib json", "orjson")
        rec["required_items"]["decisions"] = ["decode with utf-8-sig"]
        self.assert_refused(rec, "TAC-04", "overwritten")
        rec = record()
        rec["previous_turns"] = copy.deepcopy(rec["working_turns"]) + [{"id": "T4", "text": "- blocker: CI out of disk"}]
        self.assert_refused(rec, "TAC-04", "T4")

    def test_turn_reference_must_be_a_whole_token_in_the_explainer(self):
        rec = record()
        rec["working_turns"] = [{"id": "T%d" % i, "text": "- number: step %d ok" % i} for i in range(1, 13)]
        rec["required_items"] = {"decisions": [], "blockers": [], "numbers": []}
        rec["verified_numbers"] = []
        rec.update(mode="end", deliverable_requested=True)
        rec["end_artifact_text"] = ARTIFACT.split("## Preserved")[0] + "## Preserved Working-Mode Record\n\n" + \
            ", ".join("`T%d`" % i for i in range(2, 13)) + "\n"
        self.assert_refused(rec, "TAC-04", "'T1'")

    def test_guard_window_of_later_turns_passes(self):
        rec = record()
        for turn, new in zip(rec["working_turns"], ("T7", "T8", "T9")):
            turn["id"] = new
        self.assert_passes(rec)


class TerseExplainer(TerseCase):
    """Section 4: one explainer, with a walkthrough and specialist detail.
    The topic check was a word search over the whole text."""

    def test_missing_walkthrough_section_fails(self):
        rec = end_record()
        rec["end_artifact_text"] = ARTIFACT.replace(
            "## Plain-Language Walkthrough\n\nThe reader now strips a byte-order mark before parsing.\n\n", "") + \
            "\nNo walkthrough was needed for this change.\n"
        self.assert_refused(rec, "TAC-05", "walkthrough")

    def test_topic_words_in_prose_are_not_sections(self):
        rec = end_record()
        rec["end_artifact_text"] = ARTIFACT.split("## Specialist Detail")[0] + \
            "## Notes\n\nThe tool validates the data model architecture and every verified number: 213 passed, 4.812 s.\n\n" \
            "## Preserved Working-Mode Record\n\n- `T1` `T2` `T3`\n"
        self.assert_refused(rec, "TAC-05", "models/tools")
        self.assert_refused(rec, "TAC-05", "topic: data")

    def test_models_and_tools_need_a_pinned_version(self):
        rec = end_record()
        rec["end_artifact_text"] = ARTIFACT.replace("no ML model; Python `3.13.1` standard library, `pytest 8.3.4`.",
                                                    "no ML model; Python standard library and pytest.")
        self.assert_refused(rec, "TAC-05", "pinned version")

    def test_two_explainers_fail(self):
        rec = end_record()
        rec["end_artifact_path"] = "out/handoff.md"
        self.assert_refused(rec, "TAC-05", "one explainer", files={"out/handoff.md": ARTIFACT})

    def test_explainer_that_is_not_utf8_fails(self):
        rec = record()
        rec.update(mode="end", deliverable_requested=True, end_artifact_path="out/handoff.md")
        self.assert_refused(rec, "TAC-05", "UTF-8", files={"out/handoff.md": ARTIFACT.encode("utf-16")})

    def test_explainer_in_working_mode_is_checked_for_content(self):
        rec = record()
        rec.update(deliverable_requested=True, end_artifact_text="# Notes\n\nAll done.\n")
        self.assert_refused(rec, "TAC-05", "diagram")

    def test_guard_complete_explainers_pass(self):
        self.assert_passes(end_record())
        rec = record()
        rec.update(mode="end", deliverable_requested=True, end_artifact_path="out/handoff.md")
        self.assert_passes(rec, files={"out/handoff.md": ARTIFACT})
        demo = record()
        demo.update(mode="end", deliverable_requested=True,
                    end_artifact_path=os.path.join(TERSE_SKILL, "references", "end-mode-demo.md").replace("\\", "/"))
        demo["verified_numbers"] = [{"exact": "0.142 s"}]
        rc, findings, out, err = run_terse(demo)
        self.assertEqual([f["id"] for f in findings if f["id"] == "TAC-05"], [], out)


class TerseBeforeAfter(TerseCase):
    BEFORE = "Sure! I looked at the parser.\nIt now decodes with utf-8-sig and 213 tests pass.\n"
    AFTER = "- decision: decode with utf-8-sig\n- number: 213 passed\n"

    def ba(self, **over):
        rec = record()
        rec["before_after"] = dict({"before_text": self.BEFORE, "after_text": self.AFTER, "before_lines": 2,
                                    "before_words": 15, "after_lines": 2, "after_words": 9}, **over)
        return rec

    def test_before_after_without_reported_counts_fails(self):
        rec = record()
        rec["before_after"] = {"before_text": self.BEFORE, "after_text": self.AFTER}
        self.assert_refused(rec, "TAC-06", "before_lines")

    def test_boolean_count_is_not_a_count(self):
        rec = record()
        rec["before_after"] = {"before_text": "one\n", "after_text": "x\n", "before_lines": True,
                               "before_words": True, "after_lines": True, "after_words": True}
        self.assert_refused(rec, "TAC-06", "whole number")

    def test_after_not_shorter_warns_and_strict_fails(self):
        rec = self.ba(before_text=self.AFTER, after_text=self.BEFORE, before_lines=2, before_words=9,
                      after_lines=2, after_words=15)
        rc, findings, out, err = run_terse(rec)
        self.assertEqual(rc, 0, out + err)
        self.assertTrue([f for f in findings if f["id"] == "TAC-06" and f["severity"] == "WARN"], out)
        self.assertEqual(run_terse(rec, "--strict")[0], 1)

    def test_guard_matching_counts_pass(self):
        self.assert_passes(self.ba())


class TerseHandoff(TerseCase):
    """Section 2: a handoff has four fixed typed fields and holds only what
    changed. The record had no place for a handoff, so nothing checked it."""

    OK = {"Files Modified": ["src/ingest/io.py"], "Decisions": ["decode with utf-8-sig"],
          "Next Step": "open PR", "Blockers": []}

    def with_handoff(self, handoff, previous=None):
        rec = record()
        rec["handoff"] = handoff
        if previous is not None:
            rec["previous_handoff"] = previous
        return rec

    def test_missing_field_extra_prose_field_and_prose_string_fail(self):
        self.assert_refused(self.with_handoff({k: v for k, v in self.OK.items() if k != "Next Step"}), "TAC-07", "Next Step")
        self.assert_refused(self.with_handoff(dict(self.OK, Summary="We pinned the parser, then fixed the BOM.")),
                            "TAC-07", "Summary")
        self.assert_refused(self.with_handoff("Pinned the parser, fixed the BOM bug."), "TAC-07", "object")

    def test_files_must_be_named(self):
        self.assert_refused(self.with_handoff(dict(self.OK, **{"Files Modified": ["several files in the ingest package"]})),
                            "TAC-07", "path")

    def test_decision_repeated_from_the_previous_handoff_fails(self):
        previous = {"Files Modified": ["src/ingest/parse.py"], "Decisions": ["pin parser to stdlib json"],
                    "Next Step": "run tests", "Blockers": []}
        self.assert_passes(self.with_handoff(self.OK, previous))
        repeated = dict(self.OK, Decisions=["pin parser to stdlib json", "decode with utf-8-sig"])
        self.assert_refused(self.with_handoff(repeated, previous), "TAC-07", "previous handoff")


class TerseTargetedReads(TerseCase):
    """Section 1: targeted reads only, never a full file or snapshot,
    never an unchanged file twice. Nothing checked it."""

    def reads(self, *entries):
        rec = record()
        rec["reads"] = list(entries)
        return rec

    def test_full_file_and_snapshot_reads_fail(self):
        self.assert_refused(self.reads({"turn": "T1", "path": "src/ingest/parse.py", "scope": "full"}), "TAC-08", "full")
        self.assert_refused(self.reads({"turn": "T1", "path": "https://example.test/pricing", "scope": "snapshot"}),
                            "TAC-08", "snapshot")

    def test_reread_of_an_unchanged_file_fails(self):
        one = {"turn": "T1", "path": "src/ingest/parse.py", "scope": "range", "lines": "1-60"}
        self.assert_refused(self.reads(one, dict(one, turn="T2")), "TAC-08", "unchanged")
        self.assert_passes(self.reads(one, dict(one, turn="T2", changed=True)))
        self.assert_passes(self.reads(one, {"turn": "T2", "path": "src/ingest/io.py", "scope": "grep", "pattern": "read_text"}))


class TerseReportsWhatItDidNotCheck(TerseCase):
    """A passing run said 'TAC-01..TAC-06 passed' whatever the record
    held; --strict did nothing because no finding was ever a warning; the
    self-test said six rules were verified after running one good record."""

    def test_ok_line_names_the_optional_checks_that_did_not_run(self):
        with tempfile.TemporaryDirectory(prefix="max-gD-") as d:
            path = os.path.join(d, "record.json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(record(), f)
            proc = subprocess.run([sys.executable, TERSE, path], capture_output=True, text=True, timeout=60,
                                  env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("not checked", proc.stdout)
        for name in ("handoff", "reads", "before_after"):
            self.assertIn(name, proc.stdout)
        self.assertTrue(proc.stdout.isascii(), proc.stdout)

    def test_unknown_top_level_key_warns_and_strict_fails(self):
        rec = record()
        rec["handof"] = {"Decisions": []}
        rc, findings, out, err = run_terse(rec)
        self.assertEqual(rc, 0, out + err)
        self.assertTrue([f for f in findings if f["severity"] == "WARN" and "handof" in f["message"]], out)
        self.assertEqual(run_terse(rec, "--strict")[0], 1)

    def test_self_test_runs_a_failing_record_for_every_rule(self):
        proc = subprocess.run([sys.executable, TERSE, "--self-test"], capture_output=True, text=True, timeout=60,
                              env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertIn("TAC-01..TAC-09", proc.stdout)
        self.assertIn("9/9", proc.stdout)


class TerseDocsMatchCode(unittest.TestCase):
    """Round 4 and 5: the record format was documented only in the source."""

    def read(self, *parts):
        with open(os.path.join(TERSE_SKILL, *parts), encoding="utf-8") as f:
            return f.read()

    def test_record_format_reference_exists_and_names_every_field(self):
        text = self.read("references", "record-format.md")
        for field in ("working_turns", "required_items", "verified_numbers", "forbidden_rounded", "expected_turn_ids",
                      "previous_turns", "deliverable_requested", "end_artifact_text", "end_artifact_path",
                      "before_after", "handoff", "previous_handoff", "reads", "subagent_returns", "mode"):
            self.assertIn("`%s`" % field, text, field)
        for cid in range(1, 10):
            self.assertIn("TAC-0%d" % cid, text)

    def test_skill_names_the_nine_rules_the_reference_and_the_human_checks(self):
        text = self.read("SKILL.md")
        self.assertIn("TAC-01`–`TAC-09", text)
        self.assertIn("references/record-format.md", text)
        self.assertIn("not checked by the script", text)
        self.assertNotIn("TAC-06`)", text)

    def test_thresholds_in_the_docs_are_the_ones_in_the_code(self):
        with open(TERSE, encoding="utf-8") as f:
            code = f.read()
        ref = self.read("references", "record-format.md")
        for name, value in (("MAX_BULLET_WORDS", "40"), ("MAX_VERBATIM_LINES", "50"),
                            ("MAX_PASSING_LINES", "2"), ("MAX_CONTEXT_RUN", "6")):
            self.assertIn("%s = %s" % (name, value), code)
            self.assertIn("`%s`" % value, ref, name)


# --------------------------------------------------------------------------
# harness-audit.py
# --------------------------------------------------------------------------

AUDIT = os.path.join(SCRIPTS, "harness-audit.py")
AUDIT_SETTINGS = {
    "permissions": {"deny": ["Bash(rm -rf:*)"]},
    "hooks": {"PreToolUse": [{"matcher": "Bash", "hooks": [
        {"type": "command", "command": "python3 scripts/hooks/deny-write-prod.py"}]}]},
}
AUDIT_LOG = "2026-11-30T09:14:02Z hook=deny-write-prod tool=Bash decision=denied\n"
BYPASS = json.dumps({"permissions": {"defaultMode": "bypassPermissions"}})


def audit_tree(**over):
    tree = {
        "CLAUDE.md": "# Project\n\nGoal: see GOAL.md.\n",
        "AGENTS.md": "# Rules\n\n- Never write to prod.\n",
        "skills/release/SKILL.md": "# Release\n",
        ".claude/commands/ship.md": "Run the release checklist.\n",
        ".claude/agents/reviewer.md": "You review diffs.\n",
        ".mcp.json": json.dumps({"mcpServers": {"docs": {"command": "docs-server"}}}),
        ".claude/settings.json": json.dumps(AUDIT_SETTINGS),
        ".claude/hooks.log": AUDIT_LOG,
        "GOAL.md": "Ship the importer.\n",
        "PROGRESS.md": "- done: parser\n",
        "scripts/check.sh": "#!/bin/sh\npytest -q\n",
    }
    for key, value in over.items():
        if value is None:
            tree.pop(key, None)
        else:
            tree[key] = value
    return tree


def run_audit(tree, *args, env=None):
    """Write the tree into a temp folder, audit it with --json.
    Returns (rc, {check id: severity}, {check id: message}, stdout, stderr)."""
    with tempfile.TemporaryDirectory(prefix="max-gD-") as d:
        for rel, content in tree.items():
            full = os.path.join(d, *rel.split("/"))
            os.makedirs(os.path.dirname(full), exist_ok=True)
            with open(full, "wb") as f:
                f.write(content if isinstance(content, bytes) else content.encode("utf-8"))
        full_env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
        full_env.update(env or {})
        proc = subprocess.run([sys.executable, AUDIT, d, "--json", *args],
                              capture_output=True, env=full_env, timeout=120)
        out = proc.stdout.decode("utf-8", "replace")
        err = proc.stderr.decode("utf-8", "replace")
        sev, msg = {}, {}
        if out.strip().startswith("{"):
            for f in json.loads(out)["findings"]:
                sev[f["id"]] = f["severity"]
                msg[f["id"]] = f["message"]
        return proc.returncode, sev, msg, out, err


class AuditBypassInAnySettingsFile(unittest.TestCase):
    """Round 5: bypassPermissions in .claude/settings.local.json was missed
    because only the first settings file found was read."""

    def test_bypass_in_settings_local_fails(self):
        rc, sev, msg, out, err = run_audit(audit_tree(**{".claude/settings.local.json": BYPASS}))
        self.assertEqual(rc, 1, out + err)
        self.assertEqual(sev.get("HAR-07"), "FAIL", out)
        self.assertIn("settings.local.json", msg["HAR-07"])
        self.assertIn("bypassPermissions", msg["HAR-07"])

    def test_bypass_in_root_settings_fails(self):
        rc, sev, msg, out, err = run_audit(audit_tree(**{"settings.json": BYPASS}))
        self.assertEqual((rc, sev.get("HAR-07")), (1, "FAIL"), out + err)

    def test_bypass_behind_a_byte_order_mark_fails(self):
        rc, sev, msg, out, err = run_audit(
            audit_tree(**{".claude/settings.local.json": b"\xef\xbb\xbf" + BYPASS.encode()}))
        self.assertEqual((rc, sev.get("HAR-07")), (1, "FAIL"), out + err)

    def test_second_settings_file_that_cannot_be_read_fails_closed(self):
        for name, raw in (("utf-16", BYPASS.encode("utf-16")), ("not json", b"{permissions: }")):
            with self.subTest(case=name):
                rc, sev, msg, out, err = run_audit(audit_tree(**{".claude/settings.local.json": raw}))
                self.assertEqual((rc, sev.get("HAR-07")), (1, "FAIL"), out + err)
                self.assertIn("settings.local.json", msg["HAR-07"])
                self.assertIn("cannot tell", msg["HAR-07"])

    def test_guard_clean_local_settings_pass(self):
        rc, sev, msg, out, err = run_audit(
            audit_tree(**{".claude/settings.local.json": json.dumps({"permissions": {"allow": ["Bash(ls:*)"]}})}))
        self.assertEqual((rc, sev.get("HAR-07")), (0, "PASS"), out + err)


class AuditSettingsShape(unittest.TestCase):
    def test_settings_that_are_not_an_object_do_not_pass(self):
        for raw in ("[]", "null", '"default"', "3"):
            with self.subTest(raw=raw):
                rc, sev, msg, out, err = run_audit(audit_tree(**{".claude/settings.json": raw}))
                self.assertEqual(rc, 1, out + err)
                self.assertNotEqual(sev.get("HAR-07"), "PASS", out)
                self.assertIn("JSON object", msg["HAR-07"])

    def test_settings_with_a_byte_order_mark_are_read(self):
        raw = b"\xef\xbb\xbf" + json.dumps(AUDIT_SETTINGS).encode()
        rc, sev, msg, out, err = run_audit(audit_tree(**{".claude/settings.json": raw}))
        self.assertEqual((rc, sev.get("HAR-07"), sev.get("HAR-08")), (0, "PASS", "PASS"), out + err)


class AuditCheckScriptName(unittest.TestCase):
    """Round 5: HAR-11 counted checkbox.ts as a check script."""

    def test_lookalike_names_are_not_check_scripts(self):
        for rel in ("src/ui/checkbox.ts", "src/checkout.js", "src/checksum.py", "lib/checkpoint.py",
                    "src/checker_board.js"):
            with self.subTest(rel=rel):
                rc, sev, msg, out, err = run_audit(audit_tree(**{"scripts/check.sh": None, rel: "x = 1\n"}))
                self.assertEqual(sev.get("HAR-11"), "WARN", out + err)

    def test_empty_check_script_does_not_count(self):
        rc, sev, msg, out, err = run_audit(audit_tree(**{"scripts/check.sh": ""}))
        self.assertEqual(sev.get("HAR-11"), "WARN", out + err)

    def test_npm_placeholder_test_command_does_not_count(self):
        pkg = json.dumps({"scripts": {"test": "echo \"Error: no test specified\" && exit 1"}})
        rc, sev, msg, out, err = run_audit(audit_tree(**{"scripts/check.sh": None, "package.json": pkg}))
        self.assertEqual(sev.get("HAR-11"), "WARN", out + err)

    def test_guard_real_check_names_count(self):
        for rel in ("check.sh", "tools/check_all.py", "scripts/check-types.ts", "ci/checks.sh",
                    "scripts/check.lint.js"):
            with self.subTest(rel=rel):
                rc, sev, msg, out, err = run_audit(audit_tree(**{"scripts/check.sh": None, rel: "exit 0\n"}))
                self.assertEqual(sev.get("HAR-11"), "PASS", out + err)
        pkg = json.dumps({"scripts": {"test": "vitest run"}})
        rc, sev, msg, out, err = run_audit(audit_tree(**{"scripts/check.sh": None, "package.json": pkg}))
        self.assertEqual(sev.get("HAR-11"), "PASS", out + err)


class AuditFilesThatHoldNothing(unittest.TestCase):
    """Round 5: bytes that do not decode were dropped (errors="ignore"), and
    a file of blank lines counted as a pillar that is there."""

    def test_blank_or_nul_only_files_are_not_present(self):
        for cid, rel in (("HAR-01", "CLAUDE.md"), ("HAR-02", "AGENTS.md"), ("HAR-09", "GOAL.md"),
                         ("HAR-10", "PROGRESS.md")):
            for label, raw in (("blank", b"\n \n\t\n"), ("nul", b"\x00" * 64)):
                with self.subTest(check=cid, content=label):
                    rc, sev, msg, out, err = run_audit(audit_tree(**{rel: raw}))
                    self.assertEqual(sev.get(cid), "WARN", out + err)

    def test_file_that_is_not_utf8_is_reported_not_counted(self):
        rc, sev, msg, out, err = run_audit(audit_tree(**{"CLAUDE.md": "# Project\n".encode("utf-16")}))
        self.assertEqual(sev.get("HAR-01"), "WARN", out + err)
        self.assertIn("not UTF-8", msg["HAR-01"])
        self.assertIn("CLAUDE.md", json.loads(out).get("unreadable", []), out)

    def test_text_output_names_the_file_it_could_not_read(self):
        with tempfile.TemporaryDirectory(prefix="max-gD-") as d:
            for rel, content in audit_tree(**{"GOAL.md": "Ship\n".encode("utf-16")}).items():
                full = os.path.join(d, *rel.split("/"))
                os.makedirs(os.path.dirname(full), exist_ok=True)
                with open(full, "wb") as f:
                    f.write(content if isinstance(content, bytes) else content.encode("utf-8"))
            proc = subprocess.run([sys.executable, AUDIT, d], capture_output=True, timeout=120,
                                  env=dict(os.environ, PYTHONIOENCODING="utf-8"))
            out = proc.stdout.decode("utf-8")
            self.assertIn("not read", out)
            self.assertIn("GOAL.md", out.split("not read", 1)[1])

    def test_empty_command_agent_and_skill_files_do_not_count(self):
        for cid, rel in (("HAR-03", "skills/release/SKILL.md"), ("HAR-04", ".claude/commands/ship.md"),
                         ("HAR-05", ".claude/agents/reviewer.md")):
            with self.subTest(check=cid):
                rc, sev, msg, out, err = run_audit(audit_tree(**{rel: ""}))
                self.assertEqual(sev.get(cid), "WARN", out + err)

    def test_guard_bom_crlf_and_non_ascii_files_count(self):
        tree = audit_tree(**{"CLAUDE.md": b"\xef\xbb\xbf# \xd9\x85\xd8\xb4\xd8\xb1\xd9\x88\xd8\xb9\r\n",
                             "GOAL.md": "\u6d4b\u8bd5 \u76ee\u6807\r\n"})
        rc, sev, msg, out, err = run_audit(tree, "--strict")
        self.assertEqual(rc, 0, out + err)


class AuditFailedTestResultIsNoEvidence(unittest.TestCase):
    """A test-result file whose case FAILED was credited as a hooks log,
    because .txt and .json are also log extensions."""

    def test_failed_result_file_is_not_a_recorded_denial(self):
        result = "test_deny_write_prod: deny-write-prod blocked write to s3://prod ... FAILED\n"
        for rel in ("reports/hook-test-results.txt", "reports/test-output.json", "reports/results.log"):
            with self.subTest(rel=rel):
                rc, sev, msg, out, err = run_audit(audit_tree(**{".claude/hooks.log": None, rel: result}))
                self.assertEqual((rc, sev.get("HAR-08")), (1, "FAIL"), out + err)

    def test_guard_passed_result_file_and_error_level_log_line_count(self):
        result = "test_deny_write_prod: deny-write-prod blocked write to s3://prod ... ok\n"
        rc, sev, msg, out, err = run_audit(
            audit_tree(**{".claude/hooks.log": None, "reports/hook-test-results.txt": result}))
        self.assertEqual((rc, sev.get("HAR-08")), (0, "PASS"), out + err)
        log = "[ERROR] hook=deny-write-prod blocked Bash write to prod\n"
        rc, sev, msg, out, err = run_audit(audit_tree(**{".claude/hooks.log": log}))
        self.assertEqual((rc, sev.get("HAR-08")), (0, "PASS"), out + err)


# --------------------------------------------------------------------------
# harness-prompt-lint.py
# --------------------------------------------------------------------------

LINT = os.path.join(SCRIPTS, "harness-prompt-lint.py")
LINT_CHECKS = (
    "# Checks\n\n| step | requirement | verdict | evidence |\n| --- | --- | --- | --- |\n"
    "| 1 | parser reads BOM files | pass | `pytest tests/test_parse.py -q`: 213 passed, logs/t3.txt |\n"
    "| 2 | importer writes region | fail | logs/import.txt line 88: KeyError 'region' |\n"
    "| 3 | docs updated | unresolved | |\n")
LINT_PROGRESS = (
    "# Progress\n\n## Plan\n\nplan.md, approved 2026-11-28.\n\n## Steps\n\n- done: 1\n- running: 2\n- blocked: none\n\n"
    "## Outputs\n\n- src/ingest/io.py\n\n## Decisions\n\n- decode with utf-8-sig, Windows editors write a BOM.\n\n"
    "## Open issues\n\n- step 2 fails.\n\n## Next action\n\nFix step 2 only.\n")


def lint_rows(*lines):
    return "| step | requirement | verdict | evidence |\n| --- | --- | --- | --- |\n" + "\n".join(lines) + "\n"


def run_lint(checks=LINT_CHECKS, progress=LINT_PROGRESS, *args, env=None, as_json=True):
    with tempfile.TemporaryDirectory(prefix="max-gD-") as d:
        for name, content in (("checks.md", checks), ("progress.md", progress)):
            if content is None:
                continue
            with open(os.path.join(d, name), "wb") as f:
                f.write(content if isinstance(content, bytes) else content.encode("utf-8"))
        full_env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1")
        full_env.update(env or {})
        proc = subprocess.run([sys.executable, LINT, d, *(["--json"] if as_json else []), *args],
                              capture_output=True, env=full_env, timeout=120)
        out = proc.stdout.decode("utf-8", "replace")
        err = proc.stderr.decode("utf-8", "replace")
        ids = [f["id"] for f in json.loads(out)["findings"]] if as_json and out.strip().startswith("{") else []
        return proc.returncode, ids, out, err


class LintFailsClosedOnBytes(unittest.TestCase):
    """Round 5: bytes that are not UTF-8 were replaced and the file passed."""

    def test_checks_with_a_byte_that_is_not_utf8_is_exit_2(self):
        raw = LINT_CHECKS.encode().replace(b"KeyError", b"caf\xe9 KeyError")
        rc, ids, out, err = run_lint(checks=raw)
        self.assertEqual(rc, 2, out + err)
        self.assertIn("not UTF-8", err)
        self.assertIn("checks.md", err)
        self.assertNotIn("Traceback", err)

    def test_utf16_files_are_exit_2_not_a_format_finding(self):
        for which in ("checks", "progress"):
            with self.subTest(file=which):
                kw = {which: (LINT_CHECKS if which == "checks" else LINT_PROGRESS).encode("utf-16")}
                rc, ids, out, err = run_lint(**kw)
                self.assertEqual(rc, 2, out + err)
                self.assertIn("not UTF-8", err)

    def test_guard_byte_order_mark_and_crlf_pass(self):
        rc, ids, out, err = run_lint(b"\xef\xbb\xbf" + LINT_CHECKS.replace("\n", "\r\n").encode(),
                                     b"\xef\xbb\xbf" + LINT_PROGRESS.replace("\n", "\r\n").encode())
        self.assertEqual((rc, ids), (0, []), out + err)


class LintChecksTable(unittest.TestCase):
    def test_header_with_no_rows_fails(self):
        rc, ids, out, err = run_lint(checks="| step | requirement | verdict | evidence |\n| --- | --- | --- | --- |\n")
        self.assertEqual((rc, ids), (1, ["HPL-01"]), out + err)
        self.assertIn("no rows", out)

    def test_rows_without_outer_pipes_are_checked(self):
        table = "step | requirement | verdict | evidence\n--- | --- | --- | ---\n1 | builds | sort of | logs/build.txt\n"
        rc, ids, out, err = run_lint(checks=table)
        self.assertEqual((rc, ids), (1, ["HPL-02"]), out + err)

    def test_table_inside_a_code_fence_is_not_the_table(self):
        rc, ids, out, err = run_lint(checks="# Checks\n\n```\n" + LINT_CHECKS + "```\n")
        self.assertEqual((rc, ids), (1, ["HPL-01"]), out + err)

    def test_second_table_and_decorated_verdicts_pass(self):
        for name, checks in (
                ("second table", LINT_CHECKS + "\n## Stage 2\n\n" + lint_rows("| 4 | lint clean | pass | `ruff check .` exit 0 |")),
                ("bold verdict", LINT_CHECKS.replace("| pass |", "| **pass** |")),
                ("code verdict", LINT_CHECKS.replace("| unresolved |", "| `unresolved` |")),
                ("escaped pipe", lint_rows("| 1 | count | pass | `wc -l a.csv \\| tee logs/c.txt`: 12 |")),
                ("pipe in code", lint_rows("| 1 | filter | pass | `grep region db/schema.sql | wc -l` printed 3 |"))):
            with self.subTest(case=name):
                rc, ids, out, err = run_lint(checks=checks)
                self.assertEqual((rc, ids), (0, []), out + err)

    def test_bad_verdict_in_the_second_table_is_found(self):
        checks = LINT_CHECKS + "\n## Stage 2\n\n" + lint_rows("| 4 | lint clean | passed-ish | ruff exit 0 |")
        rc, ids, out, err = run_lint(checks=checks)
        self.assertEqual((rc, ids), (1, ["HPL-02"]), out + err)


class LintVagueEvidence(unittest.TestCase):
    """Round 5: 35 of 38 placeholder evidences passed. Evidence made only
    of words such as 'tests pass' or 'looks good' names nothing observable."""

    VAGUE = ("tests pass", "it works", "looks good", "verified", "checked", "ran it", "LGTM", "confirmed",
             "tested manually", "see logs", "all good", "should be fine", "works on my machine", "trust me",
             "as expected", "no issues found", "everything works correctly", "reviewed", "self-evident",
             "\u2714 done", "I checked it", "probably fine", "seems to work", "completed successfully",
             "same as above")

    def test_pass_with_only_vague_words_fails(self):
        for evidence in self.VAGUE:
            with self.subTest(evidence=evidence):
                rc, ids, out, err = run_lint(checks=lint_rows("| 1 | builds | pass | %s |" % evidence))
                self.assertEqual((rc, ids), (1, ["HPL-03"]), out + err)

    MORE = ("all green", "behaves as expected", "double-checked", "reviewed and approved", "nothing to report",
            "checked twice, still good", "the usual checks were done", "no regressions", "nothing broke",
            "all clear", "smoke tested", "sanity checked", "works great", "everything is in order",
            "definitely works", "validated and accepted")

    def test_more_vague_wordings_fail(self):
        # From a hold-out run made after the first fix: 7 of 18 vague evidences still passed.
        for evidence in self.MORE:
            with self.subTest(evidence=evidence):
                rc, ids, out, err = run_lint(checks=lint_rows("| 1 | builds | pass | %s |" % evidence))
                self.assertEqual((rc, ids), (1, ["HPL-03"]), out + err)

    def test_skill_says_the_word_list_is_closed(self):
        with open(os.path.join(REPO_ROOT, "harness-prompt", "SKILL.md"), "r", encoding="utf-8") as f:
            text = f.read()
        self.assertTrue("closed list" in text and "still reads the evidence" in text,
                        "SKILL.md must say the vague-word list is closed and a person still reads the evidence column")

    def test_guard_evidence_that_names_something_passes(self):
        for evidence in ("user approved the plan in chat", "logs/build.txt exit 0", "213 passed",
                         "https://ci.example.test/runs/8841", "commit 3f9a2c1", "screenshot out/banner.png",
                         "Dana read the saved file and signed off", "`make check` printed OK",
                         "\u6d4b\u8bd5 \u901a\u8fc7, \u65e5\u5fd7 logs/ui.txt"):
            with self.subTest(evidence=evidence):
                rc, ids, out, err = run_lint(checks=lint_rows("| 1 | builds | pass | %s |" % evidence))
                self.assertEqual((rc, ids), (0, []), out + err)


class LintSummaryIsNotAllPassed(unittest.TestCase):
    """Round 5: a table of 15 unresolved rows printed 'all checks passed'.
    Unresolved rows keep the format (the skill: missing evidence stays
    visible), so the exit stays 0, but the line must count the verdicts."""

    def test_ok_line_counts_verdicts_and_is_ascii(self):
        checks = lint_rows(*("| %d | requirement %d | unresolved | |" % (i, i) for i in range(15)))
        rc, ids, out, err = run_lint(checks=checks, as_json=False)
        self.assertEqual(rc, 0, out + err)
        self.assertNotIn("all checks passed", out)
        self.assertIn("15 unresolved", out)
        self.assertIn("0 pass", out)
        self.assertIn("format", out)
        out.encode("ascii")

    def test_json_carries_the_verdict_counts(self):
        rc, ids, out, err = run_lint()
        self.assertEqual(json.loads(out).get("verdicts"), {"pass": 1, "fail": 1, "unresolved": 1}, out)


class LintProgressSections(unittest.TestCase):
    def test_setext_headings_and_bold_labels_are_sections(self):
        setext = ("Progress\n========\n\nPlan\n----\nplan.md\n\nSteps\n-----\n- done: 1\n\nOutputs\n-------\n- out/a.md\n\n"
                  "Decisions\n---------\n- none yet\n\nOpen issues\n-----------\n- none\n\nNext action\n-----------\nRun step 2.\n")
        labels = ("**Plan:** plan.md\n\n**Steps done, running and blocked:** done 1\n\n**Outputs:** out/a.md\n\n"
                  "**Decisions:** keep stdlib json\n\n**Open issues:** none\n\n**Next action:** run step 2\n")
        for name, progress in (("setext", setext), ("labels", labels)):
            with self.subTest(shape=name):
                rc, ids, out, err = run_lint(progress=progress)
                self.assertEqual((rc, ids), (0, []), out + err)

    def test_a_heading_that_only_contains_the_letters_is_not_the_section(self):
        for old, new in (("## Plan", "## Explanation"), ("## Open issues", "## Tissues"),
                         ("## Outputs", "## Throughputs"), ("## Decisions", "## Indecisions")):
            with self.subTest(heading=new):
                rc, ids, out, err = run_lint(progress=LINT_PROGRESS.replace(old, new))
                self.assertEqual((rc, ids), (1, ["HPL-04"]), out + err)

    def test_tilde_fence_over_the_limit_fails(self):
        log = "\n~~~\n" + "\n".join("log line %d" % i for i in range(120)) + "\n~~~\n"
        rc, ids, out, err = run_lint(progress=LINT_PROGRESS + log)
        self.assertEqual((rc, ids), (1, ["HPL-05"]), out + err)


# --------------------------------------------------------------------------
# harness-orchestrate.py
# --------------------------------------------------------------------------

ORCH = os.path.join(SCRIPTS, "harness-orchestrate.py")


def orch_record():
    return {
        "run": "importer", "ceiling": 200.0, "next_call_max_cost": 5.0,
        "sprints": [
            {"id": "sprint-1", "planner_spec": "spec.md", "contract": "contracts/s1.md", "generator_output": "app/",
             "attempts": [{"verdict": "fail", "cost": 12.5, "evidence": "notes/s1-a1.md: login button dead"},
                          {"verdict": "pass", "cost": 10.0, "evidence": "shots/s1-a2.png, logs/s1-a2.txt 14 passed"}],
             "status": "passed", "handoff": None},
            {"id": "sprint-2", "planner_spec": "spec.md", "contract": "contracts/s2.md", "generator_output": "app/",
             "attempts": [{"verdict": "fail", "cost": 9.0, "evidence": "notes/s2-a1.md: export drops rows"},
                          {"verdict": "fail", "cost": 9.5, "evidence": "notes/s2-a2.md: export drops rows"},
                          {"verdict": "fail", "cost": 8.0, "evidence": "notes/s2-a3.md: export drops rows"}],
             "status": "blocked",
             "handoff": {"objections": "export drops rows over 5000", "attempts_spent": 3,
                         "last_failing_evidence": "notes/s2-a3.md", "decision": "change the contract or drop export"}},
        ],
    }


def run_orch(payload, *args):
    with tempfile.TemporaryDirectory(prefix="max-gD-") as d:
        path = os.path.join(d, "run.json")
        if isinstance(payload, dict):
            payload = json.dumps(payload, ensure_ascii=False)
        with open(path, "wb") as f:
            f.write(payload if isinstance(payload, bytes) else payload.encode("utf-8"))
        proc = subprocess.run([sys.executable, ORCH, path, "--json", *args], capture_output=True, timeout=120,
                              env=dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1"))
        out = proc.stdout.decode("utf-8", "replace")
        err = proc.stderr.decode("utf-8", "replace")
        ids = [f["id"] for f in json.loads(out)["findings"]] if out.strip().startswith("{") else []
        return proc.returncode, ids, out, err


class OrchEvidenceOnEveryAttempt(unittest.TestCase):
    """ORC-01 says every attempt carries a verdict with evidence and a
    cost; the code asked for evidence on pass attempts only, and took a
    blank string or true as evidence."""

    def test_fail_attempt_without_evidence_fails(self):
        for label, change in (("missing", lambda a: a.pop("evidence")), ("blank", lambda a: a.update(evidence="  ")),
                              ("ellipsis", lambda a: a.update(evidence="\u2026")), ("tbd", lambda a: a.update(evidence="TBD"))):
            with self.subTest(evidence=label):
                rec = orch_record()
                change(rec["sprints"][1]["attempts"][0])
                rc, ids, out, err = run_orch(rec)
                self.assertEqual((rc, ids), (1, ["ORC-01"]), out + err)

    def test_pass_attempt_with_blank_placeholder_or_non_text_evidence_fails(self):
        for evidence in ("   ", "TBD", "n/a", True, 1, ["x"]):
            with self.subTest(evidence=evidence):
                rec = orch_record()
                rec["sprints"][0]["attempts"][1]["evidence"] = evidence
                rc, ids, out, err = run_orch(rec)
                self.assertEqual((rc, ids), (1, ["ORC-05"]), out + err)

    def test_guard_documented_example_shape_passes(self):
        rc, ids, out, err = run_orch(orch_record())
        self.assertEqual((rc, ids), (0, []), out + err)


class OrchRecordShape(unittest.TestCase):
    def test_agent_outputs_must_be_text(self):
        for field, value in (("contract", "  "), ("generator_output", True), ("planner_spec", 3)):
            with self.subTest(field=field):
                rec = orch_record()
                rec["sprints"][0][field] = value
                rc, ids, out, err = run_orch(rec)
                self.assertEqual((rc, ids), (1, ["ORC-01"]), out + err)

    def test_unknown_status_fails(self):
        for status in ("banana", "in review", "failed"):
            with self.subTest(status=status):
                rec = orch_record()
                rec["sprints"][0]["status"] = status
                rc, ids, out, err = run_orch(rec)
                self.assertEqual(rc, 1, out + err)
                self.assertIn("ORC-01", ids)

    def test_blocked_sprint_needs_a_handoff_whatever_the_attempt_count(self):
        rec = orch_record()
        rec["sprints"][1]["attempts"] = rec["sprints"][1]["attempts"][:2]
        rec["sprints"][1]["handoff"] = None
        rc, ids, out, err = run_orch(rec)
        self.assertEqual((rc, ids), (1, ["ORC-03"]), out + err)

    def test_blank_handoff_field_fails(self):
        rec = orch_record()
        rec["sprints"][1]["handoff"]["objections"] = "   "
        rc, ids, out, err = run_orch(rec)
        self.assertEqual((rc, ids), (1, ["ORC-03"]), out + err)

    def test_duplicate_sprint_ids_fail(self):
        rec = orch_record()
        rec["sprints"][1]["id"] = "sprint-1"
        rc, ids, out, err = run_orch(rec)
        self.assertEqual((rc, ids), (1, ["ORC-01"]), out + err)

    def test_guard_blocked_early_with_a_handoff_passes(self):
        rec = orch_record()
        rec["sprints"][1]["attempts"] = rec["sprints"][1]["attempts"][:2]
        rec["sprints"][1]["handoff"]["attempts_spent"] = 2
        rc, ids, out, err = run_orch(rec)
        self.assertEqual((rc, ids), (0, []), out + err)


class OrchFileHandling(unittest.TestCase):
    def test_record_with_a_byte_order_mark_is_read(self):
        rc, ids, out, err = run_orch(b"\xef\xbb\xbf" + json.dumps(orch_record()).encode())
        self.assertEqual((rc, ids), (0, []), out + err)

    def test_deeply_nested_record_is_exit_2_not_3(self):
        rc, ids, out, err = run_orch("[" * 100000 + "]" * 100000)
        self.assertEqual(rc, 2, out + err)
        self.assertNotIn("internal error", err)
        self.assertEqual(len(err.strip().splitlines()), 1, err)

    def test_guard_utf16_record_is_exit_2(self):
        rc, ids, out, err = run_orch(json.dumps(orch_record()).encode("utf-16"))
        self.assertEqual(rc, 2, out + err)


# --------------------------------------------------------------------------
# recursive-improvement-check.py
# --------------------------------------------------------------------------

RIL = os.path.join(SCRIPTS, "recursive-improvement-check.py")


def ril_record():
    return {
        "run_id": "invoice-loop-007", "mode": "parallel", "k": 2, "live_harness_dir": "harness/live",
        "editable_surface": ["systemprompt.md", "guardrails.md", "scripts_dir/summarize.py"],
        "budget_ceiling": 40.0, "spent": 17.25,
        "scoring_set": {"path": "splits/invoices_v3.json", "sha256": "9f2c" * 16, "frozen_before_round_1": True,
                        "edit_ids": ["e1", "e2"], "select_ids": ["s1", "s2", "s3", "s4"], "holdout_ids": ["h1", "h2"]},
        "rounds": [{
            "round": 1, "staging_dir": "runs/loop/stage-r1", "base_snapshot_sha256": "1a" * 32,
            "base_score": 0.5, "min_margin": 0.05, "kept_base": False,
            "candidates": [
                {"id": "inv1", "patches": [{"op": "replace", "path": "scripts_dir/summarize.py"}],
                 "staged_sha256": "2b" * 32, "reversible": True, "restored_to_base": False,
                 "scored_count": 4, "score": 0.75, "promoted": True},
                {"id": "dom1", "patches": [{"op": "replace", "path": "guardrails.md"}],
                 "staged_sha256": "3c" * 32, "reversible": True, "restored_to_base": True,
                 "scored_count": 4, "score": 0.5, "promoted": False}]}],
        "final_eval": {"holdout_read_during_search": False, "item_count": 2, "baseline_score": 0.5, "winner_score": 1.0},
    }


def run_ril(payload, *args):
    with tempfile.TemporaryDirectory(prefix="max-gD-") as d:
        path = os.path.join(d, "run.json")
        if isinstance(payload, dict):
            payload = json.dumps(payload, ensure_ascii=False)
        with open(path, "wb") as f:
            f.write(payload if isinstance(payload, bytes) else payload.encode("utf-8"))
        proc = subprocess.run([sys.executable, RIL, path, "--json", *args], capture_output=True, timeout=120,
                              env=dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1"))
        out = proc.stdout.decode("utf-8", "replace")
        err = proc.stderr.decode("utf-8", "replace")
        ids = [f["id"] for f in json.loads(out)["findings"]] if out.strip().startswith("{") else []
        return proc.returncode, ids, out, err


class RilNeverATraceback(unittest.TestCase):
    """A whole number too large for a float (400 digits) made
    math.isfinite raise OverflowError: a traceback and exit 1."""

    def test_huge_integer_fields_are_findings_not_a_crash(self):
        huge = "1" + "0" * 400
        for cid, old in (("RIL-04", '"base_score": 0.5'), ("RIL-04", '"score": 0.75'), ("RIL-05", '"budget_ceiling": 40.0'),
                         ("RIL-05", '"spent": 17.25'), ("RIL-06", '"winner_score": 1.0'), ("RIL-04", '"min_margin": 0.05')):
            with self.subTest(field=old):
                raw = json.dumps(ril_record())
                self.assertIn(old, raw)
                rc, ids, out, err = run_ril(raw.replace(old, old.split(":")[0] + ": " + huge))
                self.assertNotIn("Traceback", err)
                self.assertEqual(rc, 1, out + err)
                self.assertIn(cid, ids)

    def test_guard_good_record_passes(self):
        rc, ids, out, err = run_ril(ril_record())
        self.assertEqual((rc, ids), (0, []), out + err)


class RilByteOrderMark(unittest.TestCase):
    def test_record_with_a_byte_order_mark_is_read(self):
        rc, ids, out, err = run_ril(b"\xef\xbb\xbf" + json.dumps(ril_record()).encode())
        self.assertEqual((rc, ids), (0, []), out + err)

    def test_guard_utf16_and_nul_are_exit_2(self):
        for raw in (json.dumps(ril_record()).encode("utf-16"), json.dumps(ril_record()).encode() + b"\x00"):
            rc, ids, out, err = run_ril(raw)
            self.assertEqual(rc, 2, out + err)
            self.assertEqual(len(err.strip().splitlines()), 1, err)


class RilStagingIsolation(unittest.TestCase):
    """RIL-03 compared staging_dir and live_harness_dir for equality only,
    with case. A staging folder inside the live tree edits the live tree."""

    def test_staging_that_is_the_live_dir_in_another_case_fails(self):
        rec = ril_record()
        rec["rounds"][0]["staging_dir"] = "Harness/Live/"
        rc, ids, out, err = run_ril(rec)
        self.assertEqual((rc, ids), (1, ["RIL-03"]), out + err)

    def test_staging_inside_live_or_live_inside_staging_fails(self):
        for staging in ("harness/live/stage-r1", "harness"):
            with self.subTest(staging=staging):
                rec = ril_record()
                rec["rounds"][0]["staging_dir"] = staging
                rc, ids, out, err = run_ril(rec)
                self.assertEqual((rc, ids), (1, ["RIL-03"]), out + err)

    def test_guard_sibling_with_a_shared_name_prefix_passes(self):
        rec = ril_record()
        rec["rounds"][0]["staging_dir"] = "harness/live-stage"
        rc, ids, out, err = run_ril(rec)
        self.assertEqual((rc, ids), (0, []), out + err)


class RilContradictions(unittest.TestCase):
    def test_reserved_runner_file_in_another_case_fails(self):
        rec = ril_record()
        rec["editable_surface"].append("scripts_dir/Pack.PY")
        rec["rounds"][0]["candidates"][0]["patches"][0]["path"] = "scripts_dir/Pack.PY"
        rc, ids, out, err = run_ril(rec)
        self.assertEqual((rc, ids), (1, ["RIL-02"]), out + err)

    def test_promoted_candidate_marked_restored_to_base_fails(self):
        rec = ril_record()
        rec["rounds"][0]["candidates"][0]["restored_to_base"] = True
        rc, ids, out, err = run_ril(rec)
        self.assertEqual((rc, ids), (1, ["RIL-03"]), out + err)

    def test_round_that_promoted_and_kept_the_base_fails(self):
        rec = ril_record()
        rec["rounds"][0]["kept_base"] = True
        rc, ids, out, err = run_ril(rec)
        self.assertEqual((rc, ids), (1, ["RIL-04"]), out + err)


# ---------------------------------------------------------------------------
# patch-harness-check.py and the deterministic-agent-harness reference stores
# ---------------------------------------------------------------------------

PHC = os.path.join(SCRIPTS, "patch-harness-check.py")
PHC_REF = os.path.join(REPO_ROOT, "examples", "deterministic-agent-harness", "atomic_commit.py")
PHC_TS = os.path.join(REPO_ROOT, "examples", "deterministic-agent-harness", "atomic_commit.ts")


def run_phc(source, *args, raw=None):
    """Write source as store.py in a temp folder and run the runner on it.
    Returns (rc, stdout, stderr)."""
    with tempfile.TemporaryDirectory(prefix="max-gD-") as d:
        path = os.path.join(d, "store.py")
        if raw is not None:
            with open(path, "wb") as f:
                f.write(raw)
        else:
            with open(path, "w", encoding="utf-8") as f:
                f.write(source)
        proc = subprocess.run([sys.executable, PHC, "--path", path] + list(args),
                              capture_output=True, text=True, timeout=180, encoding="utf-8",
                              errors="replace", env=dict(os.environ, PYTHONIOENCODING="utf-8"))
    return proc.returncode, proc.stdout, proc.stderr


def load_ref():
    import importlib.util
    spec = importlib.util.spec_from_file_location("max_gd_atomic_commit", PHC_REF)
    mod = importlib.util.module_from_spec(spec)
    old = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec.loader.exec_module(mod)
    finally:
        sys.dont_write_bytecode = old
    return mod


class PatchRunnerIsNeverSilent(unittest.TestCase):
    """Defect: a module under test that called sys.exit(0), at import or
    inside a check, ended the runner with exit 0 and no output at all."""

    def test_exit_zero_at_import_is_not_a_pass(self):
        rc, out, err = run_phc("import sys\nsys.exit(0)\n")
        self.assertEqual(rc, 2, out + err)
        self.assertIn("cannot load module to check", err)
        self.assertIn("SystemExit", err)

    def test_exit_zero_at_import_json(self):
        rc, out, err = run_phc("import sys\nsys.exit(0)\n", "--json")
        self.assertEqual(rc, 2, out + err)
        self.assertIn("cannot load module to check", err)

    def test_exit_zero_inside_a_check_is_a_failed_check(self):
        src = ("import sys\n\nclass SimulatedCrash(Exception):\n    pass\n\n"
               "class VersionClaimError(Exception):\n    pass\n\n"
               "class NeedsHuman(Exception):\n    pass\n\n"
               "class AtomicStore:\n    def __init__(self, root):\n"
               "        sys.exit(0)\n")
        rc, out, err = run_phc(src)
        self.assertEqual(rc, 1, out + err)
        self.assertEqual(out.count("FAIL  PHC-0"), 4, out)
        self.assertIn("SystemExit", out)
        self.assertIn("0 passed, 4 failed.", out)

    def test_exit_zero_inside_approve_json(self):
        with open(PHC_REF, "r", encoding="utf-8") as f:
            src = f.read()
        src += ("\n\n_real_approve = AtomicStore.approve\n\n"
                "def _approve(self, session, crash_after=None, claim_barrier=None):\n"
                "    import sys\n    sys.exit(0)\n\nAtomicStore.approve = _approve\n")
        rc, out, err = run_phc(src, "--json")
        self.assertEqual(rc, 1, out + err)
        data = json.loads(out)
        self.assertEqual(data["failed"], 4)
        self.assertEqual(len(data["findings"]), 4)

    def test_guard_reference_still_passes_all_four(self):
        proc = subprocess.run([sys.executable, PHC], capture_output=True, text=True, timeout=180,
                              encoding="utf-8", errors="replace",
                              env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("4 passed, 0 failed.", proc.stdout)


class PatchRunnerWriterThreadNeverPrintsATraceback(unittest.TestCase):
    """Defect: in PHC-02 the two writers run in threads. A store with no
    VersionClaimError class (or one whose error has no base attribute)
    made each thread die with a traceback on stderr."""

    def renamed_error(self):
        with open(PHC_REF, "r", encoding="utf-8") as f:
            src = f.read()
        return src.replace("VersionClaimError", "ClaimLost")

    def test_store_without_the_claim_error_class(self):
        rc, out, err = run_phc(self.renamed_error())
        self.assertEqual(rc, 1, out + err)
        self.assertNotIn("Traceback", err)
        self.assertEqual(err.strip(), "")
        self.assertIn("0 passed, 4 failed.", out)
        self.assertIn("VersionClaimError", out)

    def test_claim_error_without_base_and_winner(self):
        with open(PHC_REF, "r", encoding="utf-8") as f:
            src = f.read()
        old = "        self.base = base\n        self.winner = winner\n"
        self.assertEqual(src.count(old), 1)
        rc, out, err = run_phc(src.replace(old, ""))
        self.assertEqual(rc, 1, out + err)
        self.assertNotIn("Traceback", err)
        self.assertIn("FAIL  PHC-02", out)

    def test_exit_inside_a_writer_thread_is_named(self):
        with open(PHC_REF, "r", encoding="utf-8") as f:
            src = f.read()
        src += ("\n\n_real_approve = AtomicStore.approve\n\n"
                "def _approve(self, session, crash_after=None, claim_barrier=None):\n"
                "    if claim_barrier is not None:\n        raise SystemExit(0)\n"
                "    return _real_approve(self, session, crash_after=crash_after)\n\n"
                "AtomicStore.approve = _approve\n")
        rc, out, err = run_phc(src)
        self.assertEqual(rc, 1, out + err)
        line = [l for l in out.splitlines() if l.startswith("FAIL  PHC-02")]
        self.assertEqual(len(line), 1, out)
        self.assertIn("SystemExit", line[0])


class PatchRunnerLoadFailureIsExitTwo(unittest.TestCase):
    """Defect: a module that could not be loaded (syntax error, raises at
    import, not UTF-8) ended with exit 3 'internal error', as if the runner
    itself had crashed. The runner did not crash: its input was unusable."""

    def assert_cannot_load(self, rc, out, err):
        self.assertEqual(rc, 2, out + err)
        self.assertIn("cannot load module to check", err)
        self.assertNotIn("Traceback", err)
        self.assertNotIn("internal error", err)
        self.assertEqual(len(err.strip().splitlines()), 1, err)

    def test_syntax_error(self):
        self.assert_cannot_load(*run_phc("x = (\n"))

    def test_raises_at_import(self):
        self.assert_cannot_load(*run_phc("raise RuntimeError('no database configured')\n"))

    def test_utf16_module(self):
        self.assert_cannot_load(*run_phc(None, raw="class AtomicStore:\n    pass\n".encode("utf-16")))

    def test_nul_bytes(self):
        self.assert_cannot_load(*run_phc(None, raw=b"class AtomicStore:\n    pass\n\x00\x00\n"))

    def test_latin1_bytes(self):
        self.assert_cannot_load(*run_phc(None, raw=b"NAME = 'caf\xe9'\nclass AtomicStore:\n    pass\n"))

    def test_guard_missing_file_is_exit_two(self):
        proc = subprocess.run([sys.executable, PHC, "--path", os.path.join(tempfile.gettempdir(), "max-gD-no-such.py")],
                              capture_output=True, text=True, timeout=60, encoding="utf-8", errors="replace",
                              env=dict(os.environ, PYTHONIOENCODING="utf-8"))
        self.assertEqual(proc.returncode, 2)
        self.assertIn("cannot load module to check", proc.stderr)

    def test_guard_empty_module_fails_all_four(self):
        rc, out, err = run_phc("")
        self.assertEqual(rc, 1, out + err)
        self.assertIn("0 passed, 4 failed.", out)


class PatchRunnerOutputIsAscii(unittest.TestCase):
    """Defect: every result line carried an em dash, which a cp1252
    console shows as three junk characters."""

    def test_text_output_is_ascii(self):
        proc = subprocess.run([sys.executable, PHC], capture_output=True, timeout=180,
                              env=dict(os.environ, PYTHONIOENCODING="cp1252"))
        self.assertEqual(proc.returncode, 0, proc.stderr)
        self.assertEqual([b for b in proc.stdout if b > 127], [])
        self.assertIn(b"PASS  PHC-01  sequential double-approval fails the claim step - ", proc.stdout)

    def test_docstring_names_every_exit_code(self):
        with open(PHC, "r", encoding="utf-8") as f:
            head = f.read().split('"""')[1]
        for needle in ("Exit code 0", "1 means", "2 means", "3 means"):
            self.assertIn(needle, head)

    def test_skill_names_exit_two(self):
        with open(os.path.join(REPO_ROOT, "deterministic-agent-harness", "SKILL.md"), "r", encoding="utf-8") as f:
            text = f.read()
        self.assertTrue("Exit code 2 means" in text, "SKILL.md does not say what exit code 2 means")
        self.assertTrue("sys.exit()" in text, "SKILL.md does not say what a sys.exit() call in the module leads to")


class PythonReferenceStagesACopy(unittest.TestCase):
    """Defect: stage() kept the caller's patch list by reference, so a
    patch added or changed after staging was committed by approve()
    without ever being validated."""

    def setUp(self):
        self.ref = load_ref()
        self.tmp = tempfile.TemporaryDirectory(prefix="max-gD-")
        self.addCleanup(self.tmp.cleanup)
        self.store = self.ref.AtomicStore(self.tmp.name)

    def test_patch_appended_after_stage_is_not_committed(self):
        patches = [{"path": "/price", "value": 58.5}]
        session = self.store.stage(patches, 1, "writer", "set the price")
        patches.append({"path": "/price", "value": -5})
        self.store.approve(session)
        self.assertEqual(self.store.live_state(), {"price": 58.5})

    def test_value_changed_after_stage_is_not_committed(self):
        item = {"quantity": 3}
        session = self.store.stage([{"path": "/items", "value": [item]}], 1, "writer", "add an item")
        item["quantity"] = -9
        self.store.approve(session)
        self.assertEqual(self.store.live_state(), {"items": [{"quantity": 3}]})

    def test_path_changed_after_stage_is_not_committed(self):
        patches = [{"path": "/note", "value": -1}]
        session = self.store.stage(patches, 1, "writer", "a note")
        patches[0]["path"] = "/price"
        self.store.approve(session)
        self.assertEqual(self.store.live_state(), {"note": -1})

    def test_changelog_records_the_staged_patches(self):
        patches = [{"path": "/price", "value": 58.5}]
        session = self.store.stage(patches, 1, "writer", "set the price")
        patches[0]["value"] = 1.0
        self.store.approve(session)
        commits = [e for e in self.store.changelog() if e.get("event") == "commit"]
        self.assertEqual(commits[0]["patches"], [{"path": "/price", "value": 58.5}])

    def test_value_json_cannot_hold_is_refused_at_stage(self):
        # Before: staged, then approve() raised TypeError after the human had approved.
        with self.assertRaises(ValueError):
            self.store.stage([{"path": "/tags", "value": {1, 2}}], 1, "writer", "a set")

    def test_nan_outside_the_checked_keys_is_refused_at_stage(self):
        # Before: live.json was written holding NaN, which is not JSON; the TypeScript port cannot read it.
        with self.assertRaises(ValueError):
            self.store.stage([{"path": "/note", "value": float("nan")}], 1, "writer", "nan")
        self.assertEqual(self.store.live_version(), 1)

    def test_guard_honest_commit_and_tuple_value(self):
        session = self.store.stage([{"path": "/sizes", "value": (1, 2)}, {"path": "/price", "value": 3}],
                                   1, "writer", "sizes")
        self.assertEqual(self.store.approve(session), 2)
        self.assertEqual(self.store.live_state(), {"sizes": [1, 2], "price": 3})


TS_DRIVER = r"""
import * as fs from "node:fs";
import * as os from "node:os";
import * as path from "node:path";
import { pathToFileURL } from "node:url";
const mod = await import(pathToFileURL(path.resolve(process.argv[2])).href);
const out = {};
const fresh = () => new mod.AtomicStore(fs.mkdtempSync(path.join(process.argv[3], "s-")));
function attempt(patches) {
  const s = fresh();
  try {
    const id = s.stage(patches, 1, "p", "probe");
    return { staged: true, version: s.approve(id), state: s.liveState() };
  } catch (e) {
    return { staged: false, error: String(e && e.message), claim: e instanceof mod.VersionClaimError };
  }
}
out.proto = attempt([{ path: "/__proto__/polluted", value: "yes" }]);
out.protoPolluted = ({}).polluted === "yes";
delete Object.prototype.polluted;
out.protoPrice = attempt([{ path: "/__proto__/price", value: -5 }]);
delete Object.prototype.price;
out.ctor = attempt([{ path: "/constructor/prototype/x", value: 1 }]);
out.prototypeKey = attempt([{ path: "/a/prototype", value: 1 }]);
out.emptyPath = attempt([{ path: "", value: 1 }]);
out.slashOnly = attempt([{ path: "/", value: 1 }]);
out.noSlash = attempt([{ path: "price", value: 3 }]);
out.notArray = attempt("abc");
out.nullPatch = attempt([null]);
out.numPath = attempt([{ path: 5, value: 1 }]);
out.honest = attempt([{ path: "/price", value: 58.5 }, { path: "/shop/name", value: "x" }]);
{
  const s = fresh();
  const patches = [{ path: "/price", value: 58.5 }];
  const id = s.stage(patches, 1, "p", "probe");
  patches.push({ path: "/price", value: -5 });
  s.approve(id);
  out.appended = s.liveState();
}
{
  const s = fresh();
  const item = { quantity: 3 };
  const id = s.stage([{ path: "/items", value: [item] }], 1, "p", "probe");
  item.quantity = -9;
  s.approve(id);
  out.changedValue = s.liveState();
}
console.log(JSON.stringify(out));
"""


class TypeScriptPortTest(unittest.TestCase):
    """Defects in atomic_commit.ts: a path through __proto__ reached
    Object.prototype (and a negative price behind it passed the
    validator and committed a version that changed nothing); an empty
    path wrote a key named "undefined"; a path with no leading slash
    was accepted; stage() kept the caller's patch list by reference."""

    @classmethod
    def setUpClass(cls):
        import shutil
        node = shutil.which("node")
        if node is None:
            raise unittest.SkipTest("node is not installed")
        cls.tmp = tempfile.TemporaryDirectory(prefix="max-gD-")
        driver = os.path.join(cls.tmp.name, "driver.mjs")
        with open(driver, "w", encoding="utf-8") as f:
            f.write(TS_DRIVER)
        proc = subprocess.run([node, driver, PHC_TS, cls.tmp.name], capture_output=True, text=True,
                              timeout=120, cwd=cls.tmp.name, encoding="utf-8", errors="replace")
        if "ERR_UNKNOWN_FILE_EXTENSION" in proc.stderr:
            cls.tmp.cleanup()
            raise unittest.SkipTest("this Node.js does not run TypeScript files directly")
        cls.rc, cls.stderr = proc.returncode, proc.stderr
        try:
            cls.out = json.loads(proc.stdout)
        except ValueError:
            cls.out = None

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def result(self, key):
        self.assertIsNotNone(self.out, "the driver did not finish: rc %s, %s" % (self.rc, self.stderr[-600:]))
        return self.out[key]

    def assert_refused(self, key, needle):
        got = self.result(key)
        self.assertFalse(got["staged"], "%s was staged and committed: %s" % (key, got))
        self.assertIn(needle, got["error"])

    def test_proto_path_is_refused(self):
        self.assert_refused("proto", "reserved")
        self.assertFalse(self.result("protoPolluted"), "Object.prototype was changed by a patch")

    def test_negative_price_behind_proto_is_refused(self):
        self.assert_refused("protoPrice", "reserved")

    def test_constructor_and_prototype_keys_are_refused(self):
        self.assert_refused("ctor", "reserved")
        self.assert_refused("prototypeKey", "reserved")

    def test_empty_path_is_refused(self):
        self.assert_refused("emptyPath", "must start with /")
        self.assert_refused("slashOnly", "names no key")

    def test_path_without_leading_slash_is_refused(self):
        self.assert_refused("noSlash", "must start with /")

    def test_malformed_patch_list_is_refused_with_a_clear_message(self):
        for key in ("notArray", "nullPatch", "numPath"):
            self.assert_refused(key, "patches must be a list of objects, each with a string path")

    def test_patch_appended_after_stage_is_not_committed(self):
        self.assertEqual(self.result("appended"), {"price": 58.5})

    def test_value_changed_after_stage_is_not_committed(self):
        self.assertEqual(self.result("changedValue"), {"items": [{"quantity": 3}]})

    def test_guard_honest_patches_commit(self):
        got = self.result("honest")
        self.assertTrue(got["staged"], got)
        self.assertEqual(got["state"], {"price": 58.5, "shop": {"name": "x"}})

    def test_demo_covers_the_new_refusals(self):
        import shutil
        proc = subprocess.run([shutil.which("node"), PHC_TS], capture_output=True, text=True, timeout=120,
                              cwd=self.tmp.name, encoding="utf-8", errors="replace")
        self.assertEqual(proc.returncode, 0, proc.stderr)
        lines = proc.stdout.splitlines()
        self.assertEqual([line for line in lines if not line.endswith(": PASS")], [])
        for label in ("reserved path refused", "staged patches are a copy"):
            self.assertIn(label + ": PASS", lines)


# ---------------------------------------------------------------------------
# every message is ASCII, so a cp1252 console shows it as written
# ---------------------------------------------------------------------------

class MessagesAreAscii(unittest.TestCase):
    """Defect: the result lines of harness-audit.py, harness-prompt-lint.py,
    harness-orchestrate.py and recursive-improvement-check.py carried em
    dashes. The scripts write UTF-8, so a cp1252 console showed each one
    as three junk characters."""

    NAMES = ("harness-audit.py", "harness-prompt-lint.py", "harness-orchestrate.py",
             "recursive-improvement-check.py", "patch-harness-check.py", "terse-chat-check.py")

    def run_text(self, script, files, argv):
        with tempfile.TemporaryDirectory(prefix="max-gD-") as d:
            for rel, content in files.items():
                full = os.path.join(d, *rel.split("/"))
                os.makedirs(os.path.dirname(full), exist_ok=True)
                with open(full, "w", encoding="utf-8") as f:
                    f.write(content)
            proc = subprocess.run([sys.executable, os.path.join(SCRIPTS, script)] + [a.replace("{d}", d) for a in argv],
                                  capture_output=True, timeout=120,
                                  env=dict(os.environ, PYTHONIOENCODING="cp1252", PYTHONDONTWRITEBYTECODE="1"))
        return proc.returncode, proc.stdout + proc.stderr

    def assert_ascii(self, rc, data, want_rc):
        self.assertEqual(rc, want_rc, data[-400:])
        bad = sorted(set(b for b in data if b > 127))
        self.assertEqual(bad, [], "bytes above 127 in the output: %r" % data[:300])

    def test_source_of_every_script_is_ascii(self):
        for name in self.NAMES:
            with self.subTest(script=name):
                with open(os.path.join(SCRIPTS, name), "rb") as f:
                    data = f.read()
                lines = [i + 1 for i, line in enumerate(data.split(b"\n")) if any(b > 127 for b in line)]
                self.assertEqual(lines, [], "non-ASCII bytes on lines %s" % lines[:12])

    def test_audit_text_output(self):
        self.assert_ascii(*self.run_text("harness-audit.py", {"README.md": "# empty project\n"}, ["{d}"]), want_rc=1)

    def test_lint_text_output(self):
        checks = ("| step | requirement | verdict | evidence |\n|---|---|---|---|\n"
                  "| 1 | builds | maybe | x |\n| 2 | tests | pass | |\n| 3 | docs | pass | looks good |\n| 4 | short |\n")
        self.assert_ascii(*self.run_text("harness-prompt-lint.py", {"checks.md": checks, "progress.md": "# Progress\n"},
                                         ["{d}"]), want_rc=1)

    def test_orchestrate_text_output(self):
        rec = {"ceiling": 0, "sprints": [{"id": "s1", "attempts": [{"verdict": "pass"}] * 4, "status": "passed"}]}
        self.assert_ascii(*self.run_text("harness-orchestrate.py", {"run.json": json.dumps(rec)}, ["{d}/run.json"]),
                          want_rc=1)

    def test_orchestrate_ok_line(self):
        self.assert_ascii(*self.run_text("harness-orchestrate.py", {"run.json": json.dumps(orch_record())},
                                         ["{d}/run.json"]), want_rc=0)

    def test_recursive_improvement_text_output(self):
        rec = ril_record()
        rec["scoring_set"]["holdout_ids"] = []
        rec.pop("final_eval", None)
        self.assert_ascii(*self.run_text("recursive-improvement-check.py", {"run.json": json.dumps(rec)},
                                         ["{d}/run.json"]), want_rc=1)


if __name__ == "__main__":
    unittest.main()
