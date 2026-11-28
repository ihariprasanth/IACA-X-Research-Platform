import unittest

from iacax.benchmark import audit, summarize
from iacax.engine import simulate
from iacax.policy import BASELINES, Policy
from iacax.workload import generate


class Benchmark(unittest.TestCase):
    def test_comparators_share_offered_cohorts(self):
        trace = generate("retry_storm", 9, 80)
        histories = []
        for name in (*BASELINES, "psis"):
            result = simulate(trace, Policy(name))
            audit(trace, result)
            rows = list(summarize(trace, result, {}, False))
            histories.append(tuple((r["category"], r["offered"], r["offered_bytes_per_s"])
                                   for r in rows))
        self.assertTrue(all(history == histories[0] for history in histories))

    def test_oracle_detects_forbidden_transaction_loss(self):
        trace = generate("steady", 4, 80)
        result = simulate(trace, Policy("psis"))
        request = next(r for r in trace.requests if r.intent.category == 0)
        result.audit.append((request.arrival, request.request_id, "dropped", "isolated forged action", 0, 0))
        with self.assertRaises(AssertionError):
            audit(trace, result)

