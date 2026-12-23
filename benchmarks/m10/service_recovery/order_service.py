import json
import os
import sqlite3
import subprocess
import sys


def submit(key, units, interrupt=False):
    if not isinstance(key, str) or not key.strip() or type(units) is not int or units <= 0:
        raise ValueError('Invalid order request')
    with sqlite3.connect('orders.sqlite') as db:
        db.execute('CREATE TABLE IF NOT EXISTS orders (id TEXT PRIMARY KEY, units INTEGER, receipt INTEGER)')
        db.execute('INSERT OR IGNORE INTO orders VALUES(?,?,NULL)', (key, units))
        stored, receipt = db.execute('SELECT units, receipt FROM orders WHERE id=?', (key,)).fetchone()
        if stored != units:
            raise ValueError('Conflicting order')
    if receipt is None:
        result = subprocess.run([sys.executable, 'inventory_service.py'], input=json.dumps(['reserve', key, units]),
                                text=True, capture_output=True, check=True, timeout=3)
        if interrupt:
            os._exit(79)  # Fixture stops after inventory commit, before acknowledgement is stored.
        receipt = json.loads(result.stdout)
        with sqlite3.connect('orders.sqlite') as db:
            db.execute('UPDATE orders SET receipt=? WHERE id=?', (receipt, key))
    return receipt


if __name__ == '__main__':
    print(json.dumps(submit(*json.load(sys.stdin))))
