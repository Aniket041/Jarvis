"""Bounded decimal arithmetic; no eval, names, calls or Python execution."""
import ast
from dataclasses import dataclass
from decimal import Decimal, DecimalException, Inexact, localcontext
import re

MAX_CHARS = 200
LIMIT = Decimal('1e24')
WORDS = dict(zip('zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty'.split(), map(str, range(21))))


@dataclass(frozen=True)
class Calculation:
    expression: str
    value: Decimal
    approximate: bool

    def reply(self):
        value = format(self.value, 'f')
        if '.' in value:
            value = value.rstrip('0').rstrip('.')
        if self.value == 0:
            value = '0'
        return f'{self.expression} = {"approximately " if self.approximate else ""}{value}.'


def normalize(expression):
    if not isinstance(expression, str) or not expression.strip() or len(expression) > MAX_CHARS:
        raise ValueError('Use an arithmetic expression of at most 200 characters.')
    expression = expression.casefold().replace('×', '*').replace('÷', '/').replace('−', '-')
    for phrase, symbol in [('multiplied by', '*'), ('divided by', '/'), ('plus', '+'),
                           ('minus', '-'), ('times', '*'), ('negative', '-'),
                           ('open parenthesis', '('), ('close parenthesis', ')')]:
        expression = re.sub(r'\b' + phrase + r'\b', symbol, expression)
    expression = re.sub(r'\b(' + '|'.join(WORDS) + r')\b', lambda m: WORDS[m[0]], expression)
    percent = re.fullmatch(r'\s*([+-]?\d+(?:\.\d+)?)\s*(?:%|percent)\s+of\s+([+-]?\d+(?:\.\d+)?)\s*', expression)
    if percent:
        expression = f'({percent[1]} / 100) * {percent[2]}'
    expression = expression.strip()
    if not re.fullmatch(r'[0-9.\s+*/()\-]+', expression):
        raise ValueError('Use numbers, +, -, *, / and parentheses, or a phrase such as 15 percent of 200.')
    return expression


def calculate(expression):
    expression = normalize(expression)
    try:
        tree = ast.parse(expression, mode='eval')
    except (SyntaxError, RecursionError) as exc:
        raise ValueError('That arithmetic expression is incomplete or unsupported.') from exc
    if sum(1 for _ in ast.walk(tree)) > 64:
        raise ValueError('Please use a shorter calculation (at most 64 syntax nodes).')

    def bounded(value):
        if not value.is_finite() or abs(value) > LIMIT:
            raise ValueError('Calculation exceeds the supported magnitude of 10^24.')
        return value

    def visit(node):
        if isinstance(node, ast.Constant) and type(node.value) in (int, float):
            source = ast.get_source_segment(expression, node)
            if len(re.sub(r'\D', '', source)) > 24:
                raise ValueError('Use at most 24 digits in each number.')
            return bounded(Decimal(source))
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            value = visit(node.operand)
            return bounded(-value if isinstance(node.op, ast.USub) else value)
        if isinstance(node, ast.BinOp) and isinstance(node.op, (ast.Add, ast.Sub, ast.Mult, ast.Div)):
            left, right = visit(node.left), visit(node.right)
            if isinstance(node.op, ast.Add):
                return bounded(left + right)
            if isinstance(node.op, ast.Sub):
                return bounded(left - right)
            if isinstance(node.op, ast.Mult):
                return bounded(left * right)
            if right == 0:
                raise ValueError('Cannot divide by zero.')
            return bounded(left / right)
        raise ValueError('Only addition, subtraction, multiplication, division and parentheses are supported.')

    try:
        with localcontext() as context:
            context.prec = 28
            context.clear_flags()
            value = visit(tree.body)
            return Calculation(expression, value, bool(context.flags[Inexact]))
    except DecimalException as exc:
        raise ValueError('Calculation is outside the supported decimal range.') from exc


def handle_calculation(text):
    text = ' '.join(text.strip().casefold().split()).rstrip('?!')
    # Preserve decimal points; remove only a sentence-ending period after a digit/word.
    if text.endswith('.'):
        text = text[:-1]
    text = re.sub(r'^(?:hey jarvis[, ]+|jarvis[, ]+|so,?\s+)', '', text)
    text = re.sub(r'^(?:please )?(?:(?:can|could|would) you (?:please )?)?', '', text)
    explicit = re.fullmatch(r'(?:calculate|compute|work out|perform)\s+(.+)', text)
    question = re.fullmatch(r"(?:what is|what's|how much is)\s+(.+)", text)
    expression = (explicit or question)[1] if explicit or question else text
    expression = re.sub(r',? please$', '', expression)
    if not explicit:
        try:
            normalized = normalize(expression)
        except ValueError:
            return None
        if not re.search(r'\d', normalized) or not re.search(r'[+*/\-]', normalized):
            return None
    try:
        return calculate(expression).reply()
    except ValueError as exc:
        return f'Cannot calculate: {exc}'
