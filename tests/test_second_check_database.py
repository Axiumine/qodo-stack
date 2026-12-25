"""The columns of the second check in a real PostgreSQL (throwaway Docker container, postgres:18 or QODO_TEST_PG_IMAGE): the dispatcher
keeps logging before db/05-second-check.sql is applied, the file is safe on a database with rows in it and safe to run again.
Skipped when Docker, the image or psycopg 3 is missing."""
import asyncio
import os
import shutil
import subprocess
import sys
import time
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "dispatcher"))
sys.path.insert(0, str(ROOT / "db"))
import audit  # noqa: E402
import scram  # noqa: E402

try:
    import psycopg
except ImportError:
    psycopg = None

IMAGE = os.environ.get("QODO_TEST_PG_IMAGE", "postgres:18")
HAVE_DOCKER = shutil.which("docker") and subprocess.run(["docker", "image", "inspect", IMAGE], capture_output=True).returncode == 0
CHECK = {"second_check_mode": "on", "second_check_result": "ran", "second_check_reason": None, "second_check_ms": 5, "comments_before": 2,
         "comments_kept": 1, "comments_removed": 1, "checker_prompt_tokens": 10, "checker_completion_tokens": 3}


@unittest.skipUnless(HAVE_DOCKER and psycopg, f"needs Docker, the {IMAGE} image and psycopg 3")
class SecondCheckColumns(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.name = f"qodo-second-check-test-{os.getpid()}"
        subprocess.run(["docker", "run", "-d", "--rm", "--name", cls.name, "-p", "127.0.0.1::5432", "-e", "POSTGRES_PASSWORD=throwaway-test-only",
                        IMAGE], check=True, capture_output=True)
        cls.addClassCleanup(subprocess.run, ["docker", "rm", "-f", cls.name], capture_output=True)
        for _ in range(60):
            if subprocess.run(["docker", "exec", cls.name, "pg_isready", "-q", "-h", "127.0.0.1", "-U", "postgres"], capture_output=True).returncode == 0:
                break
            time.sleep(1)
        cls.port = subprocess.run(["docker", "port", cls.name, "5432/tcp"], capture_output=True, text=True, check=True).stdout.split(":")[-1].strip()
        verifiers = {k: scram.verifier("test-only-password") for k in ("dispatcher", "recorder", "reader", "receiver")}
        cls.sql("postgres", (ROOT / "db/01-roles.sql").read_text(), [f"-v{k}_verifier={v}" for k, v in verifiers.items()])
        cls.sql("postgres", (ROOT / "db/02-database.sql").read_text(), ["-vdbname=qodo"])
        cls.sql("qodo", (ROOT / "db/03-schema.sql").read_text())

    @classmethod
    def sql(cls, db, text, extra=()):
        result = subprocess.run(["docker", "exec", "-i", cls.name, "psql", "-q", "-At", "-U", "postgres", "-d", db, "-v", "ON_ERROR_STOP=1", *extra],
                                input=text, capture_output=True, text=True)
        if result.returncode:
            raise RuntimeError(result.stderr)
        return result.stdout

    def row(self, client, check=None):
        return audit.make_request_row(uuid.uuid4(), client, "REVIEW", enqueued_at=time.time(), outcome="served", check=check)

    def rows(self, columns="client_id"):
        return self.sql("qodo", f"SELECT {columns} FROM dispatcher.request_log ORDER BY client_id").split()

    def test_before_and_after_the_migration(self):
        cfg = SimpleNamespace(host="127.0.0.1", port=int(self.port), dbname="qodo", user="qodo_dispatcher", sslmode="disable",
                              sslrootcert=None, application_name="test", connect_timeout_s=5, write_timeout_s=10)
        sink = audit.PgSink(cfg, "test-only-password")

        async def write(*rows):
            return await sink.write_batch(list(rows))

        async def scenario():
            with self.assertLogs("dispatcher.audit", "WARNING") as logs:
                self.assertEqual(await write(self.row("a-plain"), self.row("b-checked", CHECK)), [], "nothing is refused")
                self.assertEqual(await write(self.row("c-checked", CHECK)), [])
            self.assertEqual(len([m for m in logs.output if "no second check columns" in m]), 1)
            self.assertEqual(self.rows(), ["a-plain", "b-checked", "c-checked"])
            migration = (ROOT / "db/05-second-check.sql").read_text()
            self.sql("qodo", migration)
            self.sql("qodo", migration)                              # safe to run again
            sink._without_check_until = 0.0                          # as when the ten minutes are over
            self.assertEqual(await write(self.row("d-plain"), self.row("e-checked", CHECK)), [])
            self.assertEqual(self.rows("client_id || ':' || coalesce(comments_removed::text, '-')"),
                             ["a-plain:-", "b-checked:-", "c-checked:-", "d-plain:-", "e-checked:1"])
            await sink.close()
        asyncio.run(scenario())


if __name__ == "__main__":
    unittest.main()
