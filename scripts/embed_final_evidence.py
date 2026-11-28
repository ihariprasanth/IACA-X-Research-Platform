"""Embed only verified staged and simulator summary data in the served dashboard."""
import argparse
import csv
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--live", type=Path, default=ROOT/"results/staged-final/summary.json")
    parser.add_argument("--controlled", type=Path, default=ROOT/"results/staged-controlled/summary.json")
    args = parser.parse_args()
    result = json.loads(args.live.read_text(encoding="utf-8"))
    simulator = json.loads((ROOT/"results/dependency-psis/summary.json").read_text(encoding="utf-8"))
    assert result["audited_runs"] == 48 and simulator["audit_violations"] == 0
    measures = ("critical_ontime", "critical_complete", "background_ontime", "critical_p95_ms",
                "reserve_wait_p95_ms", "confirm_wait_p95_ms", "all_repeats_pass")
    def projection(source):
        return {rate: {policy: {key: row.get(key) for key in measures}
                       for policy, row in policies.items()} for rate, policies in source["rates"].items()}

    controlled = json.loads(args.controlled.read_text(encoding="utf-8")) if args.controlled.exists() else None
    if controlled:
        with args.controlled.with_name("runs.csv").open(encoding="utf-8", newline="") as source:
            rows = list(csv.DictReader(source))
        for rate, policies in controlled["rates"].items():
            for policy, summary in policies.items():
                repeats = [r for r in rows if r["rate"] == rate and r["policy"] == policy]
                summary["all_repeats_pass"] = len(repeats) == 3 and all(
                    float(r["critical_ontime"]) >= .95 and float(r["background_ontime"]) >= .90
                    for r in repeats)
    live = projection(result)
    simulation = {case: {key: row["psis"][key] for key in ("on_time_fraction", "optional_completion")}
                  for case, row in simulator["comparisons"].items()}
    payload = json.dumps(dict(live=live, simulator=simulation, liveRuns=result["audited_runs"],
                              liveOffers=result["total_requests"], simRuns=simulator["audited_runs"],
                              controlled=projection(controlled) if controlled else None,
                              controlledRuns=controlled["audited_runs"] if controlled else 0),
                         separators=(",", ":"), allow_nan=False)
    page = ROOT/"demo/static/index.html"
    marker = '<script type="application/json" id="final-evidence-data">'
    text = page.read_text(encoding="utf-8")
    before, found, rest = text.partition(marker)
    if not found:
        raise ValueError("Missing staged evidence element")
    _, close, after = rest.partition("</script>")
    if not close:
        raise ValueError("Unterminated staged evidence element")
    page.write_text(before+marker+payload+close+after, encoding="utf-8")


if __name__ == "__main__":
    main()



