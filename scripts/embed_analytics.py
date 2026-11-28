"""Refresh the dashboard's compact analytical data from canonical CSV artifacts."""
from collections import defaultdict
import csv
import gzip
import json
from pathlib import Path
from statistics import mean


ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "results/research"
HTML = ROOT / "demo/static/index.html"
START = '<script type="application/json" id="analytics-data">'
METRICS = ("p99_ms", "useful_fraction", "useful_per_s", "aoi_p95_ms", "jain")
FIELDS = ("arrivals_c0", "arrivals_c1", "arrivals_c2", "sent_c0", "sent_c1", "sent_c2",
          "depth", "bytes")
POLICIES = ("fifo", "priority", "fair", "max_min", "edf", "reactive", "adaptive", "predictive", "psis")
WINDOW = 20


def main():
    grouped = defaultdict(list)
    with gzip.open(RESULTS / "metrics.csv.gz", "rt", encoding="utf-8", newline="") as source:
        for row in csv.DictReader(source):
            if row["tenant"] == "*" and row["policy"] in POLICIES:
                grouped[row["scenario"], row["category"], row["policy"]].append(row)
    summary = {}
    for (scenario, category, policy), rows in grouped.items():
        values = [[float(row[key]) for row in rows if row[key] != ""] for key in METRICS]
        summary.setdefault(scenario, {}).setdefault(category, {})[policy] = [
            round(mean(samples), 5) if samples else None for samples in values
        ]
    grouped.clear()
    with gzip.open(RESULTS / "series.csv.gz", "rt", encoding="utf-8", newline="") as source:
        for row in csv.DictReader(source):
            if row["policy"] in ("psis", "edf", "predictive", "reactive"):
                grouped[row["scenario"], row["policy"], int(row["slot"]) // WINDOW].append(row)
    timeline = {}
    for (scenario, policy, _), rows in sorted(grouped.items()):
        arrivals = sum(int(row[key]) for row in rows for key in FIELDS[:3])
        sends = sum(int(row[key]) for row in rows for key in FIELDS[3:6])
        wire = sum(int(row["bytes"]) for row in rows)
        seconds = len(rows) / 10
        depth = round(mean(int(row["depth"]) for row in rows), 2)
        timeline.setdefault(scenario, {}).setdefault(policy, []).append(
            [round(arrivals/seconds, 2), round(sends/seconds, 2), depth, round(wire/seconds, 2)]
        )
    payload = json.dumps({"summary": summary, "timeline": timeline, "windowSeconds": WINDOW/10,
                          "seed": 101}, separators=(",", ":"), allow_nan=False)
    html = HTML.read_text(encoding="utf-8")
    before, _, suffix = html.partition(START)
    if not suffix:
        raise ValueError("Missing analytics data element")
    _, _, after = suffix.partition("</script>")
    HTML.write_text(before + START + payload + "</script>" + after, encoding="utf-8")


if __name__ == "__main__":
    main()

