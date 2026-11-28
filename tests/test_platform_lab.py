from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Thread
import unittest
from unittest.mock import patch

from staged.dispatch import Dispatch, Operation, Stage
from platform_lab.server import GuardedDispatch

from iacax.engine import Slot, Trace, simulate
from iacax.policy import Policy
from platform_lab.client import Client
from platform_lab.replay import load, reference
from platform_lab.server import LabServer
from platform_lab.store import DurableInventory


class RoadmapTests(unittest.TestCase):
    def test_recovery_compensates_once_and_keeps_tombstone(self):
        clock=[0.]
        with TemporaryDirectory() as folder:
            path=Path(folder)/"state.db"
            store=DurableInventory(path, stock=8, ttl=2, clock=lambda:clock[0])
            self.assertEqual(store.reserve("first", 3),"new")
            store.db.close()
            clock[0]=3.
            store=DurableInventory(path, stock=8, ttl=2, clock=lambda:clock[0])
            try:
                self.assertEqual(store.snapshot()["available"],8)
                self.assertEqual(store.reconcile(),0)
                self.assertFalse(store.confirm("first",3))
                self.assertEqual(store.reserve("first",3),"reservation_expired")
                self.assertEqual(store.reserve("first",4),"key_conflict")
            finally:
                store.db.close()

    def test_versioned_api_keepalive_trace_and_replay(self):
        store=DurableInventory(":memory:",stock=8)
        try:
            with LabServer(0,store,"gated") as server:
                thread=Thread(target=server.serve_forever,kwargs={"poll_interval":.01})
                thread.start()
                try:
                    with Client(server.server_port) as client:
                        ok,result=client.checkout("key",2)
                        self.assertEqual(ok,201)
                        sock=client.conn.sock
                        self.assertFalse(result["replayed"])
                        code,trace=client.request("/v1/traces/"+result["trace_id"])
                        self.assertEqual(code,200)
                        self.assertIs(client.conn.sock,sock)
                        self.assertIn("confirm_wait_ms",trace["timing"])
                        self.assertTrue(client.checkout("key",2)[1]["replayed"])
                        self.assertEqual(client.checkout("key",3)[0],409)
                        self.assertEqual(client.request("/v1/snapshot")[1]["available"],6)
                finally:
                    server.shutdown()
                    thread.join()
            self.assertEqual(store.audit()["unique_reservations"],1)
        finally:
            store.db.close()

    def test_independent_fifo_reference_on_sanitized_trace(self):
        trace=load(Path("examples/sanitized_replay.csv"))
        trace=Trace(trace.requests,tuple(Slot(slot.cpu,100000) for slot in trace.slots))
        expected=reference([(r.arrival,r.request_id,r.cost) for r in trace.requests],
                           [slot.cpu for slot in trace.slots])
        result=simulate(trace,Policy("fifo"))
        self.assertEqual(expected,{rid:t for rid,(status,t) in result.outcomes.items()
                                   if status=="acknowledged"})


    def test_promotion_keeps_pair_together_and_yields_to_aged_background(self):
        dispatch = GuardedDispatch.__new__(GuardedDispatch)
        dispatch.mode = "gated"
        dispatch.next_background = 0
        dispatch.counters = Counter()
        urgent = Operation("urgent",1,0.9,1.05)
        regular = Operation("ordinary",1,1.0,1.14)
        reserve, successor = Stage("reserve",urgent,None), Stage("confirm",urgent,None)
        other = Stage("reserve",regular,None)
        ranked = [other,successor,reserve]
        with patch.object(Dispatch,"select",return_value=ranked):
            self.assertEqual(dispatch.select(1.0)[:2],[reserve,successor])
            dispatch.mode = "shadow"
            self.assertEqual(dispatch.select(1.0),ranked)
        dispatch.mode = "gated"
        background = Stage("snapshot",Operation("",0,.90,1.08),None)
        with patch.object(Dispatch,"select",return_value=[*ranked,background]):
            self.assertIs(dispatch.select(1.0)[0],background)
        self.assertEqual(dispatch.counters["paired_promotions"],1)
