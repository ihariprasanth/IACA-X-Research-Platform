"""Versioned, loopback-only opt-in service. Legacy staged sources remain frozen."""
import argparse
from collections import OrderedDict
import socket
from http.server import ThreadingHTTPServer
from pathlib import Path
from threading import BoundedSemaphore, Lock
from time import perf_counter
from uuid import uuid4

from staged.dispatch import BATCH, Dispatch, PROMOTION_WINDOW_MS
from staged.server import Handler, Server
from platform_lab.store import DurableInventory


POLICIES = ("fifo", "edf", "psis", "gated", "shadow")


class GuardedDispatch(Dispatch):
    def __init__(self, inventory, mode):
        self.mode = mode
        self.next_background = 0.
        super().__init__(inventory, "psis" if mode in {"gated", "shadow"} else mode)

    def select(self, now):
        ranked = super().select(now)
        if self.mode not in {"gated", "shadow"}:
            return ranked
        background = next((stage for stage in ranked if stage.kind == "snapshot"), None)
        # Reserve a background opportunity when reads have waited and the cooldown has elapsed.
        if background and now-background.operation.accepted >= .040 and now >= self.next_background:
            if self.mode == "gated":
                self.next_background = now+.040
                return [background, *(stage for stage in ranked if stage is not background)]
            return ranked
        if BATCH < 2 or any(stage.kind == "confirm" and self.ready(stage) for stage in ranked):
            return ranked
        urgent = [stage for stage in ranked if stage.kind == "reserve"
                  and .012 <= stage.operation.deadline-now <= PROMOTION_WINDOW_MS/1000]
        if not urgent:
            return ranked
        reserve = min(urgent, key=lambda stage: stage.operation.deadline)
        confirm = next((stage for stage in ranked if stage.operation is reserve.operation
                        and stage.kind == "confirm"), None)
        if confirm is None:
            return ranked
        self.counters["pair_opportunities"] += 1
        if self.mode == "shadow":
            return ranked
        self.counters["paired_promotions"] += 1
        return [reserve, confirm, *(stage for stage in ranked if stage not in (reserve, confirm))]


class VersionedHandler(Handler):
    protocol_version = "HTTP/1.1"
    routes = {"/v1/checkout": "/api/staged/checkout", "/v1/snapshot": "/api/staged/snapshot"}

    def route(self, method):
        self.trace_id = uuid4().hex
        self.begin = perf_counter()
        if self.path in self.routes:
            self.path = self.routes[self.path]
            method()
            return
        if method.__name__ == "do_GET" and self.check_origin():
            if self.path.startswith("/v1/traces/"):
                key = self.path.removeprefix("/v1/traces/")
                with self.server.trace_lock:
                    row = self.server.traces.get(key)
                self.reply(200 if row else 404, row or {"outcome": "trace_not_found"})
            elif self.path == "/v1/metrics":
                dispatch = self.server.dispatch
                with dispatch.condition:
                    metrics = {"policy": dispatch.mode, "queued_jobs": len(dispatch.queue),
                               **dispatch.counters}
                self.reply(200, metrics)
            elif self.path == "/healthz":
                self.reply(200, {"status": "alive", "policy": self.server.dispatch.mode})
            else:
                self.reply(404, {"outcome": "not_found"})
        elif method.__name__ != "do_GET":
            # Validation errors can leave unread request bodies on persistent connections.
            self.close_connection = True
            self.reply(404, {"outcome": "not_found"})

    def do_GET(self):
        self.route(super().do_GET)

    def do_POST(self):
        self.route(super().do_POST)

    def end_headers(self):
        if self.close_connection:
            self.send_header("Connection", "close")
        super().end_headers()

    def reply(self, status, data, kind="application/json"):
        if self.command == "POST" and status >= 400:
            self.close_connection = True
        if self.path in self.routes.values():
            timing = data.get("timing", {})
            row = {"trace_id": self.trace_id, "status": status, "outcome": data.get("outcome", "snapshot"),
                   "path": self.path, "handler_ms": (perf_counter()-self.begin)*1000,
                   "timing": timing, "queue_ms": data.get("queue_ms")}
            with self.server.trace_lock:
                traces = self.server.traces
                traces[self.trace_id] = row
                if len(traces) > 256:
                    traces.popitem(last=False)
            data = {**data, "trace_id": self.trace_id, "handler_ms": row["handler_ms"]}
        super().reply(status, data, kind)


class LabServer(Server):
    def __init__(self, port, inventory, policy, *, keepalive=True):
        self.slots = BoundedSemaphore(32)
        self.trace_lock = Lock()
        self.traces = OrderedDict()
        handler = VersionedHandler if keepalive else CloseHandler
        ThreadingHTTPServer.__init__(self, ("127.0.0.1", port), handler)
        try:
            self.dispatch = GuardedDispatch(inventory, policy)
        except Exception:
            self.server_close()
            raise


    def get_request(self):
        client, address = super().get_request()
        client.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        return client, address


class CloseHandler(VersionedHandler):
    protocol_version = "HTTP/1.0"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8770)
    parser.add_argument("--db", type=Path, default=Path("results/platform-lab.sqlite3"))
    parser.add_argument("--policy", choices=POLICIES, default="psis")
    args = parser.parse_args()
    args.db.parent.mkdir(parents=True, exist_ok=True)
    store = DurableInventory(args.db)
    try:
        with LabServer(args.port, store, args.policy) as server:
            print(f"http://127.0.0.1:{server.server_port}/healthz", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
    finally:
        store.db.close()


if __name__ == "__main__":
    main()




