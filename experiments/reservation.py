"""Separate matched flash experiment with a work-conserving critical dispatch prefix."""
import argparse
from hashlib import sha256
import json
from math import floor
from pathlib import Path
from statistics import mean
from time import perf_counter

from iacax.benchmark import audit, bootstrap, pairs, summarize, write_csv
from iacax.engine import simulate
from iacax.policy import Policy
from iacax.workload import generate


FRACTIONS = (.25, .50, .75, 1.0)
VALIDATION = tuple(range(401, 406))
HOLDOUT = tuple(range(501, 511))
OPTIONAL_LIMIT = -.02
SLOTS = 1000


class ReservedPSIS(Policy):
    def __init__(self, slots, fraction, **parameters):
        super().__init__("psis", **parameters)
        self.slots = slots
        self.fraction = fraction

    def prepare(self, queue, capacity):
        self.reserved = set()
        slot = self.slots[self.time]
        if not self.overloaded or slot.disconnected:
            return
        cpu = floor(capacity * self.fraction)
        wire = floor(slot.bandwidth * self.fraction)
        critical = (r for r in queue if r.intent.category == 0 and r.client not in slot.slow)
        for r in sorted(critical, key=lambda r: (r.deadline, r.arrival, r.request_id)):
            if r.cost <= cpu and r.size <= wire:
                self.reserved.add(r.request_id)
                cpu -= r.cost
                wire -= r.size

    def rank(self, r, t, service, debt):
        if r.request_id in self.reserved:
            return 0, r.deadline, r.arrival, r.request_id
        return 1, *super().rank(r, t, service, debt)


def trial(seeds, fractions, parameters):
    rows = []
    for seed in seeds:
        trace = generate("flash", seed, SLOTS)
        for fraction in (None, *fractions):
            name = "psis" if fraction is None else f"reserve_{fraction:g}"
            policy = Policy("psis", **parameters) if fraction is None else ReservedPSIS(
                trace.slots, fraction, **parameters)
            result = simulate(trace, policy)
            audit(trace, result)
            rows.extend(summarize(trace, result, dict(scenario="flash", seed=seed, policy=name), False))
    return rows


def evaluate(rows, fraction):
    table = {(r["seed"], r["category"], r["policy"]): r for r in rows}
    seeds = sorted({r["seed"] for r in rows})
    candidate = f"reserve_{fraction:g}"

    def delta(category, field):
        return [table[s, category, candidate][field] - table[s, category, "psis"][field] for s in seeds]

    metrics = {"critical_completion": delta(0, "useful_fraction"),
               "critical_p99_ms": delta(0, "p99_ms"),
               "optional_completion": delta(2, "useful_fraction")}
    return {key: {"mean": mean(values), "ci95": bootstrap(values)} for key, values in metrics.items()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=False)
    start = perf_counter()
    canonical = Path("results/research/config.json")
    parameters = json.loads(canonical.read_text(encoding="utf-8"))["tuned_parameters"]["psis"]
    validation = trial(VALIDATION, FRACTIONS, parameters)
    scores = {f: evaluate(validation, f) for f in FRACTIONS}
    eligible = [f for f in FRACTIONS if scores[f]["optional_completion"]["mean"] >= OPTIONAL_LIMIT]
    winner = max(eligible or FRACTIONS, key=lambda f: (
        scores[f]["critical_completion"]["mean"], -scores[f]["critical_p99_ms"]["mean"], -f))
    config = dict(validation_seeds=VALIDATION, holdout_seeds=HOLDOUT, slots=SLOTS,
                  fractions=FRACTIONS, chosen=winner, validation_eligible=eligible,
                  optional_completion_delta_min=OPTIONAL_LIMIT, parameters=parameters,
                  minimum_critical_completion_gain=.01,
                  maximum_critical_p99_delta_ms=100,
                  source_sha256={p.as_posix(): sha256(p.read_bytes()).hexdigest()
                                 for p in (Path(__file__).relative_to(Path.cwd()), canonical,
                                           *sorted(Path("iacax").glob("*.py")))})
    (args.out / "frozen_config.json").write_text(json.dumps(config, indent=2), encoding="utf-8")
    write_csv(args.out / "validation.csv", validation)
    heldout = trial(HOLDOUT, (winner,), parameters)
    observed = evaluate(heldout, winner)
    guardrail = observed["optional_completion"]["mean"] >= OPTIONAL_LIMIT
    passed = (bool(eligible) and guardrail and observed["critical_completion"]["mean"] >= .01
              and observed["critical_p99_ms"]["mean"] <= 100)
    write_csv(args.out / "holdout.csv", heldout)
    write_csv(args.out / "paired.csv", list(pairs(heldout)))
    summary = dict(validation=scores, holdout=observed, optional_guardrail_met=guardrail,
                   screening_passed=passed, runs=45, duration_s=perf_counter()-start)
    (args.out / "summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary["holdout"], indent=2))
    print(f"Selected {winner:.0%}; guardrail met: {guardrail}; screen passed: {passed}")


if __name__ == "__main__":
    main()

