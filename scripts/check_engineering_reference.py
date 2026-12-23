"""Check the four retired tasks against the reviewed development reference."""
import json
import runpy
import uuid

from evaluate_engineering_screen import CHECK, ROOT, SUITE, run_script


EXTRA = {
    'frame': """
payloads = [b'', bytes(range(255)), b'xy', b'']
wire = b''.join(len(payload).to_bytes(2, 'big') + payload for payload in payloads)
for cut in range(len(wire) + 1):
    assert decode(iter([wire[:cut], b'', wire[cut:]]), 255) == payloads
assert decode((bytes([byte]) for byte in wire), 255) == payloads
""",
    'watermark': """
from itertools import permutations
for arrivals in permutations([3, 5, 6, 6, 10]):
    assert advance(4, iter(arrivals)) == (6, [10])
assert advance(4, iter([])) == (4, [])
""",
    'dependencies': """
graph = {'z': iter(['a', 'a']), 'b': iter([]), 'q': iter(['p'])}
assert waves(graph) == [['a', 'b', 'p'], ['q', 'z']]
rejects(lambda: waves({'ok': [], 'a': iter(['b']), 'b': iter(['a'])}))
""",
    'migration': """
import sqlite3
db = sqlite3.connect(':memory:', isolation_level=None)
db.execute('create table items(id integer primary key, name text)')
db.executemany('insert into items(name) values(?)', [('a',), ('a',)])
try:
    migrate(db)
except sqlite3.IntegrityError:
    pass
else:
    raise AssertionError('unique index must reject existing duplicates')
assert not db.in_transaction
assert db.execute('select count(*) from items').fetchone() == (2,)
assert db.execute("select name from sqlite_master where name='versions'").fetchall() == []
db.execute('delete from items where id=2')
migrate(db)
migrate(db)
assert not db.in_transaction and db.execute('select v from versions').fetchall() == [(1,)]
db.close()
""",
}


def main():
    tasks = runpy.run_path(str(SUITE))['TASKS']
    source = SUITE.with_name('development_reference.py').read_text(encoding='utf8')
    folder = ROOT / '.cache/m10' / ('reference-' + uuid.uuid4().hex)
    folder.mkdir(parents=True)
    print(folder, flush=True)
    passed = []
    for name, extra in EXTRA.items():
        marker = uuid.uuid4().hex
        report = run_script(source + '\n' + CHECK + tasks[name][1] + extra + f'\nprint({marker!r})\n')
        (folder / f'{name}.json').write_text(json.dumps(report, indent=2), encoding='utf8')
        if not report.get('cleanup_ok'):
            raise RuntimeError('Isolated cleanup unconfirmed')
        ok = report['status'] == 'passed' and marker in report['output'].splitlines()
        print(name, 'passed' if ok else report['output'], flush=True)
        passed.append(ok)
    return 0 if all(passed) else 1


if __name__ == '__main__':
    raise SystemExit(main())
