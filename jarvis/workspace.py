"""Project records for one local Windows account. Saved text is never executed."""
from contextlib import closing, contextmanager
from pathlib import Path
from .paths import PROJECT_ROOT
import re
import sqlite3
import unicodedata
import uuid
from . import project_memory, project_jobs


ROOT = PROJECT_ROOT / 'data' / 'workspace'
HELP = (
    '/project new NAME | /project list | /project resume [NAME] | /project status\n'
    '/project require TEXT | /project task TEXT | /project done ID | /project reopen ID\n'
    '/project note TEXT | /project history | /project folder\n'
    'Use /project tasks, requirements, history or list with a page number for older entries. '
    'Tasks are a checklist. See /project memory, /project permissions, /project audit, '
    '/project job and /project resources. Use /project allow SCOPE MINUTES or /project deny SCOPE.'
)
SCHEMA = """
CREATE TABLE IF NOT EXISTS projects(
    id TEXT PRIMARY KEY, name TEXT NOT NULL, lookup TEXT UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS selection(
    slot INTEGER PRIMARY KEY CHECK(slot=1), project TEXT REFERENCES projects(id));
CREATE TABLE IF NOT EXISTS tasks(
    id INTEGER PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id),
    title TEXT NOT NULL, done INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS events(
    id INTEGER PRIMARY KEY, project TEXT NOT NULL REFERENCES projects(id),
    kind TEXT NOT NULL, body TEXT NOT NULL, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
CREATE INDEX IF NOT EXISTS workspace_events ON events(project,id);
CREATE INDEX IF NOT EXISTS workspace_tasks ON tasks(project,done,id);
"""


def parse(text):
    """Recognize only explicit user commands, preserving the content of notes and tasks."""
    text = text.strip()
    if re.match(r'^/project(?:\s|$)', text, re.I):
        verb, _, value = text[8:].strip().partition(' ')
        return verb.lower() or 'help', value.strip()
    spoken = text.rstrip('.!?').strip()
    for pattern, verb in (
        (r'create (?:a |new |a new )?project (?:called |named )?(.+)', 'new'),
        (r'(?:continue|resume) (?:my |our |the )?project(?: (.+))?', 'resume'),
        (r'(?:continue|resume) (?:my |our |the )?(.+) project', 'resume'),
        (r'(?:show |list )?(?:my |our )?projects', 'list'),
        (r'(?:show )?(?:my |our )?project status', 'status'),
        (r'add (?:a )?project (?:task|to-do)[,:]? (.+)', 'task'),
        (r'add (?:a )?project requirement[,:]? (.+)', 'require'),
        (r'(?:save|add) (?:a )?project note[,:]? (.+)', 'note'),
        (r'mark (?:project )?task (\d+) (?:done|complete)', 'done'),
        (r'reopen (?:project )?task (\d+)', 'reopen'),
    ):
        match = re.fullmatch(pattern, spoken, re.I)
        if match:
            return verb, (match[1] or '').strip() if match.groups() else ''
    return None


def checked(value, limit):
    if not value or len(value) > limit or not value.isprintable():
        raise ValueError(f'Use 1 to {limit} printable characters on one line.')
    return value


def key(name):
    return ' '.join(unicodedata.normalize('NFKC', name).casefold().split())


def safe_path(path):
    if path.is_symlink() or path.is_junction():
        raise ValueError('Linked workspace paths are not supported.')
    return path


class Workspace:
    def __init__(self, root=ROOT):
        self.root = Path(root)
        self.active = None  # Per-session pin. Other windows cannot redirect writes.
        self.jobs = project_jobs.Queue(self)

    @contextmanager
    def transaction(self):
        safe_path(self.root.parent)
        safe_path(self.root).mkdir(parents=True, exist_ok=True)
        db_path = safe_path(self.root / 'projects.sqlite3')
        with closing(sqlite3.connect(db_path, timeout=3)) as db:
            db.execute('PRAGMA foreign_keys=ON')
            db.executescript(SCHEMA + project_memory.SCHEMA + project_jobs.SCHEMA)
            with db:
                db.execute('BEGIN IMMEDIATE')
                yield db

    def recall(self, text):
        if not self.active:
            return []
        with self.transaction() as db:
            if not project_memory.allowed(db, self.active, 'recall'):
                return []
            rows = project_memory.search(db, self.active, text, 3)
            rows.extend(project_memory.project_sources(db, self.active, text))
            if rows:
                project_memory.audit(db, self.active, 'recall ' + ','.join(str(r[0]) for r in rows))
            return [dict(kind=kind, text=body[:400]) for _, kind, body in rows]

    def handle(self, command, *, last=None):
        verb, value = command
        if verb not in {'new', 'resume', 'list', 'status', 'tasks', 'requirements',
                        'history', 'require', 'task', 'done', 'reopen', 'note', 'folder',
                        'memory', 'allow', 'deny', 'permissions', 'audit', 'job'}:
            return HELP
        try:
            with self.transaction() as db:
                result, selected = self._command(db, verb, value, last)
            self.active = selected
            if verb == 'job' and value.partition(' ')[0] in ('approve', 'resume') and result.startswith('Job #'):
                self.jobs.start()
            return result
        except ValueError as error:
            if verb in {'resume', 'new'}:
                self.active = None
            return str(error)
        except (OSError, sqlite3.Error):
            self.active = None
            return 'Workspace unavailable. Check the local data folder and database, then retry.'

    def _command(self, db, verb, value, last):
        project = self.active
        if verb in {'list', 'tasks', 'requirements', 'history'}:
            if value and not re.fullmatch('[1-9][0-9]{0,5}', value):
                raise ValueError('Use a positive page number.')
            offset = (int(value or 1) - 1) * 10
        if verb == 'list':
            rows = db.execute('SELECT name FROM projects ORDER BY lookup LIMIT 10 OFFSET ?', (offset,))
            return '\n'.join(row[0] for row in rows) or 'No projects on this page.', project
        if verb == 'new' or (verb == 'resume' and value):
            name = checked(value, 80)
            lookup = key(name)
            row = db.execute('SELECT id FROM projects WHERE lookup=?', (lookup,)).fetchone()
            if verb == 'new':
                if row:
                    raise ValueError('Project already exists. Use /project resume NAME.')
                project = uuid.uuid4().hex
                db.execute('INSERT INTO projects VALUES (?,?,?)', (project, name, lookup))
            else:
                if not row:
                    # A spoken short name may identify exactly one longer project.
                    matches = db.execute('SELECT id FROM projects WHERE instr(lookup, ?)=1 LIMIT 2',
                                         (lookup + ' ',)).fetchall()
                    if len(matches) != 1:
                        raise ValueError('No unique project match. Use /project list and the full name.')
                    row = matches[0]
                project = row[0]
        if project is None:
            if verb not in {'status', 'resume'}:
                raise ValueError('Select a project with /project resume or /project new NAME first.')
            row = db.execute('SELECT project FROM selection WHERE slot=1').fetchone()
            if not row:
                raise ValueError('No saved project. Use /project new NAME.')
            project = row[0]
        row = db.execute('SELECT name FROM projects WHERE id=?', (project,)).fetchone()
        if not row or not re.fullmatch('[0-9a-f]{32}', project):
            raise ValueError('Invalid project record. Check the workspace database.')
        name = row[0]
        if verb in ('permissions', 'allow', 'deny', 'audit'):
            return project_memory.permissions(db, project, verb, value), project
        if verb == 'job':
            return self.jobs.command(db, project, value), project
        if verb in ('task','require','note','done','reopen') or (
                verb == 'memory' and value.partition(' ')[0] in ('save','last','edit','fix','decision')):
            if not project_memory.allowed(db, project, 'edit'):
                project_memory.audit(db, project, f'blocked {verb}')
                return 'Project edits are disabled. Use /project allow edit 30.', project
        if verb == 'memory':
            return project_memory.command(db, project, value, last), project

        def log(kind, body):
            db.execute('INSERT INTO events(project,kind,body) VALUES (?,?,?)', (project, kind, body))

        if verb in {'new', 'resume'}:
            db.execute('INSERT OR REPLACE INTO selection VALUES (1,?)', (project,))
            log('Created' if verb == 'new' else 'Resumed', name)
            if verb == 'new':
                safe_path(self.root / project).mkdir()
        if verb in {'new', 'resume', 'status'}:
            if verb == 'status' and value:
                raise ValueError('Use /project status or /project resume NAME.')
            label = {'new': 'Created', 'resume': 'Restored', 'status': 'Project'}[verb]
            lines = [f'{label} {name}.']
            for kind in ('Requirement', 'Note'):
                last = db.execute('SELECT body FROM events WHERE project=? AND kind=? ORDER BY id DESC LIMIT 1',
                                  (project, kind)).fetchone()
                if last:
                    lines.append(f'{kind}: {last[0]}')
            last_change = db.execute("SELECT kind,body FROM events WHERE project=? AND kind IN ('Done','Reopened') "
                                     "ORDER BY id DESC LIMIT 1", (project,)).fetchone()
            if last_change:
                lines.append(f'{last_change[0]}: {last_change[1]}')
            count = db.execute('SELECT count(*) FROM tasks WHERE project=? AND done=0', (project,)).fetchone()[0]
            project_jobs.expire(db)
            active = db.execute("SELECT count(*) FROM jobs WHERE project=? "
                                "AND state IN ('queued','running','waiting')", (project,)).fetchone()[0]
            activity = f'{active} active or queued jobs. See /project job list.' if active else 'No tasks running.'
            lines.append(f'{count} pending. {activity}')
            for ident, title in db.execute('SELECT id,title FROM tasks WHERE project=? AND done=0 ORDER BY id LIMIT 3',
                                           (project,)):
                lines.append(f'#{ident} {title}')
            if verb == 'status' and self.active is None:
                lines.append('Use /project resume NAME before editing.')
                return '\n'.join(lines), None
            return '\n'.join(lines), project
        if verb == 'folder':
            folder = safe_path(self.root / project)
            if value or not folder.is_dir():
                raise ValueError('Project folder unavailable. Check the workspace directory.')
            return str(folder), project
        if verb in {'task', 'note', 'require'}:
            body = checked(value, 500)
            kind = {'task': 'Task', 'note': 'Note', 'require': 'Requirement'}[verb]
            if verb == 'task':
                ident = db.execute('INSERT INTO tasks(project,title) VALUES (?,?)', (project, body)).lastrowid
                body = f'#{ident} {body}'
            log(kind, body)
            return f'{name} - {kind} saved: {body}', project
        if verb in {'done', 'reopen'}:
            if not re.fullmatch('[1-9][0-9]{0,17}', value):
                raise ValueError('Use the numeric task ID from /project tasks.')
            row = db.execute('SELECT title,done FROM tasks WHERE project=? AND id=?', (project, value)).fetchone()
            if not row:
                raise ValueError('Task not found in the selected project.')
            done = verb == 'done'
            if row[1] == done:
                return 'Task already in that state.', project
            db.execute('UPDATE tasks SET done=? WHERE project=? AND id=?', (done, project, value))
            kind = 'Done' if done else 'Reopened'
            log(kind, f'#{value} {row[0]}')
            return f'{name} - {kind} #{value} {row[0]}', project
        if verb == 'tasks':
            rows = db.execute('SELECT id,title,done FROM tasks WHERE project=? ORDER BY id DESC LIMIT 10 OFFSET ?',
                              (project, offset))
            lines = [f"#{i} [{'done' if done else 'pending'}] {title}" for i, title, done in rows]
        else:
            rows = db.execute('SELECT created,kind,body FROM events WHERE project=? AND (? OR kind=?) '
                              'ORDER BY id DESC LIMIT 10 OFFSET ?', (project, verb == 'history', 'Requirement', offset))
            lines = [f'{date} UTC {kind}: {body}' for date, kind, body in rows]
        return '\n'.join(lines) or 'No entries on this page.', project
