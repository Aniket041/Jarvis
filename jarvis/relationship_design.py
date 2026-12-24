"""Bounded SQLite relationship design for synthetic integer keys."""
from contextlib import closing
from dataclasses import dataclass
import sqlite3

from .database_review import Relation

USAGE = ('/db design child.key1,key2 parent.id1,id2 tenant required|optional '
         'many|unique immediate|deferred. Use one to three integer key parts. '
         'Only non-deleting relationships between distinct tables are supported.')


@dataclass(frozen=True)
class Design:
    parts: tuple[Relation, ...]
    presence: str
    sharing: str
    timing: str

    @classmethod
    def parse(cls, child, parent, tenant, presence, sharing, timing):
        c, links = child.split('.')
        p, keys = parent.split('.')
        fields = tuple(Relation(c, f, p, k, tenant)
                       for f, k in zip(links.split(','), keys.split(','), strict=True))
        return cls(fields, presence, sharing, timing)

    def __post_init__(self):
        if (not 1 <= len(self.parts) <= 3 or self.presence not in ('optional', 'required')
                or self.sharing not in ('unique', 'many') or self.timing not in ('immediate', 'deferred')):
            raise ValueError('Unsupported policy')
        if len({(r.child, r.parent, r.tenant) for r in self.parts}) != 1:
            raise ValueError('Different relationships')
        for names in ([r.link for r in self.parts], [r.key for r in self.parts]):
            if len(set(s.lower() for s in names)) != len(names):
                raise ValueError('Repeated key column')

    def statements(self):
        r = self.parts[0]
        tenant = f'"{r.tenant}"'
        links = [f'"{part.link}"' for part in self.parts]
        keys = [f'"{part.key}"' for part in self.parts]
        parent = ', '.join([tenant, *keys])
        child = ', '.join([tenant, *links])
        columns = [f'{s} INTEGER NOT NULL' for s in [tenant, *keys]]
        columns.append(f'PRIMARY KEY ({parent})')
        fields = [f'{tenant} INTEGER NOT NULL']
        required = ' NOT NULL' if self.presence == 'required' else ''
        fields.extend(f'{s} INTEGER{required}' for s in links)
        if not required and len(links) > 1:
            absent = ' AND '.join(f'{s} IS NULL' for s in links)
            present = ' AND '.join(f'{s} IS NOT NULL' for s in links)
            fields.append(f'CHECK (({absent}) OR ({present}))')
        if self.sharing == 'unique':
            fields.append(f'UNIQUE ({child})')
        deferred = ' DEFERRABLE INITIALLY DEFERRED' if self.timing == 'deferred' else ''
        fields.append(f'FOREIGN KEY ({child}) REFERENCES "{r.parent}" ({parent}){deferred}')
        return (f'CREATE TABLE "{r.parent}" ({", ".join(columns)}) STRICT',
                f'CREATE TABLE "{r.child}" ({", ".join(fields)}) STRICT')


def _expect_rejection(db, sql, row, *, commit=False):
    try:
        db.execute(sql, row)
        if commit:
            db.commit()
    except sqlite3.IntegrityError:
        db.rollback()
        return
    raise RuntimeError('Invalid relationship accepted')


def verify(design):
    """Check invalid tuples, timing, key sharing, valid reuse and rollback."""
    with closing(sqlite3.connect(':memory:')) as db:
        db.execute('PRAGMA foreign_keys=ON')
        for statement in design.statements():
            db.execute(statement)
        r = design.parts[0]
        values = tuple(range(11, 11 + len(design.parts)))
        slots = ','.join('?' for _ in range(len(values) + 1))
        parent = f'INSERT INTO "{r.parent}" VALUES ({slots})'
        child = f'INSERT INTO "{r.child}" VALUES ({slots})'
        db.execute(parent, (1, *values))
        db.execute(child, (1, *values))
        db.commit()
        deferred = design.timing == 'deferred'
        _expect_rejection(db, child, (2, *values), commit=deferred)
        _expect_rejection(db, child, (None, *values))
        if design.sharing == 'unique':
            _expect_rejection(db, child, (1, *values))
        else:
            db.execute(child, (1, *values))
            db.rollback()
        empty = (2,) + (None,) * len(values)
        if design.presence == 'optional':
            db.executemany(child, [empty, empty])
            db.rollback()
        else:
            _expect_rejection(db, child, empty)
        if len(values) > 1:
            for i in range(len(values)):
                _expect_rejection(db, child, (1, *values[:i], None, *values[i+1:]))
        if deferred:
            db.execute(child, (2, *values))
            db.execute(parent, (2, *values))
        else:
            db.execute(parent, (2, *values))
            db.execute(child, (2, *values))
        db.commit()
        if db.execute('PRAGMA foreign_key_check').fetchone():
            raise RuntimeError('Foreign key violation')
        for table in (r.child, r.parent):
            actual = db.execute(f'SELECT * FROM "{table}" ORDER BY 1').fetchall()
            if actual != [(1, *values), (2, *values)]:
                raise RuntimeError('Unexpected rows after rollback')


def recommend(parts):
    if len(parts) != 6:
        return USAGE
    try:
        design = Design.parse(*parts)
        verify(design)
    except (ValueError, RuntimeError, sqlite3.Error):
        return 'No verified design. ' + USAGE
    reason = [
        'Tenant and key must match the same parent.',
        'The whole link may be absent.' if design.presence == 'optional' else 'Every key part is required.',
        'Only one child may use a given parent.' if design.sharing == 'unique' else 'Children may share a parent.',
        'Resolve missing parents before commit.' if design.timing == 'deferred' else 'Insert the parent first.',
    ]
    return ('Synthetic SQLite design only. ' + ' '.join(reason) +
            '\nPRAGMA foreign_keys=ON;\n' + ';\n'.join(design.statements()) +
            ';\nTested key reuse across tenants, invalid links, nulls, sharing and rollback in memory. '
            'Roll back a failed transaction before retrying. No project files changed.')
