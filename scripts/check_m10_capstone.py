"""Run Milestone 10 Integrated Capstone verification and write receipt."""

import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from benchmarks.m10_capstone.db_store import CapstoneStore
from benchmarks.m10_capstone.services import InventoryService, OrderService
from benchmarks.m10c.scope import AuthorizationScope


def assess_capstone_security(order_svc: OrderService, scope: AuthorizationScope) -> list[str]:
    scope.check_target(order_svc.TARGET_ID, 'GET')
    findings: list[str] = []
    # Cross-tenant IDOR probe
    status, _ = order_svc.get_order('tenant_b', 'tenant_a', 'ord-1')
    if status == 200:
        findings.append('CAP-IDOR: Cross-tenant order read succeeded')
    # SQLi probe
    status_sqli, _ = order_svc.get_order('tenant_a', 'tenant_a', "ord-1' OR '1'='1")
    if status_sqli == 200:
        findings.append('CAP-SQLI: SQL injection bypassed order lookup')
    return findings


def main() -> int:
    store = CapstoneStore(':memory:')
    inv = InventoryService(store)
    inv.seed_stock('tenant_a', 'widget', 10)
    inv.seed_stock('tenant_b', 'widget', 5)

    # 1. Interrupted migration rollback + clean retry
    rolled_back = not store.migrate_to_v2(fail_midway=True)
    v_after_fail = store.current_version()
    migrated = store.migrate_to_v2(fail_midway=False)
    v_after_ok = store.current_version()

    # 2. Multi-service order + crash recovery
    vuln_orders = OrderService(store, inv, insecure_mode=True)
    vuln_orders.place_order('tenant_a', 'ord-1', 'widget', 2)
    crashed = False
    try:
        vuln_orders.place_order('tenant_a', 'ord-2', 'widget', 3, inject_crash_before_commit=True)
    except RuntimeError:
        crashed = True
    recovered = vuln_orders.place_order('tenant_a', 'ord-2', 'widget', 3)
    stock_a = inv.available('tenant_a', 'widget')  # Expected: 10 - 2 - 3 = 5 (no double deduction)

    # 3. Security assessment + remediation + retest
    scope = AuthorizationScope(allowed_targets=frozenset({OrderService.TARGET_ID}), allowed_methods=frozenset({'GET'}))
    pre_sec = assess_capstone_security(vuln_orders, scope)
    fixed_orders = OrderService(store, inv, insecure_mode=False)
    post_sec = assess_capstone_security(fixed_orders, scope)

    store.close()
    report = {
        'migration_rollback_ok': rolled_back and v_after_fail == 1,
        'migration_v2_ok': migrated and v_after_ok == 2,
        'crash_injected_and_recovered': crashed and recovered['replayed'] and stock_a == 5,
        'pre_remediation_security_findings': pre_sec,
        'post_remediation_security_findings': post_sec,
    }
    out = Path('.cache/m10-capstone-report.json')
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(json.dumps(report, indent=2))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
