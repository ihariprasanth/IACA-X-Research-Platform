"""Matched flash experiment with critical queue admission headroom."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
from statistics import mean
from time import perf_counter

from iacax.benchmark import audit, bootstrap, pairs, summarize, write_csv
from experiments.slot_engine import simulate
from iacax.policy import Policy
from iacax.workload import generate


FRACTIONS = (.125, .25, .375, .50)
VALIDATION = tuple(range(601, 606))
HOLDOUT = tuple(range(701, 711))
OPTIONAL_LIMIT = -.02
SLOTS = 1000


def trial(seeds, fractions, parameters):
    rows = []
    for seed in seeds:
        trace = generate("flash", seed, SLOTS)
        for fraction in (None, *fractions):
            name = "psis" if fraction is None else f"reserve_{fraction:g}"
            result = simulate(trace, Policy("psis", **parameters), fraction or 0)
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
                                 for p in (Path(__file__).relative_to(Path.cwd()), canonical, Path("experiments/slot_engine.py"),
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


