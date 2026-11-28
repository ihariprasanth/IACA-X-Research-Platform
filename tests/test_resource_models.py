import unittest

from experiments.slot_engine import simulate as admission
from experiments.worker_engine import simulate as workers
from iacax.benchmark import audit
from iacax.engine import Slot, Trace, simulate
from iacax.model import Request
from iacax.policy import Policy
from iacax.workload import TRANSACTION, SNAPSHOT, generate


class ResourceModels(unittest.TestCase):
    def test_legacy_parity(self):
        trace = generate("flash", 44, 90)
        expected = simulate(trace, Policy("psis"))
        self.assertEqual(admission(trace, Policy("psis"), 0), expected)
        self.assertEqual(workers(trace, Policy("psis"), 1), expected)

    def test_indivisible_work_and_critical_admission(self):
        items = tuple(Request(f"s{i}", "shop", "client", f"product{i}", SNAPSHOT,
                              0, 0, 500, 2, version=1) for i in range(4))
        checkout = Request("z", "shop", "client", "orders", TRANSACTION,
                           0, 0, 500, 4, key="checkout")
        trace = Trace((*items, checkout), (Slot(6, 3000), Slot(6, 3000)), queue_limit=4)
        baseline = simulate(trace, Policy("fifo"))
        protected = admission(trace, Policy("fifo"), .25)
        audit(trace, protected)
        self.assertEqual(baseline.outcomes["z"][0], "rejected")
        self.assertEqual(protected.outcomes["z"][0], "acknowledged")
        fragment = Trace((checkout,), trace.slots)
        self.assertEqual(workers(fragment, Policy("fifo"), 2).outcomes["z"][0], "outstanding")
        self.assertEqual(workers(fragment, Policy("fifo"), 1).outcomes["z"][0], "acknowledged")

