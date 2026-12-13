"""P97 grader g2: pipeline-check.py and deploy-check.py must not accept a
name that shows nothing, an unexpanded template as a name, or two names
that differ only by an invisible character or surrounding spaces.

Before this fix a zero-width space counted as a name (a freeze exception
"approved" by nobody passed DEP-06), '{{ ds }}' and '${RELEASE_VERSION}'
counted as a run id and a version, and a zero-width space or a trailing
space let a duplicate check name, flag key or self-supersession through.
"""
import copy
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
ZW = "​"
MANIFEST = {
    "pipeline": "turbine-telemetry-ingest", "run_id": "2026-12-10T02:00:00Z", "code_version": "a1b2c3d",
    "schema_version": 7, "source_snapshot": "scada-2026-12-10", "window_start": "2026-12-09",
    "window_end": "2026-12-10", "rows_read": 10000, "rows_written": 9949, "rows_deduped": 40,
    "rows_quarantined": 11, "row_count_tolerance": 0.005, "status": "success",
    "checks": [{"name": "not_null_turbine_id", "status": "pass", "rows_checked": 9949, "failures": 0},
               {"name": "unique_reading_key", "status": "pass", "rows_checked": 10000, "failures": 0}]}
RECORD = {"version": "2026.12.10-ferry-api.3",
          "rollback_plan": {"mechanism": "helm rollback ferry-api", "target_revision": "2026.12.03-ferry-api.7"},
          "canary": {"steps": [2, 10, 50, 100], "promote_error_rate": 0.001, "rollback_error_rate": 0.004,
                     "min_requests_per_step": 50000, "thresholds_registered_at": "2026-12-10T08:00:00Z",
                     "deploy_started_at": "2026-12-10T09:30:00Z"},
          "migration": {"has_migration": False},
          "flags": [{"key": "seat-map-v2", "type": "temporary", "owner": "Leila Haddad", "expires": "2027-03-01"}],
          "freeze": {"in_freeze": False, "exception": None}}


def run(script, obj):
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "in.json"
        p.write_text(json.dumps(obj), encoding="utf-8")
        r = subprocess.run([sys.executable, str(HERE / script), str(p), "--json", "--strict"],
                           capture_output=True, text=True, encoding="utf-8")
        return r.returncode, {f["id"] for f in json.loads(r.stdout)["findings"] if f.get("severity") == "FAIL"}


def manifest(**kw):
    m = copy.deepcopy(MANIFEST); m.update(kw); return m


def record(**kw):
    m = copy.deepcopy(RECORD); m.update(kw); return m


class PipelineIdentity(unittest.TestCase):
    def test_clean_manifest_passes(self):
        self.assertEqual(run("pipeline-check.py", manifest()), (0, set()))

    def test_invisible_only_value_names_nothing(self):
        self.assertIn("PIP-01", run("pipeline-check.py", manifest(source_snapshot=" " + ZW))[1])

    def test_unexpanded_template_names_nothing(self):
        for value in ("{{ ds }}", "${RUN_ID}"):
            self.assertIn("PIP-01", run("pipeline-check.py", manifest(run_id=value))[1], value)

    def test_duplicate_check_name_behind_zero_width_space(self):
        checks = copy.deepcopy(MANIFEST["checks"]); checks[1]["name"] = "not_null_turbine_id" + ZW
        self.assertIn("PIP-01", run("pipeline-check.py", manifest(checks=checks))[1])

    def test_self_supersession_behind_trailing_space(self):
        sup = [{"cik": "T-07", "form_type_base": "daily", "fiscal_period_end": "2026-12-09",
                "superseded_filing_id": "R-17", "superseding_filing_id": "R-17 "}]
        self.assertIn("PIP-08", run("pipeline-check.py", manifest(supersessions=sup))[1])

    def test_non_ascii_names_still_pass(self):
        self.assertEqual(run("pipeline-check.py", manifest(pipeline="Ölçüm-ingest ✓"))[0], 0)


class DeployIdentity(unittest.TestCase):
    def test_clean_record_passes(self):
        self.assertEqual(run("deploy-check.py", record()), (0, set()))

    def test_freeze_approver_of_only_a_zero_width_space(self):
        ids = run("deploy-check.py", record(freeze={"in_freeze": True, "exception": {"approver": ZW}}))[1]
        self.assertIn("DEP-06", ids)

    def test_unexpanded_version_variable(self):
        self.assertIn("DEP-01", run("deploy-check.py", record(version="${RELEASE_VERSION}"))[1])

    def test_duplicate_flag_key_behind_zero_width_space(self):
        flags = RECORD["flags"] + [dict(RECORD["flags"][0], key="seat-map-v2" + ZW)]
        self.assertIn("DEP-05", run("deploy-check.py", record(flags=flags))[1])


if __name__ == "__main__":
    unittest.main()
