"""A script that is run from an installed skill leaves no __pycache__ there.

The fault the 0.27.1 tree carried: a script that loads another Python file
kept beside it (js_statements.py, unicode_tokens.py, the pre_tool_guard_*
modules, the reference atomic_commit.py) let Python write the compiled copy
into a __pycache__ folder inside the installed skill. A scanner of installed
skills then reports a folder the skill did not ship, and SkillSpector marks
the skill as one not to install after its first use.

Three kinds of test:

- every installed Python script is started with --help and with --self-test,
  and after each run the install holds no __pycache__ folder;
- the scripts that load a file only when they do real work are given real
  work (a hook call for the guard, the four checks for the harness check);
- every script in the repo that loads another Python file switches bytecode
  writing off before the first such load, so a new script cannot bring the
  fault back without a test failing.

The child processes are started without PYTHONDONTWRITEBYTECODE and
PYTHONPYCACHEPREFIX, so a caller's own setting cannot hide the fault.
"""

import ast
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
SCRIPTS = os.path.join(REPO_ROOT, "scripts")
HIDING_VARIABLES = ("PYTHONDONTWRITEBYTECODE", "PYTHONPYCACHEPREFIX")
DYNAMIC_LOADERS = ("spec_from_file_location", "exec_module", "import_module", "run_path", "run_module")


def child_env():
    return {name: value for name, value in os.environ.items() if name not in HIDING_VARIABLES}


def cache_folders(root):
    found = []
    for base, dirs, _files in os.walk(root):
        if "__pycache__" in dirs:
            found.append(os.path.relpath(os.path.join(base, "__pycache__"), root).replace(os.sep, "/"))
    return sorted(found)


def remove_cache_folders(root):
    for rel in cache_folders(root):
        shutil.rmtree(os.path.join(root, rel))


def python_files(root):
    found = []
    for base, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if d not in ("__pycache__", ".git", "node_modules"))
        for name in sorted(files):
            if name.endswith(".py"):
                found.append(os.path.join(base, name))
    return found


def run_script(script, *args, stdin_text=None):
    return subprocess.run([sys.executable, script] + list(args), env=child_env(), capture_output=True,
                          input=None if stdin_text is None else stdin_text.encode("utf-8"),
                          stdin=subprocess.DEVNULL if stdin_text is None else None,
                          cwd=os.path.dirname(script), timeout=300)


class InstalledSkillsCase(unittest.TestCase):
    """One install of every skill, shared by the tests of a class."""

    @classmethod
    def setUpClass(cls):
        cls.work = tempfile.mkdtemp(prefix="r6-no-pycache-")
        cls.target = os.path.join(cls.work, "skills")
        os.mkdir(cls.target)
        proc = subprocess.run([sys.executable, os.path.join(REPO_ROOT, "install.py"), "--target", cls.target,
                               "--skills", "all"], env=dict(child_env(), PYTHONDONTWRITEBYTECODE="1"),
                              capture_output=True, timeout=300)
        if proc.returncode != 0:
            shutil.rmtree(cls.work, ignore_errors=True)
            raise AssertionError("install.py failed: %s" % (proc.stdout + proc.stderr).decode("utf-8", "replace"))
        cls.scripts = python_files(cls.target)

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.work, ignore_errors=True)

    def setUp(self):
        remove_cache_folders(self.target)

    def rel(self, path):
        return os.path.relpath(path, self.target).replace(os.sep, "/")

    def installed(self, skill, *parts):
        path = os.path.join(self.target, skill, *parts)
        self.assertTrue(os.path.isfile(path), "the install has no %s" % self.rel(path))
        return path


class EveryInstalledScriptTest(InstalledSkillsCase):

    def test_the_install_is_clean_and_has_scripts_to_run(self):
        self.assertEqual(cache_folders(self.target), [])
        self.assertGreaterEqual(len(self.scripts), 30, "too few installed scripts for this test to mean anything")

    def test_help_leaves_no_pycache(self):
        for script in self.scripts:
            with self.subTest(script=self.rel(script)):
                run_script(script, "--help")
                left = cache_folders(self.target)
                remove_cache_folders(self.target)
                self.assertEqual(left, [], "a --help run wrote a __pycache__ folder into the installed skill")

    def test_self_test_leaves_no_pycache(self):
        for script in self.scripts:
            with self.subTest(script=self.rel(script)):
                run_script(script, "--self-test")
                left = cache_folders(self.target)
                remove_cache_folders(self.target)
                self.assertEqual(left, [], "a --self-test run wrote a __pycache__ folder into the installed skill")


class RealWorkTest(InstalledSkillsCase):
    """Scripts that load a file only once they have something to judge."""

    def test_guard_hook_call_leaves_no_pycache(self):
        guard = self.installed("agent-harness-safety", "scripts", "pre-tool-guard.py")
        payload = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "session_id": "sess-1",
                   "tool_use_id": "toolu_1", "cwd": self.work,
                   "tool_input": {"command": "ls -la && echo done > out.txt"}}
        proc = run_script(guard, stdin_text=json.dumps(payload))
        text = (proc.stdout + proc.stderr).decode("utf-8", "replace")
        self.assertNotIn("Traceback", text)
        self.assertNotIn("internal error", text.lower())
        self.assertEqual(cache_folders(self.target), [])

    def test_harness_check_run_leaves_no_pycache(self):
        check = self.installed("deterministic-agent-harness", "scripts", "patch-harness-check.py")
        proc = run_script(check, "--json")
        self.assertEqual(proc.returncode, 0, (proc.stdout + proc.stderr).decode("utf-8", "replace"))
        self.assertEqual(cache_folders(self.target), [])

    def test_scanners_on_a_small_project_leave_no_pycache(self):
        project = os.path.join(self.work, "project")
        os.makedirs(project, exist_ok=True)
        with open(os.path.join(project, "app.py"), "w", encoding="utf-8", newline="\n") as handle:
            handle.write("import json\n\nprint(json.dumps({'ok': True}))\n")
        for skill, name in (("air-gapped-deployment", "airgap-check.py"), ("vibecode-security", "audit-vibecode.py")):
            with self.subTest(script=name):
                run_script(self.installed(skill, "scripts", name), project)
                self.assertEqual(cache_folders(self.target), [])
        self.assertEqual(cache_folders(project), [])


def loads_of_other_python_files(path, tree):
    """Line numbers where this file loads another Python file: an import of a
    module kept beside it, or a call that loads a module by path or by name."""
    folder = os.path.dirname(path)
    lines = []
    for node in ast.walk(tree):
        names = []
        if isinstance(node, ast.Import):
            names = [alias.name.split(".")[0] for alias in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module and not node.level:
            names = [node.module.split(".")[0]]
        if any(os.path.isfile(os.path.join(folder, name + ".py")) for name in names):
            lines.append(node.lineno)
        if isinstance(node, ast.Call):
            func = node.func
            called = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
            if called in DYNAMIC_LOADERS:
                lines.append(node.lineno)
    return sorted(lines)


def bytecode_switched_off_at(tree):
    """The line of a module-level `sys.dont_write_bytecode = True`, or None."""
    for node in tree.body:
        if not isinstance(node, ast.Assign) or len(node.targets) != 1:
            continue
        target = node.targets[0]
        if (isinstance(target, ast.Attribute) and target.attr == "dont_write_bytecode"
                and isinstance(target.value, ast.Name) and target.value.id == "sys"
                and isinstance(node.value, ast.Constant) and node.value.value is True):
            return node.lineno
    return None


class SwitchedOffBeforeTheFirstLoadTest(unittest.TestCase):
    """The rule in the source, for every script the repo ships to an install."""

    def shipped_scripts(self):
        found = [path for path in python_files(SCRIPTS) if os.sep + "tests" + os.sep not in path]
        found += python_files(os.path.join(REPO_ROOT, "examples"))
        return found

    def test_a_script_that_loads_another_file_switches_bytecode_off_first(self):
        loaders = 0
        for path in self.shipped_scripts():
            with open(path, encoding="utf-8") as handle:
                tree = ast.parse(handle.read())
            loads = loads_of_other_python_files(path, tree)
            if not loads:
                continue
            loaders += 1
            with self.subTest(script=os.path.relpath(path, REPO_ROOT).replace(os.sep, "/")):
                switched = bytecode_switched_off_at(tree)
                self.assertIsNotNone(switched, "loads another Python file (line %d) and never sets "
                                               "sys.dont_write_bytecode = True at module level" % loads[0])
                self.assertLess(switched, loads[0], "sys.dont_write_bytecode is set after the first load")
        self.assertGreaterEqual(loaders, 7, "the scan found fewer loading scripts than the repo is known to have")

    def test_the_scan_sees_a_load_and_a_missing_switch(self):
        with tempfile.TemporaryDirectory() as folder:
            for name in ("helper.py", "tool.py"):
                with open(os.path.join(folder, name), "w", encoding="utf-8") as handle:
                    handle.write("")
            path = os.path.join(folder, "tool.py")
            bad = ast.parse("import sys\nimport helper\nsys.dont_write_bytecode = True\n")
            good = ast.parse("import sys\nsys.dont_write_bytecode = True\nimport helper\n")
            by_path = ast.parse("import importlib.util\nspec = importlib.util.spec_from_file_location('m', 'm.py')\n")
            self.assertEqual(loads_of_other_python_files(path, bad), [2])
            self.assertEqual(bytecode_switched_off_at(bad), 3)
            self.assertEqual(bytecode_switched_off_at(good), 2)
            self.assertEqual(loads_of_other_python_files(path, by_path), [2])
            self.assertIsNone(bytecode_switched_off_at(by_path))


if __name__ == "__main__":
    unittest.main()
