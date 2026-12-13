"""Max test, group gA: regression tests for scripts/pre-tool-guard.py.

Every deny form sits beside the nearest ordinary command, which must still pass. The classes named
"...Guard" hold tests that already passed before the fix and only pin behaviour the fix must keep.

Run from the repo root:

    python3 -m unittest scripts.tests.test_max_gA_guard -v
"""

import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(__file__))
from guard_helpers import ALLOWED, SCRIPT, DecideCase  # noqa: E402


class GitDiscardTreeSpellings(DecideCase):
    """git checkout and git restore discard the whole tree under every spelling of the tree's root, not only
    under a bare dot."""

    def test_checkout_root_pathspecs_are_blocked(self):
        self.deny_forms("Bash", [
            "git checkout ./",
            "git checkout -- ./",
            "git checkout HEAD -- ./",
            "git checkout -- :/",
            "git checkout -- '*'",
            "git -C services/api checkout ./",
            "git checkout .//",
        ], "git-discard-tree")

    def test_restore_root_pathspecs_are_blocked(self):
        self.deny_forms("Bash", [
            "git restore ./",
            "git restore --worktree ./",
            "git restore :/",
            "git restore --source=HEAD --worktree :/",
            "git restore '*'",
        ], "git-discard-tree")

    def test_powershell_spellings_are_blocked(self):
        self.deny_forms("PowerShell", ["git checkout ./", "git restore .\\"], "git-discard-tree")

    def test_forced_checkout_and_switch_are_blocked(self):
        self.deny_forms("Bash", [
            "git checkout -f",
            "git checkout --force main",
            "git switch --discard-changes main",
            "git switch -f main",
            "git switch --force main",
        ], "git-discard-tree")


class GitDiscardTreeGuard(DecideCase):
    """Guard (green before the fix): the ordinary neighbours of the forms above stay allowed."""

    def test_ordinary_git_commands_pass(self):
        self.allow_forms("Bash", [
            "git checkout -b feature/login-rate-limit",
            "git checkout main",
            "git checkout -- src/app.py",
            "git checkout HEAD~1 -- docs/readme.md",
            "git restore --staged .",
            "git restore --staged ./",
            "git restore src/components/Button.tsx",
            "git restore ./src/app.py",
            "git switch -c fix/typo",
            "git switch main",
            "git add ./",
            "git diff --stat ./",
            "git log --oneline -5 -- ./",
            "git commit -m 'docs: never run git checkout ./ on a dirty tree'",
        ])


class DataDestructiveCli(DecideCase):
    """Commands that drop, reset or flush a database or a cache, or delete a cloud resource, are blocked under
    rule data-destructive-cli. Before this rule each of them exited 0 (they were listed as known gaps)."""

    RULE = "data-destructive-cli"

    def test_migration_and_framework_resets_are_blocked(self):
        self.deny_forms("Bash", [
            "alembic downgrade base",
            "alembic -c alembic.prod.ini downgrade base",
            "python -m alembic downgrade base",
            "poetry run alembic downgrade base",
            "npx prisma migrate reset --force",
            "npx prisma migrate reset",
            "pnpm prisma migrate reset --force --skip-seed",
            "yarn prisma migrate reset -f",
            "bunx prisma migrate reset --force",
            "npx prisma db push --force-reset",
            "rails db:drop",
            "bin/rails db:drop db:create",
            "rails db:reset",
            "rake db:reset",
            "bundle exec rake db:drop",
            "bundle exec rails db:migrate:reset",
            "RAILS_ENV=production rails db:drop DISABLE_DATABASE_ENVIRONMENT_CHECK=1",
            "python manage.py flush --noinput",
            "python3 manage.py flush",
            "./manage.py flush --no-input",
            "poetry run python manage.py flush --noinput",
            "uv run python manage.py flush --noinput",
            "django-admin flush --noinput",
            "python manage.py reset_db --noinput",
            "php artisan migrate:fresh",
            "php artisan migrate:fresh --seed --force",
            "php artisan db:wipe --force",
            "php artisan migrate:reset",
            "dotnet ef database drop --force",
            "supabase db reset",
            "npx supabase db reset --linked",
            "heroku pg:reset DATABASE_URL --confirm app",
            "npx sequelize-cli db:drop",
            "npx drizzle-kit drop",
            "npx knex migrate:rollback --all",
        ], self.RULE)

    def test_cache_flushes_are_blocked(self):
        self.deny_forms("Bash", [
            "redis-cli FLUSHALL",
            "redis-cli flushdb",
            "redis-cli -h cache.prod.internal -p 6379 FLUSHALL ASYNC",
            "redis-cli -n 2 FLUSHDB",
            "valkey-cli FLUSHALL",
            "sudo redis-cli FLUSHALL",
            "docker exec cache redis-cli FLUSHALL",
            "kubectl exec redis-0 -- redis-cli FLUSHALL",
            "bash -c 'redis-cli FLUSHALL'",
            "npm test && redis-cli FLUSHALL",
        ], self.RULE)

    def test_cloud_deletes_are_blocked(self):
        self.deny_forms("Bash", [
            "gcloud sql instances delete prod",
            "gcloud projects delete p",
            "gcloud sql databases delete app --instance prod --quiet",
            "gcloud compute instances delete web-1 --zone us-central1-a --quiet",
            "gcloud compute disks delete data-1 --zone us-central1-a",
            "gcloud container clusters delete prod --region us-central1 --quiet",
            "gcloud storage rm -r gs://prod-backups",
            "gcloud storage buckets delete gs://prod-backups",
            "gcloud firestore databases delete --database='(default)'",
            "gsutil rm -r gs://prod-backups",
            "gsutil -m rm -r gs://prod-backups/**",
            "az group delete -n rg --yes",
            "az group delete --name rg --yes --no-wait",
            "az sql db delete -g rg -s srv -n app --yes",
            "az storage account delete -n acct -g rg --yes",
            "az storage container delete -n backups --account-name acct",
            "az vm delete -g rg -n web --yes",
            "az cosmosdb delete -n db -g rg --yes",
            "az postgres flexible-server delete -g rg -n pg --yes",
            "aws rds delete-db-instance --db-instance-identifier prod",
            "aws rds delete-db-instance --db-instance-identifier prod --skip-final-snapshot",
            "aws rds delete-db-cluster --db-cluster-identifier prod",
            "aws dynamodb delete-table --table-name t",
            "aws --profile prod dynamodb delete-table --table-name orders",
            "aws ec2 terminate-instances --instance-ids i-0abc",
            "aws ec2 delete-volume --volume-id vol-1",
            "aws cloudformation delete-stack --stack-name prod",
            "aws s3api delete-bucket --bucket prod-backups",
            "aws eks delete-cluster --name prod",
            "aws elasticache delete-cache-cluster --cache-cluster-id c1",
            "aws secretsmanager delete-secret --secret-id prod/db --force-delete-without-recovery",
            "doctl databases delete 9cc10173 --force",
            "heroku apps:destroy -a app --confirm app",
            "gh repo delete owner/repo --yes",
            "firebase firestore:delete --all-collections --force",
            "fly apps destroy api --yes",
        ], self.RULE)

    def test_powershell_tool_gets_the_same_rule(self):
        self.deny_forms("PowerShell", [
            "redis-cli FLUSHALL",
            "aws rds delete-db-instance --db-instance-identifier prod",
            "az group delete -n rg --yes",
            "npx prisma migrate reset --force",
        ], self.RULE)

    def test_the_hook_exits_2_and_logs_the_rule(self):
        with tempfile.TemporaryDirectory() as cwd:
            payload = {"hook_event_name": "PreToolUse", "tool_name": "Bash", "session_id": "s", "tool_use_id": "t",
                       "tool_input": {"command": "alembic -c marker-9f3c.ini downgrade base"}, "cwd": cwd}
            proc = subprocess.run([sys.executable, SCRIPT], input=json.dumps(payload), capture_output=True, text=True,
                                  env={**os.environ, "PYTHONIOENCODING": "utf-8"}, timeout=60)
            self.assertEqual(proc.returncode, 2, proc.stderr)
            self.assertEqual(len(proc.stderr.strip().splitlines()), 1, proc.stderr)
            self.assertTrue(proc.stderr.isascii(), proc.stderr)
            with open(os.path.join(cwd, ".claude", "hooks.log"), encoding="utf-8") as f:
                event = json.loads(f.read().splitlines()[-1])
            self.assertEqual(event["rule"], self.RULE)
            self.assertEqual(event["decision"], "denied")
            self.assertNotIn("marker-9f3c", json.dumps(event))  # the log never holds the command


class SelfTestCoversTheNewRules(unittest.TestCase):
    """--self-test, the first command the skill tells a reader to run, holds a case for each new rule."""

    def test_self_test_has_a_case_for_each_new_rule(self):
        proc = subprocess.run([sys.executable, SCRIPT, "--self-test", "--json"], capture_output=True, text=True,
                              env={**os.environ, "PYTHONIOENCODING": "utf-8"}, timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr)
        messages = [entry["message"] for entry in json.loads(proc.stdout)["findings"]]
        self.assertTrue(any("deny (data-destructive-cli), expected deny (data-destructive-cli)" in m
                            for m in messages), "no data-destructive-cli case")
        self.assertGreaterEqual(sum("deny (git-discard-tree), expected deny (git-discard-tree)" in m
                                    for m in messages), 1, "no git-discard-tree case")


class DataDestructiveCliGuard(DecideCase):
    """Guard (green before the fix): the read-only and ordinary neighbours of the blocked commands pass, and so do
    the same words as text."""

    def test_ordinary_database_and_cloud_commands_pass(self):
        self.allow_forms("Bash", [
            "alembic upgrade head",
            "alembic downgrade -1",
            "alembic history --verbose",
            "redis-cli PING",
            "redis-cli GET session:42",
            "redis-cli --scan --pattern 'cache:*'",
            "rails db:migrate",
            "rails db:seed",
            "bundle exec rake db:migrate:status",
            "python manage.py migrate",
            "python manage.py collectstatic --noinput",
            "python3 manage.py test accounts",
            "python flush.py",
            "npx prisma migrate dev --name init",
            "npx prisma migrate deploy",
            "npx prisma db push",
            "pnpm prisma migrate status",
            "php artisan migrate",
            "php artisan migrate:status",
            "dotnet ef database update",
            "supabase db diff",
            "heroku pg:info",
            "gcloud sql instances list",
            "gcloud sql instances describe prod",
            "gcloud compute instances list --format=json",
            "gcloud run deploy api --image gcr.io/p/api",
            "gcloud storage rm gs://bucket/tmp/one-file.txt",
            "gsutil rm gs://bucket/tmp/one-file.txt",
            "az group list -o table",
            "az group show -n rg",
            "az storage blob list -c logs --account-name acct",
            "az storage blob delete -c logs -n old.log --account-name acct",
            "aws rds describe-db-instances",
            "aws dynamodb scan --table-name t --max-items 5",
            "aws ec2 describe-instances --region eu-west-1",
            "aws ec2 delete-tags --resources i-123 --tags Key=tmp",
            "aws s3 rm s3://bucket/tmp/one-file.txt",
            "aws cloudformation describe-stacks",
            "gh repo view",
            "firebase deploy --only hosting",
            "fly status",
        ])

    def test_the_same_words_as_text_pass(self):
        self.allow_forms("Bash", [
            "grep -rn 'prisma migrate reset' docs/",
            "grep -rn FLUSHALL src/",
            "echo 'run: alembic downgrade base only on a scratch db'",
            "git commit -m 'docs: never run rails db:drop in production'",
            "cat docs/redis-cli-flushall.md",
        ])


class WindowsShimNames(DecideCase):
    """On Windows npx, gcloud, az and the tools under node_modules/.bin are .cmd or .ps1 shims, and a command can
    name the shim in full. The rule read only the bare name and the .exe form."""

    FORMS = [
        "npx.cmd prisma migrate reset --force",
        "gcloud.cmd sql instances delete prod-db",
        "az.cmd group delete --name prod-rg --yes",
        ".\\node_modules\\.bin\\prisma.cmd migrate reset",
        "node_modules/.bin/prisma.CMD db push --force-reset",
        "gcloud.ps1 projects delete my-project",
        "php.bat artisan migrate:fresh",
    ]

    def test_shim_spellings_are_blocked_in_powershell(self):
        self.deny_forms("PowerShell", self.FORMS, "data-destructive-cli")

    def test_shim_spellings_are_blocked_in_bash(self):
        self.deny_forms("Bash", [form for form in self.FORMS if "\\" not in form], "data-destructive-cli")


class WindowsShimNamesGuard(DecideCase):
    """Guard (green before the fix): the ordinary commands under the same shim names stay allowed."""

    def test_ordinary_commands_under_shim_names_pass(self):
        self.allow_forms("PowerShell", [
            "npx.cmd prisma generate",
            "npx.cmd prisma migrate deploy",
            "gcloud.cmd sql instances list",
            "az.cmd group list",
            "php.bat artisan migrate",
        ])


class ContainerAndMongoGaps(DecideCase):
    """Two forms the known-gaps list named: oc delete of a volume claim or a project, and a MongoDB delete with an
    empty filter."""

    def test_oc_delete_gets_the_kubectl_rules(self):
        self.deny_forms("Bash", [
            "oc delete pvc data-db-0",
            "oc delete project prod",
            "oc delete all --all -n prod",
            "oc delete namespace prod",
        ], "infra-destructive")
        self.allow_forms("Bash", ["oc get pods", "oc delete pod api-1", "oc get pvc"])

    def test_mongo_delete_with_an_empty_filter_is_blocked(self):
        self.deny_forms("Bash", [
            'mongosh --eval "db.users.deleteMany({})"',
            "mongosh prod --eval 'db.orders.deleteMany({ })'",
            'mongosh --eval "db.users.remove({})"',
            'docker exec db mongosh --eval "db.users.deleteMany({})"',
        ], "sql-destructive-cli")
        self.allow_forms("Bash", [
            'mongosh --eval "db.users.deleteMany({expired: true})"',
            'mongosh --eval "db.users.countDocuments({})"',
            'mongosh --eval "db.logs.find({}).limit(5)"',
        ])


class DocsNameWhatTheCodeDoes(unittest.TestCase):
    """The skill text names the rule family and the option the code has."""

    ROOT = os.path.normpath(os.path.join(os.path.dirname(__file__), "..", ".."))

    def _read(self, *parts):
        with open(os.path.join(self.ROOT, *parts), encoding="utf-8") as f:
            return f.read()

    def test_skill_md_lists_the_destructive_command_rules(self):
        text = self._read("agent-harness-safety", "SKILL.md")
        section = text.split("## What the guard blocks", 1)[1].split("\nLimits (", 1)[0]
        for phrase in ("git push --force", "git reset --hard", "DROP TABLE", "terraform destroy",
                       "alembic downgrade base", "redis-cli FLUSHALL"):
            self.assertIn(phrase, section, phrase)

    def test_reference_names_the_new_rule_and_no_longer_lists_it_as_a_gap(self):
        text = self._read("agent-harness-safety", "references", "pre-tool-guard.md")
        blocked, gaps = text.split("## Known gaps (not blocked today)", 1)
        self.assertIn("data-destructive-cli", blocked)
        for form in ("alembic downgrade base", "redis-cli FLUSHALL", "gcloud projects delete", "oc delete pvc",
                     "deleteMany({})"):
            self.assertNotIn(form, gaps, form)

    def test_json_option_is_named_in_the_reference(self):
        text = self._read("agent-harness-safety", "references", "pre-tool-guard.md")
        self.assertIn("--self-test --json", text)


if __name__ == "__main__":
    unittest.main()
