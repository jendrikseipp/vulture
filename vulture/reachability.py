import ast

from vulture import utils


class Reachability:
    def __init__(self, report):
        self._report = report
        self._no_fall_through_nodes = set()
        self._reports_with_yields = []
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
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self._handle_unreachable_yields(node)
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
        self._reports_with_yields = []

    def _can_fall_through(self, node):
        return node not in self._no_fall_through_nodes

    def _mark_as_no_fall_through(self, node):
        self._no_fall_through_nodes.add(node)

    def _report_unreachable(self, name, nodes, message, first_node=None):
        """Report unreachable nodes. Postpone the decision if they yield."""
        report = {
            "name": name,
            "first_node": first_node or nodes[0],
            "last_node": nodes[-1],
            "message": message,
        }
        yields = self._get_yields(nodes)
        if yields:
            self._reports_with_yields.append((yields, report))
        else:
            self._report(**report)

    def _handle_unreachable_yields(self, function):
        """Report unreachable yields only if the function has other yields.

        A yield turns its function into a generator, even if it is never
        executed. For example, removing "yield" after "return" from an empty
        generator would turn it into a regular function.
        """
        if not self._reports_with_yields:
            return
        function_yields = self._get_yields(function.body)
        unreachable_yields = set().union(
            *(yields for yields, _ in self._reports_with_yields)
        )
        if function_yields - unreachable_yields:
            for yields, report in self._reports_with_yields:
                if yields <= function_yields:
                    self._report(**report)

    @staticmethod
    def _get_yields(nodes):
        """Return all yields in nodes, except those in nested functions."""
        yields = set()
        stack = list(nodes)
        while stack:
            node = stack.pop()
            if isinstance(node, (ast.Yield, ast.YieldFrom)):
                yields.add(node)
            if not isinstance(
                node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)
            ):
                stack.extend(ast.iter_child_nodes(node))
        return yields

    def _can_fall_through_statements_analysis(self, statements):
        """Report unreachable statements.
        Return True if we can execute the full list of statements.
        """
        for idx, statement in enumerate(statements):
            if not self._can_fall_through(statement):
                if idx + 1 < len(statements):
                    class_name = statement.__class__.__name__.lower()
                    self._report_unreachable(
                        class_name,
                        statements[idx + 1 :],
                        f"unreachable code after '{class_name}'",
                    )
                return False
        return True

    def _handle_reachability_if(self, node):
        has_else = bool(node.orelse)

        if utils.condition_is_always_false(node.test):
            self._report_unreachable(
                "if",
                node.body,
                "unsatisfiable 'if' condition",
                first_node=node,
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
                self._report_unreachable(
                    "else", node.orelse, "unreachable 'else' block"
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
            self._report_unreachable(
                "ternary",
                [node.body],
                "unsatisfiable 'ternary' condition",
                first_node=node,
            )
        elif utils.condition_is_always_true(node.test):
            self._report_unreachable(
                "ternary", [node.orelse], "unreachable 'else' expression"
            )

    def _handle_reachability_while(self, node):
        if utils.condition_is_always_false(node.test):
            self._report_unreachable(
                "while",
                node.body,
                "unsatisfiable 'while' condition",
                first_node=node,
            )

        elif utils.condition_is_always_true(node.test):
            if node.orelse:
                self._report_unreachable(
                    "else", node.orelse, "unreachable 'else' block"
                )

            if not self._body_has_break(node.body):
                self._mark_as_no_fall_through(node)

        self._can_fall_through_statements_analysis(node.body)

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
            self._report_unreachable(
                "else", node.orelse, "unreachable 'else' block"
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
