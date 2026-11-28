"""Matched bounded loopback replay for live FIFO, EDF and PSIS."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection
import json
from pathlib import Path
from threading import Barrier, Thread
from time import perf_counter

from demo.server import Server, State
from iacax.benchmark import quantile, write_csv


OFFERS = (("/api/checkout", {"key": "matched", "quantity": 1}),
          ("/api/checkout", {"key": "matched", "quantity": 1}),
          ("/api/publish", {"quantity": 25, "expected_version": 999}),
          ("/api/snapshot", None), ("/api/snapshot", None), ("/api/outcomes", None))


def run(policy, repeat):
    state = State(":memory:")
    measures = []
    try:
        with Server(0, state, policy) as server, ThreadPoolExecutor(max_workers=6) as pool:
            thread = Thread(target=server.serve_forever, kwargs={"poll_interval": .02})
            thread.start()
            barrier = Barrier(6, timeout=3)

            def request(offer):
                path, body = offer
                barrier.wait()
                start = perf_counter()
                with closing(HTTPConnection("127.0.0.1", server.server_port, timeout=3)) as http:
                    if body is None:
                        http.request("GET", path)
                    else:
                        http.request("POST", path, json.dumps(body), {"Content-Type": "application/json"})
                    response = http.getresponse()
                    content = json.loads(response.read())
                return path, response.status, (perf_counter()-start)*1000, content

            start = perf_counter()
            try:
                for _ in range(20):
                    measures.extend(pool.map(request, OFFERS))
                duration = perf_counter()-start
                assert Counter(status for _, status, _, _ in measures) == {200: 60, 201: 40, 409: 20}
                assert sum(row.get("replayed") is False for _, _, _, row in measures) == 1
                assert state.read("/api/snapshot") == {"quantity": 24, "version": 2}
                scheduler = server.scheduler.status()
                assert scheduler["executed"] == 120
            finally:
                server.shutdown()
                thread.join()
    finally:
        state.db.close()
    return [dict(policy=policy, repeat=repeat, path=path, requests=len(samples),
                 p50_ms=quantile(samples, .5), p95_ms=quantile(samples, .95),
                 requests_per_s=len(measures)/duration)
            for path in dict(OFFERS)
            if (samples := [ms for p, _, ms, _ in measures if p == path])]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("choose a new output CSV")
    names = ("fifo", "edf", "psis")
    rows = [row for repeat in range(3) for i in range(3)
            for row in run(names[(i+repeat) % 3], repeat)]
    write_csv(args.out, rows)
    print("1,080 HTTP requests across nine runs; status totals and one commit per run verified.")


if __name__ == "__main__":
    main()

