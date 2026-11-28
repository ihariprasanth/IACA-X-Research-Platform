"""Opt-in causal receding-horizon deadline-slack recovery policy."""
from collections import Counter, deque
from dataclasses import dataclass
from statistics import mean

from iacax.policy import Policy


def base_verified(request, prior):
    return (request.intent.semantics == "latest_snapshot" and request.intent.may_delta
            and prior > 0 and request.predecessor == prior)


@dataclass(frozen=True)
class Action:
    kind: str = ""
    request_id: str = ""


REFERENCE = Action()


class Recovery(Policy):
    def __init__(self, *, horizon=4, prediction=True, bottleneck_actions=True,
                 recovery_score=True, **parameters):
        super().__init__("psis", **parameters)
        self.lookahead = horizon
        self.use_prediction = prediction
        self.bottleneck_actions = bottleneck_actions
        self.recovery_score = recovery_score
        self.history_resources = deque(maxlen=4)
        self.action = REFERENCE
        self.impact = (0, 0)
        self.stats = Counter()

    def budgets(self, cpu, wire):
        past = self.history_resources
        if not self.use_prediction or not past:
            return [(cpu, wire)] * self.lookahead
        prior_cpu, prior_wire, arrivals_cpu, arrivals_wire = zip(*past)
        # Persistence with a lower envelope and a bounded reserve for unseen critical arrivals.
        next_cpu = min(cpu, *prior_cpu)
        next_wire = min(wire, *prior_wire)
        reserve_cpu = min(next_cpu // 4, round(mean(arrivals_cpu)))
        reserve_wire = min(next_wire // 4, round(mean(arrivals_wire)))
        return [(cpu, wire)] + [(next_cpu-reserve_cpu, next_wire-reserve_wire)] * (self.lookahead-1)

    def choose(self, queue, ordered, now, cpu, wire, received, slow, ledger, debt, critical_work):
        budgets = self.budgets(cpu, wire)
        self.history_resources.append((cpu, wire, *critical_work))
        self.action, self.impact = REFERENCE, (0, 0)
        critical = [r for r in queue if r.intent.category == 0]
        if not cpu or not wire or not any(now < r.deadline <= now+self.lookahead for r in critical):
            return
        prior = {r.channel: received[r.channel].version for r in queue if r.channel in received}
        snapshot_min = {}
        for r in queue:
            if r.intent.semantics == "latest_snapshot":
                snapshot_min[r.channel] = min(r.version, snapshot_min.get(r.channel, r.version))
        reference = self.project(ordered, now, budgets, prior, slow, ledger, debt, REFERENCE)
        self.stats["scored_slots"] += 1
        if all(r.request_id in reference for r in critical if now < r.deadline <= now+self.lookahead):
            return
        cpu_pressure = sum(r.cost for r in queue) / max(1, sum(c for c, _ in budgets))
        wire_pressure = sum(r.size for r in queue) / max(1, sum(b for _, b in budgets))
        next_critical = {(r.channel, r.predecessor) for r in critical
                         if r.version and now < r.deadline <= now+self.lookahead}
        options = {}
        for r in ordered:
            if r.client in slow:
                continue
            version = prior.get(r.channel, 0)
            action = None
            if (r.version and r.intent.category == 0 and r.predecessor == version
                    and (r.channel, r.version) in next_critical):
                action = "predecessor"
            elif (self.bottleneck_actions and wire_pressure >= cpu_pressure
                  and snapshot_min.get(r.channel) == r.version and base_verified(r, version)):
                action = "delta"
            elif (self.bottleneck_actions and r.intent.category == 2 and r.intent.mode != "immediate"
                  and now-r.arrival < 2 and debt[r.tenant] < 4
                  and now+2 <= min(r.deadline, r.expiry or r.deadline)
                  and not super().defer(r, now, cpu, debt[r.tenant])):
                action = "defer"
            if action and len(options.setdefault(action, [])) < 2:
                options[action].append(Action(action, r.request_id))
        choices = [candidate for group in options.values() for candidate in group]
        if not self.recovery_score:
            if choices:
                self.action = choices[0]
        else:
            best = (0, 0)
            for action in choices:
                completed = self.project(ordered, now, budgets, prior, slow, ledger, debt, action)
                recovered = len(completed - reference)
                displaced = len(reference - completed)
                score = recovered - displaced, -displaced
                if score > best:
                    best = score
                    self.action, self.impact = action, (recovered, displaced)
        if self.action != REFERENCE:
            self.stats[self.action.kind] += 1

    def project(self, ordered, now, budgets, prior, slow, ledger, debt, action):
        versions = dict(prior)
        fingerprints = {}
        waiting = list(ordered)
        hit = set()
        ordered_first = action.kind == "predecessor"
        if ordered_first:
            waiting.sort(key=lambda r: r.request_id != action.request_id)
        for offset, (cpu, wire) in enumerate(budgets):
            if offset == 1 and ordered_first:
                pending = {r.request_id for r in waiting}
                waiting = [r for r in ordered if r.request_id in pending]
            remaining = []
            oldest = {}
            for r in waiting:
                if r.intent.semantics == "latest_snapshot":
                    oldest[r.channel] = min(r.version, oldest.get(r.channel, r.version))
            for r in waiting:
                t = now + offset
                version = versions.get(r.channel, 0)
                txn = r.intent.semantics == "transactional"
                snapshot = r.intent.semantics == "latest_snapshot"
                known = fingerprints.get(r.identity, ledger.get(r.identity)) if txn else None
                if known is not None and known != r.fingerprint:
                    continue
                unavailable = (r.client in slow or
                               (snapshot and r.version != oldest[r.channel]) or
                               (r.version and not snapshot and known is None and r.predecessor != version))
                planned = offset == 0 and r.request_id == action.request_id
                if unavailable or (planned and action.kind == "defer") or (
                    offset == 0 and super().defer(r, t, cpu, debt[r.tenant])
                ):
                    remaining.append(r)
                    continue
                delta = planned and action.kind == "delta" and base_verified(r, version)
                cost = 1 if known is not None else r.cost
                size = 64 if known is not None else max(1, r.size // 4) if delta else r.size
                if cost > cpu or size > wire:
                    remaining.append(r)
                    continue
                cpu -= cost
                wire -= size
                if r.version and known is None:
                    versions[r.channel] = r.version
                if txn:
                    fingerprints[r.identity] = r.fingerprint
                if r.intent.category == 0 and t+1 <= r.deadline:
                    hit.add(r.request_id)
            waiting = remaining
        return hit

    def select_delta(self, r, prior):
        return self.action == Action("delta", r.request_id) and base_verified(r, prior)

    def defer(self, r, t, cpu, debt):
        return self.action == Action("defer", r.request_id) or super().defer(r, t, cpu, debt)


