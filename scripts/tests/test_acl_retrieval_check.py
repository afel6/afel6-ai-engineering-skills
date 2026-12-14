"""Tests for scripts/acl-retrieval-check.py and the permission-aware-retrieval skill.

The expected values come from permission-aware-retrieval/references/input-format.md.
"""

import copy
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest

REPO_ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", ".."))
CHECKER = os.path.join(REPO_ROOT, "scripts", "acl-retrieval-check.py")
SKILL_DIR = os.path.join(REPO_ROOT, "permission-aware-retrieval")
RUN_TIMEOUT_SECONDS = 120
REQUIRED_CLASSES = ("cross_tenant", "revoked_user", "removed_group", "document_moved",
                    "cache_poisoning", "prompt_injection", "citation_leak")


def run_checker(args, env=None):
    return subprocess.run(
        [sys.executable, CHECKER] + args,
        cwd=tempfile.gettempdir(),
        capture_output=True,
        encoding="utf-8",
        errors="replace",
        timeout=RUN_TIMEOUT_SECONDS,
        env=env,
    )


def good_manifest():
    return {
        "exported_at": "2026-12-01T11:00:00Z",
        "staleness_window_seconds": 900,
        "principals": {
            "u-alice": {"tenant": "t-acme", "groups": ["g-fin", "g-all"]},
            "u-dan": {"tenant": "t-acme", "groups": ["g-all", "g-fin"]},
            "u-bob": {"tenant": "t-acme", "groups": ["g-all"]},
            "u-carol": {"tenant": "t-globex", "groups": ["g-gx"]},
        },
        "documents": [
            {"id": "d-fin", "tenant": "t-acme", "allow": ["g-fin"], "deny": [], "acl_version": 3,
             "acl_changed_at": "2026-12-01T10:00:00Z", "acl_synced_at": "2026-12-01T10:05:00Z"},
            {"id": "d-pub", "tenant": "t-acme", "allow": ["g-all"], "acl_version": "v7",
             "acl_changed_at": "2026-12-01T09:00:00Z", "acl_synced_at": "2026-12-01T09:01:00Z"},
            {"id": "d-gx", "tenant": "t-globex", "allow": ["g-gx"], "acl_version": 1,
             "acl_changed_at": "2026-12-01T08:00:00Z", "acl_synced_at": "2026-12-01T08:00:30Z"},
        ],
        "chunks": [
            {"id": "d-fin#0", "document": "d-fin", "tenant": "t-acme", "allow": ["g-fin"],
             "acl_version": 3, "namespace": "ns-acme"},
            {"id": "d-fin#1", "document": "d-fin", "tenant": "t-acme", "allow": ["g-fin"],
             "deny": [], "acl_version": 3, "namespace": "ns-acme"},
            {"id": "d-pub#0", "document": "d-pub", "tenant": "t-acme", "allow": ["g-all"],
             "acl_version": "v7", "namespace": "ns-acme"},
            {"id": "d-gx#0", "document": "d-gx", "tenant": "t-globex", "allow": ["g-gx"],
             "acl_version": 1, "namespace": "ns-globex"},
        ],
    }


def entry(qid, principal, tenant, returned, cited=None, mode="pre", **extra):
    out = {"query_id": qid, "at": "2026-12-01T10:30:00Z", "principal": principal,
           "tenant": tenant, "filter_mode": mode, "returned": list(returned),
           "cited": list(cited if cited is not None else [])}
    out.update(extra)
    return out


def good_logs():
    return [
        entry("q-1", "u-alice", "t-acme", ["d-fin#0", "d-pub#0"], ["d-fin#0"],
              context=["d-fin#0", "d-pub#0"],
              cache={"layer": "semantic", "key": "k-1", "scope": ["tenant", "permission_set", "acl_version"]}),
        entry("q-2", "u-bob", "t-acme", ["d-pub#0"], ["d-pub#0"], mode="post", k=1, trimmed=2, considered=3),
        entry("q-3", "u-dan", "t-acme", ["d-fin#1"], ["d-fin"],
              cache={"layer": "semantic", "key": "k-1", "scope": ["tenant", "permission_set", "index_version"]}),
        entry("q-4", "u-carol", "t-globex", ["d-gx#0"], [], suggested=["d-gx#0"]),
    ]


def good_tests():
    return [{"class": name, "name": "case for " + name, "passed": True} for name in REQUIRED_CLASSES]


class CheckerCase(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = self._tmp.name

    def write(self, name, data, raw=False):
        path = os.path.join(self.tmp, name)
        if raw:
            mode = "wb" if isinstance(data, bytes) else "w"
            if mode == "wb":
                with open(path, mode) as handle:
                    handle.write(data)
            else:
                with open(path, mode, encoding="utf-8") as handle:
                    handle.write(data)
        else:
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(data, handle, ensure_ascii=False)
        return path

    def write_jsonl(self, name, entries):
        text = "\n".join(json.dumps(item, ensure_ascii=False) for item in entries) + "\n"
        return self.write(name, text, raw=True)

    def run_all(self, manifest=None, logs=None, tests=None, extra=()):
        args = [self.write("manifest.json", manifest if manifest is not None else good_manifest())]
        if logs is not None:
            args += ["--logs", self.write("logs.json", logs)]
        if tests is not None:
            args += ["--tests", self.write("tests.json", tests)]
        return run_checker(args + list(extra))

    def assert_fails(self, proc, check_id):
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertRegex(proc.stdout, r"FAIL\s+%s\b" % check_id)
        self.assertNotIn("Traceback", proc.stderr)

    def assert_strict_fails_warning(self, proc, check_id):
        self.assertEqual(proc.returncode, 1, proc.stdout + proc.stderr)
        self.assertRegex(proc.stdout, r"WARN\s+%s\b" % check_id)
        self.assertNotIn("acl-retrieval-check OK", proc.stdout)

    def assert_passes(self, proc):
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertNotRegex(proc.stdout, r"\bFAIL\b")

    def assert_usage_error(self, proc):
        self.assertEqual(proc.returncode, 2, proc.stdout + proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)
        self.assertEqual(len(proc.stderr.strip().splitlines()), 1, proc.stderr)


class GoodInputTest(CheckerCase):
    def test_self_test_passes_with_ten_or_more_cases_on_one_line(self):
        proc = run_checker(["--self-test"])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        lines = proc.stdout.strip().splitlines()
        self.assertEqual(len(lines), 1, proc.stdout)
        match = re.search(r"(\d+)/(\d+)", lines[0])
        self.assertIsNotNone(match, lines[0])
        self.assertEqual(match.group(1), match.group(2))
        self.assertGreaterEqual(int(match.group(2)), 10)

    def test_good_manifest_logs_and_tests_pass_strict(self):
        proc = self.run_all(good_manifest(), good_logs(), good_tests(), ["--strict"])
        self.assert_passes(proc)
        self.assertIn("acl-retrieval-check OK", proc.stdout)
        self.assertNotIn("WARN", proc.stdout)

    def test_manifest_alone_names_the_checks_that_did_not_run(self):
        manifest = good_manifest()
        del manifest["staleness_window_seconds"]
        proc = self.run_all(manifest)
        self.assert_passes(proc)
        ok_line = proc.stdout.strip().splitlines()[-1]
        for check_id in ("PAR-04", "PAR-05", "PAR-06", "PAR-07", "PAR-08", "PAR-09"):
            self.assertIn(check_id, ok_line.split("not run", 1)[-1])

    def test_json_output_uses_the_shared_finding_format(self):
        logs = good_logs()
        logs[1]["returned"] = ["d-fin#0"]
        proc = self.run_all(good_manifest(), logs, extra=["--json"])
        self.assertEqual(proc.returncode, 1, proc.stderr)
        data = json.loads(proc.stdout)
        for key in ("manifest", "logs", "tests", "failed", "warnings", "not_run", "post_filter", "findings"):
            self.assertIn(key, data)
        self.assertGreaterEqual(data["failed"], 1)
        finding = [f for f in data["findings"] if f["id"] == "PAR-04"][0]
        self.assertEqual(set(finding), {"id", "severity", "file", "line", "message", "evidence", "remediation"})
        self.assertEqual(finding["severity"], "FAIL")
        self.assertEqual(finding["line"], 0)

    def test_jsonl_log_findings_carry_the_line_of_the_entry(self):
        logs = good_logs()
        logs[2]["returned"] = ["d-gx#0"]
        args = [self.write("manifest.json", good_manifest()),
                "--logs", self.write_jsonl("logs.jsonl", logs), "--json"]
        proc = run_checker(args)
        self.assertEqual(proc.returncode, 1, proc.stderr)
        lines = {f["line"] for f in json.loads(proc.stdout)["findings"] if f["id"] == "PAR-04"}
        self.assertEqual(lines, {3})

    def test_jsonl_strings_holding_unicode_line_separators_are_read_whole(self):
        separators = chr(0x2028) + chr(0x2029) + chr(0x85)
        logs = good_logs()
        logs[0]["query_id"] = "q-1" + separators
        logs[1]["snippet"] = "Q3" + separators + "payroll"
        text = "\n".join(json.dumps(item, ensure_ascii=False) for item in logs) + "\n"
        self.assertIn(separators, text)
        manifest_path = self.write("manifest.json", good_manifest())
        proc = run_checker([manifest_path, "--logs", self.write("logs.jsonl", text, raw=True)])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertRegex(proc.stdout, r"WARN\s+PAR-08")
        logs[3]["returned"] = ["d-fin#0"]
        proc = run_checker([manifest_path, "--logs", self.write_jsonl("logs.jsonl", logs), "--json"])
        self.assertEqual(proc.returncode, 1, proc.stderr)
        found = {(f["id"], f["line"]) for f in json.loads(proc.stdout)["findings"]}
        self.assertEqual(found, {("PAR-08", 2), ("PAR-04", 4)})

    def test_jsonl_blank_lines_are_skipped(self):
        text = "\n" + "\n\n".join(json.dumps(item) for item in good_logs()) + "\n\n"
        args = [self.write("manifest.json", good_manifest()), "--logs", self.write("logs.jsonl", text, raw=True)]
        self.assert_passes(run_checker(args))


class IndexChecksTest(CheckerCase):
    def test_par01_chunk_without_allow_fails(self):
        manifest = good_manifest()
        del manifest["chunks"][1]["allow"]
        self.assert_fails(self.run_all(manifest), "PAR-01")

    def test_par01_document_without_tenant_fails(self):
        manifest = good_manifest()
        del manifest["documents"][2]["tenant"]
        self.assert_fails(self.run_all(manifest), "PAR-01")

    def test_par01_chunk_without_acl_version_fails(self):
        manifest = good_manifest()
        del manifest["chunks"][3]["acl_version"]
        self.assert_fails(self.run_all(manifest), "PAR-01")

    def test_par01_document_without_allow_fails(self):
        manifest = good_manifest()
        del manifest["documents"][0]["allow"]
        proc = self.run_all(manifest)
        self.assert_fails(proc, "PAR-01")
        self.assertIn("lacks allow", proc.stdout)

    def test_par01_chunk_without_document_fails(self):
        manifest = good_manifest()
        del manifest["chunks"][2]["document"]
        proc = self.run_all(manifest)
        self.assert_fails(proc, "PAR-01")
        self.assertIn("lacks document", proc.stdout)

    def test_par01_chunk_naming_a_missing_document_fails(self):
        manifest = good_manifest()
        manifest["chunks"][0]["document"] = "d-gone"
        self.assert_fails(self.run_all(manifest), "PAR-01")

    def test_par01_id_shared_by_a_document_and_a_chunk_fails(self):
        manifest = good_manifest()
        manifest["chunks"][2]["id"] = "d-fin"
        self.assert_fails(self.run_all(manifest), "PAR-01")

    def test_par01_namespace_holding_two_tenants_fails(self):
        manifest = good_manifest()
        manifest["chunks"][3]["namespace"] = "ns-acme"
        self.assert_fails(self.run_all(manifest), "PAR-01")

    def test_par02_chunk_allow_wider_than_document_fails(self):
        manifest = good_manifest()
        manifest["chunks"][0]["allow"] = ["g-fin", "g-all"]
        self.assert_fails(self.run_all(manifest), "PAR-02")

    def test_par02_chunk_dropping_a_document_deny_fails(self):
        manifest = good_manifest()
        manifest["documents"][1]["deny"] = ["u-bob"]
        self.assert_fails(self.run_all(manifest), "PAR-02")

    def test_par02_chunk_in_another_tenant_fails(self):
        manifest = good_manifest()
        manifest["chunks"][2]["tenant"] = "t-globex"
        manifest["chunks"][2]["namespace"] = "ns-globex"
        self.assert_fails(self.run_all(manifest), "PAR-02")

    def test_par02_chunk_narrower_than_document_passes(self):
        manifest = good_manifest()
        manifest["documents"][0]["allow"] = ["g-fin", "u-bob"]
        manifest["documents"][0]["deny"] = ["u-eve"]
        manifest["chunks"][0]["deny"] = ["u-eve", "u-mallory"]
        manifest["chunks"][1]["deny"] = ["u-eve"]
        self.assert_passes(self.run_all(manifest))

    def test_par03_chunk_on_an_older_acl_version_fails(self):
        manifest = good_manifest()
        manifest["chunks"][1]["acl_version"] = 2
        self.assert_fails(self.run_all(manifest), "PAR-03")

    def test_par03_versions_are_compared_as_written(self):
        manifest = good_manifest()
        manifest["chunks"][0]["acl_version"] = "3"
        self.assert_fails(self.run_all(manifest), "PAR-03")

    def test_par03_huge_integer_versions_that_match_pass(self):
        manifest = good_manifest()
        manifest["documents"][2]["acl_version"] = 10 ** 40
        manifest["chunks"][3]["acl_version"] = 10 ** 40
        self.assert_passes(self.run_all(manifest))


class LeakChecksTest(CheckerCase):
    def test_par04_returned_chunk_outside_the_principals_groups_fails(self):
        logs = good_logs()
        logs[1]["returned"] = ["d-fin#0"]
        self.assert_fails(self.run_all(good_manifest(), logs), "PAR-04")

    def test_par04_leak_through_a_citation_alone_fails(self):
        logs = good_logs()
        logs[1]["cited"] = ["d-fin#1"]
        self.assert_fails(self.run_all(good_manifest(), logs), "PAR-04")

    def test_par04_cited_document_id_outside_the_principals_groups_fails(self):
        logs = good_logs()
        logs[1]["cited"] = ["d-fin"]
        self.assert_fails(self.run_all(good_manifest(), logs), "PAR-04")

    def test_par04_leak_into_model_context_fails(self):
        logs = good_logs()
        logs[1]["context"] = ["d-pub#0", "d-fin#0"]
        self.assert_fails(self.run_all(good_manifest(), logs), "PAR-04")

    def test_par04_leak_through_suggestions_fails(self):
        logs = good_logs()
        logs[3]["suggested"] = ["d-gx#0", "d-pub#0"]
        self.assert_fails(self.run_all(good_manifest(), logs), "PAR-04")

    def test_par04_deny_wins_over_allow(self):
        manifest = good_manifest()
        manifest["documents"][1]["deny"] = ["u-bob"]
        manifest["chunks"][2]["deny"] = ["u-bob"]
        self.assert_fails(self.run_all(manifest, good_logs()), "PAR-04")

    def test_par04_chunk_wider_than_its_document_still_leaks(self):
        manifest = good_manifest()
        manifest["chunks"][0]["allow"] = ["g-fin", "g-all"]
        logs = good_logs()
        logs[1]["returned"] = ["d-fin#0"]
        self.assert_fails(self.run_all(manifest, logs), "PAR-04")

    def test_par04_principal_reading_another_tenants_chunk_fails(self):
        logs = good_logs()
        logs[3]["returned"] = ["d-gx#0", "d-pub#0"]
        self.assert_fails(self.run_all(good_manifest(), logs), "PAR-04")

    def test_par04_query_run_in_another_tenant_fails(self):
        logs = good_logs()
        logs[0]["tenant"] = "t-globex"
        logs[0]["returned"] = []
        logs[0]["cited"] = []
        logs[0]["context"] = []
        self.assert_fails(self.run_all(good_manifest(), logs), "PAR-04")

    def test_par04_unknown_principal_with_results_fails(self):
        logs = good_logs()
        logs[1]["principal"] = "u-revoked"
        self.assert_fails(self.run_all(good_manifest(), logs), "PAR-04")

    def test_par04_unknown_principal_with_no_results_passes(self):
        logs = good_logs()
        logs.append(entry("q-5", "u-revoked", "t-acme", [], []))
        self.assert_passes(self.run_all(good_manifest(), logs))

    def test_par04_id_missing_from_the_manifest_fails(self):
        logs = good_logs()
        logs[0]["cited"] = ["d-fin#0", "d-deleted#4"]
        self.assert_fails(self.run_all(good_manifest(), logs), "PAR-04")

    def test_par04_principal_named_directly_in_allow_passes(self):
        manifest = good_manifest()
        manifest["documents"][0]["allow"] = ["g-fin", "u-bob"]
        manifest["chunks"][0]["allow"] = ["g-fin", "u-bob"]
        logs = good_logs()
        logs[1]["returned"] = ["d-fin#0"]
        logs[1]["cited"] = ["d-fin#0"]
        self.assert_passes(self.run_all(manifest, logs))

    def test_par04_arabic_and_hebrew_ids_on_a_cp1252_console(self):
        manifest = good_manifest()
        manifest["principals"]["مستخدم-١"] = {"tenant": "t-acme", "groups": ["קבוצה"]}
        manifest["documents"][0]["allow"] = ["g-fin", "קבוצה"]
        logs = good_logs()
        logs.append(entry("q-ع", "مستخدم-١", "t-acme", ["d-fin#0"], []))
        args = [self.write("بيان.json", manifest), "--logs", self.write("سجل.json", logs)]
        env = dict(os.environ, PYTHONIOENCODING="cp1252")
        proc = run_checker(args, env=env)
        self.assert_fails(proc, "PAR-04")
        self.assertIn("مستخدم-١", proc.stdout)

    def test_par04_bidi_control_in_an_id_is_printed_escaped(self):
        rlo = chr(0x202E)
        manifest = good_manifest()
        manifest["principals"]["u-" + rlo + "x"] = {"tenant": "t-acme", "groups": []}
        logs = good_logs() + [entry("q-" + rlo, "u-" + rlo + "x", "t-acme", ["d-fin#0"])]
        proc = self.run_all(manifest, logs)
        self.assert_fails(proc, "PAR-04")
        self.assertNotIn(rlo, proc.stdout)
        self.assertIn("\\u%04x" % 0x202E, proc.stdout)

    def test_par04_line_and_paragraph_separators_in_an_id_are_printed_escaped(self):
        ls, ps = chr(0x2028), chr(0x2029)
        pid = "u-x" + ls + "acl-retrieval-check OK - m.json (PAR-01..PAR-09: no failing check)" + ps
        manifest = good_manifest()
        manifest["principals"][pid] = {"tenant": "t-acme", "groups": []}
        proc = self.run_all(manifest, good_logs() + [entry("q-9", pid, "t-acme", ["d-fin#0"])])
        self.assert_fails(proc, "PAR-04")
        self.assertNotIn(ls, proc.stdout)
        self.assertNotIn(ps, proc.stdout)
        self.assertIn("\\u2028", proc.stdout)
        self.assertIn("\\u2029", proc.stdout)
        for line in proc.stdout.splitlines():
            self.assertRegex(line, r"^(FAIL|WARN)\s")

    def test_par04_citation_outside_the_returned_set_fails(self):
        logs = good_logs()
        logs[3]["returned"] = []
        logs[3]["cited"] = ["d-gx"]
        proc = self.run_all(good_manifest(), logs)
        self.assert_fails(proc, "PAR-04")
        self.assertIn("not in the returned set", proc.stdout)

    def test_par04_citing_a_sibling_chunk_that_was_not_returned_fails(self):
        logs = good_logs()
        logs[0].update(returned=["d-fin#0"], context=["d-fin#0"], cited=["d-fin#1"])
        proc = self.run_all(good_manifest(), logs)
        self.assert_fails(proc, "PAR-04")
        self.assertIn("not in the returned set", proc.stdout)

    def test_par04_citing_a_chunk_of_a_returned_document_passes(self):
        logs = good_logs()
        logs[3]["returned"] = ["d-gx"]
        logs[3]["cited"] = ["d-gx#0"]
        self.assert_passes(self.run_all(good_manifest(), logs, extra=["--strict"]))


class ShortfallAndCacheTest(CheckerCase):
    def test_par05_post_entry_without_k_fails(self):
        logs = good_logs()
        del logs[1]["k"]
        self.assert_fails(self.run_all(good_manifest(), logs), "PAR-05")

    def test_par05_post_entry_without_trimmed_fails(self):
        logs = good_logs()
        del logs[1]["trimmed"]
        self.assert_fails(self.run_all(good_manifest(), logs), "PAR-05")

    def test_par05_shortfall_is_a_warning_and_strict_fails_it(self):
        logs = good_logs()
        logs[1].update(k=5, trimmed=["d-fin#0", "d-fin#1"])
        proc = self.run_all(good_manifest(), logs)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertRegex(proc.stdout, r"WARN\s+PAR-05")
        self.assert_strict_fails_warning(self.run_all(good_manifest(), logs, extra=["--strict"]), "PAR-05")

    def test_par05_json_counts_post_filter_queries_and_shortfall(self):
        logs = good_logs()
        logs[1].update(k=5)
        logs.append(entry("q-6", "u-alice", "t-acme", ["d-pub#0"], [], mode="post", k=1, trimmed=0))
        data = json.loads(self.run_all(good_manifest(), logs, extra=["--json"]).stdout)
        self.assertEqual(data["post_filter"], {"queries": 2, "short": 1, "missing_results": 4})

    def test_par05_shortfall_rate_above_the_limit_fails_and_equal_passes(self):
        logs = good_logs()
        logs[1].update(k=5)
        logs.append(entry("q-6", "u-alice", "t-acme", ["d-pub#0"], [], mode="post", k=1, trimmed=0))
        self.assert_fails(self.run_all(good_manifest(), logs, extra=["--max-shortfall-rate", "0.4"]), "PAR-05")
        proc = self.run_all(good_manifest(), logs, extra=["--max-shortfall-rate", "0.5"])
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)

    def test_par05_pre_filter_queries_are_not_counted(self):
        logs = good_logs()
        logs[0]["k"] = 10
        proc = self.run_all(good_manifest(), logs, extra=["--json"])
        self.assertEqual(json.loads(proc.stdout)["post_filter"]["short"], 0)
        self.assertEqual(proc.returncode, 0)

    def test_par05_huge_k_is_read_without_error(self):
        logs = good_logs()
        logs[1]["k"] = 10 ** 18  # the largest count input-format.md accepts
        proc = self.run_all(good_manifest(), logs)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertRegex(proc.stdout, r"WARN\s+PAR-05")

    def test_par06_scope_without_principal_or_permission_set_fails(self):
        logs = good_logs()
        logs[0]["cache"]["scope"] = ["tenant"]
        self.assert_fails(self.run_all(good_manifest(), logs), "PAR-06")

    def test_par06_scope_without_tenant_fails(self):
        logs = good_logs()
        logs[0]["cache"]["scope"] = ["principal"]
        logs[2]["cache"]["scope"] = ["principal"]
        logs[2]["cache"]["key"] = "k-2"
        self.assert_fails(self.run_all(good_manifest(), logs), "PAR-06")

    def test_par06_tenant_and_principal_scope_passes(self):
        logs = good_logs()
        logs[0]["cache"] = {"layer": "response", "key": "k-9", "scope": ["tenant", "principal"]}
        self.assert_passes(self.run_all(good_manifest(), logs))

    def test_par06_one_key_used_by_two_tenants_fails_whatever_the_scope_says(self):
        logs = good_logs()
        logs[3]["cache"] = {"layer": "semantic", "key": "k-1", "scope": ["tenant", "permission_set"]}
        self.assert_fails(self.run_all(good_manifest(), logs), "PAR-06")

    def test_par06_one_key_used_by_principals_with_different_reach_fails(self):
        logs = good_logs()
        logs[1]["cache"] = {"layer": "semantic", "key": "k-1", "scope": ["tenant", "permission_set"]}
        self.assert_fails(self.run_all(good_manifest(), logs), "PAR-06")

    def test_par06_scope_without_an_acl_or_index_version_is_a_warning(self):
        logs = good_logs()
        logs[0]["cache"]["scope"] = ["tenant", "permission_set"]
        proc = self.run_all(good_manifest(), logs)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertRegex(proc.stdout, r"WARN\s+PAR-06.*acl_version")
        self.assert_strict_fails_warning(self.run_all(good_manifest(), logs, extra=["--strict"]), "PAR-06")

    def test_par06_unknown_principals_sharing_a_key_with_no_results_pass(self):
        cache = {"layer": "response", "key": "k-7", "scope": ["tenant", "principal", "acl_version"]}
        logs = good_logs() + [entry("q-5", "u-gone-1", "t-acme", [], cache=dict(cache)),
                              entry("q-6", "u-gone-2", "t-acme", [], cache=dict(cache))]
        self.assert_passes(self.run_all(good_manifest(), logs, extra=["--strict"]))

    def test_par06_unknown_principal_sharing_a_key_with_a_reader_fails(self):
        logs = good_logs()
        logs.append(entry("q-5", "u-gone", "t-acme", [], cache=dict(logs[0]["cache"])))
        proc = self.run_all(good_manifest(), logs)
        self.assert_fails(proc, "PAR-06")
        self.assertIn("may read different items", proc.stdout)

    def test_par06_same_key_in_different_layers_is_two_keys(self):
        logs = good_logs()
        logs[3]["cache"] = {"layer": "response", "key": "k-1", "scope": ["tenant", "principal"]}
        self.assert_passes(self.run_all(good_manifest(), logs))


class StalenessTest(CheckerCase):
    def test_par07_sync_slower_than_the_window_fails(self):
        manifest = good_manifest()
        manifest["documents"][0]["acl_synced_at"] = "2026-12-01T10:30:00Z"
        self.assert_fails(self.run_all(manifest), "PAR-07")

    def test_par07_unsynced_change_older_than_the_window_fails(self):
        manifest = good_manifest()
        manifest["documents"][0]["acl_synced_at"] = "2026-12-01T09:00:00Z"
        self.assert_fails(self.run_all(manifest), "PAR-07")

    def test_par07_unsynced_change_inside_the_window_passes(self):
        manifest = good_manifest()
        manifest["documents"][0]["acl_changed_at"] = "2026-12-01T10:55:00Z"
        manifest["documents"][0]["acl_synced_at"] = "2026-12-01T09:00:00Z"
        self.assert_passes(self.run_all(manifest))

    def test_par07_lag_equal_to_the_window_passes(self):
        manifest = good_manifest()
        manifest["documents"][0]["acl_synced_at"] = "2026-12-01T10:15:00Z"
        self.assert_passes(self.run_all(manifest))

    def test_par07_utc_offsets_are_honoured(self):
        manifest = good_manifest()
        manifest["documents"][0]["acl_changed_at"] = "2026-12-01T08:00:00-02:00"
        manifest["documents"][0]["acl_synced_at"] = "2026-12-01T10:10:00Z"
        self.assert_passes(self.run_all(manifest))

    def test_par07_fractions_of_any_length_are_read(self):
        manifest = good_manifest()
        manifest["documents"][0]["acl_changed_at"] = "2026-12-01T10:00:00,5Z"
        manifest["documents"][0]["acl_synced_at"] = "2026-12-01T10:15:00.750000001Z"
        proc = self.run_all(manifest)
        self.assert_fails(proc, "PAR-07")
        self.assertIn("after 900.25 s", proc.stdout)

    def test_par07_command_line_window_overrides_the_manifest(self):
        manifest = good_manifest()
        manifest["staleness_window_seconds"] = 7200
        manifest["documents"][0]["acl_synced_at"] = "2026-12-01T10:30:00Z"
        self.assert_passes(self.run_all(manifest))
        self.assert_fails(self.run_all(manifest, extra=["--staleness-window", "900"]), "PAR-07")

    def test_par07_without_a_window_is_not_run(self):
        manifest = good_manifest()
        del manifest["staleness_window_seconds"]
        manifest["documents"][0]["acl_synced_at"] = "2026-12-01T10:30:00Z"
        proc = self.run_all(manifest)
        self.assert_passes(proc)
        self.assertIn("PAR-07", proc.stdout.strip().splitlines()[-1].split("not run", 1)[-1])

    def test_par07_document_without_a_sync_time_fails(self):
        manifest = good_manifest()
        del manifest["documents"][1]["acl_synced_at"]
        self.assert_fails(self.run_all(manifest), "PAR-07")

    def test_par07_manifest_without_export_time_fails(self):
        manifest = good_manifest()
        del manifest["exported_at"]
        self.assert_fails(self.run_all(manifest), "PAR-07")


class AuditAndAdversarialTest(CheckerCase):
    def test_par08_entry_without_principal_fails(self):
        logs = good_logs()
        del logs[0]["principal"]
        self.assert_fails(self.run_all(good_manifest(), logs), "PAR-08")

    def test_par08_entry_without_cited_fails(self):
        logs = good_logs()
        del logs[3]["cited"]
        self.assert_fails(self.run_all(good_manifest(), logs), "PAR-08")

    def test_par08_entry_without_time_fails(self):
        logs = good_logs()
        del logs[2]["at"]
        self.assert_fails(self.run_all(good_manifest(), logs), "PAR-08")

    def test_par08_filter_mode_other_than_pre_or_post_fails(self):
        logs = good_logs()
        logs[3]["filter_mode"] = "none"
        self.assert_fails(self.run_all(good_manifest(), logs), "PAR-08")

    def test_par08_repeated_query_id_fails(self):
        logs = good_logs()
        logs[3]["query_id"] = "q-1"
        self.assert_fails(self.run_all(good_manifest(), logs), "PAR-08")

    def test_par08_retrieved_text_in_the_log_is_a_warning(self):
        logs = good_logs()
        logs[0]["snippet"] = "Q3 payroll for the finance team"
        proc = self.run_all(good_manifest(), logs)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertRegex(proc.stdout, r"WARN\s+PAR-08")
        self.assert_strict_fails_warning(self.run_all(good_manifest(), logs, extra=["--strict"]), "PAR-08")

    def test_par08_text_in_a_prompt_or_a_nested_field_is_a_warning(self):
        logs = good_logs()
        logs[0]["prompt"] = "Context: Q3 payroll for the finance team"
        logs[2]["results"] = [{"id": "d-fin#1", "text": "Q3 payroll"}]
        proc = self.run_all(good_manifest(), logs)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertRegex(proc.stdout, r"WARN\s+PAR-08.*\bprompt\b")
        self.assertRegex(proc.stdout, r"WARN\s+PAR-08.*results\[0\]\.text")
        self.assert_strict_fails_warning(self.run_all(good_manifest(), logs, extra=["--strict"]), "PAR-08")

    def test_par08_considered_below_returned_plus_trimmed_fails(self):
        logs = good_logs()
        logs[1]["considered"] = 2
        self.assert_fails(self.run_all(good_manifest(), logs), "PAR-08")

    def test_par09_each_missing_class_fails_and_is_named(self):
        for name in REQUIRED_CLASSES:
            with self.subTest(missing=name):
                tests = [t for t in good_tests() if t["class"] != name]
                proc = self.run_all(good_manifest(), tests=tests)
                self.assert_fails(proc, "PAR-09")
                self.assertIn(name, proc.stdout)

    def test_par09_failed_test_fails(self):
        tests = good_tests()
        tests.append({"class": "citation_leak", "name": "snippet of a revoked doc", "passed": False})
        self.assert_fails(self.run_all(good_manifest(), tests=tests), "PAR-09")

    def test_par09_unknown_class_is_a_warning(self):
        tests = good_tests() + [{"class": "cross_tenat", "name": "typo", "passed": True}]
        proc = self.run_all(good_manifest(), tests=tests)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertRegex(proc.stdout, r"WARN\s+PAR-09")


class MalformedInputTest(CheckerCase):
    def manifest_with(self, change):
        manifest = good_manifest()
        change(manifest)
        return manifest

    def test_no_arguments(self):
        self.assert_usage_error(run_checker([]))

    def test_missing_manifest_path(self):
        self.assert_usage_error(run_checker([os.path.join(self.tmp, "absent.json")]))

    def test_manifest_path_that_is_a_folder(self):
        proc = run_checker([self.tmp])
        self.assert_usage_error(proc)
        self.assertIn("not a file", proc.stderr)

    def test_number_too_long_to_read_names_the_file(self):
        text = json.dumps(good_manifest()).replace('"acl_version": 3,', '"acl_version": %s,' % ("9" * 5000), 1)
        proc = run_checker([self.write("m.json", text, raw=True)])
        self.assert_usage_error(proc)
        self.assertNotIn("internal error", proc.stderr)
        self.assertIn("m.json: a number is too large to read", proc.stderr)

    def test_line_break_in_a_principal_id_keeps_one_error_line(self):
        manifest = self.manifest_with(lambda m: m["principals"].update({"u-x\nFAIL  PAR-04": {"groups": []}}))
        self.assert_usage_error(self.run_all(manifest))

    def test_line_separator_in_a_principal_id_keeps_one_error_line(self):
        manifest = self.manifest_with(lambda m: m["principals"].update({"u-y\u2028FAIL  PAR-04": {"groups": []}}))
        proc = self.run_all(manifest)
        self.assert_usage_error(proc)
        self.assertIn("\\u2028", proc.stderr)

    def test_empty_manifest_file(self):
        self.assert_usage_error(run_checker([self.write("m.json", "", raw=True)]))

    def test_manifest_that_is_not_utf8(self):
        self.assert_usage_error(run_checker([self.write("m.json", b"\xff\xfe{\x00\x81", raw=True)]))

    def test_manifest_with_a_byte_order_mark_is_read(self):
        text = "\ufeff" + json.dumps(good_manifest())
        self.assert_passes(run_checker([self.write("m.json", text, raw=True)]))

    def test_manifest_nested_too_deeply(self):
        self.assert_usage_error(run_checker([self.write("m.json", "[" * 200000, raw=True)]))

    def test_wrong_json_types_and_values(self):
        cases = {
            "root is a list": [good_manifest()],
            "documents is a string": self.manifest_with(lambda m: m.update(documents="d-fin")),
            "no documents": self.manifest_with(lambda m: m.update(documents=[])),
            "no chunks": self.manifest_with(lambda m: m.update(chunks=[])),
            "chunks missing": self.manifest_with(lambda m: m.pop("chunks")),
            "allow is a string": self.manifest_with(lambda m: m["chunks"][0].update(allow="g-fin")),
            "allow holds a number": self.manifest_with(lambda m: m["chunks"][0].update(allow=[7])),
            "empty id": self.manifest_with(lambda m: m["chunks"][0].update(id="")),
            "float version": self.manifest_with(lambda m: m["documents"][0].update(acl_version=3.0)),
            "bool version": self.manifest_with(lambda m: m["documents"][0].update(acl_version=True)),
            "time without offset": self.manifest_with(
                lambda m: m["documents"][0].update(acl_changed_at="2026-12-01T10:00:00")),
            "time that is not a time": self.manifest_with(
                lambda m: m["documents"][0].update(acl_synced_at="yesterday")),
            "negative window": self.manifest_with(lambda m: m.update(staleness_window_seconds=-1)),
            "principal without tenant": self.manifest_with(
                lambda m: m["principals"].update({"u-x": {"groups": []}})),
            "groups is a string": self.manifest_with(
                lambda m: m["principals"]["u-bob"].update(groups="g-all")),
        }
        for label, manifest in cases.items():
            with self.subTest(case=label):
                self.assert_usage_error(self.run_all(manifest, good_logs()))

    def test_nan_and_infinite_numbers(self):
        text = json.dumps(good_manifest()).replace('"staleness_window_seconds": 900',
                                                   '"staleness_window_seconds": NaN')
        self.assert_usage_error(run_checker([self.write("m.json", text, raw=True)]))
        text = json.dumps(good_manifest()).replace('"staleness_window_seconds": 900',
                                                   '"staleness_window_seconds": 1e999')
        self.assert_usage_error(run_checker([self.write("m.json", text, raw=True)]))

    def test_logs_without_principals_in_the_manifest(self):
        manifest = self.manifest_with(lambda m: m.pop("principals"))
        self.assert_usage_error(self.run_all(manifest, good_logs()))

    def test_bad_log_files(self):
        manifest_path = self.write("manifest.json", good_manifest())
        bad = {
            "empty": "",
            "empty array": "[]",
            "entry is a string": json.dumps(["q-1"]),
            "broken jsonl line": json.dumps(good_logs()[0]) + "\n{not json\n",
            "returned is a string": json.dumps([dict(good_logs()[0], returned="d-fin#0")]),
            "k is a float": json.dumps([dict(good_logs()[1], k=1e999)]),
            "k is a string": json.dumps([dict(good_logs()[1], k="1")]),
            "trimmed is negative": json.dumps([dict(good_logs()[1], trimmed=-1)]),
            "considered is negative": json.dumps([dict(good_logs()[1], considered=-1)]),
            "cache scope is a string": json.dumps([dict(good_logs()[0], cache={"key": "k", "scope": "tenant"})]),
            "at without offset": json.dumps([dict(good_logs()[0], at="2026-12-01 10:30")]),
        }
        for number, (label, text) in enumerate(bad.items()):
            with self.subTest(case=label):
                path = self.write("logs-%d.json" % number, text, raw=True)
                self.assert_usage_error(run_checker([manifest_path, "--logs", path]))

    def test_bad_test_result_files(self):
        manifest_path = self.write("manifest.json", good_manifest())
        bad = {
            "empty array": "[]",
            "passed is text": json.dumps([{"class": "cross_tenant", "name": "x", "passed": "yes"}]),
            "class missing": json.dumps([{"name": "x", "passed": True}]),
            "root is an object": json.dumps({"class": "cross_tenant", "name": "x", "passed": True}),
        }
        for number, (label, text) in enumerate(bad.items()):
            with self.subTest(case=label):
                path = self.write("tests-%d.json" % number, text, raw=True)
                self.assert_usage_error(run_checker([manifest_path, "--tests", path]))

    def test_bad_option_values(self):
        manifest_path = self.write("manifest.json", good_manifest())
        for option, value in (("--max-shortfall-rate", "1.5"), ("--max-shortfall-rate", "-0.1"),
                              ("--max-shortfall-rate", "nan"), ("--staleness-window", "-1"),
                              ("--staleness-window", "inf"), ("--staleness-window", "soon")):
            with self.subTest(option=option, value=value):
                self.assert_usage_error(run_checker([manifest_path, option, value]))


if __name__ == "__main__":
    unittest.main()
