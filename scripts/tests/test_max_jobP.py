"""Regression tests from the real-job pipeline test (job P).

A real batch pipeline (a least-cost feed-blending LP with nine stages)
was built with the skills and its own artefacts were fed to the bundled
checkers. These tests pin the faults that run found:

- pipeline-check.py named a file `manifest.json` in its findings
  whatever the manifest was really called;
- pipeline-check.py gave the manifest of a FAILED run a PASS headline
  with no word that the run had failed;
- pipeline-check.py crashed (exit 3) on a whole number too large for a
  float in an identity field, the tolerance or a check's threshold;
- audit-vibecode.py VIB-10 missed a server bound to 0.0.0.0 through a
  (host, port) address pair, through `--bind`, and through `--host`
  written as its own item of an argument list.

Each test builds its inputs in a temp dir and runs the script as a
subprocess. Standard library only, no network. Run from the repo root:

    python3 -m unittest scripts.tests.test_max_jobP -v
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.normpath(os.path.join(HERE, "..", ".."))
PIPELINE_CHECK = os.path.join(REPO, "scripts", "pipeline-check.py")
AUDIT = os.path.join(REPO, "scripts", "audit-vibecode.py")
HUGE = 10 ** 400     # a whole number no float can hold


def manifest(**overrides):
    """The shape a real batch run wrote: 119 rows read, 2 deduped, 13
    quarantined, 104 written, with one check that passes inside a
    registered rate threshold."""
    data = {
        "pipeline": "feed-blend-lp",
        "run_id": "feed-blend-lp-base-cb5a8aabcea8f4d4",
        "code_version": "1.0.0",
        "schema_version": 1,
        "source_snapshot": "sha256:cb5a8aabcea8f4d4",
        "window_start": "2026-01-10",
        "window_end": "2026-12-01",
        "rows_read": 119,
        "rows_written": 104,
        "rows_deduped": 2,
        "rows_quarantined": 13,
        "row_count_tolerance": 0,
        "status": "success",
        "checks": [
            {"name": "row_count_reconciles", "status": "pass",
             "rows_checked": 119, "failures": 0, "threshold": 0},
            {"name": "quarantine_rate", "status": "pass",
             "rows_checked": 119, "failures": 12, "threshold": 0.15},
        ],
    }
    data.update(overrides)
    return data


def run_pipeline_check(data, name="run_manifest.json", args=None):
    with tempfile.TemporaryDirectory() as root:
        path = os.path.join(root, name)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f)
        proc = subprocess.run([sys.executable, PIPELINE_CHECK, path] + (args or []),
                              capture_output=True, text=True)
        return proc.returncode, proc.stdout, proc.stderr


def run_audit(files, args=None):
    with tempfile.TemporaryDirectory() as root:
        for rel, content in files.items():
            path = os.path.join(root, rel)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, "w", encoding="utf-8") as f:
                f.write(content)
        proc = subprocess.run([sys.executable, AUDIT, root] + (args or []),
                              capture_output=True, text=True)
        return proc.returncode, proc.stdout, proc.stderr


def vib10_lines(out):
    return [ln for ln in out.splitlines() if "VIB-10" in ln and ln.startswith("WARN")]


class TestPipelineCheckNamesTheRealFile(unittest.TestCase):
    """A finding must point at the file that was read."""

    def test_text_findings_name_the_manifest_that_was_read(self):
        code, out, err = run_pipeline_check(manifest(rows_written=90))
        self.assertEqual(code, 1, out + err)
        line = next(ln for ln in out.splitlines() if "PIP-03" in ln)
        self.assertIn("run_manifest.json", line)
        for ln in out.splitlines():
            if re.match(r"^(FAIL|WARN|PASS)\s", ln):
                self.assertNotRegex(ln, r"\s{2}manifest\.json\s", ln)

    def test_json_findings_all_name_the_manifest_that_was_read(self):
        code, out, err = run_pipeline_check(manifest(rows_written=90), args=["--json"])
        self.assertEqual(code, 1, out + err)
        files = {f["file"] for f in json.loads(out)["findings"]}
        self.assertEqual(files, {"run_manifest.json"})

    def test_a_file_called_manifest_json_is_still_named_so(self):
        code, out, err = run_pipeline_check(manifest(), name="manifest.json", args=["--json"])
        self.assertEqual(code, 0, out + err)
        self.assertEqual({f["file"] for f in json.loads(out)["findings"]}, {"manifest.json"})


class TestPipelineCheckSaysWhenTheRunFailed(unittest.TestCase):
    """A consistent manifest of a failed run is not a contradiction, so it
    still exits 0, but the headline must not read as a pass of the run."""

    def failed_manifest(self):
        data = manifest(status="failed", rows_written=104)
        data["checks"].append({"name": "solver_found_a_recipe", "status": "fail",
                               "rows_checked": 1, "failures": 1, "threshold": 0})
        return data

    def test_headline_states_status_failed(self):
        code, out, err = run_pipeline_check(self.failed_manifest())
        self.assertEqual(code, 0, out + err)
        line = next(ln for ln in out.splitlines() if "PIP-07" in ln)
        self.assertIn("status failed", line)
        self.assertIn("Run status: failed", out)

    def test_headline_states_status_success(self):
        code, out, err = run_pipeline_check(manifest())
        self.assertEqual(code, 0, out + err)
        line = next(ln for ln in out.splitlines() if "PIP-07" in ln)
        self.assertIn("status success", line)
        self.assertNotIn("Run status: failed", out)

    def test_json_summary_carries_the_status(self):
        code, out, err = run_pipeline_check(self.failed_manifest(), args=["--json"])
        self.assertEqual(code, 0, out + err)
        self.assertEqual(json.loads(out)["summary"]["status"], "failed")
        code, out, err = run_pipeline_check(manifest(), args=["--json"])
        self.assertEqual(json.loads(out)["summary"]["status"], "success")

    def test_reference_says_the_headline_carries_the_status(self):
        with open(os.path.join(REPO, "data-pipelines", "references", "pipeline-check.md"),
                  encoding="utf-8") as f:
            text = f.read()
        self.assertIn("PIP-07 states the run's `status`", text)

    def test_skill_says_exit_0_is_not_a_pass_of_a_failed_run(self):
        with open(os.path.join(REPO, "data-pipelines", "SKILL.md"), encoding="utf-8") as f:
            text = f.read()
        line = next(ln for ln in text.splitlines() if ln.startswith("- Exit code 0 means no failing check."))
        self.assertIn("status `failed`", line)


class TestPipelineCheckHugeIntegers(unittest.TestCase):
    """JSON allows a whole number of any size. One too large for a float
    must get a verdict, never a crash."""

    def check(self, data):
        code, out, err = run_pipeline_check(data)
        self.assertNotIn("internal error", err, err)
        self.assertNotIn("Traceback", err, err)
        self.assertIn(code, (0, 1), out + err)
        return code, out

    def test_huge_number_in_each_identity_field_is_a_number_not_a_crash(self):
        for field in ("pipeline", "run_id", "code_version", "source_snapshot"):
            with self.subTest(field=field):
                code, out = self.check(manifest(**{field: HUGE}))
                self.assertEqual(code, 0, out)

    def test_huge_tolerance_fails_as_out_of_range(self):
        code, out = self.check(manifest(row_count_tolerance=HUGE))
        self.assertEqual(code, 1, out)
        self.assertIn("'row_count_tolerance' is outside 0 to 1", out)

    def test_huge_count_threshold_allows_the_failures_it_covers(self):
        data = manifest()
        data["checks"][1]["threshold"] = HUGE
        code, out = self.check(data)
        self.assertEqual(code, 0, out)

    def test_huge_negative_threshold_allows_nothing(self):
        data = manifest()
        data["checks"][1]["threshold"] = -HUGE
        code, out = self.check(data)
        self.assertEqual(code, 1, out)
        self.assertIn("PIP-04", out)


class TestAuditVibecodePublicBinds(unittest.TestCase):
    """VIB-10: a server that listens on 0.0.0.0, however it is written."""

    def test_address_pair_passed_to_a_server_class_warns(self):
        code, out, _ = run_audit({"src/server.py": (
            "from http.server import BaseHTTPRequestHandler, HTTPServer\n"
            'HTTPServer(("0.0.0.0", 8000), BaseHTTPRequestHandler).serve_forever()\n')})
        self.assertEqual(len(vib10_lines(out)), 1, out)
        self.assertIn("src/server.py:2", vib10_lines(out)[0])

    def test_address_pair_with_a_named_port_warns(self):
        code, out, _ = run_audit({"src/sock.py": (
            "import socket\nPORT = 9000\ns = socket.socket()\n"
            'addr = ("0.0.0.0", PORT)\ns.bind(addr)\n')})
        self.assertEqual(len(vib10_lines(out)), 1, out)

    def test_bind_flag_in_an_argument_list_warns(self):
        code, out, _ = run_audit({"src/run.py": (
            "import subprocess\n"
            'subprocess.run(["python3", "-m", "http.server", "--bind", "0.0.0.0"])\n')})
        self.assertEqual(len(vib10_lines(out)), 1, out)

    def test_bind_flag_in_a_command_string_warns(self):
        code, out, _ = run_audit({"src/run.py": (
            "import os\n"
            'os.system("gunicorn app:app --bind 0.0.0.0:8000")\n')})  # fixture text only, never run
        self.assertEqual(len(vib10_lines(out)), 1, out)

    def test_host_flag_as_its_own_list_item_warns(self):
        code, out, _ = run_audit({"src/run.py": (
            "import subprocess\n"
            'subprocess.run(["uvicorn", "main:app", "--host", "0.0.0.0"])\n')})
        self.assertEqual(len(vib10_lines(out)), 1, out)

    def test_strict_fails_on_the_address_pair(self):
        code, out, _ = run_audit({"src/server.py": (
            "from http.server import BaseHTTPRequestHandler, HTTPServer\n"
            'HTTPServer(("0.0.0.0", 8000), BaseHTTPRequestHandler).serve_forever()\n')},
            args=["--strict"])
        self.assertEqual(code, 1, out)

    def test_loopback_address_pair_does_not_warn(self):
        code, out, _ = run_audit({"src/server.py": (
            "from http.server import BaseHTTPRequestHandler, HTTPServer\n"
            'HTTPServer(("127.0.0.1", 8000), BaseHTTPRequestHandler).serve_forever()\n')})
        self.assertEqual(vib10_lines(out), [], out)
        self.assertEqual(code, 0, out)

    def test_allowlist_of_address_pairs_does_not_warn(self):
        code, out, _ = run_audit({"src/server.py": 'allowed_peers = [("0.0.0.0", 80)]\n'})
        self.assertEqual(vib10_lines(out), [], out)

    def test_pair_whose_second_item_is_text_does_not_warn(self):
        code, out, _ = run_audit({"src/notes.py": (
            'NOTES = [("0.0.0.0", "answers on every interface")]\n')})
        self.assertEqual(vib10_lines(out), [], out)

    def test_two_argument_call_is_not_an_address_pair(self):
        # A call that takes 0.0.0.0 and a name is not a tuple: only a
        # parenthesis that opens a pair of its own is read.
        code, out, _ = run_audit({"src/hosts.py": (
            "LOCAL = 'localhost'\n"
            "def shown(url, table, fallback):\n"
            '    name = table.get("0.0.0.0", fallback)\n'
            '    return url.replace("0.0.0.0", LOCAL), name\n')})
        self.assertEqual(vib10_lines(out), [], out)

    def test_ignore_comment_still_silences_the_address_pair(self):
        code, out, _ = run_audit({"src/server.py": (
            "from http.server import BaseHTTPRequestHandler, HTTPServer\n"
            'HTTPServer(("0.0.0.0", 8000), BaseHTTPRequestHandler)  # audit-vibecode: ignore VIB-10\n')})
        self.assertEqual(vib10_lines(out), [], out)

    def test_test_files_are_still_skipped(self):
        code, out, _ = run_audit({
            "src/app.py": "print('hello')\n",
            "tests/test_server.py": 'HTTPServer(("0.0.0.0", 8000), None)\n'})
        self.assertEqual(vib10_lines(out), [], out)

    def test_docs_name_the_forms_the_check_reads(self):
        with open(os.path.join(REPO, "vibecode-security", "references", "audit-script.md"),
                  encoding="utf-8") as f:
            reference = f.read()
        line = next(ln for ln in reference.splitlines() if ln.startswith("- VIB-10"))
        for form in ("--bind", '("0.0.0.0", 8000)'):
            self.assertIn(form, line)
        with open(AUDIT, encoding="utf-8") as f:
            script = f.read()
        self.assertIn("(host, port) pair", script)


if __name__ == "__main__":
    unittest.main()
