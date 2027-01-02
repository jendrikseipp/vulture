import pytest

from vulture.utils import ExitCode

from . import check, v

assert v  # Silence pyflakes.


def test_function_object1(v):
    v.scan(
        """\
def func():
    pass

a = func
"""
    )
    check(v.defined_funcs, ["func"])
    check(v.unused_funcs, [])


def test_function_object2(v):
    v.scan(
        """\
def func():
    pass

func
"""
    )
    check(v.defined_funcs, ["func"])
    check(v.unused_funcs, [])


def test_function1(v):
    v.scan(
        """\
def func1(a):
    pass

def func2(b):
    func1(b)
"""
    )
    check(v.defined_funcs, ["func1", "func2"])
    check(v.unused_funcs, ["func2"])


def test_function2(v):
    v.scan(
        """\
def func(a):
    pass

func(5)
"""
    )
    check(v.unused_funcs, [])
    check(v.defined_funcs, ["func"])


def test_function3(v):
    v.scan(
        """\
def foo(a):
    pass

b = foo(5)
"""
    )
    check(v.unused_funcs, [])
    check(v.defined_funcs, ["foo"])


def test_async_function(v):
    v.scan(
        """\
async def foo():
    pass
"""
    )
    check(v.defined_funcs, ["foo"])
    check(v.unused_funcs, ["foo"])


def test_async_method(v):
    v.scan(
        """\
class Foo:
    async def bar(self):
        pass
"""
    )
    check(v.defined_classes, ["Foo"])
    check(v.defined_funcs, [])
    check(v.defined_methods, ["bar"])
    check(v.unused_classes, ["Foo"])
    check(v.unused_methods, ["bar"])


def test_function_and_method1(v):
    v.scan(
        """\
class Bar(object):
    def func(self):
        pass

def func():
    pass

func()
"""
    )
    check(v.defined_classes, ["Bar"])
    check(v.defined_funcs, ["func"])
    check(v.defined_methods, ["func"])
    check(v.unused_classes, ["Bar"])
    check(v.unused_funcs, [])
    # Bar.func is unused, but it's hard to detect this without producing a
    # false positive in test_function_and_method2.
    check(v.unused_methods, [])


def test_function_and_method2(v):
    v.scan(
        """\
class Bar(object):
    def func(self):
        pass

    other_name_for_func = func

Bar().other_name_for_func()
"""
    )
    check(v.defined_classes, ["Bar"])
    check(v.defined_funcs, [])
    check(v.defined_methods, ["func"])
    check(v.defined_vars, ["other_name_for_func"])
    check(v.unused_classes, [])
    check(v.unused_funcs, [])
    check(v.unused_methods, [])
    check(v.unused_vars, [])


def test_attribute1(v):
    v.scan(
        """\
foo.bar = 1
foo.bar = 2
"""
    )
    check(v.unused_funcs, [])
    check(v.defined_funcs, [])
    check(v.defined_attrs, ["bar", "bar"])
    check(v.used_names, ["foo"])
    check(v.unused_attrs, ["bar", "bar"])


def test_deleted_attribute(v):
    v.scan(
        """\
foo.deleted = 1
foo.idle = 2
del foo.deleted
"""
    )
    check(v.defined_attrs, ["deleted", "idle"])
    check(v.unused_attrs, ["idle"])


def test_delattr(v):
    v.scan(
        """\
foo.deleted = 1
foo.idle = 2
delattr(foo, "deleted")
delattr(foo, "idle", None)
"""
    )
    check(v.defined_attrs, ["deleted", "idle"])
    check(v.unused_attrs, ["idle"])


def test_ignored_attributes(v):
    v.scan(
        """\
A._ = 0
A._a = 1
A.__b = 2
A.__c__ = 3
A._d_ = 4
"""
    )
    check(v.defined_attrs, ["_", "_a", "__b", "__c__", "_d_"])
    check(v.used_names, ["A"])
    check(v.unused_attrs, ["_", "__b", "__c__", "_a", "_d_"])
    check(v.unused_vars, [])


def test_getattr(v):
    v.scan(
        """\
class Thing:
    used_attr1 = 1
    used_attr2 = 2
    used_attr3 = 3

    def unused_attr(self):
        pass

getattr(Thing, "used_attr1")
getattr(Thing, "used_attr2", None)
hasattr(Thing, "used_attr3")

# Weird calls ignored
hasattr(Thing, "unused_attr", None)
getattr(Thing)
getattr("unused_attr")
getattr(Thing, "unused_attr", 1, 2)
"""
    )
    check(v.unused_vars, [])
    check(v.unused_methods, ["unused_attr"])
    check(
        v.used_names,
        [
            "Thing",
            "getattr",
            "hasattr",
            "used_attr1",
            "used_attr2",
            "used_attr3",
        ],
    )


def test_attrgetter_and_methodcaller(v):
    v.scan(
        """\
from operator import attrgetter, methodcaller
import operator

class Thing:
    def __init__(self):
        self.attr = 1
        self.child = None
        self.child_attr = 2
        self.other_attr = 3
        self.unused_attr = 4

    def used_method(self):
        pass

    def unused_method(self):
        pass

key = attrgetter("attr", "child.child_attr")
call = methodcaller("used_method")
other_key = operator.attrgetter("other_attr")
print(key, call, other_key)
"""
    )
    check(v.unused_attrs, ["unused_attr"])
    check(v.unused_methods, ["unused_method"])


def test_callback1(v):
    v.scan(
        """\
class Bar(object):
    def foo(self):
        pass

b = Bar()
b.foo
"""
    )
    check(v.used_names, ["Bar", "b", "foo"])
    check(v.defined_classes, ["Bar"])
    check(v.defined_funcs, [])
    check(v.defined_methods, ["foo"])
    check(v.unused_classes, [])
    check(v.unused_funcs, [])


def test_class1(v):
    v.scan(
        """\
class Bar(object):
    pass
"""
    )
    check(v.used_names, [])
    check(v.defined_classes, ["Bar"])
    check(v.unused_classes, ["Bar"])


def test_class2(v):
    v.scan(
        """\
class Bar():
    pass
class Foo(Bar):
    pass
Foo()
"""
    )
    check(v.used_names, ["Bar", "Foo"])
    check(v.defined_classes, ["Bar", "Foo"])
    check(v.unused_classes, [])


def test_class3(v):
    v.scan(
        """\
class Bar():
    pass
[Bar]
"""
    )
    check(v.used_names, ["Bar"])
    check(v.defined_classes, ["Bar"])
    check(v.unused_classes, [])


def test_class4(v):
    v.scan(
        """\
class Bar():
    pass
Bar()
"""
    )
    check(v.used_names, ["Bar"])
    check(v.defined_classes, ["Bar"])
    check(v.unused_classes, [])


def test_class5(v):
    v.scan(
        """\
class Bar():
    pass
b = Bar()
"""
    )
    check(v.used_names, ["Bar"])
    check(v.defined_classes, ["Bar"])
    check(v.unused_classes, [])
    check(v.unused_vars, ["b"])


def test_class6(v):
    v.scan(
        """\
class Bar():
    pass
a = []
a.insert(0, Bar())
"""
    )
    check(v.defined_classes, ["Bar"])
    check(v.unused_classes, [])


def test_class7(v):
    v.scan(
        """\
class Bar(object):
    pass

class Foo(object):
    def __init__(self):
        self.b = xyz.Bar(self)
"""
    )
    check(v.defined_classes, ["Bar", "Foo"])
    check(v.unused_classes, ["Foo"])


def test_method1(v):
    v.scan(
        """\
def __init__(self):
    self.a.foo()

class Bar(object):
    def foo(self):
        pass

    @classmethod
    def bar(cls):
        pass

    @staticmethod
    def foobar():
        pass
"""
    )
    check(v.defined_classes, ["Bar"])
    check(v.defined_funcs, [])
    check(v.defined_methods, ["foo", "bar", "foobar"])
    check(v.unused_classes, ["Bar"])
    check(v.unused_funcs, [])
    check(v.unused_methods, ["bar", "foobar"])


def test_token_types(v):
    v.scan(
        """\
a
b = 2
c()
x.d
"""
    )
    check(v.defined_funcs, [])
    check(v.defined_vars, ["b"])
    check(v.used_names, ["a", "c", "d", "x"])
    check(v.unused_attrs, [])
    check(v.unused_funcs, [])
    check(v.unused_props, [])
    check(v.unused_vars, ["b"])


def test_variable1(v):
    v.scan("a = 1\nb = a")
    check(v.defined_funcs, [])
    check(v.used_names, ["a"])
    check(v.defined_vars, ["a", "b"])
    check(v.unused_vars, ["b"])


def test_variable2(v):
    v.scan("a = 1\nc = b.a")
    check(v.defined_funcs, [])
    check(v.defined_vars, ["a", "c"])
    check(v.used_names, ["a", "b"])
    check(v.unused_vars, ["c"])


def test_variable3(v):
    v.scan("(a, b), c = (d, e, f)")
    check(v.defined_funcs, [])
    check(v.defined_vars, ["a", "b", "c"])
    check(v.used_names, ["d", "e", "f"])
    check(v.unused_vars, ["a", "b", "c"])


def test_variable4(v):
    v.scan("for a, b in func(): a")
    check(v.defined_funcs, [])
    check(v.defined_vars, ["a", "b"])
    check(v.used_names, ["a", "func"])
    check(v.unused_vars, ["b"])


def test_variable5(v):
    v.scan("[a for a, b in func()]")
    check(v.defined_vars, ["a", "b"])
    check(v.used_names, ["a", "func"])
    check(v.unused_vars, ["b"])


def test_ignored_variables(v):
    v.scan(
        """\
_ = 0
_a = 1
__b = 2
__c__ = 3
_d_ = 4
"""
    )
    check(v.defined_vars, ["__b"])
    check(sorted(v.used_names), [])
    check(v.unused_vars, ["__b"])


def test_prop1(v):
    v.scan(
        """\
class Bar(object):
    @property
    def prop(self):
        pass

c = Bar()
c.prop
"""
    )
    check(v.defined_classes, ["Bar"])
    check(v.defined_props, ["prop"])
    check(v.unused_classes, [])
    check(v.unused_props, [])


def test_prop2(v):
    v.scan(
        """\
class Bar(object):
    @property
    def prop(self):
        pass

prop = 1
"""
    )
    check(v.defined_classes, ["Bar"])
    check(v.defined_props, ["prop"])
    check(v.defined_vars, ["prop"])
    check(v.unused_classes, ["Bar"])
    check(v.unused_props, ["prop"])


def test_object_attribute(v):
    v.scan(
        """\
class Bar(object):
    def __init__(self):
        self.a = []
"""
    )
    check(v.defined_attrs, ["a"])
    check(v.defined_classes, ["Bar"])
    check(v.defined_vars, [])
    check(v.used_names, [])
    check(v.unused_attrs, ["a"])
    check(v.unused_classes, ["Bar"])


def test_function_names_in_test_file(v):
    v.scan(
        """\
def setup_module(module):
    module

def teardown_module(module):
    module

def setup_function(function):
    function

def teardown_function(function):
    function

def test_func():
    pass

def other_func():
    pass

class TestClass:
    @classmethod
    def setup_class(cls):
        cls

    @classmethod
    def teardown_class(cls):
        pass

    def setup_method(self, method):
        method

    def teardown_method(self, method):
        pass

class BasicTestCase:
    pass

class OtherClass:
    pass
""",
        filename="dir/test_function_names.py",
    )
    check(v.defined_attrs, [])
    check(v.defined_classes, ["OtherClass"])
    check(v.defined_funcs, ["other_func"])
    check(v.defined_methods, [])
    check(
        v.defined_vars,
        ["function", "function", "method", "method", "module", "module"],
    )
    check(v.used_names, ["classmethod", "cls", "function", "method", "module"])
    check(v.unused_attrs, [])
    check(v.unused_classes, ["OtherClass"])
    check(v.unused_funcs, ["other_func"])
    check(v.unused_methods, [])
    check(v.unused_vars, [])


def test_pytest_fixture_args(v):
    code = """\
import pytest
from pytest import fixture

@pytest.fixture
def db():
    pass

@fixture(scope="session")
async def user(db):
    pass

@pytest.fixture
def unused_fixture():
    pass

def test_foo(user, *, tmp_path):
    pass

class TestFoo:
    async def test_bar(self, monkeypatch):
        local = 1

def helper(arg):
    pass
"""
    v.scan(code, filename="tests/test_foo.py")
    check(v.unused_funcs, ["helper", "unused_fixture"])
    check(v.unused_vars, ["arg", "local"])


def test_pytest_args_with_defaults(v):
    v.scan(
        """\
import pytest

@pytest.fixture
def db():
    pass

@pytest.fixture
def cache():
    pass

@pytest.fixture
def data(*, cache=None, tmp_path):
    pass

def test_foo(data, db=None):
    pass
""",
        filename="test_foo.py",
    )
    check(v.unused_funcs, ["cache", "db"])
    check(v.unused_vars, ["cache", "db"])


def test_pytest_fixture_args_in_normal_file(v):
    v.scan(
        """\
import pytest

@pytest.fixture
def db(tmp_path):
    pass

def test_foo(db, arg):
    pass
""",
        filename="plugin.py",
    )
    # Plugins can define fixtures, but only test files contain tests.
    check(v.unused_funcs, ["db", "test_foo"])
    check(v.unused_vars, ["arg", "db"])


def test_pytest_fixtures_requested_by_name(v):
    v.scan(
        """\
import pytest

pytestmark = [pytest.mark.usefixtures("module_fixture")]

@pytest.fixture
def module_fixture():
    pass

@pytest.fixture
def class_fixture():
    pass

@pytest.fixture
def first_fixture():
    pass

@pytest.fixture
def second_fixture():
    pass

@pytest.fixture
def param_fixture():
    pass

@pytest.fixture
def dynamic_fixture():
    pass

@pytest.fixture
def unused_fixture():
    pass

@pytest.mark.usefixtures("class_fixture")
class TestFoo:
    @pytest.mark.usefixtures("first_fixture", "second_fixture")
    def test_foo(self):
        pass

@pytest.mark.parametrize(
    "x", [pytest.param(1, marks=pytest.mark.usefixtures("param_fixture"))]
)
def test_bar(x, request):
    request.getfixturevalue("dynamic_fixture")

@pytest.mark.usefixtures(*NAMES)
def test_baz(request):
    request.getfixturevalue(NAMES[0])
""",
        filename="tests/test_foo.py",
    )
    check(v.unused_funcs, ["unused_fixture"])


def test_async_function_name_in_test_file(v):
    v.scan(
        """\
async def test_func():
    pass

async def other_func():
    pass
""",
        filename="dir/test_function_names.py",
    )
    check(v.defined_funcs, ["other_func"])
    check(v.unused_funcs, ["other_func"])


def test_async_function_name_in_normal_file(v):
    v.scan(
        """\
async def test_func():
    pass

async def other_func():
    pass
""",
        filename="dir/function_names.py",
    )
    check(v.defined_funcs, ["test_func", "other_func"])
    check(v.unused_funcs, ["other_func", "test_func"])


def test_function_names_in_normal_file(v):
    v.scan(
        """\
def test_func():
    pass

def other_func():
    pass

class TestClass:
    pass

class BasicTestCase:
    pass

class OtherClass:
    pass
"""
    )
    check(v.defined_attrs, [])
    check(v.defined_classes, ["BasicTestCase", "OtherClass", "TestClass"])
    check(v.defined_funcs, ["test_func", "other_func"])
    check(v.defined_vars, [])
    check(v.used_names, [])
    check(v.unused_attrs, [])
    check(v.unused_classes, ["BasicTestCase", "OtherClass", "TestClass"])
    check(v.unused_funcs, ["other_func", "test_func"])


def test_pytest_autouse_fixtures(v):
    v.scan(
        """\
import pytest
import pytest_asyncio
from pytest import fixture

flag = True

@pytest.fixture(autouse=True)
def auto_sync():
    dead_local = 1

@fixture(scope="session", autouse=True)
async def auto_imported():
    pass

@pytest_asyncio.fixture(autouse=True)
async def auto_async():
    pass

@pytest.fixture
def unused_bare():
    pass

@pytest.fixture()
def unused_call():
    pass

@pytest.fixture(autouse=False)
def unused_false():
    pass

@pytest.fixture(autouse=flag)
def unused_dynamic():
    pass

@other.decorator(autouse=True)
def unused_other():
    pass

class TestSuite:
    @pytest.fixture(autouse=True)
    def auto_method(self):
        pass

    @pytest.fixture(autouse=False)
    def unused_method(self):
        pass
""",
        filename="conftest.py",
    )
    check(v.unused_imports, [])
    check(
        v.unused_funcs,
        [
            "unused_bare",
            "unused_call",
            "unused_dynamic",
            "unused_false",
            "unused_other",
        ],
    )
    check(v.unused_methods, ["unused_method"])
    check(v.unused_vars, ["dead_local"])


def test_global_attribute(v):
    v.scan(
        """\
# Module foo:
a = 1
if a == 1:
    pass

# Module bar:
import foo
foo.a = 2
"""
    )
    check(v.defined_attrs, ["a"])
    check(v.defined_vars, ["a"])
    check(v.used_names, ["a", "foo"])
    check(v.unused_attrs, [])


def test_boolean(v):
    v.scan(
        """\
a = True
a
"""
    )
    check(v.defined_vars, ["a"])
    check(v.used_names, ["a"])
    check(v.unused_vars, [])


def test_builtin_types(v):
    v.scan(
        """\
a = b
a = 1
a = "s"
a = object
a = False
"""
    )
    check(v.defined_vars, ["a"] * 5)
    check(v.used_names, ["b"])
    check(v.unused_vars, ["a"] * 5)


def test_unused_args(v):
    v.scan(
        """\
def foo(x, y):
    return x + 1
"""
    )
    check(v.defined_vars, ["x", "y"])
    check(v.used_names, ["x"])
    check(v.unused_vars, ["y"])


def test_unused_kwargs(v):
    v.scan(
        """\
def foo(x, y=3, **kwargs):
    return x + 1
"""
    )
    check(v.defined_vars, ["kwargs", "x", "y"])
    check(v.used_names, ["x"])
    check(v.unused_vars, ["kwargs", "y"])


def test_unused_kwargs_with_odd_name(v):
    v.scan(
        """\
def foo(**bar):
    pass
"""
    )
    check(v.defined_vars, ["bar"])
    check(v.used_names, [])
    check(v.unused_vars, ["bar"])


def test_unused_vararg(v):
    v.scan(
        """\
def foo(*bar):
    pass
"""
    )
    check(v.defined_vars, ["bar"])
    check(v.used_names, [])
    check(v.unused_vars, ["bar"])


def test_unused_args_of_all_kinds(v):
    v.scan(
        """\
def foo(a, /, b, *c, d, **e):
    pass

bar = lambda f, /, g, *h, i, **j: None
"""
    )
    args = ["a", "b", "c", "d", "e", "f", "g", "h", "i", "j"]
    check(v.defined_vars, ["bar", *args])
    check(v.unused_vars, ["bar", *args])


def test_stub_function_args_ellipsis(v):
    v.scan(
        """\
from typing import Protocol, overload

class Greeter(Protocol):
    def greet(self, name: str) -> str: ...

@overload
def convert(value: int) -> int: ...
@overload
def convert(value: str) -> str: ...
def convert(value):
    return value
"""
    )
    check(v.defined_vars, ["value"])
    check(v.unused_vars, [])
    check(v.unused_methods, ["greet"])


def test_stub_function_args_docstring(v):
    v.scan(
        """\
import abc

class Base(abc.ABC):
    @abc.abstractmethod
    def start(self, arg1):
        \"\"\"Start with arg1.\"\"\"

    @abc.abstractmethod
    def stop(self, arg2):
        \"\"\"Stop with arg2.\"\"\"
        ...
"""
    )
    check(v.defined_vars, [])
    check(v.unused_methods, ["start", "stop"])


def test_stub_function_args_not_implemented(v):
    v.scan(
        """\
class Base:
    def start(self, arg1):
        raise NotImplementedError

    def stop(self, arg2):
        \"\"\"Stop with arg2.\"\"\"
        raise NotImplementedError(f"{type(self)} must implement stop()")
"""
    )
    check(v.defined_vars, [])
    check(v.unused_methods, ["start", "stop"])


def test_stub_function_args_pass(v):
    v.scan(
        """\
import abc
import typing
from abc import abstractmethod
from typing import overload

class Base(abc.ABC):
    @abc.abstractmethod
    def start(self, arg1):
        pass

    @classmethod
    @abstractmethod
    async def stop(cls, arg2):
        \"\"\"Stop with arg2.\"\"\"
        pass

@overload
def convert(arg3: int): pass
@typing.overload
def convert(arg3: str): pass

@abstractmethod
def not_only_pass(arg4):
    pass
    return 42

@other.decorator
def other(arg5):
    pass
"""
    )
    check(v.unused_vars, ["arg4", "arg5"])


def test_stub_function_annotations_and_defaults_are_used(v):
    v.scan(
        """\
from foo import Bar, Baz, default

def stub(arg: Bar = default) -> Baz: ...
"""
    )
    check(v.unused_imports, [])
    check(v.unused_vars, [])


def test_override_args(v):
    v.scan(
        """\
import typing
import typing_extensions as te
from typing import override

class Foo(Base):
    @override
    def method(self, arg1, /, arg2, *args, arg3=None, **kwargs):
        pass

    @typing.override
    async def async_method(self, arg4):
        return 42

    @classmethod
    @te.override
    def class_method(cls, arg5):
        return cls
"""
    )
    check(v.unused_vars, [])


def test_override_does_not_hide_other_unused_variables(v):
    v.scan(
        """\
from typing import override

class Foo(Base):
    @override
    def method(self, arg):
        local = 1

        def nested(nested_arg):
            pass

    def other_method(self, arg):
        pass
"""
    )
    check(v.unused_vars, ["arg", "local", "nested_arg"])


def test_special_method_args(v):
    v.scan(
        """\
def __getattr__(name):
    return 42

class Foo:
    def __exit__(self, exc_type, exc_value, traceback):
        return False

    async def __aexit__(self, *args):
        return False

    def __deepcopy__(self, memo):
        local = 1
        return self
"""
    )
    check(v.unused_vars, ["local"])


def test_special_method_args_with_free_signature(v):
    v.scan(
        """\
class Foo:
    def __new__(cls, arg1):
        return object()

    def __init__(self, arg2):
        pass

    def __call__(self, arg3):
        pass

    def __init_subclass__(cls, arg4):
        pass

    def __post_init__(self, arg5):
        pass
"""
    )
    check(v.unused_vars, ["arg1", "arg2", "arg3", "arg4", "arg5"])


def test_cls_arg(v):
    v.scan(
        """\
class Foo:
    @classmethod
    def class_method(cls, arg):
        pass

    @classmethod
    def positional_only(cls, /):
        pass

def not_first(arg, cls):
    pass
"""
    )
    check(v.unused_vars, ["arg", "arg", "cls"])


def test_non_stub_function_args(v):
    v.scan(
        """\
def foo(arg1):
    pass

def bar(arg2):
    \"\"\"Docstring.\"\"\"
    return 42

def baz(arg3):
    raise ValueError

def qux(arg4):
    raise NotImplementedError
    return 42
"""
    )
    check(v.unused_vars, ["arg1", "arg2", "arg3", "arg4"])


def test_multiple_definition(v):
    v.scan(
        """\
a = 1
a = 2
"""
    )
    check(v.defined_vars, ["a", "a"])
    check(v.used_names, [])
    check(v.unused_vars, ["a", "a"])


def test_arg_type_annotation(v):
    v.scan(
        """\
from typing import Iterable

def f(n: int) -> Iterable[int]:
    yield n
"""
    )

    check(v.unused_vars, [])
    check(v.unused_funcs, ["f"])
    check(v.unused_imports, [])


def test_var_type_annotation(v):
    v.scan(
        """\
from typing import List

x: List[int] = [1]
"""
    )

    check(v.unused_vars, ["x"])
    check(v.unused_funcs, [])
    check(v.unused_imports, [])


def test_type_hint_comments(v):
    v.scan(
        """\
from typing import Any, Dict, List, Text, Tuple


def plain_function(arg):
    # type: (Text) -> None
    pass

async def async_function(arg):
    # type: (List[int]) -> None
    pass

some_var = {}  # type: Dict[str, str]

class Thing:
    def __init__(self):
        self.some_attr = (1, 2)  # type: Tuple[int, int]

for x in []:  # type: Any
    print(x)
"""
    )

    check(v.unused_imports, [])
    assert v.exit_code == ExitCode.NoDeadCode


def test_invalid_type_comment(v):
    v.scan(
        """\
import os

def bad():
    # type: bogus
    pass

size = 10  # type: 1 byte
bad()
print(os, size)
"""
    )

    assert v.report() == ExitCode.NoDeadCode


def test_comments_that_are_not_type_comments(v):
    v.scan(
        """\
import os

header = (
    b"x"
    # type: 1 byte
    + b"0"
)
print(header)  # type: (bytes) -> None
"""
    )

    check(v.unused_imports, ["os"])
    assert v.report() == ExitCode.DeadCode


def test_unused_args_with_del(v):
    v.scan(
        """\
def foo(a, b, c, d=3):
    del c, d
    return a + b

foo(1, 2)
"""
    )

    check(v.defined_funcs, ["foo"])
    check(v.defined_vars, ["a", "b", "c", "d"])
    check(v.used_names, ["foo", "a", "b", "c", "d"])
    check(v.unused_vars, [])
    check(v.unused_funcs, [])


def test_class_fields_used_by_keyword(v):
    v.scan(
        """\
from dataclasses import dataclass


@dataclass
class Point:
    x: int
    y: int = 0
    unused: int = 0

    @classmethod
    def create(cls, value):
        return cls(x=value)


Point.create(1)
Point(0, **{}, y=1)
"""
    )
    check(v.defined_vars, ["x", "y", "unused", "value"])
    check(v.unused_vars, ["unused"])


def test_class_fields_used_as_string(v):
    v.scan(
        """\
from typing import TypedDict


class Movie(TypedDict):
    title: str
    year: int
    unused: int


class MovieSerializer:
    director = "Unknown"
    language, country = "English", "UK"
    fields = ["director", "language"]


movie: Movie = {"title": "Brazil"}
print(movie["year"], MovieSerializer().fields)
"""
    )
    check(v.unused_vars, ["country", "unused"])


def test_keywords_and_strings_only_use_class_fields(v):
    v.scan(
        """\
class Point:
    x = 0

    def y(self):
        z = 1


def move(x):
    pass


move(x=1)
print("y", "z")
"""
    )
    check(v.unused_methods, ["y"])
    check(v.unused_vars, ["x", "z"])
    # The unused "x" is the function argument, not the class field.
    assert v.unused_vars[0].first_lineno == 8


@pytest.mark.parametrize(
    "base", ["Enum", "enum.Enum", "str, Enum", "IntFlag", "EnumAutoStr"]
)
def test_enum_bases(v, base):
    v.scan(
        f"""\
class Color({base}):
    RED = 1
    BLUE = 2

list(Color)
"""
    )
    check(v.unused_vars, [])


@pytest.mark.parametrize(
    "code",
    [
        "for color in Color: print(color)",
        "[color for color in Color]",
        "list(Color)",
        "map(str, colors.Color)",
        "parser.add_argument('--color', type=Color)",
        "Color(1)",
    ],
)
def test_enum_members_used_via_enum(v, code):
    v.scan(
        f"""\
class Color(Enum):
    RED = 1
    BLUE = 2

{code}
"""
    )
    check(v.unused_vars, [])


def test_enum_members_unused(v):
    v.scan(
        """\
class Color(Enum):
    RED = 1
    BLUE = 2

def is_red(color: Color) -> bool:
    return isinstance(color, Color) and color == Color.RED
"""
    )
    check(v.unused_vars, ["BLUE"])


def test_class_fields_not_used_via_class(v):
    v.scan(
        """\
class Point:
    x = 1

Point()
"""
    )
    check(v.unused_vars, ["x"])


def test_match_class_simple(v):
    v.scan(
        """\
from dataclasses import dataclass


@dataclass
class X:
    a: int
    b: int
    c: int
    u: int

x = input()

match x:
    case X(a=0):
        print("a")
    case X(b=0, c=0):
        print("b c")
"""
    )
    check(v.defined_classes, ["X"])
    check(v.defined_vars, ["a", "b", "c", "u", "x"])

    check(v.unused_classes, [])
    check(v.unused_vars, ["u"])


def test_match_class_embedded(v):
    v.scan(
        """\
from dataclasses import dataclass


@dataclass
class X:
    a: int
    b: int
    c: int
    d: int
    e: int
    u: int

x = input()

match x:
    case X(a=1) | X(b=0):
        print("Or")
    case [X(c=1), X(d=0)]:
        print("Sequence")
    case {"k": X(e=1)}:
        print("Mapping")
"""
    )
    check(v.defined_classes, ["X"])
    check(v.defined_vars, ["a", "b", "c", "d", "e", "u", "x"])

    check(v.unused_classes, [])
    check(v.unused_vars, ["u"])


def test_match_enum(v):
    v.scan(
        """\
from enum import Enum


class Color(Enum):
    RED = 0
    YELLOW = 1
    GREEN = 2
    BLUE = 3

color = input()

match color:
    case Color.RED:
        print("Real danger!")
    case Color.YELLOW | Color.GREEN:
        print("No danger!")
"""
    )
    check(v.defined_classes, ["Color"])
    check(v.defined_vars, ["RED", "YELLOW", "GREEN", "BLUE", "color"])

    check(v.unused_classes, [])
    check(v.unused_vars, ["BLUE"])
