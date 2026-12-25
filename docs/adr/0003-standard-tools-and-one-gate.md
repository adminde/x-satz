# 0003. Free standard tools, and one gate decides when a change is done

Date: 2026-11-07

## Status

Accepted

## Context

X-Satz is developed on Windows and runs on Linux as well. Contributors and agents set up the
environment anew, so the setup should rely on tools that every Python installation brings
along and that most Python developers know. `venv` and `pip` ship with Python and install a
project with its optional extras from its metadata. Newer managers add lock files and speed,
but are one more tool to install and learn. Ruff replaces several linters and formatters with
one tool, pytest is the standard test runner, and pre-commit runs checks on commit and push
before code leaves the machine.

The checks live in several places: hooks for files and style, tests for the code and
MuseScore for the engraving. A CI on GitHub has no MuseScore, so a check that exists only
there either leaves the engraving out or claims to cover it. Agents and people need one
command that tells them whether a change is done and which part was not checked. Other
repositories of the maintainer use one local gate with the exit codes 0 for green, 1 for red
and 2 for an environment error. X-Satz is public, so a CI on GitHub costs nothing and shows
contributors the state of a pull request.

## Decision

We will build X-Satz only with free software tools that are standard for Python: a virtual
environment set up with `venv` and `pip`, dependencies declared in the project metadata with
lower bounds and development tools as an extra, no lock file for now, Ruff as the only linter
and formatter, pytest for all tests and pre-commit for the hooks. A tool that is pinned in
more than one place is raised in all of them together. Actions of the CI are pinned to full
commit hashes, and a bot proposes updates of the pins.

We will have one gate, a single command with three stages: the hooks on all files, the tests,
and the rendering of the fixtures with MuseScore: a full score, parts, a group score that
leaves out the top part and still shows its section titles, and practice files. It exits with
0 for green, 1 for red and 2 for an environment error. A stage that cannot run, such as the
rendering without MuseScore, is "not checked", which never counts as green and turns red when
asked to be strict. The push hook runs the gate, and the CI runs the same gate on Linux and
Windows and adds no checks of its own.

We will bring changes into `main` only through pull requests from branches named after their
kind (feature, fix, chore), merged as merge commits while the gate of their newest commit is
green. Nobody commits to `main` directly. Every report of finished work states the result of
every stage, including those that were not checked.

## Consequences

Setting up needs nothing beyond Python and git. One command decides whether a change is done,
the same way on every machine and in the CI, and where MuseScore is missing the gate says so
instead of passing silently.

Without a lock file every installation gets the newest releases that satisfy the bounds, so
breaking releases show up early and two machines may install different versions. A
constraints or lock file can be added without changing the rest of this decision.

The push hook takes longer than a test run, because it starts MuseScore, and it only works
inside the virtual environment. Untracked files block a push until they are committed or
ignored. Hooks can be skipped locally, which the CI catches. The CI stays without MuseScore,
so the local run is the only evidence for the rendering.
