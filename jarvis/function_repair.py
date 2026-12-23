"""Validate a replacement for one top-level Python function without running it."""
import ast

from .code_diagnostics import read_before_assignment


def replace_function(source, name, replacement):
    tree = ast.parse(source)
    targets = [node for node in tree.body if getattr(node, 'name', None) == name]
    if len(targets) != 1 or not isinstance(targets[0], ast.FunctionDef):
        raise ValueError('Expected one top-level function')
    old = targets[0]
    if old.decorator_list:
        raise ValueError('Decorated targets are unsupported')
    body = ast.parse(replacement).body
    if len(body) != 1 or not isinstance(body[0], ast.FunctionDef):
        raise ValueError('Return only the requested function. Put imports and helpers inside it.')
    new = body[0]
    for field, value in ast.iter_fields(old):
        if field == 'body':
            continue
        other = getattr(new, field)
        if isinstance(value, ast.AST):
            value = ast.dump(value)
        if isinstance(other, ast.AST):
            other = ast.dump(other)
        if value != other:
            raise ValueError('Keep the exact original function signature and no decorators')
    if ast.dump(old) == ast.dump(new):
        raise ValueError('Function unchanged')
    lines = source.splitlines(keepends=True)
    start = sum(map(len, lines[:old.lineno - 1]))
    end = sum(map(len, lines[:old.end_lineno - 1]))
    end += len(lines[old.end_lineno - 1].encode()[:old.end_col_offset].decode())
    candidate = source[:start] + ast.get_source_segment(replacement, new) + source[end:]
    tree.body[tree.body.index(old)] = new
    if ast.dump(ast.parse(candidate)) != ast.dump(tree):
        raise ValueError('Unexpected changes outside target function')
    compile(candidate, '<function repair>', 'exec')
    warnings = read_before_assignment(candidate)
    if warnings:
        raise ValueError(warnings[0])
    return candidate
