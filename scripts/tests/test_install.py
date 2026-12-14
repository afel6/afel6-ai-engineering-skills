"""Tests for install.py (the skill installer) and its wrapper install.sh.

Every run uses a throwaway repo copy, a throwaway home folder and a
throwaway target, so nothing outside the temp folders is ever touched.
Run from the repo root:

    python3 -m unittest scripts.tests.test_install -v
"""

import contextlib
import importlib.util
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REAL_REPO = Path(__file__).resolve().parents[2]
HANG_LIMIT = 300  # only catches a hang
HELPER_MAP = {  # script -> files it needs, repo-relative
    "scripts/audit-vibecode.py": ["scripts/js_statements.py"],
    "scripts/airgap-check.py": ["scripts/js_statements.py"],
    "scripts/rag-eval.py": ["scripts/unicode_tokens.py", "scripts/judge-eval.py"],
    "scripts/memory-eval.py": ["scripts/unicode_tokens.py"],
    "scripts/patch-harness-check.py": ["examples/deterministic-agent-harness/atomic_commit.py"],
    "scripts/graph-rag-check.py": ["scripts/graph_rag_selftest.py"],
    "scripts/voice-eval.py": ["scripts/voice_text.py"],
}
REF = "${CLAUDE_SKILL_DIR}/"
REF_RE = re.compile(r"\$\{CLAUDE_SKILL_DIR\}/([^\s\"'`<>()\[\]{}|,;]+)")


# ---------------------------------------------------------------- helpers

def make_tmp(case_or_cls, cleanup=None):
    path = Path(tempfile.mkdtemp(prefix="install-test-")).resolve()
    (cleanup or case_or_cls.addCleanup)(shutil.rmtree, str(path), True)
    return path


def skill_md(name, body=""):
    return f'---\nname: {name}\ndescription: "Test skill {name}."\n---\n\n{body}\n'


def write_tree(root, files):
    for rel, content in files.items():
        path = Path(root) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        if isinstance(content, str):
            content = content.encode("utf-8")
        path.write_bytes(content)


def snapshot(root):
    """Every folder and file under root as {relative posix path: bytes or None}."""
    out = {}
    for base, dirs, files in os.walk(root):
        for name in dirs + files:
            full = Path(base) / name
            rel = full.relative_to(root).as_posix()
            out[rel] = full.read_bytes() if full.is_file() and not full.is_symlink() else None
    return out


def tree_files(root):
    return {k for k, v in snapshot(root).items() if v is not None}


def child_env(home):
    env = dict(os.environ)
    env.update(HOME=str(home), USERPROFILE=str(home),
               PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    return env


def run_installer(repo, args, home, cwd, stdin=subprocess.DEVNULL):
    proc = subprocess.run(
        [sys.executable, str(Path(repo) / "install.py")] + list(args),
        stdin=stdin, capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=HANG_LIMIT, env=child_env(home), cwd=str(cwd))
    return proc.returncode, proc.stdout, proc.stderr


def run_main(repo, argv, answers, home, cwd):
    """Call install.main in-process as if on a terminal; answers feed input()."""
    spec = importlib.util.spec_from_file_location("install_under_test", Path(repo) / "install.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    out, err = io.StringIO(), io.StringIO()
    old_cwd = os.getcwd()
    env = {"HOME": str(home), "USERPROFILE": str(home)}
    with mock.patch.dict(os.environ, env), \
            mock.patch.object(mod, "stdin_is_terminal", return_value=True), \
            mock.patch("builtins.input", side_effect=list(answers)) as fake_input, \
            contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        os.chdir(cwd)
        try:
            code = mod.main(list(argv))
        except SystemExit as exc:
            code = exc.code
        finally:
            os.chdir(old_cwd)
    return code, out.getvalue(), err.getvalue(), fake_input


def build_repo(root, skills, scripts=None, extra=None, with_sh=False):
    """Make a repo in root: install.py, skill folders {name: {rel: text}}, extra root files."""
    root = Path(root)
    shutil.copy2(REAL_REPO / "install.py", root / "install.py")
    if with_sh:
        shutil.copy2(REAL_REPO / "install.sh", root / "install.sh")
    for name, files in skills.items():
        write_tree(root / name, files)
    write_tree(root, {**(scripts or {}), **(extra or {})})
    return root


def one_line(testcase, err):
    lines = [x for x in err.splitlines() if x.strip()]
    testcase.assertEqual(len(lines), 1, err)
    testcase.assertNotIn("Traceback", err)


# ------------------------------------------------- fixture repo from real files

def build_real_like_repo(root):
    root = Path(root)
    shutil.copy2(REAL_REPO / "install.py", root / "install.py")
    shutil.copy2(REAL_REPO / "install.sh", root / "install.sh")
    (root / "scripts").mkdir()
    for f in (REAL_REPO / "scripts").glob("*.py"):
        shutil.copy2(f, root / "scripts" / f.name)
    shutil.copytree(REAL_REPO / "examples", root / "examples",
                    ignore=shutil.ignore_patterns("__pycache__"))
    scripts = sorted(p.name for p in (root / "scripts").glob("*.py"))
    all_refs = "\n".join(f"- `{REF}scripts/{n}`" for n in scripts)
    all_refs += f"\n- {REF}examples/ship-and-signal/example-claims.json.\n- see {REF}references/notes.md:\n"
    helper_refs = "\n".join(f"- `{REF}{rel}`" for rel in HELPER_MAP)
    skills = {
        "all-refs": {
            "SKILL.md": skill_md("all-refs", all_refs),
            "references/notes.md": "# notes\n",
            "assets/blob.bin": bytes(range(256)),
            "assets/deep/x.txt": "deep\n",
            "__pycache__/junk.pyc": b"\0\1",
            "assets/__pycache__/junk.pyc": b"\0\1",
        },
        "helper-deps": {"SKILL.md": skill_md("helper-deps", helper_refs)},
        "folder-ref": {"SKILL.md": skill_md("folder-ref", f"Use `{REF}examples/ship-and-signal/` here.")},
        "plain": {"SKILL.md": skill_md("plain", "No references."), "notes/a.md": "a\n"},
    }
    for name, files in skills.items():
        write_tree(root / name, files)
    write_tree(root, {"docs/README.md": "# docs, not a skill\n"})
    return root


def repo_files(root, rel):
    base = Path(root) / rel
    if base.is_file():
        return {rel: base.read_bytes()}
    return {f"{rel.rstrip('/')}/{k}": v for k, v in snapshot(base).items()
            if v is not None and "__pycache__" not in k.split("/")}


class InstallCase(unittest.TestCase):
    """Base: a fresh home, cwd and target per test."""

    def setUp(self):
        self.home = make_tmp(self)
        self.cwd = make_tmp(self)
        self.target = make_tmp(self) / "skills"

    def run_inst(self, repo, *args):
        return run_installer(repo, args, self.home, self.cwd)

    def assert_nothing_written(self):
        self.assertEqual(snapshot(self.home), {})
        self.assertEqual(snapshot(self.cwd), {})
        self.assertFalse(self.target.exists())


# --------------------------------------------------------- real-like fixture

class TestInstallFromFixtureRepo(InstallCase):
    @classmethod
    def setUpClass(cls):
        cls.repo = build_real_like_repo(make_tmp(cls, cls.addClassCleanup))

    def install(self, skills, *extra):
        code, out, err = self.run_inst(self.repo, "--target", str(self.target),
                                       "--skills", skills, *extra)
        return code, out, err

    def test_list_prints_sorted_skill_names_and_writes_nothing(self):
        code, out, _ = self.run_inst(self.repo, "--list")
        self.assertEqual(code, 0)
        self.assertEqual(out.split(), ["all-refs", "folder-ref", "helper-deps", "plain"])
        self.assertEqual(snapshot(self.home), {})
        self.assertEqual(snapshot(self.cwd), {})

    def test_skill_folder_files_are_byte_equal_without_pycache(self):
        code, _, err = self.install("all-refs")
        self.assertEqual(code, 0, err)
        want = repo_files(self.repo, "all-refs")
        got = repo_files(self.target, "all-refs")
        self.assertEqual(got.keys() & want.keys(), want.keys())
        for rel, data in want.items():
            self.assertEqual(got[rel], data, rel)
        self.assertEqual([k for k in tree_files(self.target) if "__pycache__" in k], [])

    def test_every_script_example_and_inside_reference_arrive_once(self):
        self.install("all-refs")
        base = self.target / "all-refs"
        for f in (self.repo / "scripts").glob("*.py"):
            self.assertEqual((base / "scripts" / f.name).read_bytes(), f.read_bytes(), f.name)
        claims = "examples/ship-and-signal/example-claims.json"
        self.assertEqual((base / claims).read_bytes(), (self.repo / claims).read_bytes())
        self.assertEqual((base / "references/notes.md").read_text(), "# notes\n")
        self.assertFalse((base / "references/references").exists())

    # wrong implementation: copies only the referenced files, not what they import
    def test_helpers_arrive_through_dependency_resolution(self):
        code, _, err = self.install("helper-deps")
        self.assertEqual(code, 0, err)
        base = self.target / "helper-deps"
        for script, helpers in HELPER_MAP.items():
            for rel in [script] + helpers:
                self.assertEqual((base / rel).read_bytes(), (self.repo / rel).read_bytes(), rel)

    # wrong implementation: copies the whole scripts/ folder
    def test_unreferenced_scripts_are_not_copied(self):
        self.install("helper-deps")
        self.assertFalse((self.target / "helper-deps/scripts/cost-check.py").exists())

    def test_folder_reference_installs_every_file_of_the_folder(self):
        code, _, err = self.install("folder-ref")
        self.assertEqual(code, 0, err)
        want = repo_files(self.repo, "examples/ship-and-signal")
        self.assertTrue(want)
        for rel, data in want.items():
            self.assertEqual((self.target / "folder-ref" / rel).read_bytes(), data, rel)

    def test_skills_all_installs_every_skill_but_not_docs(self):
        code, _, err = self.install("all")
        self.assertEqual(code, 0, err)
        names = sorted(p.name for p in self.target.iterdir())
        self.assertEqual(names, ["all-refs", "folder-ref", "helper-deps", "plain"])

    def test_skills_list_installs_only_those_named(self):
        self.install("plain,folder-ref")
        self.assertEqual(sorted(p.name for p in self.target.iterdir()), ["folder-ref", "plain"])

    def test_unknown_skill_exits_2_names_it_and_writes_nothing(self):
        code, _, err = self.install("plain,no-such-skill")
        self.assertEqual(code, 2)
        self.assertIn("no-such-skill", err)
        self.assert_nothing_written()

    def test_docs_folder_is_not_a_skill(self):
        code, _, err = self.install("docs")
        self.assertEqual(code, 2)
        self.assertIn("docs", err)
        self.assert_nothing_written()

    def test_dry_run_names_skills_and_outside_files_and_writes_nothing(self):
        code, out, err = self.install("helper-deps", "--dry-run")
        self.assertEqual(code, 0, err)
        self.assertIn("helper-deps", out)
        norm = out.replace("\\", "/")
        for rel in ("scripts/js_statements.py", "scripts/unicode_tokens.py",
                    "examples/deterministic-agent-harness/atomic_commit.py"):
            self.assertIn(rel, norm)
        self.assert_nothing_written()

    def test_dry_run_does_not_create_missing_agent_folders(self):
        code, _, _ = self.run_inst(self.repo, "--agent", "claude", "--skills", "plain", "--dry-run")
        self.assertEqual(code, 0)
        self.assertEqual(snapshot(self.home), {})


# ------------------------------------------------------------ targets, usage

class TestTargetsAndUsage(InstallCase):
    def setUp(self):
        super().setUp()
        self.repo = build_repo(make_tmp(self), {"alpha": {"SKILL.md": skill_md("alpha")}})

    def test_claude_agent_goes_to_home_dot_claude_skills(self):
        code, _, err = self.run_inst(self.repo, "--agent", "claude", "--skills", "all")
        self.assertEqual(code, 0, err)
        self.assertTrue((self.home / ".claude/skills/alpha/SKILL.md").is_file())

    def test_muse_agent_goes_to_home_workspace_custom_skills(self):
        code, _, err = self.run_inst(self.repo, "--agent", "muse", "--skills", "all")
        self.assertEqual(code, 0, err)
        self.assertTrue((self.home / "workspace/custom-skills/alpha/SKILL.md").is_file())

    def test_cursor_agent_goes_to_cwd_dot_cursor_skills(self):
        code, _, err = self.run_inst(self.repo, "--agent", "cursor", "--skills", "all")
        self.assertEqual(code, 0, err)
        self.assertTrue((self.cwd / ".cursor/skills/alpha/SKILL.md").is_file())
        self.assertEqual(snapshot(self.home), {})

    # wrong implementation: lets --agent win over --target
    def test_target_wins_over_agent(self):
        code, _, err = self.run_inst(self.repo, "--agent", "claude", "--target",
                                     str(self.target), "--skills", "all")
        self.assertEqual(code, 0, err)
        self.assertTrue((self.target / "alpha/SKILL.md").is_file())
        self.assertEqual(snapshot(self.home), {})

    def test_agent_dir_uses_target(self):
        code, _, err = self.run_inst(self.repo, "--agent", "dir", "--target",
                                     str(self.target), "--skills", "all")
        self.assertEqual(code, 0, err)
        self.assertTrue((self.target / "alpha/SKILL.md").is_file())

    def test_no_skills_and_no_terminal_exits_2_mentions_flag(self):
        code, _, err = self.run_inst(self.repo, "--target", str(self.target))
        self.assertEqual(code, 2)
        self.assertIn("--skills", err)
        self.assert_nothing_written()

    def test_agent_dir_without_target_exits_2(self):
        code, _, _ = self.run_inst(self.repo, "--agent", "dir", "--skills", "all")
        self.assertEqual(code, 2)
        self.assert_nothing_written()

    def test_target_equal_to_repo_exits_2(self):
        before = snapshot(self.repo)
        code, _, _ = self.run_inst(self.repo, "--target", str(self.repo), "--skills", "all")
        self.assertEqual(code, 2)
        self.assertEqual(snapshot(self.repo), before)

    def test_target_folder_is_created_when_its_parent_exists(self):
        self.assertFalse(self.target.exists())
        code, _, _ = self.run_inst(self.repo, "--target", str(self.target), "--skills", "all")
        self.assertEqual(code, 0)
        self.assertTrue(self.target.is_dir())

    def test_target_whose_parent_is_missing_exits_1_one_line_and_creates_nothing(self):
        missing = self.target.parent / "no" / "such" / "skills"
        code, _, err = self.run_inst(self.repo, "--target", str(missing), "--skills", "all")
        self.assertEqual(code, 1)
        one_line(self, err)
        self.assertFalse((self.target.parent / "no").exists())

    def test_target_that_is_a_file_exits_1_one_line(self):
        self.target.parent.mkdir(exist_ok=True)
        self.target.write_text("i am a file")
        code, _, err = self.run_inst(self.repo, "--target", str(self.target), "--skills", "all")
        self.assertEqual(code, 1)
        one_line(self, err)
        self.assertEqual(self.target.read_text(), "i am a file")

    @unittest.skipIf(os.name == "nt", "a ~name is looked up only on POSIX")
    def test_unknown_home_user_in_target_exits_2_one_line(self):
        skill = sorted(p.name for p in self.repo.iterdir() if (p / "SKILL.md").is_file())[0]
        code, _, err = self.run_inst(self.repo, "--target", "~nosuchuser-x9/skills", "--skills", skill)
        self.assertEqual(code, 2)
        one_line(self, err)

    def test_target_below_a_file_exits_1_one_line(self):
        self.target.parent.mkdir(exist_ok=True)
        blocker = self.target.parent / "blocker"
        blocker.write_text("i am a file")
        code, _, err = self.run_inst(self.repo, "--target", str(blocker / "skills"), "--skills", "all")
        self.assertEqual(code, 1)
        one_line(self, err)
        self.assertEqual(blocker.read_text(), "i am a file")

    @unittest.skipUnless(os.name == "posix" and hasattr(os, "geteuid") and os.geteuid() != 0,
                         "needs POSIX and a non-root user")
    def test_unwritable_target_exits_1_one_line(self):
        self.target.mkdir()
        self.target.chmod(0o555)
        self.addCleanup(self.target.chmod, 0o755)
        code, _, err = self.run_inst(self.repo, "--target", str(self.target), "--skills", "all")
        self.assertEqual(code, 1)
        one_line(self, err)


# --------------------------------------------------------- existing installs

class TestExistingInstall(InstallCase):
    def setUp(self):
        super().setUp()
        skills = {n: {"SKILL.md": skill_md(n), "new.txt": f"new {n}\n"} for n in ("alpha", "beta")}
        self.repo = build_repo(make_tmp(self), skills)
        write_tree(self.target, {"alpha/SKILL.md": "OLD\n", "alpha/old-only.txt": "old\n"})
        self.old = snapshot(self.target / "alpha")

    def test_not_a_terminal_keeps_existing_reports_force_and_installs_others(self):
        code, _, err = self.run_inst(self.repo, "--target", str(self.target), "--skills", "all")
        self.assertEqual(code, 1)
        self.assertIn("--force", err)
        self.assertEqual(snapshot(self.target / "alpha"), self.old)
        self.assertEqual((self.target / "beta/new.txt").read_text(), "new beta\n")

    def test_force_replaces_and_removes_files_only_the_old_install_had(self):
        code, _, err = self.run_inst(self.repo, "--target", str(self.target),
                                     "--skills", "all", "--force")
        self.assertEqual(code, 0, err)
        self.assertEqual((self.target / "alpha/new.txt").read_text(), "new alpha\n")
        self.assertNotEqual((self.target / "alpha/SKILL.md").read_text(), "OLD\n")
        self.assertFalse((self.target / "alpha/old-only.txt").exists())

    def test_terminal_answer_yes_in_any_case_replaces(self):
        for answer in ("y", "Y", "yes", "YES", "YeS"):
            with self.subTest(answer=answer):
                write_tree(self.target, {"alpha/old-only.txt": "old\n"})
                code, _, err, fake = run_main(self.repo, ["--target", str(self.target),
                                              "--skills", "alpha"], [answer], self.home, self.cwd)
                self.assertEqual(code, 0, err)
                self.assertEqual(fake.call_count, 1)
                self.assertFalse((self.target / "alpha/old-only.txt").exists())
                self.assertTrue((self.target / "alpha/new.txt").exists())
                shutil.rmtree(self.target / "alpha")
                write_tree(self.target, {"alpha/SKILL.md": "OLD\n"})

    # wrong implementation: treats any non-empty answer as yes
    def test_terminal_any_other_answer_keeps_existing_and_exits_0(self):
        for answer in ("n", "no", "", "maybe", "yep", "ye"):
            with self.subTest(answer=answer):
                code, _, err, fake = run_main(self.repo, ["--target", str(self.target),
                                              "--skills", "all"], [answer], self.home, self.cwd)
                self.assertEqual(code, 0, err)
                self.assertEqual(fake.call_count, 1)
                self.assertEqual(snapshot(self.target / "alpha"), self.old)
                self.assertEqual((self.target / "beta/new.txt").read_text(), "new beta\n")
                shutil.rmtree(self.target / "beta")

    def test_force_does_not_prompt_on_a_terminal(self):
        code, _, err, fake = run_main(self.repo, ["--target", str(self.target), "--skills",
                                      "alpha", "--force"], [], self.home, self.cwd)
        self.assertEqual(code, 0, err)
        self.assertEqual(fake.call_count, 0)
        self.assertFalse((self.target / "alpha/old-only.txt").exists())


# ---------------------------------------------------------- skills prompt

class TestSkillsPrompt(InstallCase):
    def setUp(self):
        super().setUp()
        self.repo = build_repo(make_tmp(self), {n: {"SKILL.md": skill_md(n)}
                                                for n in ("gamma", "alpha", "beta")})

    def chosen(self, answer):
        code, _, err, fake = run_main(self.repo, ["--target", str(self.target)],
                                      [answer], self.home, self.cwd)
        self.assertEqual(code, 0, err)
        self.assertEqual(fake.call_count, 1)  # one skills prompt, no agent prompt
        return sorted(p.name for p in self.target.iterdir())

    def test_numbers_follow_the_list_order(self):
        self.assertEqual(self.chosen("1 3"), ["alpha", "gamma"])

    def test_names_separated_by_commas(self):
        self.assertEqual(self.chosen("beta,gamma"), ["beta", "gamma"])

    def test_all(self):
        self.assertEqual(self.chosen("all"), ["alpha", "beta", "gamma"])

    def test_mixed_numbers_names_spaces_and_commas(self):
        self.assertEqual(self.chosen("2, gamma"), ["beta", "gamma"])
        shutil.rmtree(self.target)
        self.assertEqual(self.chosen("3,alpha"), ["alpha", "gamma"])


# ------------------------------------------------- references and path parsing

class TestReferenceHandling(InstallCase):
    def repo_with(self, body, nested_md=None, extra=None):
        files = {"SKILL.md": skill_md("s", body)}
        if nested_md:
            files["references/more.md"] = nested_md
        names = ["a.py", "b.py", "c.py", "d.py", "e.py", "f.py"]
        scripts = {f"scripts/{n}": "print('x')\n" for n in names}
        return build_repo(make_tmp(self), {"s": files, "ok": {"SKILL.md": skill_md("ok")}},
                          scripts=scripts, extra=extra)

    def installed(self, repo, *extra):
        code, out, err = self.run_inst(repo, "--target", str(self.target), "--skills", "all", *extra)
        return code, out, err

    def test_path_endings_quotes_brackets_punctuation(self):
        body = (f"see `{REF}scripts/a.py`.\n"
                f"and {REF}scripts/b.py.\n"
                f"({REF}scripts/c.py)\n"
                f'[x]({REF}scripts/d.py) and "{REF}scripts/e.py", then {REF}scripts/f.py:\n')
        code, _, err = self.installed(self.repo_with(body))
        self.assertEqual(code, 0, err)
        for n in "abcdef":
            self.assertTrue((self.target / f"s/scripts/{n}.py").is_file(), n)

    def test_reference_in_a_nested_md_file_counts(self):
        repo = self.repo_with("none", nested_md=f"use {REF}scripts/a.py\n")
        code, _, err = self.installed(repo)
        self.assertEqual(code, 0, err)
        self.assertTrue((self.target / "s/scripts/a.py").is_file())
        self.assertFalse((self.target / "s/scripts/b.py").exists())

    def test_missing_referenced_file_exits_1_names_path_writes_nothing(self):
        repo = self.repo_with(f"use {REF}scripts/nope.py now")
        code, _, err = self.installed(repo)
        self.assertEqual(code, 1)
        self.assertIn("scripts/nope.py", err.replace("\\", "/"))
        self.assertFalse(self.target.exists())  # the valid skill "ok" is not installed either

    def test_dotdot_reference_exits_1_names_path_writes_nothing(self):
        repo = self.repo_with(f"use {REF}../secret.txt now", extra={"secret.txt": "s"})
        code, _, err = self.installed(repo)
        self.assertEqual(code, 1)
        self.assertIn("..", err)
        self.assertFalse(self.target.exists())

    def test_backslash_reference_exits_1_names_it_writes_nothing(self):
        repo = self.repo_with(f"use {REF}..\\install.py now")
        code, _, err = self.installed(repo)
        self.assertEqual(code, 1)
        one_line(self, err)
        self.assertIn("..\\install.py", err)
        self.assertFalse(self.target.exists())

    def test_reference_naming_no_file_exits_1_writes_nothing(self):
        repo = self.repo_with(f"use {REF}. now")
        code, _, err = self.installed(repo)
        self.assertEqual(code, 1)
        one_line(self, err)
        self.assertFalse(self.target.exists())

    def test_symlink_in_skill_folder_exits_1_says_link_writes_nothing(self):
        repo = self.repo_with("plain")
        try:
            os.symlink(repo / "scripts" / "a.py", repo / "s" / "linked.py")
        except (OSError, NotImplementedError):
            self.skipTest("symbolic links not available")
        code, _, err = self.installed(repo)
        self.assertEqual(code, 1)
        self.assertIn("link", err.lower())
        self.assertFalse(self.target.exists())

    def test_symlink_in_a_referenced_folder_exits_1(self):
        repo = self.repo_with(f"use {REF}assets/", extra={"assets/real.txt": "r"})
        try:
            os.symlink(repo / "assets" / "real.txt", repo / "assets" / "l.txt")
        except (OSError, NotImplementedError):
            self.skipTest("symbolic links not available")
        code, _, err = self.installed(repo)
        self.assertEqual(code, 1)
        self.assertIn("link", err.lower())
        self.assertFalse(self.target.exists())

    def test_dry_run_with_a_broken_reference_still_exits_1(self):
        repo = self.repo_with(f"use {REF}scripts/nope.py now")
        code, _, err = self.installed(repo, "--dry-run")
        self.assertEqual(code, 1)
        self.assertIn("nope.py", err)

    def test_imports_and_loaded_files_resolve_recursively(self):
        main = ("import os, sys\nimport helper\nfrom other import thing\n"
                "P = os.path.join(HERE, \"..\", \"examples\", \"k\", \"loaded.py\")\n")
        scripts = {
            "scripts/main.py": main,
            "scripts/helper.py": "import deep\n",
            "scripts/deep.py": "X = 1\n",
            "scripts/other.py": "thing = 1\n",
            "scripts/unused.py": "Y = 1\n",
            "examples/k/loaded.py": "import sibling\n",
            "examples/k/sibling.py": "Z = 1\n",
        }
        repo = build_repo(make_tmp(self), {"s": {"SKILL.md": skill_md("s", f"{REF}scripts/main.py")}},
                          scripts=scripts)
        code, _, err = self.run_inst(repo, "--target", str(self.target), "--skills", "s")
        self.assertEqual(code, 0, err)
        got = tree_files(self.target / "s")
        want = {"SKILL.md", "scripts/main.py", "scripts/helper.py", "scripts/deep.py",
                "scripts/other.py", "examples/k/loaded.py", "examples/k/sibling.py"}
        self.assertEqual(got, want)


# ----------------------------------------------------- install.sh wrapper

@unittest.skipUnless(os.name == "posix" and os.path.exists("/bin/bash"), "needs POSIX bash")
class TestWrapper(InstallCase):
    def setUp(self):
        super().setUp()
        self.repo = build_repo(make_tmp(self), {n: {"SKILL.md": skill_md(n)} for n in ("b1", "a1")},
                               with_sh=True)

    def shim_dir(self, names):
        d = make_tmp(self)
        for name, body in names.items():
            path = d / name
            path.write_text(f"#!/bin/sh\n{body}\n")
            path.chmod(0o755)
        return d

    def run_sh(self, path_dir):
        env = child_env(self.home)
        env["PATH"] = str(path_dir)
        proc = subprocess.run(["/bin/bash", str(self.repo / "install.sh"), "--list"],
                              stdin=subprocess.DEVNULL, capture_output=True, text=True,
                              env=env, timeout=HANG_LIMIT, cwd=str(self.cwd))
        return proc.returncode, proc.stdout, proc.stderr

    def test_falls_back_to_python_when_python3_is_missing(self):
        d = self.shim_dir({"python": f'exec "{sys.executable}" "$@"'})
        code, out, err = self.run_sh(d)
        self.assertEqual(code, 0, err)
        self.assertEqual(out.split(), ["a1", "b1"])

    # wrong implementation: prefers python over python3
    def test_prefers_python3_when_both_exist(self):
        d = self.shim_dir({"python3": f'exec "{sys.executable}" "$@"', "python": "exit 99"})
        code, out, err = self.run_sh(d)
        self.assertEqual(code, 0, err)
        self.assertEqual(out.split(), ["a1", "b1"])

    def test_no_interpreter_exits_non_zero_with_a_message(self):
        code, _, err = self.run_sh(make_tmp(self))
        self.assertNotEqual(code, 0)
        self.assertTrue(err.strip())


# --------------------------------------------- installed scripts still work

def runnable_scripts(skill_dir):
    return [p for p in sorted((Path(skill_dir) / "scripts").glob("*.py"))
            if 'if __name__ == "__main__"' in p.read_text(encoding="utf-8", errors="replace")]


def assert_help_runs(case, skill_dir, cwd):
    for script in runnable_scripts(skill_dir):
        proc = subprocess.run([sys.executable, str(script), "--help"], stdin=subprocess.DEVNULL,
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=HANG_LIMIT, cwd=str(cwd), env=child_env(cwd))
        case.assertEqual(proc.returncode, 0, f"{script.name}: {proc.stderr[-300:]}")


class TestInstalledScriptsRun(InstallCase):
    @classmethod
    def setUpClass(cls):
        cls.repo = build_real_like_repo(make_tmp(cls, cls.addClassCleanup))
        cls.out = make_tmp(cls, cls.addClassCleanup)
        home = make_tmp(cls, cls.addClassCleanup)
        code, _, err = run_installer(cls.repo, ["--target", str(cls.out / "skills"), "--skills",
                                                "all-refs,helper-deps"], home, home)
        if code != 0:
            raise AssertionError(f"install failed: {err[-300:]}")
        cls.skills = cls.out / "skills"

    def test_every_installed_script_with_a_main_answers_help(self):
        self.assertTrue(runnable_scripts(self.skills / "all-refs"))
        for name in ("all-refs", "helper-deps"):
            assert_help_runs(self, self.skills / name, self.cwd)


# ------------------------------------------------------------ the real repo

class TestRealRepoInstall(InstallCase):
    def test_every_skill_installs_and_its_references_resolve(self):
        code, listing, err = run_installer(REAL_REPO, ["--list"], self.home, self.cwd)
        self.assertEqual(code, 0, err)
        names = listing.split()
        self.assertTrue(names)
        code, _, err = run_installer(REAL_REPO, ["--agent", "claude", "--skills", "all"],
                                     self.home, self.cwd)
        self.assertEqual(code, 0, err)
        root = self.home / ".claude/skills"
        for name in names:
            skill = root / name
            self.assertTrue((skill / "SKILL.md").is_file(), name)
            for md in skill.rglob("*.md"):
                text = md.read_text(encoding="utf-8", errors="replace")
                for ref in REF_RE.findall(text):
                    ref = ref.rstrip(".:")
                    self.assertTrue((skill / ref).exists(), f"{name}: {ref} (in {md.name})")
            if (skill / "scripts").is_dir():
                assert_help_runs(self, skill, self.cwd)


if __name__ == "__main__":
    unittest.main()
