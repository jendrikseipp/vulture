import ast

from vulture import utils


class Reachability:
    def __init__(self, report):
        self._report = report
        self._no_fall_through_nodes = set()
        self._handled_node_types = {
            ast.AsyncFor,
            ast.AsyncFunctionDef,
            ast.AsyncWith,
            ast.Break,
            ast.Continue,
            ast.For,
            ast.FunctionDef,
            ast.If,
            ast.IfExp,
            ast.Module,
            ast.Raise,
            ast.Return,
            ast.Try,
            ast.While,
            ast.With,
        }

    def visit(self, node):
        """When called, all children of this node have already been visited."""
        if node.__class__ not in self._handled_node_types:
            return
        if isinstance(node, (ast.Break, ast.Continue, ast.Return, ast.Raise)):
            self._mark_as_no_fall_through(node)

        elif isinstance(
            node,
            (
                ast.Module,
                ast.FunctionDef,
                ast.AsyncFunctionDef,
                ast.With,
                ast.AsyncWith,
            ),
        ):
            self._can_fall_through_statements_analysis(node.body)
        elif isinstance(node, ast.While):
            self._handle_reachability_while(node)
        elif isinstance(node, (ast.For, ast.AsyncFor)):
            self._can_fall_through_statements_analysis(node.body)
        elif isinstance(node, ast.If):
            self._handle_reachability_if(node)
        elif isinstance(node, ast.IfExp):
            self._handle_reachability_if_expr(node)
        elif isinstance(node, ast.Try):
            self._handle_reachability_try(node)
        else:
            raise AssertionError(
                f"no branch handles {node.__class__.__name__}, but it is in"
                " _handled_node_types"
            )

    def reset(self):
        self._no_fall_through_nodes = set()

    def _can_fall_through(self, node):
        return node not in self._no_fall_through_nodes

    def _mark_as_no_fall_through(self, node):
        self._no_fall_through_nodes.add(node)

    def _can_fall_through_statements_analysis(self, statements):
        """Report unreachable statements.
        Return True if we can execute the full list of statements.
        """
        for idx, statement in enumerate(statements):
            if not self._can_fall_through(statement):
                unreachable = statements[idx + 1 :]
                if unreachable and not self._contains_yield(unreachable):
                    class_name = statement.__class__.__name__.lower()
                    self._report(
                        name=class_name,
                        first_node=unreachable[0],
                        last_node=unreachable[-1],
                        message=f"unreachable code after '{class_name}'",
                    )
                return False
        return True

    def _handle_reachability_if(self, node):
        has_else = bool(node.orelse)

        if utils.condition_is_always_false(node.test):
            if not self._contains_yield(node.body):
                self._report(
                    name="if",
                    first_node=node,
                    last_node=node.body[-1],
                    message="unsatisfiable 'if' condition",
                )
            if_can_fall_through = True
            else_can_fall_through = self._can_else_fall_through(
                node.orelse, condition_always_true=False
            )

        elif utils.condition_is_always_true(node.test):
            if_can_fall_through = self._can_fall_through_statements_analysis(
                node.body
            )
            else_can_fall_through = self._can_else_fall_through(
                node.orelse, condition_always_true=True
            )

            if has_else:
                if not self._contains_yield(node.orelse):
                    self._report(
                        name="else",
                        first_node=node.orelse[0],
                        last_node=node.orelse[-1],
                        message="unreachable 'else' block",
                    )
            else:
                # Redundant if-condition without else block.
                self._report(
                    name="if",
                    first_node=node,
                    message="redundant if-condition",
                )
        else:
            if_can_fall_through = self._can_fall_through_statements_analysis(
                node.body
            )
            else_can_fall_through = self._can_else_fall_through(
                node.orelse, condition_always_true=False
            )

        statement_can_fall_through = (
            if_can_fall_through or else_can_fall_through
        )

        if not statement_can_fall_through:
            self._mark_as_no_fall_through(node)

    def _can_else_fall_through(self, or_else, condition_always_true):
        if not or_else:
            return not condition_always_true
        return self._can_fall_through_statements_analysis(or_else)

    def _handle_reachability_if_expr(self, node):
        if utils.condition_is_always_false(node.test):
            self._report(
                name="ternary",
                first_node=node,
                last_node=node.body,
                message="unsatisfiable 'ternary' condition",
            )
        elif utils.condition_is_always_true(node.test):
            else_body = node.orelse
            self._report(
                name="ternary",
                first_node=else_body,
                message="unreachable 'else' expression",
            )

    def _handle_reachability_while(self, node):
        if utils.condition_is_always_false(node.test):
            if not self._contains_yield(node.body):
                self._report(
                    name="while",
                    first_node=node,
                    last_node=node.body[-1],
                    message="unsatisfiable 'while' condition",
                )

        elif utils.condition_is_always_true(node.test):
            else_body = node.orelse
            if else_body and not self._contains_yield(else_body):
                self._report(
                    name="else",
                    first_node=else_body[0],
                    last_node=else_body[-1],
                    message="unreachable 'else' block",
                )

            if not self._body_has_break(node.body):
                self._mark_as_no_fall_through(node)

        self._can_fall_through_statements_analysis(node.body)

    @staticmethod
    def _contains_yield(stmts):
        """Return True if stmts contain a yield outside a nested scope.

        A ``yield``/``yield from`` anywhere in a function body makes it a
        (async) generator, so such code changes the function's semantics and is
        not safely removable even when it is unreachable. Nested function and
        lambda scopes are skipped, since their yields belong to them.
        """
        if isinstance(stmts, ast.AST):
            stmts = [stmts]
        stack = list(stmts)
        while stack:
            node = stack.pop()
            if isinstance(node, (ast.Yield, ast.YieldFrom)):
                return True
            if isinstance(
                node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
            ):
                continue
            stack.extend(ast.iter_child_nodes(node))
        return False

    @staticmethod
    def _body_has_break(stmts):
        """Return True if stmts contain a break that exits the current loop.

        Does not recurse into the bodies of nested loops or into new
        function/class scopes, since break statements inside those do not
        affect the enclosing loop. A break in the else block of a nested loop
        exits the enclosing loop, though.
        """
        for stmt in stmts:
            if isinstance(stmt, ast.Break):
                return True
            if isinstance(stmt, (ast.While, ast.For, ast.AsyncFor)):
                if Reachability._body_has_break(stmt.orelse):
                    return True
                continue
            if isinstance(
                stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
            ):
                continue
            child_stmts = [
                item
                for _, field in ast.iter_fields(stmt)
                if isinstance(field, list)
                for item in field
                if isinstance(item, ast.AST)
            ]
            if Reachability._body_has_break(child_stmts):
                return True
        return False

    def _handle_reachability_try(self, node):
        try_can_fall_through = self._can_fall_through_statements_analysis(
            node.body
        )

        has_else = bool(node.orelse)

        if not try_can_fall_through and has_else:
            else_body = node.orelse
            if not self._contains_yield(else_body):
                self._report(
                    name="else",
                    first_node=else_body[0],
                    last_node=else_body[-1],
                    message="unreachable 'else' block",
                )

        any_except_can_fall_through = any(
            self._can_fall_through_statements_analysis(handler.body)
            for handler in node.handlers
        )

        statement_can_fall_through = (
            try_can_fall_through or any_except_can_fall_through
        )

        if not statement_can_fall_through:
            self._mark_as_no_fall_through(node)
