from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from threading import Thread
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from staged.dispatch import POLICIES
from staged.server import Server
from staged.store import Inventory
from test_demo import request


@contextmanager
def live(inventory, policy):
    with Server(0, inventory, policy) as server:
        thread = Thread(target=server.serve_forever, kwargs={"poll_interval": .025})
        thread.start()
        try:
            yield server
        finally:
            server.shutdown()
            thread.join()


class StagedTests(unittest.TestCase):
    def test_cannot_confirm_before_reserve(self):
        store = Inventory(":memory:", stock=4)
        try:
            self.assertFalse(store.confirm("id", 2))
            self.assertEqual(store.reserve("id", 2), "new")
            self.assertEqual(store.snapshot(), {"available": 2, "pending": 1})
            self.assertFalse(store.confirm("id", 1))
            self.assertTrue(store.confirm("id", 2))
            self.assertFalse(store.confirm("id", 2))
            self.assertEqual(store.audit(), {"stock": 2, "unique_reservations": 1,
                                            "reserved_quantity": 2, "pending": 0})
        finally:
            store.db.close()

    def test_all_policies_preserve_duplicate_and_stage_invariants(self):
        for name in POLICIES:
            with self.subTest(policy=name):
                store = Inventory(":memory:", stock=20)
                try:
                    with live(store, name) as server, ThreadPoolExecutor(max_workers=4) as pool:
                        body = {"quantity": 2, "key": "opaque"}
                        results = list(pool.map(lambda _: request(server, "/api/staged/checkout", body), range(8)))
                        self.assertTrue(all(status == 201 for status, _ in results))
                        first = [payload for _, payload in results if not payload["replayed"]]
                        self.assertEqual(len(first), 1)
                        timing = first[0]["timing"]
                        self.assertAlmostEqual(timing["server_ms"], sum(timing[name] for name in (
                            "reserve_wait_ms", "reserve_service_ms", "confirm_wait_ms", "confirm_service_ms")))
                        self.assertEqual(request(server, "/api/staged/checkout",
                                                 {**body, "quantity": 1})[0], 409)
                        self.assertEqual(request(server, "/api/staged/snapshot")[1]["available"], 18)
                    self.assertEqual(store.audit()["unique_reservations"], 1)
                    self.assertEqual(store.audit()["pending"], 0)
                finally:
                    store.db.close()

    def test_partial_reservation_resumes_after_restart(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "staged.db"
            store = Inventory(path, stock=20)
            self.assertEqual(store.reserve("interrupted", 3), "new")
            store.db.close()
            store = Inventory(path, stock=20)
            try:
                with live(store, "dependency") as server:
                    status, receipt = request(server, "/api/staged/checkout",
                                              {"key": "interrupted", "quantity": 3})
                    self.assertEqual((status, receipt["replayed"]), (201, True))
                    self.assertIsNotNone(receipt["timing"])
                    self.assertEqual(request(server, "/api/staged/snapshot")[1]["available"], 17)
                    self.assertEqual(request(server, "/api/staged/checkout",
                                             {"key": "large", "quantity": 9})[0], 201)
                    self.assertEqual(request(server, "/api/staged/checkout",
                                             {"key": "overflow", "quantity": 9})[0], 409)
                self.assertEqual(store.audit()["pending"], 0)
            finally:
                store.db.close()

