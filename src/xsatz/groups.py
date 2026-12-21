"""Groups of parts that are set together as a group score and played together as a group mix.

A group is configured once and serves three purposes: ``xsatz parts`` engraves its score,
``xsatz audio`` mixes its parts louder than the rest, and the distribution gives its files to
the sections that play one of its parts (ADR 0012).
"""

from __future__ import annotations

import fnmatch
from dataclasses import dataclass


@dataclass
class Group:
    """Parts that are set together as a group score and played together as a group mix."""

    name: str
    # Patterns on the part names, as fnmatch writes them, without regard to case.
    parts: list[str]

    def holds(self, part: str) -> bool:
        return matches(part, self.parts)


def matches(name: str, patterns: list[str]) -> bool:
    return any(fnmatch.fnmatchcase(name.casefold(), pattern.casefold()) for pattern in patterns)


def members(groups: list[Group], parts: list[str]) -> list[tuple[Group, list[int]]]:
    """The groups that get files of their own in a piece with ``parts``, with their parts.

    The parts are given by their index in ``parts``. A group gets files only when it holds
    at least two parts of the piece and not all of them: the files of a single part are its
    part and practice file, and those of all parts are the full score and the band. Raises
    ValueError for a group that has the name of a part, because their files would carry the
    same name.
    """
    names = {part.casefold() for part in parts}
    found = []
    for group in groups:
        if group.name.casefold() in names:
            raise ValueError(f"the group {group.name!r} has the name of a part of the piece")
        held = [index for index, part in enumerate(parts) if group.holds(part)]
        if 2 <= len(held) < len(parts):
            found.append((group, held))
    return found
