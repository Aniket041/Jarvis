from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import Mock, patch

from jarvis.app_catalog import App, resolve, close_app, desktop_app, foreground_identity
from jarvis.actions import handle_spoken_action
from jarvis.chat import ChatSession


class AppCatalogTests(TestCase):
    def test_foreground_uses_registered_identity_and_rechecks_focus(self):
        gui = Mock()
        gui.GetForegroundWindow.return_value = 123
        gui.IsWindowVisible.return_value = True
        gui.IsIconic.return_value = False
        proc = Mock()
        proc.GetWindowThreadProcessId.side_effect = lambda hwnd: (1, hwnd + 100)
        with patch.dict('sys.modules', win32gui=gui, win32process=proc), \
                patch('jarvis.app_catalog.process_identity') as identify:
            identify.return_value = (self.apps[0].target.upper(), '')
            self.assertEqual(foreground_identity(self.apps[0]), (123, 223))
            self.assertIsNone(foreground_identity(self.apps[1]))
            gui.GetForegroundWindow.side_effect = [123, 456]
            self.assertIsNone(foreground_identity(self.apps[0]))
            gui.GetForegroundWindow.side_effect = None
            gui.GetClassName.return_value = 'ApplicationFrameWindow'
            gui.EnumChildWindows.side_effect = lambda hwnd, visit, arg: visit(9, arg)
            identify.side_effect = lambda pid: ('', self.apps[2].target if pid == 109 else '')
            self.assertEqual(foreground_identity(self.apps[2]), (123, 109))
            gui.IsIconic.return_value = True
            self.assertIsNone(foreground_identity(self.apps[2]))
            gui.GetWindowText.assert_not_called()

    def setUp(self):
        self.apps = (App('Google Chrome', r'C:\Apps\Chrome\chrome.exe'),
                     App('Visual Studio Code', r'C:\Apps\Code.exe'),
                     App('Sample Notes', 'Example.Notes_abcd!App', 'package'),
                     App('Editor One', r'C:\Apps\one.exe'),
                     App('Editor Two', r'C:\Apps\two.exe'))
        self.discovery = patch('jarvis.app_catalog.catalog', return_value=self.apps)
        self.discovery.start()
        self.addCleanup(self.discovery.stop)

    def test_alias_exact_and_unique_word_match(self):
        self.assertEqual(resolve('chrome'), self.apps[0])
        self.assertEqual(resolve('VS Code'), self.apps[1])
        self.assertEqual(resolve('notes'), self.apps[2])

    def test_ambiguous_unknown_and_injected_arguments_never_resolve(self):
        for name in ['editor', 'missing app', '../chrome', 'chrome --flag', 'chrome & calc', 'chrome https://example.com', 'chrome.exe']:
            with self.assertRaises(ValueError):
                resolve(name)

    def test_desktop_script_and_uninstall_entries_are_excluded(self):
        with patch('pathlib.Path.is_file', return_value=True):
            for name, target in [('Automation', r'C:\Windows\wscript.exe'), ('Uninstall Example', r'C:\Apps\uninstall.exe'), ('Script', r'C:\Apps\run.vbs'), ('Unknown', 'relative.exe')]:
                self.assertIsNone(desktop_app(name, target))
            self.assertIsNotNone(desktop_app('Editor', r'C:\Apps\editor.exe'))

    def test_direct_launch_uses_only_discovered_executable(self):
        with patch('jarvis.actions.subprocess.Popen') as launch:
            self.assertIn('Launch requested for Google Chrome', handle_spoken_action('Can you open Chrome for me?'))
            launch.assert_called_once_with([self.apps[0].target], shell=False)

    def test_packaged_launch_uses_discovered_id(self):
        with patch('jarvis.actions.os.startfile') as launch, patch('jarvis.actions.subprocess.Popen') as process:
            self.assertIn('Launch requested', handle_spoken_action('Open Sample Notes'))
            launch.assert_called_once_with('shell:AppsFolder\\' + self.apps[2].target)
            process.assert_not_called()

    def test_close_sends_normal_message_only_to_matching_windows(self):
        import win32con
        with patch('jarvis.app_catalog.matching_windows', return_value=[123, 456]), patch('win32gui.PostMessage') as post:
            result = handle_spoken_action('Please close Chrome for me.')
            self.assertIn('Close requested for 2', result)
            self.assertEqual([c.args for c in post.call_args_list], [(123, win32con.WM_CLOSE, 0, 0), (456, win32con.WM_CLOSE, 0, 0)])

    def test_close_rechecks_target_and_reports_missing_windows(self):
        with patch('jarvis.app_catalog.matching_windows', side_effect=[[123], []]), patch('win32gui.PostMessage') as post:
            self.assertIn('Close requested for 0', close_app('chrome'))
            post.assert_not_called()
        with patch('jarvis.app_catalog.matching_windows', return_value=[]):
            self.assertIn('No accessible open windows', close_app('chrome'))

    def test_negation_and_ambiguous_close_do_not_close_any_window(self):
        with patch('win32gui.PostMessage') as post:
            self.assertIsNone(handle_spoken_action("Don't close Chrome"))
            self.assertIn('More than one app', close_app('editor'))
            post.assert_not_called()

    def test_model_close_proposal_waits_for_confirmation(self):
        client = Mock()
        client.chat.return_value = NS(message=NS(content='', tool_calls=[NS(function=NS(name='close_app', arguments={'name': 'chrome'}))]))
        session = ChatSession(client=client)
        with patch('jarvis.app_catalog.matching_windows', return_value=[123]), patch('win32gui.PostMessage') as post:
            self.assertIn('confirm action', session.ask('Please finish with my Chrome window'))
            post.assert_not_called()
            self.assertIn('Close requested for 1', session.ask('confirm action'))
            post.assert_called_once()

    def test_lookup_failure_becomes_recoverable_reply(self):
        with patch('jarvis.app_catalog.catalog', side_effect=OSError('denied')):
            with self.assertRaisesRegex(ValueError, 'Cannot discover'):
                resolve('chrome')

    def test_direct_voice_action_retires_old_proposal_and_records_result(self):
        session = ChatSession(client=Mock())
        session.pending_tool = ('old request', 0)
        session.record_local_action('Close Chrome', 'Close requested for 1 Chrome window.')
        self.assertIsNone(session.pending_tool)
        self.assertEqual(session.history[-1]['content'], 'Close requested for 1 Chrome window.')

    def test_window_matching_uses_process_identity_not_title(self):
        from jarvis.app_catalog import matching_windows
        def enum(callback, data):
            for h in [1, 2, 3]: callback(h, data)
        with patch('win32gui.EnumWindows', side_effect=enum), patch('win32gui.IsWindowVisible', return_value=True), patch('win32gui.GetWindowText', return_value='Google Chrome'), patch('win32gui.GetClassName', return_value='AppWindow'), patch('win32process.GetWindowThreadProcessId', side_effect=lambda h: (0, h+100)), patch('jarvis.app_catalog.process_identity', side_effect=[(self.apps[0].target, ''), (r'C:\Other\chrome.exe', ''), (r'C:\Apps\Code.exe', '')]):
            self.assertEqual(matching_windows(self.apps[0]), [1])
