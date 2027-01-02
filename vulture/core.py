import ast
import pkgutil
import re
import string
import sys
from fnmatch import fnmatch, fnmatchcase
from functools import partial
from pathlib import Path

from vulture import lines, noqa, utils
from vulture.config import InputError, make_config
from vulture.reachability import Reachability
from vulture.utils import ExitCode

DEFAULT_CONFIDENCE = 60

IGNORED_VARIABLE_NAMES = {"object", "self"}
PYTEST_FUNCTION_NAMES = {
    "setup_module",
    "teardown_module",
    "setup_function",
    "teardown_function",
}
PYTEST_METHOD_NAMES = {
    "setup_class",
    "teardown_class",
    "setup_method",
    "teardown_method",
}

# Functions with these decorators usually only declare a signature.
STUB_DECORATORS = [
    "@abstractmethod",
    "@*.abstractmethod",
    "@overload",
    "@*.overload",
]

# For example, "@override" and "@typing.override".
OVERRIDE_DECORATORS = ["@override", "@*.override"]

# For example, "Enum", "StrEnum" and "IntFlag".
ENUM_BASES = ["*Enum*", "*Flag"]

# Python doesn't dictate the arguments of these special methods.
SPECIAL_METHODS_WITH_FREE_SIGNATURE = {
    "__call__",
    "__init__",
    "__init_subclass__",
    "__new__",
    "__post_init__",
}

ERROR_CODES = {
    "attribute": "V101",
    "class": "V102",
    "function": "V103",
    "import": "V104",
    "method": "V105",
    "property": "V106",
    "variable": "V107",
    "unreachable_code": "V201",
}


def _get_last_name(node):
    """Return "Color" for `Color` and `colors.Color`, and "" for others."""
    return getattr(node, "attr", getattr(node, "id", ""))


def _get_unused_items(defined_items, used_names):
    unused_items = [
        item for item in set(defined_items) if item.name not in used_names
    ]
    unused_items.sort(key=lambda item: item.name.lower())
    return unused_items


def _parse(code, filename):
    try:
        return ast.parse(code, filename=filename, type_comments=True)
    except SyntaxError:
        # With type_comments=True, a comment that starts with "# type:" is a
        # syntax error where Python doesn't allow type comments, so parse
        # the code again without them.
        return ast.parse(code, filename=filename)


def _is_special_name(name):
    return name.startswith("__") and name.endswith("__")


def _match(name, patterns, case=True):
    func = fnmatchcase if case else fnmatch
    return any(func(name, pattern) for pattern in patterns)


def _is_test_file(filename):
    return _match(
        filename.resolve(),
        ["*/test/*", "*/tests/*", "*/test*.py", "*[-_]test.py"],
        case=False,
    )


def _is__all__name(node):
    return isinstance(node, ast.Name) and node.id == "__all__"


def _ignore_class(filename, class_name):
    return _is_test_file(filename) and "Test" in class_name


def _ignore_import(filename, import_name):
    """
    Ignore star-imported names since we can't detect whether they are used.
    Ignore imports from __init__.py files since they're commonly used to
    collect objects from a package.
    """
    return filename.name == "__init__.py" or import_name == "*"


def _ignore_function(filename, function_name):
    return (
        function_name in PYTEST_FUNCTION_NAMES
        or function_name.startswith("test_")
    ) and _is_test_file(filename)


def _ignore_method(filename, method_name):
    return _is_special_name(method_name) or (
        (method_name in PYTEST_METHOD_NAMES or method_name.startswith("test_"))
        and _is_test_file(filename)
    )


def _is_pytest_fixture(decorator):
    """
    Return True for "@pytest.fixture", "@fixture" and "@pytest.fixture(...)".
    """
    name = utils.get_decorator_name(decorator)
    return name == "@fixture" or name.endswith(".fixture")


def _is_pytest_autouse_fixture(decorator):
    """
    Return True for decorators like "@pytest.fixture(autouse=True)".

    Pytest runs these fixtures automatically, so tests don't need to mention
    their names.
    """
    return (
        isinstance(decorator, ast.Call)
        and _is_pytest_fixture(decorator)
        and any(
            kw.arg == "autouse" and utils.condition_is_always_true(kw.value)
            for kw in decorator.keywords
        )
    )


def _ignore_variable(filename, varname):
    """
    Ignore _ (Python idiom), _x (pylint convention) and
    __x__ (special variable or method), but not __x.
    """
    return (
        varname in IGNORED_VARIABLE_NAMES
        or (varname.startswith("_") and not varname.startswith("__"))
        or _is_special_name(varname)
    )


def _is_stub_statement(node):
    if isinstance(node, ast.Expr):
        # Docstring or "...".
        return isinstance(node.value, ast.Constant) and (
            isinstance(node.value.value, str) or node.value.value is Ellipsis
        )
    if isinstance(node, ast.Raise) and node.exc is not None:
        exc = node.exc.func if isinstance(node.exc, ast.Call) else node.exc
        return isinstance(exc, ast.Name) and exc.id == "NotImplementedError"
    return False


def _is_stub_function(node, decorator_names):
    """
    Return True if the function only declares a signature, i.e., if its body
    only contains a docstring, "..." or "raise NotImplementedError".

    Since "pass" can also be a real no-op implementation, only accept it for
    abstract methods and overloads.
    """
    allow_pass = any(_match(name, STUB_DECORATORS) for name in decorator_names)
    return all(
        _is_stub_statement(statement)
        or (allow_pass and isinstance(statement, ast.Pass))
        for statement in node.body
    )


def _has_fixed_signature(node, decorator_names):
    """
    Return True if the function needs its arguments even if they are unused,
    because the base class ("@override") or Python ("__exit__") requires them.
    """
    return any(
        _match(name, OVERRIDE_DECORATORS) for name in decorator_names
    ) or (
        _is_special_name(node.name)
        and node.name not in SPECIAL_METHODS_WITH_FREE_SIGNATURE
    )


class Item:
    """
    Hold the name, type and location of defined code.
    """

    __slots__ = (
        "confidence",
        "filename",
        "first_lineno",
        "last_lineno",
        "message",
        "name",
        "typ",
    )

    def __init__(
        self,
        name,
        typ,
        filename,
        first_lineno,
        last_lineno,
        message="",
        confidence=DEFAULT_CONFIDENCE,
    ):
        self.name: str = name
        self.typ: str = typ
        self.filename: Path = filename
        self.first_lineno: int = first_lineno
        self.last_lineno: int = last_lineno
        self.message: str = message or f"unused {typ} '{name}'"
        self.confidence: int = confidence

    @property
    def size(self):
        assert self.last_lineno >= self.first_lineno
        return self.last_lineno - self.first_lineno + 1

    def get_report(self, add_size=False):
        if add_size:
            line_format = "line" if self.size == 1 else "lines"
            size_report = f", {self.size:d} {line_format}"
        else:
            size_report = ""
        return (
            f"{utils.format_path(self.filename)}:{self.first_lineno:d}: "
            f"{self.message} ({self.confidence}% confidence{size_report})"
        )

    def get_whitelist_string(self):
        filename = utils.format_path(self.filename)
        if self.typ == "unreachable_code":
            return f"# {self.message} ({filename}:{self.first_lineno})"
        prefix = ""
        if self.typ in ["attribute", "method", "property"]:
            prefix = "_."
        return (
            f"{prefix}{self.name}  # unused {self.typ} "
            f"({filename}:{self.first_lineno:d})"
        )

    def _tuple(self):
        return self.filename, self.first_lineno, self.name

    def __repr__(self):
        return repr(self.name)

    def __eq__(self, other):
        return self._tuple() == other._tuple()

    def __hash__(self):
        return hash(self._tuple())


class Vulture(ast.NodeVisitor):
    """Find dead code."""

    def __init__(
        self, verbose=False, ignore_names=None, ignore_decorators=None
    ):
        self.verbose = verbose

        def get_list(typ):
            return utils.LoggingList(typ, self.verbose)

        self.defined_attrs = get_list("attribute")
        self.defined_classes = get_list("class")
        self.defined_funcs = get_list("function")
        self.defined_imports = get_list("import")
        self.defined_methods = get_list("method")
        self.defined_props = get_list("property")
        self.defined_vars = get_list("variable")
        self.unreachable_code = get_list("unreachable_code")

        self.used_names = utils.LoggingSet("name", self.verbose)
        # Fields are variables that are defined directly in a class body. They
        # may only be used by keyword or as a string: Point(x=1), point["x"].
        self.class_fields = set()
        self.used_field_names = utils.LoggingSet("field", self.verbose)
        # Enum members may only be used via their enum: list(Color), Color(1).
        self.enum_members = set()  # (enum name, member name)
        self.used_enums = set()  # may also contain other names
        self.imported_modules = set()

        self.ignore_names = ignore_names or []
        self.ignore_decorators = ignore_decorators or []

        self.filename = Path()
        self.code = []
        self.exit_code = ExitCode.NoDeadCode
        self.noqa_lines = {}

        report = partial(
            self._define,
            collection=self.unreachable_code,
            confidence=100,
        )
        self.reachability = Reachability(report=report)
        # Node class -> (its visit_* method or None, whether the class has a
        # type_comment field).
        self._node_class_info = {}

    def scan(self, code, filename=""):
        filename = Path(filename)
        self.code = code.splitlines()
        self.noqa_lines = noqa.parse_noqa(self.code)
        self.filename = filename

        def handle_recursion_error():
            self._log(
                f"{utils.format_path(filename)}: code is too deeply nested",
                file=sys.stderr,
                force=True,
            )
            self.exit_code = ExitCode.InvalidInput

        def handle_syntax_error(e):
            text = f' at "{e.text.strip()}"' if e.text else ""
            self._log(
                f"{utils.format_path(filename)}:{e.lineno}: {e.msg}{text}",
                file=sys.stderr,
                force=True,
            )
            self.exit_code = ExitCode.InvalidInput

        try:
            node = _parse(code, str(self.filename))
        except SyntaxError as err:
            handle_syntax_error(err)
        except (MemoryError, RecursionError):
            # The parser raises MemoryError if its own stack overflows.
            handle_recursion_error()
        except ValueError as err:
            # ValueError is raised if source contains null bytes.
            self._log(
                f'{utils.format_path(filename)}: invalid source code "{err}"',
                file=sys.stderr,
                force=True,
            )
            self.exit_code = ExitCode.InvalidInput
        else:
            try:
                with utils.deep_recursion():
                    self.visit(node)
            except RecursionError:
                handle_recursion_error()

        # Reset the reachability internals for every module to reduce memory
        # usage.
        self.reachability.reset()

    def scavenge(self, paths, exclude=None):
        def prepare_pattern(pattern):
            if not any(char in pattern for char in "*?["):
                pattern = f"*{pattern}*"
            return pattern

        # an empty pattern becomes "**" above and would exclude everything
        exclude = [
            prepare_pattern(pattern) for pattern in (exclude or []) if pattern
        ]

        def exclude_path(path):
            return _match(path, exclude, case=False)

        paths = [Path(path) for path in paths]

        for module in utils.get_modules(paths):
            if exclude_path(module):
                self._log("Excluded:", module)
                continue

            self._log("Scanning:", module)
            try:
                module_string = utils.read_file(module)
            except utils.VultureInputException as err:
                self._log(
                    f"Error: Could not read file {module} - {err}\n"
                    f"Try to change the encoding to UTF-8.",
                    file=sys.stderr,
                    force=True,
                )
                self.exit_code = ExitCode.InvalidInput
            except OSError as err:
                # The file exists, but opening or reading it failed (e.g.
                # because of missing permissions).
                self._log(
                    f"Error: Could not read file {module} - "
                    f"{err.strerror or err}",
                    file=sys.stderr,
                    force=True,
                )
                self.exit_code = ExitCode.InvalidInput
            else:
                self.scan(module_string, filename=module)

        # Also consider imported names since they may refer to modules, for
        # example in "from compat import unittest".
        module_names = self.imported_modules | {
            item.name for item in self.defined_imports
        }
        for import_name in module_names:
            path = Path("whitelists") / (import_name + "_whitelist.py")
            if exclude_path(path):
                self._log("Excluded whitelist:", path)
            else:
                try:
                    module_data = pkgutil.get_data("vulture", str(path))
                    self._log("Included whitelist:", path)
                except OSError:
                    # Most imported modules don't have a whitelist.
                    continue
                assert module_data is not None
                self._apply_bundled_whitelist(module_data.decode("utf-8"))

    def _apply_bundled_whitelist(self, code):
        """
        Mark the last name of each whitelist entry as used.

        For example, "threading.Thread.daemon" only whitelists "daemon".
        Also marking "threading" and "Thread" as used would hide unused
        imports of these names.
        """
        for statement in ast.parse(code).body:
            if isinstance(statement, ast.Expr):
                assert isinstance(statement.value, ast.Attribute)
                self.used_names.add(statement.value.attr)

    def get_unused_code(
        self, min_confidence=0, sort_by_size=False
    ) -> list[Item]:
        """
        Return ordered list of unused Item objects.
        """
        if not 0 <= min_confidence <= 100:
            raise ValueError("min_confidence must be between 0 and 100.")

        def by_name(item):
            return str(item.filename).lower(), item.first_lineno

        def by_size(item):
            return item.size, *by_name(item)

        unused_code = (
            self.unused_attrs
            + self.unused_classes
            + self.unused_funcs
            + self.unused_imports
            + self.unused_methods
            + self.unused_props
            + self.unused_vars
            + self.unreachable_code
        )

        confidently_unused = [
            obj for obj in unused_code if obj.confidence >= min_confidence
        ]

        return sorted(
            confidently_unused, key=by_size if sort_by_size else by_name
        )

    def report(
        self, min_confidence=0, sort_by_size=False, make_whitelist=False
    ):
        """
        Print ordered list of Item objects to stdout.
        """
        for item in self.get_unused_code(
            min_confidence=min_confidence, sort_by_size=sort_by_size
        ):
            self._log(
                item.get_whitelist_string()
                if make_whitelist
                else item.get_report(add_size=sort_by_size),
                force=True,
            )
            # Don't hide invalid input behind the dead code exit code.
            if self.exit_code == ExitCode.NoDeadCode:
                self.exit_code = ExitCode.DeadCode
        return self.exit_code

    @property
    def unused_classes(self):
        return _get_unused_items(self.defined_classes, self.used_names)

    @property
    def unused_funcs(self):
        return _get_unused_items(self.defined_funcs, self.used_names)

    @property
    def unused_imports(self):
        return _get_unused_items(self.defined_imports, self.used_names)

    @property
    def unused_methods(self):
        return _get_unused_items(self.defined_methods, self.used_names)

    @property
    def unused_props(self):
        return _get_unused_items(self.defined_props, self.used_names)

    @property
    def unused_vars(self):
        used_names = self.used_names | {
            member
            for enum, member in self.enum_members
            if enum in self.used_enums
        }
        return [
            item
            for item in _get_unused_items(self.defined_vars, used_names)
            if item.name not in self.used_field_names
            or (item.filename, item.first_lineno, item.name)
            not in self.class_fields
        ]

    @property
    def unused_attrs(self):
        return _get_unused_items(self.defined_attrs, self.used_names)

    def _log(self, *args, file=None, force=False):
        if self.verbose or force:
            file = file or sys.stdout
            try:
                print(*args, file=file)
            except UnicodeEncodeError:
                # Some terminals can't print Unicode symbols.
                x = " ".join(map(str, args))
                print(x.encode(), file=file)

    def _add_aliases(self, node):
        """
        We delegate to this method instead of using visit_alias() to have
        access to line numbers and to filter imports from __future__.
        """
        assert isinstance(node, (ast.Import, ast.ImportFrom))
        for name_and_alias in node.names:
            # Store only top-level module name ("os.path" -> "os").
            # We can't easily detect when "os.path" is used.
            name = name_and_alias.name.partition(".")[0]
            alias = name_and_alias.asname
            if noqa.ignore_line(
                self.noqa_lines, name_and_alias.lineno, ERROR_CODES["import"]
            ):
                # For example, "Decimal,  # noqa: F401" in a multi-line import.
                self._log(f'Ignoring import "{alias or name}"')
            else:
                self._define(
                    self.defined_imports,
                    alias or name,
                    node,
                    confidence=90,
                    ignore=_ignore_import,
                )
            if alias is not None:
                self.used_names.add(name_and_alias.name)

    def _define(
        self,
        collection,
        name,
        first_node,
        last_node=None,
        message="",
        confidence=DEFAULT_CONFIDENCE,
        ignore=None,
    ):
        def ignored(lineno):
            return (
                (ignore and ignore(self.filename, name))
                or _match(name, self.ignore_names)
                or noqa.ignore_line(self.noqa_lines, lineno, ERROR_CODES[typ])
            )

        last_node = last_node or first_node
        typ = collection.typ
        first_lineno = lines.get_first_line_number(first_node)

        if ignored(first_lineno):
            self._log(f'Ignoring {typ} "{name}"')
        else:
            collection.append(
                Item(
                    name,
                    typ,
                    self.filename,
                    first_lineno,
                    lines.get_last_line_number(last_node),
                    message=message,
                    confidence=confidence,
                )
            )

    def _define_variable(self, name, node, confidence=DEFAULT_CONFIDENCE):
        self._define(
            self.defined_vars,
            name,
            node,
            confidence=confidence,
            ignore=_ignore_variable,
        )

    def _define_arguments(self, node):
        """Define the arguments of a function or lambda."""
        args = node.args
        positional_args = args.posonlyargs + args.args
        # Ignore "cls" only as the first argument. It's not part of
        # IGNORED_VARIABLE_NAMES, since that would also ignore its uses.
        if positional_args and positional_args[0].arg == "cls":
            del positional_args[0]
        for arg in [
            *positional_args,
            args.vararg,
            *args.kwonlyargs,
            args.kwarg,
        ]:
            if arg is not None:
                self._define_variable(arg.arg, arg, confidence=100)

    def visit_AsyncFunctionDef(self, node):
        return self.visit_FunctionDef(node)

    def visit_Attribute(self, node):
        if isinstance(node.ctx, ast.Store):
            self._define(self.defined_attrs, node.attr, node)
        elif isinstance(node.ctx, ast.Load):
            self.used_names.add(node.attr)

    def visit_BinOp(self, node):
        """
        Parse variable names in old format strings:

        "%(my_var)s" % locals()
        """
        if (
            utils.is_ast_string(node.left)
            and isinstance(node.op, ast.Mod)
            and self._is_locals_call(node.right)
        ):
            self.used_names |= set(re.findall(r"%\((\w+)\)", node.left.value))

    def visit_comprehension(self, node):
        self.used_enums.add(_get_last_name(node.iter))

    visit_For = visit_comprehension

    def visit_Call(self, node):
        # Color(value), list(Color)
        if _get_last_name(node.func) not in {"isinstance", "issubclass"}:
            self.used_enums.update(
                map(_get_last_name, [node.func, *node.args])
            )

        # Count getattr/hasattr(x, "some_attr", ...) as usage of some_attr.
        if isinstance(node.func, ast.Name) and (
            (node.func.id == "getattr" and 2 <= len(node.args) <= 3)
            or (node.func.id == "hasattr" and len(node.args) == 2)
        ):
            attr_name_arg = node.args[1]
            if utils.is_ast_string(attr_name_arg):
                self.used_names.add(attr_name_arg.value)

        # Count operator.attrgetter("some_attr", ...) and
        # operator.methodcaller("some_method", ...) as usages of the named
        # attributes/methods, like getattr/hasattr above. attrgetter also
        # accepts dotted names ("a.b"), which use both attributes.
        func_name = None
        if isinstance(node.func, ast.Name):
            func_name = node.func.id
        elif (
            isinstance(node.func, ast.Attribute)
            and isinstance(node.func.value, ast.Name)
            and node.func.value.id == "operator"
        ):
            func_name = node.func.attr
        if func_name == "attrgetter":
            for arg in node.args:
                if utils.is_ast_string(arg):
                    self.used_names.update(arg.value.split("."))
        elif (
            func_name == "methodcaller"
            and node.args
            and utils.is_ast_string(node.args[0])
        ):
            self.used_names.add(node.args[0].value)

        # Parse variable names in new format strings:
        # "{my_var}".format(**locals())
        if (
            isinstance(node.func, ast.Attribute)
            and utils.is_ast_string(node.func.value)
            and node.func.attr == "format"
            and any(
                kw.arg is None and self._is_locals_call(kw.value)
                for kw in node.keywords
            )
        ):
            self._handle_new_format_string(node.func.value.value)

        # ``__all__.extend(["foo", "bar"])`` and ``__all__.append("foo")``
        if (
            isinstance(node.func, ast.Attribute)
            and _is__all__name(node.func.value)
            and len(node.args) == 1
        ):
            arg = node.args[0]
            if node.func.attr == "extend":
                self._handle__all__(arg)
            elif node.func.attr == "append" and utils.is_ast_string(arg):
                self.used_names.add(arg.value)

        # @pytest.mark.usefixtures("foo"), request.getfixturevalue("foo")
        if _get_last_name(node.func) in {"usefixtures", "getfixturevalue"}:
            for arg in node.args:
                if utils.is_ast_string(arg):
                    self.used_names.add(arg.value)

    def _handle_new_format_string(self, s):
        def is_identifier(name):
            return bool(re.match(r"[a-zA-Z_][a-zA-Z0-9_]*", name))

        parser = string.Formatter()
        try:
            names = [name for _, name, _, _ in parser.parse(s) if name]
        except ValueError:
            # Invalid format string.
            names = []

        for field_name in names:
            # Remove brackets and their contents: "a[0][b].c[d].e" -> "a.c.e",
            # then split the resulting string: "a.b.c" -> ["a", "b", "c"]
            vars = re.sub(r"\[\w*\]", "", field_name).split(".")
            for var in vars:
                if is_identifier(var):
                    self.used_names.add(var)

    @staticmethod
    def _is_locals_call(node):
        """Return True if the node is `locals()`."""
        return (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "locals"
            and not node.args
            and not node.keywords
        )

    def visit_keyword(self, node):
        # add_argument("--color", type=Color)
        self.used_enums.add(_get_last_name(node.value))
        # node.arg is None for **kwargs.
        if node.arg is not None:
            self.used_field_names.add(node.arg)

    def visit_Constant(self, node):
        if isinstance(node.value, str) and node.value.isidentifier():
            self.used_field_names.add(node.value)

    def visit_ClassDef(self, node):
        fields = [
            name
            for statement in node.body
            if isinstance(statement, (ast.Assign, ast.AnnAssign))
            for name in ast.walk(statement)
            if isinstance(name, ast.Name) and isinstance(name.ctx, ast.Store)
        ]
        self.class_fields.update(
            (self.filename, field.lineno, field.id) for field in fields
        )
        if any(
            _match(_get_last_name(base), ENUM_BASES) for base in node.bases
        ):
            self.enum_members.update((node.name, field.id) for field in fields)
        for decorator in node.decorator_list:
            if _match(
                utils.get_decorator_name(decorator), self.ignore_decorators
            ):
                self._log(
                    f'Ignoring class "{node.name}" (decorator whitelisted)'
                )
                break
        else:
            self._define(
                self.defined_classes, node.name, node, ignore=_ignore_class
            )

    def visit_FunctionDef(self, node):
        decorator_names = [
            utils.get_decorator_name(decorator)
            for decorator in node.decorator_list
        ]

        first_arg = node.args.args[0].arg if node.args.args else None

        if "@property" in decorator_names:
            typ = "property"
        elif (
            "@staticmethod" in decorator_names
            or "@classmethod" in decorator_names
            or first_arg == "self"
        ):
            typ = "method"
        else:
            typ = "function"

        if any(
            _match(name, self.ignore_decorators) for name in decorator_names
        ) or any(
            _is_pytest_autouse_fixture(decorator)
            for decorator in node.decorator_list
        ):
            self._log(f'Ignoring {typ} "{node.name}" (decorator whitelisted)')
        elif typ == "property":
            self._define(self.defined_props, node.name, node)
        elif typ == "method":
            self._define(
                self.defined_methods, node.name, node, ignore=_ignore_method
            )
        else:
            self._define(
                self.defined_funcs, node.name, node, ignore=_ignore_function
            )

        # Pytest calls tests and fixtures and passes fixtures by argument name.
        # So "def test_foo(db)" uses the fixture "db", even if its body doesn't
        # mention it.
        if any(map(_is_pytest_fixture, node.decorator_list)) or (
            node.name.startswith("test_") and _is_test_file(self.filename)
        ):
            # Pytest only requests fixtures for arguments without defaults.
            args = node.args
            n_required = max(0, len(args.args) - len(args.defaults))
            self.used_names.update(arg.arg for arg in args.args[:n_required])
            self.used_names.update(
                arg.arg
                for arg, default in zip(
                    args.kwonlyargs, args.kw_defaults, strict=True
                )
                if default is None
            )

        # Stub functions (e.g., abstract methods, protocol methods and
        # overloads) can't use their arguments, so ignore them.
        if _is_stub_function(node, decorator_names) or _has_fixed_signature(
            node, decorator_names
        ):
            self._log(f'Ignoring arguments of {typ} "{node.name}"')
        else:
            self._define_arguments(node)

    def visit_Lambda(self, node):
        self._define_arguments(node)

    def visit_Import(self, node):
        # "import unittest.mock as mock" adds "unittest".
        self.imported_modules.update(
            alias.name.partition(".")[0] for alias in node.names
        )
        self._add_aliases(node)

    def visit_ImportFrom(self, node):
        if node.module != "__future__":
            if node.level == 0:
                # "from unittest.mock import Mock" adds "unittest".
                self.imported_modules.add(node.module.partition(".")[0])
            self._add_aliases(node)

    def visit_Name(self, node):
        if (
            isinstance(node.ctx, (ast.Load, ast.Del))
            and node.id not in IGNORED_VARIABLE_NAMES
        ):
            self.used_names.add(node.id)
        elif isinstance(node.ctx, (ast.Param, ast.Store)):
            self._define_variable(node.id, node)

    def _handle__all__(self, value):
        # ``__all__`` may be built from a list/tuple of string literals; mark
        # each listed name as used so its definition is not reported as dead.
        if isinstance(value, (ast.List, ast.Tuple)):
            for elt in value.elts:
                if utils.is_ast_string(elt):
                    self.used_names.add(elt.value)
        elif isinstance(value, ast.BinOp) and isinstance(value.op, ast.Add):
            # ``["foo"] + submodule.__all__``
            self._handle__all__(value.left)
            self._handle__all__(value.right)

    def visit_Assign(self, node):
        if any(_is__all__name(target) for target in node.targets):
            self._handle__all__(node.value)

    def visit_AnnAssign(self, node):
        # ``__all__: list[str] = [...]`` (node.value is None for a bare
        # annotation, which _handle__all__ ignores).
        if _is__all__name(node.target):
            self._handle__all__(node.value)

    def visit_AugAssign(self, node):
        # ``__all__ += [...]``
        if _is__all__name(node.target):
            self._handle__all__(node.value)

    def visit_MatchClass(self, node):
        for kwd_attr in node.kwd_attrs:
            self.used_names.add(kwd_attr)

    def visit(self, node):
        # Visit children nodes first to allow recursive reachability analysis.
        self.generic_visit(node)

        self.reachability.visit(node)

        node_class = node.__class__
        try:
            visitor, has_type_comment = self._node_class_info[node_class]
        except KeyError:
            visitor = getattr(self, "visit_" + node_class.__name__, None)
            has_type_comment = "type_comment" in node_class._fields
            self._node_class_info[node_class] = visitor, has_type_comment
        if self.verbose:
            lineno = getattr(node, "lineno", 1)
            line = self.code[lineno - 1] if self.code else ""
            self._log(lineno, ast.dump(node), line)
        if visitor:
            visitor(node)

        type_comment = (
            getattr(node, "type_comment", None) if has_type_comment else None
        )
        if type_comment is not None:
            mode = (
                "func_type"
                if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                else "eval"
            )
            try:
                type_node = ast.parse(type_comment, mode=mode)
            except SyntaxError:
                # For example, "size = 10  # type: 1 byte".
                self._log(f'Ignoring invalid type comment "{type_comment}"')
            else:
                self.visit(type_node)

    def generic_visit(self, node):
        """Called if no explicit visitor function exists for a node."""
        for _, value in ast.iter_fields(node):
            if isinstance(value, list):
                for item in value:
                    if isinstance(item, ast.AST):
                        self.visit(item)
            elif isinstance(value, ast.AST):
                self.visit(value)


def main():
    try:
        config = make_config()
    except InputError as e:
        print(e, file=sys.stderr)
        sys.exit(ExitCode.InvalidCmdlineArguments)

    vulture = Vulture(
        verbose=config["verbose"],
        ignore_names=config["ignore_names"],
        ignore_decorators=config["ignore_decorators"],
    )
    vulture.scavenge(config["paths"], exclude=config["exclude"])
    sys.exit(
        vulture.report(
            min_confidence=config["min_confidence"],
            sort_by_size=config["sort_by_size"],
            make_whitelist=config["make_whitelist"],
        )
    )
