"""Archive of a piece, the counterpart of its distribution to the sections (ADR 0011).

The folder of a piece among the current pieces holds everything of the piece, so it is the
one thing that goes into the archive. The copies that a distribution wrote into the
sections are deleted, so that the archive holds every file once. A copy is deleted only
when it is shown to be a current copy of a file of the piece, compared as a distribution
compares it, and any other file of the piece in a section is a problem that stops the
whole archive.

Reading the folders and planning are kept apart: ``survey`` reads, ``plan`` decides from
what was read and touches nothing, ``execute`` carries out a plan on the local file system.
Another program can take the operations of a plan and carry them out elsewhere.
"""

from __future__ import annotations

import os
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from xsatz import distribute
from xsatz.distribute import REPLACED, UNCHANGED, DistributeSettings

# Delete a file, remove a folder that is empty by then, move the folder of the piece.
DELETE, REMOVE, MOVE = "delete", "remove", "move"


@dataclass
class Copied:
    """A file that a distribution of the piece writes into a section, and its status."""

    section: str
    path: Path
    # NEW when the file is not there, UNCHANGED when it is a current copy, REPLACED when it
    # differs from what the distribution would write.
    status: str


@dataclass
class Found:
    """A file of the piece in a section."""

    section: str
    path: Path


@dataclass
class Survey:
    """What an archive of a piece needs to know of the folders, read in one place."""

    piece: str
    folder: Path
    archive: Path
    archive_exists: bool = False
    target_exists: bool = False
    # The archive lies in the folder of the piece and could not take it.
    archive_inside: bool = False
    copies: list[Copied] = field(default_factory=list)
    # The PDFs, MP3s, MIDIs and videos of the piece in the sections and below, and every
    # file in the folder of the piece in a section that is not flat.
    files: list[Found] = field(default_factory=list)
    # The folder of the piece in every section that is not flat, with the folders inside.
    folders: list[Found] = field(default_factory=list)
    # The problems and notes of the distribution of the piece, as it is now.
    problems: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def target(self) -> Path:
        return self.archive / self.folder.name


@dataclass
class Operation:
    action: str
    # The folder of the piece for a move, None for a delete or a removal.
    source: Path | None
    target: Path
    section: str = ""


@dataclass
class ArchivePlan:
    piece: str
    operations: list[Operation] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems


def survey(folder: str | Path, archive: str | Path, settings: DistributeSettings) -> Survey:
    """Read what an archive of the piece in ``folder`` into ``archive`` needs to know.

    The piece and its files are found as ``xsatz distribute`` finds them in the folder, and
    the distribution of these files is planned with the copies compared, MP3s with their
    tags, so that a copy counts as current exactly when a distribution would leave it
    untouched.
    """
    folder, archive = Path(folder), Path(archive)
    result = Survey("", folder, archive)
    result.archive_exists = archive.is_dir()
    result.target_exists = result.target.exists()
    result.archive_inside = archive.resolve().is_relative_to(folder.resolve())
    if not folder.is_dir():
        result.problems.append(f"{folder} is no folder")
        return result
    found = distribute.collect([folder], settings)
    result.piece = found.piece
    result.problems += found.problems
    if not found.piece:
        return result
    planned = distribute.plan(
        found.piece, found.outputs, found.parts, settings, musicxml=found.musicxml
    )
    result.problems += planned.problems
    result.notes = planned.notes
    result.copies = [Copied(copy.section, copy.target, copy.status) for copy in planned.copies]
    for section in settings.sections:
        if not section.folder.is_dir():
            continue
        below = distribute.files_below(section.folder)
        files = {path for path in below if distribute.of_piece(path, section.folder, found.piece)}
        own = section.folder / found.piece
        if not section.flat and own.is_dir():
            for top, _, names in os.walk(own):
                result.folders.append(Found(section.name, Path(top)))
                files |= {Path(top) / name for name in names}
        result.files += [Found(section.name, path) for path in sorted(files)]
    return result


def plan(surveyed: Survey) -> ArchivePlan:
    """Check the archive of a surveyed piece and plan its operations, in their order.

    The current copies in the sections are deleted first, then the folders of the piece in
    the sections that are not flat, which are empty by then, deepest first, and last the
    folder of the piece is moved into the archive. A run that stops halfway can be repeated,
    because a deleted copy counts as one that is not there. The distribution of the piece
    has to be free of problems, as ``xsatz check`` shows it, before the copies are compared.
    Without problems a plan always ends with the move.
    """
    result = ArchivePlan(surveyed.piece or surveyed.folder.name, notes=list(surveyed.notes))
    problems = result.problems
    problems += surveyed.problems
    if not surveyed.archive_exists:
        problems.append(f"the archive {surveyed.archive} does not exist")
    elif surveyed.archive_inside:
        problems.append(f"the archive {surveyed.archive} lies in {surveyed.folder}")
    elif surveyed.target_exists:
        problems.append(f"{surveyed.target} exists already, the archive keeps it as it is")
    if surveyed.problems:
        return result
    current = {copy.path for copy in surveyed.copies if copy.status == UNCHANGED}
    for copy in surveyed.copies:
        if copy.status == REPLACED:
            problems.append(
                f"{copy.section}: {copy.path} differs from the file of the piece, "
                "distribute the piece again or remove it by hand"
            )
    replaced = {copy.path for copy in surveyed.copies if copy.status == REPLACED}
    for found in surveyed.files:
        if found.path not in current and found.path not in replaced:
            problems.append(
                f"{found.section}: {found.path} is no copy of a file of {result.piece!r}, "
                "move it into the folder of the piece or remove it by hand"
            )
    if problems:
        return result
    for copy in surveyed.copies:
        if copy.status == UNCHANGED:
            result.operations.append(Operation(DELETE, None, copy.path, copy.section))
    deepest = sorted(surveyed.folders, key=lambda found: len(found.path.parts), reverse=True)
    for found in deepest:
        result.operations.append(Operation(REMOVE, None, found.path, found.section))
    result.operations.append(Operation(MOVE, surveyed.folder, surveyed.target))
    return result


def execute(archive_plan: ArchivePlan) -> list[Operation]:
    """Carry out the operations of a plan without problems and return them.

    A folder is removed only when it is empty, so that a file that came into it after the
    survey stops the run instead of being deleted.
    """
    if archive_plan.problems:
        raise ValueError(f"the archive of {archive_plan.piece!r} has problems")
    for operation in archive_plan.operations:
        if operation.action == DELETE:
            operation.target.unlink()
        elif operation.action == REMOVE:
            operation.target.rmdir()
        else:
            shutil.move(operation.source, operation.target)
    return archive_plan.operations
