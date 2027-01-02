import io
import sys
from contextlib import nullcontext

import pytest

from vulture import utils
from vulture.core import Vulture
from vulture.utils import ExitCode

from . import call_vulture, check, v

assert v  # Silence pyflakes.


def test_syntax_error(v):
    v.scan("foo bar")
    assert int(v.report()) == ExitCode.InvalidInput


def test_null_byte(v):
    v.scan("\x00")
    assert int(v.report()) == ExitCode.InvalidInput


def test_invalid_unicode(v, capsys):
    v.scan("'\ud800'", filename="surrogate.py")
    assert "surrogate.py: invalid source code" in capsys.readouterr().err
    assert v.report() == ExitCode.InvalidInput


def test_report_to_ascii_terminal(monkeypatch):
    output = io.BytesIO()
    monkeypatch.setattr(
        sys, "stdout", io.TextIOWrapper(output, "ascii", write_through=True)
    )
    v = Vulture()
    v.scan("日本人 = 1")
    assert v.report() == ExitCode.DeadCode
    # The report contains the escaped bytes.
    assert rb"unused variable '\xe6\x97\xa5" in output.getvalue()


@pytest.mark.skipif(
    sys.implementation.name != "cpython",
    reason="Vulture only raises the recursion limit in CPython",
)
def test_deeply_nested_code():
    old_limit = sys.getrecursionlimit()
    # Verbose mode is slow for this code since it dumps all nested nodes.
    v = Vulture()
    v.scan(f"import a, b, c\nprint(a{' + 1' * 2000} + b)")
    check(v.unused_imports, ["c"])
    assert v.report() == ExitCode.DeadCode
    assert sys.getrecursionlimit() == old_limit


def test_deeply_nested_code_with_default_recursion_limit(monkeypatch, capsys):
    monkeypatch.setattr(utils, "deep_recursion", nullcontext)
    v = Vulture()
    v.scan("1" + " + 1" * 2000, filename="deep.py")
    assert "deep.py: code is too deeply nested" in capsys.readouterr().err
    assert v.report() == ExitCode.InvalidInput


# The parser fails with a MemoryError and a RecursionError, respectively.
@pytest.mark.parametrize("code", ["-" * 20_000 + "1", "1" + " + 1" * 200_000])
def test_too_deeply_nested_code(v, capsys, code):
    v.scan(code, filename="deep.py")
    v.scan("def unused(): pass", filename="other.py")
    assert "deep.py: code is too deeply nested" in capsys.readouterr().err
    check(v.unused_funcs, ["unused"])
    assert v.report() == ExitCode.InvalidInput


def test_invalid_input_exit_code_preserved(v):
    v.scan("foo bar")
    v.scan("def unused(): pass")
    assert int(v.report()) == ExitCode.InvalidInput


def test_confidence_range(v):
    v.scan(
        """\
def foo():
    pass
"""
    )
    with pytest.raises(ValueError):
        v.get_unused_code(min_confidence=150)


def test_invalid_cmdline_args():
    assert (
        call_vulture(["vulture/", "--invalid-argument"])
        == ExitCode.InvalidCmdlineArguments
    )
