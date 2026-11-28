from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import http.client
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest

from demo.server import Server, State


@contextmanager
def running(filename, operations=None):
    state = State(filename)
    with Server(0, state, operations=operations) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": .05})
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join()
    state.db.close()


def request(server, path, body=None, headers=None):
    connection = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=4)
    try:
        if body is not None:
            connection.request("POST", path, json.dumps(body),
                               {"Content-Type": "application/json", **(headers or {})})
        else:
            connection.request("GET", path, headers=headers or {})
        response = connection.getresponse()
        payload = response.read()
        if response.getheader("Content-Type") == "application/json":
            payload = json.loads(payload)
        return response.status, payload
    finally:
        connection.close()


class Demo(unittest.TestCase):
    def test_persisted_idempotency_and_atomic_replay(self):
        with TemporaryDirectory() as directory:
            db = Path(directory) / "state.db"
            body = {"key": "one", "quantity": 2}
            with running(db) as server, ThreadPoolExecutor(max_workers=4) as pool:
                replies = list(pool.map(lambda _: request(server, "/api/checkout", body), range(12)))
                self.assertTrue(all(status == 201 and row["quantity"] == 23 for status, row in replies))
                self.assertEqual(sum(not row["replayed"] for _, row in replies), 1)
            with running(db) as server:
                self.assertTrue(request(server, "/api/checkout", body)[1]["replayed"])
                self.assertEqual(request(server, "/api/checkout", {**body, "quantity": 3})[0], 409)
                self.assertEqual(request(server, "/api/snapshot")[1], {"quantity": 23, "version": 2})

    def test_checkout_stock_check_across_database_connections(self):
        with TemporaryDirectory() as directory:
            db = Path(directory) / "state.db"
            with running(db) as left, running(db) as right, ThreadPoolExecutor(max_workers=2) as pool:
                request(left, "/api/publish", {"expected_version": 1, "quantity": 1})
                calls = [pool.submit(request, server, "/api/checkout",
                                     {"key": key, "quantity": 1})
                         for server, key in ((left, "left"), (right, "right"))]
                self.assertEqual(sorted(f.result()[0] for f in calls), [201, 409])
                self.assertEqual(request(right, "/api/snapshot")[1], {"quantity": 0, "version": 3})

    def test_competing_version_writes_and_observability(self):
        with running(":memory:") as server, ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(lambda quantity: request(server, "/api/publish",
                                {"expected_version": 1, "quantity": quantity}), (20, 30)))
            self.assertEqual(sorted(status for status, _ in results), [200, 409])
            self.assertEqual(request(server, "/api/snapshot")[1]["version"], 2)
            events = request(server, "/api/outcomes")[1]["events"]
            self.assertEqual([event["outcome"] for event in events], ["version_conflict", "published"])

    def test_out_of_stock_and_bounds(self):
        with running(":memory:") as server:
            self.assertEqual(request(server, "/api/publish", {"expected_version": 1, "quantity": 1})[0], 200)
            self.assertEqual(request(server, "/api/checkout", {"key": "low", "quantity": 2})[0], 409)
            self.assertTrue(request(server, "/api/checkout", {"key": "low", "quantity": 2})[1]["replayed"])
            self.assertEqual(request(server, "/api/checkout", {"key": "x" * 1100, "quantity": 1})[0], 413)
            self.assertEqual(request(server, "/api/checkout", {"key": "bad", "quantity": True})[0], 400)
            self.assertEqual(request(server, "/api/snapshot")[1]["quantity"], 1)

    def test_same_origin_and_real_benchmark(self):
        with running(":memory:") as server:
            self.assertEqual(request(server, "/", headers={"Host": "example.test"})[0], 403)
            self.assertEqual(request(server, "/api/publish", {}, {"Origin": "https://example.test"})[0], 403)
            self.assertIn(b"Scheduling under pressure", request(server, "/")[1])
            self.assertEqual(request(server, "/app.js")[0], 200)
            self.assertEqual(request(server, "/figures/flash.svg")[0], 200)
            rows = request(server, "/api/benchmarks")[1]["rows"]
            flash = next(r for r in rows if (r["scenario"], r["comparator"], r["category"], r["metric"])
                         == ("flash", "predictive", "0", "p99_ms"))
            self.assertEqual(float(flash["psis"]), 3300)



