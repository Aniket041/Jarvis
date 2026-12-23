import unittest
from itertools import product

from jarvis.tree_state import Node, compute_state


class TreeStateTests(unittest.TestCase):
    def test_opposite_edits_preserve_equal_siblings(self):
        leaf = Node(2)
        root = Node(1, leaf, leaf)
        self.assertEqual(list(root.edit(('left',), 9).preorder()), [1, 9, 2])
        self.assertEqual(list(root.edit(('right',), 9).preorder()), [1, 2, 9])
        self.assertEqual(list(root.preorder()), [1, 2, 2])

    def test_arbitrary_depth_and_root_replacement(self):
        root = Node(1, Node(2, None, Node(3, Node(4))))
        updated = root.edit(('left', 'right', 'left'), -1).edit((), 0)
        self.assertEqual(list(updated.preorder()), [0, 2, 3, -1])
        self.assertEqual(list(root.preorder()), [1, 2, 3, 4])

    def test_bad_paths_and_inputs(self):
        for path in [('left',), ('right',), ('other',)]:
            with self.assertRaises(ValueError):
                Node(1).edit(path, 2)
        args = dict(side='left', branch='right', root=0, left=3, right=2, leaf=7, replacement=8)
        for change in [dict(side='up'), dict(branch=''), dict(leaf=False), dict(root=1.0)]:
            with self.assertRaises(ValueError):
                compute_state(**(args | change))

    def test_six_outputs_on_all_four_paths(self):
        for side, branch in product(('left', 'right'), repeat=2):
            values = compute_state(side=side, branch=branch, root=0, left=3,
                                   right=2, leaf=7, replacement=8)
            left = side == 'left'
            self.assertEqual(values, dict(missing_child=True, missing_parent=True,
                parent_value=3 if left else 2, updated_child=8, original_child=7,
                full_root=[0, 3, 8, 2] if left else [0, 3, 2, 8]))
