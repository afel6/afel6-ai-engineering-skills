"""Destructive-command rules (list adapted from garrytan/gstack, MIT): each deny form is paired with ordinary
commands that hold the same words as text and must pass."""

import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from guard_helpers import ALLOWED, DecideCase  # noqa: E402


class DestructiveCommandTest(DecideCase):
    def test_git_history_and_tree_rewrites_are_denied(self):
        self.deny_forms("Bash", ["git push --force origin main", "git push -f", "git push -fu origin main",
                                 "git push origin +main", "git push --mirror", "git push origin :main",
                                 "git push --delete origin main", "sudo git push --force"], "git-force-push")
        self.deny_forms("Bash", ["git reset --hard HEAD~5", "git reset HEAD~1 --hard", "git -C repo reset --hard",
                                 'bash -c "git reset --hard"'], "git-reset-hard")
        self.deny_forms("Bash", ["git checkout -- .", "git checkout .", "git restore .",
                                 "git restore --staged --worktree .", "git stash clear", "git branch -D main"],
                        "git-discard-tree")

    def test_sql_infra_and_disk_commands_are_denied(self):
        self.deny_forms("Bash", ['psql -c "DROP TABLE users;"', 'psql -c "drop table users"',
                                 'mysql -e "DROP DATABASE prod"', 'psql -c "TRUNCATE users"',
                                 'psql -c "DELETE FROM users"', "dropdb production"], "sql-destructive-cli")
        self.deny_forms("Bash", ["terraform destroy -auto-approve", "terraform -chdir=infra destroy",
                                 "terraform apply -destroy", "kubectl delete namespace production",
                                 "kubectl -n prod delete namespace prod", "kubectl delete pods --all -n prod",
                                 "kubectl delete -f prod.yaml", "docker system prune -af --volumes",
                                 "docker system prune --all --force", "docker system prune -a", "helm uninstall x",
                                 "aws s3 rm s3://prod-bucket --recursive", "npm unpublish my-pkg --force"],
                        "infra-destructive")
        self.deny_forms("Bash", ["mkfs.ext4 /dev/sdb1", "dd if=/dev/zero of=/dev/sda", "chmod -R 777 /",
                                 "chmod 777 -R /", "chown -R nobody /"], "disk-destructive")
        self.deny_forms("PowerShell", ["Format-Volume -DriveLetter D"], "disk-destructive")

    def test_the_same_words_as_text_or_in_a_safe_form_pass(self):
        self.allow_forms("Bash", [
            'git commit -m "doc: never git push --force"', 'grep -rn "terraform destroy" docs/',
            'rg "git reset --hard"', 'git log --grep="git reset --hard"', 'sed -n "/helm uninstall/p" runbook.md',
            'gh pr create --title "ban git push --force" --body "x"', "helm uninstall x --dry-run",
            "dd if=/dev/zero of=/dev/null bs=1M count=10", "dd if=a.img of=b.img", "mkfs.ext4 --help",
            "docker system prune -f", "docker system prune -f --filter label=app-a", "terraform plan -destroy",
            "kubectl delete pod api-7f9c", "git push origin feature/x", "git push origin --delete feature/x",
            "git restore --staged .", "git reset --soft HEAD~1", "git branch -D old-experiment", "git stash drop",
            'psql -c "DELETE FROM sessions WHERE expires < now()"', "chmod -R 777 ./tmp",
            "aws s3 rm s3://bucket/one-file.txt"], ALLOWED)

    def test_piped_sql_and_emptied_database_files_are_denied(self):
        self.deny_forms("Bash", ['echo "DROP TABLE users" | psql', "printf 'TRUNCATE users;' | mysql -u root prod",
                                 'echo "DELETE FROM users" | sudo -u postgres psql app',
                                 'echo "drop table users;" | sqlite3 data/app.db'], "sql-destructive-cli")
        self.deny_forms("Bash", ["truncate -s 0 data/prod.db", "truncate --size=0 app.sqlite3", "truncate -s0 x.sqlite",
                                 "truncate --size 0 store.duckdb", "sudo truncate -s 0 /var/lib/app/main.db"],
                        "data-file-truncate")
        self.allow_forms("Bash", [
            'echo "SELECT count(*) FROM users" | psql', 'echo "DROP TABLE users" | grep DROP',
            'echo "DELETE FROM sessions WHERE expires < now()" | psql', 'echo "DROP TABLE users" > migration.sql',
            "truncate -s 0 app.log", "truncate -s 10M data/prod.db", 'grep -n "truncate -s 0 prod.db" notes.md'],
            ALLOWED)

    def test_destructive_sql_reaches_a_database_cli_by_any_spelling_of_the_pipe(self):
        # Round 3 build review: the first version of this rule read only plain echo text with no ( ) { } $ % in it.
        self.deny_forms("Bash", [
            'echo "DROP TABLE users; SELECT now()" | psql', 'echo "TRUNCATE users; SELECT count(*) FROM users" | psql',
            'echo "DROP TABLE $T" | psql', "printf '%s\\n' 'DROP TABLE users;' | psql",
            'builtin echo "DROP TABLE users" | psql', '(echo "DROP TABLE users") | psql',
            '{ echo "DROP TABLE users"; } | psql', 'for t in a b; do echo "DROP TABLE $t"; done | psql',
            'echo "DROP TABLE users" | cat | psql',
            'echo "DROP TABLE users" | docker exec -i db psql -U app',
            'echo "DROP TABLE users" | kubectl exec -i pod -- psql', "psql <<EOF\nDROP TABLE users;\nEOF",
            "psql app <<'SQL'\nTRUNCATE users;\nSQL", "cat <<EOF | psql\nDROP TABLE users;\nEOF",
            'echo "DELETE FROM b; SELECT * FROM a WHERE x=1" | psql',
            "printf 'DELETE FROM b;\\nSELECT * FROM a WHERE x=1;\\n' | psql"], "sql-destructive-cli")
        self.deny_forms("PowerShell", ['"DROP TABLE users" | psql', "'TRUNCATE users' | sqlcmd -S db"],
                        "sql-destructive-cli")
        self.allow_forms("Bash", [
            "echo hello | psql", 'echo "SELECT 1" | psql', 'echo "SELECT count(*) FROM users WHERE id = $ID" | psql',
            "cat schema.sql | psql", "pg_dump app | psql app_copy", 'echo "DROP TABLE users" | tee notes.txt',
            'echo "DELETE FROM a WHERE x=1; DELETE FROM b WHERE y=2" | psql',
            "psql <<EOF\nSELECT count(*) FROM users;\nEOF", 'echo "DROP TABLE users" | docker exec -i web cat',
            'psql -c "DELETE FROM a WHERE x=1; DELETE FROM b WHERE y=2"'], ALLOWED)
        self.allow_forms("PowerShell", ['"SELECT 1" | psql', '"DROP TABLE users" | Out-File notes.txt'], ALLOWED)

    def test_every_spelling_of_size_zero_on_a_database_file_is_denied(self):
        # Round 3 build review: GNU truncate takes -s inside a flag cluster, any unique prefix of --size, a "<0" size
        # (at most 0 bytes) and --reference, which copies the size of another file.
        self.deny_forms("Bash", [
            "truncate -cs 0 prod.db", "truncate -cs0 prod.db", "truncate --siz 0 prod.db", "truncate --si=0 prod.db",
            "truncate --s=0 prod.db", "truncate -s '<0' prod.db", "truncate -r /dev/null prod.db",
            "truncate --reference=/dev/null prod.db", "truncate -c --ref /dev/null prod.db",
            "truncate -s 0 -- prod.db", "truncate prod.db -s 0K"], "data-file-truncate")
        self.allow_forms("Bash", [
            "truncate -cs 10M prod.db", "truncate -r other.db prod.db", "truncate -s +1M prod.db",
            "truncate -cs 0 app.log", "truncate --no-create -s 5 prod.db"], ALLOWED)

    def test_round_three_edges_that_stay_as_they_are(self):
        # Decided in the round 3 build: a lease does not stop a rewrite of published history, and the recursive-force
        # rule stays whole (the skill's own proof step relies on it; rm -r without the force flag passes).
        self.deny_forms("Bash", ["git push --force-with-lease", "git push --force-with-lease origin feature-x"],
                        "git-force-push")
        self.deny_forms("Bash", ["rm -rf node_modules", "rm -rf /tmp/scratch-123"], "rm-recursive-force")
        self.allow_forms("Bash", ["rm -r node_modules"], ALLOWED)

    def test_gstack_notice_travels_with_the_guard(self):
        # The destructive-command list is adapted from garrytan/gstack (MIT). Its notice must sit in the guard file
        # itself, the copy install.py ships, and in THIRD_PARTY_NOTICES.md at the repo root.
        root = os.path.normpath(os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".."))
        for rel in (os.path.join("scripts", "pre-tool-guard.py"), "THIRD_PARTY_NOTICES.md"):
            with open(os.path.join(root, rel), encoding="utf-8") as fh:
                text = " ".join(fh.read().replace("#", " ").split())
            with self.subTest(file=rel):
                self.assertIn("Copyright (c) 2026 Garry Tan", text)
                self.assertIn("The above copyright notice and this permission notice shall be included in all copies "
                              "or substantial portions of the Software.", text)
                self.assertIn('THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND', text)


if __name__ == "__main__":
    unittest.main()
