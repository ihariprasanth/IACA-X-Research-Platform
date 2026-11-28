"""Bounded dependency promotion with unchanged canonical snapshot representation."""
from experiments.recovery import Action, REFERENCE, Recovery, base_verified
from iacax.policy import Policy


class DependencyPSIS(Recovery):
    """Reuse the isolated engine hooks while retaining PSIS admission and transforms."""

    def __init__(self, *, horizon=3, scored=True, **parameters):
        super().__init__(horizon=horizon, **parameters)
        self.scored = scored

    def choose(self, queue, ordered, now, cpu, wire, received, slow, ledger, debt, critical_work):
        self.action, self.impact = REFERENCE, (0, 0)
        if not cpu or not wire:
            return
        # In unstructured workloads this index stays empty and no rollout runs.
        successors = {}
        end = now + self.lookahead
        for r in ordered:
            if (r.intent.category == 0 and r.intent.semantics != "latest_snapshot"
                    and r.predecessor and now < r.deadline <= end and r.client not in slow):
                key = r.channel, r.predecessor
                successors[key] = min(r.deadline, successors.get(key, end))
        if not successors:
            return
        candidates = []
        for position, r in enumerate(ordered):
            due = successors.get((r.channel, r.version))
            if (position == 0 or due is None or r.intent.category != 0
                    or r.client in slow or r.cost > cpu or r.size > wire
                    or r.intent.semantics == "latest_snapshot"
                    or (r.intent.semantics == "transactional" and r.identity in ledger)):
                continue
            receiver = received.get(r.channel)
            prior = receiver.version if receiver else 0
            if prior == r.predecessor:
                candidates.append((due, position, r.request_id))
        if not candidates:
            return
        candidates = sorted(candidates)[:2]
        if not self.scored:
            self.action = Action("predecessor", candidates[0][2])
        else:
            prior = {channel: entry.version for channel, entry in received.items()
                     if entry.version}
            self.stats["scored_slots"] += 1
            reference = self.rollout(ordered, now, cpu, wire, prior, slow, ledger, debt, "")
            best = (0, 0)
            for _, _, rid in candidates:
                projected = self.rollout(ordered, now, cpu, wire, prior, slow, ledger, debt, rid)
                recovered = len(projected - reference)
                displaced = len(reference - projected)
                score = recovered-displaced, -displaced
                if score > best:
                    best = score
                    self.action, self.impact = Action("predecessor", rid), (recovered, displaced)
        if self.action != REFERENCE:
            self.stats["predecessor"] += 1

    def select_delta(self, r, prior):
        return base_verified(r, prior)

    def rollout(self, ordered, now, cpu_budget, wire_budget, prior, slow, ledger, debt, priority):
        """Project the present queue only, repeating the observed budgets for three slots."""
        versions = dict(prior)
        committed = {}
        waiting = {r.request_id for r in ordered}
        hits = set()
        for offset in range(self.lookahead):
            cpu, wire = cpu_budget, wire_budget
            t = now + offset
            oldest = {}
            for r in ordered:
                if r.request_id in waiting and r.intent.semantics == "latest_snapshot":
                    oldest[r.channel] = min(r.version, oldest.get(r.channel, r.version))
            scan = sorted(ordered, key=lambda r: r.request_id != priority) if priority and offset == 0 else ordered
            for r in scan:
                if r.request_id not in waiting or r.client in slow:
                    continue
                previous = versions.get(r.channel, 0)
                txn = r.intent.semantics == "transactional"
                snapshot = r.intent.semantics == "latest_snapshot"
                record = committed.get(r.identity, ledger.get(r.identity)) if txn else None
                if record is not None and record != r.fingerprint:
                    waiting.remove(r.request_id)
                    continue
                if (snapshot and r.version != oldest[r.channel]) or (
                    r.version and not snapshot and record is None and previous != r.predecessor
                ):
                    continue
                if Policy.defer(self, r, t, cpu, debt[r.tenant]):
                    continue
                cost = 1 if record is not None else r.cost
                size = 64 if record is not None else max(1, r.size//4) if base_verified(r, previous) else r.size
                if cost > cpu or size > wire:
                    continue
                cpu -= cost
                wire -= size
                waiting.remove(r.request_id)
                if r.version and record is None:
                    versions[r.channel] = r.version
                if txn:
                    committed[r.identity] = r.fingerprint
                if r.intent.category == 0 and t+1 <= r.deadline:
                    hits.add(r.request_id)
        return hits


