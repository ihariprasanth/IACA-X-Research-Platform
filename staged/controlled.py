"""Explicitly costed staged localhost experiment with real SQLite and synthetic service delay."""
import argparse
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean
from tempfile import TemporaryDirectory
from time import perf_counter, sleep
from unittest.mock import patch

from iacax.benchmark import bootstrap, write_csv
from staged import benchmark
from staged.store import Inventory


RATES = (60, 115, 170)
DURATION = 4
COST = {"reserve": .007, "confirm": .004, "snapshot": .001}
REPEATS = 3


class CostedInventory(Inventory):
    def reserve(self, key, quantity):
        sleep(COST["reserve"])
        return super().reserve(key, quantity)

    def confirm(self, key, quantity):
        sleep(COST["confirm"])
        return super().confirm(key, quantity)

    def snapshot(self):
        sleep(COST["snapshot"])
        return super().snapshot()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    config = {"rates": RATES, "seconds": DURATION, "repeats": REPEATS,
              "delay_seconds": COST, "policies": benchmark.POLICIES,
              "source_sha256": {p.as_posix(): sha256(p.read_bytes()).hexdigest()
                                for p in (*Path("staged").glob("*.py"),
                                          Path("iacax/policy.py"), Path("iacax/model.py"),
                                          Path("demo/server.py"), Path("iacax/benchmark.py"))}}
    (args.out/"frozen_config.json").write_text(json.dumps(config, indent=2), encoding="utf-8")
    rows = []
    start = perf_counter()
    with (TemporaryDirectory(prefix="iacax-costed-") as directory,
          patch.object(benchmark, "DURATION", DURATION),
          patch.object(benchmark, "Inventory", CostedInventory)):
        for rate in RATES:
            for repeat in range(REPEATS):
                for index in range(len(benchmark.POLICIES)):
                    name = benchmark.POLICIES[(index+repeat) % len(benchmark.POLICIES)]
                    result, _ = benchmark.exercise(Path(directory)/f"{rate}-{repeat}-{name}.sqlite3",
                                                   rate, name)
                    rows.append({"repeat": repeat, **result})
                    print(rate, repeat, name, round(result["critical_ontime"],3),
                          result["promotions"], flush=True)
    write_csv(args.out/"runs.csv", rows)
    by_rate = defaultdict(dict)
    for rate in RATES:
        reference = {r["repeat"]: r for r in rows if r["rate"] == rate and r["policy"] == "psis"}
        for name in benchmark.POLICIES:
            match = [r for r in rows if r["rate"] == rate and r["policy"] == name]
            means = {key: mean(r[key] for r in match if r[key] is not None)
                     for key in match[0] if key not in {"rate", "policy", "repeat"}
                     and any(r[key] is not None for r in match)}
            paired = [r["critical_ontime"]-reference[r["repeat"]]["critical_ontime"] for r in match]
            by_rate[rate][name] = {**means, "on_time_change_vs_psis_ci95": bootstrap(paired)}
    result = dict(rates=by_rate, audited_runs=len(rows), total_requests=sum(r["offered_requests"] for r in rows),
                  elapsed_s=perf_counter()-start)
    (args.out/"summary.json").write_text(json.dumps(result, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()

