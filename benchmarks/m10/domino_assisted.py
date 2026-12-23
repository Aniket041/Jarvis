"""Assistant-written development control, never included in model prompts."""


def can_chain(dominoes):
    if not dominoes:
        return []

    def search(path, remaining):
        end = path[-1][1]
        if not remaining:
            return path if end == path[0][0] else None
        for i, (a, b) in enumerate(remaining):
            if a == end:
                tile = (a, b)
            elif b == end:
                tile = (b, a)
            else:
                continue
            result = search(path + [tile], remaining[:i] + remaining[i + 1:])
            if result is not None:
                return result
        return None

    # A closed chain can be rotated and reversed to start with the first tile.
    return search([dominoes[0]], dominoes[1:])
