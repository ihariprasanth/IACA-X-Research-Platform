"""Opt-in, loopback-only HTTP API for the staged inventory experiment."""
import argparse
from http.server import ThreadingHTTPServer
import json
from pathlib import Path
import re
from threading import BoundedSemaphore

from demo.server import Handler as LoopbackHandler, MAX_BODY
from staged.dispatch import Dispatch, POLICIES
from staged.store import Inventory


class Handler(LoopbackHandler):
    def do_GET(self):
        if not self.check_origin():
            return
        if self.path == "/healthz":
            self.reply(200, {"status": "alive", "policy": self.server.dispatch.name})
        elif self.path == "/api/staged/snapshot":
            self.reply(*self.server.dispatch.submit())
        else:
            self.reply(404, {"outcome": "not_found"})

    def do_POST(self):
        if not self.check_origin():
            return
        if self.path != "/api/staged/checkout":
            self.reply(404, {"outcome": "not_found"})
            return
        if self.headers.get("Content-Type") != "application/json":
            self.reply(415, {"outcome": "json_required"})
            return
        sizes = self.headers.get_all("Content-Length") or []
        if (self.headers.get("Transfer-Encoding") or len(sizes) != 1
                or not re.fullmatch(r"[0-9]{1,8}", sizes[0])):
            self.reply(400, {"outcome": "invalid_length"})
            return
        length = int(sizes[0])
        if length > MAX_BODY:
            self.reply(413, {"outcome": "body_too_large"})
            return
        try:
            raw = self.rfile.read(length)
            if len(raw) != length:
                raise ValueError
            data = json.loads(raw)
            if not isinstance(data, dict) or set(data) != {"key", "quantity"}:
                raise ValueError
            key, quantity = data["key"], data["quantity"]
            if (type(key) is not str or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", key)
                    or type(quantity) is not int or not 1 <= quantity <= 10):
                raise ValueError
        except (ValueError, RecursionError):
            self.reply(400, {"outcome": "invalid_checkout"})
            return
        self.reply(*self.server.dispatch.submit(key, quantity))


class Server(ThreadingHTTPServer):
    request_queue_size = 48

    def __init__(self, port, inventory, policy, *, eager=True):
        self.slots = BoundedSemaphore(32)
        super().__init__(("127.0.0.1", port), Handler)
        try:
            self.dispatch = Dispatch(inventory, policy, eager=eager)
        except Exception:
            self.server_close()
            raise

    def get_request(self):
        client, address = super().get_request()
        client.settimeout(2.5)
        return client, address

    def process_request(self, request, address):
        if not self.slots.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, address)
        except BaseException:
            self.slots.release()
            raise

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.slots.release()

    def server_close(self):
        try:
            super().server_close()
        finally:
            if hasattr(self, "dispatch"):
                self.dispatch.close()


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--port", type=int, default=8769)
    cli.add_argument("--policy", choices=POLICIES, default="dependency")
    cli.add_argument("--db", type=Path, default=Path("results/staged-demo.sqlite3"))
    cli.add_argument("--fixed-tick", action="store_true", help="Always wait one dispatch tick")
    args = cli.parse_args()
    args.db.parent.mkdir(parents=True, exist_ok=True)
    store = Inventory(args.db)
    try:
        with Server(args.port, store, args.policy, eager=not args.fixed_tick) as server:
            print(f"Staged API: http://127.0.0.1:{server.server_port}/healthz", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass
    finally:
        store.db.close()


if __name__ == "__main__":
    main()


