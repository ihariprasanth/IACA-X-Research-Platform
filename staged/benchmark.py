"""Open-loop, on-disk SQLite staged benchmark. All traffic targets an ephemeral loopback port."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import csv
from hashlib import sha256
from http.client import HTTPConnection
import json
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory
from threading import Thread
from time import perf_counter, sleep

from iacax.benchmark import bootstrap, quantile, write_csv
from staged.dispatch import (BACKGROUND_DEADLINE_MS, BATCH, END_DEADLINE_MS, POLICIES,
                             PROMOTION_WINDOW_MS, QUEUE_LIMIT, TICK)
from staged.server import Server
from staged.store import Inventory


RATES = (60, 300, 550, 900)
REPEATS = 3
DURATION = 3
CLIENT_WORKERS = 28
CRITICAL_FLOOR = .95
BACKGROUND_FLOOR = .90
TRACE_FIELDS = ("order", "key", "kind", "http_status", "outcome", "replayed", "offered_to_reply_ms",
                "http_ms", "client_start_lag_ms", "reserve_wait_ms", "reserve_service_ms",
                "confirm_wait_ms", "confirm_service_ms", "server_ms", "queue_ms")


def offers(rate):
    for index in range(rate*DURATION):
        key = f"op-{index:05}"
        if index % 4 == 0:
            yield index, None, "background"
        elif index % 20 == 6:
            yield index, f"op-{index-1:05}", "duplicate"
        else:
            yield index, key, "critical"


def call(port, origin, rate, offer):
    index, key, kind = offer
    due = origin + index / rate
    start = perf_counter()
    status = 0
    payload = {"outcome": "transport_error"}
    try:
        with closing(HTTPConnection("127.0.0.1", port, timeout=2.5)) as client:
            if key:
                client.request("POST", "/api/staged/checkout", json.dumps({"key":key, "quantity":1}),
                               {"Content-Type": "application/json"})
            else:
                client.request("GET", "/api/staged/snapshot")
            reply = client.getresponse()
            status = reply.status
            payload = json.loads(reply.read())
    except (OSError, ValueError):
        pass
    end = perf_counter()
    timing = payload.get("timing", {})
    row = dict(order=index, key=key, kind=kind, http_status=status, outcome=payload.get("outcome", ""),
               replayed=bool(payload.get("replayed")), offered_to_reply_ms=(end-due)*1000,
               http_ms=(end-start)*1000, client_start_lag_ms=(start-due)*1000,
               queue_ms=payload.get("queue_ms"))
    return {field: row.get(field, timing.get(field)) for field in TRACE_FIELDS}


def exercise(path, rate, name, *, eager=True):
    state = Inventory(path)
    try:
        with Server(0, state, name, eager=eager) as server, ThreadPoolExecutor(max_workers=CLIENT_WORKERS) as pool:
            thread = Thread(target=server.serve_forever, kwargs={"poll_interval": .02})
            thread.start()
            plan = list(offers(rate))
            futures = []
            origin = perf_counter()
            try:
                for offer in plan:
                    delay = origin + offer[0]/rate - perf_counter()
                    if delay > 0:
                        sleep(delay)
                    futures.append(pool.submit(call, server.server_port, origin, rate, offer))
                trace = [future.result() for future in futures]
                elapsed = perf_counter()-origin
            finally:
                server.shutdown()
                thread.join()
        ledger = state.audit()
        counters = server.dispatch.counters
    finally:
        state.db.close()

    critical = [row for row in trace if row["kind"] == "critical"]
    background = [row for row in trace if row["kind"] == "background"]
    duplicate = [row for row in trace if row["kind"] == "duplicate"]
    earliest = {}
    actual_exec = []
    for row in trace:
        if row["http_status"] != 201:
            continue
        key = row["key"]
        finish = row["order"]/rate*1000 + row["offered_to_reply_ms"]
        earliest[key] = min(finish, earliest.get(key, finish))
        if not row["replayed"]:
            actual_exec.append(row)
    assert len({row["key"] for row in actual_exec}) == len(actual_exec)
    assert ledger["pending"] == 0
    assert ledger["unique_reservations"] == ledger["reserved_quantity"]
    assert len(earliest) <= ledger["unique_reservations"] <= len(critical)
    ontime = sum(row["key"] in earliest and earliest[row["key"]]-row["order"]/rate*1000
                 <= END_DEADLINE_MS for row in critical)
    elapsed_p95 = [earliest[row["key"]]-row["order"]/rate*1000
                   for row in critical if row["key"] in earliest]
    bg_success = [row for row in background if row["http_status"] == 200]
    measures = dict(rate=rate, policy=name, offered_requests=len(trace), offered_critical=len(critical),
                    offered_background=len(background), elapsed_s=elapsed,
                    critical_complete=len(earliest)/len(critical), critical_ontime=ontime/len(critical),
                    critical_p50_ms=quantile(elapsed_p95, .50), critical_p95_ms=quantile(elapsed_p95, .95),
                    background_complete=len(bg_success)/len(background),
                    background_ontime=sum(row["offered_to_reply_ms"]<=BACKGROUND_DEADLINE_MS
                                          for row in bg_success)/len(background),
                    background_p95_ms=quantile([row["offered_to_reply_ms"] for row in bg_success], .95),
                    successful_on_time_per_s=ontime/DURATION,
                    transport_errors=sum(row["http_status"] == 0 for row in trace),
                    service_503=sum(row["http_status"] == 503 for row in trace),
                    pace_p95_ms=quantile([row["client_start_lag_ms"] for row in trace], .95),
                    duplicate_offers=len(duplicate),
                    successful_duplicate_replays=sum(row["http_status"] == 201 and row["replayed"]
                                                     for row in duplicate),
                    wire_requests_per_s=len(trace)/elapsed,
                    rank_us_tick=counters["rank_ns"]/max(counters["ticks"],1)/1000,
                    peak_jobs=counters["peak_jobs"], promotions=counters["promotions"], **ledger)
    for field in ("reserve_wait_ms", "reserve_service_ms", "confirm_wait_ms", "confirm_service_ms"):
        measures[field.removesuffix("_ms") + "_p95_ms"] = quantile(
            [row[field] for row in actual_exec if row[field] is not None], .95)
    return measures, trace


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    sources = [*Path("staged").glob("*.py"), Path("demo/server.py"), Path("iacax/policy.py"),
               Path("iacax/model.py"), Path("iacax/benchmark.py")]
    config = dict(rates=RATES, duration_s=DURATION, repeats=REPEATS, policies=POLICIES,
                  batching="early-ready", sqlite_journal="WAL", sqlite_sync="FULL",
                  clients=CLIENT_WORKERS, queue_limit=QUEUE_LIMIT, batch=BATCH, tick_s=TICK,
                  critical_deadline_ms=END_DEADLINE_MS, background_deadline_ms=BACKGROUND_DEADLINE_MS,
                  promotion_window_ms=PROMOTION_WINDOW_MS,
                  critical_floor=CRITICAL_FLOOR, background_floor=BACKGROUND_FLOOR,
                  source_sha256={p.as_posix(): sha256(p.read_bytes()).hexdigest() for p in sources})
    (args.out/"frozen_config.json").write_text(json.dumps(config, indent=2), encoding="utf-8")
    started = perf_counter()
    rows = []
    event_path = args.out/"requests.csv"
    with TemporaryDirectory(prefix="iacax-staged-") as directory, event_path.open(
        "w", encoding="utf-8", newline=""
    ) as events:
        writer = csv.DictWriter(events, fieldnames=["rate", "policy", "repeat", *TRACE_FIELDS])
        writer.writeheader()
        for rate in RATES:
            for repeat in range(REPEATS):
                for index in range(len(POLICIES)):
                    name = POLICIES[(index+repeat) % len(POLICIES)]
                    row, trace = exercise(Path(directory)/f"{rate}-{repeat}-{name}.db", rate, name)
                    rows.append({**row, "repeat": repeat})
                    writer.writerows(dict(rate=rate, policy=name, repeat=repeat, **event) for event in trace)
                    print(rate, repeat, name, round(row["critical_ontime"],3), flush=True)
    write_csv(args.out/"runs.csv", rows)
    grouped = {}
    for rate in RATES:
        grouped[str(rate)] = {}
        baseline = {row["repeat"]: row for row in rows if row["rate"] == rate and row["policy"] == "psis"}
        for name in POLICIES:
            matches = [r for r in rows if r["rate"] == rate and r["policy"] == name]
            means = {key: mean(r[key] for r in matches if r[key] is not None)
                     for key in matches[0] if key not in {"rate", "policy", "repeat"}
                     and any(r[key] is not None for r in matches)}
            paired = [r["critical_ontime"]-baseline[r["repeat"]]["critical_ontime"] for r in matches]
            grouped[str(rate)][name] = dict(**means, ontime_delta_ci95=bootstrap(paired),
                                           all_repeats_pass=all(r["critical_ontime"] >= CRITICAL_FLOOR
                                                                and r["background_ontime"] >= BACKGROUND_FLOOR
                                                                for r in matches))
    result = dict(elapsed_s=perf_counter()-started, audited_runs=len(rows),
                  total_requests=sum(r["offered_requests"] for r in rows), rates=grouped)
    (args.out/"summary.json").write_text(json.dumps(result, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()



