"""Profile simulator policy paths on a development trace, never on holdout seeds."""
import argparse
from cProfile import Profile
from pathlib import Path
from pstats import SortKey, Stats

from experiments.dependency_trial import DEVELOPMENT_SEED, policies, trace_for
from experiments.recovery import Recovery
from experiments.recovery_engine import simulate
from iacax.benchmark import audit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    params = dict(alpha=.2, threshold=.6)
    variants = dict(policies(params))
    variants["original_dsr"] = Recovery(**params)
    trace = trace_for("mixed", DEVELOPMENT_SEED)
    with args.out.open("x", encoding="utf-8") as report:
        for name in ("original_dsr", "dependency", "cheap", "psis"):
            profile = Profile()
            run = profile.runcall(simulate, trace, variants[name])
            audit(trace, run)
            report.write(f"\n{name}, development mixed seed {DEVELOPMENT_SEED}\n")
            Stats(profile, stream=report).strip_dirs().sort_stats(SortKey.CUMULATIVE).print_stats(18)


if __name__ == "__main__":
    main()

