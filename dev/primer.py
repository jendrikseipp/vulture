#! /usr/bin/env python3

"""
Compare the output of two Vulture versions on projects that use Vulture.

Pass two Git revisions of this repository, for example "main HEAD". Print the
differences as Markdown and exit with 1 if the new version crashes.
"""

import argparse
import difflib
import os
import signal
import subprocess
import sys
import tempfile
import tomllib
import venv
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

DIR = Path(__file__).resolve().parent
# Projects exclude names like "cache" and "test", and Vulture matches them
# against absolute paths, so the path must not contain such names.
WORK_DIR = Path(tempfile.gettempdir()) / "vulture-primer"
TIMEOUT = 300


def install_vulture(revision, env_dir):
    venv.create(env_dir, clear=True, symlinks=True, with_pip=True)
    archive = env_dir / "vulture.zip"
    subprocess.run(
        ["git", "archive", "--prefix=vulture/", "-o", archive, revision],
        cwd=DIR.parent,
        check=True,
    )
    pip = [env_dir / "bin" / "pip", "--quiet", "--disable-pip-version-check"]
    subprocess.run([*pip, "install", archive], check=True)


def check_out(project, project_dir):
    url = f"https://github.com/{project['repo']}.git"
    commit = project["commit"]
    git = ["git", "-C", project_dir]
    subprocess.run([*git, "init", "--quiet"], check=True)
    # Reuse commits from earlier runs.
    if subprocess.run(
        [*git, "cat-file", "-e", commit], stderr=subprocess.DEVNULL
    ).returncode:
        subprocess.run(
            [*git, "fetch", "--quiet", "--depth=1", url, commit], check=True
        )
    subprocess.run(
        [*git, "checkout", "--quiet", "--force", commit], check=True
    )


def run_vulture(project, project_dir, env_dir):
    """Return the output and whether Vulture crashed or timed out."""
    path = f"{env_dir / 'bin'}{os.pathsep}{os.environ['PATH']}"
    process = subprocess.Popen(
        project["command"],
        shell=True,
        cwd=project_dir,
        env={**os.environ, "PATH": path, "VIRTUAL_ENV": str(env_dir)},
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
        start_new_session=True,
    )
    try:
        output, _ = process.communicate(timeout=TIMEOUT)
    except subprocess.TimeoutExpired:
        os.killpg(process.pid, signal.SIGKILL)
        output, _ = process.communicate()
        return f"{output}\nTimeout after {TIMEOUT} seconds", True
    crashed = "Traceback (most recent call last)" in output
    return output.replace(str(env_dir), "venv"), crashed


def compare(project):
    """Return the report section and whether the new version crashed."""
    project_dir = WORK_DIR / project["repo"].replace("/", "--")
    project_dir.mkdir(exist_ok=True)
    check_out(project, project_dir)
    with ThreadPoolExecutor() as executor:
        (old, _), (new, crashed) = executor.map(
            lambda name: run_vulture(project, project_dir, WORK_DIR / name),
            ["old", "new"],
        )
    old, new = old.splitlines(), new.splitlines()
    print(
        f"{project['repo']}: {len(old)} -> {len(new)} lines", file=sys.stderr
    )
    if old == new and not crashed:
        return "", False
    # Skip the header and line numbers.
    diff = list(difflib.unified_diff(old, new, n=0, lineterm=""))[2:]
    lines = [line for line in diff if not line.startswith("@@")] or new
    url = f"https://github.com/{project['repo']}/tree/{project['commit']}"
    title = f"### [{project['repo']}]({url}){' crashed' if crashed else ''}"
    return "\n".join([title, "", "```diff", *lines, "```", ""]), crashed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("old", help="Git revision")
    parser.add_argument("new", help="Git revision")
    args = parser.parse_args()

    projects = tomllib.loads((DIR / "primer.toml").read_text())["projects"]
    WORK_DIR.mkdir(exist_ok=True)
    with ThreadPoolExecutor(os.cpu_count()) as executor:
        list(
            executor.map(
                install_vulture,
                [args.old, args.new],
                [WORK_DIR / "old", WORK_DIR / "new"],
            )
        )
        sections, crashed = zip(*executor.map(compare, projects), strict=True)
    changed = [section for section in sections if section]
    print(f"## Output changes in {len(changed)} of {len(projects)} projects\n")
    print("\n".join(changed))
    sys.exit(any(crashed))


if __name__ == "__main__":
    main()
