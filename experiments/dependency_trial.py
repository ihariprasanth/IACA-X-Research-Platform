"""Held-out dependency-priority screen, separate from canonical benchmark outputs."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from time import perf_counter

from experiments.dependency import DependencyPSIS
from experiments.recovery_engine import simulate
from experiments.recovery_trial import CASES as ORDERED_CASES, SLOTS, metrics, workload
from iacax.benchmark import audit, summarize, write_csv
from iacax.policy import Policy
from iacax.workload import generate


SEEDS = tuple(range(1001, 1011))
DEVELOPMENT_SEED = 991
CASES = (*ORDERED_CASES, "flash", "unstructured_shift", "steady")
OPPONENTS = ("psis", "cheap", "edf", "edf_transformed")


def trace_for(case, seed):
    if case in ORDERED_CASES:
        return workload(case, seed)
    return generate("shift" if case == "unstructured_shift" else case, seed, SLOTS)


def policies(params):
    yield "dependency", DependencyPSIS(**params)
    yield "cheap", DependencyPSIS(scored=False, **params)
    yield "psis", Policy("psis", **params)
    yield "edf", Policy("edf")
    edf = Policy("edf")
    edf.represent = True
    yield "edf_transformed", edf


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    canonical = Path("results/research/config.json")
    params = json.loads(canonical.read_text(encoding="utf-8"))["tuned_parameters"]["psis"]
    sources = (canonical, *sorted(Path("experiments").glob("dependency*.py")),
               *sorted(Path("experiments").glob("recovery*.py")), *sorted(Path("iacax").glob("*.py")))
    config = dict(seeds=SEEDS, development_seed=DEVELOPMENT_SEED, cases=CASES,
                  ordered_capacities=ORDERED_CASES, offered_slots=SLOTS, psis=params,
                  horizon=3, candidates=2, max_promotions_per_slot=1,
                  minimum_critical_ontime_gain=.01, maximum_optional_completion_loss=.01,
                  paired_reference="psis",
                  source_sha256={p.as_posix(): sha256(p.read_bytes()).hexdigest() for p in sources})
    (args.out / "frozen_config.json").write_text(json.dumps(config, indent=2), encoding="utf-8")
    results, all_rows = {}, []
    start = perf_counter()
    for case in CASES:
        rows = []
        for seed in SEEDS:
            trace = trace_for(case, seed)
            for name, policy in policies(params):
                run = simulate(trace, policy)
                audit(trace, run)
                stats = getattr(policy, "stats", {})
                for row in summarize(trace, run, dict(scenario=case, seed=seed, policy=name), False):
                    row.update(on_time_fraction=1-row["misses"]/row["offered"],
                               rank_us_per_slot=run.overhead_ns/len(trace.slots)/1000,
                               scored_slots=stats.get("scored_slots", 0),
                               promotions=stats.get("predecessor", 0))
                    rows.append(row)
        all_rows.extend(rows)
        results[case] = {}
        fields = {"on_time_fraction": (0, "on_time_fraction"), "p99_ms": (0, "p99_ms"),
                  "optional_completion": (2, "useful_fraction"), "snapshot_aoi_ms": (1, "aoi_p95_ms"),
                  "critical_jain": (0, "jain"), "snapshot_jain": (1, "jain"),
                  "rank_us_per_slot": (0, "rank_us_per_slot"),
                  **{f"bytes_c{k}": (k, "bytes") for k in range(3)}}
        for name in OPPONENTS:
            results[case][name] = {label: metrics(rows, name, "dependency", *item)
                                   for label, item in fields.items()}
        results[case]["cheap_vs_psis"] = {label: metrics(rows, "psis", "cheap", *item)
                                         for label, item in fields.items()}
        print(case, "versus PSIS", results[case]["psis"]["on_time_fraction"], flush=True)
    write_csv(args.out / "per_seed.csv", all_rows)
    summary = dict(audited_runs=len(all_rows)//3, audit_violations=0,
                   elapsed_s=perf_counter()-start, comparisons=results)
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()

