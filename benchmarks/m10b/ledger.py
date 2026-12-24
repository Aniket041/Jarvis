"""Bounded operations for the disposable ledger. Only the service holds a connection."""
from pathlib import Path

from .benchmark import fingerprint, verify
from .payments import record_payment

BALANCES = Path(__file__).with_name('balances.sql').read_text()
REPORT = ('SELECT order_id,sum(cents) FROM payments WHERE tenant=? '
          'GROUP BY order_id ORDER BY order_id')


class Ledger:
    """Trusted session identity is supplied by the host, never by a request."""
    def __init__(self, db, tenant, role):
        if type(tenant) is not int or role not in ('reader', 'cashier'):
            raise PermissionError('Invalid principal')
        if not db.execute('SELECT 1 FROM tenants WHERE tenant=?', (tenant,)).fetchone():
            raise PermissionError('Unknown tenant')
        self._db, self._tenant, self._role = db, tenant, role

    def request(self, operation, **params):
        if operation in ('balances', 'totals') and not params:
            query = BALANCES if operation == 'balances' else REPORT
            return self._db.execute(query, (self._tenant,)).fetchall()
        if (operation != 'post' or self._role != 'cashier'
                or set(params) != {'key', 'order_id', 'cents'}):
            raise PermissionError('Operation denied')
        key = params['key']
        if (not isinstance(key, str) or not key.strip() or len(key) > 128 or '\x00' in key
                or any(type(params[k]) is not int or not 0 < params[k] <= 2**63 - 1
                       for k in ('order_id', 'cents'))):
            raise ValueError('Invalid payment')
        if self._db.in_transaction:
            raise RuntimeError('Session already in use')
        with self._db:
            self._db.execute('BEGIN IMMEDIATE')
            return record_payment(self._db, self._tenant, **params)


def verify_seed(db):
    """Compare the complete reference data of the pre-expansion recovery fixture."""
    tenants = list(range(1, 11))
    if (db.execute('SELECT * FROM tenants ORDER BY tenant').fetchall() != [(i,) for i in tenants]
            or db.execute('SELECT * FROM customers ORDER BY tenant').fetchall() != [
                (i, 1) for i in tenants]
            or db.execute('SELECT * FROM orders ORDER BY tenant, order_id').fetchall() != [
                (i, j, 1) for i in tenants for j in range(1, 101)]
            or db.execute('SELECT 1 FROM items LIMIT 1').fetchone()):
        raise ValueError('Reference data mismatch')


def recover(snapshot, destination, journal, cutoff, baseline):
    """Replay external receipts into a fresh candidate. Never publish on failure."""
    if destination.execute('SELECT 1 FROM sqlite_schema LIMIT 1').fetchone():
        raise ValueError('Expected an empty destination')
    if type(cutoff) is not int or cutoff < 0:
        raise ValueError('Invalid recovery point')
    if snapshot.in_transaction or destination.in_transaction:
        raise ValueError('Recovery requires idle connections')
    if destination.execute('PRAGMA foreign_keys').fetchone() != (1,):
        raise ValueError('Recovery requires foreign keys')
    verify_seed(snapshot)
    snapshot.backup(destination)
    with destination:
        destination.execute('BEGIN IMMEDIATE')
        applied = 0
        for seq, row in journal:
            if applied == cutoff:
                break
            if seq != applied + 1:
                raise ValueError('Journal discontinuity')
            record_payment(destination, *row)
            applied += 1
        if applied != cutoff:
            raise ValueError('Incomplete journal')
        verify_seed(destination)
        verify(destination, fingerprint(baseline))
    verify(destination, fingerprint(baseline))
