from collections import Counter
from dataclasses import replace
import unittest

from iacax.engine import Slot, Trace, simulate
from iacax.model import Intent, Request
from iacax.policy import ABLATIONS, BASELINES, Policy
from iacax.workload import SCENARIOS, TRANSACTION, SNAPSHOT, OPTIONAL, generate


def req(rid="1", intent=TRANSACTION, arrival=0, version=0, key="k", **kwargs):
    return Request(rid, "t", "c", "s", intent, 0, arrival, 100, 1, version,
                   max(0, version - 1), key, **kwargs)


def run(requests, slots=None, policy="fifo", **kwargs):
    return simulate(Trace(tuple(requests), tuple(slots or [Slot(4, 500)] * 5), **kwargs),
                    Policy(policy))


class Contracts(unittest.TestCase):
    def test_contradictions(self):
        cases = [dict(semantics="transactional", reliability="must_record", may_drop=True),
                 dict(semantics="event", reliability="must_ack", may_coalesce=True),
                 dict(semantics="optional", reliability="guaranteed"),
                 dict(semantics="latest_snapshot", reliability="best_effort")]
        for case in cases:
            with self.subTest(case=case), self.assertRaises(ValueError):
                Intent(latency=1, **case)

    def test_bad_requests(self):
        for change in (dict(size=-1), dict(arrival="zero"), dict(expiry=0),
                       dict(predecessor=1), dict(key=""), dict(intent=None)):
            with self.subTest(change=change), self.assertRaises(ValueError):
                replace(req(), **change)


class Simulator(unittest.TestCase):
    def test_single_timeline(self):
        result = run([req()])
        self.assertEqual(result.outcomes, {"1": ("acknowledged", 0)})
        self.assertEqual(result.series[0][9:11], (1, 100))
        self.assertEqual([e[2] for e in result.audit],
                         ["offered", "admitted", "sent", "committed", "ack_attempt", "acknowledged"])

    def test_duplicate_and_conflict(self):
        result = run([req(), req("2", arrival=1), replace(req("3", arrival=2), size=101)])
        self.assertEqual(len(result.ledger), 1)
        self.assertEqual(result.outcomes["2"], ("acknowledged", 1))
        self.assertEqual(result.outcomes["3"], ("conflict", 2))

    def test_missing_ack_and_recovery(self):
        for restore in (True, False):
            result = run([req()], [Slot(4, 500, lose_ack=True),
                       Slot(4, 500, disconnected=True), Slot(4, 500, lose_ack=not restore)])
            self.assertEqual(len(result.ledger), 1)
            self.assertEqual(result.outcomes["1"], ("acknowledged" if restore else "timeout", 2))

    def test_ordered_gap(self):
        event = Intent("event", "must_ack", 6)
        messages = [req("2", event, version=2), req("1", event, arrival=1, version=1)]
        result = run(messages)
        self.assertEqual(result.outcomes, {"1": ("delivered", 1), "2": ("delivered", 2)})
        self.assertEqual(run(messages[:1]).outcomes["2"][0], "outstanding")

    def test_stream_cannot_change_semantics(self):
        event = Intent("event", "must_ack", 6)
        requests = [req("1", event, version=1), req("2", SNAPSHOT, arrival=1, version=2)]
        result = run(requests, policy="reactive")
        self.assertEqual(result.outcomes["2"], ("rejected", 1))
        self.assertEqual([row[3] for row in result.audit if row[2] == "sent"], ["full"])

    def test_delta_fallback(self):
        requests = [req(str(v), SNAPSHOT, arrival=t, version=v) for t, v in enumerate([1, 2, 4])]
        result = run(requests, policy="reactive")
        self.assertEqual([row[3] for row in result.audit if row[2] == "sent"],
                         ["full", "delta", "full"])

    def test_stale_and_late_transaction(self):
        result = run([req(), replace(req("2", SNAPSHOT, version=1), stream="stock")],
                     [Slot(0, 0)] * 15 + [Slot(4, 500)])
        self.assertEqual(result.outcomes["2"], ("stale", 15))
        self.assertEqual(result.outcomes["1"], ("acknowledged", 15))

    def test_bounds(self):
        result = run([req(), req("2", key="b")], [Slot(0, 0)], queue_bytes=100)
        self.assertEqual(result.outcomes["1"][0], "outstanding")
        self.assertEqual(result.outcomes["2"][0], "rejected")

    def test_invalid_forecast(self):
        trace = generate("flash", 42, 80)
        self.assertEqual(simulate(trace, Policy("psis", forecasting="missing")),
                         simulate(trace, Policy("psis", forecasting="missing")))
        policy = Policy("psis")
        policy.level = float("nan")
        result = simulate(trace, policy)
        self.assertTrue(result.ledger)
        self.assertEqual(len(result.outcomes), len(trace.requests))

    def test_action_mask_exhaustive_small(self):
        for k, intent in enumerate((TRANSACTION, SNAPSHOT, OPTIONAL,
                                    replace(OPTIONAL, may_drop=False, drop_percent=0))):
            for cpu in (0, 4):
                for connected in (False, True):
                    for name in (*BASELINES, "psis", *ABLATIONS):
                        with self.subTest(k=k, cpu=cpu, connected=connected, policy=name):
                            requests = [req(str(i), intent, version=i if k == 1 else 0,
                                            key=str(i), expiry=1) for i in range(1, 5)]
                            result = run(requests, [Slot(cpu, 400, not connected)] * 3,
                                         policy=name, queue_limit=3)
                            outcomes = Counter(o for o, _ in result.outcomes.values())
                            self.assertEqual(sum(outcomes.values()), 4)
                            self.assertLessEqual(outcomes["dropped"] + outcomes["coalesced"],
                                                 4 * intent.drop_percent // 100)
                            if k == 0:
                                self.assertEqual(outcomes["acknowledged"], len(result.ledger))
                            self.assertTrue(all(0 <= row[7] <= 3 and row[9] <= cpu
                                                for row in result.series))

    def test_seeded_stress_replay(self):
        for scenario in SCENARIOS:
            trace = generate(scenario, 17, 80)
            self.assertEqual(simulate(trace, Policy("psis")), simulate(trace, Policy("psis")))
            for name in ("fifo", "priority"):
                result = simulate(trace, Policy(name))
                self.assertEqual(len(result.outcomes), len(trace.requests))



