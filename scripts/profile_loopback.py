"""Bounded localhost comparison with real temporary SQLite files and versioned writes."""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Barrier, Thread
from time import perf_counter

from demo.server import Server, State
from iacax.benchmark import quantile, write_csv


class TimedState(State):
    def __init__(self, path):
        super().__init__(path)
        self.times = defaultdict(list)

    def mutate(self, path, body):
        start = perf_counter()
        try:
            return super().mutate(path, body)
        finally:
            self.times[path].append((perf_counter()-start)*1000)

    def read(self, path):
        start = perf_counter()
        try:
            return super().read(path)
        finally:
            self.times[path].append((perf_counter()-start)*1000)


def run(case, policy, repeat):
    with TemporaryDirectory(prefix="iacax-loopback-") as directory:
        state = TimedState(Path(directory) / "sandbox.sqlite3")
        try:
            return exercise(state, case, policy, repeat)
        finally:
            state.db.close()


def exercise(state, case, policy, repeat):
    observed = defaultdict(list)
    with Server(0, state, policy) as server, ThreadPoolExecutor(max_workers=6) as pool:
        serving = Thread(target=server.serve_forever, kwargs={"poll_interval": .02})
        serving.start()
        barrier = Barrier(6, timeout=3) if case == "burst" else None

        def call(offer, concurrent=False):
            label, path, body = offer
            if concurrent:
                barrier.wait()
            start = perf_counter()
            with closing(HTTPConnection("127.0.0.1", server.server_port, timeout=3)) as client:
                if body is None:
                    client.request("GET", path)
                else:
                    client.request("POST", path, json.dumps(body), {"Content-Type": "application/json"})
                response = client.getresponse()
                payload = json.loads(response.read())
            return label, path, response.status, (perf_counter()-start)*1000, payload

        started = perf_counter()
        records = []
        try:
            for wave in range(12):
                version = 1 + wave*3
                replenished = call(("publish", "/api/publish", {"expected_version": version, "quantity": 25}))
                assert replenished[2] == 200
                assert replenished[-1]["version"] == version+1
                records.append(replenished)
                repeated = {"key": f"wave-{wave}-a", "quantity": 1}
                offers = (("checkout", "/api/checkout", repeated),
                          ("checkout", "/api/checkout", repeated),
                          ("checkout", "/api/checkout", {"key": f"wave-{wave}-b", "quantity": 2}),
                          ("stale", "/api/publish", {"expected_version": version, "quantity": 25}),
                          ("snapshot", "/api/snapshot", None), ("outcomes", "/api/outcomes", None))
                responses = (list(pool.map(lambda offer: call(offer, concurrent=True), offers))
                             if barrier else [call(offer) for offer in offers])
                records.extend(responses)
                for label, _, status, _, _ in responses:
                    assert status == {"checkout": 201, "stale": 409, "snapshot": 200, "outcomes": 200}[label]
                receipts = [body for label, _, _, _, body in responses if label == "checkout"]
                assert Counter(body["replayed"] for body in receipts) == {False: 2, True: 1}
            duration = perf_counter()-started
            assert server.scheduler.status()["executed"] == 84
            assert state.stock() == {"quantity": 22, "version": 37}
            assert state.db.execute("SELECT COUNT(*) FROM receipts").fetchone()[0] == 24
            for _, path, _, latency, _ in records:
                observed[path].append(latency)
        finally:
            server.shutdown()
            serving.join()
    return [dict(case=case, policy=policy, repeat=repeat, path=path, requests=len(samples),
                 http_p50_ms=quantile(samples, .50), http_p95_ms=quantile(samples, .95),
                 state_p95_ms=quantile(state.times[path], .95), requests_per_s=len(records)/duration)
            for path, samples in observed.items()]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("choose a new output CSV")
    names = ("fifo", "edf", "psis")
    rows = [row for repeat in range(5) for case in ("serial", "burst")
            for i in range(3) for row in run(case, names[(i+repeat) % 3], repeat)]
    write_csv(args.out, rows)
    print("2,520 localhost requests, 30 SQLite databases, 24 unique receipts per run verified")


if __name__ == "__main__":
    main()

