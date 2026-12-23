import unittest
from unittest.mock import Mock, patch

from jarvis.actions import open_app, handle_spoken_action
from jarvis.__main__ import run_chat
from jarvis.voice import run_voice


class ActionTests(unittest.TestCase):
    def test_browser_aliases_use_installed_edge_without_arguments(self):
        with patch('jarvis.actions.Path.is_file', return_value=True), patch('jarvis.actions.subprocess.Popen') as launch:
            for phrase in ['Open browser.', 'Open Microsoft Edge.', 'Could you open Edge for me?', 'Open the browser']:
                launch.reset_mock()
                self.assertEqual(handle_spoken_action(phrase), 'Launch requested for microsoft edge.')
                launch.assert_called_once()
                self.assertTrue(launch.call_args.args[0][0].endswith('Microsoft\\Edge\\Application\\msedge.exe'))
                self.assertEqual(len(launch.call_args.args[0]), 1)
                self.assertFalse(launch.call_args.kwargs['shell'])

    def test_edge_missing_failure_and_extra_arguments(self):
        with patch('jarvis.actions.Path.is_file', return_value=False), patch('jarvis.actions.subprocess.Popen') as launch:
            self.assertIn('installation not found', open_app('browser'))
            launch.assert_not_called()
        with patch('jarvis.actions.Path.is_file', return_value=True), patch('jarvis.actions.subprocess.Popen', side_effect=OSError('unavailable')):
            self.assertIn('Could not open microsoft edge', open_app('Edge'))
        with patch('jarvis.actions.subprocess.Popen') as launch:
            for name in ['edge --profile-directory=x', 'browser https://example.com', 'msedge.exe', 'edge & calc']:
                self.assertIn('Supported apps', open_app(name))
            self.assertIsNone(handle_spoken_action('Do not open browser'))
            launch.assert_not_called()

    def test_conversational_app_requests_accept_only_bounded_fillers(self):
        with patch('jarvis.actions.subprocess.Popen') as launch:
            for phrase in ['Open calculator for me.', 'You open Calculator.', 'Can you open calculator for me please?', 'Could you please open calculator for me?', 'Open calculator please for me.']:
                launch.reset_mock()
                self.assertIn('Launch requested', handle_spoken_action(phrase))
                launch.assert_called_once()
                self.assertTrue(launch.call_args.args[0][0].endswith('calc.exe'))

    def test_conversational_fillers_do_not_relax_allowlist(self):
        with patch('jarvis.actions.subprocess.Popen') as launch:
            for phrase in ['You do not open calculator.', 'Can you not open calculator for me?', 'I heard you open calculator.', 'Will it afford me?']:
                self.assertIsNone(handle_spoken_action(phrase))
            for phrase in ['Open calculator for me and notepad', 'You open unregistered test app for me', 'Open calculator for me & calc', 'Open notepad file.txt for me']:
                self.assertIn('Supported apps', handle_spoken_action(phrase))
            launch.assert_not_called()

    def test_polite_requests_route_locally(self):
        with patch('jarvis.actions.open_app', return_value='launched') as launch:
            for phrase in ['Can you open Calculator?', 'Could you please open Calculator?', 'Hey Jarvis, would you open Calculator, please?', 'Please can you open Calculator?']:
                self.assertEqual(handle_spoken_action(phrase), 'launched')
                launch.assert_called_with('calculator')
        with patch('jarvis.actions.search_files', return_value='README.md') as search:
            self.assertEqual(handle_spoken_action('Could you please find file read me?'), 'README.md')
            search.assert_called_once_with('readme')

    def test_polite_negation_quotes_and_extra_arguments_never_launch(self):
        with patch('jarvis.actions.subprocess.Popen') as launch:
            for phrase in ["Can you not open Calculator?", "Could you please not open Notepad?", "Don't open Calculator", 'He said can you open Calculator', 'Explain whether you can open Calculator']:
                self.assertIsNone(handle_spoken_action(phrase))
            for phrase in ['Can you open unregistered test app?', 'Could you open notepad and calculator?', 'Would you open notepad & calc?']:
                self.assertIn('Supported apps', handle_spoken_action(phrase))
            launch.assert_not_called()
    def test_spoken_phrases_accept_case_punctuation_and_politeness(self):
        with patch("jarvis.actions.open_app", return_value="launched") as launch:
            for phrase, app in [("Open Notepad", "notepad"), ("open Calculator.", "calculator"), ("Jarvis, please open Notepad!", "notepad"), ("Hey Jarvis, open calculator, please.", "calculator")]:
                self.assertEqual(handle_spoken_action(phrase), "launched")
                launch.assert_called_with(app)

    def test_spoken_noncommands_and_unsafe_arguments_do_not_launch(self):
        with patch("jarvis.actions.subprocess.Popen") as launch:
            for phrase in ["Do not open Notepad", "How do I open Notepad?", "Tell me about Notepad", "I said open Notepad"]:
                self.assertIsNone(handle_spoken_action(phrase))
            for phrase in ["open unregistered test app", "open notepad and calculator", "open notepad & calc", "open notepad file.txt"]:
                self.assertIn("Supported apps", handle_spoken_action(phrase))
            launch.assert_not_called()

    def test_spoken_action_bypasses_model_and_speaks_result(self):
        for failure in [False, True]:
            session, engine = Mock(), Mock()
            engine.transcribe.return_value = "Can you open Notepad?"
            with patch("jarvis.actions.subprocess.Popen", side_effect=OSError("unavailable") if failure else None) as launch:
                run_voice(session, engine=engine, recorder=Mock(), read=Mock(side_effect=["", "exit"]), write=Mock())
                launch.assert_called_once()
                session.ask.assert_not_called()
                self.assertIn("Could not open" if failure else "Launch requested", engine.speak.call_args.args[0])

    def test_allowlisted_apps_use_absolute_executable_without_shell(self):
        with patch("jarvis.actions.subprocess.Popen") as launch:
            for name, executable in [("Notepad", "notepad.exe"), ("calculator", "calc.exe")]:
                self.assertIn("Launch requested", open_app(name))
                args, kwargs = launch.call_args
                self.assertTrue(args[0][0].endswith("System32\\" + executable))
                self.assertEqual(len(args[0]), 1)
                self.assertFalse(kwargs["shell"])

    def test_unknown_apps_and_shell_arguments_never_launch(self):
        with patch("jarvis.actions.subprocess.Popen") as launch:
            for name in ["", "unregistered test app", "notepad & calc", "notepad.exe", "../calc", "calculator file.txt"]:
                self.assertIn("Supported apps", open_app(name))
            launch.assert_not_called()

    def test_launch_failure_is_reported(self):
        with patch("jarvis.actions.subprocess.Popen", side_effect=OSError("unavailable")):
            self.assertIn("Could not open notepad", open_app("notepad"))

    def test_typed_commands_bypass_model_in_both_modes(self):
        for runner, module in [(run_chat, "jarvis.__main__"), (run_voice, "jarvis.voice")]:
            session = Mock()
            kwargs = {"engine": Mock()} if runner is run_voice else {}
            with patch(module + ".open_app", return_value="Launch requested") as launch:
                runner(session, read=Mock(side_effect=["/open notepad", "exit"]), write=Mock(), **kwargs)
                launch.assert_called_once_with("notepad")
                session.ask.assert_not_called()
