"""Archive of a piece, the counterpart of its distribution to the sections (ADR 0011).

The folder of a piece among the current pieces holds everything of the piece, so it is the
one thing that goes into the archive. The copies that a distribution wrote into the
sections are deleted, so that the archive holds every file once. A copy is deleted only
when it is shown to be a current copy of a file of the piece, compared as a distribution
compares it, and any other file of the piece in a section is a problem that stops the
whole archive.

Reading the folders and planning are kept apart (ADR 0005): ``survey`` gathers what an
archive needs to know from a listing of the files, ``plan`` decides from it, and neither
reads anything. ``survey_on_disk`` lists the local disk for ``survey``, and ``execute``
carries out a plan there. Another program can list its own storage, plan, and carry out the
operations of the plan itself.
"""

from __future__ import annotations

import shutil
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path, PurePath

from xsatz import distribute
from xsatz.distribute import REPLACED, UNCHANGED, DistributeSettings
from xsatz.files import DELETE, MOVE, REMOVE, Entry, Listing, Operation, list_local, with_keys
from xsatz.prepare import Titles
from xsatz.tags import Cover


@dataclass
class Copied:
    """A file that a distribution of the piece writes into a section, and its status."""

    section: str
    path: PurePath
    # NEW when the file is not there, UNCHANGED when it is a current copy, REPLACED when it
    # differs from what the distribution would write, empty when it was not compared.
    status: str


@dataclass
class Found:
    """A file or folder of the piece in a section."""

    section: str
    path: PurePath


@dataclass
class Survey:
    """What an archive of a piece needs to know of the folders, read in one place."""

    piece: str
    folder: PurePath
    archive: PurePath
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
    def target(self) -> PurePath:
        return self.archive / self.folder.name


@dataclass
class ArchivePlan:
    piece: str
    operations: list[Operation] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not self.problems

    def to_dict(self) -> dict:
        """The plan as plain values for JSON, paths as text."""
        return {
            "piece": self.piece,
            "operations": [operation.to_dict() for operation in self.operations],
            "problems": list(self.problems),
            "notes": list(self.notes),
        }

    @classmethod
    def from_dict(cls, data: dict) -> ArchivePlan:
        return cls(
            piece=data["piece"],
            operations=[Operation.from_dict(operation) for operation in data["operations"]],
            problems=list(data.get("problems", [])),
            notes=list(data.get("notes", [])),
        )


def survey_on_disk(folder: str | Path, archive: str | Path, settings: DistributeSettings) -> Survey:
    """``survey`` of an archive of the piece in ``folder`` into ``archive`` on the local disk.

    The folder of the piece and the sections are listed with all they hold, the archive and
    the target in it only as far as an archive needs to know whether they exist. The copies
    of the piece in the sections are read for their keys, the cover and the MusicXML of the
    piece for the tags.
    """
    folder, archive = Path(folder), Path(archive)
    listing = list_local([folder, *distribute.section_folders(settings)])
    target = archive / folder.name
    known = [Entry(archive, folder=True)] if archive.is_dir() else []
    if target.exists():
        known.append(Entry(target, folder=target.is_dir()))
    listing = Listing([*listing, *known])
    found = distribute.collect([folder], settings, listing)
    titles, cover, problems = distribute.load_tag_sources(settings, found.outputs, found.musicxml)
    if found.piece:
        planned = distribute.plan(
            found.piece, found.outputs, found.parts, settings, listing, titles, cover
        )
        compared = [o.source for o in planned.operations] + [o.target for o in planned.operations]
        listing = with_keys(listing, compared)
    result = survey(folder, archive, settings, listing, titles, cover)
    result.archive_inside = archive.resolve().is_relative_to(folder.resolve())
    result.problems[:0] = problems
    return result


def survey(
    folder: PurePath,
    archive: PurePath,
    settings: DistributeSettings,
    listing: Listing,
    titles: Titles | None = None,
    cover: Cover | None = None,
) -> Survey:
    """What an archive of the piece in ``folder`` into ``archive`` needs to know.

    The piece and its files are found as ``xsatz distribute`` finds them in the folder, and
    the distribution of these files is planned with the copies compared, MP3s with their
    tags, so that a copy counts as current exactly when a distribution would leave it
    untouched. ``listing`` holds the folder of the piece and the sections with all they
    hold, the keys of the copies and their sources, and the archive and the target in it if
    they exist. ``titles`` and ``cover`` are those the tags of the MP3s are made from.
    """
    result = Survey("", folder, archive)
    result.archive_exists = listing.is_dir(archive)
    result.target_exists = listing.get(result.target) is not None
    result.archive_inside = archive.is_relative_to(folder)
    if not listing.is_dir(folder):
        result.problems.append(f"{folder} is no folder")
        return result
    found = distribute.collect([folder], settings, listing)
    result.piece = found.piece
    result.problems += found.problems
    if not found.piece:
        return result
    planned = distribute.plan(
        found.piece, found.outputs, found.parts, settings, listing, titles, cover
    )
    result.problems += planned.problems
    result.notes = planned.notes
    result.copies = [Copied(o.section, o.target, o.status) for o in planned.operations]
    for section in settings.sections:
        if not listing.is_dir(section.folder):
            continue
        below = distribute.files_below(listing, section.folder)
        files = {path for path in below if distribute.of_piece(path, section.folder, found.piece)}
        own = section.folder / found.piece
        if not section.flat and listing.is_dir(own):
            result.folders.append(Found(section.name, own))
            for entry in _all_below(listing, own):
                if entry.folder:
                    result.folders.append(Found(section.name, entry.path))
                else:
                    files.add(entry.path)
        result.files += [Found(section.name, path) for path in sorted(files)]
    return result


def _all_below(listing: Listing, folder: PurePath) -> Iterator[Entry]:
    """Every file and folder below ``folder``, hidden ones as well."""
    for entry in listing.inside(folder):
        yield entry
        if entry.folder:
            yield from _all_below(listing, entry.path)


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
        if copy.status == "":
            problems.append(
                f"{copy.section}: {copy.path} was not compared, the listing gives no key "
                "for it or for its source"
            )
        if copy.status == REPLACED:
            problems.append(
                f"{copy.section}: {copy.path} differs from the file of the piece, "
                "distribute the piece again or remove it by hand"
            )
    # A copy that differs or was not compared is reported as such above, not once more.
    replaced = {copy.path for copy in surveyed.copies if copy.status in (REPLACED, "")}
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
            Path(operation.target).unlink()
        elif operation.action == REMOVE:
            Path(operation.target).rmdir()
        else:
            shutil.move(Path(operation.source), Path(operation.target))
    return archive_plan.operations
