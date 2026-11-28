"""Evaluate forecast selection and missing-forecast fallback on a separate screen."""
import argparse
from pathlib import Path
from time import perf_counter

from iacax.benchmark import audit, summarize, write_csv
from iacax.engine import simulate
from iacax.policy import Policy
from iacax.workload import generate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    rows = []
    start = perf_counter()
    for scenario in ("ramp", "flash", "shift", "capacity_loss"):
        for seed in (201, 202, 203, 204, 205):
            trace = generate(scenario, seed, 400)
            for forecast in ("ewma", "mean", "seasonal", "unavailable"):
                policy = Policy("psis", forecasting=forecast, alpha=.35, threshold=.75)
                result = simulate(trace, policy)
                audit(trace, result)
                rows.extend(summarize(trace, result, dict(scenario=scenario, seed=seed,
                                                          forecast=forecast), False))
    args.out.parent.mkdir(parents=True, exist_ok=True)
    if args.out.exists():
        raise ValueError("choose a new output file")
    write_csv(args.out, rows)
    print(f"{len(rows) // 3} audited synthetic runs in {perf_counter() - start:.2f} s")


if __name__ == "__main__":
    main()

