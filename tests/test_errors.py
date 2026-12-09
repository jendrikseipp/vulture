import sys

import pytest

from vulture.utils import ExitCode

from . import call_vulture, v

assert v  # Silence pyflakes.


def test_syntax_error(v):
    v.scan("foo bar")
    assert int(v.report()) == ExitCode.InvalidInput


def test_null_byte(v):
    v.scan("\x00")
    assert int(v.report()) == ExitCode.InvalidInput


DEEP_CODE = "x = " + " + ".join(["1"] * 3000)


def scan_deep_code(v):
    old_limit = sys.getrecursionlimit()
    sys.setrecursionlimit(1000)
    try:
        v.scan(DEEP_CODE, filename="deep.py")
    finally:
        sys.setrecursionlimit(old_limit)


def test_recursion_error(v, capsys):
    scan_deep_code(v)
    assert "deep.py: code is too deeply nested" in capsys.readouterr().err
    assert int(v.report()) == ExitCode.InvalidInput


def test_scan_continues_after_recursion_error(v):
    scan_deep_code(v)
    v.scan("def unused(): pass", filename="other.py")
    assert "unused" in [item.name for item in v.get_unused_code()]
    assert int(v.report()) == ExitCode.InvalidInput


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
