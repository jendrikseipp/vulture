import pytest

from . import check, v

assert v  # Silence pyflakes.


@pytest.mark.parametrize(
    ("imports", "base"),
    [
        ("from typing import Protocol", "Protocol"),
        ("import typing as t", "t.Protocol"),
        ("from typing_extensions import Protocol as P", "P[T]"),
    ],
)
def test_protocol_stub_parameters(v, imports, base):
    v.scan(f'''\
{imports}
class Port({base}):
    async def lookup(self, *, domain: Input = default) -> None:
        """Look up the domain."""
        ...

    def implemented(self, unused_default):
        return 1

def concrete(domain):
    return 2
''')
    check(v.unused_vars, ["domain", "unused_default"])
    domain, _ = v.unused_vars
    assert (domain.name, domain.first_lineno) == ("domain", 10)
    assert {"Input", "default"} <= v.used_names


def test_protocol_with_positional_and_variadic_parameters(v):
    v.scan("""\
from typing import Protocol
class Logger(Protocol):
    def log(self, message, /, *args, **kwargs): ...
""")
    check(v.unused_vars, [])


def test_other_classes_keep_parameter_checks(v):
    v.scan("""\
from unrelated import Protocol
class Other(Protocol):
    def lookup(self, value): ...
""")
    check(v.unused_vars, ["value"])


@pytest.mark.parametrize(
    "binding",
    [
        "Protocol = OtherBase",
        "from .other import Protocol",
        "from other import *",
        "if enabled:\n    from other import *",
        "if enabled:\n    from other import Base as Protocol",
        "if enabled:\n    class Protocol: pass",
    ],
)
def test_rebinding_protocol_keeps_parameter_checks(v, binding):
    v.scan(f"""\
from typing import Protocol
{binding}
class Other(Protocol):
    def lookup(self, value): ...
""")
    check(v.unused_vars, ["value"])


def test_nested_concrete_class_keeps_parameter_checks(v):
    v.scan("""\
from typing import Protocol
class Port(Protocol):
    def lookup(self, stub_arg): ...
    class Helper:
        def lookup(self, helper_arg): ...
""")
    check(v.unused_vars, ["helper_arg"])


def test_local_rebinding_preserves_module_protocol(v):
    v.scan("""\
from typing import Protocol

def setup():
    from other import Base as Protocol
    return Protocol

class Port(Protocol):
    def lookup(self, stub_arg): ...
""")
    check(v.unused_vars, [])
