"""Single-file text proposals with explicit optional isolated test execution."""
from dataclasses import dataclass
import difflib
import os
from pathlib import Path
from .paths import PROJECT_ROOT
import re
import tempfile
import uuid
from .code_provider import CodeRouter, MAX_BYTES
from .code_diagnostics import mutable_cache_arguments, read_before_assignment
from .review_store import ReviewStore

ROOT = PROJECT_ROOT


def review_warnings(candidate):
    source = candidate.decode('utf-8-sig')
    warnings = read_before_assignment(source) + mutable_cache_arguments(source)
    return ''.join(f'Review warning: {message}\n' for message in warnings[:6])


@dataclass
class Proposal:
    id: str
    target: str
    before: bytes
    after: bytes
    applied: bool = False


class CodeReview:
    def __init__(self, session, root=ROOT):
        self.session = session
        self.root = Path(root).resolve()
        self.router = CodeRouter(session, settings=self.root / 'data' / 'code-mode')
        self.proposals = {}
        self.store = ReviewStore(self.root)
        self.reviewed = set()
        from .review_execution import ReviewExecution
        self.execution = ReviewExecution(self)

    def path(self, name):
        # Deliberately exclude configuration, credentials, dependencies and nested paths.
        if not re.fullmatch(r'(?:jarvis|tests)/[A-Za-z_][A-Za-z_0-9]*\.py', name):
            raise ValueError('Select one existing jarvis/NAME.py or tests/NAME.py file.')
        target = self.root / name
        for item in (target.parent, target):
            if item.is_symlink() or item.is_junction():
                raise ValueError('Linked paths are not supported.')
        if not target.is_file() or not target.resolve().is_relative_to(self.root):
            raise ValueError('Source file is unavailable or outside the project.')
        if target.stat().st_size > MAX_BYTES:
            raise ValueError('File exceeds the 64 KB review limit.')
        return target

    def propose(self, name, instruction):
        target = self.path(name)
        before = target.read_bytes()
        if not instruction.strip() or len(instruction) > 1500:
            raise ValueError('Give a change instruction of 1-1500 characters.')
        after = self.router.project(name, instruction, before)
        if after == before:
            return 'No source change proposed.'
        if self.path(name).read_bytes() != before:
            raise ValueError('Source changed while generating. Request a fresh proposal.')
        ident = uuid.uuid4().hex[:12]
        # Isolated review artifacts, not an execution sandbox.
        folder = self.root / '.cache' / 'code-proposals' / ident
        for parent in (self.root / '.cache', folder.parent):
            if parent.is_symlink() or parent.is_junction():
                raise ValueError('Review directory cannot be a linked path.')
        folder.mkdir(parents=True, exist_ok=False)
        (folder / 'before.py').write_bytes(before)
        (folder / 'candidate.py').write_bytes(after)
        diff = ''.join(difflib.unified_diff(before.decode('utf-8-sig').splitlines(True),
                     after.decode('utf-8').splitlines(True), fromfile=name, tofile=name+' (proposed)'))
        (folder / 'change.diff').write_text(diff, encoding='utf-8')
        self.proposals[ident] = Proposal(ident, name, before, after)
        self.store.create(self.proposals[ident])
        self.reviewed.add(ident)
        warnings = review_warnings(after)
        return (f'Proposal {ident} for {name}. Syntax check passed; behavioral tests NOT run. Nothing applied.\n'
                f'{warnings}'
                f'{diff}\nReview artifacts: {folder}\n'
                f'To apply this exact candidate type /code approve {ident}. To discard: /code discard {ident}.')

    def replace(self, proposal, rollback=False):
        data, before, after = self.store.load(proposal.id)
        if (before, after, data['target']) != (proposal.before, proposal.after, proposal.target):
            raise ValueError('Proposal changed since review.')
        target = self.path(proposal.target)
        expected, replacement = (proposal.after, proposal.before) if rollback else (proposal.before, proposal.after)
        if target.read_bytes() != expected:
            raise ValueError('File changed since review/application. Refusing to overwrite newer work.')
        data['state'] = 'rolling_back' if rollback else 'applying'
        self.store.save(data, 'rollback_requested' if rollback else 'approval_requested')
        fd, temp = tempfile.mkstemp(prefix='.jarvis-review-', dir=target.parent)
        try:
            with os.fdopen(fd, 'wb') as stream:
                stream.write(replacement)
                stream.flush()
                os.fsync(stream.fileno())
            if self.path(proposal.target).read_bytes() != expected:
                raise ValueError('Source changed before replacement; nothing applied.')
            os.replace(temp, target)
        finally:
            if os.path.exists(temp):
                os.unlink(temp)
        proposal.applied = not rollback
        data['state'] = 'rolled_back' if rollback else 'applied'
        self.store.save(data, data['state'])
        return ('Rolled back' if rollback else 'Applied') + f' {proposal.id}. Running modules were not reloaded.\n' + self.execution.report(proposal.id)

    def load_proposal(self, ident):
        data, before, after = self.store.load(ident)
        target = self.path(data['target'])
        if data['state'] in {'applying', 'rolling_back'}:
            current = target.read_bytes()
            if current == after:
                data['state'] = 'applied'
            elif current == before:
                data['state'] = 'rolled_back' if data['state'] == 'rolling_back' else 'proposed'
            else:
                raise ValueError('Interrupted operation conflicts with current source; manual recovery required. No source changed.')
            self.store.save(data, 'recovered_'+data['state'])
        if data['state'] == 'discarded':
            raise ValueError('Proposal was discarded.')
        proposal = Proposal(ident, data['target'], before, after, data['state'] == 'applied')
        old = self.proposals.get(ident)
        if old is not None and (old.before, old.after, old.target) != (before, after, proposal.target):
            self.reviewed.discard(ident)
        self.proposals[ident] = proposal
        return proposal, data

    def command(self, text):
        action, _, rest = text.strip().partition(' ')
        if action == 'mode':
            if rest.strip():
                self.router.set_mode(rest.strip())
            return f'Code mode: {self.router.mode()}. Project edits use local Ollama.'
        if action == 'recover' and rest.strip() == '--windows':
            from .windows_runner import recover
            return recover()
        if action == 'recover':
            from .execution_journal import ExecutionJournal
            from .isolated_runner import CLI
            with ExecutionJournal() as journal:
                return journal.recover(CLI)
        if action == 'test':
            ident, separator, test_name = rest.partition('|')
            if not separator:
                raise ValueError('Use /code test ID | tests/test_NAME.py')
            if ident.strip().startswith('--windows '):
                return self.execution.start(ident.strip()[10:].strip(), test_name.strip(), windows=True)
            return self.execution.start(ident.strip(), test_name.strip())
        if action == 'result':
            return self.execution.report(rest.strip())
        if action == 'cancel-test':
            self.execution.cancel.set()
            return 'Test cancellation requested. Check /code result ID for cleanup confirmation.'
        if self.execution.active and action in {'approve', 'rollback', 'discard', 'propose'}:
            raise ValueError('Wait for the active test or cancel it before changing proposals.')
        if action == 'list':
            rows = []
            for ident in self.store.ids():
                try:
                    data, _, _ = self.store.load(ident)
                    rows.append(f"{ident}: {data['target']} [{data['state']}]")
                except Exception:
                    rows.append(ident + ': unreadable or invalid; inspect artifacts')
            return '\n'.join(rows) or 'No saved proposals.'
        if action == 'show':
            proposal, data = self.load_proposal(rest.strip())
            self.reviewed.add(proposal.id)
            diff = ''.join(difflib.unified_diff(proposal.before.decode('utf-8-sig').splitlines(True), proposal.after.decode('utf-8').splitlines(True), fromfile=proposal.target, tofile=proposal.target+' (candidate)'))
            warnings = review_warnings(proposal.after)
            return f"{proposal.id} [{data['state']}]\n{self.execution.report(proposal.id)}\n{warnings}{diff}\nJournal: " + ', '.join(e['event'] for e in data['events'])
        if action == 'propose':
            name, separator, instruction = rest.partition('|')
            if not separator:
                raise ValueError('Use /code propose jarvis/NAME.py | requested change')
            return self.propose(name.strip(), instruction.strip())
        if action in {'approve', 'rollback', 'discard'}:
            ident = rest.strip()
            proposal, data = self.load_proposal(ident)
            if action == 'discard':
                if proposal.applied:
                    raise ValueError('Applied proposals must retain rollback records. Roll back first if appropriate.')
                data['state'] = 'discarded'
                self.store.save(data, 'discarded')
                self.proposals.pop(ident, None)
                self.reviewed.discard(ident)
                return 'Proposal retired. Review artifacts retained; no source changed.'
            if ident not in self.reviewed:
                raise ValueError('Review the persisted diff with /code show ID in this session before approval or rollback.')
            if (action == 'approve') == proposal.applied:
                raise ValueError('Proposal is already applied.' if proposal.applied else 'Proposal has not been applied.')
            if action == 'approve' and not data.get('test_report'):
                raise ValueError('Run /code test ID | tests/test_NAME.py and review the result before approval. Syntax alone is insufficient.')
            if action == 'approve' and data.get('test_report'):
                report = data['test_report']
                description = self.execution.report(ident)
                if report.get('status') != 'passed' or not report.get('cleanup_ok') or description.startswith('STALE'):
                    raise ValueError('A current passing test with confirmed cleanup is required after testing was requested. ' + description)
            return self.replace(proposal, rollback=action == 'rollback')
        return ('/code mode [offline]; /code list; /code show ID; /code propose jarvis/NAME.py | change; /code test ID | tests/test_NAME.py; /code result ID; /code cancel-test; /code recover; /code approve ID; /code discard ID; /code rollback ID. '
                'Text-only, single-file review. Passing isolated Linux/stdlib tests required before approval; no automatic restart. '
                'Snapshots and recovery journal persist in .cache/code-proposals. After restart, show the diff before approval/rollback.')


def handle_code_command(session, text):
    if text != '/code' and not text.startswith('/code '):
        return None
    try:
        if not hasattr(session, '_code_review'):
            session._code_review = CodeReview(session)
        return session._code_review.command(text[5:].strip())
    except Exception as exc:
        return f'Code review failed: {exc}. Inspect the proposal/source before retrying.'



