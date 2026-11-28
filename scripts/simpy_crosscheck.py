"""Compare canonical FIFO with an independent SimPy clock and resource budget."""
import json
from random import Random

import simpy

from iacax.engine import Slot, Trace, simulate
from iacax.model import Request
from iacax.policy import Policy
from iacax.workload import TRANSACTION


def independent(arrivals, capacities):
    env = simpy.Environment()
    completed = {}

    def service():
        pending = []
        for tick, capacity in enumerate(capacities):
            pending.extend(sorted((r for r in arrivals if r.arrival == tick),
                                  key=lambda r: r.request_id))
            resource = simpy.Container(env, capacity=max(1, capacity), init=capacity)
            waiting = []
            for r in pending:
                if resource.level >= r.cost:
                    yield resource.get(r.cost)
                    completed[r.request_id] = int(env.now)
                else:
                    waiting.append(r)
            pending = waiting
            yield env.timeout(1)
    env.process(service())
    env.run()
    return completed


def main():
    counts = {}
    for seed in (1401,1402,1403,1404,1405):
        rng = Random(seed)
        arrivals = tuple(Request(f"{i:04}", "tenant", "client", "orders", TRANSACTION,
                                 t, t, 80, rng.randint(1,4), key=str(i))
                         for i,t in enumerate(sorted(rng.randrange(20) for _ in range(60))))
        capacity = [rng.choice((2,4,7,9)) for _ in range(28)]
        trace = Trace(arrivals, tuple(Slot(cpu,10000) for cpu in capacity))
        actual = simulate(trace, Policy("fifo"))
        expected = independent(arrivals,capacity)
        assert expected == {rid:t for rid,(status,t) in actual.outcomes.items() if status=="acknowledged"}
        counts[seed] = len(expected)
    print(json.dumps({"result":"matched","scope":"independent compute-only FIFO jobs",
                      "seed_to_acknowledged":counts}, indent=2))


if __name__ == "__main__":
    main()

