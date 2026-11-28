"""Representation-matched EDF on a separate, untuned test seed set."""
import argparse
from dataclasses import replace
import json
from pathlib import Path

from iacax.benchmark import audit, pairs, summarize, write_csv
from iacax.engine import simulate
from iacax.policy import Policy
from iacax.workload import generate


class MatchedEDF(Policy):
    def rank(self, request, t, service, debt):
        return request.deadline, request.arrival, request.request_id


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        raise ValueError("choose a new output file")
    config = json.loads(args.config.read_text(encoding="utf-8"))
    parameters = config["tuned_parameters"]
    metrics = []
    for scenario in ("flash", "capacity_loss", "optional_flood", "shift"):
        for seed in range(301, 311):
            trace = generate(scenario, seed, 600)
            trace = replace(trace, slots=tuple(
                replace(slot, bandwidth=slot.bandwidth * 4 // 5) for slot in trace.slots
            ))
            for name, policy in (("psis", Policy("psis", **parameters["psis"])),
                                 ("edf_matched", MatchedEDF("reactive", **parameters["reactive"]))):
                run = simulate(trace, policy)
                audit(trace, run)
                metrics.extend(summarize(trace, run, dict(scenario=scenario, seed=seed, policy=name),
                                         False))
    write_csv(args.out, list(pairs(metrics)))
    print("80 audited holdout-seed runs at 80% wire capacity")


if __name__ == "__main__":
    main()

