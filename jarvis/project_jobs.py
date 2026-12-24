"""Durable workspace queue. Only fixed, local operations are dispatchable."""
import json
import re
import sqlite3
import threading
import time
import uuid

from . import resources, sample_report
from .project_memory import allowed, audit, number

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs(
    id INTEGER PRIMARY KEY AUTOINCREMENT, project TEXT NOT NULL REFERENCES projects(id),
    kind TEXT NOT NULL, state TEXT NOT NULL, step INTEGER DEFAULT 0,
    owner TEXT, deadline REAL, detail TEXT DEFAULT '', payload TEXT DEFAULT '');
CREATE INDEX IF NOT EXISTS project_jobs ON jobs(project,id);
"""
HELP = ('/project job plan brief|region|item, then /project job approve ID. '
        'Use /project job list, status ID, pause ID, resume ID or cancel ID.')
ACTIVE = ('queued', 'running', 'waiting')
KINDS = {'brief': 'export the current project checklist as tasks.json',
         'region': 'generate and verify sample sales by region',
         'item': 'generate and verify sample sales by item'}


def expire(db):
    rows = db.execute("SELECT id,project FROM jobs WHERE state IN ('queued','running','waiting') "
                      "AND deadline<=?", (time.time(),)).fetchall()
    for ident, project in rows:
        db.execute("UPDATE jobs SET state='paused', detail='approval expired' WHERE id=?", (ident,))
        audit(db, project, f'job #{ident} paused on expiry')


class Queue:
    def __init__(self, workspace):
        self.workspace = workspace
        self.owner = uuid.uuid4().hex
        self.lock = threading.Lock()
        self.thread = None

    def command(self, db, project, value):
        expire(db)
        op, _, arg = value.partition(' ')
        if op == 'plan' and arg in KINDS:
            ident = db.execute("INSERT INTO jobs(project,kind,state) VALUES (?,?,'proposed')",
                               (project, arg)).lastrowid
            audit(db, project, f'planned job #{ident} {arg}')
            return (f'Job #{ident} will {KINDS[arg]} in job-{ident}. Nothing has run. '
                    f'Use /project allow jobs 15 then /project job approve {ident}.')
        if op == 'list':
            rows = db.execute('SELECT id,kind,state,step,detail FROM jobs WHERE project=? '
                              'ORDER BY id DESC LIMIT 10 OFFSET ?', (project, (number(arg or '1')-1)*10))
            return '\n'.join(f'#{i} {k} {s} {n}/3 {d}' for i,k,s,n,d in rows) or 'No jobs.'
        if op not in {'status', 'approve', 'cancel', 'pause', 'resume'}:
            return HELP
        ident = number(arg)
        row = db.execute('SELECT kind,state,step,detail FROM jobs WHERE project=? AND id=?',
                         (project, ident)).fetchone()
        if not row:
            raise ValueError('Job not found in this project.')
        kind, state, step, detail = row
        if op == 'status':
            return f'#{ident} {kind} {state} {step}/3 {detail}'
        if state in ('complete', 'cancelled'):
            raise ValueError('Job already finished.')
        if op in ('pause', 'cancel'):
            if op == 'pause' and state not in ACTIVE:
                raise ValueError('Only queued or active jobs can pause.')
            target = 'paused' if op == 'pause' else 'cancelled'
            db.execute("UPDATE jobs SET state=?, detail='prior outputs retained', "
                       "payload=CASE WHEN ?='cancelled' THEN '' ELSE payload END WHERE id=?", (target, target, ident))
        else:
            if (op == 'approve' and state != 'proposed') or (op == 'resume' and state not in ('failed','paused')):
                raise ValueError('Review job status before approval or resumption.')
            if not allowed(db, project, 'jobs'):
                audit(db, project, f'blocked job #{ident}')
                return 'Job permission is off. Use /project allow jobs 15 first.'
            if kind not in KINDS:
                raise ValueError('Unknown job type.')
            target = 'queued'
            db.execute("UPDATE jobs SET state=?,owner=?,deadline=?,detail='' WHERE id=?",
                       (target, self.owner, time.time()+120, ident))
        audit(db, project, f'job #{ident} {target}')
        return f'Job #{ident} {target}. Check /project job status {ident}.'

    def start(self):
        with self.lock:
            if self.thread and self.thread.is_alive():
                return
            self.thread = threading.Thread(target=self._work, daemon=True, name='jarvis-project-jobs')
            self.thread.start()

    def _work(self):
        while True:
            # Serialize the empty-queue check with start() to avoid losing a new approval.
            with self.lock:
                try:
                    delay = self.tick()
                except (OSError, sqlite3.Error, ValueError):
                    # No commit on storage failure. The durable lease expires without replay.
                    delay = None
                if delay is None:
                    self.thread = None
                    return
            time.sleep(delay)

    def tick(self):
        # Each short step and its checkpoint use a single writer transaction. A
        # concurrent pause/revoke takes effect at the boundary before the next step.
        with self.workspace.transaction() as db:
            expire(db)
            row = db.execute("SELECT id,project,kind,step,payload,state FROM jobs WHERE owner=? "
                             "AND state IN ('queued','running','waiting') ORDER BY id LIMIT 1",
                             (self.owner,)).fetchone()
            if not row:
                return None
            ident, project, kind, step, payload, old_state = row
            started = time.monotonic()
            state, detail = 'running', ''
            capacity = 'not measured'
            try:
                if not allowed(db, project, 'jobs'):
                    state, detail = 'paused', 'permission expired'
                else:
                    ready, capacity = resources.capacity(self.workspace.root)
                    if not ready:
                        state, detail = 'waiting', 'low resources - ' + capacity
                    else:
                        step, payload, detail = self._advance(db, ident, project, kind, step, payload)
                        if step == 3:
                            state = 'complete'
            except (ValueError, OSError) as exc:
                state, detail = 'failed', f'{type(exc).__name__}. Check inputs and existing output.'
            db.execute('UPDATE jobs SET state=?,step=?,detail=?,payload=? WHERE id=?',
                       (state, step, detail, payload, ident))
            if state != 'waiting' or old_state != state:
                ms = round((time.monotonic()-started)*1000)
                audit(db, project, f'job #{ident} {state} {step}/3, {ms} ms, {capacity}')
            return 1 if state == 'waiting' else .15

    def _advance(self, db, ident, project, kind, step, payload):
        if not re.fullmatch('[0-9a-f]{32}', project) or kind not in KINDS or not 0 <= step < 3:
            raise ValueError('Invalid job record.')
        parent = self.workspace.root / project
        sample_report._check_path(parent)
        folder = parent / f'job-{ident}'
        sample_report._check_path(folder)
        folder.mkdir(exist_ok=True)
        if kind == 'brief':
            path = folder / 'tasks.json'
            if step == 0:
                tasks = db.execute('SELECT id,title,done FROM tasks WHERE project=? ORDER BY id LIMIT 101',
                                   (project,)).fetchall()
                if len(tasks) > 100:
                    raise ValueError('Checklist too large.')
                payload = json.dumps([dict(id=i, title=t, done=bool(d)) for i,t,d in tasks], ensure_ascii=False)
                if len(payload.encode()) > 65536:
                    raise ValueError('Checklist too large.')
            elif step == 1:
                sample_report._publish(path, payload.encode(), lambda: False)
            elif sample_report._read(path) != payload.encode():
                raise ValueError('Output changed.')
            return step+1, payload if step < 2 else '', str(path.relative_to(parent))
        fixtures = folder / 'fixtures'
        sample_report._check_path(fixtures)
        fixtures.mkdir(exist_ok=True)
        sample_report._publish(fixtures / 'sample_sales.html', sample_report.sample_page(sample_report.ROOT),
                               lambda: False)
        result = sample_report.run_report(kind, root=folder, one_step=True)
        if result.status not in ('Paused','Complete') or result.verified <= step:
            raise ValueError('Report verification failed.')
        return result.verified, '', f'job-{ident}/data/sample-reports/{kind}'
