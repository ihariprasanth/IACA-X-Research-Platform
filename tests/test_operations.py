from contextlib import ExitStack
import json
import os
from pathlib import Path
from types import SimpleNamespace
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from demo.operations import Operations, read_tokens
from demo.server import State
from scripts.db_snapshot import snapshot
from test_demo import request, running


TOKENS = {"alpha": "a" * 36, "beta": "b" * 36}
HEADERS = {key: {"Authorization": "Bearer " + token} for key, token in TOKENS.items()}


class OperationsTest(unittest.TestCase):
    def test_isolation_auth_metrics_and_health(self):
        with ExitStack() as stack:
            states = {tenant: State(":memory:") for tenant in TOKENS}
            for state in states.values():
                stack.callback(state.db.close)
            server = stack.enter_context(running(":memory:", Operations(states, TOKENS)))
            self.assertEqual(request(server, "/healthz")[0], 200)
            self.assertEqual(request(server, "/readyz")[0], 401)
            self.assertEqual(request(server, "/readyz", headers=HEADERS["alpha"])[0], 200)
            self.assertEqual(request(server, "/api/snapshot", headers={"X-Tenant": "alpha"})[0], 401)
            self.assertEqual(request(server, "/api/snapshot", headers={"Authorization": "Bearer " + "c"*36})[0], 401)
            body = {"key": "shared-key", "quantity": 4}
            self.assertEqual(request(server, "/api/checkout", body, HEADERS["alpha"])[0], 201)
            beta = HEADERS["beta"]
            self.assertEqual(request(server, "/api/outcomes", headers=beta)[1]["events"], [])
            self.assertEqual(request(server, "/api/snapshot", headers=beta)[1]["quantity"], 25)
            status, receipt = request(server, "/api/checkout", {**body, "quantity": 1}, beta)
            self.assertEqual((status, receipt["replayed"], receipt["quantity"]), (201, False, 24))
            self.assertEqual(request(server, "/api/snapshot", headers=HEADERS["alpha"])[1]["quantity"], 21)
            metrics = request(server, "/api/metrics", headers=beta)[1]
            self.assertEqual(metrics["scheduler"]["executed"], 3)
            self.assertEqual(metrics["responses"], {"200": 2, "201": 1})

    def test_rate_bucket_is_per_tenant(self):
        with ExitStack() as stack:
            states = {tenant: State(":memory:") for tenant in TOKENS}
            for state in states.values():
                stack.callback(state.db.close)
            ops = Operations(states, TOKENS, burst=2, rate=.01)
            server = stack.enter_context(running(":memory:", ops))
            statuses = [request(server, "/readyz", headers=HEADERS["alpha"])[0] for _ in range(4)]
            self.assertEqual(statuses, [200, 200, 429, 429])
            self.assertEqual(request(server, "/readyz", headers=HEADERS["beta"])[0], 200)

    def test_verified_snapshot_and_restore(self):
        with TemporaryDirectory() as directory:
            db, backup, restored = (Path(directory) / name for name in ("original.db", "backup.db", "restored.db"))
            with running(db) as server:
                payload = {"key": "recover", "quantity": 3}
                self.assertEqual(request(server, "/api/checkout", payload)[0], 201)
                snapshot(db, backup)
                with self.assertRaises(FileExistsError):
                    snapshot(db, backup)
                # Update the original after backup. Recovery must restore the earlier commit.
                request(server, "/api/checkout", {"key": "later", "quantity": 1})
            snapshot(backup, restored)
            with running(restored) as server:
                self.assertEqual(request(server, "/api/snapshot")[1], {"quantity": 22, "version": 2})
                self.assertTrue(request(server, "/api/checkout", payload)[1]["replayed"])

    def test_secured_cli_starts_and_creates_distinct_databases(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)
            with subprocess.Popen([sys.executable, "-m", "demo.server", "--port", "0",
                                   "--tenant-dir", directory], stdout=subprocess.PIPE,
                                  env={**os.environ, "IACAX_TENANT_TOKENS": json.dumps(TOKENS)},
                                  text=True) as process:
                try:
                    line = process.stdout.readline()
                    port = int(line.strip().removesuffix("/").rsplit(":", 1)[1])
                    server = SimpleNamespace(server_port=port)
                    self.assertEqual(request(server, "/api/snapshot")[0], 401)
                    self.assertEqual(request(server, "/api/snapshot", headers=HEADERS["alpha"])[0], 200)
                    self.assertTrue((path / "alpha.sqlite3").is_file())
                    self.assertFalse((path / "alpha.sqlite3").samefile(path / "beta.sqlite3"))
                finally:
                    process.terminate()
                    process.wait(timeout=5)

    def test_cli_requires_valid_distinct_credentials(self):
        for raw in ("[]", '{"alpha":"weak"}', json.dumps({"alpha": TOKENS["alpha"], "beta": TOKENS["alpha"]})):
            with self.assertRaises(ValueError):
                read_tokens(raw)
        with TemporaryDirectory() as directory:
            result = subprocess.run([sys.executable, "-m", "demo.server", "--port", "0",
                                     "--tenant-dir", str(Path(directory) / "unused")],
                                    env={**os.environ, "IACAX_TENANT_TOKENS": "{}"},
                                    capture_output=True, timeout=8)
            self.assertEqual(result.returncode, 2)
            self.assertFalse((Path(directory) / "unused").exists())



