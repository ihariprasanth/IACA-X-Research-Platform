"""Convert one measured benchmark request to a local Chrome/Perfetto trace file."""
import argparse
import csv
import json
from pathlib import Path


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace_id")
    parser.add_argument("--out",type=Path,required=True)
    args=parser.parse_args()
    with Path("results/platform-verified/requests.csv").open(encoding="utf-8",newline="") as file:
        row=next((r for r in csv.DictReader(file) if r["trace_id"]==args.trace_id),None)
    if not row:
        parser.error("trace not found")
    events=[]
    position=0.
    for field in ("reserve_wait_ms","reserve_service_ms","confirm_wait_ms","confirm_service_ms"):
        if not row[field]:
            continue
        duration=float(row[field])*1000
        events.append(dict(name=field,ph="X",pid=1,tid=1,ts=position,dur=duration))
        position += duration
    with args.out.open("x",encoding="utf-8") as file:
        json.dump({"traceEvents":events,"displayTimeUnit":"ms",
                   "metadata":{"trace_id":args.trace_id,"origin":"reservation admission, relative microseconds"}},
                  file,indent=2)


if __name__=="__main__":
    main()

