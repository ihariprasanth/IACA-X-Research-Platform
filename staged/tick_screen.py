"""Development screen comparing fixed-delay and early-ready dispatch on identical WAL stores."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory

from iacax.benchmark import write_csv
from staged.benchmark import exercise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("choose a fresh output path")
    rows = []
    with TemporaryDirectory() as directory:
        for repeat in range(2):
            for eager in (bool(repeat), not bool(repeat)):
                row, _ = exercise(Path(directory)/f"{repeat}-{eager}.db", 95, "dependency", eager=eager)
                rows.append({"repeat": repeat, "batching": "early-ready" if eager else "fixed-tick", **row})
    write_csv(args.out, rows)


if __name__ == "__main__":
    main()

