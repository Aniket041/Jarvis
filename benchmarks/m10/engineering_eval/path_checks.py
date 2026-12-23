"""Run only in the disposable guest. Build expected trees independently of Node."""
from itertools import product
import unittest

from zipper import Zipper


def leaf(value):
    return dict(value=value, left=None, right=None)


def fixture(path, value, sibling=6):
    tree = leaf(value)
    for level, side in enumerate(reversed(path)):
        parent = leaf(50 + level)
        parent[side] = tree
        parent['right' if side == 'left' else 'left'] = leaf(sibling if level == 0 else 6)
        tree = parent
    return tree


class Paths(unittest.TestCase):
    def exercise(self, path):
        original = fixture(path, 6)
        base = Zipper.from_tree(original)
        focus = base
        for side in path:
            focus = getattr(focus, side)()
        self.assertIsNone(focus.left())
        self.assertIsNone(focus.right())
        self.assertIsNone(base.up())
        first = focus.set_value(0)
        second = first.set_value(-3)
        sibling = 'right' if path[-1] == 'left' else 'left'
        third = getattr(second.up(), sibling)().set_value(11)
        root = third
        for _ in path:
            root = root.up()
        self.assertIsNone(root.up())
        self.assertEqual(root.to_tree(), fixture(path, -3, 11))
        self.assertEqual(third.to_tree(), fixture(path, -3, 11))
        self.assertEqual(second.to_tree(), fixture(path, -3))
        self.assertEqual(first.to_tree(), fixture(path, 0))
        self.assertEqual(focus.to_tree(), fixture(path, 6))
        self.assertEqual(base.to_tree(), fixture(path, 6))
        self.assertEqual(original, fixture(path, 6))


for depth in range(1, 5):
    for path in product(('left', 'right'), repeat=depth):
        setattr(Paths, 'test_' + '_'.join(path), lambda self, path=path: self.exercise(path))
