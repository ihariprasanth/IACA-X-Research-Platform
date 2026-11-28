"""Durable reserve/confirm state machine for the synthetic localhost workload."""
import sqlite3


class Inventory:
    def __init__(self, path, stock=10000):
        self.db = sqlite3.connect(path, timeout=.5, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("PRAGMA synchronous=FULL")
        with self.db:
            self.db.executescript("""
                CREATE TABLE IF NOT EXISTS inventory (
                    singleton INTEGER PRIMARY KEY CHECK(singleton=1),
                    purchased_stock INTEGER NOT NULL CHECK(purchased_stock>=0),
                    initial_stock INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS reservations (
                    key TEXT PRIMARY KEY,
                    quantity INTEGER NOT NULL CHECK(quantity>0),
                    state TEXT NOT NULL CHECK(state IN ('reserved','confirmed'))
                );
            """)
            self.db.execute("INSERT OR IGNORE INTO inventory VALUES (1,?,?)", (stock, stock))

    def reserve(self, key, quantity):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            row = self.db.execute("SELECT quantity,state FROM reservations WHERE key=?", (key,)).fetchone()
            if row:
                return row[1] if row[0] == quantity else "key_conflict"
            # The database cap bounds storage and makes exhaustion visible.
            count = self.db.execute("SELECT COUNT(*) FROM reservations").fetchone()[0]
            if count >= 10000:
                return "ledger_full"
            changed = self.db.execute(
                "UPDATE inventory SET purchased_stock=purchased_stock-? "
                "WHERE singleton=1 AND purchased_stock>=?", (quantity, quantity))
            if not changed.rowcount:
                return "insufficient_stock"
            self.db.execute("INSERT INTO reservations VALUES (?,?,'reserved')", (key, quantity))
            return "new"

    def confirm(self, key, quantity):
        with self.db:
            result = self.db.execute(
                "UPDATE reservations SET state='confirmed' WHERE key=? AND quantity=? AND state='reserved'",
                (key, quantity))
            return bool(result.rowcount)

    def snapshot(self):
        available = self.db.execute(
            "SELECT purchased_stock FROM inventory WHERE singleton=1").fetchone()[0]
        reserved = self.db.execute("SELECT COUNT(*) FROM reservations WHERE state='reserved'").fetchone()[0]
        return {"available": available, "pending": reserved}

    def audit(self):
        stock, initial = self.db.execute(
            "SELECT purchased_stock,initial_stock FROM inventory WHERE singleton=1").fetchone()
        count, quantity, pending = self.db.execute(
            "SELECT COUNT(*),COALESCE(SUM(quantity),0),"
            "COALESCE(SUM(state='reserved'),0) FROM reservations").fetchone()
        assert stock == initial-quantity
        return {"stock": stock, "unique_reservations": count,
                "reserved_quantity": quantity, "pending": pending}


