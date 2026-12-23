from pathlib import Path
import sys
import unittest
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    from check_storefront_search import acceptance_cases
    from run_storefront_acceptance import verify_log


class StorefrontEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.rows = [('initial', [])] * 13 + list(acceptance_cases())
        self.log = ''.join(f'{q!r} {len(ids)} 0.125s\n' for q, ids in self.rows) + (
            'src/frontend/handlers.go: OK\nsrc/frontend/rpc.go: OK\n'
            'src/frontend/templates/home.html: OK\nsrc/productcatalogservice/product_catalog.go: OK\n'
            'src/frontend/README.md: OK\nStorefront container cleanup confirmed.\n')

    def test_reverse_order_and_complete_log(self):
        self.assertEqual(self.rows[13:22], self.rows[22:][::-1])
        self.assertEqual(verify_log(self.log, self.rows), .125)

    def test_missing_or_inconsistent_evidence(self):
        for log in (self.log.split('\n', 1)[1], self.log.replace('0.125s', '2.001s', 1),
                    self.log.replace(' 0 0.125s', ' 2 0.125s', 1),
                    self.log.replace('README.md: OK', 'README.md: FAILED'),
                    self.log.replace('cleanup confirmed', 'cleanup failed')):
            with self.assertRaises(ValueError):
                verify_log(log, self.rows)
