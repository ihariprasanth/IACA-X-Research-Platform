from collections import Counter
from dataclasses import replace
import unittest

from experiments.recovery import Action, Recovery, REFERENCE, base_verified
from experiments.recovery_engine import simulate
from experiments.recovery_trial import workload
from iacax.benchmark import audit
from iacax.engine import Slot, Trace, simulate as canonical
from iacax.model import Request
from iacax.policy import Policy
from iacax.workload import OPTIONAL, SNAPSHOT, TRANSACTION


def request(rid, intent, size=100, cost=1, version=0, arrival=0, stream=None):
    return Request(rid, "tenant", "client", stream or rid, intent, arrival, arrival,
                   size, cost, version, max(0, version-1), rid)


def choose(policy, ordered, wire=500, cpu=5, now=0, received=None, debt=None):
    policy.choose(ordered, ordered, now, cpu, wire, received or {}, frozenset(), {},
                  debt or Counter(), (0, 0))
    return policy.action


class DeadlineRecovery(unittest.TestCase):
    def test_conservative_forecast_has_no_future_access(self):
        policy = Recovery(horizon=3)
        policy.history_resources.extend([(10, 1000, 5, 600), (8, 800, 8, 600)])
        self.assertEqual(policy.budgets(12, 1200), [(12, 1200), (6, 600), (6, 600)])
        flat = Recovery(horizon=3, prediction=False)
        flat.history_resources.extend(policy.history_resources)
        self.assertEqual(flat.budgets(12, 1200), [(12, 1200)]*3)

    def test_verified_delta_recovers_wire_contention(self):
        base = request("old", SNAPSHOT, version=1, stream="stock")
        snapshot = request("stock2", SNAPSHOT, size=300, version=2, stream="stock")
        critical = request("pay", replace(TRANSACTION, latency=1), size=200)
        policy = Recovery()
        self.assertEqual(choose(policy, [snapshot, critical], wire=400,
                                received={base.channel: base}), Action("delta", "stock2"))
        self.assertEqual(policy.impact, (1, 0))
        self.assertTrue(policy.select_delta(snapshot, 1))
        self.assertFalse(policy.select_delta(snapshot, 0))
        self.assertFalse(base_verified(snapshot, 2))
        self.assertFalse(base_verified(replace(snapshot, intent=replace(SNAPSHOT, may_delta=False)), 1))
        self.assertEqual(choose(Recovery(), [snapshot, critical], wire=400), REFERENCE)

    def test_optional_deferral_is_bounded_and_respects_debt_and_expiry(self):
        optional = request("opt", OPTIONAL)
        critical = request("pay", replace(TRANSACTION, latency=1))
        policy = Recovery()
        self.assertEqual(choose(policy, [optional, critical], cpu=1), Action("defer", "opt"))
        self.assertEqual(policy.impact, (1, 0))
        self.assertEqual(choose(Recovery(), [optional, critical], cpu=1, debt=Counter(tenant=4)),
                         REFERENCE)
        self.assertEqual(choose(Recovery(), [replace(optional, expiry=1), critical], cpu=1),
                         REFERENCE)
        late = replace(critical, produced=2, arrival=2)
        self.assertEqual(choose(Recovery(), [optional, late], cpu=1, now=2), REFERENCE)

    def test_only_present_eligible_predecessor_promoted(self):
        intent = replace(TRANSACTION, latency=1)
        first = request("first", intent, version=1, stream="chain")
        second = request("second", intent, version=2, stream="chain")
        filler = request("filler", replace(OPTIONAL, mode="immediate"))
        self.assertEqual(choose(Recovery(), [second, filler, first], cpu=1),
                         Action("predecessor", "first"))
        self.assertEqual(choose(Recovery(), [second, filler], cpu=1), REFERENCE)

    def test_runtime_delta_and_causal_prefix(self):
        class SnapshotFirst(Recovery):
            def rank(self, r, t, service, debt):
                return r.intent.category == 0, r.arrival, r.request_id

        base = request("base", SNAPSHOT, version=1, stream="stock")
        stock = request("stock2", SNAPSHOT, version=2, stream="stock", size=300, arrival=1)
        pay = request("pay", replace(TRANSACTION, latency=1), size=200, arrival=1)
        common = (Slot(5, 400), Slot(5, 400))
        traces = [Trace((base, stock, pay), common + tail)
                  for tail in ((Slot(0, 0),)*3, (Slot(15, 2000),)*3)]
        runs = [simulate(trace, SnapshotFirst()) for trace in traces]
        for trace, result in zip(traces, runs):
            audit(trace, result)
            self.assertEqual(result.outcomes["pay"], ("acknowledged", 1))
            self.assertIn((1, "stock2", "sent", "delta", 75, 1), result.audit)
        self.assertEqual([event for event in runs[0].audit if event[0] < 2],
                         [event for event in runs[1].audit if event[0] < 2])

    def test_canonical_parity_and_deterministic_replay(self):
        trace = workload("mixed", 899)
        args = {"alpha": .2, "threshold": .6}
        self.assertEqual(canonical(trace, Policy("psis", **args)),
                         simulate(trace, Policy("psis", **args)))
        a = simulate(trace, Recovery(**args))
        b = simulate(trace, Recovery(**args))
        self.assertEqual(a, b)
        audit(trace, a)


