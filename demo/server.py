"""Bounded loopback HTTP demo with one durable synthetic stock stream."""
import argparse
from contextlib import ExitStack
import os
from collections import deque
import csv
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
from pathlib import Path
import re
import sqlite3
from threading import BoundedSemaphore, Lock


from demo.operations import Operations, read_tokens
from demo.scheduler import Scheduler
from demo.simulation import SimulationService

ROOT = Path(__file__).resolve().parents[1]
STATIC = {
    "/": ("demo/static/index.html", "text/html; charset=utf-8"),
    "/simulation.js": ("demo/static/simulation.js", "application/javascript; charset=utf-8"),
    "/app.js": ("demo/static/app.js", "application/javascript; charset=utf-8"),
    "/style.css": ("demo/static/style.css", "text/css; charset=utf-8"),
    "/figures/flash.svg": ("results/research/time_series.svg", "image/svg+xml"),
    "/figures/pareto.svg": ("results/research/pareto.svg", "image/svg+xml"),
}
MAX_BODY = 1024
LEDGER_LIMIT = 1000


class State:
    def __init__(self, filename):
        self.db = sqlite3.connect(filename, timeout=1, check_same_thread=False)
        self.lock = Lock()
        self.events = deque(maxlen=100)
        self.sequence = 0
        with self.db:
            self.db.execute("CREATE TABLE IF NOT EXISTS stock (id INTEGER PRIMARY KEY, quantity INTEGER, version INTEGER)")
            self.db.execute("INSERT OR IGNORE INTO stock VALUES (1, 25, 1)")
            self.db.execute("""CREATE TABLE IF NOT EXISTS receipts (
                key TEXT PRIMARY KEY, quantity INTEGER, status INTEGER, body TEXT
            )""")
        with (ROOT / "results/research/paired.csv").open(encoding="utf-8", newline="") as file:
            measured = [row for row in csv.DictReader(file)
                        if row["comparator"] in {"predictive", "edf", "reactive"}
                        and row["metric"] in {"p99_ms", "useful_fraction", "aoi_p95_ms", "bytes"}]
        self.benchmarks = {"source": "results/research/paired.csv", "rows": measured}

    def healthy(self):
        with self.lock:
            return bool(self.db.execute("SELECT 1").fetchone())

    def stock(self):
        quantity, version = self.db.execute("SELECT quantity, version FROM stock WHERE id=1").fetchone()
        return {"quantity": quantity, "version": version}

    def read(self, path):
        with self.lock:
            if path == "/api/snapshot":
                return self.stock()
            return {"events": list(reversed(self.events))}

    def mutate(self, path, body):
        with self.lock:
            if path == "/api/checkout":
                status, result = self.checkout(body)
            else:
                status, result = self.publish(body)
            self.sequence += 1
            self.events.append({"sequence": self.sequence, "operation": path.rsplit("/", 1)[1],
                                "status": status, "outcome": result["outcome"],
                                "version": result.get("version"), "replayed": result.get("replayed", False)})
            return status, result

    def checkout(self, body):
        key, n = body.get("key"), body.get("quantity")
        if (set(body) != {"key", "quantity"} or type(key) is not str
                or not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", key)
                or type(n) is not int or not 1 <= n <= 10):
            return 400, {"outcome": "invalid_checkout"}
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            entry = self.db.execute("SELECT quantity, status, body FROM receipts WHERE key=?", (key,)).fetchone()
            if entry:
                if entry[0] != n:
                    return 409, {"outcome": "key_conflict"}
                return entry[1], {**json.loads(entry[2]), "replayed": True}
            if self.db.execute("SELECT COUNT(*) FROM receipts").fetchone()[0] >= LEDGER_LIMIT:
                return 503, {"outcome": "ledger_full"}
            stock = self.stock()
            if n > stock["quantity"]:
                status, result = 409, {"outcome": "insufficient_stock", **stock}
            else:
                self.db.execute("UPDATE stock SET quantity=quantity-?, version=version+1 WHERE id=1", (n,))
                status, result = 201, {"outcome": "committed", **self.stock()}
            self.db.execute("INSERT INTO receipts VALUES (?, ?, ?, ?)", (key, n, status, json.dumps(result)))
        return status, {**result, "replayed": False}

    def publish(self, body):
        version, stock = body.get("expected_version"), body.get("quantity")
        if (set(body) != {"expected_version", "quantity"} or type(version) is not int
                or not 1 <= version <= 2**53 - 1 or type(stock) is not int or not 0 <= stock <= 100):
            return 400, {"outcome": "invalid_snapshot"}
        with self.db:
            updated = self.db.execute(
                "UPDATE stock SET quantity=?, version=version+1 WHERE id=1 AND version=?", (stock, version))
            current = self.stock()
            if not updated.rowcount:
                return 409, {"outcome": "version_conflict", **current}
        return 200, {"outcome": "published", **current}


class Server(ThreadingHTTPServer):
    request_queue_size = 16
    daemon_threads = False
    allow_reuse_address = False

    def __init__(self, port, state, policy="psis", operations=None):
        self.state = state
        self.operations = operations or Operations({"local": state})
        self.workers = BoundedSemaphore(8)
        super().__init__(("127.0.0.1", port), Handler)
        self.scheduler = Scheduler(policy)
        self.simulations = SimulationService()

    def server_close(self):
        super().server_close()
        if hasattr(self, "scheduler"):
            self.scheduler.close()

    def get_request(self):
        sock, address = super().get_request()
        sock.settimeout(2)
        return sock, address

    def process_request(self, request, address):
        if not self.workers.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, address)
        except BaseException:
            self.workers.release()
            raise

    def process_request_thread(self, request, address):
        try:
            super().process_request_thread(request, address)
        finally:
            self.workers.release()


class Handler(BaseHTTPRequestHandler):
    def handle(self):
        try:
            super().handle()
        except ConnectionError:
            pass

    def log_message(self, fmt, *args):
        pass

    def reply(self, status, data, kind="application/json"):
        if getattr(self, "tenant", None) is not None:
            self.server.operations.record(self.tenant, status)
        if kind == "application/json":
            data = json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        if status == 401:
            self.send_header("WWW-Authenticate", "Bearer")
        if status == 429:
            self.send_header("Retry-After", "1")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; object-src 'none'; frame-ancestors 'none'; base-uri 'none'")
        self.end_headers()
        self.wfile.write(data)

    def check_origin(self):
        host = f"127.0.0.1:{self.server.server_port}"
        origin = self.headers.get("Origin")
        if (self.headers.get("Host") != host or
                (origin is not None and origin != f"http://{host}")):
            self.reply(403, {"outcome": "loopback_origin_required"})
            return False
        return True

    def access(self):
        operations = self.server.operations
        self.tenant = operations.principal(self.headers.get("Authorization", ""))
        if self.tenant is None:
            self.reply(401, {"outcome": "authentication_required"})
            return False
        if not operations.permit(self.tenant):
            self.reply(429, {"outcome": "rate_limited"})
            return False
        return True

    def do_GET(self):
        if not self.check_origin():
            return
        path = self.path.split("?", 1)[0]
        if path in STATIC:
            file, kind = STATIC[path]
            self.reply(200, (ROOT / file).read_bytes(), kind)
            return
        if path == "/api/benchmarks":
            self.reply(200, self.server.state.benchmarks)
            return
        if path == "/healthz":
            self.reply(200, {"status": "alive"})
            return
        if path not in {"/api/snapshot", "/api/outcomes", "/api/scheduler", "/api/metrics", "/readyz"}:
            self.reply(404, {"outcome": "not_found"})
            return
        if not self.access():
            return
        operations = self.server.operations
        state = operations.states[self.tenant]
        scheduler = self.server.scheduler
        try:
            if path in ("/api/snapshot", "/api/outcomes"):
                self.reply(*scheduler.submit(path, lambda: (200, state.read(path)), self.tenant))
            elif path == "/api/scheduler":
                self.reply(200, scheduler.status(self.tenant))
            elif path == "/api/metrics":
                self.reply(200, {**operations.status(self.tenant), "scheduler": scheduler.status(self.tenant)})
            else:
                ready = scheduler.thread.is_alive() and state.healthy()
                self.reply(200 if ready else 503, {"status": "ready" if ready else "unready"})
        except sqlite3.Error:
            self.reply(503, {"outcome": "storage_unavailable"})

    def do_POST(self):
        if not self.check_origin():
            return
        if self.path not in ("/api/checkout", "/api/publish", "/api/simulate"):
            self.reply(404, {"outcome": "not_found"})
            return
        if not self.access():
            return
        if self.headers.get("Content-Type") != "application/json":
            self.reply(415, {"outcome": "json_required"})
            return
        sizes = self.headers.get_all("Content-Length") or []
        if self.headers.get("Transfer-Encoding") or len(sizes) != 1 or not re.fullmatch(r"[0-9]{1,8}", sizes[0]):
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
            body = json.loads(raw)
            if not isinstance(body, dict):
                raise ValueError
        except (ValueError, RecursionError):
            self.reply(400, {"outcome": "invalid_json"})
            return
        if self.path == "/api/simulate":
            self.reply(*self.server.simulations.run(body))
            return
        try:
            status, result = self.server.scheduler.submit(
                self.path, lambda: self.server.operations.states[self.tenant].mutate(self.path, body),
                self.tenant)
        except sqlite3.Error:
            self.reply(503, {"outcome": "storage_unavailable"})
            return
        self.reply(status, result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--policy", choices=("fifo", "edf", "psis"), default="psis")
    parser.add_argument("--db", type=Path, default=Path("results/local-demo.sqlite3"))
    parser.add_argument("--tenant-dir", type=Path, help="Enable bearer-authenticated tenant stores")
    args = parser.parse_args()
    with ExitStack() as cleanup:
        operations = None
        if args.tenant_dir:
            try:
                tokens = read_tokens(os.environ.get("IACAX_TENANT_TOKENS", ""))
            except ValueError:
                parser.error("set IACAX_TENANT_TOKENS to a valid tenant/token JSON object")
            args.tenant_dir.mkdir(parents=True, exist_ok=True)
            states = {}
            paths = []
            for tenant in tokens:
                path = args.tenant_dir / f"{tenant}.sqlite3"
                if path.is_symlink() or (path.exists() and any(path.samefile(other) for other in paths)):
                    parser.error("tenant database files must be distinct and cannot be symlinks")
                paths.append(path)
                states[tenant] = State(path)
                cleanup.callback(states[tenant].db.close)
            state = next(iter(states.values()))
            operations = Operations(states, tokens)
        else:
            args.db.parent.mkdir(parents=True, exist_ok=True)
            state = State(args.db)
            cleanup.callback(state.db.close)
        with Server(args.port, state, args.policy, operations) as server:
            print(f"Local dashboard: http://127.0.0.1:{server.server_port}/", flush=True)
            try:
                server.serve_forever()
            except KeyboardInterrupt:
                pass


if __name__ == "__main__":
    main()










