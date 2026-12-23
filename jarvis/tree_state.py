"""Bounded, data-only evaluator for the four-node navigation exercise."""
from dataclasses import dataclass, replace


@dataclass(frozen=True)
class Node:
    value: int
    left: 'Node | None' = None
    right: 'Node | None' = None

    def at(self, path):
        node = self
        for side in path:
            if side not in ('left', 'right'):
                raise ValueError('Invalid child direction')
            if node is None:
                raise ValueError('Path passes through an absent node')
            node = node.left if side == 'left' else node.right
        return node

    def edit(self, path, value):
        if not path:
            return replace(self, value=value)
        child = self.at(path[:1])
        if child is None:
            raise ValueError('Cannot edit a missing node')
        return replace(self, **{path[0]: child.edit(path[1:], value)})

    def preorder(self):
        yield self.value
        for child in (self.left, self.right):
            if child is not None:
                yield from child.preorder()


def compute_state(*, side, branch, root, left, right, leaf, replacement):
    if side not in ('left', 'right') or branch not in ('left', 'right'):
        raise ValueError('Expected left or right')
    if any(type(v) is not int for v in (root, left, right, leaf, replacement)):
        raise ValueError('Expected integer node values')
    base = Node(root, Node(left), Node(right))
    parent = replace(base.at((side,)), **{branch: Node(leaf)})
    base = replace(base, **{side: parent})
    path = (side, branch)
    edited = base.edit(path, replacement)
    other = 'left' if branch == 'right' else 'right'
    return dict(missing_child=parent.at((other,)) is None, missing_parent=True,
                parent_value=edited.at(path[:-1]).value, updated_child=edited.at(path).value,
                original_child=base.at(path).value, full_root=list(edited.preorder()))
