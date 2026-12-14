"""Tests for the display-string checks of scripts/voice-eval.py:
VOI-06 (isolate and embedding controls balanced), VOI-07 (numbers the
bidi algorithm moves: a number after right-to-left text in a
left-to-right line, and digit groups shown in reverse order) and VOI-08
(the line's direction is not the direction of most of its letters). They read
only right-to-left text: a display string of an Arabic pair, one shown
with display_dir "rtl", or one that holds right-to-left letters or an RLO
override.

Expected results follow the Unicode Bidirectional Algorithm (UAX #9):
P2-P3 for the paragraph direction, W2 and W7 for European digits after
Arabic or Latin letters, W4 for one separator between two numbers, N1
for spaces between numbers, X8 for a paragraph end closing every control.
"""

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest

from script_runs import RUN_TIMEOUT_SECONDS
from test_voice_eval import CHECKER, load_module

LRI, RLI, FSI, PDI = "\u2066", "\u2067", "\u2068", "\u2069"
RLE, PDF, LRM = "\u202b", "\u202c", "\u200e"
LRE, LRO, RLO = chr(0x202A), chr(0x202D), chr(0x202E)


class DisplayRules(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.mod = load_module()

    def found(self, text, direction="auto"):
        return {(cid, sev) for cid, sev, *_ in self.mod.check_display(text, direction)}

    def assert_clean(self, text, direction="auto"):
        self.assertEqual(self.found(text, direction), set(), text)

    # VOI-06
    def test_unclosed_isolate_fails(self):
        self.assertIn(("VOI-06", "FAIL"), self.found("Name: " + RLI + "مرحبا"))

    def test_closing_isolate_with_nothing_open_fails(self):
        self.assertIn(("VOI-06", "FAIL"), self.found("abc" + PDI))

    def test_pdf_cannot_close_an_isolate(self):
        self.assertIn(("VOI-06", "FAIL"), self.found(LRI + "abc" + PDF + PDI))

    def test_embedding_left_open_inside_an_isolate_fails(self):
        self.assertIn(("VOI-06", "FAIL"), self.found(RLI + "\u202aabc" + PDI))

    def test_paragraph_end_closes_every_control(self):
        self.assertIn(("VOI-06", "FAIL"), self.found(RLI + "abc\ndef" + PDI))

    def test_balanced_and_nested_isolates_pass(self):
        self.assert_clean("Reply from " + FSI + "مرحبا" + PDI + " - 5 replies")
        self.assert_clean(RLI + "a" + LRI + "b" + PDI + "c" + PDI)

    def test_balanced_embedding_is_only_a_warning(self):
        found = self.found("Name: " + RLE + "مرحبا" + PDF)
        self.assertIn(("VOI-06", "WARN"), found)
        self.assertNotIn(("VOI-06", "FAIL"), found)
        self.assertIn(("VOI-06", "FAIL"), self.found("Name: " + RLE + "مرحبا"))

    def test_findings_for_many_controls_grow_at_most_linearly(self):
        # a short hostile line must not make the report grow with the square of its controls
        def size(text):
            return sum(len(msg) + len(evidence) for *_, msg, evidence in self.mod.check_display(text))

        for shape in (lambda n: RLI * n, lambda n: PDI * n, lambda n: RLE * n + PDI * n):
            with self.subTest(controls=shape(1)):
                self.assertLessEqual(size("م" + shape(400)), 8 * size("م" + shape(50)))

    def test_one_paragraph_gives_one_voi06_failure_that_counts_its_problems(self):
        found = self.mod.check_display("م" + RLI * 5)
        fails = [msg for cid, sev, msg, _ in found if (cid, sev) == ("VOI-06", "FAIL")]
        self.assertEqual(len(fails), 1, found)
        self.assertIn("character 2", fails[0])
        self.assertIn("2 more", fails[0])

    def test_evidence_is_an_excerpt_of_at_most_40_characters(self):
        long_lines = ["م" + RLI * 200, "Reply from " + "م" * 300 + " - 5 replies", "رقمي " + "1 " * 300, "رقمي " + RLO + "1" * 300 + PDF]
        for text in long_lines:
            for cid, _, _, evidence in self.mod.check_display(text):
                if cid != "VOI-08":  # its evidence is a count of letters
                    with self.subTest(text=text[:12], check=cid):
                        shown = evidence.replace(" ... ", "")
                        self.assertLessEqual(len(re.sub(r"<U\+[0-9A-F]{4,6}>", "x", shown)), 40, evidence)

    # VOI-07, a number after right-to-left text in a left-to-right line
    def test_number_after_arabic_in_an_english_line_fails(self):
        self.assertIn(("VOI-07", "FAIL"), self.found("Reply from مرحبا - 5 replies"))
        self.assertIn(("VOI-07", "FAIL"), self.found("مرحبا 5", "ltr"))

    def test_isolate_or_mark_fixes_the_spillover(self):
        self.assert_clean("Reply from " + FSI + "مرحبا" + PDI + " - 5 replies")
        self.assert_clean("Reply from مرحبا" + LRM + " - 5 replies")

    def test_number_inside_the_arabic_phrase_is_not_spillover(self):
        self.assert_clean("Reply from مرحبا 5 مرات then")

    def test_bracket_keeps_the_number_with_the_english_text(self):
        self.assert_clean("Reply from مرحبا (5 replies)")

    def test_bracket_with_no_latin_letter_inside_joins_the_arabic_text(self):
        # N0: inside a bracket pair digits count as R, so a pair with no L takes the direction before it
        self.assertIn(("VOI-07", "FAIL"), self.found("Reply from مرحبا (5)"))
        self.assertIn(("VOI-07", "FAIL"), self.found("Reply from مرحبا [5] new", "ltr"))
        # BD16: an opening bracket with no closing one is not a bracket pair, only a neutral
        self.assertIn(("VOI-07", "FAIL"), self.found("Reply from مرحبا (5 new"))

    def test_an_embedding_does_not_stop_the_spillover(self):
        # X10: the run after a closed RLE starts at the embedding's odd level, so its digits join it
        self.assertIn(("VOI-07", "FAIL"), self.found("Reply from " + RLE + "مرحبا" + PDF + " - 5 replies"))
        self.assertNotIn(("VOI-07", "FAIL"), self.found("Reply from " + LRE + "مرحبا" + PDF + " - 5 replies"))

    def test_digits_inside_a_right_to_left_override_are_reversed(self):
        # X6: every character inside RLO becomes R, so 123 is drawn 321
        self.assertIn(("VOI-07", "FAIL"), self.found("رقمي " + RLO + "123" + PDF))
        self.assertNotIn(("VOI-07", "FAIL"), self.found("رقمي " + LRO + "123" + PDF))

    def test_a_paragraph_that_fails_voi06_is_read_only_for_digits_inside_an_override(self):
        # X8: an RLO left open runs to the paragraph end, so its digits are still drawn in reverse
        self.assertEqual(self.found("Code " + RLO + "12\n34"),
                         {("VOI-06", "FAIL"), ("VOI-06", "WARN"), ("VOI-07", "FAIL")})
        self.assertEqual(self.found("Reply from مرحبا - 5 replies" + RLI), {("VOI-06", "FAIL")})
        self.assertEqual(self.found("OK شكرا جزيلا لك" + RLI), {("VOI-06", "FAIL")})

    # VOI-07, digit groups shown in reverse order
    def test_spaced_phone_number_after_arabic_fails(self):
        self.assertIn(("VOI-07", "FAIL"), self.found("رقمي +966 50 123 4567"))
        self.assertIn(("VOI-07", "FAIL"), self.found("رقمي ٠٥٠ ١٢٣ ٤٥٦٧"))

    def test_hyphenated_date_after_arabic_fails(self):
        self.assertIn(("VOI-07", "FAIL"), self.found("الموعد 2026-12-13"))

    def test_digit_groups_at_the_start_of_a_right_to_left_line_fail(self):
        self.assertIn(("VOI-07", "FAIL"), self.found("050 123", "rtl"))

    def test_one_separator_keeps_a_number_whole(self):
        self.assert_clean("الساعة 10:30 والتاريخ 13/12/2026 والمبلغ 1,250.75")

    def test_isolated_phone_number_passes(self):
        self.assert_clean("رقمي " + LRI + "+966 50 123 4567" + PDI)

    def test_digits_after_latin_text_join_the_latin_run(self):
        self.assert_clean("اشتريت iPhone 15 جديد")
        self.assert_clean("رقم ABC-123 456 جاهز")
        self.assert_clean("عرض save 50% الآن")
        self.assert_clean("هل تريد email؟")

    # VOI-08
    def test_auto_direction_from_an_english_first_word_is_warned(self):
        self.assertIn(("VOI-08", "WARN"), self.found("OK شكرا جزيلا لك"))
        self.assertEqual(self.found("OK شكرا جزيلا لك", "rtl"), set())

    def test_explicit_direction_against_most_letters_is_warned(self):
        self.assertIn(("VOI-08", "WARN"), self.found("شكرا جزيلا لك", "ltr"))

    def test_mostly_english_line_starting_in_english_passes(self):
        self.assert_clean("Please call Ahmed tomorrow مرحبا")

    def test_text_inside_an_isolate_is_not_counted(self):
        self.assert_clean("OK " + RLI + "شكرا جزيلا لك" + PDI)

    def test_auto_direction_reads_letters_inside_an_embedding_at_their_own_class(self):
        # P2 skips isolate content only; an embedding or override initiator is ignored, not the text inside it
        self.assertNotIn(("VOI-08", "WARN"), self.found(RLO + "abc" + PDF + " hello world"))
        self.assertNotIn(("VOI-08", "WARN"), self.found(RLE + "abc" + PDF + " hello world"))
        self.assertNotIn(("VOI-08", "WARN"), self.found(LRI + "abc" + PDI + " شكرا جزيلا"))
        # P2 takes the Arabic letter inside the embedding, so the line is right-to-left against "hello world"
        self.assertIn(("VOI-08", "WARN"), self.found(RLE + "شكرا" + PDF + " hello world"))

    def test_direction_counts_letters_inside_an_embedding_at_their_own_class(self):
        # most of the strong characters outside isolates: each letter in an embedding or override counts
        self.assertNotIn(("VOI-08", "WARN"), self.found(RLO + "abc" + PDF))
        self.assertIn(("VOI-08", "WARN"), self.found("hi " + RLE + "شكرا جزيلا" + PDF, "ltr"))
        self.assertNotIn(("VOI-08", "WARN"), self.found("hi " + RLI + "شكرا جزيلا" + PDI, "ltr"))


class DisplayCli(unittest.TestCase):
    def run_rows(self, rows, extra=()):
        folder = tempfile.mkdtemp(prefix="voi-bidi-")
        self.addCleanup(shutil.rmtree, folder, True)
        pairs = os.path.join(folder, "pairs.jsonl")
        with open(pairs, "w", encoding="utf-8") as fh:
            fh.writelines(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
        cfg = os.path.join(folder, "config.json")
        with open(cfg, "w", encoding="utf-8") as fh:
            json.dump({"default_lang": "ar", "normalisation": {"ar": "standard", "en": "standard"}}, fh)
        proc = subprocess.run(
            [sys.executable, CHECKER, pairs, "--config", cfg, "--json", *extra],
            capture_output=True, encoding="utf-8", errors="replace", timeout=RUN_TIMEOUT_SECONDS,
        )
        self.assertIn(proc.returncode, (0, 1), proc.stderr)
        return proc, json.loads(proc.stdout)

    def test_display_findings_name_their_line(self):
        rows = [{"ref": "نعم", "hyp": "نعم", "display": "نعم"},
                {"ref": "رقمي", "hyp": "رقمي", "display": "رقمي 050 123 4567", "display_dir": "rtl"}]
        proc, out = self.run_rows(rows)
        self.assertEqual(proc.returncode, 1)
        hits = [f for f in out["findings"] if f["id"] == "VOI-07"]
        self.assertEqual([f["line"] for f in hits], [2])
        self.assertIn("050 123 4567", hits[0]["evidence"])

    def test_a_long_line_of_unbalanced_controls_gives_a_short_report(self):
        # 100,000 open embeddings, then 100,000 PDIs that close no isolate: run_rows waits RUN_TIMEOUT_SECONDS
        n = 100_000
        proc, out = self.run_rows([{"ref": "نعم", "hyp": "نعم", "display": "نعم " + RLE * n + PDI * n}])
        self.assertEqual(proc.returncode, 1)
        fails = [f for f in out["findings"] if (f["id"], f["severity"]) == ("VOI-06", "FAIL")]
        self.assertEqual(len(fails), 1)
        self.assertIn(f"{2 * n - 3} more", fails[0]["message"])
        self.assertLess(len(proc.stdout), 100_000)

    def test_warning_only_display_passes_unless_strict(self):
        rows = [{"ref": "نعم", "hyp": "نعم", "display": "OK شكرا جزيلا لك"}]
        proc, out = self.run_rows(rows)
        self.assertEqual(proc.returncode, 0)
        self.assertEqual({f["id"] for f in out["findings"]}, {"VOI-08"})
        proc, _ = self.run_rows(rows, ["--strict"])
        self.assertEqual(proc.returncode, 1)

    def test_no_display_string_means_display_checks_not_run(self):
        _, out = self.run_rows([{"ref": "نعم", "hyp": "نعم"}])
        self.assertIn("VOI-06", " ".join(out["not_run"]))

    def test_display_checks_read_only_right_to_left_text(self):
        rows = [{"ref": "call me", "hyp": "call me", "lang": "en", "display": "Call 050 123 4567 " + RLI + "x"},
                {"ref": "call me", "hyp": "call me", "lang": "en", "display": "Reply from مرحبا - 5 replies"},
                {"ref": "نعم", "hyp": "نعم", "display": "050 123", "display_dir": "rtl"},
                {"ref": "call me", "hyp": "call me", "lang": "en", "display": "050 123", "display_dir": "rtl"}]
        _, out = self.run_rows(rows)
        self.assertEqual(sorted({f["line"] for f in out["findings"]}), [2, 3, 4])
        self.assertEqual({f["id"] for f in out["findings"]}, {"VOI-07"})

    def test_an_rlo_override_makes_an_english_line_read(self):
        # X6: digits inside RLO are drawn in reverse with no right-to-left letter in the line; LRO changes nothing
        rows = [{"ref": "a", "hyp": "a", "lang": "en", "display": "Order " + RLO + "1234" + PDF + " done"},
                {"ref": "a", "hyp": "a", "lang": "en", "display": "Order " + LRO + "1234" + PDF + " done"}]
        proc, out = self.run_rows(rows)
        self.assertEqual(proc.returncode, 1)
        self.assertIn(("VOI-07", "FAIL", 1), {(f["id"], f["severity"], f["line"]) for f in out["findings"]})
        self.assertEqual({f["line"] for f in out["findings"]}, {1})

    def test_english_only_display_strings_leave_the_display_checks_not_run(self):
        proc, out = self.run_rows([{"ref": "a", "hyp": "a", "lang": "en", "display": "Call 050 123 " + PDI}])
        self.assertEqual(proc.returncode, 0, out["findings"])
        self.assertIn("VOI-06", " ".join(out["not_run"]))


if __name__ == "__main__":
    unittest.main()
