from pathlib import Path
import sys
from unittest import TestCase
from unittest.mock import patch

with patch.object(sys, 'path', [str(Path(__file__).resolve().parents[1] / 'scripts'), *sys.path]):
    import check_sgf_tree as sgf


class TreeTrialTests(TestCase):
    def test_sequence_order_and_offset(self):
        rows = {(text, i): result for text, i, result in sgf.sequences()}
        self.assertEqual(len(rows), 147)
        head = '(;;AB[x][y];'
        self.assertEqual(rows[head + '(;broken', 1], ([{}, {'AB': ['x', 'y']}, {}], len(head)))
        self.assertIsNone(rows[';A[1];A[', 0])
        self.assertIsNone(rows[';', -1])

    def test_variations_belong_to_last_node_in_order(self):
        rows = {(text, i): result for text, i, result in sgf.trees()}
        self.assertEqual(len(rows), 147)
        head = '(;P[0];(;)(;W[bb])(;B[aa]))'
        root, end = rows[head + '(;bad', 0]
        self.assertEqual(end, len(head))
        self.assertEqual(root[0], {'P': ['0']})
        parent, = root[1]
        self.assertEqual([item[0] for item in parent[1]], [{}, {'W': ['bb']}, {'B': ['aa']}])
        self.assertIsNone(rows['(;(;);C[])', 0])
        self.assertIsNone(rows['(;(;)', 0])

    def test_failed_or_unverified_dependency_stops_generation(self):
        with patch.object(sgf, 'trial'), patch.object(sgf, 'program') as program:
            for data in (dict(passed=False, verified=True), dict(passed=True)):
                with self.assertRaises(ValueError):
                    sgf.extend(data, Path('trial'), 'sequence', sgf.sequences, sgf.TREE, 106)
            program.assert_not_called()
