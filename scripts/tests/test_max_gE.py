"""Max test, group gE: regression tests for scripts/skill-build-check.py.

A fresh set of 72 planted faults (one per copy of a skill) found 27 the
checker let through on the base tree. Each test below is one of those
faults, or a guard beside it that must keep passing. Run from the repo root:

    python3 -m unittest discover -s scripts/tests -p "test_max_gE.py" -v
"""

import importlib.util
import os
import textwrap
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))


def _load(name):
    spec = importlib.util.spec_from_file_location("gE_" + name, os.path.join(HERE, name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


base = _load("test_skill_build_check")
Fixture = base.Fixture
GOOD_SKILL_MD = base.GOOD_SKILL_MD
GOOD_YAML = base.GOOD_YAML
GOOD_SCRIPT = base.GOOD_SCRIPT
GOOD_SOURCES = base.GOOD_SOURCES
swap = base.swap
ids = base.ids
with_line = base.with_line


def messages(report, cid, severity=None):
    return [f["message"] for f in report["findings"]
            if f["id"] == cid and (severity is None or f["severity"] == severity)]


class StructureValuesTest(unittest.TestCase):
    def test_empty_title_in_skill_yaml_fails(self):
        fx = Fixture(self, yaml=swap(GOOD_YAML, 'title: "Demo Skill"', 'title: ""'))
        proc, report = fx.check("--no-run")
        self.assertEqual(proc.returncode, 1)
        self.assertTrue(any("title" in m and "empty" in m for m in messages(report, "SBC-01", "FAIL")), report["findings"])

    def test_empty_category_in_skill_yaml_fails(self):
        fx = Fixture(self, yaml=swap(GOOD_YAML, 'category: "Work and knowledge"', "category:"))
        _proc, report = fx.check("--no-run")
        self.assertTrue(any("category" in m and "empty" in m for m in messages(report, "SBC-01", "FAIL")), report["findings"])

    def test_include_in_prompt_that_is_not_true_or_false_fails(self):
        for value in ("maybe", '"yes"', "1"):
            fx = Fixture(self, yaml=swap(GOOD_YAML, "include_in_prompt: true", "include_in_prompt: " + value))
            proc, report = fx.check("--no-run")
            self.assertEqual(proc.returncode, 1, value)
            self.assertTrue(any("include_in_prompt" in m and "true or false" in m
                                for m in messages(report, "SBC-01", "FAIL")), (value, report["findings"]))

    def test_include_in_prompt_true_and_false_pass(self):
        # guard
        for value in ("true", "false"):
            fx = Fixture(self, yaml=swap(GOOD_YAML, "include_in_prompt: true", "include_in_prompt: " + value))
            _proc, report = fx.check("--no-run")
            self.assertNotIn("SBC-01", ids(report), value)

    def test_skill_md_with_frontmatter_and_no_body_fails(self):
        front = GOOD_SKILL_MD[:GOOD_SKILL_MD.index("\n---\n", 4) + 5]
        fx = Fixture(self, skill_md=front, script=None, test=None)
        proc, report = fx.check("--no-run")
        self.assertEqual(proc.returncode, 1)
        self.assertTrue(any("no text after the frontmatter" in m for m in messages(report, "SBC-01", "FAIL")),
                        report["findings"])


class WindowsGuardTest(unittest.TestCase):
    def _script(self, body):
        return swap(GOOD_SCRIPT, "def main():\n", textwrap.dedent(body) + "\n\ndef main():\n")

    def test_an_if_that_calls_fork_does_not_guard_it(self):
        fx = Fixture(self, script=self._script("""\
            def detach():
                if os.fork():
                    raise SystemExit(0)
            """))
        proc, report = fx.check("--no-run")
        self.assertEqual(proc.returncode, 1)
        self.assertTrue(any("os.fork" in m for m in messages(report, "SBC-09", "FAIL")), report["findings"])

    def test_a_while_that_calls_getuid_is_reported(self):
        fx = Fixture(self, script=self._script("""\
            def owner():
                return "root" if os.getuid() == 0 else "user"
            """))
        _proc, report = fx.check("--no-run")
        self.assertTrue(any("os.getuid" in m for m in messages(report, "SBC-09", "FAIL")), report["findings"])

    def test_platform_tests_still_guard_the_call(self):
        # guard: the three usual ways to guard a Unix-only call keep passing
        fx = Fixture(self, script=self._script("""\
            def detach():
                if hasattr(os, "getuid") and os.getuid() == 0:
                    return "root"
                if os.name != "nt":
                    if os.fork():
                        raise SystemExit(0)
                if sys.platform != "win32" and os.fork():
                    raise SystemExit(0)
                return "root" if hasattr(os, "geteuid") and os.geteuid() == 0 else "user"
            """))
        _proc, report = fx.check("--no-run")
        self.assertNotIn("SBC-09", ids(report), report["findings"])


class DocsMatchCodeTest(unittest.TestCase):
    def test_option_the_parser_no_longer_has_fails_even_when_the_word_is_left_in_a_comment(self):
        script = swap(GOOD_SCRIPT, '    parser.add_argument("--json", action="store_true")\n',
                      "    # --json was removed in this version\n")
        fx = Fixture(self, script=script)
        proc, report = fx.check("--no-run")
        self.assertEqual(proc.returncode, 1)
        self.assertIn("demo-check.py has no --json option", messages(report, "SBC-06", "FAIL"))

    def test_script_that_reads_its_options_by_hand_is_still_matched_by_text(self):
        # guard: no argparse, the option is read from sys.argv
        script = textwrap.dedent('''\
            #!/usr/bin/env python3
            """Demo checker. DEM-01 record is an object. DEM-02 record has a name."""
            import sys


            def main():
                as_json = "--json" in sys.argv
                if "--self-test" in sys.argv:
                    print("self-test: 2 of 2 cases passed")
                    return 0
                print("cannot read record" if not as_json else "{}", file=sys.stderr)
                return 2


            if __name__ == "__main__":
                sys.exit(main())
            ''')
        fx = Fixture(self, script=script)
        _proc, report = fx.check("--no-run")
        self.assertEqual(messages(report, "SBC-06", "FAIL"), [])

    def test_one_check_id_the_script_lacks_fails(self):
        fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, "`DEM-07` covers tables."))
        proc, report = fx.check("--no-run")
        self.assertEqual(proc.returncode, 1)
        self.assertTrue(any("DEM-07" in m for m in messages(report, "SBC-06", "FAIL")), report["findings"])

    def test_ids_the_script_has_and_ids_of_another_family_pass(self):
        # guard: DEM-02 exists; ISO-27 and RFC-82 are not this script's ids
        line = "`DEM-02` needs a name. See ISO-27 and RFC-82 for background, and UTF-16 files are refused. There is no DEM-07."
        fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, line))
        _proc, report = fx.check("--no-run")
        self.assertEqual(messages(report, "SBC-06", "FAIL"), [])


class LicenceHostsAndInstallersTest(unittest.TestCase):
    def test_repo_links_on_other_hosts_need_an_entry(self):
        for link in ("https://gitlab.com/acme-evals/judge-prompts", "https://bitbucket.org/acme-evals/judge-prompts",
                     "https://codeberg.org/acme-evals/judge-prompts"):
            fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, "The prompts come from %s." % link))
            proc, report = fx.check("--no-run")
            self.assertEqual(proc.returncode, 1, link)
            self.assertTrue(any("acme-evals/judge-prompts" in m for m in messages(report, "SBC-11", "FAIL")),
                            (link, report["findings"]))

    def test_repo_link_on_another_host_with_a_licensed_entry_passes(self):
        # guard
        sources = GOOD_SOURCES + ("\n- **Judge prompts.** https://gitlab.com/acme-evals/judge-prompts "
                                  "(MIT licence). Cited in: `demo-skill`.\n")
        fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, "The prompts come from https://gitlab.com/acme-evals/judge-prompts."),
                     sources=sources)
        _proc, report = fx.check("--no-run")
        self.assertNotIn("SBC-11", ids(report), report["findings"])

    def test_system_package_installs_need_an_entry(self):
        for command in ("sudo apt-get install -y kappa-plot", "apt install kappa-plot", "conda install kappa-plot",
                        "dnf install kappa-plot", "choco install kappa-plot", "winget install kappa-plot"):
            fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, "Install the plotting tool first: `%s`." % command))
            proc, report = fx.check("--no-run")
            self.assertEqual(proc.returncode, 1, command)
            self.assertTrue(any("kappa-plot" in m for m in messages(report, "SBC-11", "FAIL")),
                            (command, report["findings"]))

    def test_installer_piped_from_the_web_is_reported(self):
        line = "Install the runner with `curl -sSL https://get.judge-runner.dev/install.sh | sh`."
        fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, line))
        proc, report = fx.check("--no-run")
        self.assertEqual(proc.returncode, 1)
        self.assertTrue(any("get.judge-runner.dev" in m for m in messages(report, "SBC-11", "FAIL")), report["findings"])

    def test_a_download_that_is_not_piped_to_a_shell_is_not_an_install(self):
        # guard
        line = "Fetch the sample with `curl -sSL https://data.judge-runner.dev/sample.json -o sample.json`."
        fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, line))
        _proc, report = fx.check("--no-run")
        self.assertNotIn("SBC-11", ids(report), report["findings"])


class TokenCountSavingTest(unittest.TestCase):
    def test_a_saving_stated_as_a_token_count_needs_a_source_type(self):
        for line in ("The short rubric saves 12,000 tokens per run.", "A cached rubric means 9k fewer tokens per call."):
            fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, line))
            proc, report = fx.check("--no-run")
            self.assertEqual(proc.returncode, 1, line)
            self.assertIn("SBC-04", ids(report, "FAIL"), line)

    def test_labelled_or_plain_token_counts_pass(self):
        # guard: a labelled saving, a size limit and a plain count are not unlabelled savings
        for line in ("The short rubric saves 12,000 tokens per run (independent measurement).",
                     "Keep the prompt under 12,000 tokens.",
                     "The window holds 200,000 tokens.",
                     "Set max_tokens to 4,000 tokens for the judge.",
                     "The history is cut at 100,000 tokens by dropping the oldest turns.",
                     "The summary is trimmed to about 2,000 tokens."):
            fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, line))
            _proc, report = fx.check("--no-run")
            self.assertNotIn("SBC-04", ids(report), line)


class PlainScriptPathTest(unittest.TestCase):
    def test_a_command_that_names_the_script_without_the_skill_dir_fails(self):
        md = GOOD_SKILL_MD.replace('python "${CLAUDE_SKILL_DIR}/scripts/demo-check.py"', "python scripts/demo-check.py")
        self.assertNotIn("CLAUDE_SKILL_DIR", md)
        fx = Fixture(self, skill_md=md)
        proc, report = fx.check("--no-run")
        self.assertEqual(proc.returncode, 1)
        self.assertTrue(any("scripts/demo-check.py" in m and "install.py does not copy it" in m.replace("/, so", "")
                            for m in messages(report, "SBC-12", "FAIL")), report["findings"])

    def test_a_plain_mention_beside_the_full_name_passes(self):
        # guard: the file is copied because the doc also names it with the folder variable
        fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, "The checker lives in `scripts/demo-check.py` in the source repo."))
        _proc, report = fx.check("--no-run")
        self.assertEqual(messages(report, "SBC-12", "FAIL"), [])


class TokenRuleWordingTest(unittest.TestCase):
    def test_more_wordings_that_put_whole_output_in_the_chat_warn(self):
        for line in ("Echo every line of the test output back to the user.",
                     "After each edit, print the file again from top to bottom."):
            fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, line))
            _proc, report = fx.check("--no-run")
            self.assertIn("SBC-13", ids(report, "WARN"), line)

    def test_negated_wordings_do_not_warn(self):
        # guard
        for line in ("Never echo every line of the test output back to the user.",
                     "Do not print the file again after each edit; show the diff."):
            fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, line))
            _proc, report = fx.check("--no-run")
            self.assertNotIn("SBC-13", ids(report), line)


class OneWorkedExampleTest(unittest.TestCase):
    """The Anthropic 150,000 to 2,000 tokens / 98.7% figure is one worked example, never a saving to expect."""

    PROMISED = (
        "Expect about 98.7% fewer tokens once tools are files (vendor claim, one worked example).",
        "You will save 98.7% of your tokens with code mode (vendor claim, one illustrative workflow).",
        "This skill guarantees 98.7% fewer tokens (vendor claim; one example, not a benchmark).",
        "A typical run falls from 150,000 to 2,000 tokens, 98.7% less (vendor claim, one worked example).",
        "Anthropic reports 98.7% fewer tokens (vendor claim, one worked example), so plan for a saving of that size.",
        "You get the same 98.7% token saving on your own servers (vendor claim, one example).",
        "Your agent should see 98.7% fewer tokens (vendor claim, one worked example).",
        "A typical run falls from 150,000 to 2,000 tokens (vendor claim, one worked example).",
        "Expect a task to fall from 150k to 2k tokens (vendor claim, one worked example).",
    )
    ONE_EXAMPLE = (
        "One example in Anthropic's post fell 98.7% in tokens (vendor claim, one example, not a benchmark); "
        "do not expect that figure on your own servers.",
        "Anthropic shows one workflow that went from 150,000 to 2,000 tokens (98.7%; vendor claim, one worked "
        "example). Never promise that saving.",
        "The post's one example fell 98.7% in tokens (vendor claim, one example); the saving on your task is "
        "whatever you measure.",
        "That 98.7% is not a typical saving: it is one worked example in a vendor post (vendor claim).",
        "One workflow fell 98.7% in tokens (vendor claim, one example); it should not be read as a typical saving.",
        "One workflow fell 98.7% in tokens (vendor claim, one example). Expect the bridge to exit 2 on a bad config.",
    )

    def test_the_figure_quoted_as_a_saving_to_expect_fails_even_with_its_labels(self):
        for line in self.PROMISED:
            fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, line))
            proc, report = fx.check("--no-run", "--only", "SBC-03")
            self.assertEqual(proc.returncode, 1, line)
            self.assertTrue(any("saving to expect" in m for m in messages(report, "SBC-03", "FAIL")),
                            (line, report["findings"]))

    def test_the_figure_as_one_worked_example_passes(self):
        # guard: the allowed wording, also when it tells the reader not to expect the figure
        for line in self.ONE_EXAMPLE:
            fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, line))
            _proc, report = fx.check("--no-run", "--only", "SBC-03")
            self.assertNotIn("SBC-03", ids(report), (line, report["findings"]))

    def test_the_sentence_in_mcp_code_mode_passes(self):
        # guard: the one place the repo quotes the figure
        path = os.path.join(base.REPO_ROOT, "mcp-code-mode", "SKILL.md")
        with open(path, "r", encoding="utf-8") as handle:
            lines = [line.rstrip("\n") for line in handle if "98.7" in line]
        self.assertEqual(len(lines), 1, lines)
        self.assertIn("150,000 to 2,000 tokens", lines[0])
        fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, lines[0]))
        _proc, report = fx.check("--no-run", "--only", "SBC-03")
        self.assertNotIn("SBC-03", ids(report), report["findings"])

    def test_the_list_file_states_the_rule(self):
        path = os.path.join(base.REPO_ROOT, "how-to-build-a-skill", "references", "forbidden-figures.md")
        with open(path, "r", encoding="utf-8") as handle:
            text = handle.read()
        self.assertIn("never as a saving to expect", text)


class SkillTableTest(unittest.TestCase):
    """The table in how-to-build-a-skill/SKILL.md says what each check does, no more."""

    def setUp(self):
        path = os.path.join(base.REPO_ROOT, "how-to-build-a-skill", "SKILL.md")
        with open(path, "r", encoding="utf-8") as handle:
            self.text = handle.read()

    def test_table_no_longer_claims_what_the_checks_do_not_do(self):
        for claim in ("each arXiv id and quoted figure has a `SOURCES.md` entry that names the skill",
                      "every changed script has a changed test that names it, and a changelog entry |",
                      "every path, option and check id in the docs exists, also in the installed copy",
                      "every linked repo and installed package has an entry that states a licence |"):
            self.assertNotIn(claim, self.text, claim)

    def test_table_states_the_limits_of_the_five_overclaimed_checks(self):
        for needle in ("only with `--base`", "arXiv id", "restricted list", "warning, never a failure",
                       "GitHub, GitLab, Bitbucket or Codeberg", "named beside the script"):
            self.assertIn(needle, self.text, needle)


if __name__ == "__main__":
    unittest.main()
