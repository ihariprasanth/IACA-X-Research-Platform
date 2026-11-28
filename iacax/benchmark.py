"""Regenerate the synthetic suite, audited CSVs, and standalone SVG figures."""
import argparse
from collections import Counter
import csv
import gzip
import hashlib
from itertools import groupby
import json
from math import sqrt
from pathlib import Path
import platform
from random import Random
import statistics as stats
import time

from .engine import simulate
from .policy import ABLATIONS, BASELINES, Policy
from .workload import SCENARIOS, generate


SUCCESS = {"acknowledged", "delivered", "stale"}
LOSS = {"dropped", "coalesced"}
SERIES = ("slot", "arrivals_c0", "arrivals_c1", "arrivals_c2", "sent_c0",
          "sent_c1", "sent_c2", "depth", "queue_bytes", "cpu", "bytes", "overload")


def write_csv(path, rows):
    opener = gzip.open if path.suffix == ".gz" else open
    with opener(path, "wt", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def quantile(values, p):
    if not values:
        return None
    ordered = sorted(values)
    index = (len(ordered) - 1) * p
    lower = int(index)
    return ordered[lower] + (ordered[min(lower + 1, len(ordered) - 1)] - ordered[lower]) * (index - lower)


def audit(trace, run):
    requests = {r.request_id: r for r in trace.requests}
    admitted, committed, versions = set(), set(), {}
    offered, losses = Counter(), Counter()
    traffic = Counter()
    for t, rid, action, reason, wire, cpu in run.audit:
        r = requests[rid]
        assert t >= r.arrival
        if action == "offered":
            offered[r.budget_group] += 1
        elif action == "admitted":
            admitted.add(rid)
        elif action in LOSS:
            assert r.intent.may_drop if action == "dropped" else r.intent.may_coalesce
            losses[r.budget_group] += 1
            assert 100 * losses[r.budget_group] <= offered[r.budget_group] * r.intent.drop_percent
        elif action == "committed":
            assert rid in admitted and r.identity not in committed
            committed.add(r.identity)
        elif action == "acknowledged":
            assert rid in admitted and r.identity in committed
        elif action == "sent":
            assert rid in admitted
            previous = versions.get(r.channel, 0)
            if reason == "delta":
                assert r.intent.may_delta and previous and previous == r.predecessor
            if r.version and reason != "deduplicated":
                assert r.version > previous
                if r.intent.semantics != "latest_snapshot":
                    assert previous == r.predecessor
                versions[r.channel] = r.version
        if action == "delivered" and r.intent.semantics == "latest_snapshot":
            assert t - r.produced <= r.intent.max_age and (r.expiry is None or t < r.expiry)
        traffic[t, "bytes"] += wire
        traffic[t, "cpu"] += cpu
    assert len(run.ledger) == len(committed)
    assert run.outcomes.keys() == requests.keys()
    for row in run.series:
        t, *_, depth, memory, cpu, wire, _ = row
        slot = trace.slots[t]
        assert 0 <= cpu == traffic[t, "cpu"] <= slot.cpu
        assert 0 <= wire == traffic[t, "bytes"] <= (0 if slot.disconnected else slot.bandwidth)
        assert 0 <= depth <= trace.queue_limit and 0 <= memory <= trace.queue_bytes


def summarize(trace, run, key, detailed):
    groups = {}
    requests = {r.request_id: r for r in trace.requests if r.arrival >= trace.warmup}
    slot_ms = trace.slot_ms
    elapsed_s = (len(trace.slots) - 40 - trace.warmup) * slot_ms / 1000
    for rid, r in requests.items():
        state, t = run.outcomes[rid]
        groups.setdefault((r.intent.category, "*"), []).append((r, state, t))
        groups.setdefault((r.intent.category, r.tenant), []).append((r, state, t))
    actions = Counter()
    for t, rid, action, _, wire, cost in run.audit:
        r = requests.get(rid)
        if r:
            for tenant in ("*", r.tenant):
                actions[r.intent.category, tenant, action] += 1
                actions[r.intent.category, tenant, "bytes"] += wire
                actions[r.intent.category, tenant, "cpu"] += cost
    forecasts = [(pred, margin, actual) for t, pred, margin, actual in run.forecast
                 if trace.warmup <= t < len(trace.slots) - 40]
    tenant_freshness = {"*": []}
    for t, tenant, age, lag in run.freshness:
        if trace.warmup <= t < len(trace.slots) - 40:
            tenant_freshness.setdefault(tenant, []).append((age, lag))
            tenant_freshness["*"].append((age, lag))

    for (k, tenant), values in sorted(groups.items()):
        if tenant != "*" and not detailed:
            continue
        state_counts = Counter(state for _, state, _ in values)
        latencies = [(t - r.arrival + 1) * slot_ms for r, state, t in values if state in SUCCESS]
        offered = len(values)
        useful = sum(state in {"acknowledged", "delivered"} for _, state, _ in values)
        deadline_misses = sum(state not in SUCCESS or t + 1 > r.deadline
                              for r, state, t in values)
        fairness = None
        if tenant == "*":
            ratios = [sum(state in {"acknowledged", "delivered"} for _, state, _ in cohort) / len(cohort)
                      for (category, owner), cohort in groups.items() if category == k and owner != "*"]
            squares = sum(x*x for x in ratios)
            fairness = sum(ratios)**2 / (len(ratios) * squares) if squares else None
            lowest_tenant = min(ratios)
        else:
            lowest_tenant = None
        freshness = tenant_freshness.get(tenant, []) if k == 1 else []
        errors = [actual - pred for pred, _, actual in forecasts] if tenant == "*" else []
        yield dict(**key, category=k, tenant=tenant, offered=offered, committed=actions[k, tenant, "committed"],
                   offered_per_s=offered / elapsed_s,
                   offered_bytes_per_s=sum(r.size for r, _, _ in values) / elapsed_s,
                   admitted=actions[k, tenant, "admitted"], useful=useful,
                   useful_per_s=useful / elapsed_s, useful_fraction=useful / offered,
                   rejected=state_counts["rejected"], dropped=state_counts["dropped"],
                   coalesced=state_counts["coalesced"], stale=state_counts["stale"],
                   timeout=state_counts["timeout"], outstanding=state_counts["outstanding"],
                   conflict=state_counts["conflict"], misses=deadline_misses,
                   retries=actions[k, tenant, "retry_scheduled"],
                   shield_blocks=actions[k, tenant, "shield_blocked"],
                   sends=actions[k, tenant, "sent"],
                   bytes=actions[k, tenant, "bytes"], cpu=actions[k, tenant, "cpu"],
                   bytes_per_useful=actions[k, tenant, "bytes"] / useful if useful else None,
                   p50_ms=quantile(latencies, .50), p95_ms=quantile(latencies, .95),
                   p99_ms=quantile(latencies, .99),
                   p999_ms=quantile(latencies, .999) if len(latencies) >= 1000 else None,
                   aoi_p95_ms=quantile([age * slot_ms for age, _ in freshness], .95),
                   lag_p95=quantile([lag for _, lag in freshness], .95),
                   jain=fairness, min_tenant_completion=lowest_tenant,
                   forecast_mae=stats.mean(map(abs, errors)) if errors else None,
                   forecast_rmse=sqrt(stats.mean(x*x for x in errors)) if errors else None,
                   interval_coverage=stats.mean(abs(actual-pred) <= margin
                                                for pred, margin, actual in forecasts) if errors else None)


def bootstrap(values):
    rng = Random(10771)
    estimates = [stats.mean(rng.choices(values, k=len(values))) for _ in range(500)]
    return quantile(estimates, .025), quantile(estimates, .975)


def pairs(metrics):
    all_rows = [row for row in metrics if row["tenant"] == "*"]
    keys = ("scenario", "category")
    def group_key(row):
        return tuple(row[k] for k in keys)
    for (scenario, category), rows_iter in groupby(sorted(all_rows, key=group_key), key=group_key):
        rows = list(rows_iter)
        psis = {row["seed"]: row for row in rows if row["policy"] == "psis"}
        for policy in sorted({row["policy"] for row in rows} - {"psis"}):
            base = {row["seed"]: row for row in rows if row["policy"] == policy}
            for measure in ("p50_ms", "p95_ms", "p99_ms", "bytes", "useful_fraction",
                            "useful_per_s", "aoi_p95_ms", "lag_p95", "jain"):
                joined = [(psis[s][measure], base[s][measure]) for s in sorted(psis.keys() & base.keys())
                          if psis[s][measure] is not None and base[s][measure] is not None]
                if joined:
                    deltas = [a - b for a, b in joined]
                    lo, hi = bootstrap(deltas)
                    yield dict(scenario=scenario, category=category, comparator=policy,
                               metric=measure, seeds=len(joined),
                               psis=stats.mean(a for a, _ in joined),
                               baseline=stats.mean(b for _, b in joined),
                               difference=stats.mean(deltas), low95=lo, high95=hi)


def figures(out, series):
    specs = [
        ("C0 offered / sent", ("arrivals_c0", "sent_c0")),
        ("C1 offered / sent", ("arrivals_c1", "sent_c1")),
        ("C2 offered / sent", ("arrivals_c2", "sent_c2")),
        ("Queue depth", ("depth",)),
        ("CPU units used", ("cpu",)),
        ("Wire bytes", ("bytes",)),
        ("Retries scheduled", ("retries",)),
        ("Risk flag", ("overload",)),
    ]
    parts = ['<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 900 930">',
             '<rect width="900" height="930" fill="white"/>',
             '<g font-family="sans-serif" font-size="13" fill="#17233b">',
             '<text x="52" y="24">Synthetic flash trace, first test seed. Blue FIFO; red PSIS. '
             'Dashed offered. X: seconds.</text>']
    subset = [r for r in series if r["scenario"] == "flash" and r["policy"] in ("fifo", "psis")]
    for i, (title, fields) in enumerate(specs):
        top = 48 + i * 106
        ymax = max(1, max(r[field] for field in fields for r in subset))
        xmax = max(1, max(r["slot"] for r in subset))
        parts.extend((f'<text x="52" y="{top}">{title} · max {ymax}</text>',
                      f'<path d="M52,{top+8}v70h796" fill="none" stroke="#aaa"/>'))
        for policy, color in (("fifo", "#2369bc"), ("psis", "#bc3d33")):
            for field in fields:
                coords = " ".join(f'{52 + 796*r["slot"]/xmax:.1f},'
                                  f'{top+78-68*r[field]/ymax:.1f}'
                                  for r in subset if r["policy"] == policy)
                dash = 'stroke-dasharray="3 2"' if field.startswith("arrivals") else ""
                parts.append(f'<polyline points="{coords}" fill="none" stroke="{color}" {dash}/>')
        parts.append(f'<text x="52" y="{top+96}">0</text>'
                     f'<text x="807" y="{top+96}">{xmax/10:g} s</text>')
    parts.append('</g></svg>')
    (out / "time_series.svg").write_text("\n".join(parts), encoding="utf-8")


def tune(slots):
    rows = []
    chosen = {}
    for name in ("reactive", "adaptive", "predictive", "psis"):
        for threshold in (.60, .75, .90):
            for alpha in ((.2, .5) if name in ("adaptive", "predictive", "psis") else (.35,)):
                score = []
                for seed in (31, 32):
                    trace = generate("ramp", seed, min(300, slots))
                    result = simulate(trace, Policy(name, alpha=alpha, threshold=threshold))
                    audit(trace, result)
                    summary = list(summarize(trace, result, {}, False))
                    score.append(sum(row["misses"] / row["offered"] * (4 if row["category"] == 0 else 1)
                                     for row in summary))
                rows.append(dict(policy=name, threshold=threshold, alpha=alpha, loss=stats.mean(score)))
        best = min((row for row in rows if row["policy"] == name), key=lambda row: row["loss"])
        chosen[name] = dict(threshold=best["threshold"], alpha=best["alpha"])
    return chosen, rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--slots", type=int, default=600)
    parser.add_argument("--seeds", type=int, nargs="+", default=list(range(101, 106)))
    args = parser.parse_args()
    if args.slots < 40 or len(set(args.seeds)) != len(args.seeds) or {31, 32} & set(args.seeds):
        parser.error("need at least 40 slots and distinct non-validation seeds")
    out = args.out
    out.mkdir(parents=True, exist_ok=False)
    start = time.perf_counter()
    sensitivity = {"horizon_1": dict(horizon=1), "horizon_6": dict(horizon=6),
                   "freshness_weight_4": dict(freshness_weight=4)}
    parameters, validation = tune(args.slots)
    names = (*BASELINES, "psis", *ABLATIONS, *sensitivity)
    config = dict(slots=args.slots, slot_ms=100, warmup_slots=args.slots//10,
                  drain_slots=40, queue_limit=128, queue_bytes=256000,
                  seeds=args.seeds, validation_seeds=[31, 32], policies=names,
                  scenarios=SCENARIOS, tuned_parameters=parameters, sensitivity=sensitivity)
    (out / "config.json").write_text(json.dumps(config, indent=2), encoding="utf-8")
    write_csv(out / "validation.csv", validation)
    metrics, series, timings = [], [], []
    audit_path = out / "events_flash.csv.gz"
    with gzip.open(audit_path, "wt", newline="", encoding="utf-8") as trace_file:
        writer = csv.writer(trace_file)
        writer.writerow(("policy", "slot", "request_id", "action", "reason", "bytes", "cpu"))
        for scenario in SCENARIOS:
            print(f"Running {scenario}", flush=True)
            for seed in args.seeds:
                trace = generate(scenario, seed, args.slots)
                for name in names:
                    kwargs = parameters.get(name, parameters["psis"] if name in (*ABLATIONS, *sensitivity) else {})
                    policy = Policy("psis" if name in sensitivity else name,
                                    **kwargs, **sensitivity.get(name, {}))
                    run = simulate(trace, policy)
                    audit(trace, run)
                    key = dict(scenario=scenario, seed=seed, policy=name)
                    metrics.extend(summarize(trace, run, key, True))
                    timings.append(dict(**key, rank_ns_per_slot=run.overhead_ns/len(trace.slots)))
                    if seed == args.seeds[0]:
                        retries = Counter(t for t, _, action, *_ in run.audit if action == "retry_scheduled")
                        series.extend(dict(**key, **dict(zip(SERIES, row)), retries=retries[row[0]])
                                      for row in run.series)
                        if scenario == "flash":
                            writer.writerows((name, *row) for row in run.audit)
    write_csv(out / "metrics.csv.gz", metrics)
    write_csv(out / "series.csv.gz", series)
    write_csv(out / "rank_overhead.csv", timings)
    comparison = list(pairs(metrics))
    write_csv(out / "paired.csv", comparison)
    figures(out, series)
    hashes = {p.name: hashlib.sha256(p.read_bytes()).hexdigest()
              for p in sorted(Path(__file__).parent.glob("*.py"))}
    manifest = dict(python=platform.python_version(), environment=platform.platform(),
                    machine=platform.machine(), processor=platform.processor(), git_commit=None,
                    sources=hashes, duration_s=time.perf_counter()-start,
                    runs=len(timings), dependency="Python standard library",
                    command=f"python -m iacax.benchmark --out NEW_DIR --slots {args.slots} --seeds "
                            + " ".join(map(str, args.seeds)))
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    lines = ["# IACA-X synthetic benchmark", "",
             f'{len(timings)} audited runs. Seeds {args.seeds}. {args.slots} offered-load slots '
             'at 100 ms each, first 10% excluded from cohort metrics. 40 drain slots.', "",
             "Critical p99 is conditional on completed RPCs. Rates below include all offers.", "",
             "| Scenario | Baseline | PSIS p99 ms | Baseline p99 ms | Paired difference 95% CI ms | "
             "PSIS useful % | Baseline useful % |", "|---|---|---:|---:|---:|---:|---:|"]
    by_key = {(r["scenario"], r["category"], r["comparator"], r["metric"]): r for r in comparison}
    for scenario in SCENARIOS:
        for baseline in BASELINES:
            p99 = by_key.get((scenario, 0, baseline, "p99_ms"))
            if p99 is None:
                continue
            rate = by_key[scenario, 0, baseline, "useful_fraction"]
            lines.append(f'| {scenario} | {baseline} | {p99["psis"]:.0f} | {p99["baseline"]:.0f} | '
                         f'{p99["difference"]:.0f} [{p99["low95"]:.0f}, {p99["high95"]:.0f}] | '
                         f'{100*rate["psis"]:.1f} | {100*rate["baseline"]:.1f} |')
    lines.extend(("", "See paired.csv for all classes, metrics, ablations and sensitivity runs. "
                  "Confidence intervals resample paired seed differences; five seeds are exploratory."))
    (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()


