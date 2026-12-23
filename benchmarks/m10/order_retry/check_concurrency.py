from concurrent.futures import ThreadPoolExecutor, TimeoutError
from threading import Barrier, Event

from inventory import Inventory
from order_service import submit


def exercise(quantity):
    entered, release, second_started = Event(), Event(), Event()

    class PausedInventory(Inventory):
        def reserve(self, amount):
            if not entered.is_set():
                entered.set()
                if not release.wait(3):
                    raise RuntimeError('Reservation was never released')
            return super().reserve(amount)

    stock = PausedInventory(10)

    def retry():
        second_started.set()
        return submit(stock, 'a', quantity)

    with ThreadPoolExecutor(max_workers=3) as pool:
        first = pool.submit(submit, stock, 'a', 2)
        try:
            assert entered.wait(2)
            assert pool.submit(submit, Inventory(5), 'a', 1).result(timeout=2) == 4
            second = pool.submit(retry)
            assert second_started.wait(2)
            try:
                second.result(timeout=.25)
            except (TimeoutError, ValueError):
                pass
        finally:
            release.set()
        assert first.result(timeout=3) == 8, 'Overlapping requests charged stock twice'
        if quantity == 2:
            assert second.result(timeout=3) == 8
        else:
            try:
                second.result(timeout=3)
            except ValueError:
                pass
            else:
                raise AssertionError('Conflicting retry was accepted')
        assert stock.stock == 8


exercise(2)
exercise(3)
print('PASS: overlapping retries, conflicting quantities, independent inventories')


def compete(pool, stock, keys):
    barrier = Barrier(len(keys), timeout=2)

    def attempt(key):
        barrier.wait()
        try:
            return submit(stock, key, 1)
        except ValueError:
            return None

    return list(pool.map(attempt, keys, timeout=3))


with ThreadPoolExecutor(max_workers=4) as pool:
    for _ in range(100):
        inventory = Inventory(2)
        assert compete(pool, inventory, ['same'] * 4) == [1] * 4
        assert inventory.stock == 1

        inventory = Inventory(2)
        balances = compete(pool, inventory, range(4))
        assert sorted(value for value in balances if value is not None) == [0, 1]
        for key, balance in enumerate(balances):
            if balance is not None:
                assert submit(inventory, key, 1) == balance
        assert inventory.stock == 0
print('PASS: 100 rounds each of four-way retries and competing reservations')
