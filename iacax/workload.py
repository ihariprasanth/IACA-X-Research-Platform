"""Seeded synthetic flash-sale and fault workloads."""
from random import Random

from .engine import Slot, Trace
from .model import Intent, Request


SCENARIOS = ("steady", "ramp", "flash", "capacity_loss", "optional_flood",
             "slow_stock", "noisy_neighbor", "shift", "retry_storm")
TRANSACTION = Intent("transactional", "must_record", 12)
SNAPSHOT = Intent("latest_snapshot", "best_effort", 16, max_age=6,
                  may_drop=True, may_coalesce=True, may_delta=True, drop_percent=65)
OPTIONAL = Intent("optional", "best_effort", 32, may_drop=True, drop_percent=45,
                  mode="opportunistic")


def poisson(rng, rate):
    elapsed = rng.expovariate(rate)
    count = 0
    while elapsed < 1:
        count += 1
        elapsed += rng.expovariate(rate)
    return count


def generate(scenario, seed, slots=600):
    if scenario not in SCENARIOS or slots < 40:
        raise ValueError("unknown scenario or insufficient slots")
    rng = Random(seed)
    traffic, capacities, versions = [], [], {}
    for t in range(slots + 40):
        progress = t / slots
        burst = .30 <= progress < .40
        slow = frozenset({"client-0"}) if scenario == "slow_stock" and burst else frozenset()
        capacities.append(Slot(
            8 if scenario == "capacity_loss" and .30 <= progress < .60 else 16,
            3600 if not burst else 2800,
            disconnected=scenario == "retry_storm" and t % 79 in (0, 1),
            lose_ack=scenario == "retry_storm" and t % 17 < 4, slow=slow))
        if t >= slots:
            continue
        rates = [1.2, 2.2, 2.0]
        if scenario == "ramp":
            rates = [r * (1 + 4 * max(0, 1 - abs(progress - .5) * 3)) for r in rates]
        if scenario == "flash" and burst:
            rates = [10 * rate for rate in rates]
        if scenario == "shift" and .23 <= progress < .82 and t % 47 < 9:
            rates = [6 * rate for rate in rates]
        if scenario == "optional_flood" and .25 <= progress < .65:
            rates[2] *= 14
        if scenario == "slow_stock":
            rates[1] *= 3
        for k, rate in enumerate(rates):
            for _ in range(poisson(rng, rate)):
                n = len(traffic)
                group = (0 if rng.random() < .5 else rng.randrange(1, 100)) if (
                    scenario == "noisy_neighbor") else rng.randrange(8)
                client = f"client-{group}"
                tenant = f"tenant-{group}"
                stream = ("orders", "stock", "recommendations")[k]
                version = 0
                if k == 1:
                    version = versions.get(group, 0) + 1
                    versions[group] = version
                intent = (TRANSACTION, SNAPSHOT, OPTIONAL)[k]
                args = (tenant, client, stream, intent, t)
                demand = (rng.randint(350, 800), (4, 2, 1)[k])
                request = Request(f"{n:09}", *args, t, *demand, version,
                                  max(0, version - 1), key=str(n) if k == 0 else "",
                                  expiry=t + 25 if k == 2 else None)
                traffic.append(request)
                if k == 0 and scenario == "retry_storm" and rng.random() < .20 and t + 1 < slots:
                    from dataclasses import replace
                    traffic.append(replace(request, request_id=f"{n:09}-retry", arrival=t + 1))
    return Trace(tuple(traffic), tuple(capacities), warmup=slots // 10)

