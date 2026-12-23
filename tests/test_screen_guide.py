import json
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock

from jarvis.screen_guide import (
    DRY_RUN_SYSTEM_PROMPT,
    GUIDE_SYSTEM_PROMPT,
    MAX_GUIDE_CONTEXT_CHARS,
    MAX_GUIDE_QUESTION_CHARS,
    ScreenGuide,
    ScreenGuideError,
)


class ScreenGuideTests(TestCase):
    def setUp(self):
        self.session = Mock()
        self.session.model = 'local-test-model'
        self.session.inference_options.return_value = {'num_predict': 64}
        self.session.client.chat.return_value = SimpleNamespace(
            message=SimpleNamespace(content='The page is showing a sign-in form.',
                                    tool_calls=None)
        )
        self.guide = ScreenGuide(self.session)

    def test_sends_question_and_ocr_as_data_without_action_tools(self):
        answer = self.guide.answer('What is this page?', 'Sign in\nEmail\nPassword')

        self.assertEqual(answer, 'The page is showing a sign-in form.')
        kwargs = self.session.client.chat.call_args.kwargs
        self.assertEqual(kwargs['tools'], [])
        self.assertEqual(kwargs['model'], 'local-test-model')
        self.assertEqual(kwargs['messages'][0]['content'], GUIDE_SYSTEM_PROMPT)
        payload = json.loads(kwargs['messages'][1]['content'])
        self.assertEqual(payload, {
            'question': 'What is this page?',
            'screen_text': 'Sign in\nEmail\nPassword',
        })

    def test_dry_run_returns_a_preview_without_action_tools(self):
        answer = self.guide.preview('Prepare to open the visible menu', 'Menu\nSettings')

        self.assertEqual(answer, 'The page is showing a sign-in form.')
        kwargs = self.session.client.chat.call_args.kwargs
        self.assertEqual(kwargs['tools'], [])
        self.assertEqual(kwargs['messages'][0]['content'], DRY_RUN_SYSTEM_PROMPT)
        payload = json.loads(kwargs['messages'][1]['content'])
        self.assertEqual(payload, {
            'question': 'Prepare to open the visible menu',
            'screen_text': 'Menu\nSettings',
        })

    def test_rejects_empty_or_overlong_question_without_calling_model(self):
        for question in ('  ', 'q' * (MAX_GUIDE_QUESTION_CHARS + 1)):
            with self.subTest(length=len(question)):
                with self.assertRaises(ScreenGuideError):
                    self.guide.answer(question, 'Visible screen text')

        self.session.client.chat.assert_not_called()

    def test_rejects_empty_ocr_context_without_calling_model(self):
        with self.assertRaisesRegex(ScreenGuideError, 'no readable text'):
            self.guide.answer('Explain this', ' \n ')

        self.session.client.chat.assert_not_called()

    def test_truncates_ocr_context_before_local_inference(self):
        screen_text = 'x' * (MAX_GUIDE_CONTEXT_CHARS + 20)

        self.guide.answer('Summarize', screen_text)

        payload = json.loads(self.session.client.chat.call_args.kwargs['messages'][1]['content'])
        self.assertEqual(len(payload['screen_text']), MAX_GUIDE_CONTEXT_CHARS)

    def test_rejects_unexpected_model_tool_calls(self):
        self.session.client.chat.return_value.message.tool_calls = [
            SimpleNamespace(function=SimpleNamespace(name='click'))
        ]

        with self.assertRaisesRegex(ScreenGuideError, 'Nothing was executed'):
            self.guide.answer('Click the button', 'Continue')

    def test_reports_local_ollama_connection_failure(self):
        self.session.client.chat.side_effect = ConnectionError('offline')

        with self.assertRaisesRegex(ScreenGuideError, '127.0.0.1:11434'):
            self.guide.answer('Explain this page', 'Welcome')
