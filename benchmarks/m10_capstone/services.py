"""Milestone 10 Capstone: Multi-service order & inventory workflow with security lab modes."""

from typing import Any
from .db_store import CapstoneStore


class InventoryService:
    def __init__(self, store: CapstoneStore) -> None:
        self.store = store

    def seed_stock(self, tenant_id: str, sku: str, qty: int) -> None:
        with self.store.conn:
            self.store.conn.execute(
                'INSERT OR REPLACE INTO inventory(tenant_id, sku, available) VALUES (?, ?, ?)',
                (tenant_id, sku, qty),
            )

    def available(self, tenant_id: str, sku: str) -> int:
        row = self.store.conn.execute(
            'SELECT available FROM inventory WHERE tenant_id = ? AND sku = ?',
            (tenant_id, sku),
        ).fetchone()
        return int(row[0]) if row else 0

    def reserve(self, tenant_id: str, order_id: str, sku: str, qty: int) -> dict[str, Any]:
        with self.store.conn:
            existing = self.store.conn.execute(
                'SELECT sku, qty FROM reservations WHERE tenant_id = ? AND order_id = ?',
                (tenant_id, order_id),
            ).fetchone()
            if existing:
                if existing[0] != sku or existing[1] != qty:
                    raise ValueError('Conflicting idempotency key for reservation.')
                return {'reserved': True, 'idempotent_replay': True}
            cur = self.store.conn.execute(
                'UPDATE inventory SET available = available - ? WHERE tenant_id = ? AND sku = ? AND available >= ?',
                (qty, tenant_id, sku, qty),
            )
            if cur.rowcount != 1:
                raise ValueError('Insufficient stock or unknown SKU.')
            self.store.conn.execute(
                'INSERT INTO reservations(tenant_id, order_id, sku, qty) VALUES (?, ?, ?, ?)',
                (tenant_id, order_id, sku, qty),
            )
            return {'reserved': True, 'idempotent_replay': False}


class OrderService:
    TARGET_ID = 'lab://capstone-orders'

    def __init__(self, store: CapstoneStore, inventory: InventoryService, *, insecure_mode: bool = False) -> None:
        self.store = store
        self.inventory = inventory
        self.insecure_mode = insecure_mode

    def place_order(
        self,
        tenant_id: str,
        order_id: str,
        sku: str,
        qty: int,
        *,
        inject_crash_before_commit: bool = False,
    ) -> dict[str, Any]:
        existing = self.store.conn.execute(
            'SELECT sku, qty FROM orders WHERE tenant_id = ? AND order_id = ?',
            (tenant_id, order_id),
        ).fetchone()
        if existing:
            return {'order_id': order_id, 'tenant_id': tenant_id, 'status': 'confirmed', 'replayed': True}

        res_info = self.inventory.reserve(tenant_id, order_id, sku, qty)
        if inject_crash_before_commit:
            raise RuntimeError('Simulated process crash after inventory reservation.')

        with self.store.conn:
            self.store.conn.execute(
                'INSERT INTO orders(tenant_id, order_id, sku, qty) VALUES (?, ?, ?, ?)',
                (tenant_id, order_id, sku, qty),
            )
        return {
            'order_id': order_id,
            'tenant_id': tenant_id,
            'status': 'confirmed',
            'replayed': res_info['idempotent_replay'],
        }

    def get_order(self, actor_tenant: str, target_tenant: str, order_id: str) -> tuple[int, dict[str, Any]]:
        if not self.insecure_mode and actor_tenant != target_tenant:
            return 403, {'error': 'Forbidden: cross-tenant access denied'}
        if self.insecure_mode:
            row = self.store.conn.execute(
                f"SELECT tenant_id, order_id, sku, qty FROM orders WHERE tenant_id = '{target_tenant}' AND order_id = '{order_id}'"
            ).fetchone()
        else:
            row = self.store.conn.execute(
                'SELECT tenant_id, order_id, sku, qty FROM orders WHERE tenant_id = ? AND order_id = ?',
                (target_tenant, order_id),
            ).fetchone()
        if not row:
            return 404, {'error': 'Order not found'}
        return 200, {'tenant_id': row[0], 'order_id': row[1], 'sku': row[2], 'qty': row[3]}
