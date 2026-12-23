# Two-method development control. Never given to the model.


def from_pov(self, from_node):
    neighbors = {}

    def visit(node, parent):
        neighbors[node.label] = [child.label for child in node.children]
        if parent is not None:
            neighbors[node.label].append(parent.label)
        for child in node.children:
            visit(child, node)

    def build(label, previous):
        return Tree(label, [build(other, label) for other in neighbors[label] if other != previous])

    visit(self, None)
    if from_node not in neighbors:
        raise ValueError("Tree could not be reoriented")
    return build(from_node, None)


def path_to(self, from_node, to_node):
    pending = [(self.from_pov(from_node), [from_node])]
    while pending:
        node, path = pending.pop()
        if node.label == to_node:
            return path
        for child in node.children:
            pending.append((child, path + [child.label]))
    raise ValueError("No path found")
