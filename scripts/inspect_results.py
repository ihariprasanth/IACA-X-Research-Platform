"""Verify published artifact consistency and print key paired measurements."""
from collections import defaultdict
import csv
import gzip
import hashlib
import json
from pathlib import Path
import statistics as stats
import sys
from xml.etree import ElementTree


def main(directory):
    config = json.loads((directory / "config.json").read_text(encoding="utf-8"))
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["runs"] == len(config["policies"]) * len(config["seeds"]) * len(config["scenarios"])
    for name, digest in manifest["sources"].items():
        path = Path(__file__).resolve().parents[1] / "iacax" / name
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest, name
    groups = defaultdict(list)
    cohorts = {}
    with gzip.open(directory / "metrics.csv.gz", "rt", encoding="utf-8", newline="") as file:
        for row in csv.DictReader(file):
            if row["tenant"] != "*":
                continue
            scenario, seed, category, policy = (row[k] for k in ("scenario", "seed", "category", "policy"))
            offered = int(row["offered"])
            terminal = ("useful", "stale", "conflict", "rejected", "dropped", "coalesced",
                        "timeout", "outstanding")
            assert offered == sum(int(row[k]) for k in terminal), row
            cohort = (scenario, seed, category)
            assert offered == cohorts.setdefault(cohort, offered), cohort
            groups[scenario, category, policy].append(row)
    assert all(len(rows) == len(config["seeds"]) for rows in groups.values())
    assert len(groups) == len(config["scenarios"]) * len(config["policies"]) * 3
    for name in ("time_series.svg", "pareto.svg"):
        ElementTree.parse(directory / name)

    def measure(scenario, category, policy, field):
        return stats.mean(float(row[field]) for row in groups[scenario, str(category), policy] if row[field])

    print(f'{manifest["runs"]} runs in {manifest["duration_s"]:.1f} seconds, artifacts verified')
    for scenario in config["scenarios"]:
        print(scenario)
        for name in ("psis", "priority", "reactive", "predictive", "no_prediction",
                     "no_uncertainty", "no_fairness", "no_freshness", "no_representation"):
            c0 = measure(scenario, 0, name, "p99_ms")
            useful = measure(scenario, 0, name, "useful_fraction")
            mb = sum(measure(scenario, k, name, "bytes") for k in range(3)) / 1e6
            aoi = measure(scenario, 1, name, "aoi_p95_ms")
            fairness = measure(scenario, 0, name, "jain")
            c1 = measure(scenario, 1, name, "useful_fraction")
            print(f"  {name:19} {c0:7.0f} ms {useful:6.1%} {mb:.3f} MB {aoi:5.0f} AoI "
                  f"{fairness:.3f} Jain {c1:.1%} fresh")


if __name__ == "__main__":
    main(Path(sys.argv[1]))

