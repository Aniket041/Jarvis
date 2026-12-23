import unittest
from unittest.mock import patch

from jarvis.actions import handle_spoken_action
from jarvis.multilingual import app_command, spoken_reply
from jarvis.voice import VoiceEngine, VoiceError


class MultilingualTests(unittest.TestCase):
    def test_polite_hindi_and_browser_spelling(self):
        for text, app in [('कैलकुलेटर खोलें', 'calculator'), ('ब्राउज़र खोलें', 'browser'),
                          ('ब्राउजर खोलो', 'browser')]:
            self.assertEqual(app_command(text), ('open', app, 'hi'))
            self.assertIsNone(app_command('मत ' + text))

    def test_wake_reads_the_current_preference_each_time(self):
        engine = VoiceEngine()
        with patch('jarvis.voice.PreferenceStore') as store, patch.object(engine, 'speak') as speak:
            for preference, language, reply in (
                ('Hindi', 'hi', 'जी, बोलिए।'), ('Marathi', 'mr', 'हो, बोला.'),
                ('Hinglish', 'hi', 'जी, बोलिए।'), ('English', 'en', 'Yes?'), ('', 'en', 'Yes?'),
            ):
                store.return_value.all.return_value = {'language': preference}
                engine.acknowledge()
                self.assertEqual(engine.language, language)
                speak.assert_called_with(reply)

    def test_unavailable_indic_wake_voice_falls_back_to_english(self):
        engine = VoiceEngine()
        with patch('jarvis.voice.preferred_language', return_value='mr'), patch.object(engine, 'speak') as speak:
            speak.side_effect = [VoiceError('Voice unavailable'), None]
            engine.acknowledge()
            self.assertEqual([call.args[0] for call in speak.call_args_list], ['हो, बोला.', 'Yes?'])

    def test_commands_share_the_existing_launcher(self):
        with patch('jarvis.actions.open_app', return_value='Launch requested for calculator.') as launch:
            for text in ('Calculator खोल दो।', 'calculator khol do', 'कॅल्क्युलेटर उघडा',
                         'Please, calculator ko kholo.', 'कृपया कैलकुलेटर को खोल दीजिए।',
                         'calculator suru kara'):
                self.assertEqual(handle_spoken_action(text), 'Launch requested for calculator.')
                launch.assert_called_with('calculator')

    def test_negation_and_unknown_targets(self):
        for text in ('Calculator मत खोलो', 'calculator उघडू नका', 'something khol do'):
            self.assertIsNone(app_command(text))

    def test_localized_receipt_preserves_failure(self):
        self.assertIn('विनंती', spoken_reply('Launch requested for calculator.', 'mr'))
        self.assertEqual(spoken_reply('Could not open calculator', 'hi'), 'Could not open calculator')
