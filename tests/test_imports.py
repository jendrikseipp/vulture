import pytest

from . import check, v

assert v  # Silence pyflakes.


def test_import_star(v):
    v.scan(
        """\
from a import *
from a.b import *
"""
    )
    check(v.defined_imports, [])
    check(v.unused_imports, [])


def test_import_from_future(v):
    v.scan("""from __future__ import division""")
    check(v.defined_imports, [])
    check(v.unused_imports, [])


def test_double_import(v):
    v.scan(
        """\
import foo as bar
import foo
"""
    )
    check(v.defined_imports, ["bar", "foo"])
    # Once the bar import is removed, the foo import will be detected.
    check(v.unused_imports, ["bar"])


def test_attribute_access(v):
    v.scan(
        """\
# foo.py
class Foo:
    pass

# bar.py
from foo import Foo

# main.py
import bar
bar.Foo
"""
    )
    check(v.defined_imports, ["Foo", "bar"])
    check(v.unused_imports, [])


def test_unused_import_with_bundled_whitelist(v, tmp_path):
    module = tmp_path / "module.py"
    module.write_text("import sys\n")
    v.scavenge([module])
    assert [item.name for item in v.unused_imports] == ["sys"]


def test_used_import_with_bundled_whitelist(v, tmp_path):
    module = tmp_path / "module.py"
    module.write_text("import sys\n\nsys.stderr\n")
    v.scavenge([module])
    assert v.unused_imports == []


def test_bundled_whitelist_attributes_still_work(v, tmp_path):
    module = tmp_path / "module.py"
    module.write_text("import sys\n\nself.stderr = 1\n")
    v.scavenge([module])
    assert [item.name for item in v.unused_imports] == ["sys"]
    assert v.unused_attrs == []


def test_bundled_whitelist_does_not_hide_unused_import(v, tmp_path):
    module = tmp_path / "module.py"
    module.write_text("import ctypes\nfrom ctypes import _CFuncPtr\n")
    v.scavenge([module])
    assert sorted(item.name for item in v.unused_imports) == [
        "_CFuncPtr",
        "ctypes",
    ]


def test_bundled_whitelist_does_not_hide_unused_from_import(v, tmp_path):
    module = tmp_path / "module.py"
    module.write_text(
        """\
import threading
from threading import Thread

threading.active_count()
"""
    )
    v.scavenge([module])
    check(v.unused_imports, ["Thread"])


def test_nested_import(v):
    v.scan(
        """\
import os.path
os.path.expanduser("~")
"""
    )
    check(v.defined_imports, ["os"])
    check(v.used_names, ["os", "path", "expanduser"])
    check(v.unused_funcs, [])
    check(v.unused_imports, [])
    check(v.unused_vars, [])


definitions = """\
class A(object):
    pass
class B(object):
    pass
def C():
    pass
D = 42
"""

imports = """\
from any_module import A
import B, C
import D
"""

aliased_imports = """\
from any_module import A as AliasA
import B as AliasB, C as AliasC
import D as AliasD
"""

uses = """\
A()
B()
C()
D()
"""

aliased_uses = """\
AliasA()
AliasB()
AliasC()
AliasD()
"""


def test_definitions(v):
    v.scan(definitions)
    check(v.defined_classes, ["A", "B"])
    check(v.defined_funcs, ["C"])
    check(v.defined_imports, [])
    check(v.defined_vars, ["D"])
    check(v.used_names, [])
    check(v.unused_classes, ["A", "B"])
    check(v.unused_funcs, ["C"])
    check(v.unused_imports, [])
    check(v.unused_vars, ["D"])


def test_use_original(v):
    v.scan(definitions + uses)
    check(v.defined_classes, ["A", "B"])
    check(v.defined_funcs, ["C"])
    check(v.defined_imports, [])
    check(v.defined_vars, ["D"])
    check(v.used_names, ["A", "B", "C", "D"])
    check(v.unused_funcs, [])
    check(v.unused_classes, [])
    check(v.unused_imports, [])
    check(v.unused_vars, [])


def test_import_original(v):
    v.scan(definitions + imports)
    check(v.defined_classes, ["A", "B"])
    check(v.defined_funcs, ["C"])
    check(v.defined_imports, ["A", "B", "C", "D"])
    check(v.defined_vars, ["D"])
    check(v.used_names, [])
    check(v.unused_classes, ["A", "B"])
    check(v.unused_funcs, ["C"])
    check(v.unused_imports, ["A", "B", "C", "D"])
    check(v.unused_vars, ["D"])


def test_import_original_use_original(v):
    v.scan(definitions + imports + uses)
    check(v.defined_classes, ["A", "B"])
    check(v.defined_funcs, ["C"])
    check(v.defined_imports, ["A", "B", "C", "D"])
    check(v.defined_vars, ["D"])
    check(v.used_names, ["A", "B", "C", "D"])
    check(v.unused_classes, [])
    check(v.unused_funcs, [])
    check(v.unused_imports, [])
    check(v.unused_vars, [])


def test_import_original_use_alias(v):
    v.scan(definitions + imports + aliased_uses)
    check(v.defined_classes, ["A", "B"])
    check(v.defined_funcs, ["C"])
    check(v.defined_imports, ["A", "B", "C", "D"])
    check(v.defined_vars, ["D"])
    check(v.used_names, ["AliasA", "AliasB", "AliasC", "AliasD"])
    check(v.unused_classes, ["A", "B"])
    check(v.unused_funcs, ["C"])
    check(v.unused_imports, ["A", "B", "C", "D"])
    check(v.unused_vars, ["D"])


def test_import_alias(v):
    v.scan(definitions + aliased_imports)
    check(v.defined_classes, ["A", "B"])
    check(v.defined_funcs, ["C"])
    check(v.defined_imports, ["AliasA", "AliasB", "AliasC", "AliasD"])
    check(v.defined_vars, ["D"])
    check(v.used_names, ["A", "B", "C", "D"])
    check(v.unused_classes, [])
    check(v.unused_funcs, [])
    check(v.unused_imports, ["AliasA", "AliasB", "AliasC", "AliasD"])
    check(v.unused_vars, [])


def test_import_alias_use_original(v):
    v.scan(definitions + aliased_imports + uses)
    check(v.defined_classes, ["A", "B"])
    check(v.defined_funcs, ["C"])
    check(v.defined_imports, ["AliasA", "AliasB", "AliasC", "AliasD"])
    check(v.defined_vars, ["D"])
    check(v.used_names, ["A", "B", "C", "D"])
    check(v.unused_classes, [])
    check(v.unused_funcs, [])
    check(v.unused_imports, ["AliasA", "AliasB", "AliasC", "AliasD"])
    check(v.unused_vars, [])


def test_import_alias_use_alias(v):
    v.scan(definitions + aliased_imports + aliased_uses)
    check(v.defined_classes, ["A", "B"])
    check(v.defined_funcs, ["C"])
    check(v.defined_imports, ["AliasA", "AliasB", "AliasC", "AliasD"])
    check(v.defined_vars, ["D"])
    check(
        v.used_names,
        ["A", "B", "C", "D", "AliasA", "AliasB", "AliasC", "AliasD"],
    )
    check(v.unused_classes, [])
    check(v.unused_funcs, [])
    check(v.unused_imports, [])
    check(v.unused_vars, [])


def test_import_with__all__(v):
    v.scan(
        """\
# define.py
class Foo:
    pass

class Bar:
    pass

# main.py
from define import Foo, Bar

__all__ = ["Foo"]

"""
    )
    check(v.defined_imports, ["Foo", "Bar"])
    check(v.unused_imports, ["Bar"])


def test_import_with__all__normal_reference(v):
    v.scan(
        """\
# define.py
class Foo:
    pass

class Bar:
    pass

# main.py
from define import Foo, Bar

__all__ = [Foo]

"""
    )
    check(v.defined_imports, ["Foo", "Bar"])
    check(v.unused_imports, ["Bar"])


def test_import_with__all__string(v):
    v.scan(
        """\
# define.py
class Foo:
    pass

class Bar:
    pass

# main.py
from define import Foo, Bar

__all__ = "Foo"

"""
    )
    check(v.defined_imports, ["Foo", "Bar"])
    # __all__ is not a list or tuple, so Foo is unused.
    check(v.unused_imports, ["Foo", "Bar"])


def test_import_with__all__assign_other_module(v):
    v.scan(
        """\
# define.py
class Foo:
    pass

class Bar:
    pass

# main.py
import define
from define import Foo, Bar

define.__all__ = ["Foo"]

"""
    )
    check(v.defined_imports, ["define", "Foo", "Bar"])
    # Only assignments to __all__ of the current module are covered.
    check(v.unused_imports, ["Foo", "Bar"])


def test_import_with__all__augmented_assign(v):
    v.scan(
        """\
from define import Foo, Bar

__all__ = []
__all__ += ["Foo"]
"""
    )
    check(v.defined_imports, ["Foo", "Bar"])
    # Foo is exported via ``__all__ += [...]``, so only Bar is unused.
    check(v.unused_imports, ["Bar"])


def test_import_with__all__augmented_assign_tuple(v):
    v.scan(
        """\
from define import Foo, Bar

__all__ = []
__all__ += ("Foo",)
"""
    )
    check(v.unused_imports, ["Bar"])


def test_import_with__all__annotated_assign(v):
    v.scan(
        """\
from define import Foo, Bar

__all__: list = ["Foo"]
"""
    )
    check(v.defined_imports, ["Foo", "Bar"])
    # Foo is exported via an annotated assignment, so only Bar is unused.
    check(v.unused_imports, ["Bar"])


def test_import_with__all__assign_then_augmented(v):
    v.scan(
        """\
from define import Foo, Bar

__all__ = ["Foo"]
__all__ += ["Bar"]
"""
    )
    # Both names are exported, one via ``=`` and one via ``+=``.
    check(v.unused_imports, [])


def test_import_with__all__augmented_assign_string(v):
    v.scan(
        """\
from define import Foo, Bar

__all__ = []
__all__ += "Foo"
"""
    )
    # ``+=`` with a string is not a list/tuple of names, so Foo stays unused
    # (consistent with ``__all__ = "Foo"``).
    check(v.unused_imports, ["Foo", "Bar"])


def test_import_with__all__annotation_without_value(v):
    v.scan(
        """\
from define import Foo

__all__: list
"""
    )
    # A bare annotation has no value to inspect and must not crash.
    check(v.unused_imports, ["Foo"])


def test_import_with__all__concatenation(v):
    v.scan(
        """\
import submodule
from define import Foo, Bar, Baz

__all__ = ["Foo"] + submodule.__all__ + ["Bar"]
"""
    )
    check(v.unused_imports, ["Baz"])


def test_import_with__all__extend_and_append(v):
    v.scan(
        """\
from define import Foo, Bar, Baz

__all__ = []
__all__.extend(["Foo"])
__all__.append("Bar")
"""
    )
    check(v.unused_imports, ["Baz"])


def test_import_with__all__concatenation_in_other_statements(v):
    v.scan(
        """\
import submodule
from define import Foo, Bar, Baz, Qux

__all__: tuple = ("Foo",) + submodule.__all__
__all__ += submodule.__all__ + ("Bar",)
__all__.extend(["Baz"] + submodule.__all__)
"""
    )
    check(v.unused_imports, ["Qux"])


def test_import_with__all__extend_and_append_unknown_values(v):
    v.scan(
        """\
from define import Foo, Bar

name = "Foo"
__all__ = []
__all__.append(name)
__all__.extend([x for x in dir() if x != "Bar"])
"""
    )
    # Only string literals in lists and tuples are covered.
    check(v.unused_imports, ["Foo", "Bar"])


def test_import_with__all__extend_other_module(v):
    v.scan(
        """\
import define
from define import Foo, Bar

define.__all__.extend(["Foo"])
define.__all__.append("Bar")
"""
    )
    # Only changes to __all__ of the current module are covered.
    check(v.unused_imports, ["Foo", "Bar"])


def test_ignore_init_py_files(v):
    v.scan(
        """\
import bar
from foo import *
from zoo import zebra

unused_var = 'monty'
""",
        filename="nested/project/__init__.py",
    )
    check(v.unused_imports, [])
    check(v.unused_vars, ["unused_var"])


@pytest.mark.parametrize(
    "import_statement, base_class, unused_methods",
    [
        ("from unittest import TestCase", "TestCase", []),
        ("import unittest as ut", "ut.TestCase", []),
        ("import unittest  # noqa", "unittest.TestCase", []),
        ("from .unittest import TestCase", "TestCase", ["setUp"]),
    ],
)
def test_whitelist_for_imported_module(
    v, tmp_path, import_statement, base_class, unused_methods
):
    module = tmp_path / "module.py"
    module.write_text(
        f"""\
{import_statement}

class Foo({base_class}):
    def setUp(self):
        pass

Foo
"""
    )
    v.scavenge([module])
    check(v.unused_methods, unused_methods)


def test_whitelist_for_from_import_does_not_hide_unused_import(v, tmp_path):
    module = tmp_path / "module.py"
    module.write_text("from unittest.mock import Mock\n")
    v.scavenge([module])
    check(v.unused_imports, ["Mock"])
