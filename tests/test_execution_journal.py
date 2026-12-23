import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch
from jarvis.execution_journal import ExecutionJournal


class JournalTests(TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.name = 'jarvis-run-'+'a'*32

    def test_live_lease_excludes_other_instances(self):
        with ExecutionJournal(self.root):
            with self.assertRaises(RuntimeError):
                with ExecutionJournal(self.root):
                    pass
        with ExecutionJournal(self.root):
            pass

    def test_owned_orphan_removed_and_journal_cleared(self):
        with ExecutionJournal(self.root) as journal:
            journal.save(self.name, 'created')
            info = [{'Name': '/'+self.name, 'Config': {'Labels': {'jarvis.owner': journal.owner}}}]
            with patch('jarvis.execution_journal.subprocess.run', side_effect=[Mock(returncode=0, stdout=json.dumps(info)), Mock(returncode=0)]) as run:
                self.assertIn('cleaned up', journal.recover('wslc'))
                self.assertEqual(run.call_args.args[0], ['wslc', 'remove', '--force', self.name])
            self.assertFalse((journal.directory / 'active.json').exists())

    def test_foreign_container_never_removed(self):
        with ExecutionJournal(self.root) as journal:
            journal.save(self.name, 'created')
            with patch('jarvis.execution_journal.subprocess.run', return_value=Mock(returncode=0, stdout=json.dumps([{'Name': '/'+self.name, 'Config': {'Labels': {}}}]))) as run:
                with self.assertRaises(RuntimeError): journal.recover('wslc')
                self.assertEqual(run.call_count, 1)

    def test_ambiguous_creation_fails_closed(self):
        with ExecutionJournal(self.root) as journal:
            journal.save(self.name, 'creating')
            with patch('jarvis.execution_journal.subprocess.run', side_effect=[Mock(returncode=1), Mock(returncode=0, stdout='')]):
                with self.assertRaises(RuntimeError): journal.recover('wslc')
            self.assertTrue((journal.directory / 'active.json').exists())

    def test_tampered_name_never_runs_commands(self):
        with ExecutionJournal(self.root) as journal:
            journal.save('other-container', 'created')
            with patch('jarvis.execution_journal.subprocess.run') as run:
                with self.assertRaises(ValueError): journal.recover('wslc')
                run.assert_not_called()
