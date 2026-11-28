"""Bounded local dispatch using canonical policy ranking and a single SQLite lane."""
from collections import Counter
from concurrent.futures import Future, TimeoutError
from dataclasses import dataclass
from threading import Condition, Thread
from time import monotonic

from iacax.model import Intent, Request
from iacax.policy import Policy


INTENTS = {
    "/api/checkout": Intent("transactional", "must_record", 8),
    "/api/publish": Intent("event", "must_ack", 5),
    "/api/snapshot": Intent("latest_snapshot", "best_effort", 15, max_age=3),
    "/api/outcomes": Intent("optional", "best_effort", 25),
}
TICK = .005
QUEUE_LIMIT = 24
DISPATCH_BUDGET = 2


@dataclass
class Job:
    request: Request
    action: object
    future: Future


class Scheduler:
    def __init__(self, name):
        if name not in {"fifo", "edf", "psis"}:
            raise ValueError("unsupported live policy")
        self.policy = Policy(name, alpha=.2, threshold=.6)
        self.cv = Condition()
        self.queue = []
        self.sequence = 0
        self.tick = 0
        self.closed = False
        self.work = [0, 0, 0]
        self.debt = Counter()
        self.service = Counter()
        self.counters = Counter()
        self.per_tenant = Counter()
        self.thread = Thread(target=self.run, name="live-dispatch")
        self.thread.start()

    def submit(self, path, action, tenant="local"):
        with self.cv:
            self.counters["offered"] += 1
            self.per_tenant[tenant, "offered"] += 1
            if self.closed or len(self.queue) >= QUEUE_LIMIT:
                self.counters["rejected"] += 1
                self.per_tenant[tenant, "rejected"] += 1
                return 503, {"outcome": "dispatch_queue_full"}
            self.sequence += 1
            request = Request(f"{self.sequence:012}", tenant, "http", path, INTENTS[path],
                              self.tick, self.tick, 1, 1,
                              version=int(path in ("/api/publish", "/api/snapshot")), key=str(self.sequence))
            future = Future()
            self.queue.append(Job(request, action, future))
            self.work[request.intent.category] += 1
            self.cv.notify()
        try:
            return future.result(timeout=.75)
        except TimeoutError:
            cancelled = future.cancel()
            with self.cv:
                self.counters["timed_out"] += 1
                self.per_tenant[tenant, "timed_out"] += 1
            return 503, {"outcome": "dispatch_cancelled" if cancelled else "outcome_unknown"}

    def run(self):
        while True:
            with self.cv:
                self.cv.wait_for(lambda: self.queue or self.closed)
                if not self.queue and self.closed:
                    return
                deadline = monotonic() + TICK
                self.cv.wait_for(lambda: self.closed, timeout=max(0, deadline-monotonic()))
                self.policy.observe(tuple(self.work), DISPATCH_BUDGET, len(self.queue),
                                    QUEUE_LIMIT, len(self.queue))
                self.work = [0, 0, 0]
                for tenant in {j.request.tenant for j in self.queue}:
                    self.debt[tenant] = min(100, self.debt[tenant] + 1)
                self.queue.sort(key=lambda j: self.policy.rank(j.request, self.tick,
                                                             self.service, self.debt))
                batch = self.queue[:DISPATCH_BUDGET]
                del self.queue[:DISPATCH_BUDGET]
                self.tick += 1
            for job in batch:
                if not job.future.set_running_or_notify_cancel():
                    continue
                try:
                    result = job.action()
                except Exception as error:
                    job.future.set_exception(error)
                    with self.cv:
                        self.counters["failed"] += 1
                        self.per_tenant[job.request.tenant, "failed"] += 1
                else:
                    with self.cv:
                        self.counters["executed"] += 1
                        self.per_tenant[job.request.tenant, "executed"] += 1
                        tenant = job.request.tenant
                        self.service[tenant] += 1
                        self.debt[tenant] = max(0, self.debt[tenant] - 1)
                    job.future.set_result(result)

    def status(self, tenant=None):
        with self.cv:
            if tenant is not None:
                return {"policy": self.policy.name,
                        "queued": sum(j.request.tenant == tenant for j in self.queue),
                        **{metric: value for (owner, metric), value in self.per_tenant.items()
                           if owner == tenant}}
            return {"policy": self.policy.name, "queued": len(self.queue),
                    "capacity": QUEUE_LIMIT, **self.counters}

    def close(self):
        with self.cv:
            self.closed = True
            self.cv.notify_all()
        self.thread.join()



