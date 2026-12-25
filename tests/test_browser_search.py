import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from jarvis.actions import handle_spoken_action
from jarvis.app_catalog import App
from jarvis.chat import ChatSession
from jarvis.desktop import respond


class BrowserSearchTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'chrome.exe'
        self.path.touch()
        self.session = ChatSession(client=Mock())
        self.catalog = self.enterContext(patch('jarvis.app_catalog.catalog',
                                              return_value=[App('Google Chrome', str(self.path))]))
        self.launch = self.enterContext(patch('jarvis.browser_search.subprocess.Popen'))

    def test_screenshot_request(self):
        text = 'open crome and search Youtube'
        self.assertIsNone(handle_spoken_action(text))
        self.assertIn("Google for 'Youtube'", respond(self.session, text, None))
        self.launch.assert_not_called()
        self.assertIn('Search requested', self.session.ask('Confirm action.'))
        self.session.ask('confirm action')
        self.launch.assert_called_once_with(
            [str(self.path), 'https://www.google.com/search?q=Youtube'], shell=False)
        self.session.client.chat.assert_not_called()

    def test_video_query_is_only_data(self):
        self.session.ask('Open Chrome then search YouTube for C++ & Python')
        self.session.ask('confirm action')
        self.launch.assert_called_once_with(
            [str(self.path), 'https://www.youtube.com/results?search_query=C%2B%2B+%26+Python'],
            shell=False)

    def test_cancel_expire_and_missing_executable(self):
        request = 'Please open Google Chrome and search for tea.'
        self.session.ask(request)
        self.session.ask('cancel')
        self.session.ask('confirm action')
        self.session.ask(request)
        with patch('jarvis.chat.time.monotonic', return_value=float('inf')):
            self.assertIn('No current action', self.session.ask('confirm action'))
        self.session.ask(request)
        self.path.unlink()
        self.assertIn('Could not start', self.session.ask('confirm action'))
        self.assertIn('not queued', self.session.ask(request))
        self.launch.assert_not_called()

    def test_invalid_or_mixed_command(self):
        for topic in ('', 'for', 'cats then close Chrome', 'x' * 201):
            self.assertIn('not queued', self.session.ask('open chrome and search ' + topic))
            self.assertIsNone(self.session.pending_tool)
        self.launch.assert_not_called()
