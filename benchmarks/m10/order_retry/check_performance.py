from statistics import median
from time import perf_counter
from inventory import Inventory
from order_service import submit


inv = Inventory(10000)
for key in range(10000):
    assert submit(inv, key, 1) == 9999 - key
samples = []
for batch in range(3):
    start = perf_counter()
    for key in range(9000, 10000):
        assert submit(inv, key, 1) == 9999 - key
    samples.append(perf_counter() - start)
assert inv.stock == 0
print(f'median_seconds={median(samples):.8f}')
