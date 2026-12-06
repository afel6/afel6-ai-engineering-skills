"""Shared helpers for the script tests: run a script alone in a temp
folder, read its stderr lines, and run it with a waivers file."""

import json
import os
import shutil
import subprocess
import sys
import tempfile

RUN_TIMEOUT_SECONDS = 120


def run_alone(script, args, siblings=(), project_files=None):
    """Copy only the script (plus the named sibling files) into a fresh
    temp folder and run it from there; return the completed process."""
    with tempfile.TemporaryDirectory() as home, tempfile.TemporaryDirectory() as project:
        shutil.copy(script, home)
        for name in siblings:
            shutil.copy(os.path.join(os.path.dirname(script), name), home)
        for rel, content in (project_files or {}).items():
            path = os.path.join(project, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write(content)
        cmd = [sys.executable, os.path.join(home, os.path.basename(script))]
        cmd += [project if a == "{project}" else a for a in args]
        return subprocess.run(cmd, capture_output=True, text=True,
                              timeout=RUN_TIMEOUT_SECONDS)


def stderr_lines(proc):
    return [ln for ln in proc.stderr.splitlines() if ln.strip()]


def run_with_waivers_file(script, files, content):
    """Run `script` with --json over {relative path: content}, passing a
    waivers file holding `content` (bytes are written as they are, any
    other value as JSON). Return (completed process, parsed stdout or None)."""
    with tempfile.TemporaryDirectory() as root:
        for rel, text in files.items():
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w") as f:
                f.write(text)
        waiver_path = os.path.join(root, "waivers.json")
        with open(waiver_path, "wb") as f:
            f.write(content if isinstance(content, bytes)
                    else json.dumps(content).encode("utf-8"))
        proc = subprocess.run(
            [sys.executable, script, root, "--json", "--waivers", waiver_path],
            capture_output=True, text=True, timeout=RUN_TIMEOUT_SECONDS,
        )
        return proc, (json.loads(proc.stdout) if proc.stdout.strip() else None)


def run_with_waiver(script, files, check_id, waiver_file):
    """Run `script` with one waiver for `check_id` whose file is
    `waiver_file`; return (completed process, parsed --json output)."""
    waiver = {"id": check_id, "file": waiver_file, "reason": "test waiver",
              "owner": "test", "expires": "2999-01-31"}
    return run_with_waivers_file(script, files, {"waivers": [waiver]})
