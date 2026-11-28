"""Factorial worker, slow-consumer and variable-bandwidth synthetic screen."""
import argparse
from dataclasses import replace
from hashlib import sha256
from itertools import product
import json
from pathlib import Path
from random import Random
from statistics import mean
from time import perf_counter

from experiments.worker_engine import simulate
from iacax.benchmark import audit, pairs, summarize, write_csv
from iacax.policy import Policy
from iacax.workload import generate


SEEDS = range(801, 806)
POLICIES = ("edf", "predictive", "psis")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    start = perf_counter()
    source = Path("results/research/config.json")
    tuned = json.loads(source.read_text(encoding="utf-8"))["tuned_parameters"]
    rows = []
    for seed in SEEDS:
        base = generate("shift", seed, 600)
        rng = Random(15000 + seed)
        bandwidth = [rng.choice((.35, .65, 1, 1.15)) for _ in base.slots]
        for workers, slow, variable in product((1, 4), (False, True), (False, True)):
            slots = tuple(replace(slot, bandwidth=int(slot.bandwidth * bandwidth[t]) if variable
                                  else slot.bandwidth,
                                  slow=frozenset({"client-0", "client-1"})
                                  if slow and 10 <= t % 40 < 26 else frozenset())
                          for t, slot in enumerate(base.slots))
            trace = replace(base, slots=slots)
            label = f"w{workers}_slow{int(slow)}_link{int(variable)}"
            for name in POLICIES:
                run = simulate(trace, Policy(name, **tuned.get(name, {})), workers)
                audit(trace, run)
                rows.extend(summarize(trace, run, dict(scenario=label, seed=seed, policy=name), True))
    write_csv(args.out / "metrics.csv", rows)
    paired = list(pairs(rows))
    write_csv(args.out / "paired.csv", paired)
    manifest = dict(seeds=list(SEEDS), policies=POLICIES, runs=120, offered_slots=600,
                    elapsed_s=perf_counter()-start, workload="shift", workers=[1, 4],
                    source_sha256={p.as_posix(): sha256(p.read_bytes()).hexdigest()
                                   for p in (source, Path("experiments/worker_engine.py"),
                                             Path("experiments/resource_screen.py"),
                                             *sorted(Path("iacax").glob("*.py")))})
    (args.out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    for scenario in ("w1_slow0_link0", "w4_slow1_link1"):
        for row in paired:
            if row["scenario"] == scenario and row["comparator"] == "predictive" and (
                (row["category"], row["metric"]) in {(0,"p99_ms"), (0,"useful_fraction"),
                                                       (1,"aoi_p95_ms"), (1,"jain"),
                                                       (1,"useful_fraction"), (2,"useful_fraction")}
            ):
                print(scenario, row["category"], row["metric"], round(row["psis"], 4),
                      round(row["baseline"], 4))


if __name__ == "__main__":
    main()

