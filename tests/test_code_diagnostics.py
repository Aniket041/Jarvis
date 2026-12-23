import unittest

from jarvis.code_diagnostics import (method_shadowing, trial_private_fields,
                                     mutable_cache_arguments, read_before_assignment)


class LocalReadTests(unittest.TestCase):
    def test_dominoes_self_reference(self):
        source = """def can_chain(graph):
    start = next(iter(graph)) if start is None else start
    return start
"""
        self.assertEqual(read_before_assignment(source),
                         ["Line 2: can_chain reads local 'start' before its first assignment."])

    def test_parameters_valid_reassignments_and_unpacking(self):
        self.assertEqual(read_before_assignment("""
def f(a, /, *args, key=None, **kwargs):
    a = a + 1
    key = key or kwargs
    x, y = args
    x += y
    return x
"""), [])

    def test_local_shadow_and_explicit_outer_bindings(self):
        findings = read_before_assignment("""
x = 1
def outer():
    global x
    x += 1
    y = 0
    def valid():
        nonlocal y
        y += x
    def broken():
        x += 1
""")
        self.assertEqual(len(findings), 1)
        self.assertIn("broken reads local 'x'", findings[0])

    def test_skip_ambiguous_conditional_and_invalid_source(self):
        self.assertEqual(read_before_assignment('def bad('), [])
        self.assertEqual(read_before_assignment(
            'def f(flag):\n    if flag: x = 1\n    if flag: return x'), [])

    def test_does_not_run_candidate(self):
        self.assertEqual(read_before_assignment('raise RuntimeError("never run")'), [])


class CacheTests(unittest.TestCase):
    def test_bookstore_pattern(self):
        messages = mutable_cache_arguments("""
from functools import lru_cache
def total(basket):
    prices = [0, 800]
    counts = sorted(basket)
    return cost(counts, prices)
@lru_cache(None)
def cost(counts, prices):
    return 0
""")
        self.assertEqual(len(messages), 2)
        self.assertIn('argument 1 is an unhashable list', messages[0])
        self.assertIn('argument 2 is an unhashable list', messages[1])

    def test_nested_and_aliased(self):
        messages = mutable_cache_arguments("""
import functools as ft
def outer(data):
    @ft.cache
    def inner(items): return len(items)
    inner(items={})
    inner(set(data))
    return inner([x for x in data])
""")
        self.assertEqual(len(messages), 3)
        self.assertIn('argument items is an unhashable dict', messages[0])

    def test_unknown_tuple_shadowing_and_reassignment(self):
        self.assertEqual(mutable_cache_arguments("""
from functools import cache as memo
@memo
def cost(key): return 0
def good(data):
    key = sorted(data)
    key = tuple(key)
    cost(key)
    cost(data)
    cost((1, 2))
    cost(unknown())
def shadow(cost):
    cost([])
"""), [])
        self.assertEqual(mutable_cache_arguments('def broken('), [])
        self.assertEqual(mutable_cache_arguments('def ordinary(x): pass\nordinary([])'), [])


class MethodShadowingTests(unittest.TestCase):
    def test_trial_distinguishes_direct_calls_from_data(self):
        result = trial_private_fields("""
class C:
    def update(self):
        self.run = 1
        self.run()
        return self.run
    def run(self): pass
""")
        self.assertIn('self._run = 1', result)
        self.assertIn('self.run()', result)
        self.assertIn('return self._run', result)
        self.assertEqual(method_shadowing(result), [])

    def test_trial_refuses_existing_names_and_inheritance(self):
        for code in ('class C:\n def run(self): self.run = self._run',
                     'class C(B):\n def run(self): self.run = 1'):
            with self.assertRaises(ValueError):
                trial_private_fields(code)

    def test_nested_writes_and_alternate_receiver(self):
        findings = method_shadowing("""
class Example:
    def setup(obj, /):
        if True:
            obj.start, obj.end = None, None
    async def start(self): pass
    def end(self): pass
""")
        self.assertEqual(len(findings), 2)
        self.assertIn('obj.end hides method Example.end()', findings[0])
        self.assertIn('obj.start hides method Example.start()', findings[1])

    def test_unrelated_scopes_and_descriptors(self):
        self.assertEqual(method_shadowing("""
class A:
    def f(self): pass
    @property
    def value(self): pass
    def g(self, other):
        self.value = 2
        self.f: object
        other.f = self.f
        def inner(self):
            self.f = 3
    @staticmethod
    def h(self): self.f = 4
class B:
    def g(self): self.f = None
"""), [])

    def test_invalid_source_and_no_execution(self):
        self.assertEqual(method_shadowing('class Bad('), [])
        self.assertEqual(method_shadowing('raise RuntimeError()'), [])
