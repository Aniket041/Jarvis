import json
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from jarvis.chat import ChatSession
from jarvis.desktop import respond
from benchmarks.m10b import server
from benchmarks.m10b.evaluate import HERE
from benchmarks.m10b.timing import checked, timing
from benchmarks.m10b.verify_relationships import check


class TimingChecks(TestCase):
    def test_suggest_is_a_preview_and_checks_the_deadline(self):
        client = Mock()
        session = ChatSession(client=client)
        request = '/db suggest units.room rooms.id site '
        for text in ('No timing specified.', 'On insertion or by commit.', 'Cascade on insert.'):
            self.assertIn('No suggestion', respond(session, request + text, None))
        client.chat.assert_not_called()
        client.chat.return_value.message.content = json.dumps(
            dict(presence='optional', sharing='many', timing='deferred'))
        reply = respond(session, request + 'Optional, many, check at insertion.', None)
        self.assertIn('/db design units.room rooms.id site optional many immediate', reply)
        self.assertNotIn('CREATE TABLE', reply)
        self.assertNotIn('units.room', str(client.chat.call_args))
        self.assertEqual(session.history, [])
        client.chat.return_value.message.content = 'DROP TABLE units'
        self.assertIn('No verified suggestion', respond(session, request + 'By commit.', None))
        client.chat.side_effect = ConnectionError()
        self.assertIn('No verified suggestion', respond(session, request + 'By commit.', None))

    def test_census_miss_repaired_on_original_evidence(self):
        case = json.loads((HERE / 'screen_cases.json').read_text())['census']
        rows = [json.loads(line) for line in (HERE / 'screen_results.jsonl').read_text().splitlines()]
        original = next(r for r in rows if r['seed'] == 202 and r['case'] == 'census')
        self.assertEqual(original['choice']['timing'], 'deferred')
        design = checked(case, original['choice'])
        self.assertEqual(design.timing, 'immediate')
        self.assertTrue(check(design, (True, True, False), 202))

    def test_ambiguous_cases_cannot_be_rescued_by_model(self):
        for brief in ('Check later.', 'Check immediately or by commit.',
                      'Do not validate immediately.', 'Cascade at commit.',
                      'Assign across tenants immediately.', 'Use a trigger at insertion.',
                      'Check at commit and propagate key updates.'):
            with self.subTest(brief=brief):
                item = {'link': ['a.k', 'b.id', 'org'], 'brief': brief}
                self.assertIsNone(checked(item, dict(presence='required', sharing='many',
                                                     timing='immediate')))

    def test_only_explicit_timing_can_override_known_values(self):
        item = {'link': ['a.k', 'b.id', 'org'], 'brief': 'Resolve links by commit.'}
        self.assertEqual(timing(item), 'deferred')
        self.assertIsNone(checked(item, dict(presence='optional', sharing='unknown',
                                             timing='immediate')))
        design = checked(item, dict(presence='required', sharing='unique', timing='immediate'))
        self.assertTrue(check(design, (False, False, True), 101))


class ServerChecks(TestCase):
    @patch.object(server.subprocess, 'run')
    def test_disposable_command_and_exact_manifest(self, run):
        lines = ['START_RESTORE', *server.manifest(), 'END_RESTORE', '0.4', 'PostgreSQL 17']
        run.return_value = SimpleNamespace(returncode=0, stdout='\n'.join(lines).encode())
        self.assertTrue(server.run()['passed'])
        args = run.call_args.args[0]
        for flag, value in [('--network', 'none'), ('--pull', 'never'),
                            ('--cap-drop', 'ALL'), ('--user', '70:70')]:
            self.assertEqual(args[args.index(flag)+1], value)
        self.assertIn('--rm', args)
        self.assertNotIn('--mount', args)
        self.assertNotIn('-v', args)
        lines[1] = lines[2]
        run.return_value.stdout = '\n'.join(lines).encode()
        with self.assertRaisesRegex(ValueError, 'manifest'):
            server.run()

    @patch.object(server.subprocess, 'run')
    def test_server_errors_are_redacted(self, run):
        run.return_value = SimpleNamespace(returncode=1, stderr=b'synthetic-canary')
        with self.assertRaises(RuntimeError) as caught:
            server.run()
        self.assertNotIn('synthetic-canary', str(caught.exception))
