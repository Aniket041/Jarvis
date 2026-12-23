"""Synthetic development check. Only Ollama generates a real answer."""
import ast
from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from time import perf_counter
from types import SimpleNamespace

from benchmarks.gemini_mock import GeminiMock, PRICE
from jarvis.code_provider import CodeRouter
from jarvis.isolated_runner import run_script
from jarvis.trial_budget import TrialBudget


MODEL = 'qwen2.5-coder:7b'
CASES = [(0, 0, 0), (4, 4, 8), (-7, 3, -4), (-9, -8, -17),
         (2**64, 1, 18446744073709551617)]


def check(candidate):
    """Only run a single plain arithmetic function in the isolated runner."""
    tree = ast.parse(candidate)
    allowed = (ast.Module, ast.FunctionDef, ast.arguments, ast.arg, ast.Return,
               ast.BinOp, ast.Add, ast.Sub, ast.Name, ast.Load, ast.Constant, ast.Expr)
    if (len(tree.body) != 1 or not isinstance(tree.body[0], ast.FunctionDef)
            or tree.body[0].name != 'add' or tree.body[0].decorator_list
            or any(not isinstance(node, allowed) for node in ast.walk(tree))):
        raise ValueError('Outside the arithmetic fixture.')
    script = candidate.decode('utf-8') + f"""
for a, b, expected in {CASES!r}:
    assert add(a, b) == expected
print('all cases passed')
"""
    result = run_script(script)
    if not result['cleanup_ok']:
        raise RuntimeError('Container cleanup failed. Stop before the next run.')
    return result['status'] == 'passed' and result['output'].strip() == 'all cases passed'


def compare(session, ledger):
    mock = GeminiMock({
        'candidates': [dict(finishReason='STOP', content={'parts': [
            {'text': '{"source":["def add(a, b):","    return a + b"]}'}]})],
        'usageMetadata': dict(promptTokenCount=80, candidatesTokenCount=25,
                              thoughtsTokenCount=5, totalTokenCount=110)})
    budget = TrialBudget(ledger, PRICE.provider, 1664000, 1664000)
    router = CodeRouter(session, trial_provider=mock, budget=budget)
    report = {}
    for mode, label in [('offline', MODEL), ('hybrid', 'static fixture')]:
        router.set_mode(mode)
        started = perf_counter()
        try:
            candidate = router.exercise('add', mode=mode)
            duration = perf_counter() - started
            passed = check(candidate)
            report[label] = dict(passed=passed, generation_or_replay_s=round(duration, 4))
        except (SyntaxError, ValueError) as error:
            report[label] = dict(passed=False, error=type(error).__name__)
        finally:
            router.set_mode('offline')
    with closing(sqlite3.connect(ledger)) as db:
        charges = db.execute('SELECT cost, inputs, outputs FROM trials').fetchall()
    report['accounting'] = dict(passed=len(mock.requests) == 1 and charges == [(65000, 80, 30)],
                                simulated_charges=charges)
    return report


if __name__ == '__main__':
    from ollama import Client
    client = Client(host='http://127.0.0.1:11434', timeout=180, trust_env=False)
    session = SimpleNamespace(client=client, model=MODEL,
                              inference_options=lambda: dict(temperature=0, seed=101))
    with TemporaryDirectory() as folder:
        report = compare(session, Path(folder) / 'trial.db')
    print(json.dumps(report, indent=2))
    raise SystemExit(int(not all(item['passed'] for item in report.values())))
