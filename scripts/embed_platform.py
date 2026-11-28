"""Publish verified matched results into the local static console."""
import argparse
import csv
import json
from pathlib import Path
from statistics import median


def read(path):
    with path.open(encoding="utf-8",newline="") as file:
        return list(csv.DictReader(file))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input",type=Path,default=Path("results/platform-verified"))
    args=parser.parse_args()
    pairs=read(args.input/"paired.csv")
    events=read(args.input/"requests.csv")
    cases={}
    for padded,rate in dict.fromkeys((r["padded"],r["rate"]) for r in pairs):
        label=("Injected service delays" if padded=="True" else "Unpadded")+f" · {rate} req/s"
        selected=[r for r in pairs if r["padded"]==padded and r["rate"]==rate]
        values={(r["policy"],r["metric"]):r for r in selected}
        policies=[]
        for name in dict.fromkeys(r["policy"] for r in selected):
            def get(key):
                return values.get((name,key),{})
            def value(key):
                metric=get(key).get("value")
                return float(metric) if metric is not None else None
            pair=get("critical_ontime")
            policies.append(dict(policy=name,critical=value("critical_ontime"),
                                 background=value("background_ontime"),p95=value("critical_p95_ms"),
                                 confirm=value("confirm_wait_p95_ms"),delta=float(pair["delta"]),
                                 ci=[float(pair["low95"]),float(pair["high95"])]))
        fields=("reserve_wait_ms","reserve_service_ms","confirm_wait_ms","confirm_service_ms")
        samples=[r for r in events if r["padded"]==padded and r["rate"]==rate and r["policy"]=="gated"
                 and all(r.get(k) for k in fields)]
        trace=None
        if samples:
            midpoint=median(float(r["elapsed_ms"]) for r in samples)
            row=min(samples,key=lambda r:abs(float(r["elapsed_ms"])-midpoint))
            trace=dict(id=row["trace_id"],labels=["Reserve wait","Reserve work","Confirm wait","Confirm work"],
                       values=[float(row[k]) for k in fields])
        cases[padded+rate]=dict(label=label, policies=policies, trace=trace,
                                repeats=len({r["repeat"] for r in events
                                             if r["padded"]==padded and r["rate"]==rate}))
    html=Path("demo/static/index.html")
    marker='<script type="application/json" id="platform-evidence-data">'
    before,sep,after=html.read_text(encoding="utf-8").partition(marker)
    _,closing,rest=after.partition("</script>")
    if not sep or not closing:
        raise ValueError("missing platform result element")
    payload=json.dumps({"cases":cases},separators=(",",":"),allow_nan=False)
    html.write_text(before+sep+payload+closing+rest,encoding="utf-8")


if __name__=="__main__":
    main()

