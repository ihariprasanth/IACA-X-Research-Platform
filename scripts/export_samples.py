"""Export representative per-event and per-slot distributions for reproducible analysis."""
import argparse
import csv
import gzip
import json
from pathlib import Path

from iacax.benchmark import audit
from iacax.engine import simulate
from iacax.policy import Policy
from iacax.workload import generate


def writer(file, names):
    csv_writer = csv.writer(file)
    csv_writer.writerow(("scenario", "policy", "seed", *names))
    return csv_writer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    args = parser.parse_args()
    config = json.loads((args.directory / "config.json").read_text(encoding="utf-8"))
    seed = config["seeds"][0]
    paths = [args.directory / f"samples_{kind}.csv.gz" for kind in ("outcomes", "freshness", "forecast")]
    with (gzip.open(paths[0], "xt", newline="", encoding="utf-8") as outcomes,
          gzip.open(paths[1], "xt", newline="", encoding="utf-8") as freshness,
          gzip.open(paths[2], "xt", newline="", encoding="utf-8") as forecasts):
        event_writer = writer(outcomes, ("request_id", "tenant", "class", "arrival_slot",
                                         "send_slot", "outcome_slot", "state", "deadline_slot",
                                         "latency_ms", "queue_wait_ms", "beyond_deadline_ms"))
        fresh_writer = writer(freshness, ("slot", "tenant", "aoi_ms", "version_lag"))
        forecast_writer = writer(forecasts, ("slot", "prediction", "residual_margin", "observed"))
        for scenario in config["scenarios"]:
            trace = generate(scenario, seed, config["slots"])
            ms = trace.slot_ms
            for name in ("fifo", "edf", "reactive", "max_min", "predictive", "psis"):
                run = simulate(trace, Policy(name, **config["tuned_parameters"].get(name, {})))
                audit(trace, run)
                prefix = (scenario, name, seed)
                sent = {rid: t for t, rid, action, *_ in run.audit if action == "sent"}
                for r in trace.requests:
                    state, end = run.outcomes[r.request_id]
                    dispatch = sent.get(r.request_id)
                    wait = (dispatch - r.arrival) * ms if dispatch is not None else None
                    event_writer.writerow((*prefix, r.request_id, r.tenant, r.intent.category,
                                           r.arrival, dispatch, end, state, r.deadline,
                                           (end + 1 - r.arrival) * ms, wait,
                                           max(0, end + 1 - r.deadline) * ms))
                fresh_writer.writerows((*prefix, t, tenant, age * ms, lag)
                                       for t, tenant, age, lag in run.freshness)
                forecast_writer.writerows((*prefix, *entry) for entry in run.forecast)
    print("Exported audited sample distributions")


if __name__ == "__main__":
    main()

