"""Assistant-written development solution. Never feed this file to the model."""
from collections import Counter
from functools import lru_cache


def total(basket):
    prices = (0, 800, 1520, 2160, 2560, 3000)

    @lru_cache(None)
    def minimum(counts):
        if not counts:
            return 0
        choices = []
        for size in range(1, len(counts) + 1):
            # Consume one of each selected title and retain every unselected copy.
            left = [n - 1 for n in counts[:size] if n > 1]
            left.extend(counts[size:])
            choices.append(prices[size] + minimum(tuple(sorted(left, reverse=True))))
        return min(choices)

    return minimum(tuple(sorted(Counter(basket).values(), reverse=True)))
