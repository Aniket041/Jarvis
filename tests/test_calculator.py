from decimal import Decimal
from types import SimpleNamespace as NS
from unittest import TestCase
from unittest.mock import Mock

from jarvis.calculator import calculate, handle_calculation
from jarvis.chat import ChatSession
from jarvis.tools import ToolRequest


class CalculatorTests(TestCase):
    def test_precedence_parentheses_signed_and_exact_decimals(self):
        for expression, expected in [('2+3*4', '14'), ('(2+3)*4', '20'),
                                     ('-5 * (-2 + 1)', '5'), ('0.1+0.2', '0.3'),
                                     ('15 percent of 200', '30'), ('12.5% of 80', '10')]:
            result = calculate(expression)
            self.assertEqual(result.value, Decimal(expected))
            self.assertFalse(result.approximate)

    def test_repeating_division_is_marked_approximate(self):
        self.assertIn('approximately', calculate('1/3').reply())
        self.assertNotIn('approximately', calculate('1/4').reply())

    def test_zero_division_and_resource_bounds(self):
        for expression in ['1/0', '1/(2-2)', '9'*25, '9'*24+'*9', '1+'*100+'1', '('*100+'1'+')'*100]:
            with self.assertRaises(ValueError):
                calculate(expression)

    def test_code_and_unsupported_operators_are_rejected(self):
        for expression in ['__import__("os")', 'abs(-1)', '2**8', '9//2', '5%2', '[1]', 'True+1', '1e6', '1_000', 'x+2']:
            with self.assertRaises(ValueError):
                calculate(expression)

    def test_voice_variants_bypass_model(self):
        client = Mock()
        session = ChatSession(client=client)
        for phrase in ['What is four plus four?', 'So, perform 4 plus 4.', 'Can you calculate 4 + 4 please?', '4+4']:
            self.assertTrue(session.ask(phrase).endswith('= 8.'))
        client.chat.assert_not_called()
        self.assertTrue(session.history[-1]['content'].endswith('= 8.'))

    def test_normal_chat_and_negation_are_not_calculations(self):
        for phrase in ['What is photosynthesis?', 'Do not calculate 4+4', 'Tell me about 4 plus 4', 'Open Calculator', '2026']:
            self.assertIsNone(handle_calculation(phrase))

    def test_invalid_explicit_request_returns_help(self):
        self.assertIn('Cannot divide by zero', handle_calculation('Calculate 1 divided by zero'))
        self.assertIn('Cannot calculate', handle_calculation('Calculate sqrt(4)'))

    def test_model_calculation_returns_real_result_without_confirmation(self):
        client = Mock()
        client.chat.return_value = NS(message=NS(content='999', tool_calls=[NS(function=NS(name='calculate', arguments={'expression': '(12+8)/4'}))]))
        session = ChatSession(client=client)
        self.assertEqual(session.ask('Divide the sum of twelve and eight by four'), '(12+8)/4 = 5.')
        self.assertIsNone(session.pending_tool)
        self.assertEqual(session.history[-1]['content'], '(12+8)/4 = 5.')

    def test_malformed_model_calculation_cannot_run(self):
        for args in [{'expression': '2+2', 'code': 'x'}, {'expression': '2**999999'}, {'expression': '1/0'}]:
            with self.assertRaises(ValueError):
                ToolRequest.validate('calculate', args)
