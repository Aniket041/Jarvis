"""Black-box check of four overlapping submissions against legal serial histories."""
from concurrent.futures import ThreadPoolExecutor, TimeoutError
from itertools import permutations
from threading import Barrier, Event
from time import monotonic

from inventory import Inventory
from order_service import submit


def histories(batch):
    allowed = set()
    for order in permutations(range(len(batch))):
        debits = []
        replies = [None] * len(batch)
        for i in order:
            key, units = batch[i]
            if type(units) is not int or units <= 0:
                continue
            prior = next((entry for entry in debits if entry[0] == key), None)
            balance = 5 - sum(entry[1] for entry in debits)
            if prior:
                if prior[1] == units:
                    replies[i] = prior[2]
            elif units <= balance:
                replies[i] = balance - units
                debits.append((key, units, replies[i]))
        allowed.add((tuple(replies), 5 - sum(entry[1] for entry in debits)))
    return allowed


def overlap(pool):
    entered, release, competing = Event(), Event(), Event()

    class Delayed(Inventory):
        def reserve(self, amount):
            if not entered.is_set():
                entered.set()
                assert release.wait(2)
            return super().reserve(amount)

    stock = Delayed(5)

    def retry():
        competing.set()
        return submit(stock, 'same', 2)

    first = pool.submit(submit, stock, 'same', 2)
    try:
        assert entered.wait(1)
        second = pool.submit(retry)
        assert competing.wait(1)
        try:
            second.result(timeout=.5)
        except TimeoutError:
            pass
    finally:
        release.set()
    assert (first.result(1), second.result(1), stock.stock) == (3, 3, 3), 'Duplicate debit'


def check_batch(pool, batch, allowed):
    start = monotonic()
    stock = Inventory(5)
    ready = Barrier(4, timeout=2)

    def request(item):
        ready.wait()
        try:
            result = submit(stock, *item)
        except ValueError:
            return None
        assert type(result) is int
        return result

    replies = tuple(pool.map(request, batch, timeout=3))
    balance = stock.stock
    assert (replies, balance) in allowed, (batch, replies, balance)
    for item, reply in zip(batch, replies):
        if reply is not None:
            assert submit(stock, *item) == reply
    assert stock.stock == balance
    elapsed = monotonic() - start
    assert elapsed <= 3
    return elapsed


workloads = [
    [('a', 1), ('a', 3), ('a', 3), ('b', 2)],
    [('a', 6), ('a', 2), ('b', 4), ('c', 3)],
    [('a', 2), ('b', 3), ('a', 2), ('b', 3)],
    [('a', True), ('a', 1), ('b', 0), ('b', 2)],
]
with ThreadPoolExecutor(max_workers=4) as pool:
    overlap(pool)
    for batch in workloads:
        allowed = histories(batch)
        worst = max(check_batch(pool, batch, allowed) for _ in range(100))
        print('PASS', batch, 'legal outcomes', len(allowed), 'max seconds', round(worst, 6))
