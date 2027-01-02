# Contributing to Vulture

## Creating and cloning a fork

Fork the Vulture repository on GitHub by clicking the "fork" button on the
top right. Then clone your fork to your local machine:

    $ git clone https://github.com/USERNAME/vulture.git # Use your GitHub username.
    $ cd vulture

## Installation

We recommend using a Python virtual environment to isolate the
installation of vulture.

### Setting up the virtual environment

Create a virtual environment (named `.venv`) with the built-in
[venv](https://docs.python.org/3/library/venv.html) module:

    $ python3 -m venv .venv

Now, whenever you work on the project, activate the corresponding
environment.

  - On **Unix-based** systems, this can be done with:

        $ source .venv/bin/activate

  - And on **Windows** this is done with:

        $ .venv\Scripts\activate

To leave the virtual environment use:

    (.venv)$ deactivate

### Installing vulture

Navigate to your cloned `vulture` directory, and run the following to
install in development mode:

    $ pip install --editable .

### Installing test tools

Vulture uses tox for testing. You can read more about it in the [tox
documentation](https://tox.wiki).

To install `tox`, run:

    $ pip install tox

It's also recommended that you use `pre-commit` to catch style errors
early:

    $ pip install pre-commit
    $ pre-commit install

## Coding standards

### Creating a new branch

To start working on a pull request, create a new branch to work on. You
should never develop on your main branch because your main branch
should always be synchronized with the main repo’s main branch, which
is challenging if it has new commits. Create a branch using:

    $ git checkout -b your-new-branch

#### Naming branches

Branch names should describe the feature/issue that you want to work on,
but at the same time be short.

### Commits

Each commit should be atomic and its message should adequately describe
the change in a clear manner. Use imperative, e.g., "Fix issue12." instead
of "Fixed issue12.". Please make sure that you only fix the issue at hand
or implement the desired new feature instead of making "drive-by" changes
like adding type hints.

### Formatting and linting

Run `pre-commit` using:

    $ pre-commit run --all-files

## Testing

Run all tests and check the type annotations using:

    $ tox

Arguments after `--` are passed to pytest. For example, run a single test
file or only the tests with a given word in their name using:

    $ tox -e py -- tests/test_noqa.py
    $ tox -e py -- -k enum

### Effect on other projects

The "Primer" check of each pull request runs Vulture with and without your
changes on projects that use Vulture. The summary page of the workflow run
shows which reports were added and removed. To run it on your own machine
(needs Git 2.49 or newer), commit your changes and use:

    $ python3 dev/primer.py main HEAD

## Changelog

Describe changes that users notice at the end of the first section of
`CHANGELOG.md`. Add your name and the numbers of the issue and the pull
request:

    * Ignore pytest fixtures with `autouse=True` (Jane Doe, #382, #446).

## Pull requests

### How to send a pull request?

Push your changes to your fork with:

    $ git push --set-upstream origin BRANCHNAME

Then visit your fork on GitHub, change the branch to the one you committed
to, and click the `New Pull Request` button.

### Follow-up

In case your PR needs to be updated (tests fail or reviewer requests some
changes), update it by committing on top of your branch. It is not
necessary to amend your previous commit, since we will usually squash all
commits when merging anyway.

### Feedback

Take reviewer feedback positively. It's unlikely for a PR to be merged on
the first attempt, but don’t worry that’s just how it works. It helps to
keep the code clean.

## Design decisions

We decided against the following changes. Please open an issue first if you
think that we should reconsider one of them.

* Ignore hidden files and directories (might be unexpected, use
  --exclude instead).
* Use Assign instead of Name AST nodes for estimating the size of
  assignments (KISS).
* Only count lines for unused code by storing a function `get_size` in
  Item for computing the size on demand. This is 1.5 times as slow as
  computing no sizes.
* Compute sizes on demand. Storing nodes increases memory usage from
  ~120 MiB to ~580 MiB for tensorflow's Python code.
* Detect unreachable code for `ast.Assert` (`assert False` is common
  idiom for aborting rogue code).
* Detect superfluous expressions like `a <= b`, `42`, `foo and bar`
  occurring outside of a statement (hard to detect if code is
  unneeded).
* Detect that body of `if foo:` is unreachable if foo is only assigned
  "false" values (complicated: e.g., `foo = []; foo.append(1); if
  foo: ...`).
* Use coverage.py to detect false-positives (#109). Workflow too
  complicated.
* Ignore some decorators by default: @app.route, @cli.command.
* Ignore functions in conftest.py files that start with "pytest_".
