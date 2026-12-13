"""Max-test round, group gG: the installer (install.py and install.sh).

Two defects, each with tests that failed on the unmodified install.py:

  1. A --target inside a folder the installer copies from (a skill folder,
     scripts/, examples/, servers/) was accepted with exit 0. The copies
     landed in the repo's own source folders, so a later install of that
     skill, or of a skill that names that folder, carried them along.
  2. --dry-run printed "Would install" and exited 0 for a target that a
     real run refuses (a file, a path below a file, a missing parent).

The rest are guards: behaviour that was already right and must stay right.
Each guard says so in its name or docstring.

Every run uses a throwaway repo copy, home, cwd and target. Run from the
repo root:

    python3 -m unittest scripts/tests/test_max_gG_install.py -v
"""

import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REAL_REPO = Path(__file__).resolve().parents[2]
HANG_LIMIT = 300  # only catches a hang


def posix_bash():
    """bash that can run install.sh, as a full path, or None. On Windows,
    bash.exe in System32 or WindowsApps is the WSL launcher: with no Linux
    installed it only says so and exits 1, so it does not count."""
    bash = shutil.which("bash")
    if bash and os.name == "nt":
        folder = os.path.normcase(os.path.dirname(bash))
        system32 = os.path.normcase(os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32"))
        if folder == system32 or folder.endswith(os.path.normcase(r"\WindowsApps")):
            return None
    return bash


BASH = posix_bash()
REF = "${CLAUDE_SKILL_DIR}/"


def make_tmp(case_or_cls, cleanup=None, prefix="max-gG-install-"):
    path = Path(tempfile.mkdtemp(prefix=prefix)).resolve()
    (cleanup or case_or_cls.addCleanup)(shutil.rmtree, str(path), True)
    return path


def skill_md(name, body=""):
    return f'---\nname: {name}\ndescription: "Test skill {name}."\n---\n\n{body}\n'


def write_tree(root, files):
    for rel, content in files.items():
        path = Path(root) / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(content.encode("utf-8") if isinstance(content, str) else content)


def snapshot(root):
    """Every folder and file under root as {relative posix path: bytes or None}."""
    out = {}
    for base, dirs, files in os.walk(root):
        for name in dirs + files:
            full = Path(base) / name
            rel = full.relative_to(root).as_posix()
            out[rel] = full.read_bytes() if full.is_file() and not full.is_symlink() else None
    return out


def child_env(home, **extra):
    env = dict(os.environ)
    env.update(HOME=str(home), USERPROFILE=str(home),
               PYTHONDONTWRITEBYTECODE="1", PYTHONIOENCODING="utf-8")
    env.update(extra)
    return env


def run_installer(repo, args, home, cwd, env=None):
    proc = subprocess.run(
        [sys.executable, "-B", str(Path(repo) / "install.py")] + [str(a) for a in args],
        stdin=subprocess.DEVNULL, capture_output=True, text=True, encoding="utf-8",
        errors="replace", timeout=HANG_LIMIT, env=env or child_env(home), cwd=str(cwd))
    return proc.returncode, proc.stdout, proc.stderr


def build_repo(root):
    """A small repo: two skills, one of which calls a script and an example."""
    root = Path(root)
    shutil.copy2(REAL_REPO / "install.py", root / "install.py")
    shutil.copy2(REAL_REPO / "install.sh", root / "install.sh")
    write_tree(root, {
        "alpha/SKILL.md": skill_md(
            "alpha", f"Run `{REF}scripts/tool.py` on `{REF}examples/alpha/data.json`.\n"
                     f"The pinned files are in {REF}servers."),
        "alpha/references/notes.md": "# notes\n",
        "beta/SKILL.md": skill_md("beta", "No references."),
        "scripts/tool.py": "print('tool')\n",
        "scripts/tests/test_tool.py": "# a test\n",
        "examples/alpha/data.json": "{}\n",
        "servers/pins.json": "{}\n",
        "docs/README.md": "# docs, not a skill\n",
    })
    return root


def one_line(case, err):
    lines = [x for x in err.splitlines() if x.strip()]
    case.assertEqual(len(lines), 1, err)
    case.assertNotIn("Traceback", err)


class InstallCase(unittest.TestCase):
    def setUp(self):
        self.home = make_tmp(self)
        self.cwd = make_tmp(self)
        self.repo = build_repo(make_tmp(self))
        self.before = snapshot(self.repo)

    def run_inst(self, *args, cwd=None):
        return run_installer(self.repo, args, self.home, cwd or self.cwd)

    def assert_repo_untouched(self):
        self.assertEqual(snapshot(self.repo), self.before, "the installer wrote into its own repo")


# ------------------------------------------- 1. a target inside source folders

class TestTargetInsideAFolderTheInstallerCopiesFrom(InstallCase):
    """Fix gG-I1. Red on the base install.py: every case exited 0 and wrote."""

    def refused(self, target, *extra):
        code, out, err = self.run_inst("--target", target, "--skills", "all", *extra)
        self.assertEqual(code, 2, f"{target}: exit {code}\n{out}{err}")
        one_line(self, err)
        self.assertIn("this repo", err)
        self.assertNotIn("Installed", out)
        self.assert_repo_untouched()
        return err

    def test_a_skill_folder_is_refused(self):
        err = self.refused(self.repo / "alpha")
        self.assertIn("alpha", err)

    def test_a_folder_below_a_skill_folder_is_refused(self):
        self.refused(self.repo / "alpha" / "references")

    def test_a_new_folder_below_a_skill_folder_is_refused(self):
        self.refused(self.repo / "beta" / "installed")

    def test_the_scripts_folder_is_refused(self):
        err = self.refused(self.repo / "scripts")
        self.assertIn("scripts", err)

    def test_a_folder_below_scripts_is_refused(self):
        self.refused(self.repo / "scripts" / "tests")

    def test_an_example_folder_is_refused(self):
        self.refused(self.repo / "examples" / "alpha")

    def test_the_servers_folder_is_refused(self):
        self.refused(self.repo / "servers")

    def test_force_cannot_replace_an_example_folder_named_like_a_skill(self):
        """Base: --target examples --skills alpha --force swapped examples/alpha for the install."""
        self.refused(self.repo / "examples", "--force")
        self.assertEqual((self.repo / "examples" / "alpha" / "data.json").read_text(), "{}\n")

    def test_a_path_that_climbs_back_into_a_skill_folder_is_refused(self):
        self.refused(str(self.repo / "docs" / ".." / "alpha"))

    def test_a_relative_target_from_the_repo_root_is_refused(self):
        code, out, err = self.run_inst("--target", "scripts", "--skills", "beta", cwd=self.repo)
        self.assertEqual(code, 2, out + err)
        one_line(self, err)
        self.assert_repo_untouched()

    def test_dry_run_gives_the_same_refusal(self):
        real = self.refused(self.repo / "alpha")
        dry = self.refused(self.repo / "alpha", "--dry-run")
        self.assertEqual(real, dry)

    @unittest.skipIf(os.name == "nt", "making a link needs a privilege on Windows")
    def test_a_link_to_a_skill_folder_is_refused(self):
        link = self.cwd / "link-to-alpha"
        os.symlink(self.repo / "alpha", link, target_is_directory=True)
        self.refused(link)

    def test_a_later_install_does_not_carry_an_earlier_one(self):
        """What the refusal protects: beta copied into alpha, then alpha installed."""
        self.run_inst("--target", self.repo / "alpha", "--skills", "beta")
        target = make_tmp(self) / "skills"
        code, _, err = self.run_inst("--target", target, "--skills", "alpha")
        self.assertEqual(code, 0, err)
        self.assertFalse((target / "alpha" / "beta").exists(),
                         "an installed alpha carries a copy of beta")


class TestGuardTargetsThatStayAllowed(InstallCase):
    """Guards: green before and after the fix."""

    def test_guard_the_repo_itself_is_still_refused_with_exit_2(self):
        code, _, err = self.run_inst("--target", self.repo, "--skills", "all")
        self.assertEqual(code, 2)
        one_line(self, err)
        self.assert_repo_untouched()

    def test_guard_a_new_top_level_folder_in_the_repo_still_installs(self):
        """'skills' is the folder the terminal prompt offers for another agent."""
        code, _, err = self.run_inst("--target", self.repo / "skills", "--skills", "all")
        self.assertEqual(code, 0, err)
        self.assertTrue((self.repo / "skills" / "alpha" / "scripts" / "tool.py").is_file())
        code, out, _ = self.run_inst("--list")
        self.assertEqual(out.split(), ["alpha", "beta"], "the copy became a skill of the repo")
        code, _, err = self.run_inst("--target", self.repo / "skills", "--skills", "all", "--force")
        self.assertEqual(code, 0, err)

    def test_guard_cursor_from_the_repo_root_still_installs(self):
        code, _, err = self.run_inst("--agent", "cursor", "--skills", "alpha", cwd=self.repo)
        self.assertEqual(code, 0, err)
        self.assertTrue((self.repo / ".cursor" / "skills" / "alpha" / "SKILL.md").is_file())

    def test_guard_a_docs_folder_in_the_repo_still_installs(self):
        """docs/ holds nothing the installer copies; whether to refuse it is the owner's call."""
        code, _, err = self.run_inst("--target", self.repo / "docs", "--skills", "beta")
        self.assertEqual(code, 0, err)

    def test_guard_a_folder_named_scripts_outside_the_repo_installs(self):
        target = self.cwd / "scripts"
        code, _, err = self.run_inst("--target", target, "--skills", "all")
        self.assertEqual(code, 0, err)
        self.assertTrue((target / "alpha" / "SKILL.md").is_file())
        self.assert_repo_untouched()

    def test_guard_a_sibling_whose_name_starts_like_the_repo_installs(self):
        sibling = Path(str(self.repo) + "-installed")
        self.addCleanup(shutil.rmtree, str(sibling), True)
        code, _, err = self.run_inst("--target", sibling, "--skills", "all")
        self.assertEqual(code, 0, err)
        self.assert_repo_untouched()


# ------------------------------------------------- 2. --dry-run and bad targets

class TestDryRunRefusesWhatARealRunRefuses(InstallCase):
    """Fix gG-I2. Red on the base install.py: --dry-run exited 0 in each case."""

    def both(self, *args):
        real = self.run_inst(*args)
        after_real = snapshot(self.cwd), snapshot(self.home)
        dry = self.run_inst(*args, "--dry-run")
        self.assertEqual((snapshot(self.cwd), snapshot(self.home)), after_real,
                         "--dry-run wrote something")
        return real, dry

    def assert_same_refusal(self, real, dry):
        self.assertEqual(real[0], 1, real)
        self.assertEqual(dry[0], 1, f"--dry-run exit {dry[0]}: {dry[1]}{dry[2]}")
        one_line(self, dry[2])
        self.assertEqual(dry[2], real[2])
        self.assertNotIn("Would install", dry[1])

    def test_target_that_is_a_file(self):
        target = self.cwd / "a-file"
        target.write_text("x\n")
        self.assert_same_refusal(*self.both("--target", target, "--skills", "all"))
        self.assertEqual(target.read_text(), "x\n")

    def test_target_below_a_file(self):
        (self.cwd / "a-file").write_text("x\n")
        self.assert_same_refusal(
            *self.both("--target", self.cwd / "a-file" / "skills", "--skills", "all"))

    def test_target_whose_parent_is_missing(self):
        target = self.cwd / "no-such-parent" / "skills"
        self.assert_same_refusal(*self.both("--target", target, "--skills", "all"))
        self.assertFalse((self.cwd / "no-such-parent").exists())

    def test_agent_folder_below_a_file(self):
        (self.home / ".claude").write_text("a file where the folder should be\n")
        self.assert_same_refusal(*self.both("--agent", "claude", "--skills", "all"))

    def test_guard_dry_run_into_a_good_new_target_exits_0_and_creates_nothing(self):
        target = self.cwd / "skills"
        code, out, err = self.run_inst("--target", target, "--skills", "all", "--dry-run")
        self.assertEqual(code, 0, err)
        self.assertIn("Would install alpha", out)
        self.assertEqual(snapshot(self.cwd), {})
        self.assert_repo_untouched()

    def test_guard_dry_run_for_an_agent_whose_folders_do_not_exist_yet_exits_0(self):
        code, out, err = self.run_inst("--agent", "muse", "--skills", "all", "--dry-run")
        self.assertEqual(code, 0, err)
        self.assertEqual(snapshot(self.home), {})

    def test_guard_dry_run_marks_a_skill_that_is_already_installed(self):
        target = self.cwd / "skills"
        self.run_inst("--target", target, "--skills", "alpha")
        before = snapshot(target)
        code, out, _ = self.run_inst("--target", target, "--skills", "all", "--dry-run")
        self.assertIn("already installed", out)
        self.assertEqual(snapshot(target), before)

    def test_dry_run_ends_like_the_real_run_for_a_skill_that_is_already_installed(self):
        # Off a terminal the real run leaves an installed skill as it is and
        # exits 1. The dry run said "Would install" and exited 0.
        target = self.cwd / "skills"
        self.run_inst("--target", target, "--skills", "alpha")
        before = snapshot(target)
        real, _, _ = self.run_inst("--target", target, "--skills", "alpha")
        self.assertEqual(real, 1)
        code, out, _ = self.run_inst("--target", target, "--skills", "alpha", "--dry-run")
        self.assertEqual(code, 1, out)
        self.assertIn("Would leave alpha as it is", out)
        self.assertNotIn("Would install alpha", out)
        self.assertEqual(snapshot(target), before)
        # with --force the real run replaces it, and the dry run says so and exits 0
        code, out, _ = self.run_inst("--target", target, "--skills", "alpha", "--dry-run", "--force")
        self.assertEqual(code, 0, out)
        self.assertIn("Would install alpha", out)
        self.assertIn("replaced", out)
        self.assertEqual(snapshot(target), before)

    def test_the_readme_says_what_a_dry_run_does_with_an_installed_skill(self):
        text = (REAL_REPO / "README.md").read_text(encoding="utf-8")
        self.assertIn("names a skill that is already installed and would be left as it is", text)


# ------------------------------------------------------ guards on the real repo

class TestGuardRealRepo(unittest.TestCase):
    """Guards on the repo as it is: all green before the fixes."""

    @classmethod
    def setUpClass(cls):
        cls.work = make_tmp(cls, cls.addClassCleanup)
        cls.home = cls.work / "home"
        cls.home.mkdir()
        cls.empty = cls.work / "empty cwd"
        cls.empty.mkdir()
        cls.first = cls.work / "first"
        cls.second = cls.work / "مهارات with space"
        cls.runs = [run_installer(REAL_REPO, ["--target", t, "--skills", "all"], cls.home, cls.empty)
                    for t in (cls.first, cls.second)]

    def test_guard_two_installs_hold_the_same_files(self):
        for code, _, err in self.runs:
            self.assertEqual(code, 0, err)
        self.assertEqual(snapshot(self.first), snapshot(self.second))
        self.assertEqual(snapshot(self.empty), {}, "the installer wrote into the folder it ran from")

    def test_guard_no_pycache_and_no_staging_folder_is_installed(self):
        names = set()
        for rel in snapshot(self.first):
            names.update(rel.split("/"))
        self.assertNotIn("__pycache__", names)
        self.assertEqual([n for n in names if n.startswith(".install-")], [])

    def test_guard_mcp_code_mode_holds_its_84_pinned_files_and_the_pins(self):
        files = [k for k, v in snapshot(self.first / "mcp-code-mode").items() if v is not None]
        self.assertEqual(len([f for f in files if f.endswith(".ts")]), 84)
        self.assertIn("servers/.pins.json", files)
        self.assertEqual(len(files), 90, sorted(f for f in files if not f.endswith(".ts")))

    @unittest.skipUnless(shutil.which("node"), "node is not installed")
    def test_guard_installed_codemode_verifies_its_pins_without_a_root(self):
        script = self.second / "mcp-code-mode" / "scripts" / "codemode.mjs"
        proc = subprocess.run(["node", str(script), "verify"], capture_output=True, text=True,
                              encoding="utf-8", errors="replace", timeout=HANG_LIMIT,
                              cwd=str(self.empty), env=child_env(self.home))
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("verified 84 pinned file(s)", proc.stdout)
        self.assertEqual(snapshot(self.empty), {})

    def test_guard_home_unset_still_installs_into_a_target(self):
        env = child_env(self.home)
        for key in ("HOME", "USERPROFILE", "HOMEDRIVE", "HOMEPATH"):
            env.pop(key, None)
        target = self.work / "no-home"
        code, _, err = run_installer(REAL_REPO, ["--target", target, "--skills", "ship-and-signal"],
                                     self.home, self.empty, env=env)
        self.assertEqual(code, 0, err)
        self.assertTrue((target / "ship-and-signal" / "SKILL.md").is_file())

    @unittest.skipUnless(BASH, "no POSIX bash (missing, or only the WSL launcher)")
    def test_guard_install_sh_runs_from_another_folder_and_keeps_the_exit_code(self):
        # BASH is a full path: for a bare "bash" Windows looks in System32 before PATH, and
        # the bash.exe there is the WSL launcher (the failure on the GitHub Windows runner).
        # Forward slashes: Git Bash drops the backslashes of a Windows path it is given.
        target = (self.work / "from sh").as_posix()
        for args, want in ((["--target", target, "--skills", "ship-and-signal"], 0),
                           (["--target", target, "--skills", "ship-and-signal"], 1),
                           (["--target", target, "--skills", "no-such-skill"], 2)):
            proc = subprocess.run([BASH, (REAL_REPO / "install.sh").as_posix()] + args,
                                  stdin=subprocess.DEVNULL, capture_output=True, text=True,
                                  encoding="utf-8", errors="replace", timeout=HANG_LIMIT,
                                  cwd=str(self.empty), env=child_env(self.home))
            self.assertEqual(proc.returncode, want, proc.stdout + proc.stderr)
        self.assertEqual(snapshot(self.empty), {})

    def test_guard_dry_run_of_every_skill_writes_nothing_anywhere(self):
        target = self.work / "dry"
        code, out, err = run_installer(REAL_REPO, ["--target", target, "--skills", "all", "--dry-run"],
                                       self.home, self.empty)
        self.assertEqual(code, 0, err)
        self.assertFalse(target.exists())
        self.assertEqual(snapshot(self.home), {})
        self.assertEqual(len([x for x in out.splitlines() if x.startswith("Would install ")]),
                         len([p for p in REAL_REPO.iterdir() if (p / "SKILL.md").is_file()]))


if __name__ == "__main__":
    unittest.main()
