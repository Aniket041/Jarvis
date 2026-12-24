"""Review a proposed tenant relationship on synthetic, in-memory SQLite tables."""
from contextlib import closing
from dataclasses import dataclass
import re
import sqlite3

HELP = ('/db check orders.customer_id customers.id [tenant_id] [bare|index|scoped]. '
        'Use table.column names only. Reviews a synthetic relationship in memory. '
        'Use /db design for composite keys or /db suggest for a local preview.')
IDENTIFIER = re.compile(r'[a-zA-Z][a-zA-Z0-9_]{0,47}')


@dataclass(frozen=True)
class Relation:
    child: str
    link: str
    parent: str
    key: str
    tenant: str

    @classmethod
    def parse(cls, child, parent, tenant='tenant_id'):
        left, right = child.split('.'), parent.split('.')
        if len(left) != 2 or len(right) != 2:
            raise ValueError('Expected table.column')
        return cls(*left, *right, tenant)

    def __post_init__(self):
        fields = (self.child, self.link, self.parent, self.key, self.tenant)
        if any(not IDENTIFIER.fullmatch(x) or x.lower().startswith('sqlite_') for x in fields):
            raise ValueError('Invalid identifier')
        if (self.child.lower() == self.parent.lower()
                or self.tenant.lower() in (self.link.lower(), self.key.lower())):
            raise ValueError('Ambiguous relationship')


def _probe(rel, mode):
    """Create only fixed templates. Verify both behavior and actual key metadata."""
    if mode not in ('bare', 'index', 'scoped'):
        raise ValueError('Unsupported proposal')
    t, c, f, p, k = (f'"{s}"' for s in
                     (rel.tenant, rel.child, rel.link, rel.parent, rel.key))
    clause = f'FOREIGN KEY ({t}, {f}) REFERENCES {p} ({t}, {k})'
    suffix = ', ' + clause if mode == 'scoped' else ''
    with closing(sqlite3.connect(':memory:')) as db:
        db.execute('PRAGMA foreign_keys=ON')
        if db.execute('PRAGMA foreign_keys').fetchone() != (1,):
            raise RuntimeError('Foreign keys unavailable')
        db.execute(f'CREATE TABLE {p} ({t} INTEGER NOT NULL, {k} INTEGER NOT NULL, '
                   f'PRIMARY KEY ({t}, {k})) STRICT')
        db.execute(f'CREATE TABLE {c} ({t} INTEGER NOT NULL, {f} INTEGER NOT NULL{suffix}) STRICT')
        if mode == 'index':
            db.execute(f'CREATE INDEX "__lookup" ON {c} ({t}, {f})')
        db.executemany(f'INSERT INTO {p} VALUES (?,?)', [(1, 7), (2, 7), (2, 9)])
        db.commit()
        mapping = db.execute('SELECT "table","from","to" FROM pragma_foreign_key_list(?) '
                             'ORDER BY id,seq', (rel.child,)).fetchall()
        expected = [(rel.parent, rel.tenant, rel.tenant), (rel.parent, rel.link, rel.key)]
        try:
            db.execute('BEGIN')
            insert = f'INSERT INTO {c} VALUES (?,?)'
            db.executemany(insert, [(1, 7), (2, 7), (2, 9)])
            for values, code in [((1, 9), sqlite3.SQLITE_CONSTRAINT_FOREIGNKEY),
                                 ((1, 8), sqlite3.SQLITE_CONSTRAINT_FOREIGNKEY),
                                 ((None, 7), sqlite3.SQLITE_CONSTRAINT_NOTNULL),
                                 ((1, None), sqlite3.SQLITE_CONSTRAINT_NOTNULL)]:
                try:
                    db.execute(insert, values)
                except sqlite3.IntegrityError as exc:
                    if exc.sqlite_errorcode != code:
                        raise
                else:
                    return None
            if mapping != expected or db.execute('PRAGMA foreign_key_check').fetchone():
                return None
            return clause
        finally:
            db.rollback()
            if db.execute(f'SELECT 1 FROM {c}').fetchone():
                raise RuntimeError('Rollback failed')


def review_relation(relation, proposal):
    for mode in ([proposal] if proposal == 'scoped' else [proposal, 'scoped']):
        clause = _probe(relation, mode)
        if clause:
            return clause, mode != proposal
    raise RuntimeError('Relationship verification failed')


def handle_database_command(text, session=None):
    parts = text.split()
    if not parts or parts[0].lower() != '/db':
        return None
    if len(parts) >= 2 and parts[1].lower() == 'suggest':
        from .relationship_policy import suggest
        return suggest(parts[2:], session)
    if len(parts) >= 2 and parts[1].lower() == 'design':
        from .relationship_design import recommend
        return recommend(parts[2:])
    if len(parts) not in (4, 5, 6) or parts[1].lower() != 'check':
        return HELP
    try:
        rel = Relation.parse(*parts[2:5])
        clause, repaired = review_relation(rel, parts[5].lower() if len(parts) == 6 else 'bare')
    except ValueError:
        return HELP
    except (RuntimeError, sqlite3.Error):
        return 'Could not verify the relationship. No database was changed.'
    status = ('The proposed link allowed a cross-tenant row. Tested a corrected design.'
              if repaired else 'The scoped design passed.')
    return (f'{status}\nChild table "{rel.child}" needs {clause}.\n'
            f'Parent needs UNIQUE ("{rel.tenant}", "{rel.key}"). Use NOT NULL keys and '
            'enable foreign_keys on every connection. An index alone cannot enforce membership.\n'
            'Synthetic SQLite check only. Valid links passed, foreign and missing parents and '
            'nulls were rejected, and test rows rolled back. No project database was opened.')
