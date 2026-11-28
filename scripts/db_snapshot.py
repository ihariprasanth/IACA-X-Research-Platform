"""Make a consistent SQLite backup or restore it into a fresh local file."""
import argparse
from contextlib import closing
from pathlib import Path
import sqlite3


def verify(connection):
    if connection.execute("PRAGMA integrity_check").fetchone() != ("ok",):
        raise ValueError("SQLite integrity check failed")
    stock = connection.execute("SELECT quantity, version FROM stock WHERE id=1").fetchone()
    if stock is None or not (0 <= stock[0] <= 100 and stock[1] >= 1):
        raise ValueError("invalid stock state")
    connection.execute("SELECT key, quantity, status, body FROM receipts LIMIT 0")


def snapshot(source, destination):
    with closing(sqlite3.connect(source.resolve().as_uri() + "?mode=ro", uri=True,
                                 timeout=2)) as original:
        with destination.open("xb"):
            pass
        try:
            with closing(sqlite3.connect(destination)) as copy:
                original.backup(copy, pages=64)
                verify(copy)
        except Exception:
            destination.unlink()
            raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path)
    args = parser.parse_args()
    snapshot(args.source, args.destination)
    print("Verified SQLite snapshot created.")


if __name__ == "__main__":
    main()

