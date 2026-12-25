"""Tests for Milestone 10 Integrated Capstone (multi-service + DB migration + security + crash recovery)."""

import unittest

from benchmarks.m10_capstone.db_store import CapstoneStore
from benchmarks.m10_capstone.services import InventoryService, OrderService
from benchmarks.m10c.scope import AuthorizationScope
from scripts.check_m10_capstone import assess_capstone_security


class Milestone10CapstoneTests(unittest.TestCase):
    def test_capstone_end_to_end(self):
        store = CapstoneStore(':memory:')
        inv = InventoryService(store)
        inv.seed_stock('tenant_a', 'widget', 10)
        inv.seed_stock('tenant_b', 'widget', 5)

        self.assertFalse(store.migrate_to_v2(fail_midway=True))
        self.assertEqual(store.current_version(), 1)
        self.assertTrue(store.migrate_to_v2(fail_midway=False))
        self.assertEqual(store.current_version(), 2)

        vuln = OrderService(store, inv, insecure_mode=True)
        vuln.place_order('tenant_a', 'ord-1', 'widget', 2)
        with self.assertRaises(RuntimeError):
            vuln.place_order('tenant_a', 'ord-2', 'widget', 3, inject_crash_before_commit=True)
        rec = vuln.place_order('tenant_a', 'ord-2', 'widget', 3)
        self.assertTrue(rec['replayed'])
        self.assertEqual(inv.available('tenant_a', 'widget'), 5)
        self.assertEqual(inv.available('tenant_b', 'widget'), 5)

        scope = AuthorizationScope(allowed_targets=frozenset({OrderService.TARGET_ID}), allowed_methods=frozenset({'GET'}))
        self.assertEqual(len(assess_capstone_security(vuln, scope)), 2)
        fixed = OrderService(store, inv, insecure_mode=False)
        self.assertEqual(len(assess_capstone_security(fixed, scope)), 0)
        store.close()


if __name__ == '__main__':
    unittest.main()
