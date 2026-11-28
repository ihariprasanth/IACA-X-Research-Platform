from collections import Counter
from dataclasses import replace
import unittest

from experiments.dependency import DependencyPSIS
from experiments.dependency_trial import trace_for
from experiments.recovery import Action, REFERENCE
from experiments.recovery_engine import simulate
from iacax.benchmark import audit
from iacax.model import Request
from iacax.policy import Policy
from iacax.workload import OPTIONAL, SNAPSHOT, TRANSACTION


def req(rid, intent, stream, version=0):
    return Request(rid, "t", "c", stream, intent, 0, 0, 100, 1,
                   version, max(0, version-1), rid)


class DependencyPromotion(unittest.TestCase):
    def test_only_ready_fitting_predecessor_is_eligible(self):
        c0 = replace(TRANSACTION, latency=1)
        first = req("first", c0, "chain", 1)
        second = req("second", c0, "chain", 2)
        optional = req("opt", replace(OPTIONAL, mode="immediate"), "background")
        p = DependencyPSIS()
        queue = [second, optional, first]
        cases = [(queue, 200, {}, Action("predecessor", "first")),
                 (queue, 50, {}, REFERENCE),
                 (queue[0:2], 200, {}, REFERENCE),
                 (queue, 200, {first.identity: ("conflict",)}, REFERENCE)]
        for order, wire, ledger, expected in cases:
            p.choose(order, order, 0, 1, wire, {}, frozenset(), ledger, Counter(), (0, 0))
            self.assertEqual(p.action, expected)

    def test_psis_delta_predicate_and_no_dependency_parity(self):
        policy = DependencyPSIS()
        snapshot = req("stock", SNAPSHOT, "stock", 2)
        self.assertTrue(policy.select_delta(snapshot, 1))
        self.assertFalse(policy.select_delta(snapshot, 0))
        self.assertFalse(policy.select_delta(replace(snapshot, intent=replace(SNAPSHOT, may_delta=False)), 1))
        trace = trace_for("flash", 991)
        self.assertEqual(simulate(trace, policy), simulate(trace, Policy("psis")))
        self.assertFalse(policy.stats)

    def test_seeded_dependency_replay_and_shield(self):
        trace = trace_for("mixed", 991)
        for scored in (True, False):
            first = simulate(trace, DependencyPSIS(scored=scored))
            self.assertEqual(first, simulate(trace, DependencyPSIS(scored=scored)))
            audit(trace, first)

