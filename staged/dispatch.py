"""Real loopback scheduler for explicitly staged synthetic operations."""
from collections import Counter
from concurrent.futures import Future, TimeoutError
from dataclasses import dataclass, field
import sqlite3
from threading import Condition, Thread
from time import perf_counter, perf_counter_ns

from iacax.model import Intent, Request
from iacax.policy import Policy


TICK = .010
BATCH = 2
QUEUE_LIMIT = 48
POLICIES = ("fifo", "edf", "psis", "dependency")
END_DEADLINE_MS = 140
BACKGROUND_DEADLINE_MS = 180
PROMOTION_WINDOW_MS = 70
CLOCK_SLOTS = 100


def milliseconds(start, end):
    return (end-start)*1000


@dataclass
class Operation:
    key: str
    quantity: int
    accepted: float
    deadline: float
    done: Future = field(default_factory=Future)
    reserve_done: float | None = None
    timing: dict = field(default_factory=dict)
    resumed: bool = False


@dataclass(frozen=True)
class Stage:
    kind: str
    operation: Operation
    job: Request


class Dispatch:
    def __init__(self, inventory, name, *, eager=True):
        if name not in POLICIES:
            raise ValueError("invalid staged scheduling policy")
        self.inventory = inventory
        self.name = name
        self.eager = eager
        self.policy = Policy("psis" if name == "dependency" else name, alpha=.2, threshold=.6)
        self.condition = Condition()
        self.queue = []
        self.inflight = {}
        self.sequence = 0
        self.closed = False
        self.started = perf_counter()
        self.counters, self.debt, self.service = Counter(), Counter(), Counter()
        self.work = [0, 0, 0]
        self.thread = Thread(target=self.run, name="reservation-dispatch")
        self.thread.start()

    def add_stage(self, kind, operation, slot, due_ms):
        self.sequence += 1
        intent = (Intent("optional", "best_effort", due_ms//10) if kind == "snapshot"
                  else Intent("transactional", "must_record", due_ms//10))
        job = Request(f"{self.sequence:012}", kind if kind == "snapshot" else "C0",
                      "localhost", f"operation-{self.sequence}", intent,
                      slot, slot, 1, 1, key=operation.key)
        self.queue.append(Stage(kind, operation, job))
        self.work[intent.category] += 1

    def submit(self, key=None, quantity=0):
        with self.condition:
            self.counters["offered"] += 1
            critical = key is not None
            operation = self.inflight.get(key) if critical else None
            joined = operation is not None
            if joined and operation.quantity != quantity:
                return 409, {"outcome": "key_conflict"}
            if not joined:
                needed = 2 if critical else 1
                if self.closed or len(self.queue)+needed > QUEUE_LIMIT:
                    self.counters["rejected"] += 1
                    return 503, {"outcome": "queue_full"}
                now = perf_counter()
                slot = int((now-self.started)*CLOCK_SLOTS)
                deadline = END_DEADLINE_MS if critical else BACKGROUND_DEADLINE_MS
                operation = Operation(key or "", quantity, now, now+deadline/1000)
                if critical:
                    self.inflight[key] = operation
                    # The local reservation stage has a looser standalone SLA than the
                    # confirmation. The explicit dependency exposes the priority inversion.
                    self.add_stage("reserve", operation, slot, 240)
                    self.add_stage("confirm", operation, slot, END_DEADLINE_MS)
                else:
                    self.add_stage("snapshot", operation, slot, BACKGROUND_DEADLINE_MS)
                self.counters["peak_jobs"] = max(self.counters["peak_jobs"], len(self.queue))
                self.condition.notify()
            else:
                self.counters["joined_retries"] += 1
        try:
            status, result = operation.done.result(timeout=2)
        except TimeoutError:
            return 503, {"outcome": "result_unknown_retry_same_key"}
        if joined and status == 201:
            return 201, {**result, "replayed": True}
        return status, result

    def select(self, now):
        self.policy.observe(tuple(self.work), BATCH, len(self.queue), QUEUE_LIMIT, len(self.queue))
        self.work = [0, 0, 0]
        for kind in {stage.job.tenant for stage in self.queue}:
            self.debt[kind] = min(100, self.debt[kind]+1)
        slot = int((now-self.started)*CLOCK_SLOTS)
        ranked = sorted(self.queue, key=lambda stage: self.policy.rank(
            stage.job, slot, self.service, self.debt))
        if self.name == "dependency":
            due = [stage for stage in ranked if stage.kind == "reserve"
                   and 0 < stage.operation.deadline-now <= PROMOTION_WINDOW_MS/1000]
            if due:
                promoted = min(due, key=lambda stage: stage.operation.deadline)
                if next(stage for stage in ranked if self.ready(stage)) is not promoted:
                    ranked.remove(promoted)
                    ranked.insert(0, promoted)
                    self.counters["promotions"] += 1
        return ranked

    @staticmethod
    def ready(stage):
        return stage.kind != "confirm" or stage.operation.reserve_done is not None

    def finish(self, operation, status, result):
        with self.condition:
            if operation.key:
                self.inflight.pop(operation.key, None)
                self.queue[:] = [stage for stage in self.queue if stage.operation is not operation]
            operation.done.set_result((status, result))

    def execute(self, stage):
        op = stage.operation
        now = perf_counter()
        if stage.kind == "reserve":
            op.timing["reserve_wait_ms"] = milliseconds(op.accepted, now)
            outcome = self.inventory.reserve(op.key, op.quantity)
            op.reserve_done = perf_counter()
            op.timing["reserve_service_ms"] = milliseconds(now, op.reserve_done)
            if outcome == "confirmed":
                self.finish(op, 201, {"outcome": "confirmed", "replayed": True, "quantity": op.quantity})
            elif outcome == "reserved":
                op.resumed = True
            elif outcome != "new":
                self.finish(op, 503 if outcome == "ledger_full" else 409, {"outcome": outcome})
        elif stage.kind == "confirm":
            op.timing["confirm_wait_ms"] = milliseconds(op.reserve_done, now)
            if not self.inventory.confirm(op.key, op.quantity):
                self.finish(op, 409, {"outcome": "reservation_not_pending"})
                return
            end = perf_counter()
            op.timing["confirm_service_ms"] = milliseconds(now, end)
            self.finish(op, 201, {"outcome": "confirmed", "replayed": op.resumed,
                                  "quantity": op.quantity, "timing": {
                                      **op.timing, "server_ms": milliseconds(op.accepted, end),
                                      "on_time": end <= op.deadline}})
        else:
            result = self.inventory.snapshot()
            self.finish(op, 200, {**result, "queue_ms": milliseconds(op.accepted, now)})

    def run(self):
        while True:
            with self.condition:
                self.condition.wait_for(lambda: self.queue or self.closed)
                if not self.queue and self.closed:
                    return
                self.condition.wait_for(
                    lambda: self.closed or (self.eager and
                                           sum(self.ready(stage) for stage in self.queue) >= BATCH),
                    timeout=TICK)
                start = perf_counter_ns()
                ranked = self.select(perf_counter())
                self.counters["rank_ns"] += perf_counter_ns()-start
                self.counters["ticks"] += 1
            executed = 0
            for stage in ranked:
                if executed >= BATCH:
                    break
                with self.condition:
                    if stage not in self.queue or not self.ready(stage):
                        continue
                    self.queue.remove(stage)
                try:
                    self.execute(stage)
                except sqlite3.Error:
                    self.finish(stage.operation, 503, {"outcome": "storage_error_retry_same_key"})
                with self.condition:
                    kind = stage.job.tenant
                    self.service[kind] += 1
                    self.debt[kind] = max(0, self.debt[kind]-1)
                    self.counters["stages"] += 1
                executed += 1

    def close(self):
        with self.condition:
            self.closed = True
            self.condition.notify_all()
        self.thread.join()



