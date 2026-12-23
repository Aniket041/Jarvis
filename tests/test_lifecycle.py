import unittest
from unittest.mock import Mock, patch
from jarvis.lifecycle import Lifecycle, shutdown_windows


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        self.clock = Mock(return_value=0)
        self.shutdown = Mock(return_value='requested')
        self.control = Lifecycle(clock=self.clock, shutdown=self.shutdown)

    def confirm(self):
        self.control.handle('Shut down my PC.')
        return self.control.handle('Confirm shutdown.')

    def test_proposal_does_not_execute_and_generic_confirm_invalidates(self):
        self.assertIn('Nothing has been scheduled', self.control.handle('Shut down my PC'))
        self.assertIsNone(self.control.remaining())
        self.control.handle('confirm action')
        self.assertIn('No current', self.control.handle('confirm shutdown'))
        self.shutdown.assert_not_called()

    def test_expiry_and_unrelated_requests(self):
        self.control.handle('Shut down my PC')
        self.clock.return_value = 31
        self.assertIn('No current', self.control.handle('confirm shutdown'))
        self.control.handle('Shut down my PC')
        self.control.handle('hello')
        self.assertIn('No current', self.control.handle('confirm shutdown'))

    def test_countdown_executes_once(self):
        self.assertIn('60 seconds', self.confirm())
        self.assertEqual(self.control.remaining(), 60)
        self.clock.return_value = 59
        self.assertIsNone(self.control.tick())
        self.clock.return_value = 60
        self.assertEqual(self.control.tick(), 'requested')
        self.assertIsNone(self.control.tick())
        self.shutdown.assert_called_once()

    def test_cancel_prevents_shutdown(self):
        for phrase in ('cancel', 'cancel shutdown', 'no'):
            self.confirm()
            self.assertIn('cancelled', self.control.handle(phrase))
            self.clock.return_value += 100
            self.control.tick()
        self.shutdown.assert_not_called()

    def test_exit_cancels_countdown(self):
        self.confirm()
        self.assertIn('computer will stay on', self.control.handle('Could you quit completely please?'))
        self.assertTrue(self.control.exit_requested)
        self.clock.return_value = 100
        self.control.tick()
        self.shutdown.assert_not_called()

    def test_close_goes_to_background_without_exiting(self):
        self.confirm()
        self.assertIn('background', self.control.handle('Could you close Jarvis please?'))
        self.assertTrue(self.control.background_requested)
        self.assertFalse(self.control.exit_requested)
        self.assertIsNone(self.control.remaining())

    def test_failure_is_reported_without_retry(self):
        self.confirm()
        self.shutdown.side_effect = OSError('denied')
        self.clock.return_value = 60
        self.assertIn('denied', self.control.tick())
        self.assertIsNone(self.control.tick())
        self.shutdown.assert_called_once()

    def test_quoted_negated_and_compound_inputs_do_not_arm(self):
        for phrase in ('do not shut down my PC', 'explain shutdown', 'open notepad then shut down my PC', '"shut down my pc"', 'close calculator'):
            self.assertIsNone(self.control.handle(phrase))
            self.assertIsNone(self.control.pending)
        self.shutdown.assert_not_called()

    def test_windows_command_is_fixed_nonforced_and_checks_result(self):
        with patch('jarvis.lifecycle.subprocess.run', return_value=Mock(returncode=0)) as run:
            self.assertIn('requested', shutdown_windows())
            self.assertEqual(run.call_args.args[0][1:], ['/s', '/t', '0'])
            self.assertFalse(run.call_args.kwargs['shell'])
        with patch('jarvis.lifecycle.subprocess.run', return_value=Mock(returncode=1, stderr='denied')):
            with self.assertRaises(RuntimeError):
                shutdown_windows()
