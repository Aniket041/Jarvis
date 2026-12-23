import json
import os
import sqlite3
import subprocess
import sys
from concurrent.futures import CancelledError, Future, ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from unittest import TestCase
from unittest.mock import Mock

from jarvis.code_provider import CodeRouter
from jarvis.trial_budget import BudgetError, Quote, TrialBudget, TrialReply, TrialUnavailable


class RoutingTests(TestCase):
    def setUp(self):
        self.session = Mock(model='local', history=['private'], preferences={'key': 'secret'})
        self.session.inference_options.return_value = {}
        self.chat = self.session.client.chat
        self.remote = Mock()
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name) / 'data' / 'code-mode'
        self.ledger = Path(temp.name) / 'trial.sqlite'
        self.quote = Quote('mock', 10, 20, 2, 3)
        self.remote.quote.return_value = self.quote
        self.router = CodeRouter(self.session, trial_provider=self.remote, settings=self.path,
                                 budget=TrialBudget(self.ledger, 'mock', 80, 1000))
        self.answer = json.dumps({'source': ['def add(a, b):', '    return a + b']})
        self.chat.return_value.message.content = self.answer
        self.remote.submit.side_effect = self.completed

    def completed(self, request, quote):
        job = Future()
        job.set_result(TrialReply(self.answer, 5, 10))
        return job

    def test_local_default_and_private_project_even_after_trial(self):
        expected = self.router.exercise('add')
        with self.assertRaises(ValueError):
            self.router.exercise('add', mode='hybrid')
        self.remote.submit.assert_not_called()
        self.router.set_mode('hybrid')
        self.assertEqual(expected, self.router.exercise('add', mode='hybrid'))
        preview = self.router.preview('add')
        self.assertEqual(vars(preview), dict(name='example.py',
            instruction='Return the sum of two integers.', source='def add(a, b):\n    pass\n'))
        self.router.project('jarvis/example.py', 'hybrid add', b'private = True')
        self.remote.submit.assert_called_once_with(preview, self.quote)
        self.assertEqual(self.chat.call_count, 2)

    def test_failure_never_escalates(self):
        self.router.set_mode('hybrid')
        self.chat.side_effect = TimeoutError
        with self.assertRaises(TimeoutError):
            self.router.project('jarvis/example.py', 'edit', b'private = True')
        for name, mode in [('private.py', 'hybrid'), ('add', 'auto')]:
            with self.assertRaises(ValueError):
                self.router.exercise(name, mode=mode)
        self.remote.submit.assert_not_called()
        with self.assertRaises(ValueError):
            CodeRouter(self.session).exercise('add', mode='hybrid')

    def test_same_candidate_checks_on_both_routes(self):
        self.router.set_mode('hybrid')
        for raw in ['invalid', '{"source":["pass"],"action":"apply"}', '{"source":[]}',
                    json.dumps({'source': ['bad\nline']}), '{"source":["if"]}',
                    json.dumps({'source': ['#' * 64001]}),
                    json.dumps({'source': self.router.preview('add').source})]:
            self.chat.return_value.message.content = self.answer = raw
            for mode in ('hybrid', 'offline'):
                with self.subTest(mode=mode, sample=raw[:30]), self.assertRaises((ValueError, SyntaxError)):
                    self.router.exercise('add', mode=mode)

    def test_offline_cancels_pending_and_discards_running_result(self):
        for running in (False, True):
            self.router.set_mode('hybrid')
            submitted = Event()
            job = Future()
            if running:
                job.set_running_or_notify_cancel()

            def submit(request, quote):
                submitted.set()
                return job

            self.remote.submit.side_effect = submit
            with ThreadPoolExecutor(1) as pool:
                response = pool.submit(self.router.exercise, 'add', mode='hybrid', timeout=3)
                self.assertTrue(submitted.wait(1))
                self.router.set_mode('offline')
                self.assertEqual(self.path.read_bytes(), b'offline')
                with self.assertRaises(CancelledError):
                    response.result(timeout=1)
                if running:
                    job.set_result(TrialReply(self.answer, 5, 10))
                else:
                    self.assertTrue(job.cancelled())
            restarted = CodeRouter(self.session, trial_provider=self.remote, settings=self.path)
            with self.assertRaises(ValueError):
                restarted.exercise('add', mode='hybrid')
        self.assertEqual(self.remote.submit.call_count, 2)
        self.assertEqual(self.charges(), [(80, None, None)] * 2)

    def charges(self):
        db = sqlite3.connect(self.ledger)
        try:
            return db.execute('SELECT cost, inputs, outputs FROM trials ORDER BY id').fetchall()
        finally:
            db.close()

    def test_no_dispatch_without_known_approved_price(self):
        self.router.set_mode('hybrid')
        for budget, quote in [(None, self.quote), (TrialBudget(self.ledger, 'mock'), self.quote),
                              (TrialBudget(self.ledger, 'mock', 79, 100), self.quote),
                              (TrialBudget(self.ledger, 'other', 80, 100), self.quote),
                              (self.router.budget, None),
                              (self.router.budget, Quote('mock', 10, 20, 0, 3))]:
            self.router.budget = budget
            self.remote.quote.return_value = quote
            with self.assertRaises(BudgetError):
                self.router.exercise('add', mode='hybrid')
        self.remote.submit.assert_not_called()

    def test_daily_limit_survives_new_router_and_refunds_unused_units(self):
        self.router.budget = TrialBudget(self.ledger, 'mock', 80, 120)
        self.router.set_mode('hybrid')
        for _ in range(2):
            self.router.exercise('add', mode='hybrid')
        self.assertEqual(self.charges(), [(40, 5, 10)] * 2)
        other = CodeRouter(self.session, trial_provider=self.remote,
                           budget=TrialBudget(self.ledger, 'mock', 80, 120))
        other.set_mode('hybrid')
        with self.assertRaises(BudgetError):
            other.exercise('add', mode='hybrid')
        self.assertEqual(self.remote.submit.call_count, 2)

    def test_concurrent_reservations_only_one_fits(self):
        budget = TrialBudget(self.ledger, 'mock', 80, 80)
        def attempt(_):
            try:
                budget.reserve(self.quote)
                return True
            except BudgetError:
                return False
        with ThreadPoolExecutor(4) as pool:
            self.assertEqual(sum(pool.map(attempt, range(4))), 1)
        self.assertEqual(self.charges(), [(80, None, None)])

    def test_outage_and_throttle_keep_maximum_and_fall_back_only_locally(self):
        self.router.set_mode('hybrid')
        fallback = Mock(return_value=self.answer)
        for reason in ('outage', 'throttled'):
            failed = Future()
            failed.set_exception(TrialUnavailable(reason))
            self.remote.submit.side_effect = [failed]
            self.assertIn(b'return a + b', self.router.exercise(
                'add', mode='hybrid', local_fallback=fallback))
        self.assertEqual(fallback.call_count, 2)
        self.assertEqual(self.remote.submit.call_count, 2)
        self.assertEqual(self.charges(), [(80, None, None)] * 2)

    def test_missing_credentials_preflight(self):
        self.router.set_mode('hybrid')
        self.remote.quote.side_effect = TrialUnavailable('missing credentials')
        with self.assertRaises(TrialUnavailable):
            self.router.exercise('add', mode='hybrid')
        self.remote.submit.assert_not_called()
        self.assertFalse(self.ledger.exists())

    def test_invalid_usage_keeps_reservation(self):
        self.router.set_mode('hybrid')
        for reply in (None, TrialReply(self.answer, -1, 2), TrialReply(self.answer, 3, 21)):
            job = Future()
            job.set_result(reply)
            self.remote.submit.side_effect = [job]
            with self.assertRaises(BudgetError):
                self.router.exercise('add', mode='hybrid')
        self.assertEqual(self.charges(), [(80, None, None)] * 3)

    def test_timeout_cancels_without_retry(self):
        self.router.set_mode('hybrid')
        job = Future()
        self.remote.submit.side_effect = None
        self.remote.submit.return_value = job
        with self.assertRaises(TimeoutError):
            self.router.exercise('add', mode='hybrid', timeout=0.25)
        self.assertTrue(job.cancelled())
        self.remote.submit.assert_called_once()
        self.assertEqual(self.charges(), [(80, None, None)])

    def test_submission_failure_does_not_retry(self):
        self.router.set_mode('hybrid')
        self.remote.submit.side_effect = TrialUnavailable('connection lost')
        with self.assertRaises(TrialUnavailable):
            self.router.exercise('add', mode='hybrid')
        self.remote.submit.assert_called_once()
        self.assertEqual(self.charges(), [(80, None, None)])

    def test_fallback_cannot_return_after_switch_to_offline(self):
        self.router.set_mode('hybrid')
        self.remote.quote.side_effect = TrialUnavailable()
        def fallback(*args):
            self.router.set_mode('offline')
            return self.answer
        with self.assertRaises(CancelledError):
            self.router.exercise('add', mode='hybrid', local_fallback=fallback)
        self.remote.submit.assert_not_called()

    def test_router_restart_without_credentials_or_socket_access(self):
        self.router.set_mode('hybrid')
        self.router.set_mode('offline')
        child = """
import sys
from pathlib import Path
from unittest.mock import Mock
attempts = []
def audit(event, args):
    if event.startswith('socket.'):
        attempts.append(event)
        raise RuntimeError(event)
sys.addaudithook(audit)
from jarvis.code_provider import CodeRouter
provider = Mock()
router = CodeRouter(None, trial_provider=provider, settings=Path(sys.argv[1]))
try:
    router.exercise('add', mode='hybrid')
except ValueError:
    pass
else:
    raise RuntimeError('Unexpected trial')
provider.submit.assert_not_called()
print(router.mode(), len(attempts))
"""
        env = {k: v for k, v in os.environ.items() if k.upper() in
               {'SYSTEMROOT', 'WINDIR', 'TEMP', 'TMP', 'PATH'}}
        result = subprocess.run([sys.executable, '-E', '-s', '-c', child, str(self.path)],
                                cwd=Path(__file__).resolve().parents[1], env=env,
                                check=True, stdout=subprocess.PIPE, text=True, timeout=10)
        self.assertEqual(result.stdout.strip(), 'offline 0')

    def test_other_session_can_revoke_but_cannot_inherit_permission(self):
        self.router.set_mode('hybrid')
        other = CodeRouter(self.session, trial_provider=self.remote, settings=self.path)
        self.assertEqual(other.mode(), 'offline')
        other.set_mode('offline')
        self.assertEqual(self.router.mode(), 'offline')
        self.path.write_bytes(b'hybrid')
        with self.assertRaises(ValueError):
            self.router.exercise('add', mode='hybrid')
        self.remote.submit.assert_not_called()
