"""Small read-only simulation jobs with bounded inputs and concurrency."""
from dataclasses import replace
from threading import BoundedSemaphore

from iacax.benchmark import audit, summarize
from iacax.engine import simulate
from iacax.policy import BASELINES, Policy
from iacax.workload import SCENARIOS, generate


POLICIES = (*BASELINES, "psis")


ENVIRONMENTS = {"standard": (100, 100, 0), "cpu": (50, 100, 0),
                "wire": (100, 45, 0), "edge": (65, 55, 0), "unstable": (100, 80, 23)}


def timeline(run):
    return [{"queue": max(row[7] for row in chunk),
             "sent": sum(sum(row[4:7]) for row in chunk),
             "offered": sum(sum(row[1:4]) for row in chunk)}
            for offset in range(0, len(run.series), 10)
            if (chunk := run.series[offset:offset+10])]


class SimulationService:
    def __init__(self):
        self.worker = BoundedSemaphore(1)

    def run(self, body):
        names = (body.get("left"), body.get("right"))
        scenario, seed, slots = (body.get(key) for key in ("scenario", "seed", "slots"))
        required = {"left", "right", "scenario", "seed", "slots"}
        env, cap = body.get("environment", "standard"), body.get("queue_limit", 128)
        if (not required <= body.keys() <= required | {"environment", "queue_limit"}
                or type(env) is not str or env not in ENVIRONMENTS
                or type(cap) is not int or cap not in (32, 64, 96, 128)
                or not all(name in POLICIES for name in names) or names[0] == names[1]
                or scenario not in SCENARIOS or type(seed) is not int or not 0 <= seed <= 999999
                or type(slots) is not int or slots not in (80, 150, 250)):
            return 400, {"outcome": "invalid_simulation_options"}
        if not self.worker.acquire(blocking=False):
            return 429, {"outcome": "simulation_busy"}
        try:
            trace = generate(scenario, seed, slots)
            cpu, wire, fault = ENVIRONMENTS[env]
            trace = replace(trace, queue_limit=cap, slots=tuple(
                replace(slot, cpu=slot.cpu*cpu//100, bandwidth=slot.bandwidth*wire//100,
                        disconnected=slot.disconnected or bool(fault and (t+seed)%fault == 0))
                for t, slot in enumerate(trace.slots)))
            rows, series = [], {}
            for name in names:
                run = simulate(trace, Policy(name))
                audit(trace, run)
                series[name] = timeline(run)
                rows.extend(summarize(trace, run, dict(scenario=scenario, seed=seed, slots=slots,
                                                       policy=name, environment=env, queue_limit=cap), False))
            return 200, {"outcome": "simulation_complete", "rows": rows, "timeline": series}
        finally:
            self.worker.release()


