import unittest
from test_demo import request, running


class SimulationAPI(unittest.TestCase):
    def test_deterministic_matched_comparison(self):
        with running(":memory:") as server:
            options = {"scenario": "flash", "left": "psis", "right": "edf", "seed": 101, "slots": 150}
            status, result = request(server, "/api/simulate", options)
            self.assertEqual(status, 200)
            self.assertEqual(result, request(server, "/api/simulate", options)[1])
            rows = result["rows"]
            self.assertEqual(len(rows), 6)
            for category in range(3):
                left, right = [r for r in rows if r["category"] == category]
                self.assertEqual(left["offered"], right["offered"])
            for patch in ({"slots": 10000}, {"scenario": "unknown"}, {"right": "psis"}, {"seed": True}):
                self.assertEqual(request(server, "/api/simulate", {**options, **patch})[0], 400)
            server.simulations.worker.acquire()
            try:
                self.assertEqual(request(server, "/api/simulate", options)[0], 429)
            finally:
                server.simulations.worker.release()


    def test_environment_cap_and_matched_timeline(self):
        with running(":memory:") as server:
            base = {"scenario": "flash", "left": "psis", "right": "fifo", "seed": 101, "slots": 80}
            options = {**base, "environment": "edge", "queue_limit": 32}
            status, result = request(server, "/api/simulate", options)
            self.assertEqual(status, 200)
            self.assertEqual(result, request(server, "/api/simulate", options)[1])
            left, right = (result["timeline"][name] for name in ("psis", "fifo"))
            self.assertEqual(len(left), 12)
            self.assertEqual([r["offered"] for r in left], [r["offered"] for r in right])
            self.assertLessEqual(max(r["queue"] for r in left + right), 32)
            for patch in ({"environment": "unknown"}, {"queue_limit": 0}):
                self.assertEqual(request(server, "/api/simulate", {**options, **patch})[0], 400)
