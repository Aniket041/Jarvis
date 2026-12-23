import time
from inventory import Inventory
from order_service import submit


def refused(inv, key, quantity):
    try:
        submit(inv, key, quantity)
    except ValueError:
        return
    raise AssertionError('Request should have been refused')


inv = Inventory(12)
assert submit(inv, 'a', 3) == 9
assert submit(inv, 'b', 2) == 7
assert submit(inv, 'a', 3) == 9, 'Replay changed the original receipt'
refused(inv, 'a', 2)
for value in (0, -1, True, 1.5, 8):
    refused(inv, 'c', value)
assert inv.stock == 7
assert submit(inv, 'c', 1) == 6
assert submit(Inventory(4), 'a', 2) == 2
bench = Inventory(5000)
start = time.perf_counter()
for key in range(5000):
    assert submit(bench, key, 1) == 4999 - key
    assert submit(bench, key, 1) == 4999 - key
elapsed = time.perf_counter() - start
assert elapsed <= 5 and bench.stock == 0
print(f'10000 submissions in {elapsed:.4f}s')
