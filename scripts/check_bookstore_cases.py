"""Independent development oracle for the retired bookstore exercise."""
from functools import cache
from itertools import combinations, combinations_with_replacement, product
import argparse
import json
from pathlib import Path
import uuid

from check_external_engineering import CACHE, check, exercises


@cache
def expected(state):
    """Enumerate every subset of available titles including the first title."""
    active = [i for i, count in enumerate(state) if count]
    if not active:
        return 0
    costs = (800, 1520, 2160, 2560, 3000)
    return min(costs[size] + expected(tuple(
        count - int(i == active[0] or i in others) for i, count in enumerate(state)))
        for size in range(len(active)) for others in combinations(active[1:], size))


def cases():
    for counts in product(range(3), repeat=5):
        basket = [title for title, count in enumerate(counts, 1) for _ in range(count)]
        yield basket, expected(counts)


def larger_cases():
    for counts in combinations_with_replacement(range(7), 5):
        basket = [title for title, count in enumerate(counts, 1) for _ in range(count)]
        yield basket, expected(counts)


def verify(source, label, *, extended=False):
    _, target, _, tests, _ = next(row for row in exercises() if row[0] == 'book-store')
    generated = list(cases())
    if extended:
        generated.extend(larger_cases())
    marker = f'checked {2 * len(generated)} prices'
    probe = f"""
from book_store import total
for basket, price in {generated!r}:
    for order in (basket, basket[::-1]):
        actual = total(order)
        assert actual == price, (order, actual, price)
print({marker!r})
"""
    report, count = check(target, source, tests, probe=probe)
    passed = (report['cleanup_ok'] and report['status'] == 'passed' and count == 20
              and marker in report['output'].splitlines())
    path = CACHE / ('bookstore-check-' + uuid.uuid4().hex + '.json')
    path.write_text(json.dumps(dict(label=label, source=source, report=report,
                                   passed=passed), indent=2), encoding='utf8')
    print(label, path, report['status'], count, report['cleanup_ok'], flush=True)
    return passed


if __name__ == '__main__':
    from check_repair_transfer import decode_repair
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('receipt', type=Path, nargs='?')
    mode.add_argument('--assistant', action='store_true')
    args = parser.parse_args()
    if args.assistant:
        path = Path(__file__).resolve().parents[1] / 'benchmarks/m10/bookstore_assisted.py'
        raise SystemExit(int(not verify(path.read_text(encoding='utf8'), 'assistant-written')))
    record = json.loads(args.receipt.read_text(encoding='utf8'))
    if not record['baseline'].endswith('101-book-store.json'):
        parser.error('Expected a bookstore repair receipt')
    attempt = record['attempts'][-1]
    if attempt.get('source_status') != 'changed' or record['total_seconds'] > 180:
        parser.error('No changed candidate within budget')
    _, source = decode_repair('', attempt['raw'], allow_terminated=record.get('allow_terminated', False))
    if not source:
        parser.error('Invalid structured module')
    raise SystemExit(int(not verify(source, str(args.receipt))))
