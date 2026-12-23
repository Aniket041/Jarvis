import json
import sqlite3
import subprocess
import sys


def call(service, payload, expected=0):
    result = subprocess.run([sys.executable, service + '_service.py'], input=json.dumps(payload),
                            text=True, capture_output=True, timeout=3)
    assert result.returncode == expected, (result.returncode, result.stderr)
    if expected == 0:
        return json.loads(result.stdout)


def rows(db, query):
    with sqlite3.connect(db + '.sqlite') as conn:
        return conn.execute(query).fetchall()


call('order', ['A', 3, True], 79)
assert rows('orders', 'SELECT receipt FROM orders') == [(None,)]
assert rows('inventory', 'SELECT units, active FROM receipts') == [(3, 1)]
assert call('order', ['B', 2]) == 5
assert call('order', ['A', 3]) == 7
assert rows('orders', "SELECT receipt FROM orders WHERE id='A'") == [(7,)]
before_orders = rows('orders', 'SELECT * FROM orders ORDER BY id')
before_inventory = rows('inventory', 'SELECT * FROM receipts ORDER BY id')
for key, units in [('A', 3.0), ('D', True), (None, 1), (' ', 1), ('D', 0), ('D', -1)]:
    call('order', [key, units], 1)
    call('inventory', ['reserve', key, units], 1)
assert rows('orders', 'SELECT * FROM orders ORDER BY id') == before_orders
assert rows('inventory', 'SELECT * FROM receipts ORDER BY id') == before_inventory
call('order', ['A', 4], 1)
call('inventory', ['reserve', 'A', 4], 1)
for _ in range(2):
    call('inventory', ['cancel', 'A', 3])
assert rows('inventory', 'SELECT id, active FROM receipts ORDER BY id') == [('A', 0), ('B', 1)]
assert call('order', ['C', 1]) == 7
call('order', ['C', True], 1)
assert call('order', ['D', 7]) == 0
call('inventory', ['reserve', 'A', 3], 1)
assert rows('inventory', 'SELECT SUM(units) FROM receipts WHERE active=1') == [(10,)]
print('PASS: invalid requests leave both ledgers unchanged and cancellation prevents re-reservation')
print('PASS: restart after lost acknowledgement, replay, conflict, repeated inventory compensation and unrelated order preservation')
