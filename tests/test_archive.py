import json
import os
from pathlib import Path, PurePath

import pytest

from xsatz.archive import (
    DELETE,
    MOVE,
    REMOVE,
    ArchivePlan,
    execute,
    plan,
    survey,
    survey_on_disk,
)
from xsatz.cli import main
from xsatz.distribute import (
    BAND,
    SCORE,
    DistributeSettings,
    Section,
    check_on_disk,
    collect_on_disk,
)
from xsatz.distribute import execute as distribute_files
from xsatz.distribute import plan_on_disk as plan_distribution
from xsatz.files import Entry, Listing
from xsatz.tags import TagSettings


def settings_in(root: Path) -> DistributeSettings:
    """A flat section for the trumpet, folders per piece for the drums and the conductor."""
    sections = [
        Section("Trumpet", root / "Trumpet", ["Trumpet"]),
        Section("Drums", root / "Drums", ["Snare"], flat=False),
        Section("Conductor", root / "Conductor", files=frozenset({SCORE, BAND}), flat=False),
    ]
    for section in sections:
        section.folder.mkdir(parents=True)
    return DistributeSettings(sections, pdf_path="Sheets", audio_path="Audio")


def files(folder: Path, *names: str) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    for name in names:
        (folder / name).write_text(name, encoding="utf-8")
    return [folder / name for name in names]


def distributed(tmp_path: Path, settings: DistributeSettings) -> Path:
    """The folder of the piece "March" among the current pieces, distributed to the sections."""
    piece = tmp_path / "Current" / "March"
    files(piece / "Sheets", "March.pdf", "March - Trumpet.pdf", "March - Snare.pdf")
    files(piece / "Audio", "March.mp3", "March - Trumpet.mp3", "March - Snare.mp3")
    files(piece / "Sheets" / "_old", "March - Trumpet.pdf")
    files(piece / "Dorico", "March.dorico")
    found = collect_on_disk([piece], settings)
    distribute_files(plan_distribution(found.piece, found.outputs, found.parts, settings))
    (tmp_path / "Archive").mkdir()
    return piece


def archived(piece: Path, settings: DistributeSettings):
    return plan(survey_on_disk(piece, piece.parent.parent / "Archive", settings))


def test_the_copies_are_deleted_and_the_folder_of_the_piece_is_moved_last(tmp_path):
    root = tmp_path / "band"
    settings = settings_in(root)
    piece = distributed(tmp_path, settings)

    checked = archived(piece, settings)

    assert checked.ok
    actions = [operation.action for operation in checked.operations]
    assert actions == [DELETE] * 8 + [REMOVE] * 6 + [MOVE]
    removed = [op.target.relative_to(root).as_posix() for op in checked.operations[8:-1]]
    assert set(removed[-2:]) == {"Drums/March", "Conductor/March"}
    assert checked.operations[-1].target == tmp_path / "Archive" / "March"
    execute(checked)
    target = tmp_path / "Archive" / "March"
    assert not piece.exists()
    assert (target / "Sheets" / "_old" / "March - Trumpet.pdf").is_file()
    assert (target / "Dorico" / "March.dorico").is_file()
    assert not [path for path in root.rglob("*") if path.is_file()]
    assert sorted(path.relative_to(root).as_posix() for path in root.rglob("*")) == [
        "Conductor",
        "Drums",
        "Trumpet",
        "Trumpet/Audio",
        "Trumpet/Sheets",
    ]
    assert check_on_disk(tmp_path / "Current", settings).leftovers == []


def test_a_plan_alone_changes_nothing(tmp_path):
    root = tmp_path / "band"
    settings = settings_in(root)
    piece = distributed(tmp_path, settings)
    before = sorted(tmp_path.rglob("*"))

    assert archived(piece, settings).operations

    assert sorted(tmp_path.rglob("*")) == before


def test_a_copy_that_differs_from_the_piece_stops_everything(tmp_path):
    root = tmp_path / "band"
    settings = settings_in(root)
    piece = distributed(tmp_path, settings)
    copy = root / "Trumpet" / "Sheets" / "March - Trumpet.pdf"
    copy.write_text("marked by hand", encoding="utf-8")

    checked = archived(piece, settings)

    assert checked.problems == [
        f"Trumpet: {copy} differs from the file of the piece, "
        "distribute the piece again or remove it by hand"
    ]
    assert checked.operations == []
    with pytest.raises(ValueError):
        execute(checked)
    assert piece.is_dir() and copy.is_file()


@pytest.mark.parametrize(
    "where",
    [
        Path("Trumpet") / "Sheets" / "March - Trumpet (by hand).pdf",
        Path("Trumpet") / "Audio" / "March - Trumpet.mid",
        Path("Drums") / "March" / "notes.txt",
    ],
)
def test_a_file_of_the_piece_that_is_no_copy_stops_everything(tmp_path, where):
    root = tmp_path / "band"
    settings = settings_in(root)
    piece = distributed(tmp_path, settings)
    stranger = files((root / where).parent, where.name)[0]

    checked = archived(piece, settings)

    assert checked.problems == [
        f"{where.parts[0]}: {stranger} is no copy of a file of 'March', "
        "move it into the folder of the piece or remove it by hand"
    ]
    assert checked.operations == []


@pytest.mark.parametrize(
    "where",
    [
        Path("Trumpet") / "Sheets" / "March_old.pdf",
        Path("Drums") / "March" / "Audio" / "_old" / "March - Snare.mp3",
    ],
)
def test_a_problem_of_the_distribution_stops_the_archive(tmp_path, where):
    root = tmp_path / "band"
    settings = settings_in(root)
    piece = distributed(tmp_path, settings)
    old = files((root / where).parent, where.name)[0]

    checked = archived(piece, settings)

    assert checked.problems == [
        f"{where.parts[0]}: {old} is no file X-Satz writes for 'March' there, rename or remove it"
    ]
    assert checked.operations == []


def test_the_archive_has_to_exist_and_must_not_hold_the_piece_already(tmp_path):
    root = tmp_path / "band"
    settings = settings_in(root)
    piece = distributed(tmp_path, settings)
    missing = tmp_path / "Nowhere"

    assert plan(survey_on_disk(piece, missing, settings)).problems == [
        f"the archive {missing} does not exist"
    ]
    assert plan(survey_on_disk(piece, piece / "Sheets", settings)).problems == [
        f"the archive {piece / 'Sheets'} lies in {piece}"
    ]
    files(tmp_path / "Archive" / "March", "March.pdf")
    assert archived(piece, settings).problems == [
        f"{tmp_path / 'Archive' / 'March'} exists already, the archive keeps it as it is"
    ]


def test_mp3s_with_tags_count_as_copies(tmp_path):
    root = tmp_path / "band"
    settings = settings_in(root)
    settings.tags = TagSettings(album="Marches", artist="The Band")
    piece = distributed(tmp_path, settings)
    mp3 = root / "Trumpet" / "Audio" / "March - Trumpet.mp3"
    assert mp3.read_bytes() != (piece / "Audio" / "March - Trumpet.mp3").read_bytes()

    checked = archived(piece, settings)

    assert checked.ok
    assert mp3 in {operation.target for operation in checked.operations}
    settings.tags = TagSettings(album="Other marches", artist="The Band")
    assert (
        f"Trumpet: {mp3} differs from the file of the piece"
        in archived(piece, settings).problems[0]
    )


def test_a_run_that_stopped_halfway_can_be_repeated(tmp_path):
    root = tmp_path / "band"
    settings = settings_in(root)
    piece = distributed(tmp_path, settings)
    first = archived(piece, settings)
    for operation in first.operations[:3]:
        operation.target.unlink()

    again = archived(piece, settings)

    assert again.ok
    assert [op.action for op in again.operations].count(DELETE) == 5
    execute(again)
    assert (tmp_path / "Archive" / "March").is_dir()
    assert not [path for path in root.rglob("*") if path.is_file()]


def _settings_file(tmp_path: Path) -> Path:
    conf = tmp_path / "x-satz.conf"
    conf.write_text(
        '[distribute]\nroot_path = "band"\npdf_path = "Sheets"\n'
        '[distribute.sections.Trombone]\nparts = ["Trombone"]\n',
        encoding="utf-8",
    )
    (tmp_path / "band" / "Trombone" / "Sheets").mkdir(parents=True)
    (tmp_path / "Archive").mkdir()
    files(tmp_path / "Current" / "March", "March - Trombone.pdf")
    files(tmp_path / "band" / "Trombone" / "Sheets", "March - Trombone.pdf")
    return conf


def test_the_archive_command_shows_the_plan_and_carries_it_out(tmp_path, capsys):
    conf = _settings_file(tmp_path)
    piece, archive = tmp_path / "Current" / "March", tmp_path / "Archive"
    copy = tmp_path / "band" / "Trombone" / "Sheets" / "March - Trombone.pdf"

    assert main(["archive", str(piece), str(archive), "--dry-run"], settings_file=conf) == 0
    assert piece.is_dir() and copy.is_file()
    assert main(["archive", str(piece), str(archive)], settings_file=conf) == 0

    assert not piece.exists() and not copy.exists()
    assert (archive / "March" / "March - Trombone.pdf").is_file()
    output = capsys.readouterr().out
    assert f"delete    Trombone: {copy}" in output
    assert f"move      {piece} -> {archive / 'March'}" in output
    assert f"'March' would be archived in {archive}: 1 copies deleted, 0 folders removed" in output
    assert f"'March' archived in {archive}: 1 copies deleted, 0 folders removed" in output


def test_the_archive_command_changes_nothing_when_there_is_a_problem(tmp_path, capsys):
    conf = _settings_file(tmp_path)
    piece = tmp_path / "Current" / "March"
    copy = tmp_path / "band" / "Trombone" / "Sheets" / "March - Trombone.pdf"
    copy.write_text("older", encoding="utf-8")

    assert main(["archive", str(piece), str(tmp_path / "Archive")], settings_file=conf) == 1

    assert piece.is_dir() and copy.is_file()
    output = capsys.readouterr().out
    assert "FAIL  archive of 'March': nothing changed, 1 problems" in output
    assert "differs from the file of the piece" in output


def pure_listing(*paths: str, keys: dict[str, str] | None = None) -> Listing:
    """A listing of invented files and their folders, none of them on a disk.

    A path ending in "/" is a folder, ``keys`` gives the key of a file by its path.
    """
    keys = keys or {}
    entries = []
    for path in paths:
        pure = PurePath(path.rstrip("/"))
        entries += [Entry(parent, folder=True) for parent in pure.parents if parent.name]
        entries.append(Entry(pure, path.endswith("/"), key=keys.get(path)))
    return Listing(entries)


PURE_PIECE = ("Current/March/Sheets/March - Trumpet.pdf", "Current/March/Sheets/March - Snare.pdf")
PURE_COPIES = (
    "band/Trumpet/Sheets/March - Trumpet.pdf",
    "band/Drums/March/Sheets/March - Snare.pdf",
)


def pure_settings() -> DistributeSettings:
    sections = [
        Section("Trumpet", PurePath("band/Trumpet"), ["Trumpet"]),
        Section("Drums", PurePath("band/Drums"), ["Snare"], flat=False),
    ]
    return DistributeSettings(sections, pdf_path="Sheets", audio_path="Audio")


def test_an_archive_is_planned_from_a_listing_alone():
    keys = dict(zip(PURE_PIECE, "ab", strict=True)) | dict(zip(PURE_COPIES, "ab", strict=True))
    listing = pure_listing(*PURE_PIECE, *PURE_COPIES, "Archive/", keys=keys)

    surveyed = survey(PurePath("Current/March"), PurePath("Archive"), pure_settings(), listing)
    checked = plan(surveyed)

    assert checked.ok
    assert [(o.action, o.source, o.target.as_posix()) for o in checked.operations] == [
        (DELETE, None, "band/Trumpet/Sheets/March - Trumpet.pdf"),
        (DELETE, None, "band/Drums/March/Sheets/March - Snare.pdf"),
        (REMOVE, None, "band/Drums/March/Sheets"),
        (REMOVE, None, "band/Drums/March"),
        (MOVE, PurePath("Current/March"), "Archive/March"),
    ]
    assert ArchivePlan.from_dict(json.loads(json.dumps(checked.to_dict()))) == checked


def test_a_copy_without_a_key_in_the_listing_stops_the_archive():
    keys = dict(zip(PURE_PIECE, "ab", strict=True)) | {PURE_COPIES[0]: "a"}
    listing = pure_listing(*PURE_PIECE, *PURE_COPIES, "Archive/", keys=keys)

    surveyed = survey(PurePath("Current/March"), PurePath("Archive"), pure_settings(), listing)

    assert plan(surveyed).problems == [
        "Drums: band/Drums/March/Sheets/March - Snare.pdf was not compared, the listing gives "
        "no key for it or for its source".replace("/", os.sep)
    ]
