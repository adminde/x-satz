"""Distribution of the files of a piece to the folders of the sections of the band (ADR 0011).

A section is a folder that the players of one section of the band read, the first trumpets,
the percussion or the conductor, for example. Its rules say which parts it gets and which
files of them. The files of a piece come from the results of render, parts and audio or
from the names of files that exist already. Everything is checked before the first file is
copied, and a single problem stops the whole distribution. A check of a whole folder of
pieces lists what does not fit, to be put right by hand.

``collect``, ``plan`` and ``check`` read nothing: they work on a listing of the files
(ADR 0005), so that another application can plan a distribution of files it keeps
elsewhere and carry it out itself. ``collect_on_disk``, ``plan_on_disk`` and
``check_on_disk`` list the local disk for them, and ``execute`` carries out a plan there.
"""

from __future__ import annotations

import difflib
import os
import re
import shutil
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import asdict, dataclass, field, replace
from pathlib import Path, PurePath
from typing import TYPE_CHECKING

from xsatz.files import COPY, Listing, Operation, list_local, with_keys
from xsatz.groups import Group, matches
from xsatz.parts import UNSAFE
from xsatz.prepare import Titles, read_titles
from xsatz.tags import Cover, TagSettings, Track, fingerprint, load_cover, tagged
from xsatz.xmlinfo import load

if TYPE_CHECKING:
    from xsatz.audio import AudioResult
    from xsatz.parts import PartsResult
    from xsatz.render import RenderResult

# The kinds of files of a piece: the full score, the part of one instrument, the practice
# file of one part, the whole band, the score and the mix of a group of parts, and a video
# of a part, a group or the band.
SCORE = "score"
PART = "part"
PRACTICE = "practice"
BAND = "band"
GROUP_SCORE = "group-score"
GROUP_AUDIO = "group-audio"
VIDEO = "video"
KINDS = (SCORE, PART, PRACTICE, BAND, GROUP_SCORE, GROUP_AUDIO, VIDEO)
DEFAULT_FILES = frozenset({PART, PRACTICE, BAND, GROUP_AUDIO, VIDEO})
PDF = ("pdf",)
# Recordings made with a phone are often M4A. They are distributed as they are, only MP3s
# get tags.
AUDIO = ("mp3", "mid", "m4a")
VIDEOS = ("mp4", "mov")
SUFFIXES = {
    SCORE: PDF,
    PART: PDF,
    GROUP_SCORE: PDF,
    PRACTICE: AUDIO,
    BAND: AUDIO,
    GROUP_AUDIO: AUDIO,
    VIDEO: VIDEOS,
}
DESCRIPTIONS = {
    SCORE: "full score",
    PART: "part",
    PRACTICE: "practice file",
    BAND: "file of the band",
    GROUP_SCORE: "group score",
    GROUP_AUDIO: "group mix",
    VIDEO: "video",
}
# A file in a section belongs to a piece when its name starts with the name of the piece,
# followed by the end, a dot or a separator. That catches names written by hand before, such
# as "Piece.pdf" or "Piece-Toms.pdf", and leaves "Piecemeal.pdf" alone.
BELONGS = re.compile(r"\s*([-_.(+]|$)")
# A variant is a second file of the same part, group or band: a part for a bass trombone
# beside the trombone part or a second video, for example. It carries the name of the file
# it belongs to with a label in brackets before the suffix, "Piece - Trombone 1 (Bass).pdf",
# and goes wherever that file goes. A variant made by hand in a section stays untouched.
VARIANT = re.compile(r"(?P<base>.+) \((?P<label>[^()]+)\)")
# The name of a piece in a file name ends at the first of these separators.
PIECE_END = re.compile(r" - |_| \(")
# How alike two names of pieces have to be, as difflib measures it, to count as the same
# piece written in two ways.
ALIKE = 0.8
NEW, REPLACED, UNCHANGED = "new", "replaced", "unchanged"


@dataclass
class Section:
    """A folder of the band and the files of a piece it gets."""

    name: str
    folder: PurePath
    # Patterns on the part names, as fnmatch writes them, without regard to case.
    parts: list[str] = field(default_factory=list)
    files: frozenset[str] = DEFAULT_FILES
    # Patterns on the group names. None gives the section the groups that hold one of its
    # parts.
    groups: list[str] | None = None
    # False puts the files of every piece into a folder of the piece inside the section,
    # for a section whose players read many files of each piece.
    flat: bool = True


@dataclass
class Missing:
    """Parts that sections read when a piece lacks a part.

    A piece with fewer parts than the band has sections, such as two trumpet parts for
    three trumpet sections, lets a section read another part instead of none.
    """

    # The pattern of the part the piece lacks.
    part: str
    # The sections that read another part then, by name, with the pattern of that part.
    sections: dict[str, str] = field(default_factory=dict)


@dataclass
class DistributeSettings:
    sections: list[Section] = field(default_factory=list)
    groups: list[Group] = field(default_factory=list)
    # Folders inside every section for the PDFs, for the MP3s and MIDIs and for the videos.
    # Empty puts the files into the folder of the section itself.
    pdf_path: str = ""
    audio_path: str = ""
    video_path: str = ""
    # Words after the name of the piece in the file names of the full score and the band.
    # Empty names them after the piece alone, as render and audio do.
    score_name: str = ""
    band_name: str = ""
    # Tags of the MP3s in the sections. None leaves the tags of every MP3 as they are.
    tags: TagSettings | None = None
    # What sections read when a piece lacks a part, in the order of the settings.
    missing: list[Missing] = field(default_factory=list)


@dataclass
class Output:
    """A file of a piece."""

    kind: str
    path: PurePath
    # The part or the group the file belongs to.
    name: str = ""
    # The label of a variant, empty for the file itself.
    variant: str = ""

    @property
    def suffix(self) -> str:
        return self.path.suffix.lower().lstrip(".")


@dataclass
class Collected:
    """The files of a piece found among existing files."""

    piece: str
    outputs: list[Output] = field(default_factory=list)
    parts: list[str] = field(default_factory=list)
    # Files that are never distributed: no PDF, MP3, MIDI or video, or hidden.
    ignored: list[PurePath] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    # The MusicXML of the piece, named after it, in a folder given or in a folder of it.
    musicxml: PurePath | None = None


@dataclass
class Plan:
    """The copies of the files of a piece into the sections, and what stands against them."""

    piece: str
    operations: list[Operation] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)
    # Sections that read another part than their own, because the piece lacks a part.
    notes: list[str] = field(default_factory=list)
    tags: TagSettings | None = None
    cover: Cover | None = None

    @property
    def ok(self) -> bool:
        return not self.problems

    def to_dict(self) -> dict:
        """The plan as plain values for JSON, paths as text.

        The cover is left out, being a picture; ``from_dict`` takes it again.
        """
        tags = None
        if self.tags is not None:
            tags = {**asdict(self.tags), "cover": None}
            if self.tags.cover is not None:
                tags["cover"] = self.tags.cover.as_posix()
        return {
            "piece": self.piece,
            "operations": [operation.to_dict() for operation in self.operations],
            "problems": list(self.problems),
            "notes": list(self.notes),
            "tags": tags,
        }

    @classmethod
    def from_dict(cls, data: dict, cover: Cover | None = None) -> Plan:
        tags = data.get("tags")
        if tags is not None:
            path = tags.get("cover")
            tags = TagSettings(**{**tags, "cover": Path(path) if path is not None else None})
        return cls(
            piece=data["piece"],
            operations=[Operation.from_dict(operation) for operation in data["operations"]],
            problems=list(data.get("problems", [])),
            notes=list(data.get("notes", [])),
            tags=tags,
            cover=cover,
        )


@dataclass
class PieceCheck:
    """A folder of a piece and what does not fit in it or in the sections."""

    folder: PurePath
    piece: str
    problems: list[str] = field(default_factory=list)
    notes: list[str] = field(default_factory=list)


@dataclass
class Leftover:
    """A file in a section that belongs to none of the pieces checked."""

    section: str
    path: PurePath
    # The name of the piece as the file name gives it, and a checked piece that is written
    # alike, if there is one.
    name: str
    alike: str = ""


@dataclass
class Check:
    pieces: list[PieceCheck] = field(default_factory=list)
    leftovers: list[Leftover] = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return not any(piece.problems for piece in self.pieces)

    def to_dict(self) -> dict:
        """The check as plain values for JSON, paths as text."""
        return {
            "pieces": [
                {**asdict(piece), "folder": piece.folder.as_posix()} for piece in self.pieces
            ],
            "leftovers": [
                {**asdict(leftover), "path": leftover.path.as_posix()}
                for leftover in self.leftovers
            ],
        }


def outputs_of_render(result: RenderResult) -> list[Output]:
    return [Output(SCORE, path) for path in result.outputs if path.suffix.lower() == ".pdf"]


def outputs_of_parts(result: PartsResult) -> list[Output]:
    outputs = [Output(PART, part.output, part.name) for part in result.parts]
    outputs += [Output(GROUP_SCORE, group.output, group.name) for group in result.groups]
    return [output for output in outputs if output.path.exists()]


def outputs_of_audio(result: AudioResult) -> list[Output]:
    outputs = [Output(BAND, path) for path in (result.full, result.full_midi) if path]
    for kind, mixes in ((PRACTICE, result.practice), (GROUP_AUDIO, result.groups)):
        for mix in mixes:
            for path in (mix.mp3, mix.midi):
                if path is not None:
                    outputs.append(Output(kind, path, mix.name))
    return outputs


def collect_on_disk(
    paths: list[str | Path], settings: DistributeSettings, piece: str | None = None
) -> Collected:
    """The files of a piece among ``paths`` on the local disk, see ``collect``."""
    paths = [Path(path) for path in paths]
    return collect(paths, settings, list_local(paths), piece)


def collect(
    paths: list[PurePath], settings: DistributeSettings, listing: Listing, piece: str | None = None
) -> Collected:
    """The files of a piece among ``paths``, files or folders whose files count.

    A folder counts with the folders for PDFs, audio and videos of the settings inside it,
    so the folder of a piece can be given as it is. Other subfolders are not read, so that
    old versions kept beside the files stay behind. The files are recognised by their
    names: ``<piece>.pdf`` is the full score, ``<piece>.mp3`` and ``.mid`` the band,
    ``<piece> - <name>`` with the score name or band name of the settings the same, with
    the name of a group a file of that group, else the file of a part. A label in brackets
    after the name of another file makes a variant of it. Without ``piece`` the name of the
    piece is the one that most files start with. ``listing`` holds ``paths`` with all that
    their folders hold.
    """
    collected = Collected(piece or "")
    files: list[PurePath] = []
    folders: list[PurePath] = []
    for path in paths:
        if listing.is_dir(path):
            folders.append(path)
            files += _files_of(path, settings, listing)
        elif listing.is_file(path):
            files.append(path)
        else:
            collected.problems.append(f"{path} does not exist")
    candidates = []
    for file in files:
        if _distributable(file.name):
            candidates.append(file)
        else:
            collected.ignored.append(file)
    if not collected.piece:
        names = [folder.name for folder in folders]
        collected.piece = _piece_of([file.stem for file in candidates], names)
        if not collected.piece:
            collected.problems.append(
                "the name of the piece is not clear from the file names, give it with --piece"
                if candidates
                else "found no PDF, MP3, MIDI or video of a piece"
            )
            return collected
    collected.musicxml = _musicxml_of(folders, collected.piece, listing)
    groups = {group.name for group in settings.groups}
    found = [(file, _recognise(file, collected.piece, settings, groups)) for file in candidates]
    known = {output.name for file, output in found if output and _variant_base(file.stem) is None}
    for file, output in found:
        base = _variant_base(file.stem)
        if base is not None:
            match = VARIANT.fullmatch(file.stem)
            plain_file = file.with_name(base + file.suffix)
            plain = _recognise(plain_file, collected.piece, settings, groups)
            if plain is not None and (plain.name in known or not plain.name):
                output = Output(plain.kind, file, plain.name, match["label"] if match else "")
        if output is None:
            collected.problems.append(f"{file} is not named like a file of {collected.piece!r}")
        else:
            collected.outputs.append(output)
    names = [output.name for output in collected.outputs if output.kind in (PART, PRACTICE)]
    collected.parts = list(dict.fromkeys(names))
    return collected


def _musicxml_of(folders: list[PurePath], piece: str, listing: Listing) -> PurePath | None:
    """A MusicXML named after the piece in one of ``folders`` or in a folder inside one."""
    for folder in folders:
        inside = [entry.path for entry in listing.inside(folder) if entry.folder]
        for inner in [folder, *inside]:
            for suffix in (".musicxml", ".mxl", ".xml"):
                if listing.is_file(inner / f"{piece}{suffix}"):
                    return inner / f"{piece}{suffix}"
    return None


def _files_of(folder: PurePath, settings: DistributeSettings, listing: Listing) -> list[PurePath]:
    folders = [folder]
    for inner in (settings.pdf_path, settings.audio_path, settings.video_path):
        if inner and listing.is_dir(folder / inner) and folder / inner not in folders:
            folders.append(folder / inner)
    return [e.path for each in folders for e in listing.inside(each) if not e.folder]


def _piece_of(stems: list[str], folders: list[str]) -> str:
    """The name that most stems equal or start with followed by " - ", else "".

    Most and not all, so that a single file named by hand is reported as such instead of
    hiding the piece. A tie, such as a single part file, goes to the name of a folder the
    files were found in, and is unclear without one.
    """
    options = set(stems)
    for stem in stems:
        start = stem.find(" - ")
        while start != -1:
            options.add(stem[:start])
            start = stem.find(" - ", start + 1)
    fits = {
        option: sum(stem == option or stem.startswith(f"{option} - ") for stem in stems)
        for option in options
    }
    best = max(fits.values(), default=0)
    winners = [option for option, count in fits.items() if count == best]
    if best and len(winners) > 1:
        winners = [option for option in winners if option in folders]
    return winners[0] if best and len(winners) == 1 else ""


def _recognise(
    file: PurePath, piece: str, settings: DistributeSettings, groups: set[str]
) -> Output | None:
    suffix = file.suffix.lower().lstrip(".")
    pdf, video = suffix in PDF, suffix in VIDEOS
    if file.stem == piece:
        return Output(SCORE if pdf else VIDEO if video else BAND, file)
    prefix = f"{piece} - "
    if not file.stem.startswith(prefix):
        return None
    name = file.stem[len(prefix) :]
    if not name or name != name.strip():
        return None
    if settings.score_name and name == settings.score_name:
        return Output(SCORE, file) if pdf else None
    if settings.band_name and name == settings.band_name:
        return None if pdf else Output(VIDEO if video else BAND, file)
    if video:
        return Output(VIDEO, file, name)
    if name in groups:
        return Output(GROUP_SCORE if pdf else GROUP_AUDIO, file, name)
    return Output(PART if pdf else PRACTICE, file, name)


def target_name(
    settings: DistributeSettings, piece: str, kind: str, name: str, suffix: str, variant: str = ""
) -> str:
    """File name of a file of the piece in the folder of a section."""
    if kind == SCORE:
        name = settings.score_name
    elif kind == BAND or (kind == VIDEO and not name):
        name = settings.band_name
    stem = f"{piece} - {UNSAFE.sub('_', name).strip()}" if name else piece
    return f"{stem} ({variant}).{suffix}" if variant else f"{stem}.{suffix}"


def target_folder(
    settings: DistributeSettings, section: Section, piece: str, kind: str
) -> PurePath:
    inner = {PDF: settings.pdf_path, AUDIO: settings.audio_path, VIDEOS: settings.video_path}
    path = inner[SUFFIXES[kind]]
    folder = section.folder if section.flat else section.folder / piece
    return folder / path if path else folder


def plan_on_disk(
    piece: str,
    outputs: list[Output],
    parts: list[str],
    settings: DistributeSettings,
    compare: bool = True,
    musicxml: Path | None = None,
) -> Plan:
    """``plan`` for files on the local disk, with the cover and the titles read from it.

    The arranger lines and the copyright in the tags of the MP3s come from ``musicxml``, the
    MusicXML of the piece, if there is one. Without ``compare`` the copies are not compared
    with their targets and get no status, which saves reading every file when only the
    problems count.
    """
    listing = list_local([*(output.path for output in outputs), *section_folders(settings)])
    titles, cover, problems = None, None, []
    if compare:
        titles, cover, problems = load_tag_sources(settings, outputs, musicxml)
    result = plan(piece, outputs, parts, settings, listing, titles, cover)
    if compare and not result.problems and not problems:
        compared = [o.source for o in result.operations] + [o.target for o in result.operations]
        result = plan(piece, outputs, parts, settings, with_keys(listing, compared), titles, cover)
    result.problems[:0] = problems
    return result


def load_tag_sources(
    settings: DistributeSettings, outputs: list[Output], musicxml: PurePath | None
) -> tuple[Titles | None, Cover | None, list[str]]:
    """The titles of ``musicxml`` and the cover of the settings, read for the tags.

    They are read only when some of ``outputs`` is an MP3 that gets tags. What cannot be
    read is returned as a problem.
    """
    titles = cover = None
    problems: list[str] = []
    if settings.tags is None or not any(output.suffix == "mp3" for output in outputs):
        return titles, cover, problems
    if settings.tags.cover is not None:
        try:
            cover = load_cover(settings.tags.cover)
        except (OSError, ValueError, RuntimeError) as error:
            problems.append(f"the cover {settings.tags.cover} cannot be read: {error}")
    if musicxml is not None:
        try:
            titles = read_titles(load(musicxml))
        except (OSError, ET.ParseError, zipfile.BadZipFile) as error:
            problems.append(f"{musicxml} cannot be read for the tags: {error}")
    return titles, cover, problems


def section_folders(settings: DistributeSettings) -> list[Path]:
    """The folders of the sections on the local disk."""
    return [Path(section.folder) for section in settings.sections]


def plan(
    piece: str,
    outputs: list[Output],
    parts: list[str],
    settings: DistributeSettings,
    listing: Listing,
    titles: Titles | None = None,
    cover: Cover | None = None,
) -> Plan:
    """Check the distribution of ``outputs``, the files of ``piece``, and plan its copies.

    ``parts`` names every part of the piece, also those without a file among ``outputs``,
    so that their files in the sections count as files of the piece. Without outputs the
    plan only checks that every part has a section and that the files of the piece in the
    sections are named as X-Satz names them, before anything is built.

    ``listing`` holds the outputs and every section folder with all it holds. A copy whose
    target is not listed is new. Otherwise it is unchanged when the keys of source and
    target are the same, an MP3 that gets tags when the fingerprint of the target is the one
    ``titles`` and ``cover`` give it now, and else replaced. A copy whose source or target
    has no key in the listing is not compared and gets no status. The arranger lines and the
    copyright in the tags come from ``titles``, those of the MusicXML of the piece.
    """
    result = Plan(piece, tags=settings.tags, cover=cover)
    problems = result.problems
    if not settings.sections:
        problems.append("no sections are configured")
    if not piece or UNSAFE.search(piece) or piece != piece.strip():
        problems.append(f"{piece!r} cannot be the name of a piece in a file name")
        return result
    named = [output.name for output in outputs if output.kind in (PART, PRACTICE)]
    parts = list(dict.fromkeys([*parts, *named]))
    # A part may have a video and nothing else, the percussion may learn from videos alone.
    # Such a part needs a section but no PDF or MP3.
    group_names = {group.name for group in settings.groups}
    filmed = [o.name for o in outputs if o.kind == VIDEO and o.name not in group_names]
    played = parts
    parts = list(dict.fromkeys([*parts, *(name for name in filmed if name)]))
    labels = {name.casefold() for name in (settings.score_name, settings.band_name) if name}
    labels |= {group.name.casefold() for group in settings.groups}
    read = {part for section in settings.sections for part in _reads(section, parts, settings)[0]}
    for part in parts:
        if part not in read:
            problems.append(f"no section gets the part {part!r}")
        if part.casefold() in labels:
            problems.append(f"the part {part!r} has the name of a group, the score or the band")
    problems += _missing(outputs, played)
    problems += _twice(outputs)
    for output in outputs:
        if not listing.is_file(output.path):
            problems.append(f"{output.path} does not exist")
    track = Track(piece)
    if titles is not None:
        arrangers = tuple(titles.lines[: titles.arranger_lines])
        track = Track(piece, arrangers=arrangers, rights=titles.rights)
    for section in settings.sections:
        note = _reads(section, parts, settings)[1]
        if note:
            result.notes.append(note)
        if not listing.is_dir(section.folder):
            problems.append(f"{section.name}: the folder {section.folder} does not exist")
            continue
        problems += _misnamed(section, piece, parts, settings, listing)
        for output in outputs:
            if output.name not in _names(section, output.kind, parts, settings):
                continue
            target = target_folder(settings, section, piece, output.kind) / target_name(
                settings, piece, output.kind, output.name, output.suffix, output.variant
            )
            tags = None
            if settings.tags is not None and output.suffix == "mp3":
                tags = replace(track, part=output.name, variant=output.variant)
            copy = Operation(COPY, output.path, target, section.name, track=tags)
            result.operations.append(copy)
    if not problems:
        for copy in result.operations:
            copy.status = _status(copy, result, listing)
    return result


def execute(plan: Plan) -> list[Operation]:
    """Copy the files of a plan without problems on the local disk and return the copies.

    Every file is written under a temporary name next to its target and then renamed in
    one step, so that a program that syncs the folder never reads half a file. An MP3 gets
    the tags of the plan on the way. Files with the same content and MP3s with the same
    fingerprint stay untouched, and nothing is ever moved or deleted.
    """
    if plan.problems:
        raise ValueError(f"the distribution of {plan.piece!r} has problems")
    for copy in plan.operations:
        if copy.status == UNCHANGED:
            continue
        source, target = Path(copy.source), Path(copy.target)
        target.parent.mkdir(parents=True, exist_ok=True)
        temporary = target.with_name(f".{target.name}.xsatz")
        if copy.track is not None and plan.tags is not None:
            temporary.write_bytes(tagged(source.read_bytes(), copy.track, plan.tags, plan.cover))
        else:
            shutil.copyfile(source, temporary)
        os.replace(temporary, target)
    return plan.operations


def check_on_disk(folder: str | Path, settings: DistributeSettings) -> Check:
    """``check`` of ``folder`` on the local disk."""
    folder = Path(folder)
    return check(folder, settings, list_local([folder, *section_folders(settings)]))


def check(folder: PurePath, settings: DistributeSettings, listing: Listing) -> Check:
    """Check every piece in ``folder`` and list the files in the sections of no such piece.

    Every subfolder of ``folder`` is the folder of a piece and is checked as a distribution
    of its files would check it, without copying anything. A subfolder without files of a
    piece of its own but with folders inside holds pieces itself, such as the pieces of the
    percussion alone gathered in one folder. Files in the sections that
    belong to none of these pieces are listed with the piece their name gives, and with a
    checked piece written alike, which is most likely the same piece misspelt. ``listing``
    holds ``folder`` and every section folder with all they hold. The copies are not
    compared.
    """
    result = Check()
    names: list[str] = []
    for piece_folder in _piece_folders(folder, settings, listing):
        found = collect([piece_folder], settings, listing)
        checked = PieceCheck(piece_folder, found.piece, list(found.problems))
        if found.piece:
            names.append(found.piece)
            planned = plan(found.piece, found.outputs, found.parts, settings, listing)
            checked.problems += planned.problems
            checked.notes = planned.notes
        result.pieces.append(checked)
    folders = names + [piece.folder.name for piece in result.pieces if not piece.piece]
    for section in settings.sections:
        if not listing.is_dir(section.folder):
            continue
        inner = {settings.pdf_path, settings.audio_path, settings.video_path}
        for file in files_below(listing, section.folder):
            if any(of_piece(file, section.folder, name) for name in names):
                continue
            between = file.relative_to(section.folder).parts[:-1]
            if between and between[0] not in inner:
                name = between[0]
            else:
                name = PIECE_END.split(file.stem, maxsplit=1)[0]
            result.leftovers.append(Leftover(section.name, file, name, _alike(name, folders)))
    return result


def _piece_folders(
    folder: PurePath, settings: DistributeSettings, listing: Listing
) -> list[PurePath]:
    found = []
    for inner in _folders_in(folder, listing):
        own = any(_distributable(file.name) for file in _files_of(inner, settings, listing))
        inside = _folders_in(inner, listing)
        found += [inner] if own or not inside else inside
    return found


def _folders_in(folder: PurePath, listing: Listing) -> list[PurePath]:
    return [e.path for e in listing.inside(folder) if e.folder and not e.path.name.startswith(".")]


def files_below(listing: Listing, folder: PurePath) -> list[PurePath]:
    """The PDFs, MP3s, MIDIs and videos in ``folder`` and below, hidden ones left out."""
    found = []
    inside = listing.inside(folder)
    found += [e.path for e in inside if not e.folder and _distributable(e.path.name)]
    for inner in _folders_in(folder, listing):
        found += files_below(listing, inner)
    return found


def _distributable(name: str) -> bool:
    suffix = PurePath(name).suffix.lower().lstrip(".")
    return not name.startswith(".") and suffix in PDF + AUDIO + VIDEOS


def _alike(name: str, names: list[str]) -> str:
    def plain(text: str) -> str:
        return re.sub(r"[^0-9a-z]", "", text.casefold())

    wanted = plain(name)
    for option in names:
        alike = difflib.SequenceMatcher(None, wanted, plain(option)).ratio()
        if wanted and alike >= ALIKE:
            return option
    return ""


def _reads(
    section: Section, parts: list[str], settings: DistributeSettings
) -> tuple[list[str], str]:
    """The parts of the piece the section reads, and a note when they are not its own.

    The first setting of ``missing`` that names the section counts whose part the piece
    lacks and whose stand-in it has.
    """
    for missing in settings.missing:
        instead = missing.sections.get(section.name)
        if instead is None or any(matches(part, [missing.part]) for part in parts):
            continue
        stand_ins = [part for part in parts if matches(part, [instead])]
        if stand_ins:
            read = ", ".join(map(repr, stand_ins))
            return stand_ins, f"{section.name} reads {read}, the piece has no {missing.part!r}"
    return [part for part in parts if matches(part, section.parts)], ""


def _section_groups(
    section: Section, parts: list[str], settings: DistributeSettings
) -> list[Group]:
    if section.groups is not None:
        return [group for group in settings.groups if matches(group.name, section.groups)]
    own = _reads(section, parts, settings)[0]
    return [group for group in settings.groups if any(group.holds(part) for part in own)]


def _names(
    section: Section, kind: str, parts: list[str], settings: DistributeSettings
) -> list[str]:
    """Names of the parts or groups whose files of ``kind`` the section gets.

    The full score and the band have no name of their own, the empty name stands for them.
    A section gets the videos of its parts, of its groups and, if it gets the band, of the
    band. A section with parts of its own gets the score and the band of a piece only when
    it reads one of its parts, so that the brass gets nothing of a piece for the percussion
    alone.
    """
    if kind not in section.files:
        return []
    own = _reads(section, parts, settings)[0]
    plays = bool(own) or not section.parts
    if kind in (SCORE, BAND):
        return [""] if plays else []
    if kind in (PART, PRACTICE):
        return own
    groups = [group.name for group in _section_groups(section, parts, settings)]
    if kind == VIDEO:
        return own + groups + ([""] if BAND in section.files and plays else [])
    return groups


def _misnamed(
    section: Section, piece: str, parts: list[str], settings: DistributeSettings, listing: Listing
) -> list[str]:
    """Files of the piece in the section and below that X-Satz would not write there.

    A variant of a file X-Satz writes is in order. Every file in a folder named after the
    piece is one of the piece, whatever its own name, such as a video in an old folder of
    the piece.
    """
    expected: dict[PurePath, set[str]] = {}
    for kind in KINDS:
        names = expected.setdefault(target_folder(settings, section, piece, kind), set())
        for name in _names(section, kind, parts, settings):
            for suffix in SUFFIXES[kind]:
                names.add(target_name(settings, piece, kind, name, suffix))
    problems = []
    for file in files_below(listing, section.folder):
        if not of_piece(file, section.folder, piece):
            continue
        names = expected.get(file.parent, set())
        if file.name in names or f"{_variant_base(file.stem)}{file.suffix}" in names:
            continue
        problems.append(
            f"{section.name}: {file} is no file X-Satz writes for {piece!r} there, "
            "rename or remove it"
        )
    return problems


def _variant_base(stem: str) -> str | None:
    """The stem that ``stem`` is a variant of, or None."""
    match = VARIANT.fullmatch(stem)
    if match is None or match["label"] != match["label"].strip():
        return None
    return match["base"]


def of_piece(file: PurePath, section_folder: PurePath, piece: str) -> bool:
    """Whether ``file`` or a folder between the section and it is named after the piece."""
    between = file.relative_to(section_folder).parts
    return any(_belongs(name, piece) for name in between)


def _belongs(file_name: str, piece: str) -> bool:
    if not file_name.casefold().startswith(piece.casefold()):
        return False
    return BELONGS.match(file_name[len(piece) :]) is not None


def _missing(outputs: list[Output], parts: list[str]) -> list[str]:
    """Every kind of file that one part has, every other part must have as well.

    Videos and variants are extras that a single part may have alone. Group scores and group
    mixes are extras as well, because a group gets them only in the pieces where it holds
    some but not all parts (ADR 0012), and files made by hand exist for some pieces only.
    """
    have = {(output.kind, output.name, output.suffix) for output in outputs}
    problems = []
    for kind in (PART, PRACTICE):
        suffixes = {o.suffix for o in outputs if o.kind == kind and not o.variant}
        for suffix in sorted(suffixes):
            for name in parts:
                if (kind, name, suffix) not in have:
                    problems.append(f"{name!r} has no {DESCRIPTIONS[kind]} as {suffix}")
    return problems


def _twice(outputs: list[Output]) -> list[str]:
    seen: dict[tuple[str, str, str, str], Output] = {}
    problems = []
    for output in outputs:
        key = (output.kind, output.name.casefold(), output.suffix, output.variant.casefold())
        if key in seen:
            problems.append(
                f"{seen[key].path} and {output.path} are the same {DESCRIPTIONS[output.kind]}"
            )
        else:
            seen[key] = output
    return problems


def _status(copy: Operation, plan: Plan, listing: Listing) -> str:
    target = listing.get(copy.target)
    if target is None:
        return NEW
    source = listing.get(copy.source)
    if source is None or source.key is None or target.key is None:
        return ""
    if copy.track is not None and plan.tags is not None:
        wanted = fingerprint(source.key, copy.track, plan.tags, plan.cover)
        same = target.fingerprint == wanted
    else:
        same = source.key == target.key
    return UNCHANGED if same else REPLACED
