"""Candidate-bound, asynchronous tests for one source file and one selected test."""
import json
import threading
from .isolated_runner import run_script
from .review_store import sha


def test_script(target, candidate, test_name, test_source):
    files = {target: candidate.decode('utf-8-sig'), test_name: test_source.decode('utf-8-sig')}
    return ("import json, pathlib, sys, tempfile, unittest\n"
            "scratch = tempfile.TemporaryDirectory(prefix='jarvis-review-')\n"
            "root = pathlib.Path(scratch.name)\n"
            "(root / 'jarvis').mkdir()\n(root / 'tests').mkdir()\n"
            "(root / 'jarvis/__init__.py').write_text('')\n"
            f"files = json.loads({json.dumps(files)!r})\n"
            "for name, content in files.items():\n"
            "    (root / name).write_text(content, encoding='utf-8')\n"
            "sys.path.insert(0, str(root))\n"
            f"suite = unittest.defaultTestLoader.discover(str(root / 'tests'), pattern={test_name.split('/')[-1]!r})\n"
            "if suite.countTestCases() == 0: raise RuntimeError('No test cases collected')\n"
            "result = unittest.TextTestRunner(verbosity=2).run(suite)\n"
            "raise SystemExit(0 if result.wasSuccessful() else 1)\n")


class ReviewExecution:
    def __init__(self, review):
        self.review = review
        self.thread = None
        self.cancel = threading.Event()

    @property
    def active(self):
        return self.thread is not None and self.thread.is_alive()

    def start(self, ident, test_name, *, windows=False):
        if self.active:
            raise ValueError('A test is active; use /code cancel-test or /code result ID.')
        proposal, data = self.review.load_proposal(ident)
        if ident not in self.review.reviewed or proposal.applied:
            raise ValueError('Show the unapplied proposal before testing.')
        if not proposal.target.startswith('jarvis/') or proposal.target.endswith('/__init__.py'):
            raise ValueError('Tests currently support a single jarvis module, excluding __init__.py.')
        if not test_name.startswith('tests/test_'):
            raise ValueError('Select an existing tests/test_NAME.py file.')
        tests = self.review.path(test_name).read_bytes()
        if self.review.path(proposal.target).read_bytes() != proposal.before:
            raise ValueError('Source changed since proposal.')
        binding = dict(candidate_sha256=sha(proposal.after), test_path=test_name, test_sha256=sha(tests))
        password = None
        if windows:
            from .windows_runner import ask_password
            password = ask_password()
            binding['backend'] = 'windows'
        data['test_report'] = dict(binding, status='running')
        self.review.store.save(data, 'test_started')
        self.cancel = threading.Event()
        source = test_script(proposal.target, proposal.after, test_name, tests)
        def worker():
            try:
                if windows:
                    from .windows_runner import run_script as run_windows
                    result = run_windows(source, cancel=self.cancel, password=password)
                else:
                    result = run_script(source, cancel=self.cancel)
                current, before, after = self.review.store.load(ident)
                if (before, after) != (proposal.before, proposal.after):
                    raise ValueError('Proposal changed during test.')
                current['test_report'] = dict(result, **binding)
                self.review.store.save(current, 'test_finished')
            except Exception as exc:
                # Retain running journal entry on write failure; never invent success.
                self.error = str(exc)
        self.error = None
        self.thread = threading.Thread(target=worker, name='jarvis-reviewed-test', daemon=False)
        self.thread.start()
        return f'Test started for {ident}. Use /code result {ident} or /code cancel-test. No source applied.'

    def report(self, ident):
        proposal, data = self.review.load_proposal(ident)
        result = data.get('test_report')
        if not result:
            return 'No behavioral test report.'
        if result['status'] == 'running' and not self.active:
            return 'Test incomplete or interrupted; rerun before relying on it. ' + str(getattr(self, 'error', '') or '')
        if result['candidate_sha256'] != sha(proposal.after) or result['test_sha256'] != sha(self.review.path(result['test_path']).read_bytes()):
            return 'STALE test report: candidate or selected test changed. Rerun tests.'
        scope = ('Windows VM, selected test only.' if result.get('backend') == 'windows' else
                 'Linux/standard-library, selected test only; not a Windows/full-project verification.')
        return (f"Test status: {result['status']}; cleanup: {result.get('cleanup_ok', 'pending')}. "
                + scope + '\n' + result.get('output', ''))

