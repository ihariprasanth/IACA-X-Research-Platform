"""Independent 20-second check at 550 offered requests/s for every staged policy."""
import argparse
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from iacax.benchmark import write_csv
from staged import benchmark


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    if args.out.exists():
        parser.error("choose a fresh output path")
    rows = []
    with TemporaryDirectory(prefix="iacax-soak-") as directory, patch.object(benchmark, "DURATION", 20):
        for name in ("dependency", "psis", "edf", "fifo"):
            row, _ = benchmark.exercise(Path(directory)/f"{name}.sqlite3", 550, name)
            passed = (row["critical_ontime"] >= benchmark.CRITICAL_FLOOR
                      and row["background_ontime"] >= benchmark.BACKGROUND_FLOOR)
            rows.append({"duration_s": 20, "passes": passed, **row})
            print(name, "critical", round(row["critical_ontime"], 5),
                  "background", round(row["background_ontime"], 5), flush=True)
    write_csv(args.out, rows)


if __name__ == "__main__":
    main()

