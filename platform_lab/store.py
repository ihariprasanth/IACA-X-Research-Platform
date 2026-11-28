"""SQLite durable reservation queue with atomic compensation and replay tombstones."""
from time import time

from staged.store import Inventory


class DurableInventory(Inventory):
    def __init__(self, path, *, stock=10000, ttl=30, clock=time):
        super().__init__(path, stock)
        self.clock, self.ttl = clock, ttl
        with self.db:
            self.db.executescript("""
                CREATE TABLE IF NOT EXISTS expiry (key TEXT PRIMARY KEY, deadline REAL NOT NULL);
                CREATE INDEX IF NOT EXISTS expiry_due ON expiry(deadline);
                CREATE TABLE IF NOT EXISTS compensated (key TEXT PRIMARY KEY, quantity INTEGER NOT NULL);
            """)
            self.db.execute("INSERT OR IGNORE INTO expiry SELECT key, ? FROM reservations WHERE state='reserved'",
                            (self.clock()+ttl,))
        self.reconcile()

    def _expire(self):
        rows = self.db.execute(
            "SELECT expiry.key, quantity FROM expiry JOIN reservations USING(key) "
            "WHERE deadline<=? AND state='reserved' ORDER BY deadline LIMIT 64", (self.clock(),)
        ).fetchall()
        if rows:
            self.db.executemany("INSERT INTO compensated VALUES (?,?)", rows)
            self.db.executemany("DELETE FROM reservations WHERE key=?", [(key,) for key, _ in rows])
            self.db.executemany("DELETE FROM expiry WHERE key=?", [(key,) for key, _ in rows])
            self.db.execute("UPDATE inventory SET purchased_stock=purchased_stock+? WHERE singleton=1",
                            (sum(q for _, q in rows),))
        return len(rows)

    def reconcile(self):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            return self._expire()

    def reserve(self, key, quantity):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self._expire()
            old = self.db.execute("SELECT quantity FROM compensated WHERE key=?", (key,)).fetchone()
            if old:
                return "reservation_expired" if old[0] == quantity else "key_conflict"
            old = self.db.execute("SELECT quantity,state FROM reservations WHERE key=?", (key,)).fetchone()
            if old:
                return old[1] if old[0] == quantity else "key_conflict"
            count = self.db.execute("SELECT (SELECT COUNT(*) FROM reservations)+(SELECT COUNT(*) FROM compensated)").fetchone()[0]
            if count >= 10000:
                return "ledger_full"
            changed = self.db.execute("UPDATE inventory SET purchased_stock=purchased_stock-? "
                                      "WHERE singleton=1 AND purchased_stock>=?", (quantity, quantity))
            if not changed.rowcount:
                return "insufficient_stock"
            self.db.execute("INSERT INTO reservations VALUES (?,?,'reserved')", (key, quantity))
            self.db.execute("INSERT INTO expiry VALUES (?,?)", (key, self.clock()+self.ttl))
            return "new"

    def confirm(self, key, quantity):
        with self.db:
            self.db.execute("BEGIN IMMEDIATE")
            self._expire()
            result = self.db.execute("UPDATE reservations SET state='confirmed' WHERE key=? AND quantity=? "
                                     "AND state='reserved' AND EXISTS "
                                     "(SELECT 1 FROM expiry WHERE key=? AND deadline>?)",
                                     (key, quantity, key, self.clock()))
            if result.rowcount:
                self.db.execute("DELETE FROM expiry WHERE key=?", (key,))
            return bool(result.rowcount)


    def snapshot(self):
        due = self.db.execute("SELECT 1 FROM expiry WHERE deadline<=? LIMIT 1",
                              (self.clock(),)).fetchone()
        if due:
            self.reconcile()
        return super().snapshot()
