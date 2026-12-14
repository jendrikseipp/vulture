"""Identify arguments declared by module-level typing protocols."""

import ast


def _bound_names(stmt):
    """Names a statement might rebind, including conditional imports."""
    if isinstance(stmt, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)):
        yield stmt.name
        return  # The body binds names in a different scope.
    if isinstance(stmt, ast.Name) and isinstance(
        stmt.ctx, (ast.Store, ast.Del)
    ):
        yield stmt.id
    elif isinstance(stmt, ast.alias):
        yield stmt.asname or stmt.name.split(".")[0]
    for child in ast.iter_child_nodes(stmt):
        yield from _bound_names(child)


def _is_protocol(base, imports):
    if isinstance(base, ast.Subscript):
        base = base.value
    if isinstance(base, ast.Name):
        return imports.get(base.id) in {
            "typing.Protocol",
            "typing_extensions.Protocol",
        }
    return (
        isinstance(base, ast.Attribute)
        and base.attr == "Protocol"
        and isinstance(base.value, ast.Name)
        and imports.get(base.value.id) in {"typing", "typing_extensions"}
    )


def _stub_args(cls):
    for method in cls.body:
        if not isinstance(method, (ast.FunctionDef, ast.AsyncFunctionDef)):
            continue
        body = (
            method.body[1:]
            if ast.get_docstring(method) is not None
            else method.body
        )
        match body:
            case [ast.Expr(value=ast.Constant(value=value))] if (
                value is Ellipsis
            ):
                yield from (
                    arg
                    for arg in ast.iter_child_nodes(method.args)
                    if isinstance(arg, ast.arg)
                )


def stub_args(module):
    """Yield stub arguments by AST node to keep concrete arguments visible."""
    imports = {}
    for stmt in module.body:
        if isinstance(stmt, ast.ClassDef) and any(
            _is_protocol(base, imports) for base in stmt.bases
        ):
            yield from _stub_args(stmt)

        if imports:
            for name in _bound_names(stmt):
                if name == "*":
                    imports.clear()
                else:
                    imports.pop(name, None)

        if isinstance(stmt, ast.Import):
            for alias in stmt.names:
                if alias.name in {"typing", "typing_extensions"}:
                    imports[alias.asname or alias.name] = alias.name
        elif (
            isinstance(stmt, ast.ImportFrom)
            and not stmt.level
            and stmt.module in {"typing", "typing_extensions"}
        ):
            for alias in stmt.names:
                if alias.name == "Protocol":
                    imports[alias.asname or alias.name] = (
                        f"{stmt.module}.Protocol"
                    )
