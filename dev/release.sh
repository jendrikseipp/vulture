#! /bin/bash

set -exuo pipefail

VERSION="$1"
CHANGES="/tmp/vulture-$VERSION-changes"

cd "$(dirname ${0})/../"

# Check dependencies.
gh --version > /dev/null
tox --version > /dev/null

# Check for uncommitted changes.
set +e
git diff --quiet && git diff --cached --quiet
retcode=$?
set -e
if [[ $retcode != 0 ]]; then
    echo "There are uncommitted changes:"
    git status
    exit 1
fi

# Jujutsu leaves HEAD detached, but pulling and pushing need a branch.
git switch main
git pull

# Check the changelog before publishing anything.
./dev/make-release-notes.py "$VERSION" CHANGELOG.md "$CHANGES"

tox

# Bump version.
sed -i -e "s/__version__ = \".*\"/__version__ = \"$VERSION\"/" vulture/version.py
git commit -am "Update version number to ${VERSION} for release."
git tag -a "v$VERSION" -m "v$VERSION" HEAD

git push
git push --tags

# PyPI release is created via GitHub Actions on tag push.

# Add changelog to GitHub release.
gh release create v"$VERSION" --notes-file="$CHANGES"
