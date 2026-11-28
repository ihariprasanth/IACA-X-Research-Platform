"""Bounded loopback-only load check against an isolated in-memory demonstration."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from http.client import HTTPConnection
import json
from pathlib import Path
from threading import Thread
from time import perf_counter

from demo.server import Server, State
from iacax.benchmark import quantile


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, default=Path("results/local-demo-load.json"))
    args = parser.parse_args()
    if args.out.exists():
        parser.error("choose a new output file")
    state = State(":memory:")
    try:
        with Server(0, state) as server, ThreadPoolExecutor(max_workers=4) as pool:
            thread = Thread(target=server.serve_forever, kwargs={"poll_interval": .05})
            thread.start()

            def send(index):
                start = perf_counter()
                with closing(HTTPConnection("127.0.0.1", server.server_port, timeout=4)) as http:
                    if index % 3 == 0:
                        body = json.dumps({"key": "same-receipt", "quantity": 1})
                        http.request("POST", "/api/checkout", body, {"Content-Type": "application/json"})
                    else:
                        http.request("GET", "/api/snapshot" if index % 3 == 1 else "/api/outcomes")
                    response = http.getresponse()
                    data = json.loads(response.read())
                    return response.status, (perf_counter() - start) * 1000, data

            try:
                start = perf_counter()
                runs = list(pool.map(send, range(120)))
                duration = perf_counter() - start
                statuses = Counter(status for status, _, _ in runs)
                outcomes = [data for status, _, data in runs if status == 201]
                assert statuses == {200: 80, 201: 40}
                assert sum(not row["replayed"] for row in outcomes) == 1
                assert state.read("/api/snapshot") == {"quantity": 24, "version": 2}
                result = {"requests": len(runs), "workers": 4, "statuses": statuses,
                          "elapsed_s": duration, "requests_per_s": len(runs) / duration,
                          "p95_ms": quantile([ms for _, ms, _ in runs], .95),
                          "commits": 1, "replays": 39, "bind": "127.0.0.1"}
                args.out.parent.mkdir(parents=True, exist_ok=True)
                with args.out.open("x", encoding="utf-8") as file:
                    json.dump(result, file, indent=2)
                print(json.dumps(result, indent=2))
            finally:
                server.shutdown()
                thread.join()
    finally:
        state.db.close()


if __name__ == "__main__":
    main()



