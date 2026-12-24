"""Opt-in project retrieval and permissions. Audit entries omit memory contents."""
import re
import time
import unicodedata

SCHEMA = """
CREATE TABLE IF NOT EXISTS grants(
    project TEXT REFERENCES projects(id), scope TEXT, expires INTEGER,
    PRIMARY KEY(project,scope));
CREATE TABLE IF NOT EXISTS audit(
    id INTEGER PRIMARY KEY, project TEXT REFERENCES projects(id),
    action TEXT, created TEXT DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS project_audit ON audit(project,id);
CREATE TABLE IF NOT EXISTS memories(
    id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT REFERENCES projects(id),
    category TEXT NOT NULL, body TEXT NOT NULL);
CREATE VIRTUAL TABLE IF NOT EXISTS recall USING fts5(body, tokenize='unicode61 categories ''L* N* M*''');
"""
SCOPES = ('recall', 'jobs', 'edit')
HELP = ('/project memory save TEXT | last | decision TEXT | fix TEXT | find WORDS | list [PAGE] | '
        'edit ID TEXT | delete ID. Use /project allow recall 30 for 30 minutes of local chat recall.')


def audit(db, project, action):
    db.execute('INSERT INTO audit(project,action) VALUES (?,?)', (project, action))


def allowed(db, project, scope):
    row = db.execute('SELECT expires FROM grants WHERE project=? AND scope=?', (project, scope)).fetchone()
    return (scope == 'edit') if row is None else row[0] > time.time()


def permissions(db, project, verb, value):
    if verb == 'audit':
        page = number(value or '1')
        rows = db.execute('SELECT created,action FROM audit WHERE project=? ORDER BY id DESC LIMIT 10 OFFSET ?',
                          (project, (page-1)*10))
        return '\n'.join(f'{stamp} UTC {event}' for stamp, event in rows) or 'No entries.'
    if verb == 'permissions' and not value:
        rows = dict(db.execute("SELECT scope, datetime(expires,'unixepoch') FROM grants WHERE project=?",
                               (project,)))
        lines = []
        for scope in SCOPES:
            status = 'off'
            if allowed(db, project, scope):
                status = f'allowed until {rows[scope]} UTC' if scope in rows else 'allowed'
            lines.append(f'{scope}: {status}')
        return '\n'.join(lines)
    scope, _, minutes = value.partition(' ')
    if scope not in SCOPES or verb not in ('allow', 'deny') or (verb == 'deny' and minutes):
        raise ValueError('Use /project allow recall|jobs|edit MINUTES or /project deny SCOPE.')
    duration = number(minutes) if verb == 'allow' else 0
    if duration > 1440:
        raise ValueError('Maximum grant is 1440 minutes.')
    if scope == 'jobs' and (verb == 'deny' or not allowed(db, project, scope)):
        db.execute("UPDATE jobs SET state='paused', detail='permission revoked' "
                   "WHERE project=? AND state IN ('queued','running','waiting')", (project,))
    db.execute('INSERT OR REPLACE INTO grants VALUES (?,?,?)', (project, scope, int(time.time()) + duration*60))
    event = f'{verb} {scope}' + (f' for {duration} minutes' if duration else '')
    audit(db, project, event)
    return event


def number(value):
    if not re.fullmatch('[1-9][0-9]{0,11}', value):
        raise ValueError('Expected a positive numeric ID, page or duration.')
    return int(value)


def words(text):
    # Match the FTS tokenizer, including dependent vowel signs in Devanagari.
    return ''.join(c if unicodedata.category(c)[0] in 'LNM' else ' ' for c in text.lower()).split()


def search(db, project, query, limit=5):
    tokens = [w for w in words(query)
              if w not in {'what','which','when','how','the','is','our','my','for','and','a','do','we','in'}]
    if not tokens:
        return []
    match = ' OR '.join(f'"{word}"' for word in dict.fromkeys(tokens[:24]))
    return db.execute('SELECT m.id,m.category,m.body FROM recall JOIN memories m ON m.id=recall.rowid '
                      'WHERE recall MATCH ? AND m.project=? ORDER BY rank, m.id DESC LIMIT ?',
                      (match, project, limit)).fetchall()


def project_sources(db, project, text):
    """Select relevant 12A requirements/notes without duplicating the event log."""
    terms = {w for w in words(text) if len(w) >= 3} - {
        'our','the','and','for','what','which','with','how','when','from','that','project'}
    if not terms:
        return []
    rows = db.execute("SELECT id,kind,body FROM events WHERE project=? AND kind IN ('Requirement','Note') "
                      "ORDER BY id DESC LIMIT 100", (project,))
    return [(f'event-{i}', kind, body) for i,kind,body in rows
            if terms.intersection(words(body))][:2]


def save(db, project, category, body):
    ident = db.execute('INSERT INTO memories(project,category,body) VALUES (?,?,?)',
                       (project, category, body)).lastrowid
    db.execute('INSERT INTO recall(rowid,body) VALUES (?,?)', (ident, body))
    audit(db, project, f'saved {category} #{ident}')
    return ident


def command(db, project, value, last):
    op, _, text = value.partition(' ')
    if op in ('find', 'list'):
        if op == 'find':
            rows = search(db, project, text)
        else:
            rows = db.execute('SELECT id,category,body FROM memories WHERE project=? '
                              'ORDER BY id DESC LIMIT 10 OFFSET ?', (project, (number(text or '1')-1)*10))
        return '\n'.join(f'#{i} {kind}: {body}' for i, kind, body in rows) or 'No matching memories.'
    if op not in ('last', 'save', 'decision', 'fix', 'delete', 'edit'):
        return HELP
    if op == 'last':
        if text or not last:
            raise ValueError('No eligible chat exchange. Save a short summary instead.')
        text = ' '.join(last.split())
    if op in ('edit', 'delete'):
        raw, _, text = text.partition(' ')
        ident = number(raw)
        if not db.execute('SELECT 1 FROM memories WHERE id=? AND project=?', (ident, project)).fetchone():
            raise ValueError('Memory not found in this project.')
        if op == 'delete' and text:
            raise ValueError('Use /project memory delete ID.')
    if op != 'delete' and (not text.strip() or len(text) > 1600 or not text.isprintable()):
        raise ValueError('Save 1 to 1600 printable characters. Summarize longer exchanges.')
    if op not in ('edit', 'delete'):
        ident = save(db, project, 'exchange' if op == 'last' else op, text)
        return f'Saved memory #{ident}.'
    db.execute('DELETE FROM recall WHERE rowid=?', (ident,))
    if op == 'delete':
        db.execute('DELETE FROM memories WHERE id=?', (ident,))
    else:
        db.execute('UPDATE memories SET body=? WHERE id=?', (text, ident))
        db.execute('INSERT INTO recall(rowid,body) VALUES (?,?)', (ident, text))
    audit(db, project, f'{op} memory #{ident}')
    return f"Memory #{ident} {'deleted' if op == 'delete' else 'updated'}."
