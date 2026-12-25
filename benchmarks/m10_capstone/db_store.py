"""Milestone 10 Capstone: Multi-tenant SQLite store with migration and crash-safe rollback."""

import sqlite3
from pathlib import Path


class CapstoneStore:
    """Multi-tenant SQLite database supporting v1->v2 migration and tenant-isolated queries."""

    def __init__(self, db_path: str | Path = ':memory:') -> None:
        self.db_path = str(db_path)
        self.conn = sqlite3.connect(self.db_path)
        self.conn.execute('PRAGMA foreign_keys = ON')
        self.conn.execute('PRAGMA journal_mode = WAL') if self.db_path != ':memory:' else None
        self._init_v1()

    def _init_v1(self) -> None:
        with self.conn:
            self.conn.executescript(
                '''
                CREATE TABLE IF NOT EXISTS schema_version (version INTEGER PRIMARY KEY);
                INSERT OR IGNORE INTO schema_version(version) VALUES (1);
                CREATE TABLE IF NOT EXISTS inventory (
                    tenant_id TEXT NOT NULL,
                    sku TEXT NOT NULL,
                    available INTEGER NOT NULL CHECK (available >= 0),
                    PRIMARY KEY (tenant_id, sku)
                );
                CREATE TABLE IF NOT EXISTS reservations (
                    tenant_id TEXT NOT NULL,
                    order_id TEXT NOT NULL,
                    sku TEXT NOT NULL,
                    qty INTEGER NOT NULL CHECK (qty > 0),
                    PRIMARY KEY (tenant_id, order_id),
                    FOREIGN KEY (tenant_id, sku) REFERENCES inventory(tenant_id, sku)
                );
                CREATE TABLE IF NOT EXISTS orders (
                    tenant_id TEXT NOT NULL,
                    order_id TEXT NOT NULL,
                    sku TEXT NOT NULL,
                    qty INTEGER NOT NULL CHECK (qty > 0),
                    PRIMARY KEY (tenant_id, order_id)
                );
                '''
            )

    def current_version(self) -> int:
        row = self.conn.execute('SELECT MAX(version) FROM schema_version').fetchone()
        return int(row[0]) if row and row[0] is not None else 1

    def migrate_to_v2(self, *, fail_midway: bool = False) -> bool:
        """Backward-compatible v1 -> v2 migration with atomic rollback on failure."""
        if self.current_version() >= 2:
            return True
        try:
            self.conn.execute('BEGIN')
            self.conn.execute("ALTER TABLE orders ADD COLUMN status TEXT NOT NULL DEFAULT 'confirmed'")
            self.conn.execute('CREATE INDEX IF NOT EXISTS idx_orders_tenant_status ON orders(tenant_id, status)')
            if fail_midway:
                raise RuntimeError('Simulated migration interruption before version commit')
            self.conn.execute('INSERT INTO schema_version(version) VALUES (2)')
            self.conn.execute('COMMIT')
            return True
        except Exception:
            self.conn.execute('ROLLBACK')
            return False

    def close(self) -> None:
        self.conn.close()
