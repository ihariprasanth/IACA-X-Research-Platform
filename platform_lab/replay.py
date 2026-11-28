"""Replay sanitized workload CSV and cross-check the deterministic FIFO compute model."""
import argparse
import csv
from dataclasses import replace
from pathlib import Path

from iacax.benchmark import audit, summarize, write_csv
from iacax.engine import Slot, Trace, simulate
from iacax.model import Intent, Request
from iacax.policy import Policy


def reference(arrivals, capacities):
    """Independent integer-time FIFO fit oracle for single-lane, independent jobs."""
    pending, sent = [], {}
    for time, capacity in enumerate(capacities):
        pending.extend(sorted((item for item in arrivals if item[0] == time),
                              key=lambda item: item[1]))
        waiting = []
        for arrival, key, cost in pending:
            if cost <= capacity:
                sent[key] = time
                capacity -= cost
            else:
                waiting.append((arrival,key,cost))
        pending = waiting
    return sent


def load(path):
    intent = Intent("transactional","must_record",12)
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames != ["slot","cost","bytes","deadline_slots"]:
            raise ValueError("expected only slot,cost,bytes,deadline_slots")
        requests=[]
        for i,row in enumerate(reader):
            t,cost,size,deadline = (int(row[key]) for key in reader.fieldnames)
            if not (i < 10000 and 0 <= t < 1000 and 1 <= cost <= 16 and
                    1 <= size <= 3600 and 1 <= deadline <= 100):
                raise ValueError(f"invalid input row {i+2}")
            rid=f"{i:08d}"
            requests.append(Request(rid,"synthetic","replay","operations",replace(intent,latency=deadline),
                                    t,t,size,cost,key=rid))
    if not requests:
        raise ValueError("empty replay")
    return Trace(tuple(requests), tuple(Slot(16,3600) for _ in range(max(r.arrival for r in requests)+41)),
                 queue_limit=128)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("input", type=Path)
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    if args.out.exists():
        parser.error("choose a fresh output file")
    trace=load(args.input)
    rows=[]
    for name in ("fifo","edf","psis"):
        result=simulate(trace,Policy(name))
        audit(trace,result)
        rows.extend(summarize(trace,result,{"policy":name},False))
    write_csv(args.out,rows)


if __name__=="__main__":
    main()

