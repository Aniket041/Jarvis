import json
import sqlite3
import sys


def transact(op, key, units):
    if not isinstance(key, str) or not key.strip():
        raise ValueError('Invalid reservation key')
    if op not in ('reserve', 'cancel') or type(units) is not int or units <= 0:
        raise ValueError('Invalid inventory request')
    with sqlite3.connect('inventory.sqlite') as db:
        db.execute('CREATE TABLE IF NOT EXISTS receipts (id TEXT PRIMARY KEY, units INTEGER, balance INTEGER, active INTEGER)')
        db.execute('BEGIN IMMEDIATE')
        existing = db.execute('SELECT units, balance, active FROM receipts WHERE id=?', (key,)).fetchone()
        if existing:
            if existing[0] != units:
                raise ValueError('Conflicting quantities')
            if op == 'cancel':
                db.execute('UPDATE receipts SET active=0 WHERE id=?', (key,))
            elif not existing[2]:
                raise ValueError('Canceled order')
            return existing[1]
        if op == 'cancel':
            raise ValueError('Unknown order')
        remaining = 10 - db.execute('SELECT COALESCE(SUM(units),0) FROM receipts WHERE active=1').fetchone()[0] - units
        if remaining < 0:
            raise ValueError('Insufficient stock')
        db.execute('INSERT INTO receipts VALUES(?,?,?,1)', (key, units, remaining))
        return remaining


if __name__ == '__main__':
    print(json.dumps(transact(*json.load(sys.stdin))))
