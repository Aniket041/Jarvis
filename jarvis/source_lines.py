"""Decode physical Python source lines without rewriting escapes inside string literals."""

LINE_ARRAY = {'type': 'array', 'items': {'type': 'string'}}


def join_source_lines(lines):
    if not isinstance(lines, list) or not lines or not all(
        isinstance(line, str) and '\n' not in line and '\r' not in line for line in lines
    ):
        raise ValueError('Expected one physical source line per array item.')
    return '\n'.join(lines) + '\n'
