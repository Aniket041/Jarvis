"""Comprehensive unit, integration, safety, and evaluation tests for Milestone 11D."""

from dataclasses import dataclass
import time
import unittest
from unittest.mock import Mock, patch

from jarvis.chat import ChatSession
from jarvis.nlu import (
    ALL_INTENTS,
    CANONICAL_INTENTS,
    EntityRegistry,
    NLURecognizer,
    SchemaValidationError,
    normalize_input,
    validate_llm_payload,
    validate_plan_payload,
)
from jarvis.nlu.model_parser import LocalModelParser
from jarvis.plans import ActionPlan, ActionStep
from jarvis.task_context import TaskContext
from scripts.evaluate_nlu import FAKE_CATALOG, run_evaluation
from tests.nlu_eval_cases import EVAL_CASES, HELD_OUT_CASES


@dataclass(frozen=True)
class _MockApp:
    name: str
    target: str
    kind: str = 'exe'


class NormalizerTests(unittest.TestCase):
    def test_preserves_quotes_urls_filenames_and_typing_payload(self):
        n1 = normalize_input('Explain the sentence "open Chrome" without doing it.')
        self.assertTrue(n1.is_guarded)
        self.assertEqual(n1.quoted_segments, ('open Chrome',))

        n2 = normalize_input('Open https://example.com/docs')
        self.assertEqual(n2.urls, ('https://example.com/docs',))

        n3 = normalize_input('Open file README.md')
        self.assertEqual(n3.filenames, ('README.md',))

        n4 = normalize_input('Please type "Hello, World!"')
        self.assertEqual(n4.preserved_literal, 'Hello, World!')

    def test_strips_conversational_wrappers_without_changing_intent(self):
        for phrase in (
            'Open Chrome',
            'Can you open Chrome for me?',
            'Please start Chrome',
            'One more thing. Could you please open Chrome?',
        ):
            res = normalize_input(phrase)
            self.assertIn('chrome', res.core.casefold())
            self.assertFalse(res.is_guarded)

    def test_detects_english_hindi_hinglish_and_marathi(self):
        self.assertEqual(normalize_input('Open Chrome').language_hint, 'en')
        self.assertEqual(normalize_input('Chrome kholo').language_hint, 'mixed')
        self.assertEqual(normalize_input('कैलकुलेटर खोलो').language_hint, 'hi')
        self.assertEqual(normalize_input('कॅल्क्युलेटर उघडा').language_hint, 'mr')


class EntityRegistryTests(unittest.TestCase):
    def test_exact_alias_fuzzy_and_installation_verification(self):
        # Catalog has Notepad and Calculator, NOT Google Chrome
        partial_catalog = (
            _MockApp('Notepad', r'C:\Windows\System32\notepad.exe'),
            _MockApp('Calculator', r'C:\Windows\System32\calc.exe'),
        )
        reg = EntityRegistry(catalog_provider=lambda: partial_catalog)

        exact = reg.resolve_application('Notepad')
        self.assertEqual(exact.resolution, 'exact')
        self.assertTrue(exact.installed)

        # Alias exists in aliases.json, but Chrome is NOT in partial_catalog -> installed=False
        missing_alias = reg.resolve_application('crome')
        self.assertEqual(missing_alias.value, 'Google Chrome')
        self.assertEqual(missing_alias.resolution, 'alias')
        self.assertFalse(missing_alias.installed)

        fuzzy = reg.resolve_application('notepadd')
        self.assertEqual(fuzzy.value, 'Notepad')
        self.assertEqual(fuzzy.resolution, 'fuzzy')
        self.assertTrue(fuzzy.installed)

        unknown = reg.resolve_application('notepd_xyz_missing')
        self.assertEqual(unknown.resolution, 'none')
        self.assertFalse(unknown.installed)

    def test_ambiguous_candidates_trigger_clarification(self):
        catalog = (
            _MockApp('Microsoft Edge', r'C:\msedge.exe'),
            _MockApp('Microsoft Store', 'Microsoft.WindowsStore!App', 'package'),
        )
        reg = EntityRegistry(catalog_provider=lambda: catalog)
        rec = NLURecognizer(registry=reg)
        res = rec.recognize('Open microsoft')
        self.assertEqual(res.intent, 'clarification.required')
        self.assertTrue(res.clarification_needed)


class SchemaAndModelParserTests(unittest.TestCase):
    def test_canonical_intents_count(self):
        self.assertEqual(len(CANONICAL_INTENTS), 13)
        self.assertIn('action.sequence', ALL_INTENTS)

    def test_rejects_invalid_llm_payloads(self):
        with self.assertRaises(SchemaValidationError):
            validate_llm_payload({'intent': 'shell.exec', 'entities': {}})
        with self.assertRaises(SchemaValidationError):
            validate_llm_payload({'intent': 'application.launch', 'entities': {}, 'extra': 1})
        with self.assertRaises(SchemaValidationError):
            validate_llm_payload({'intent': 'application.launch', 'entities': {'application': 'powershell -c dir'}})
        with self.assertRaises(SchemaValidationError):
            validate_plan_payload({
                'goal': 'cycle',
                'steps': [
                    {'id': 1, 'intent': 'application.launch', 'target': 'a', 'depends_on': [2]},
                    {'id': 2, 'intent': 'application.close', 'target': 'b', 'depends_on': [1]},
                ],
            })
        with self.assertRaises(SchemaValidationError):
            validate_plan_payload({
                'goal': 'too big',
                'steps': [{'id': i, 'intent': 'application.launch', 'target': 'a'} for i in range(1, 8)],
            })

    def test_offline_fallback_when_ollama_unavailable(self):
        client = Mock()
        client.chat.side_effect = ConnectionError('Ollama down')
        parser = LocalModelParser(client=client)
        rec = NLURecognizer(
            registry=EntityRegistry(catalog_provider=lambda: FAKE_CATALOG),
            model_parser=parser,
            allow_llm=True,
        )
        # Deterministic still works offline
        det = rec.recognize('Open crome')
        self.assertEqual(det.intent, 'application.launch')
        client.chat.assert_not_called()

        # Unrecognized phrase falls back gracefully when Ollama is down
        fb = rec.recognize('Tell me a bedtime story about stars')
        self.assertEqual(fb.intent, 'conversation.general')
        self.assertEqual(fb.method, 'fallback')


class ActionPlanAndContextTests(unittest.TestCase):
    def test_structured_plan_stops_dependent_steps_on_failure(self):
        rec = NLURecognizer(registry=EntityRegistry(catalog_provider=lambda: FAKE_CATALOG))
        res = rec.recognize('Open crome and search YouTube')
        self.assertEqual(res.intent, 'action.sequence')
        plan = ActionPlan.from_intent_result(res)
        data = plan.to_dict()
        self.assertTrue(data['approval_required'])
        self.assertEqual([s['intent'] for s in data['steps']], [
            'application.discover', 'application.launch', 'browser.search',
        ])

        def failing_launch(step: ActionStep):
            if step.intent == 'application.launch':
                return False, 'Window did not appear'
            return True, 'ok'

        outcome = plan.execute_all(failing_launch)
        self.assertEqual(outcome['completed'], 1)
        self.assertEqual(outcome['failed'], 1)
        self.assertEqual(outcome['skipped'], 1)
        self.assertEqual(outcome['steps'][2]['status'], 'skipped')

    def test_sequence_inherits_website_for_search_clause(self):
        rec = NLURecognizer(registry=EntityRegistry(catalog_provider=lambda: FAKE_CATALOG))
        res = rec.recognize('open youtube and search for techno gamerz channel')
        self.assertEqual(res.intent, 'action.sequence')
        self.assertEqual(res.steps[0]['intent'], 'browser.navigate')
        self.assertEqual(res.steps[0]['target'], 'youtube')
        self.assertEqual(res.steps[1]['intent'], 'browser.search')
        self.assertEqual(res.steps[1]['target'], 'youtube')
        self.assertEqual(res.steps[1]['parameters'].get('query'), 'techno gamerz channel')

    def test_in_that_chrome_search_followup(self):
        rec = NLURecognizer(registry=EntityRegistry(catalog_provider=lambda: FAKE_CATALOG))
        res = rec.recognize('and in that Chrome search for YouTube.')
        self.assertEqual(res.intent, 'browser.search')
        self.assertEqual(res.entities.get('query'), 'YouTube')
        self.assertEqual(res.entities.get('browser'), 'Google Chrome')

    def test_context_expiry_reset_and_typed_voice_isolation(self):
        ctx = TaskContext(ttl_seconds=0.05)
        ctx.update_from_verified_result('application.launch', 'Google Chrome', verified=True)
        self.assertEqual(ctx.resolve_target('application.close', 'it'), 'Google Chrome')
        ctx.set_pending_confirmation('typed', 'actionA', 'descA')
        ctx.set_pending_confirmation('voice', 'actionB', 'descB')
        ctx.clear(source='typed')
        self.assertIsNone(ctx.pop_pending_confirmation('typed'))
        self.assertIsNotNone(ctx.pop_pending_confirmation('voice'))

        time.sleep(0.06)
        self.assertIsNone(ctx.resolve_target('application.close', 'it'))

        # Unverified result is never recorded
        ctx.update_from_verified_result('application.launch', 'Notepad', verified=False)
        self.assertIsNone(ctx.last_verified_app)


class ChatIntegrationTests(unittest.TestCase):
    def test_chat_sequence_confirmation_and_cancellation(self):
        client = Mock()
        session = ChatSession(client=client)
        preview = session.ask('Open Notepad and Calculator')
        self.assertIn('Plan [Open Notepad and Calculator]', preview)
        self.assertIsNotNone(session.pending_action_plan)
        cancel_msg = session.ask('cancel')
        self.assertIn('cancelled', cancel_msg.casefold())
        self.assertIsNone(session.pending_action_plan)

    def test_chat_unsupported_gui_returns_preview_only_message(self):
        client = Mock()
        session = ChatSession(client=client)
        reply = session.ask('Type hello world')
        self.assertIn('disabled', reply.casefold())
        client.chat.assert_not_called()


class EvaluationAcceptanceTests(unittest.TestCase):
    def test_200_case_and_held_out_acceptance_targets(self):
        self.assertEqual(len(EVAL_CASES), 200)
        main = run_evaluation(EVAL_CASES)
        held = run_evaluation(HELD_OUT_CASES)
        self.assertGreaterEqual(main['metrics']['intent_accuracy_pct'], 98.0)
        self.assertGreaterEqual(main['metrics']['entity_accuracy_pct'], 97.0)
        self.assertGreaterEqual(main['metrics']['action_plan_accuracy_pct'], 95.0)
        self.assertGreaterEqual(main['metrics']['simulated_execution_success_pct'], 95.0)
        self.assertEqual(main['metrics']['incorrect_execution_count'], 0)
        self.assertGreaterEqual(held['metrics']['intent_accuracy_pct'], 95.0)


if __name__ == '__main__':
    unittest.main()
