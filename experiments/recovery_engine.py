"""Frozen canonical execution loop with opt-in deadline recovery planning hooks."""
from collections import Counter
from heapq import heapify, heappop, heappush
from time import perf_counter_ns

from iacax.engine import Run
from iacax.model import Request
from experiments.recovery import Recovery, REFERENCE, base_verified


def simulate(trace, policy):
    if (trace.queue_limit < 1 or trace.queue_bytes < 1 or trace.slot_ms < 1
            or not 0 <= trace.warmup < len(trace.slots)
            or any(min(s.cpu, s.bandwidth) < 0 for s in trace.slots)):
        raise ValueError("invalid simulation capacities")
    if any(not isinstance(r, Request) for r in trace.requests):
        raise ValueError("expected validated requests")
    requests = {r.request_id: r for r in trace.requests}
    if len(requests) != len(trace.requests) or any(
        r.arrival >= len(trace.slots) for r in trace.requests
    ):
        raise ValueError("duplicate IDs or arrival outside simulation")
    events = [(r.arrival, 1, r.request_id) for r in trace.requests]
    heapify(events)
    run = Run()
    recovery = isinstance(policy, Recovery)
    queue, received, source, attempts, pending = {}, {}, {}, Counter(), set()
    stream_types = {}
    offered, losses, service, debt = Counter(), Counter(), Counter(), Counter()
    queued_bytes = 0

    def log(r, action, reason="", byte_count=0, cost=0):
        run.audit.append((t, r.request_id, action, reason, byte_count, cost))

    def finish(r, state, reason=""):
        run.outcomes[r.request_id] = (state, t)
        log(r, state, reason)

    def remove(r):
        nonlocal queued_bytes
        del queue[r.request_id]
        queued_bytes -= r.size

    def loss_allowed(r, coalesce=False):
        intent = r.intent
        permission = intent.may_coalesce if coalesce else intent.may_drop
        group = r.budget_group
        return permission and 100 * (losses[group] + 1) <= intent.drop_percent * offered[group]

    def drop(r, reason):
        losses[r.budget_group] += 1
        finish(r, "coalesced" if reason == "superseded" else "dropped", reason)

    def retry(r, reason):
        if attempts[r.request_id] <= r.intent.retries:
            pending.add(r.request_id)
            heappush(events, (t + 1, 0, r.request_id))
            log(r, "retry_scheduled", reason)
        else:
            pending.discard(r.request_id)
            finish(r, "timeout", reason)

    def acknowledge(r, retry_event=False):
        nonlocal bandwidth
        attempts[r.request_id] += 1
        log(r, "ack_attempt")
        available = not slot.disconnected and r.client not in slot.slow
        if retry_event and available and bandwidth >= 64:
            bandwidth -= 64
            log(r, "ack_wire", byte_count=64)
        elif retry_event:
            available = False
        if not available or slot.lose_ack:
            retry(r, "commit recorded, acknowledgement unavailable")
        else:
            pending.discard(r.request_id)
            finish(r, "acknowledged")

    for t, slot in enumerate(trace.slots):
        cpu, bandwidth = slot.cpu, 0 if slot.disconnected else slot.bandwidth
        work = [0, 0, 0]
        counts = [0, 0, 0]
        offered_critical_bytes = 0
        sent = [0, 0, 0]
        for r in list(queue.values()):
            if r.expiry is not None and t >= r.expiry and loss_allowed(r):
                remove(r)
                drop(r, "expired")
        while events and events[0][0] <= t:
            _, kind, rid = heappop(events)
            r = requests[rid]
            if kind == 0:
                acknowledge(r, retry_event=True)
                continue
            k = r.intent.category
            work[k] += r.cost
            if k == 0:
                offered_critical_bytes += r.size
            counts[k] += 1
            offered[r.budget_group] += 1
            log(r, "offered")
            semantic_type = stream_types.setdefault(r.channel, r.intent.semantics)
            if semantic_type != r.intent.semantics:
                finish(r, "rejected", "stream semantics changed")
                continue
            if r.intent.semantics == "latest_snapshot":
                previous = source.get(r.channel)
                if previous is not None and r.version <= previous.version:
                    finish(r, "rejected", "non-increasing published snapshot version")
                    continue
                source[r.channel] = r
            fraction = max(len(queue) / trace.queue_limit, queued_bytes / trace.queue_bytes)
            if r.expiry is not None and t >= r.expiry and r.intent.lossy and loss_allowed(r):
                drop(r, "expired")
            elif policy.shed(r, fraction) and loss_allowed(r):
                drop(r, "backpressure")
            elif len(queue) >= trace.queue_limit or queued_bytes + r.size > trace.queue_bytes:
                finish(r, "rejected", "queue capacity; retry explicitly")
            else:
                queue[rid] = r
                queued_bytes += r.size
                log(r, "admitted")
        backlog_cost = sum(r.cost for r in queue.values())
        predicted, margin = policy.observe(tuple(work), cpu, len(queue), trace.queue_limit,
                                           backlog_cost)
        if predicted is not None:
            run.forecast.append((t, predicted, margin, sum(work)))
        active = {r.tenant for r in queue.values()}
        for tenant in active:
            debt[tenant] = min(100, debt[tenant] + 1)
        started = perf_counter_ns()
        policy.prepare(queue.values(), cpu)
        ranked = sorted(queue.values(), key=lambda r: policy.rank(r, t, service, debt))
        if recovery:
            policy.choose(queue.values(), ranked, t, cpu, bandwidth, received, slot.slow,
                          run.ledger, debt, (work[0], offered_critical_bytes))
            action = policy.action
            if action != REFERENCE:
                recovered, displaced = policy.impact
                log(requests[action.request_id], "recovery_plan",
                    f"{action.kind}; estimated recovered={recovered}, displaced={displaced}")
                if action.kind == "predecessor":
                    ranked.sort(key=lambda r: r.request_id != action.request_id)
        run.overhead_ns += perf_counter_ns() - started
        oldest_snapshot = {}
        for r in queue.values():
            if r.intent.semantics == "latest_snapshot":
                oldest_snapshot.setdefault(r.channel, []).append(r.version)
        for versions in oldest_snapshot.values():
            versions.sort(reverse=True)
        for r in ranked:
            k = r.intent.category
            old = received.get(r.channel)
            prior = old.version if old else 0
            transaction = r.intent.semantics == "transactional"
            record = run.ledger.get(r.identity) if transaction else None
            snapshot = r.intent.semantics == "latest_snapshot"
            if record is not None and record != r.fingerprint:
                remove(r)
                finish(r, "conflict", "idempotency key reused")
                continue
            if policy.represent and snapshot and source[r.channel].version > r.version:
                if loss_allowed(r, coalesce=True):
                    remove(r)
                    oldest_snapshot[r.channel].remove(r.version)
                    drop(r, "superseded")
                    continue
                log(r, "shield_blocked", "coalescing permission or loss budget")
            if snapshot and oldest_snapshot[r.channel][-1] != r.version:
                log(r, "blocked", "earlier snapshot pending with loss constraints")
                continue
            if r.version and (r.version <= prior or
                              (not snapshot and r.predecessor != prior)) and record is None:
                if not snapshot and r.version > prior:
                    log(r, "blocked", "missing ordered predecessor")
                    continue
                remove(r)
                finish(r, "obsolete" if snapshot else "conflict", "version already observed")
                continue
            if policy.defer(r, t, cpu, debt[r.tenant]):
                log(r, "deferred", "risk and available optional slack")
                continue
            delta = (policy.represent and base_verified(r, prior)
                     and (not recovery or policy.select_delta(r, prior)))
            byte_count = 64 if record is not None else max(1, r.size // 4) if delta else r.size
            cost = 1 if record is not None else r.cost
            if slot.disconnected or r.client in slot.slow or cost > cpu or byte_count > bandwidth:
                log(r, "blocked", "link or slot capacity")
                continue
            cpu -= cost
            bandwidth -= byte_count
            sent[k] += 1
            service[r.tenant] += cost
            debt[r.tenant] = max(0, debt[r.tenant] - cost)
            remove(r)
            log(r, "sent", "delta" if delta else "deduplicated" if record else "full",
                byte_count, cost)
            if snapshot:
                oldest_snapshot[r.channel].pop()
            if r.version and record is None:
                received[r.channel] = r
            if transaction:
                if record is None:
                    run.ledger[r.identity] = r.fingerprint
                    log(r, "committed")
                acknowledge(r)
            else:
                stale = snapshot and (t - r.produced > r.intent.max_age
                                      or (r.expiry is not None and t >= r.expiry))
                finish(r, "stale" if stale else "delivered")
        for channel, latest in source.items():
            delivered = received.get(channel)
            if delivered:
                run.freshness.append((t, latest.tenant, t - delivered.produced,
                                      latest.version - delivered.version))
        run.series.append((t, *counts, *sent, len(queue), queued_bytes,
                           slot.cpu - cpu, (0 if slot.disconnected else slot.bandwidth) - bandwidth,
                           int(policy.overloaded)))
    for rid in sorted(queue.keys() | pending):
        finish(requests[rid], "outstanding", "ack pending" if rid in pending else "queued")
    assert requests.keys() == run.outcomes.keys()
    return run




