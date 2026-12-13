"""Max test wave 2, grader W1: regression tests for scripts/pre-tool-guard.py.

A cloud or platform CLI takes account-wide options before its command (gcloud --project shop sql ...).
Rule data-destructive-cli read the option's value as the command group, so the delete passed. Every
deny form sits beside the nearest ordinary command, which must still pass. The class named "...Guard"
holds tests that already passed before the fix and only pin behaviour the fix must keep.

Run from the repo root:

    python3 -m unittest scripts.tests.test_max_w1_guard -v
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(__file__))
from guard_helpers import SCRIPT, DecideCase, claude  # noqa: E402

RULE = "data-destructive-cli"


class OptionWithAValueBeforeTheCommand(DecideCase):
    """An option that takes its value as the next word, put before the command group, does not hide the
    delete behind it."""

    def test_gcloud_delete_after_a_global_option(self):
        self.deny_forms("Bash", [
            "gcloud --project shop sql instances delete main-db",
            "gcloud --project shop compute instances delete web-1 --zone us-east1-b",
            "gcloud --account ops@shop.example --project shop container clusters delete prod",
            "gcloud --format json sql instances delete main-db --quiet",
            "gcloud --configuration prod storage rm -r gs://invoices",
            "gcloud --verbosity error secrets delete api-key",
        ], RULE)

    def test_az_delete_after_a_global_option(self):
        self.deny_forms("Bash", [
            "az --subscription prod group delete --name rg-prod --yes",
            "az -o table group delete -n rg-prod",
            "az --output json sql db delete --name orders --server s1 --resource-group rg",
        ], RULE)

    def test_other_platform_tools_after_a_global_option(self):
        self.deny_forms("Bash", [
            "doctl --context prod databases delete 1234",
            "doctl -t TOKEN kubernetes cluster delete prod",
            "fly -a shop volumes destroy vol_1",
            "flyctl --app shop postgres destroy",
            "firebase --project shop firestore:delete --all-collections",
            "firebase -P shop database:remove /",
            "supabase --workdir app db reset",
            "heroku -a shop pg:reset",
        ], RULE)

    def test_powershell_and_a_runner_take_the_same_reading(self):
        self.deny_forms("PowerShell", ["gcloud --project shop sql instances delete main-db",
                                       "az --subscription prod group delete --name rg-prod --yes"], RULE)
        self.deny_forms("Bash", ["npx firebase --project shop firestore:delete --all-collections"], RULE)

    def test_the_hook_blocks_it_with_one_line(self):
        with tempfile.TemporaryDirectory() as cwd:
            payload = claude("Bash", {"command": "gcloud --project shop sql instances delete main-db"}, cwd=cwd)
            proc = subprocess.run([sys.executable, SCRIPT], input=json.dumps(payload), capture_output=True,
                                  text=True, encoding="utf-8", timeout=60,
                                  env=dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONDONTWRITEBYTECODE="1"))
        self.assertEqual(proc.returncode, 2, proc.stderr)
        self.assertEqual(len(proc.stderr.strip().splitlines()), 1, proc.stderr)
        self.assertNotIn("Traceback", proc.stderr)


class OptionWithAValueBeforeTheCommandGuard(DecideCase):
    """Guard (green before the fix): reads, lists and creates with the same options stay allowed, also when
    the option's value is itself a word the rule looks for, and the forms blocked before stay blocked."""

    def test_ordinary_commands_with_a_global_option_pass(self):
        self.allow_forms("Bash", [
            "gcloud --project shop sql instances list",
            "gcloud --project shop compute instances describe web-1",
            "gcloud --project delete sql instances list",
            "gcloud --format json projects list",
            "gcloud config set project shop",
            "az --subscription prod group list",
            "az -o table vm list",
            "az --subscription delete group show --name rg",
            "doctl --context prod databases list",
            "fly -a shop volumes list",
            "fly -a shop status",
            "firebase --project shop deploy --only hosting",
            "supabase --workdir app db diff",
            "heroku -a shop pg:info",
        ])

    def test_forms_blocked_before_stay_blocked(self):
        self.deny_forms("Bash", [
            "gcloud sql instances delete main-db",
            "gcloud --project=shop compute instances delete web-1",
            "gcloud --quiet compute instances delete web-1",
            "az group delete --name rg-prod --yes",
            "fly volumes destroy vol_1 -a shop",
            "heroku pg:reset -a shop --confirm shop",
            "aws --profile prod s3api delete-bucket --bucket invoices",
        ], RULE)


if __name__ == "__main__":
    unittest.main()
