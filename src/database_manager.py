from contextlib import contextmanager
from pathlib import Path
from typing import Iterator, Optional
import sqlite3


SCHEMA_SQL = """
CREATE TABLE IF NOT EXISTS members (
    member_id INTEGER PRIMARY KEY
);

CREATE TABLE IF NOT EXISTS items (
    item_id INTEGER PRIMARY KEY AUTOINCREMENT,
    item_name TEXT UNIQUE NOT NULL
);

CREATE TABLE IF NOT EXISTS transactions (
    transaction_id TEXT PRIMARY KEY,
    member_id INTEGER NOT NULL,
    transaction_date TEXT NOT NULL
        CHECK (
            length(transaction_date) = 10
            AND date(transaction_date, '+0 days') IS NOT NULL
            AND date(transaction_date, '+0 days') = transaction_date
        ),
    FOREIGN KEY (member_id) REFERENCES members(member_id) ON DELETE CASCADE
);

CREATE TABLE IF NOT EXISTS basket_items (
    transaction_id TEXT NOT NULL,
    item_id INTEGER NOT NULL,
    quantity INTEGER NOT NULL DEFAULT 1 CHECK (quantity > 0),
    PRIMARY KEY (transaction_id, item_id),
    FOREIGN KEY (transaction_id) REFERENCES transactions(transaction_id) ON DELETE CASCADE,
    FOREIGN KEY (item_id) REFERENCES items(item_id) ON DELETE RESTRICT
);

CREATE INDEX IF NOT EXISTS idx_tx_member ON transactions(member_id);
CREATE INDEX IF NOT EXISTS idx_tx_date ON transactions(transaction_date);
CREATE INDEX IF NOT EXISTS idx_bi_item ON basket_items(item_id);
"""


class DatabaseManager:
    """Manages a persistent SQLite connection, 3NF schema, and atomic transactions."""

    def __init__(self, db_path: str = ":memory:") -> None:
        self.db_path = db_path
        self._conn: Optional[sqlite3.Connection] = None

    @property
    def connection(self) -> sqlite3.Connection:
        if self._conn is None:
            if self.db_path != ":memory:":
                Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
            self._conn = sqlite3.connect(self.db_path)
            self._conn.row_factory = sqlite3.Row
            self._conn.execute("PRAGMA foreign_keys = ON;")
        return self._conn

    @contextmanager
    def transaction(self) -> Iterator[sqlite3.Connection]:
        """Atomic commit/rollback context manager using the managed connection."""
        conn = self.connection
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise

    def initialise_schema(self) -> None:
        with self.transaction() as conn:
            conn.executescript(SCHEMA_SQL)

    def reset_database(self) -> None:
        with self.transaction() as conn:
            conn.executescript(
                """
                DROP TABLE IF EXISTS basket_items;
                DROP TABLE IF EXISTS transactions;
                DROP TABLE IF EXISTS items;
                DROP TABLE IF EXISTS members;
                """
            )
            conn.executescript(SCHEMA_SQL)

    def close(self) -> None:
        if self._conn is not None:
            self._conn.close()
            self._conn = None

    def __enter__(self) -> "DatabaseManager":
        self.initialise_schema()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()