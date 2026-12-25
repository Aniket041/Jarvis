"""Offline desktop checks. No live microphone, speaker, application or model calls."""
import os
import subprocess
import sys
import time
import unittest
from unittest.mock import Mock, patch

from jarvis.__main__ import main
from jarvis.lifecycle import Lifecycle


class OverlayTests(unittest.TestCase):
    def test_entry_points(self):
        for flags, listen in [(['--desktop'], True),
                              (['--desktop', '--paused'], False),
                              (['--hands-free', '--listen', '--minimized'], True)]:
            overlay = Mock()
            with patch('sys.argv', ['jarvis', *flags]), patch.dict(sys.modules, {'jarvis.overlay': overlay}):
                main()
                self.assertIs(overlay.run_overlay.call_args.kwargs['listen'], listen)
        with patch('sys.argv', ['jarvis', '--desktop', '--classic']), patch('jarvis.desktop.run_desktop') as run:
            main()
            run.assert_called_once()

    def test_offscreen(self):
        result = subprocess.run([sys.executable, '-B', '-c',
                                 'from test_overlay import check_window; check_window()'],
                                env={**os.environ, 'QT_QPA_PLATFORM': 'offscreen',
                                     'PYTHONPATH': os.path.abspath('tests')},
                                capture_output=True, text=True, timeout=45)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)


def check_window():
    from jarvis.overlay import Assistant, ChatSession, QGuiApplication, load_ui
    app = QGuiApplication(['overlay-test'])
    controller = Assistant(ChatSession(), None)
    engine = load_ui(controller)
    window = engine.rootObjects()[0]
    check = unittest.TestCase()

    def wait_for(condition):
        deadline = time.monotonic() + 4
        while not condition() and time.monotonic() < deadline:
            app.processEvents()
            time.sleep(.01)
        check.assertTrue(condition())

    def send(text):
        check.assertTrue(controller.send(text))
        wait_for(lambda: not controller.busy)

    check.assertEqual(controller.voice_state, 'off')
    send('create a sample sales report')
    check.assertEqual(len(controller.steps), 3)
    controller.pause()
    wait_for(lambda: not controller.busy)
    check.assertTrue(controller.state['paused'])
    controller.pause()
    wait_for(lambda: not controller.busy)
    check.assertFalse(controller.state['paused'])
    controller.stop()
    wait_for(lambda: not controller.busy)
    check.assertFalse(controller.task)
    send('open notepad then open calculator')
    check.assertEqual(len(controller.steps), 2)
    send('cancel')
    check.assertFalse(controller.task)
    controller.receive('status', 'Waiting for Jarvis')
    wait_for(lambda: window.width() == 104)
    controller.receive('status', 'Awake - listening')
    controller.receive('level', (.03, True))
    wait_for(lambda: window.width() == 354)
    check.assertFalse(controller.send('ignored'))
    controller.receive('reply', 'Offline test')
    wait_for(lambda: window.width() == 420)
    check.assertFalse(window.grabWindow().isNull())
    controller.voice = type('Fake', (), {'lifecycle': Lifecycle(shutdown=lambda: check.fail())})()
    lifecycle = controller.voice.lifecycle
    lifecycle.handle('shut down my PC')
    controller.receive('status', 'Awake - listening')
    check.assertIsNotNone(lifecycle.pending)
    controller.showMode('orb')
    check.assertIsNone(lifecycle.pending)
    check.assertTrue(controller.cancel.is_set())
    controller.receive('released', None)
    check.assertEqual(controller.voice_state, 'off')
    controller.close()
