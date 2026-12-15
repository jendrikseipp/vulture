import glob
import os.path
import subprocess
import sys
from textwrap import dedent

from vulture.utils import ExitCode

from . import REPO, WHITELISTS, call_vulture, v

assert v  # Silence pyflakes.


def test_module_with_explicit_whitelists():
    assert call_vulture(["vulture/", *WHITELISTS]) == ExitCode.NoDeadCode


def test_module_with_implicit_whitelists():
    assert call_vulture(["vulture/"]) == ExitCode.NoDeadCode


def test_module_without_whitelists():
    assert (
        call_vulture(["vulture/", "--exclude", "whitelists"])
        == ExitCode.DeadCode
    )


def test_missing_file():
    assert call_vulture(["missing.py"]) == ExitCode.InvalidInput


def test_tests():
    assert call_vulture(["tests/"]) == ExitCode.NoDeadCode


def test_whitelists_with_python():
    for whitelist in WHITELISTS:
        assert (
            subprocess.call([sys.executable, whitelist], cwd=REPO)
            == ExitCode.NoDeadCode
        )


def test_pyc():
    assert call_vulture(["missing.pyc"]) == 1


def test_sort_by_size():
    assert (
        call_vulture(["vulture/utils.py", "--sort-by-size"])
        == ExitCode.DeadCode
    )


def test_min_confidence():
    assert (
        call_vulture(
            [
                "vulture/core.py",
                "--exclude",
                "whitelists",
                "--min-confidence",
                "100",
            ]
        )
        == ExitCode.NoDeadCode
    )


def test_exclude():
    def get_csv(paths):
        return ",".join(os.path.join("vulture", path) for path in paths)

    def call_vulture_with_excludes(excludes):
        return call_vulture(["vulture/", "--exclude", get_csv(excludes)])

    assert (
        call_vulture_with_excludes(["core.py", "utils.py"])
        == ExitCode.DeadCode
    )
    assert (
        call_vulture_with_excludes(glob.glob("vulture/*.py"))
        == ExitCode.NoDeadCode
    )


def test_make_whitelist():
    assert (
        call_vulture(
            ["vulture/", "--make-whitelist", "--exclude", "whitelists"]
        )
        == ExitCode.DeadCode
    )
    assert (
        call_vulture(["vulture/", "--make-whitelist"]) == ExitCode.NoDeadCode
    )


def test_version():
    assert call_vulture(["--version"]) == ExitCode.NoDeadCode


def test_exclude_empty_pattern(v, tmp_path):
    """An empty exclude pattern must not exclude everything."""
    module = tmp_path / "module.py"
    module.write_text("import os\n")
    v.scavenge([module], exclude=["", "no_match"])
    assert [item.name for item in v.get_unused_code()] == ["os"]


def test_project_entrypoints_are_used(tmp_path):
    pyproject = tmp_path / "pyproject.toml"
    pyproject.write_text(
        dedent(
            """\
            [project]
            name = "demo"
            [project.scripts]
            demo = "module:main"
            [project.gui-scripts]
            demo-gui = "module:gui_main"
            """
        )
    )
    module = tmp_path / "module.py"
    module.write_text(
        dedent(
            """\
            def main():
                pass

            def gui_main():
                pass

            def unused():
                pass
            """
        )
    )
    result = subprocess.run(
        [
            sys.executable,
            "-m",
            "vulture",
            str(module),
            "--config",
            str(pyproject),
        ],
        cwd=REPO,
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == ExitCode.DeadCode
    assert "'main'" not in result.stdout
    assert "'gui_main'" not in result.stdout
    assert "'unused'" in result.stdout
