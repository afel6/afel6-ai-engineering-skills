"""Max-test round, group gG: .github/skill-gates-compare.py.

The script and its list belong to the lead, so nothing under .github is
changed by this group's patch. This file holds:

  - guards (green now): the behaviour the workflow relies on;
  - five tests marked "RED until lead applies shared-file request 1":
    they fail on the script as it is and pass once the change in
    findings.md (shared-file request 1) is applied.

No test here ever saw the script answer exit 0 for a wrong list: every
RED case is a traceback, a wrong exit code or an unusable message on a
file the script should either read or refuse in one line.

Run from the repo root:

    python3 -m unittest scripts/tests/test_max_gG_gates.py -v
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
COMPARE = os.path.join(REPO_ROOT, ".github", "skill-gates-compare.py")
BASE = "# known failures\nskillevaluator alpha\nskillevaluator beta\nskillspector alpha\n"


class GateCase(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="max-gG-gates-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.known = os.path.join(self.tmp, "known.txt")

    def run_compare(self, known, *args, console="utf-8"):
        """known: text, bytes, or None for no file. Returns (exit code, stdout, stderr)."""
        if known is not None:
            with open(self.known, "wb") as f:
                f.write(known if isinstance(known, bytes) else known.encode("utf-8"))
        env = dict(os.environ, PYTHONIOENCODING=console, PYTHONDONTWRITEBYTECODE="1")
        proc = subprocess.run([sys.executable, "-B", COMPARE] + list(args) + ["--known", self.known],
                              capture_output=True, cwd=self.tmp, env=env, timeout=120)
        return (proc.returncode, proc.stdout.decode("utf-8", "replace"),
                proc.stderr.decode("utf-8", "replace"))

    def assert_refused_in_one_line(self, result):
        code, out, err = result
        self.assertNotIn("Traceback", err, err)
        self.assertEqual(code, 2, out + err)
        self.assertEqual(len([x for x in err.splitlines() if x.strip()]), 1, err)


class TestGuardWhatTheWorkflowReliesOn(GateCase):
    """Guards: all green on the script as it is."""

    def test_guard_a_listed_skill_that_now_passes_fails_the_step(self):
        code, out, _ = self.run_compare(BASE, "skillevaluator", "alpha")
        self.assertEqual(code, 1, out)
        self.assertIn("now passes: beta", out)

    def test_guard_a_new_failure_fails_the_step(self):
        code, out, _ = self.run_compare(BASE, "skillevaluator", "alpha", "beta", "gamma")
        self.assertEqual(code, 1, out)
        self.assertIn("NEW failure: gamma", out)

    def test_guard_an_empty_known_file(self):
        self.assertEqual(self.run_compare("", "skillevaluator")[0], 0)
        self.assertEqual(self.run_compare("", "skillevaluator", "alpha")[0], 1)
        self.assertEqual(self.run_compare("# only a comment\n\n  \n", "skillspector")[0], 0)

    def test_guard_a_malformed_line_is_refused_in_one_line(self):
        for text in ("skillevaluator\n", "skillevaluator alpha beta\n", "agnix alpha\n",
                     "alpha skillevaluator\n", "skillevaluator: alpha\n"):
            with self.subTest(text=text):
                self.assert_refused_in_one_line(self.run_compare(text, "skillevaluator", "alpha"))

    def test_guard_crlf_and_cr_line_ends_read_like_lf(self):
        for ending in ("\r\n", "\r"):
            with self.subTest(ending=repr(ending)):
                code, out, err = self.run_compare(BASE.replace("\n", ending), "skillevaluator", "alpha", "beta")
                self.assertEqual(code, 0, out + err)

    def test_guard_spaces_and_tabs_around_a_pair_do_not_matter(self):
        text = "skillevaluator alpha   \nskillevaluator\tbeta\t\n   skillspector alpha # why\n"
        code, out, err = self.run_compare(text, "skillevaluator", "alpha", "beta")
        self.assertEqual(code, 0, out + err)

    def test_guard_a_duplicate_line_is_refused(self):
        self.assert_refused_in_one_line(
            self.run_compare("skillevaluator alpha\nskillevaluator alpha  # again\n", "skillevaluator", "alpha"))

    def test_guard_a_gate_name_in_the_wrong_case_is_refused(self):
        self.assert_refused_in_one_line(self.run_compare(BASE, "SkillEvaluator", "alpha", "beta"))
        self.assert_refused_in_one_line(self.run_compare("SkillEvaluator alpha\n", "skillevaluator", "alpha"))

    def test_guard_a_skill_name_in_the_wrong_case_never_passes(self):
        code, out, _ = self.run_compare("skillevaluator Alpha\n", "skillevaluator", "alpha")
        self.assertEqual(code, 1, out)
        self.assertIn("NEW failure: alpha", out)
        self.assertIn("now passes: Alpha", out)

    def test_guard_a_log_file_that_does_not_exist_is_said_and_still_exits_1(self):
        code, out, err = self.run_compare(BASE, "skillevaluator", "alpha", "beta", "gamma",
                                          "--log", "se-{name}.txt")
        self.assertEqual(code, 1, out + err)
        self.assertIn("no log to show for gamma", out)
        self.assertNotIn("Traceback", err)

    def test_guard_a_log_with_bytes_that_are_not_utf8_is_printed_on_a_cp1252_console(self):
        with open(os.path.join(self.tmp, "se-gamma.txt"), "wb") as f:
            f.write(b"first line\n\xff\xfe caf\xe9 \xd9\x85\nlast line\n")
        code, out, err = self.run_compare(BASE, "skillevaluator", "alpha", "beta", "gamma",
                                          "--log", "se-{name}.txt", console="cp1252")
        self.assertEqual(code, 1, out + err)
        self.assertIn("first line", out)
        self.assertIn("last line", out)
        self.assertNotIn("Traceback", err)

    def test_guard_a_missing_known_file_or_a_folder_is_refused(self):
        self.assert_refused_in_one_line(self.run_compare(None, "skillevaluator", "alpha"))
        os.mkdir(self.known)
        self.assert_refused_in_one_line(self.run_compare(None, "skillevaluator", "alpha"))


class TestKnownFileEncodings(GateCase):
    """RED until lead applies shared-file request 1 (all five tests)."""

    # RED until lead applies shared-file request 1
    def test_a_known_file_that_is_not_utf8_is_refused_in_one_line(self):
        raw = ("# caf\xe9\n" + BASE).encode("cp1252")
        self.assert_refused_in_one_line(self.run_compare(raw, "skillevaluator", "alpha", "beta"))

    # RED until lead applies shared-file request 1
    def test_a_utf16_known_file_is_refused_in_one_line(self):
        self.assert_refused_in_one_line(
            self.run_compare(BASE.encode("utf-16"), "skillevaluator", "alpha", "beta"))

    # RED until lead applies shared-file request 1
    def test_a_utf8_byte_order_mark_is_read_as_no_mark(self):
        for text in (BASE, "skillevaluator alpha\nskillevaluator beta\n"):
            with self.subTest(first_line=text.splitlines()[0]):
                code, out, err = self.run_compare(b"\xef\xbb\xbf" + text.encode("utf-8"),
                                                  "skillevaluator", "alpha", "beta")
                self.assertEqual(code, 0, out + err)

    # RED until lead applies shared-file request 1
    def test_a_form_feed_or_line_separator_in_a_comment_does_not_split_the_line(self):
        for mark in ("\x0c", " ", "\x85"):
            with self.subTest(mark=repr(mark)):
                code, out, err = self.run_compare("# a note %s that goes on\n%s" % (mark, BASE),
                                                  "skillevaluator", "alpha", "beta")
                self.assertEqual(code, 0, out + err)

    # RED until lead applies shared-file request 1
    def test_the_message_for_a_very_long_bad_line_stays_short(self):
        code, _, err = self.run_compare("x" * 200000 + "\n", "skillevaluator")
        self.assertEqual(code, 2)
        self.assertLess(len(err), 600, "the whole line was printed (%d characters)" % len(err))


if __name__ == "__main__":
    unittest.main()
