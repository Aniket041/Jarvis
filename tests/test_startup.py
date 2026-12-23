from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from jarvis.startup import configure_startup, startup_command, VALUE_NAME


class StartupTests(TestCase):
    def setUp(self):
        root = Path(self.enterContext(TemporaryDirectory(prefix='jarvis startup ')))
        for name in ('.venv/Scripts/pythonw.exe', 'scripts/run_handsfree.py'):
            fixture = root / name
            fixture.parent.mkdir(parents=True, exist_ok=True)
            fixture.touch()
        self.enterContext(patch('jarvis.startup.__file__', str(root / 'jarvis/startup.py')))

    def test_command_uses_absolute_quoted_project_paths(self):
        command = startup_command()
        self.assertIn('pythonw.exe"', command)
        self.assertIn('run_handsfree.py"', command)
        self.assertNotIn('-m jarvis', command)

    def test_status_is_read_only_and_conflicting_entry_is_preserved(self):
        with patch('winreg.OpenKey'), patch('winreg.QueryValueEx', return_value=('other command', 1)), patch('winreg.CreateKeyEx') as create:
            self.assertIn('different', configure_startup('status'))
            self.assertIn('refusing', configure_startup('enable'))
            self.assertIn('refusing', configure_startup('disable'))
            create.assert_not_called()

    def test_enable_and_disable_only_touch_named_value(self):
        with patch('winreg.OpenKey'), patch('winreg.QueryValueEx', side_effect=FileNotFoundError), patch('winreg.CreateKeyEx'), patch('winreg.SetValueEx') as write:
            self.assertIn('Enabled', configure_startup('enable'))
            self.assertEqual(write.call_args.args[1], VALUE_NAME)
            self.assertEqual(write.call_args.args[4], startup_command())
        with patch('winreg.OpenKey'), patch('winreg.QueryValueEx', return_value=(startup_command(), 1)), patch('winreg.CreateKeyEx'), patch('winreg.DeleteValue') as delete:
            self.assertIn('disabled', configure_startup('disable'))
            self.assertEqual(delete.call_args.args[1], VALUE_NAME)
