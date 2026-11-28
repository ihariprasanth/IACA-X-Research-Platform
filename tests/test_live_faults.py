from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import monotonic
import unittest

from test_demo import request, running


def disconnect(server, body):
    payload = json.dumps(body).encode()
    headers = (f"POST /api/checkout HTTP/1.0\r\nHost: 127.0.0.1:{server.server_port}\r\n"
               f"Content-Type: application/json\r\nContent-Length: {len(payload)}\r\n\r\n")
    with closing(socket.create_connection(("127.0.0.1", server.server_port), timeout=2)) as sock:
        sock.sendall(headers.encode() + payload)
        sock.shutdown(socket.SHUT_WR)
        # Close before consuming the response. A retry must use the same receipt key.


class LiveFaults(unittest.TestCase):
    def test_disconnected_response_and_bounded_retry_storm(self):
        with running(":memory:") as server:
            body = {"key": "lost-response", "quantity": 2}
            disconnect(server, body)
            until = monotonic() + 2
            while monotonic() < until:
                entries = request(server, "/api/outcomes")[1]["events"]
                if entries:
                    break
            self.assertEqual(entries[0]["outcome"], "committed")
            with ThreadPoolExecutor(max_workers=4) as pool:
                results = list(pool.map(lambda _: request(server, "/api/checkout", body), range(32)))
            self.assertTrue(all(status == 201 and row["replayed"] for status, row in results))
            self.assertEqual(request(server, "/api/snapshot")[1], {"quantity": 23, "version": 2})

    def test_reopen_after_ungraceful_process_exit(self):
        with TemporaryDirectory() as directory:
            db = Path(directory) / "recovery.db"
            code = ("from demo.server import State; import os,sys; "
                    "state=State(sys.argv[1]); "
                    "assert state.mutate('/api/checkout', {'key':'durable','quantity':3})[0]==201; "
                    "os._exit(9)")
            result = subprocess.run([sys.executable, "-c", code, str(db)], timeout=8)
            self.assertEqual(result.returncode, 9)
            with running(db) as server:
                self.assertEqual(request(server, "/api/snapshot")[1], {"quantity": 22, "version": 2})
                self.assertTrue(request(server, "/api/checkout", {"key": "durable", "quantity": 3})[1]["replayed"])

    def test_checkout_and_compare_and_set_snapshot_are_serializable(self):
        with running(":memory:") as server, ThreadPoolExecutor(max_workers=2) as pool:
            checkout = pool.submit(request, server, "/api/checkout", {"key": "race", "quantity": 1})
            publish = pool.submit(request, server, "/api/publish", {"expected_version": 1, "quantity": 10})
            self.assertEqual(checkout.result()[0], 201)
            status = publish.result()[0]
            current = request(server, "/api/snapshot")[1]
            self.assertIn(status, (200, 409))
            self.assertEqual(current, {"quantity": 9, "version": 3} if status == 200
                             else {"quantity": 24, "version": 2})

