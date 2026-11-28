"""Separate-process open-loop replay with reused HTTP connections and outcome attribution."""
import argparse
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import csv
from hashlib import sha256
import http.client
import json
from multiprocessing import get_context
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory
from threading import Thread, local
from time import perf_counter, sleep

from iacax.benchmark import bootstrap, quantile, write_csv
from platform_lab.client import Client
from platform_lab.server import LabServer
from platform_lab.store import DurableInventory


class CostedInventory(DurableInventory):
    def reserve(self, *args):
        sleep(.007)
        return super().reserve(*args)

    def confirm(self, *args):
        sleep(.004)
        return super().confirm(*args)

    def snapshot(self):
        sleep(.001)
        return super().snapshot()


def worker(path, policy, padded, reuse, control, stop):
    store = (CostedInventory if padded else DurableInventory)(path)
    try:
        with LabServer(0, store, policy, keepalive=reuse) as server:
            thread = Thread(target=server.serve_forever, kwargs={"poll_interval": .01})
            thread.start()
            try:
                control.send(server.server_port)
                stop.wait(90)
            finally:
                server.shutdown()
                thread.join()
        control.send((store.audit(), dict(server.dispatch.counters)))
    finally:
        store.db.close()
        control.close()


def run(path, policy, rate, seconds, padded, reuse=True):
    ctx = get_context("spawn")
    parent, child = ctx.Pipe(duplex=False)
    stop = ctx.Event()
    proc = ctx.Process(target=worker, args=(path, policy, padded, reuse, child, stop))
    proc.start()
    child.close()
    tls = local()
    clients = []

    def send(index, due, key):
        if not hasattr(tls, "client"):
            tls.client = Client(port)
            clients.append(tls.client)
        started = perf_counter()
        try:
            status, body = tls.client.request("/v1/checkout", {"key":key, "quantity":1}) if key else (
                tls.client.request("/v1/snapshot"))
        except (OSError, ValueError, http.client.HTTPException) as error:
            tls.client.close()
            status, body = 0, {"outcome": type(error).__name__}
        end = perf_counter()
        return dict(index=index, key=key, status=status, result=body["outcome"] if "outcome" in body else "snapshot",
                    replayed=body.get("replayed",False), scheduled_s=due-origin,
                    elapsed_ms=(end-due)*1000, lag_ms=(started-due)*1000,
                    client_http_ms=(end-started)*1000, trace_id=body.get("trace_id",""),
                    handler_ms=body.get("handler_ms"), **body.get("timing", {}))

    try:
        if not parent.poll(10):
            raise RuntimeError("benchmark server failed to start")
        port = parent.recv()
        with ThreadPoolExecutor(max_workers=16) as pool:
            origin = perf_counter()
            futures = []
            for i in range(rate*seconds):
                due = origin+i/rate
                delay = due-perf_counter()
                if delay > 0:
                    sleep(delay)
                key = None if i%4 == 0 else f"r-{i-1 if i%20==6 else i}"
                futures.append(pool.submit(send, i, due, key))
            rows = [future.result() for future in futures]
        for client in clients:
            client.close()
        stop.set()
        if not parent.poll(12):
            raise RuntimeError("audit timed out")
        stock, counters = parent.recv()
    finally:
        stop.set()
        proc.join(4)
        if proc.is_alive():
            proc.terminate()
            proc.join(4)
        parent.close()

    checks = Counter(r["key"] for r in rows if r["status"] == 201 and not r["replayed"])
    seen = {}
    for row in rows:
        key = row["key"]
        if row["status"] == 201:
            finish = row["scheduled_s"]*1000+row["elapsed_ms"]
            seen[key] = min(finish, seen.get(key, finish))
    originals = {r["key"]: r for r in rows if r["key"] and r["index"] % 20 != 6}
    critical_times = [end-originals[key]["scheduled_s"]*1000 for key,end in seen.items()]
    bg = [r for r in rows if not r["key"]]
    assert max(checks.values(),default=0) <= 1
    assert stock["pending"] == 0 and stock["reserved_quantity"] == stock["unique_reservations"]
    assert len(seen) <= stock["unique_reservations"] <= len(originals)
    metric = dict(policy=policy, rate=rate, seconds=seconds, padded=padded, reuse=reuse, offered=len(rows),
        client_started=len(rows), http_replied=sum(r["status"]>0 for r in rows), admitted=counters.get("offered",0)-counters.get("rejected",0),
        rejected=counters.get("rejected",0), client_errors=sum(r["status"]==0 for r in rows),
        initial_critical=len(originals), completed_critical=len(seen),
        critical_ontime=sum(x<=140 for x in critical_times)/len(originals),
        background_ontime=sum(r["status"]==200 and r["elapsed_ms"]<=180 for r in bg)/len(bg),
        critical_p95_ms=quantile(critical_times,.95),
        client_lag_p95_ms=quantile([r["lag_ms"] for r in rows],.95),
        paired_promotions=counters.get("paired_promotions",0),
        shadow_opportunities=counters.get("pair_opportunities",0),
        unique_reservations=stock["unique_reservations"])
    for field in ("handler_ms","client_http_ms","reserve_wait_ms","confirm_wait_ms"):
        metric[field.removesuffix("_ms")+"_p95_ms"] = quantile(
            [r[field] for r in rows if r.get(field) is not None], .95)
    return metric, rows


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seconds", type=int, choices=range(1,21), default=3)
    parser.add_argument("--soak", action="store_true", help="Use unpadded 300, 550 req/s only")
    args=parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    cases = [(False,300),(False,550)] if args.soak else [(False,120),(False,550),(True,115),(True,170)]
    names = ("psis","gated") if args.soak else ("fifo","edf","psis","gated")
    repeats = 2 if args.soak else 3
    frozen = dict(cases=cases,policies=names,repeats=repeats,seconds=args.seconds,reuse=True,
                  source_sha256={p.as_posix():sha256(p.read_bytes()).hexdigest()
                    for p in (*sorted(Path("platform_lab").glob("*.py")),
                              *sorted(Path("staged").glob("*.py")),Path("iacax/policy.py"))})
    (args.out/"config.json").write_text(json.dumps(frozen,indent=2),encoding="utf-8")
    summary, events = [], []
    with TemporaryDirectory() as temp:
        for padded,rate in cases:
            for repeat in range(repeats):
                offset = repeat % len(names)
                order = names[offset:]+names[:offset]
                for name in order:
                    row, trace = run(Path(temp)/f"{padded}-{rate}-{repeat}-{name}.db",name,rate,args.seconds,padded)
                    summary.append({**row,"repeat":repeat})
                    events.extend(dict(policy=name,rate=rate,padded=padded,repeat=repeat,**r) for r in trace)
            print("Completed",padded,rate,flush=True)
        if not args.soak:
            for repeat in range(repeats):
                row,_=run(Path(temp)/f"close-{repeat}.db","psis",550,args.seconds,False,reuse=False)
                summary.append({**row,"repeat":repeat})
    write_csv(args.out/"runs.csv",summary)
    keys=list(dict.fromkeys(k for row in events for k in row))
    with (args.out/"requests.csv").open("w",encoding="utf-8",newline="") as out:
        writer=csv.DictWriter(out,fieldnames=keys)
        writer.writeheader()
        writer.writerows(events)
    pairs=[]
    for padded,rate in cases:
        series=[row for row in summary if row["padded"]==padded and row["rate"]==rate and row["reuse"]]
        for policy in names:
            for key in ("critical_ontime","background_ontime","critical_p95_ms","confirm_wait_p95_ms"):
                candidate={r["repeat"]:r[key] for r in series if r["policy"]==policy and r[key] is not None}
                base={r["repeat"]:r[key] for r in series if r["policy"]=="psis" and r[key] is not None}
                joined=[(candidate[k],base[k]) for k in sorted(candidate.keys() & base.keys())]
                if joined:
                    diff=[a-b for a,b in joined]
                    lo,hi=bootstrap(diff)
                    pairs.append(dict(padded=padded,rate=rate,policy=policy,metric=key,value=mean(a for a,_ in joined),
                                      psis=mean(b for _,b in joined),delta=mean(diff),low95=lo,high95=hi))
    write_csv(args.out/"paired.csv",pairs)


if __name__ == "__main__":
    main()


