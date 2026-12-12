"""Round-5 regression tests, groups 2 and 3: bytes that are not UTF-8 text,
and text read or written without a named encoding.

Group 2: doc-layout-check.py, judge-eval.py and rag-eval.py, given a file
of bytes that are not UTF-8, must print one clean line that names the
file and says it is not UTF-8 text, and exit with the script's own
input-error code: never "internal error", never a traceback, also on a
cp1252 console.

Group 3: examples/harness-anatomy/minimum_viable_harness.py must read and
write files, and decode a child's output, as UTF-8 whatever the locale.
Off Windows a non-UTF-8 default is simulated with the C locale and UTF-8
mode off, where Python's default text encoding is ASCII.

Run with
    python -m unittest scripts/tests/test_r5_unreadable_bytes.py -v
R5_SCRIPTS_DIR points the group 2 tests at another scripts directory.
"""
import ast
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPTS = os.environ.get("R5_SCRIPTS_DIR") or os.path.normpath(
    os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
REPO_ROOT = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
HARNESS = os.path.join(REPO_ROOT, "examples", "harness-anatomy", "minimum_viable_harness.py")

BAD_BYTES = b"\xff\xfe\x00\xd8\x81\x9d"
CP1252 = {"PYTHONIOENCODING": "cp1252", "PYTHONUTF8": "0"}
# script -> (file name it is given, expected input-error exit code).
# judge-eval.py documents exit 1 for unusable input; the other two use 2.
CASES = {
    "doc-layout-check.py": ("layout.json", 2),
    "judge-eval.py": ("calibration.jsonl", 1),
    "rag-eval.py": ("eval.jsonl", 2),
}


def run(argv, env=None):
    full_env = dict(os.environ, PYTHONDONTWRITEBYTECODE="1")
    full_env.update(env or {})
    proc = subprocess.run([sys.executable, *argv], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", env=full_env, timeout=120)
    return proc.returncode, proc.stdout, proc.stderr


def lines(text):
    return [ln for ln in text.splitlines() if ln.strip()]


class NotUtf8Input(unittest.TestCase):

    def test_bytes_that_are_not_utf8_give_one_clean_line(self):
        for script, (name, code) in CASES.items():
            for label, env in (("default console", None), ("cp1252 console", CP1252)):
                for content in (BAD_BYTES, "{}".encode("utf-16")):
                    with self.subTest(script=script, console=label, content=content[:4]), \
                            tempfile.TemporaryDirectory(prefix="r5_é_") as d:
                        path = os.path.join(d, name)
                        with open(path, "wb") as f:
                            f.write(content)
                        rc, out, err = run([os.path.join(SCRIPTS, script), path], env=env)
                        both = out + err
                        self.assertNotIn("internal error", both)
                        self.assertNotIn("Traceback", both)
                        self.assertEqual(rc, code, both)
                        self.assertEqual(len(lines(both)), 1, both)
                        self.assertIn(name, both)
                        self.assertIn("not UTF-8 text", both)


CHILD = r'''
import importlib.util, os, pathlib, sys
spec = importlib.util.spec_from_file_location("mvh", sys.argv[1])
mvh = importlib.util.module_from_spec(spec)
sys.modules["mvh"] = mvh  # dataclass looks its module up by name
spec.loader.exec_module(mvh)
d = sys.argv[2]
target = os.path.join(d, "notes.txt")
with open(os.path.join(d, "AGENTS.md"), "w", encoding="utf-8") as f:
    f.write("قواعد café\n")
with open(target, "w", encoding="utf-8") as f:
    f.write("مرحبا café\n")
steps = [
    ("write_file", lambda: mvh.tool_write_file(os.path.join(d, "out.txt"), "مرحبا\n")),
    ("read_file", lambda: mvh.tool_read_file(target)),
    ("search_replace", lambda: mvh.tool_search_replace(target, "café", "thé")),
    ("discover_context", lambda: mvh.discover_context(pathlib.Path(d))),
    ("bash", lambda: mvh.tool_bash([sys.executable, "-c",
        "import sys; sys.stdout.buffer.write(b'\\xc3\\xa9\\xd9\\x85')"])),
]
for name, step in steps:
    try:
        print(f"OK {name}: {step()!r}")
    except Exception as exc:
        print(f"FAIL {name}: {type(exc).__name__}: {exc}")
with open(target, encoding="utf-8") as f:
    print("FILE", repr(f.read()))
'''


class HarnessEncoding(unittest.TestCase):

    def test_harness_tools_handle_non_ascii_under_a_non_utf8_locale(self):
        env = {"LC_ALL": "C", "LANG": "C", "PYTHONCOERCECLOCALE": "0", "PYTHONUTF8": "0",
               "PYTHONIOENCODING": "utf-8"}
        with tempfile.TemporaryDirectory() as d:
            # The child script goes in a file: Python reads source as UTF-8
            # whatever the locale, but a -c argument is decoded by the locale.
            child = os.path.join(d, "child.py")
            with open(child, "w", encoding="utf-8") as f:
                f.write(CHILD)
            rc, out, err = run(["-X", "utf8=0", child, HARNESS, d], env=env)
        self.assertEqual(rc, 0, out + err)
        failures = [ln for ln in out.splitlines() if ln.startswith("FAIL")]
        self.assertEqual(failures, [], out)
        self.assertIn("thé", out)
        self.assertIn("قواعد", out)
        self.assertIn("éم", out)

    def test_every_text_call_names_an_encoding(self):
        with open(HARNESS, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        missing = []
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call):
                continue
            func = node.func
            name = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
            keywords = {k.arg for k in node.keywords}
            text_run = name == "run" and "text" in keywords
            if name in ("read_text", "write_text", "open") or text_run:
                if "encoding" not in keywords:
                    missing.append(f"line {node.lineno}: {name}()")
        self.assertEqual(missing, [])


if __name__ == "__main__":
    unittest.main()
