"""Frozen paired deadline recovery screen. Run from workspace root."""
import argparse
from dataclasses import replace
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean
from time import perf_counter

from experiments.recovery import Recovery
from experiments.recovery_engine import simulate
from iacax.benchmark import audit, bootstrap, summarize, write_csv
from iacax.model import Request
from iacax.policy import Policy
from iacax.workload import TRANSACTION, generate


CASES = {"cpu_only": [11, 12000], "wire_only": [32, 2100], "mixed": [13, 2350]}
VARIANTS = {
    "recovery": {}, "no_prediction": {"prediction": False},
    "no_bottleneck_actions": {"bottleneck_actions": False},
    "no_recovery_score": {"recovery_score": False},
}
SEEDS = tuple(range(901, 911))
SLOTS = 330


def workload(case, seed):
    cpu, wire = CASES[case]
    trace = generate("shift", seed, SLOTS)
    requests = list(trace.requests)
    for t in range(40, SLOTS-10, 13):
        tenant = f"tenant-{(t + seed) % 8}"
        client = tenant.replace("tenant", "client")
        # Dedicated chain avoids a dropped predecessor invalidating unrelated traffic.
        for version, offset in ((1, 0), (2, 1)):
            rid = f"chain-{t:04d}-{version}"
            intent = replace(TRANSACTION, latency=8 if version == 1 else 5)
            requests.append(Request(rid, tenant, client, f"chain-{t}", intent,
                                    t+offset, t+offset, 540, 4, version, version-1, rid))
    return replace(trace, requests=tuple(requests),
                   slots=tuple(replace(slot, cpu=cpu, bandwidth=wire) for slot in trace.slots))


def policies(params):
    yield "psis", Policy("psis", **params)
    yield "edf", Policy("edf")
    matched = Policy("edf")
    matched.represent = True
    yield "edf_transformed", matched
    for name, flags in VARIANTS.items():
        yield name, Recovery(**params, **flags)


def metrics(rows, comparator, treatment, category, field):
    pairs = {}
    for row in rows:
        if row["category"] == category and row["policy"] in (treatment, comparator):
            pairs.setdefault(row["seed"], {})[row["policy"]] = row[field]
    values = [(pair[treatment], pair[comparator]) for pair in pairs.values()
              if pair.get(treatment) is not None and pair.get(comparator) is not None]
    if not values:
        return None
    delta = [a-b for a, b in values]
    return {"treatment": mean(a for a, _ in values), "comparator": mean(b for _, b in values),
            "paired_delta": mean(delta), "ci95": bootstrap(delta), "seeds": len(values),
            "wins": sum(x > 0 for x in delta), "ties": sum(x == 0 for x in delta),
            "losses": sum(x < 0 for x in delta)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    source = Path("results/research/config.json")
    params = json.loads(source.read_text(encoding="utf-8"))["tuned_parameters"]["psis"]
    config = dict(cases=CASES, holdout_seeds=SEEDS, development_seeds=[899],
                  offered_slots=SLOTS, horizon=4, max_candidates_per_action=2,
                  psis_parameters=params, variants=VARIANTS,
                  primary_comparator="psis",
                  min_critical_ontime_gain=.01, max_optional_completion_loss=.01,
                  source_sha256={p.as_posix(): sha256(p.read_bytes()).hexdigest()
                                 for p in (source, *sorted(Path("experiments").glob("recovery*.py")),
                                           *sorted(Path("iacax").glob("*.py")))})
    (args.out / "frozen_config.json").write_text(json.dumps(config, indent=2), encoding="utf-8")
    start = perf_counter()
    all_rows, comparisons = [], {}
    for case in CASES:
        case_rows = []
        for seed in SEEDS:
            trace = workload(case, seed)
            for name, policy in policies(params):
                run = simulate(trace, policy)
                audit(trace, run)
                wire_deltas = sum(action == "sent" and reason == "delta"
                                  for _, _, action, reason, _, _ in run.audit)
                for row in summarize(trace, run, dict(scenario=case, seed=seed, policy=name), False):
                    stats = getattr(policy, "stats", {})
                    row.update(on_time_fraction=1-row["misses"]/row["offered"],
                               planning_and_rank_us_per_slot=run.overhead_ns/len(trace.slots)/1000,
                               actual_delta_sends=wire_deltas,
                               scored_slots=stats.get("scored_slots", 0),
                               delta_plans=stats.get("delta", 0), defer_plans=stats.get("defer", 0),
                               predecessor_plans=stats.get("predecessor", 0))
                    case_rows.append(row)
        all_rows.extend(case_rows)
        measures = ((0, "on_time_fraction"), (0, "p99_ms"), (2, "useful_fraction"),
                    (1, "aoi_p95_ms"), (0, "jain"), (0, "planning_and_rank_us_per_slot"))
        comparisons[case] = {}
        for opponent in ("psis", "edf", "edf_transformed", *tuple(VARIANTS)[1:]):
            result = {metric: metrics(case_rows, opponent, "recovery", category, metric)
                      for category, metric in measures}
            primary, optional = result["on_time_fraction"], result["useful_fraction"]
            result["passes_point_targets"] = (
                primary["paired_delta"] >= .01 and optional["paired_delta"] >= -.01
            )
            comparisons[case][opponent] = result
        print(case, "versus PSIS:", comparisons[case]["psis"]["on_time_fraction"], flush=True)
    write_csv(args.out / "per_seed.csv", all_rows)
    seeds = len(SEEDS)
    summary = dict(comparisons=comparisons, audited_runs=len(CASES)*seeds*7,
                   audit_failures=0, duration_s=perf_counter()-start)
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()


