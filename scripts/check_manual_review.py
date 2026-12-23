"""Interactive text and desktop review acceptance using a disposable proposal."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from jarvis.__main__ import run_chat
from jarvis.code_review import CodeReview
from jarvis.desktop import run_desktop


def main():
    with TemporaryDirectory(dir=ROOT / '.cache', prefix='manual-review-') as folder:
        project = Path(folder)
        (project / 'jarvis').mkdir()
        (project / 'tests').mkdir()
        target = project / 'jarvis/sample.py'
        original = b'value = 1\r\n'
        target.write_bytes(original)
        (project / 'tests/test_sample.py').write_text(
            'import unittest\nfrom jarvis.sample import value\n'
            'class Check(unittest.TestCase):\n def test_value(self): self.assertEqual(value, 2)\n'
        )
        session = SimpleNamespace(model='disposable review fixture', client=Mock(), inference_options=dict)
        session.client.chat.return_value.message.content = json.dumps({'source': 'value = 2\n'})
        review = session._code_review = CodeReview(session, project)
        review.command('propose jarvis/sample.py | change value to two')
        ident = next(iter(review.proposals))
        review.command(f'test {ident} | tests/test_sample.py')
        review.execution.thread.join()
        state, _, _ = review.store.load(ident)
        report = state['test_report']
        if report['status'] != 'passed' or not report['cleanup_ok']:
            raise RuntimeError(review.command('result '+ident))
        print(f'In this terminal, enter /code show {ident}, then /code approve {ident}, then exit.')
        run_chat(session)
        if target.read_bytes() != b'value = 2\n':
            raise RuntimeError('The terminal approval was not observed.')
        print(f'In JARVIS Desktop enter /code rollback {ident}, then close the desktop window.', flush=True)
        run_desktop(session, None)
        if target.read_bytes() != original:
            raise RuntimeError('Desktop rollback was not observed.')
        receipt = dict(proposal=ident, selected_test=report['status'], cleanup=report['cleanup_ok'],
                       terminal_approval=True, desktop_rollback_byte_exact=True)
        (ROOT / '.cache' / f'manual-review-{ident}.json').write_text(json.dumps(receipt), encoding='utf-8')
        print('PASS: terminal approval and desktop rollback verified on the disposable project.')


if __name__ == '__main__':
    main()

