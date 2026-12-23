from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from jarvis.search import search_files
from jarvis.actions import handle_spoken_action
from jarvis.__main__ import run_chat
from jarvis.voice import run_voice


class SearchTests(TestCase):
    def test_spoken_readme_with_transcription_comma_finds_real_filename(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'README.md').touch()
            with patch('jarvis.search.SEARCH_ROOT', root):
                for phrase in ['Find file, read me.', 'Find file read me.', 'Find read me.', 'Jarvis, find file, README, please.']:
                    with self.subTest(phrase=phrase):
                        self.assertIn('README.md', handle_spoken_action(phrase))
                self.assertIn('No matching', search_files('read me'))

    def test_spoken_search_preserves_other_filename_spaces(self):
        with patch('jarvis.actions.search_files', return_value='result') as search:
            handle_spoken_action('Find file, meeting notes.')
            search.assert_called_once_with('meeting notes')
            handle_spoken_action('Find filename.')
            search.assert_called_with('filename')

    def test_recursive_case_insensitive_search_skips_hidden_and_cache(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ['README.md', 'src/readme.txt', '.venv/readme.txt', '__pycache__/readme.txt']:
                path = root / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.touch()
            with patch('jarvis.search.SEARCH_ROOT', root):
                result = search_files('ReadMe')
                self.assertIn('README.md', result)
                self.assertIn(str(Path('src/readme.txt')), result)
                self.assertNotIn('.venv', result)
                self.assertNotIn('__pycache__', result)
                self.assertIn('No matching', search_files('absent'))

    def test_paths_and_empty_queries_never_scan(self):
        with patch('jarvis.search.os.scandir') as scan:
            for query in ['', '../README', r'C:\Windows', '*.md', 'a\nb']:
                self.assertIn('Use /find', search_files(query))
            scan.assert_not_called()

    def test_limits_report_incomplete_results(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / 'one.txt').touch()
            (root / 'two.txt').touch()
            with patch('jarvis.search.SEARCH_ROOT', root):
                with patch('jarvis.search.MAX_RESULTS', 1):
                    self.assertIn('Search incomplete', search_files('txt'))
                with patch('jarvis.search.MAX_ENTRIES', 0):
                    self.assertIn('Search incomplete', search_files('txt'))
                with patch('jarvis.search.MAX_SECONDS', 0):
                    self.assertIn('Search incomplete', search_files('txt'))

    def test_reparse_entries_are_not_traversed(self):
        import stat
        entry = Mock()
        entry.name = 'linked-folder'
        entry.is_symlink.return_value = False
        entry.stat.return_value.st_file_attributes = stat.FILE_ATTRIBUTE_REPARSE_POINT
        with TemporaryDirectory() as folder, patch('jarvis.search.SEARCH_ROOT', Path(folder)):
            with patch('jarvis.search.os.scandir') as scan:
                scan.return_value.__enter__.return_value = iter([entry])
                self.assertIn('No matching', search_files('secret'))
                scan.assert_called_once()
                entry.is_dir.assert_not_called()

    def test_unavailable_or_inaccessible_folder_is_reported(self):
        with TemporaryDirectory() as folder:
            with patch('jarvis.search.SEARCH_ROOT', Path(folder) / 'missing'):
                self.assertIn('unavailable', search_files('txt'))
            with patch('jarvis.search.SEARCH_ROOT', Path(folder)), patch('jarvis.search.os.scandir', side_effect=PermissionError):
                self.assertIn('Search incomplete', search_files('txt'))

    def test_typed_search_bypasses_model_in_both_modes(self):
        for runner, module in [(run_chat, 'jarvis.__main__'), (run_voice, 'jarvis.voice')]:
            session = Mock()
            kwargs = {'engine': Mock()} if runner is run_voice else {}
            with patch(module + '.search_files', return_value='README.md') as search:
                runner(session, read=Mock(side_effect=['/find readme', 'exit']), write=Mock(), **kwargs)
                search.assert_called_once_with('readme')
                session.ask.assert_not_called()

    def test_spoken_search_and_normal_conversation(self):
        with patch('jarvis.actions.search_files', return_value='README.md') as search:
            self.assertEqual(handle_spoken_action('Jarvis, find file README, please.'), 'README.md')
            search.assert_called_once_with('readme')
            self.assertIsNone(handle_spoken_action('How do I find files?'))
            session, engine = Mock(), Mock()
            engine.transcribe.return_value = 'Find file README.'
            run_voice(session, engine=engine, recorder=Mock(), read=Mock(side_effect=['', 'exit']), write=Mock())
            session.ask.assert_not_called()
            engine.speak.assert_called_once_with('README.md')
