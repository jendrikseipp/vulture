import ast

import pytest

from . import check_multiple_unreachable, check_unreachable, v

assert v  # Silence pyflakes


def test_return_assignment(v):
    v.scan(
        """\
def foo():
    print("Hello World")
    return
    a = 1
"""
    )
    check_unreachable(v, 4, 1, "return")


def test_return_multiline_return_statements(v):
    v.scan(
        """\
def foo():
    print("Something")
    return (something,
            that,
            spans,
            over,
            multiple,
            lines)
    print("Hello World")
"""
    )
    check_unreachable(v, 9, 1, "return")


def test_return_multiple_return_statements(v):
    v.scan(
        """\
def foo():
    return something
    return None
    return (some, statement)
"""
    )
    check_unreachable(v, 3, 2, "return")


def test_unreachable_yield_after_return_is_kept(v):
    # A yield in unreachable code turns the function into a generator, so
    # removing it would change the semantics; it must not be reported (#422).
    v.scan(
        """\
async def foo():
    return
    yield
"""
    )
    assert v.unreachable_code == []


def test_unsatisfiable_if_with_yield_is_kept(v):
    v.scan(
        """\
async def foo():
    if False:
        yield
"""
    )
    assert v.unreachable_code == []


def test_unreachable_yield_nested_in_loop_is_kept(v):
    v.scan(
        """\
def foo():
    return
    for x in y:
        yield x
"""
    )
    assert v.unreachable_code == []


def test_unreachable_without_yield_is_still_reported(v):
    v.scan(
        """\
def foo():
    return
    print("dead")
"""
    )
    check_unreachable(v, 3, 1, "return")


def test_unreachable_yield_in_nested_function_is_reported(v):
    # The yield belongs to the nested function, not the unreachable outer code.
    v.scan(
        """\
def foo():
    return

    def bar():
        yield
"""
    )
    check_unreachable(v, 4, 2, "return")


def test_unreachable_yield_in_ternary_is_kept(v):
    v.scan(
        """\
def foo():
    x = (yield) if False else 1
    return x
"""
    )
    assert v.unreachable_code == []


def test_multiple_unreachable_yields_are_kept(v):
    v.scan(
        """\
def foo():
    if False:
        yield 1
    return
    yield 2
"""
    )
    assert v.unreachable_code == []


def test_unreachable_yield_is_reported_if_function_stays_generator(v):
    v.scan(
        """\
def foo():
    yield 1
    return
    yield 2
"""
    )
    check_unreachable(v, 4, 1, "return")


def test_reachable_yield_in_nested_function_does_not_count(v):
    v.scan(
        """\
def foo():
    if False:
        yield 1

    def bar():
        yield 2
        return
        yield 3

    return bar
"""
    )
    check_unreachable(v, 8, 1, "return")


def test_return_pass(v):
    v.scan(
        """\
def foo():
    return
    pass
    return something
"""
    )
    check_unreachable(v, 3, 2, "return")


def test_return_multiline_return(v):
    v.scan(
        """
def foo():
    return \
        "Hello"
    print("Unreachable code")
"""
    )
    check_unreachable(v, 4, 1, "return")


def test_return_recursive_functions(v):
    v.scan(
        """\
def foo(a):
    if a == 1:
        return 1
    else:
        return foo(a - 1)
        print("This line is never executed")
"""
    )
    check_unreachable(v, 6, 1, "return")


def test_return_semicolon(v):
    v.scan(
        """\
def foo():
    return; a = 1
"""
    )
    check_unreachable(v, 2, 1, "return")


def test_return_list(v):
    v.scan(
        """\
def foo(a):
    return
    a[1:2]
"""
    )
    check_unreachable(v, 3, 1, "return")


def test_return_continue(v):
    v.scan(
        """\
def foo():
    if foo():
        return True
        continue
    else:
        return False
"""
    )
    check_unreachable(v, 4, 1, "return")


def test_return_function_definition(v):
    v.scan(
        """\
def foo():
    return True
    def bar():
        return False
"""
    )
    check_unreachable(v, 3, 2, "return")


def test_raise_global(v):
    v.scan(
        """\
raise ValueError
a = 1
"""
    )
    check_unreachable(v, 2, 1, "raise")


def test_raise_assignment(v):
    v.scan(
        """\
def foo():
    raise ValueError
    li = []
"""
    )
    check_unreachable(v, 3, 1, "raise")


def test_multiple_raise_statements(v):
    v.scan(
        """\
def foo():
    a = 1
    raise
    raise KeyError
    # a comment
    b = 2
    raise CustomDefinedError
"""
    )
    check_unreachable(v, 4, 4, "raise")


def test_return_with_raise(v):
    v.scan(
        """\
def foo():
    a = 1
    return
    raise ValueError
    return
"""
    )
    check_unreachable(v, 4, 2, "return")


def test_return_comment_and_code(v):
    v.scan(
        """\
def foo():
    return
    # This is a comment
    print("Hello World")
"""
    )
    check_unreachable(v, 4, 1, "return")


def test_raise_with_return(v):
    v.scan(
        """\
def foo():
    a = 1
    raise
    return a
"""
    )
    check_unreachable(v, 4, 1, "raise")


def test_raise_error_message(v):
    v.scan(
        """\
def foo():
    raise SomeError("There is a problem")
    print("I am unreachable")
"""
    )
    check_unreachable(v, 3, 1, "raise")


def test_raise_try_except(v):
    v.scan(
        """\
def foo():
    try:
        a = 1
        raise
    except IOError as e:
        print("We have some problem.")
        raise
        print(":-(")
"""
    )
    check_unreachable(v, 8, 1, "raise")


def test_raise_with_comment_and_code(v):
    v.scan(
        """\
def foo():
    raise
    # This is a comment
    print("Something")
    return None
"""
    )
    check_unreachable(v, 4, 2, "raise")


def test_continue_basic(v):
    v.scan(
        """\
def foo():
    if bar():
        a = 1
    else:
        continue
        a = 2
"""
    )
    check_unreachable(v, 6, 1, "continue")


def test_continue_one_liner(v):
    v.scan(
        """\
def foo():
    for i in range(1, 10):
        if i == 5: continue
        print(1 / i)
"""
    )
    assert v.unreachable_code == []


def test_continue_nested_loops(v):
    v.scan(
        """\
def foo():
    a = 0
    if something():
        foo()
        if bar():
            a = 2
            continue
            # This is unreachable
            a = 1
        elif a == 1:
            pass
        else:
            a = 3
            continue
    else:
        continue
"""
    )
    check_unreachable(v, 9, 1, "continue")


def test_continue_with_comment_and_code(v):
    v.scan(
        """\
def foo():
    if bar1():
        bar2()
    else:
        a = 1
        continue
        # Just a comment
        raise ValueError
"""
    )
    check_unreachable(v, 8, 1, "continue")


def test_break_basic(v):
    v.scan(
        """\
def foo():
    for i in range(123):
        break
        # A comment
        return
        dead = 1
"""
    )
    check_unreachable(v, 5, 2, "break")


def test_break_one_liner(v):
    v.scan(
        """\
def foo():
    for i in range(10):
        if i == 3: break
        print(i)
"""
    )
    assert v.unreachable_code == []


def test_break_with_comment_and_code(v):
    v.scan(
        """\
while True:
    break
    # some comment
    print("Hello")
"""
    )
    check_unreachable(v, 4, 1, "break")


def test_if_false(v):
    v.scan(
        """\
if False:
    pass
"""
    )
    check_unreachable(v, 1, 2, "if")


def test_elif_false(v):
    v.scan(
        """\
if bar():
    pass
elif False:
    print("Unreachable")
"""
    )
    check_unreachable(v, 3, 2, "if")


def test_nested_if_statements_false(v):
    v.scan(
        """\
if foo():
    if bar():
        pass
    elif False:
        print("Unreachable")
        pass
    elif something():
        print("Reachable")
    else:
        pass
else:
    pass
"""
    )
    check_unreachable(v, 4, 3, "if")


def test_if_false_same_line(v):
    v.scan(
        """\
if False: a = 1
else: c = 3
"""
    )
    check_unreachable(v, 1, 1, "if")


def test_if_true(v):
    v.scan(
        """\
if True:
    a = 1
    b = 2
else:
    c = 3
    d = 3
"""
    )
    # For simplicity, we don't report the "else" line as dead code.
    check_unreachable(v, 5, 2, "else")


def test_if_true_same_line(v):
    v.scan(
        """\
if True:
    a = 1
    b = 2
else: c = 3
d = 3
"""
    )
    check_unreachable(v, 4, 1, "else")


def test_nested_if_statements_true(v):
    v.scan(
        """\
if foo():
    if bar():
        pass
    elif True:
        if something():
            pass
        else:
            pass
    elif something_else():
        print("foo")
    else:
        print("bar")
else:
    pass
"""
    )
    check_unreachable(v, 9, 4, "else")


def test_redundant_if(v):
    v.scan(
        """\
if [5]:
    pass
"""
    )
    print(v.unreachable_code[0].size)
    check_unreachable(v, 1, 2, "if")


def test_if_exp_true(v):
    v.scan("foo if True else bar")
    check_unreachable(v, 1, 1, "ternary")


def test_if_exp_false(v):
    v.scan("foo if False else bar")
    check_unreachable(v, 1, 1, "ternary")


def test_if_true_return(v):
    v.scan(
        """\
def foo(a):
    if True:
        return 0
    print(":-(")
"""
    )
    check_multiple_unreachable(v, [(2, 2, "if"), (4, 1, "if")])


def test_if_true_return_else(v):
    v.scan(
        """\
def foo(a):
    if True:
        return 0
    else:
        return 1
    print(":-(")
"""
    )
    check_multiple_unreachable(v, [(5, 1, "else"), (6, 1, "if")])


def test_if_some_branches_return(v):
    v.scan(
        """\
def foo(a):
    if a == 0:
        return 0
    elif a == 1:
        pass
    else:
        return 2
    print(":-(")
"""
    )
    assert v.unreachable_code == []


def test_if_all_branches_return(v):
    v.scan(
        """\
def foo(a):
    if a == 0:
        return 0
    elif a == 1:
        return 1
    else:
        return 2
    print(":-(")
"""
    )
    check_unreachable(v, 8, 1, "if")


def test_if_all_branches_return_nested(v):
    v.scan(
        """\
def foo(a, b):
    if a:
        if b:
            return 1
        return 2
    else:
        return 3
    print(":-(")
"""
    )
    check_unreachable(v, 8, 1, "if")


def test_if_all_branches_return_or_raise(v):
    v.scan(
        """\
def foo(a):
    if a == 0:
        return 0
    else:
        raise Exception()
    print(":-(")
"""
    )
    check_unreachable(v, 6, 1, "if")


def test_try_fall_through(v):
    v.scan(
        """\
def foo():
    try:
        pass
    except IndexError as e:
        raise e
    print(":-(")
"""
    )
    assert v.unreachable_code == []


def test_try_some_branches_raise(v):
    v.scan(
        """\
def foo(e):
    try:
        raise e
    except IndexError as e:
        pass
    except Exception as e:
        raise e
    print(":-(")
"""
    )
    assert v.unreachable_code == []


def test_try_all_branches_return_or_raise(v):
    v.scan(
        """\
def foo():
    try:
        return 2
    except IndexError as e:
        raise e
    except Exception as e:
        raise e
    print(":-(")
"""
    )
    check_unreachable(v, 8, 1, "try")


def test_try_nested_no_fall_through(v):
    v.scan(
        """\
def foo(a):
    try:
        raise a
    except:
        try:
            return
        except Exception as e:
            raise e
    print(":-(")
"""
    )
    check_unreachable(v, 9, 1, "try")


def test_try_reachable_else(v):
    v.scan(
        """\
def foo():
    try:
        print(":-)")
    except:
        return 1
    else:
        print(":-(")
"""
    )
    assert v.unreachable_code == []


def test_try_unreachable_else(v):
    v.scan(
        """\
def foo():
    try:
        raise Exception()
    except Exception as e:
        return 1
    else:
        print(":-(")
"""
    )
    check_unreachable(v, 7, 1, "else")


def test_with_fall_through(v):
    v.scan(
        """\
def foo(a):
    with a():
        raise Exception()
    print(":-(")
"""
    )
    assert v.unreachable_code == []


def test_async_with_fall_through(v):
    v.scan(
        """\
async def foo(a):
    async with a():
        raise Exception()
    print(":-(")
"""
    )
    assert v.unreachable_code == []


def test_for_fall_through(v):
    v.scan(
        """\
def foo(a):
    for i in a:
        raise Exception()
    print(":-(")
"""
    )
    assert v.unreachable_code == []


def test_async_for_fall_through(v):
    v.scan(
        """\
async def foo(a):
    async for i in a:
        raise Exception()
    print(":-(")
"""
    )
    assert v.unreachable_code == []


def test_while_false(v):
    v.scan(
        """\
while False:
    pass
"""
    )
    check_unreachable(v, 1, 2, "while")


def test_while_nested(v):
    v.scan(
        """\
while True:
    while False:
        pass
"""
    )
    check_unreachable(v, 2, 2, "while")


def test_while_true_else(v):
    v.scan(
        """\
while True:
    print("I won't stop")
else:
    print("I won't run")
"""
    )
    check_unreachable(v, 4, 1, "else")


def test_while_true_no_fall_through(v):
    v.scan(
        """\
while True:
    raise Exception()
print(":-(")
"""
    )
    check_unreachable(v, 3, 1, "while")


def test_while_true_with_function(v):
    v.scan(
        """\
while True:
    def foo():
        for x in y:
            break
print(":-(")
"""
    )
    check_unreachable(v, 5, 1, "while")


def test_while_true_no_fall_through_nested(v):
    v.scan(
        """\
while True:
    if a > 3:
        raise Exception()
    else:
        pass
print(":-(")
"""
    )
    check_unreachable(v, 6, 1, "while")


def test_while_true_no_fall_through_nested_loops(v):
    v.scan(
        """\
while True:
    for _ in range(3):
        break
    while False:
        break
print(":-(")
"""
    )
    check_multiple_unreachable(v, [(4, 2, "while"), (6, 1, "while")])


def test_while_true_fall_through(v):
    v.scan(
        """\
while True:
    break
print(":-)")
"""
    )
    assert v.unreachable_code == []


def test_while_true_fall_through_nested(v):
    v.scan(
        """\
while True:
    if a > 3:
        raise Exception()
    else:
        break
print(":-(")
"""
    )
    assert v.unreachable_code == []


def test_while_fall_through(v):
    v.scan(
        """\
def foo(a):
    while a > 0:
        return 1
    print(":-)")
"""
    )
    assert v.unreachable_code == []


def test_while_true_fall_through_break_before_for_loop(v):
    """Regression: a for-loop after an if-break in a while body must not
    suppress the break-detection, causing a false-positive unreachable report
    for code that follows the while loop."""
    v.scan(
        """\
def foo():
    while True:
        if condition:
            break
        for item in items:
            process(item)
    return "reachable"
"""
    )
    assert v.unreachable_code == []


def test_while_true_fall_through_for_loop_before_break(v):
    """Regression: a for-loop before an if-break, followed by another for-loop,
    must not suppress break-detection (GitHub issue #412).
    Structure: while True: for→if-break→for, then code after the loop."""
    v.scan(
        """\
def foo():
    while True:
        for i in items:
            process(i)
        if condition:
            break
        for j in others:
            finalize(j)
    return "reachable"
"""
    )
    assert v.unreachable_code == []


def test_while_true_fall_through_break_in_nested_for_else(v):
    """A break in the else block of a nested loop exits the while loop."""
    v.scan(
        """\
def foo(items):
    while True:
        for item in items:
            if item:
                return item
        else:
            break
    return "reachable"
"""
    )
    assert v.unreachable_code == []


def test_while_true_fall_through_break_in_nested_while_else(v):
    v.scan(
        """\
def foo(a):
    while True:
        while a():
            pass
        else:
            if a():
                break
    return "reachable"
"""
    )
    assert v.unreachable_code == []


def test_while_true_no_fall_through_break_in_nested_loop(v):
    v.scan(
        """\
def foo(items):
    while True:
        for item in items:
            break
        else:
            return
    return "unreachable"
"""
    )
    check_unreachable(v, 7, 1, "while")


def test_handled_node_type_without_branch(v):
    v.reachability._handled_node_types.add(ast.Pass)
    with pytest.raises(AssertionError, match="Pass"):
        v.scan("pass\n")
