"""Real container test of the review lifecycle using an expendable fixture project."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import Mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from jarvis.code_review import CodeReview

with TemporaryDirectory(prefix='review-check-', dir=ROOT / '.cache') as directory:
    root = Path(directory)
    (root / 'jarvis').mkdir()
    (root / 'tests').mkdir()
    target = root / 'jarvis/sample.py'
    before = b'value = 1\r\n'
    target.write_bytes(before)
    test = root / 'tests/test_sample.py'
    test.write_text('import unittest\nfrom jarvis.sample import value\nclass Check(unittest.TestCase):\n def test_value(self): self.assertEqual(value, 2)\n')
    client = Mock()
    client.chat.return_value = SimpleNamespace(message=SimpleNamespace(content=json.dumps({'source': 'value = 2\n'})))
    review = CodeReview(SimpleNamespace(client=client, model='fixture', inference_options=lambda: {}), root)
    review.command('propose jarvis/sample.py | change value')
    ident = next(iter(review.proposals))
    review.command(f'test {ident} | tests/test_sample.py')
    review.execution.thread.join(60)
    assert not review.execution.active
    data, _, _ = review.store.load(ident)
    report = data['test_report']
    assert report['status'] == 'passed' and report['cleanup_ok'], report
    assert target.read_bytes() == before
    review.command('approve '+ident)
    assert target.read_bytes() == b'value = 2\n'
    review.command('rollback '+ident)
    assert target.read_bytes() == before
    (ROOT / '.cache/review-execution-acceptance.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print('Real isolated selected test passed; explicit apply and byte-exact rollback passed.')
