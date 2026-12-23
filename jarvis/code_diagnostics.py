"""Static diagnostics for generated Python. Never import the candidate."""
import ast
import dis
import types


def read_before_assignment(source):
    """Flag a checked local load before any store in that function's bytecode.

    CPython 3.13 resolves parameters and scope boundaries during compilation.
    Skip ambiguous cases after a possible store, including conditional ones.
    """
    try:
        module = compile(source, '<review>', 'exec', dont_inherit=True)
    except (SyntaxError, ValueError, RecursionError, OverflowError):
        return []
    pending = [module]
    findings = []
    while pending:
        code = pending.pop()
        pending.extend(c for c in code.co_consts if isinstance(c, types.CodeType))
        stored = set()
        for op in dis.get_instructions(code):
            if op.opname.startswith('STORE_FAST'):
                # 3.13 may combine two stores or a store and a load.
                if isinstance(op.argval, tuple):
                    stored.add(op.argval[0])
                    if op.opname == 'STORE_FAST_STORE_FAST':
                        stored.add(op.argval[1])
                else:
                    stored.add(op.argval)
            elif op.opname == 'LOAD_FAST_CHECK' and op.argval not in stored:
                line = op.positions.lineno or code.co_firstlineno
                findings.append((line, f"Line {line}: {code.co_qualname} reads local "
                                 f"'{op.argval}' before its first assignment."))
                stored.add(op.argval)
    return [message for _, message in sorted(findings)]


def mutable_cache_arguments(source):
    """Report obvious mutable arguments at direct calls to functools caches.

    Track straight-line bindings only. Unknown arguments are left for testing.
    """
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError):
        return []
    findings = []
    constructors = {'list': 'list', 'sorted': 'list', 'dict': 'dict', 'set': 'set'}

    def binding(node, names):
        if isinstance(node, ast.Name):
            return names.get(node.id)
        if (isinstance(node, ast.Attribute) and node.attr in ('cache', 'lru_cache')
                and isinstance(node.value, ast.Name) and names.get(node.value.id) == 'functools'):
            return 'decorator'
        if isinstance(node, (ast.List, ast.ListComp)):
            return 'list'
        if isinstance(node, (ast.Dict, ast.DictComp)):
            return 'dict'
        if isinstance(node, (ast.Set, ast.SetComp)):
            return 'set'
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
            if names.get(node.func.id) == 'builtin':
                return constructors[node.func.id]
        return None

    def inspect_expr(expr, names):
        if not expr:
            return
        pending = [expr]
        while pending:
            node = pending.pop()
            if isinstance(node, (ast.Lambda, ast.ListComp, ast.SetComp, ast.DictComp,
                                 ast.GeneratorExp, ast.NamedExpr)):
                continue
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                    and names.get(node.func.id) == 'cached'):
                args = [(str(i), arg) for i, arg in enumerate(node.args, 1)]
                args.extend((kw.arg, kw.value) for kw in node.keywords if kw.arg)
                for label, arg in args:
                    kind = binding(arg, names)
                    if kind in ('list', 'dict', 'set'):
                        findings.append((node.lineno, f'Line {node.lineno}: cached '
                            f'{node.func.id} argument {label} is an unhashable {kind}.'))
            pending.extend(ast.iter_child_nodes(node))

    def scope(body, names):
        nested = []
        for stmt in body:
            if isinstance(stmt, ast.Import):
                for item in stmt.names:
                    names[item.asname or item.name] = 'functools' if item.name == 'functools' else None
            elif isinstance(stmt, ast.ImportFrom):
                for item in stmt.names:
                    cached = (stmt.level == 0 and stmt.module == 'functools'
                              and item.name in ('cache', 'lru_cache'))
                    names[item.asname or item.name] = 'decorator' if cached else None
            elif isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
                decorators = [d.func if isinstance(d, ast.Call) else d for d in stmt.decorator_list]
                cached = len(decorators) == 1 and binding(decorators[0], names) == 'decorator'
                names[stmt.name] = 'cached' if cached else None
                nested.append(stmt)
            elif isinstance(stmt, (ast.Assign, ast.AnnAssign)):
                inspect_expr(stmt.value, names)
                kind = binding(stmt.value, names)
                for target in stmt.targets if isinstance(stmt, ast.Assign) else [stmt.target]:
                    if isinstance(target, ast.Name):
                        names[target.id] = kind
                    else:
                        for node in ast.walk(target):
                            if isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                                names.pop(node.id, None)
            elif isinstance(stmt, (ast.Return, ast.Expr)):
                inspect_expr(stmt.value, names)
            else:
                # Forget bindings that may change on another control-flow path.
                for node in ast.walk(stmt):
                    if isinstance(node, ast.Name) and isinstance(node.ctx, (ast.Store, ast.Del)):
                        names.pop(node.id, None)
        for fn in nested:
            local = names.copy()
            for arg in (fn.args.posonlyargs + fn.args.args + fn.args.kwonlyargs
                        + [fn.args.vararg, fn.args.kwarg]):
                if arg:
                    local.pop(arg.arg, None)
            scope(fn.body, local)

    scope(tree.body, dict.fromkeys(constructors, 'builtin'))
    return [message for _, message in sorted(findings)]


def method_shadowing(source):
    """Find direct writes to instance attributes sharing a local method name."""
    try:
        tree = ast.parse(source)
    except (SyntaxError, ValueError, RecursionError):
        return []
    findings = []
    functions = (ast.FunctionDef, ast.AsyncFunctionDef)
    for cls in ast.walk(tree):
        if not isinstance(cls, ast.ClassDef):
            continue
        methods = {f.name: f for f in cls.body
                   if isinstance(f, functions) and not f.decorator_list}
        for method in methods.values():
            args = method.args.posonlyargs + method.args.args
            if not args:
                continue
            receiver = args[0].arg
            pending = list(method.body)
            while pending:
                node = pending.pop()
                if isinstance(node, (*functions, ast.ClassDef, ast.Lambda)):
                    continue
                if isinstance(node, ast.AnnAssign) and node.value is None:
                    continue
                if (isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store)
                        and isinstance(node.value, ast.Name) and node.value.id == receiver
                        and node.attr in methods):
                    message = (f'Line {node.lineno}: {receiver}.{node.attr} hides method '
                               f'{cls.name}.{node.attr}() defined on line {methods[node.attr].lineno}.')
                    findings.append((node.lineno, message))
                pending.extend(ast.iter_child_nodes(node))
    return [message for _, message in sorted(findings)]


def trial_private_fields(source):
    """Experimental single-class rewrite for isolated comparison only."""
    tree = ast.parse(source)
    if len(tree.body) != 1 or not isinstance(tree.body[0], ast.ClassDef):
        raise ValueError('Expected a single class')
    cls = tree.body[0]
    if cls.bases or cls.decorator_list or cls.keywords:
        raise ValueError('Unsupported class configuration')
    methods = set()
    accesses = []
    for fn in cls.body:
        if not isinstance(fn, ast.FunctionDef):
            raise ValueError('Expected only methods')
        if fn.decorator_list:
            if ast.unparse(fn.decorator_list[0]) == 'staticmethod' and len(fn.decorator_list) == 1:
                continue
            raise ValueError('Unsupported descriptor')
        if not fn.args.args or fn.args.args[0].arg != 'self' or fn.args.posonlyargs:
            raise ValueError('Unexpected receiver')
        methods.add(fn.name)
        for node in ast.walk(fn):
            if node is not fn and isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
                raise ValueError('Nested scope')
            if isinstance(node, ast.Attribute) and isinstance(node.value, ast.Name) and node.value.id == 'self':
                accesses.append(node)
    fields = methods.intersection(a.attr for a in accesses if isinstance(a.ctx, ast.Store))
    occupied = methods.union(a.attr for a in accesses)
    if not fields or any('_' + field in occupied for field in fields):
        raise ValueError('No unambiguous private field names')
    calls = {node.func for node in ast.walk(cls) if isinstance(node, ast.Call)}
    for access in accesses:
        if access.attr in fields and access not in calls:
            access.attr = '_' + access.attr
    return ast.unparse(tree)
