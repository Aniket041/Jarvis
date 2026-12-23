from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase

from benchmarks.gemini_mock import GeminiMock, PRICE
from jarvis.code_provider import CodeRequest, CodeRouter
from jarvis.trial_budget import BudgetError, TrialBudget, TrialUnavailable


class GeminiFixtureTests(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.db = Path(temp.name) / 'budget.db'
        self.candidate = {'finishReason': 'STOP', 'content': {'parts': [
            {'text': '{"source":["def add(a, b):","    return a + b"]}'}]}}
        self.usage = dict(promptTokenCount=80, candidatesTokenCount=25,
                          thoughtsTokenCount=5, totalTokenCount=110)
        self.mock = GeminiMock(dict(candidates=[self.candidate], usageMetadata=self.usage))
        self.router = CodeRouter(None, trial_provider=self.mock,
            budget=TrialBudget(self.db, PRICE.provider, 1664000, 1664000))
        self.router.set_mode('hybrid')

    def charge(self):
        db = sqlite3.connect(self.db)
        try:
            return db.execute('SELECT cost FROM trials').fetchall()
        finally:
            db.close()

    def test_fixture_counts_thinking_and_enforces_schema(self):
        self.assertEqual(self.router.exercise('add', mode='hybrid'),
                         b'def add(a, b):\n    return a + b\n')
        self.assertEqual(self.charge(), [(65000,)])
        body, = self.mock.requests
        self.assertEqual(set(body), {'contents', 'generationConfig'})
        self.assertEqual(body['generationConfig']['maxOutputTokens'], 1024)
        with self.assertRaises(BudgetError):
            self.router.exercise('add', mode='hybrid')
        self.assertEqual(len(self.mock.requests), 1)

    def test_reject_project(self):
        with self.assertRaises(ValueError):
            self.mock.submit(CodeRequest('private.py', 'edit', 'secret'), PRICE)
        self.assertEqual(self.mock.requests, [])

    def test_throttle_without_retry(self):
        self.mock.response = {'error': {'code': 429}}
        with self.assertRaises(TrialUnavailable):
            self.router.exercise('add', mode='hybrid')
        self.assertEqual(len(self.mock.requests), 1)
        self.assertEqual(self.charge(), [(1664000,)])

    def test_bad_usage(self):
        self.usage['totalTokenCount'] = 105
        with self.assertRaises(BudgetError):
            self.router.exercise('add', mode='hybrid')
        self.assertEqual(self.charge(), [(1664000,)])

    def test_incomplete_output(self):
        self.candidate['finishReason'] = 'MAX_TOKENS'
        with self.assertRaises(BudgetError):
            self.router.exercise('add', mode='hybrid')
        self.assertEqual(self.charge(), [(1664000,)])
