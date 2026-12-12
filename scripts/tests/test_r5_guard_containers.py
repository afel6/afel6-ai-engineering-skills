"""Round-5 tests: container, compose, volume and Kubernetes volume commands that delete data, and destructive database
commands run through a container or pod.

Every command below is input text for the hook: it is put in the payload and judged, never run. Run with
    python -m unittest scripts/tests/test_r5_guard_containers.py -v
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from guard_helpers import ALLOWED, SCRIPT, DecideCase, claude  # noqa: E402

COMPOSE_VOLUME_REMOVAL = [
    "docker compose down -v", "docker compose down --volumes", "docker-compose down -v", "podman compose down -v",
    "docker compose -f prod.yml -p app down -v", "docker compose --file a.yml --project-name app down --volumes",
    "docker-compose -f prod.yml down -v", "docker compose rm -v", "docker compose rm -fsv"]
VOLUME_REMOVAL = [
    "docker volume rm pgdata", "docker volume prune -f", "docker volume prune --all", "podman volume rm x",
    "podman volume prune", "nerdctl volume rm x"]
SYSTEM_WIDE = [
    "podman system prune -a --volumes", "docker system prune --volumes", "docker system prune -f --volumes",
    "docker system prune -af --volumes", "podman system reset -f"]
CONTAINER_RM_WITH_VOLUMES = ["docker rm -f -v db", "docker rm -fv db", "docker container rm -v db"]
KUBERNETES_VOLUMES = [
    "kubectl delete pvc data-db-0", "kubectl delete pv pv-1", "kubectl delete persistentvolumeclaim x",
    "kubectl -n prod delete pvc/data-db-0"]
DATABASE_THROUGH_CONTAINER = [
    "docker run --rm postgres dropdb -h db prod", 'docker run --rm postgres psql -h db -c "DROP DATABASE x"',
    "docker compose run --rm db dropdb prod", "podman exec db dropdb prod",
    'podman run --rm postgres psql -c "DROP DATABASE x"', 'podman exec db psql -c "DROP TABLE users"',
    "kubectl exec db-0 -- dropdb prod", 'docker-compose exec db psql -c "DROP TABLE users"']
MONGO_DROP = [
    'mongosh --eval "db.dropDatabase()"', 'mongo --eval "db.dropDatabase()"',
    'docker exec db mongosh --eval "db.dropDatabase()"', 'docker compose exec db mongosh --eval "db.dropDatabase()"',
    'docker exec db mongo --eval "db.dropDatabase()"']
# Harmful forms the guard already blocked before this round; kept so the fix cannot lose them.
ALREADY_BLOCKED = [('docker compose exec db psql -c "DROP TABLE users"', "sql-destructive-cli"),
                   ("kubectl delete pvc --all -n prod", "infra-destructive")]
# The same commands behind sudo, sh -c, an env prefix, an && chain and in PowerShell.
WRAPPED = ["sudo docker volume rm pgdata", 'sh -c "docker compose down -v"', "FOO=1 docker compose down -v",
           "cd app && docker compose down -v", "env COMPOSE_FILE=x.yml docker compose down --volumes",
           'bash -c "docker volume prune -f"', "sudo -E kubectl delete pvc data-db-0"]

HARMLESS = [
    "docker ps", "docker compose up -d", "docker compose down", "docker compose down --remove-orphans",
    "docker volume ls", "docker volume inspect pgdata", "docker volume create pgdata", "docker run -v /data:/data img",
    'docker run --rm -v "$PWD":/app node npm test', "docker rm old-container", "docker rm -f old-container",
    "docker system df", "docker system prune", "podman ps", "kubectl get pvc", "kubectl describe pv pv-1",
    "kubectl delete pod web-1", 'docker exec db psql -c "SELECT 1"',
    'docker compose exec db psql -c "DELETE FROM t WHERE id = 1"', 'mongosh --eval "db.users.find()"',
    'echo "docker volume rm pgdata"', 'grep -r "docker compose down -v" docs/',
    'git commit -m "docs: never run docker compose down -v"', "cat docker-compose.yml",
    # nearby forms that keep their data
    "docker system prune -f", "docker compose -f prod.yml down", "docker compose rm -f", "docker compose stop",
    "docker compose -p app logs -f", "podman compose down", "docker volume ls -q", "docker container ls",
    "docker run -v pgdata:/var/lib/postgresql/data postgres", "kubectl get pv", "kubectl delete deployment web",
    'docker exec db mongosh --eval "db.users.countDocuments()"', "docker compose run --rm web npm test",
    'kubectl exec db-0 -- psql -c "SELECT 1"', "docker run --rm postgres pg_dump -h db prod"]


def run_guard(command, cwd):
    """Run the guard as a hook host does: one payload on stdin. Returns the exit code."""
    raw = json.dumps(claude("Bash", {"command": command})).encode("utf-8")
    proc = subprocess.run([sys.executable, SCRIPT], input=raw, capture_output=True, cwd=cwd, timeout=60,
                          env=dict(os.environ, PYTHONDONTWRITEBYTECODE="1"))
    return proc.returncode


class ContainerVolumeRemovalTest(DecideCase):
    def test_compose_down_or_rm_with_volumes_is_denied(self):
        self.deny_forms("Bash", COMPOSE_VOLUME_REMOVAL, "infra-destructive")

    def test_volume_rm_and_prune_are_denied(self):
        self.deny_forms("Bash", VOLUME_REMOVAL, "infra-destructive")

    def test_system_prune_with_volumes_and_system_reset_are_denied(self):
        self.deny_forms("Bash", SYSTEM_WIDE, "infra-destructive")

    def test_container_rm_that_deletes_its_volumes_is_denied(self):
        self.deny_forms("Bash", CONTAINER_RM_WITH_VOLUMES, "infra-destructive")

    def test_kubernetes_volume_deletes_are_denied(self):
        self.deny_forms("Bash", KUBERNETES_VOLUMES, "infra-destructive")

    def test_wrapped_forms_are_denied(self):
        self.deny_forms("Bash", WRAPPED, "infra-destructive")
        self.deny_forms("PowerShell", ["docker compose down -v", "docker volume rm pgdata"], "infra-destructive")


class DatabaseThroughContainerTest(DecideCase):
    def test_destructive_database_commands_through_a_container_are_denied(self):
        self.deny_forms("Bash", DATABASE_THROUGH_CONTAINER, "sql-destructive-cli")

    def test_mongo_drop_database_is_denied(self):
        self.deny_forms("Bash", MONGO_DROP, "sql-destructive-cli")

    def test_forms_blocked_before_this_round_stay_blocked(self):
        for command, rule in ALREADY_BLOCKED:
            self.deny_forms("Bash", [command], rule)


class HarmlessLookalikesTest(DecideCase):
    def test_harmless_container_and_volume_commands_pass(self):
        self.allow_forms("Bash", HARMLESS, ALLOWED)


class FoundWhileFixingTest(DecideCase):
    """Forms found while writing the fix. Each harmful one was measured as allowed on the unfixed guard (58c11b5)."""

    def test_more_spellings_are_denied(self):
        self.deny_forms("Bash", ['mongosh --eval \'db.getSiblingDB("app").dropDatabase()\'',
                                 'mongosh --eval "db.users.drop()"', 'docker exec db sh -c "dropdb prod"',
                                 "kubectl run tmp --rm -i --image=postgres -- dropdb -h db prod"],
                        "sql-destructive-cli")
        self.deny_forms("Bash", ["nerdctl compose down -v", "podman-compose down -v",
                                 "docker --context prod compose down -v", "docker compose down -t 5 -v"],
                        "infra-destructive")

    def test_nearby_harmless_forms_pass(self):
        self.allow_forms("Bash", ["docker exec web grep -rn dropdb scripts/", "docker exec web cat docs/dropdb.md",
                                  "docker container prune -f", "docker image prune -a", "docker rm --volumes=false x",
                                  "docker compose down --rmi all", "kubectl delete statefulset db"], ALLOWED)


class HookExitCodeTest(unittest.TestCase):
    """End to end: the guard process exits 2 on a block and 0 on a pass."""

    def test_exit_codes(self):
        with tempfile.TemporaryDirectory() as cwd:
            for command in ("docker compose down -v", "docker volume rm pgdata", "kubectl delete pvc data-db-0",
                            "docker run --rm postgres dropdb -h db prod"):
                with self.subTest(command=command):
                    self.assertEqual(run_guard(command, cwd), 2)
            for command in ("docker compose down", "docker run -v /data:/data img", "kubectl get pvc"):
                with self.subTest(command=command):
                    self.assertEqual(run_guard(command, cwd), 0)


if __name__ == "__main__":
    unittest.main()
