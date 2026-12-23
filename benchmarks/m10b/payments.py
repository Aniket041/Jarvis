"""Record a synthetic payment within the caller's transaction."""


def record_payment(db, tenant, key, order_id, cents):
    if not db.in_transaction:
        raise ValueError('Begin a transaction before recording payments.')
    if db.execute('PRAGMA foreign_keys').fetchone() != (1,):
        raise ValueError('Enable foreign key enforcement before opening a transaction.')
    inserted = db.execute("""
        INSERT INTO payments(tenant, request_id, order_id, cents)
        VALUES (?, ?, ?, ?)
        ON CONFLICT(tenant, request_id) DO NOTHING
        RETURNING order_id, cents
    """, (tenant, key, order_id, cents)).fetchone()
    if inserted is not None:
        return inserted
    previous = db.execute("""
        SELECT order_id, cents FROM payments WHERE tenant = ? AND request_id = ?
    """, (tenant, key)).fetchone()
    if previous != (order_id, cents):
        raise ValueError('Payment key was already used with different details.')
    return previous
