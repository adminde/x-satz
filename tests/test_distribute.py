import json
import shutil
from pathlib import Path, PurePath

import pytest
from mutagen.id3 import ID3
from PIL import Image

from xsatz.audio import AudioResult, PracticeFile
from xsatz.config import settings_from_dict
from xsatz.distribute import (
    BAND,
    GROUP_AUDIO,
    GROUP_SCORE,
    NEW,
    PART,
    PRACTICE,
    REPLACED,
    SCORE,
    UNCHANGED,
    VIDEO,
    DistributeSettings,
    Group,
    Missing,
    Output,
    Plan,
    Section,
    check,
    check_on_disk,
    collect,
    collect_on_disk,
    execute,
    outputs_of_audio,
    outputs_of_parts,
    outputs_of_render,
    plan,
    plan_on_disk,
)
from xsatz.files import Entry, Listing
from xsatz.parts import Part, PartsResult
from xsatz.render import RenderResult
from xsatz.tags import TagSettings, Track, fingerprint

PARTS = ["Trumpet 1", "Trumpet 2", "Snare"]
DORICO_LIKE = Path(__file__).parent / "fixtures" / "dorico_like.musicxml"


def settings_in(root: Path, **names) -> DistributeSettings:
    """Sections of an invented band below ``root``, with their folders created."""
    sections = [
        Section("Trumpet 1", root / "Trumpet 1", ["trumpet 1*"]),
        Section("Trumpet 2", root / "Trumpet 2", ["Trumpet 2"]),
        Section("Drums", root / "Drums", ["Snare", "Bass Drum"]),
        Section(
            "Conductor",
            root / "Conductor",
            files=frozenset({SCORE, BAND, GROUP_SCORE, GROUP_AUDIO}),
            groups=["*"],
        ),
    ]
    for section in sections:
        section.folder.mkdir(parents=True)
    groups = [Group("Brass", ["Trumpet*"]), Group("Drums", ["Snare", "Bass Drum"])]
    return DistributeSettings(
        sections, groups, pdf_path="Sheets", audio_path="Audio", video_path="Video", **names
    )


def files(folder: Path, *names: str) -> list[Path]:
    folder.mkdir(parents=True, exist_ok=True)
    for name in names:
        (folder / name).write_text(name, encoding="utf-8")
    return [folder / name for name in names]


def built(folder: Path) -> list[Path]:
    """A complete set of files of the piece "March", as render, parts and audio write them."""
    return files(
        folder,
        "March.pdf",
        "March.mp3",
        "March - Brass.mp3",
        "March - Drums.mp3",
        *(f"March - {part}.{suffix}" for part in PARTS for suffix in ("pdf", "mp3")),
    )


def relative(root: Path, copies) -> set[str]:
    return {copy.target.relative_to(root).as_posix() for copy in copies}


def test_existing_files_are_recognised_by_their_names(tmp_path):
    settings = settings_in(tmp_path / "band")
    built(tmp_path / "out")
    files(tmp_path / "out", "March.musicxml", ".March - Trumpet 1.pdf", "March (live).m4a")

    found = collect_on_disk([tmp_path / "out"], settings)

    assert found.piece == "March"
    assert not found.problems
    kinds = {(output.kind, output.name, output.suffix) for output in found.outputs}
    assert (SCORE, "", "pdf") in kinds
    assert (BAND, "", "mp3") in kinds
    assert (BAND, "", "m4a") in kinds
    assert (GROUP_AUDIO, "Brass", "mp3") in kinds
    assert (PART, "Snare", "pdf") in kinds
    assert (PRACTICE, "Trumpet 2", "mp3") in kinds
    assert found.parts == ["Snare", "Trumpet 1", "Trumpet 2"]
    assert sorted(path.name for path in found.ignored) == [
        ".March - Trumpet 1.pdf",
        "March.musicxml",
    ]


def test_the_score_and_band_names_of_the_settings_are_recognised(tmp_path):
    settings = settings_in(tmp_path / "band", score_name="Score", band_name="Full band")
    names = ["March - Score.pdf", "March - Full band.mp3", "March - Score.mp3"]

    found = collect_on_disk(files(tmp_path / "out", *names), settings)

    assert sorted((output.kind, output.path.name) for output in found.outputs) == [
        (BAND, "March - Full band.mp3"),
        (SCORE, "March - Score.pdf"),
    ]
    wrong = tmp_path / "out" / "March - Score.mp3"
    assert found.problems == [f"{wrong} is not named like a file of 'March'"]


def test_a_piece_that_the_names_do_not_make_clear_has_to_be_named(tmp_path):
    settings = settings_in(tmp_path / "band")
    single = files(tmp_path / "out", "March - Trumpet 1.pdf")

    assert "--piece" in collect_on_disk(single, settings).problems[0]
    found = collect_on_disk(single, settings, piece="March")
    assert not found.problems
    assert found.outputs[0].kind == PART


def test_files_named_by_hand_stop_the_collection(tmp_path):
    settings = settings_in(tmp_path / "band")
    names = ["March.pdf", "March_Trumpet 1.pdf", "March - Trumpet 2.pdf"]

    found = collect_on_disk(files(tmp_path / "out", *names), settings)

    assert found.problems == [
        f"{tmp_path / 'out' / 'March_Trumpet 1.pdf'} is not named like a file of 'March'"
    ]


def test_every_section_gets_its_parts_the_band_and_its_groups(tmp_path):
    root = tmp_path / "band"
    settings = settings_in(root, band_name="Full band")
    built(tmp_path / "out")
    found = collect_on_disk([tmp_path / "out"], settings)

    checked = plan_on_disk(found.piece, found.outputs, found.parts, settings)

    assert checked.ok, checked.problems
    assert relative(root, checked.operations) == {
        "Trumpet 1/Sheets/March - Trumpet 1.pdf",
        "Trumpet 1/Audio/March - Trumpet 1.mp3",
        "Trumpet 1/Audio/March - Full band.mp3",
        "Trumpet 1/Audio/March - Brass.mp3",
        "Trumpet 2/Sheets/March - Trumpet 2.pdf",
        "Trumpet 2/Audio/March - Trumpet 2.mp3",
        "Trumpet 2/Audio/March - Full band.mp3",
        "Trumpet 2/Audio/March - Brass.mp3",
        "Drums/Sheets/March - Snare.pdf",
        "Drums/Audio/March - Snare.mp3",
        "Drums/Audio/March - Full band.mp3",
        "Drums/Audio/March - Drums.mp3",
        "Conductor/Sheets/March.pdf",
        "Conductor/Audio/March - Full band.mp3",
        "Conductor/Audio/March - Brass.mp3",
        "Conductor/Audio/March - Drums.mp3",
    }
    assert {copy.status for copy in checked.operations} == {NEW}


def test_a_part_without_a_section_stops_everything(tmp_path):
    root = tmp_path / "band"
    settings = settings_in(root)
    outputs = [Output(PART, path, "Tuba") for path in files(tmp_path, "March - Tuba.pdf")]
    outputs += [Output(SCORE, path) for path in files(tmp_path, "March.pdf")]

    checked = plan_on_disk("March", outputs, ["Tuba"], settings)

    assert checked.problems == ["no section gets the part 'Tuba'"]
    with pytest.raises(ValueError):
        execute(checked)
    assert not list(root.rglob("*.pdf"))


def test_a_kind_of_file_that_one_part_has_every_part_needs(tmp_path):
    settings = settings_in(tmp_path / "band")
    names = ["March - Trumpet 1.pdf", "March - Trumpet 2.pdf", "March - Trumpet 1.mp3"]
    found = collect_on_disk(files(tmp_path / "out", *names), settings)

    checked = plan_on_disk(found.piece, found.outputs, PARTS, settings)

    assert checked.problems == [
        "'Snare' has no part as pdf",
        "'Trumpet 2' has no practice file as mp3",
        "'Snare' has no practice file as mp3",
    ]


def test_a_group_may_have_files_that_another_group_lacks(tmp_path):
    settings = settings_in(tmp_path / "band")
    outputs = [Output(GROUP_AUDIO, path, "Brass") for path in files(tmp_path, "March - Brass.mp3")]

    assert plan_on_disk("March", outputs, ["Trumpet 1", "Snare"], settings).ok


def test_files_of_the_piece_that_x_satz_would_not_write_stop_everything(tmp_path):
    root = tmp_path / "band"
    settings = settings_in(root)
    section = root / "Trumpet 1"
    sheets = section / "Sheets"
    files(sheets, "March.pdf", "March-Trumpet 1.pdf", "March - Trumpet 1+.pdf")
    files(sheets, "March - Trumpet 1.pdf", "Marching Band.pdf", "Warm-Up.pdf", "March.txt")
    files(section / "Video", "March - Trumpet 1.mp4")
    files(section / "Old", "March - Trumpet 1.pdf")
    files(section / "March" / "Video", "Clip.mp4")

    checked = plan_on_disk("March", [], PARTS, settings)

    assert checked.problems == [
        f"Trumpet 1: {path} is no file X-Satz writes for 'March' there, rename or remove it"
        for path in (
            section / "March" / "Video" / "Clip.mp4",
            section / "Old" / "March - Trumpet 1.pdf",
            sheets / "March - Trumpet 1+.pdf",
            sheets / "March-Trumpet 1.pdf",
            sheets / "March.pdf",
        )
    ]


def test_variants_of_the_files_x_satz_writes_may_stay_in_a_section(tmp_path):
    root = tmp_path / "band"
    settings = settings_in(root)
    sheets = root / "Trumpet 1" / "Sheets"
    files(sheets, "March - Trumpet 1 (Bass).pdf", "March - Trumpet 1 (in C).pdf")
    files(root / "Trumpet 1" / "Audio", "March (slow).mp3", "March - Brass (no click).mp3")
    files(sheets, "March - Trumpet 2 (Bass).pdf", "March - Trumpet 1 ().pdf")
    files(sheets, "March - Trumpet 1 ( Bass).pdf", "March - Trumpet 1(Bass).pdf")

    checked = plan_on_disk("March", [], PARTS, settings)

    assert checked.problems == [
        f"Trumpet 1: {sheets / name} is no file X-Satz writes for 'March' there, "
        "rename or remove it"
        for name in (
            "March - Trumpet 1 ( Bass).pdf",
            "March - Trumpet 1 ().pdf",
            "March - Trumpet 1(Bass).pdf",
            "March - Trumpet 2 (Bass).pdf",
        )
    ]


def test_videos_and_variants_go_where_their_file_goes(tmp_path):
    root = tmp_path / "band"
    settings = settings_in(root)
    built(tmp_path / "out")
    files(tmp_path / "out", "March - Trumpet 1 (Bass).pdf", "March - Trumpet 1.mp4")
    files(tmp_path / "out", "March - Trumpet 1 (2).mp4", "March - Brass.mov", "March.mp4")
    [by_hand] = files(root / "Trumpet 2" / "Sheets", "March - Trumpet 2 (Bass).pdf")

    found = collect_on_disk([tmp_path / "out"], settings)
    checked = plan_on_disk(found.piece, found.outputs, found.parts, settings)
    execute(checked)

    assert found.problems == [] and found.ignored == []
    assert ("Trumpet 1", "2") in {(o.name, o.variant) for o in found.outputs if o.kind == VIDEO}
    assert checked.ok, checked.problems
    assert {
        "Trumpet 1/Sheets/March - Trumpet 1 (Bass).pdf",
        "Trumpet 1/Video/March - Trumpet 1.mp4",
        "Trumpet 1/Video/March - Trumpet 1 (2).mp4",
        "Trumpet 1/Video/March - Brass.mov",
        "Trumpet 1/Video/March.mp4",
        "Trumpet 2/Video/March - Brass.mov",
        "Drums/Video/March.mp4",
    } <= relative(root, checked.operations)
    assert not [
        copy
        for copy in checked.operations
        if copy.section == "Conductor" and "Video" in copy.target.parts
    ]
    assert by_hand.read_text(encoding="utf-8") == by_hand.name


def test_a_part_may_have_a_video_alone_but_needs_a_section(tmp_path):
    root = tmp_path / "band"
    settings = settings_in(root)
    built(tmp_path / "out")
    files(tmp_path / "out", "March - Bass Drum.mp4")
    found = collect_on_disk([tmp_path / "out"], settings)

    checked = plan_on_disk(found.piece, found.outputs, found.parts, settings)
    files(tmp_path / "out", "March - Tuba.mp4")
    found = collect_on_disk([tmp_path / "out"], settings)

    assert checked.ok, checked.problems
    assert "Drums/Video/March - Bass Drum.mp4" in relative(root, checked.operations)
    assert plan_on_disk(found.piece, found.outputs, found.parts, settings).problems == [
        "no section gets the part 'Tuba'"
    ]


def test_the_folder_of_a_piece_is_read_with_its_folders_for_the_files(tmp_path):
    settings = settings_in(tmp_path / "band")
    piece = tmp_path / "Current" / "March"
    files(piece / "Sheets", "March.pdf", "March - Snare.pdf")
    files(piece / "Audio", "March - Snare.mp3")
    files(piece / "Video", "March - Snare.mp4")
    files(piece / "Old", "March - Snare.pdf")
    files(piece, "March.musicxml")

    found = collect_on_disk([piece], settings)

    assert found.problems == []
    assert sorted(output.path.relative_to(piece).as_posix() for output in found.outputs) == [
        "Audio/March - Snare.mp3",
        "Sheets/March - Snare.pdf",
        "Sheets/March.pdf",
        "Video/March - Snare.mp4",
    ]
    assert [path.name for path in found.ignored] == ["March.musicxml"]


def test_a_section_without_a_part_of_the_piece_gets_nothing_of_it(tmp_path):
    root = tmp_path / "band"
    settings = settings_in(root)
    found = collect_on_disk(
        files(tmp_path / "Solo", "Solo.pdf", "Solo.mp3", "Solo - Snare.pdf"), settings
    )

    checked = plan_on_disk(found.piece, found.outputs, found.parts, settings)

    assert checked.ok, checked.problems
    assert relative(root, checked.operations) == {
        "Drums/Sheets/Solo - Snare.pdf",
        "Drums/Audio/Solo.mp3",
        "Conductor/Sheets/Solo.pdf",
        "Conductor/Audio/Solo.mp3",
    }


def test_check_reads_a_folder_of_pieces_inside_the_folder(tmp_path):
    settings = settings_in(tmp_path / "band")
    current = tmp_path / "Current"
    built(current / "March")
    files(current / "Percussion" / "Solo" / "Sheets", "Solo - Snare.pdf")
    (current / "Empty").mkdir()

    result = check_on_disk(current, settings)

    assert [(piece.folder.name, piece.piece) for piece in result.pieces] == [
        ("Empty", ""),
        ("March", "March"),
        ("Solo", "Solo"),
    ]
    assert result.leftovers == []


def test_a_section_that_is_not_flat_gets_a_folder_per_piece(tmp_path):
    root = tmp_path / "band"
    settings = settings_in(root)
    settings.sections[2].flat = False
    current = tmp_path / "Current"
    built(current / "March")
    found = collect_on_disk([current / "March"], settings)

    checked = plan_on_disk(found.piece, found.outputs, found.parts, settings)
    execute(checked)

    assert {path for path in relative(root, checked.operations) if path.startswith("Drums/")} == {
        "Drums/March/Sheets/March - Snare.pdf",
        "Drums/March/Audio/March - Snare.mp3",
        "Drums/March/Audio/March - Drums.mp3",
        "Drums/March/Audio/March.mp3",
    }
    assert check_on_disk(current, settings).ok
    flat = files(root / "Drums" / "Sheets", "March - Snare.pdf")[0]
    assert plan_on_disk(found.piece, found.outputs, found.parts, settings).problems == [
        f"Drums: {flat} is no file X-Satz writes for 'March' there, rename or remove it"
    ]


def test_a_section_reads_another_part_when_the_piece_lacks_one(tmp_path):
    root = tmp_path / "band"
    settings = settings_in(root)
    third = Section("Trumpet 3", root / "Trumpet 3", ["Trumpet 3"])
    third.folder.mkdir()
    settings.sections.insert(2, third)
    settings.missing = [
        Missing("Trumpet 3", {"Trumpet 2": "Trumpet 1", "Trumpet 3": "Trumpet 2"}),
        Missing("Trumpet 2", {"Trumpet 3": "Trumpet 1"}),
    ]
    found = collect_on_disk(built(tmp_path / "out"), settings)

    planned = plan_on_disk(found.piece, found.outputs, found.parts, settings)

    assert planned.ok
    assert planned.notes == [
        "Trumpet 2 reads 'Trumpet 1', the piece has no 'Trumpet 3'",
        "Trumpet 3 reads 'Trumpet 2', the piece has no 'Trumpet 3'",
    ]
    assert {
        "Trumpet 2/Sheets/March - Trumpet 1.pdf",
        "Trumpet 3/Sheets/March - Trumpet 2.pdf",
        "Trumpet 3/Audio/March - Trumpet 2.mp3",
        "Trumpet 3/Audio/March - Brass.mp3",
    } <= (relative(root, planned.operations))
    assert not any(
        "Trumpet 2.pdf" in path
        for path in relative(root, planned.operations)
        if path.startswith("Trumpet 2/")
    )

    files(root / "Trumpet 2" / "Sheets", "March - Trumpet 2.pdf")
    assert plan_on_disk(found.piece, found.outputs, found.parts, settings).problems == [
        f"Trumpet 2: {root / 'Trumpet 2' / 'Sheets' / 'March - Trumpet 2.pdf'} is no file "
        "X-Satz writes for 'March' there, rename or remove it"
    ]
    (root / "Trumpet 2" / "Sheets" / "March - Trumpet 2.pdf").unlink()

    with_third = [*found.parts, "Trumpet 3"]
    assert not plan_on_disk(found.piece, found.outputs, with_third, settings).notes
    only_one = [part for part in found.parts if part != "Trumpet 2"]
    outputs = [output for output in found.outputs if output.name != "Trumpet 2"]
    assert plan_on_disk(found.piece, outputs, only_one, settings).notes == [
        "Trumpet 2 reads 'Trumpet 1', the piece has no 'Trumpet 3'",
        "Trumpet 3 reads 'Trumpet 1', the piece has no 'Trumpet 2'",
    ]


def test_the_mp3s_get_the_tags_of_the_settings_on_the_way(tmp_path):
    root = tmp_path / "band"
    settings = settings_in(root, band_name="Full band")
    cover = tmp_path / "cover.png"
    Image.new("RGB", (4, 4), "red").save(cover)
    settings.tags = TagSettings(album="Marches", artist="The Band", genre="Brass", cover=cover)
    built(tmp_path / "out")
    files(tmp_path / "out", "March - Trumpet 1 (slow).mp3")
    shutil.copy(DORICO_LIKE, tmp_path / "out" / "March.musicxml")

    def distribute():
        found = collect_on_disk([tmp_path / "out"], settings)
        checked = plan_on_disk(
            found.piece, found.outputs, found.parts, settings, musicxml=found.musicxml
        )
        execute(checked)
        return {copy.status for copy in checked.operations}

    def statuses():
        found = collect_on_disk([tmp_path / "out"], settings)
        checked = plan_on_disk(
            found.piece, found.outputs, found.parts, settings, musicxml=found.musicxml
        )
        return {
            copy.target.name: copy.status for copy in checked.operations if copy.section == "Drums"
        }

    def tags_of(path: Path) -> dict[str, str]:
        skipped = ("APIC:", "TXXX:X-Satz")
        return {
            key[:4]: str(frame) for key, frame in ID3(root / path).items() if key not in skipped
        }

    assert distribute() == {NEW}
    part = {
        "TIT2": "March",
        "TALB": "Marches – Trumpet 1",
        "TIT3": "Trumpet 1",
        "TIT1": "Trumpet 1",
        "GRP1": "Trumpet 1",
        "TPE1": "The Band",
        "TCON": "Brass",
        "TCOM": "arr. Somebody",
        "TCOP": "© Example Rights",
    }
    assert tags_of("Trumpet 1/Audio/March - Trumpet 1.mp3") == part
    slow = tags_of("Trumpet 1/Audio/March - Trumpet 1 (slow).mp3")
    assert (slow["TIT2"], slow["TALB"], slow["TIT3"]) == (
        "March (slow)",
        "Marches – Trumpet 1",
        "Trumpet 1 (slow)",
    )
    assert tags_of("Trumpet 1/Audio/March - Brass.mp3")["TALB"] == "Marches – Brass"
    band = tags_of("Drums/Audio/March - Full band.mp3")
    assert (band["TIT2"], band["TALB"], "TIT3" in band) == ("March", "Marches", False)
    picture = ID3(root / "Drums" / "Audio" / "March - Full band.mp3").getall("APIC")[0]
    assert picture.data == cover.read_bytes()
    assert (tmp_path / "out" / "March - Trumpet 1.mp3").read_text() == "March - Trumpet 1.mp3"
    assert (root / "Drums" / "Sheets" / "March - Snare.pdf").read_text() == "March - Snare.pdf"
    assert distribute() == {UNCHANGED}

    # A copy counts as up to date by its fingerprint: other settings or another source
    # make it out of date, and so does an MP3 tagged by somebody else.
    settings.tags.genre = "Marching band"
    assert statuses()["March - Full band.mp3"] == REPLACED
    assert statuses()["March - Snare.pdf"] == UNCHANGED
    distribute()
    (tmp_path / "out" / "March.mp3").write_text("louder")
    assert statuses()["March - Full band.mp3"] == REPLACED
    distribute()
    copy = root / "Drums" / "Audio" / "March - Full band.mp3"
    tags = ID3(copy)
    tags.delall("TXXX")
    tags.save(copy)
    assert statuses()["March - Full band.mp3"] == REPLACED


def test_a_cover_that_cannot_be_read_is_a_problem(tmp_path):
    settings = settings_in(tmp_path / "band")
    settings.tags = TagSettings(cover=tmp_path / "cover.gif")
    found = collect_on_disk(built(tmp_path / "out"), settings)

    problems = plan_on_disk(found.piece, found.outputs, found.parts, settings).problems

    assert len(problems) == 1 and problems[0].startswith(f"the cover {tmp_path / 'cover.gif'}")


def test_check_lists_the_problems_of_every_piece_and_the_leftovers(tmp_path):
    root = tmp_path / "band"
    settings = settings_in(root)
    current = tmp_path / "Current"
    built(current / "March")
    files(current / "Polka", "Polka.pdf")
    (current / "Empty").mkdir()
    files(root / "Trumpet 1" / "Sheets", "Polka.pdf", "Marhc - Trumpet 1.pdf")
    files(root / "Drums" / "Sheets", "March - Snare.pdf")
    files(root / "Drums" / "Old Waltz" / "Video", "VID-1.mp4")

    result = check_on_disk(current, settings)

    assert not result.ok
    assert [(piece.folder.name, piece.piece, piece.problems) for piece in result.pieces] == [
        ("Empty", "", ["found no PDF, MP3, MIDI or video of a piece"]),
        ("March", "March", []),
        (
            "Polka",
            "Polka",
            [
                f"Trumpet 1: {root / 'Trumpet 1' / 'Sheets' / 'Polka.pdf'} is no file X-Satz "
                "writes for 'Polka' there, rename or remove it"
            ],
        ),
    ]
    assert [(left.section, left.path.name, left.name, left.alike) for left in result.leftovers] == [
        ("Trumpet 1", "Marhc - Trumpet 1.pdf", "Marhc", "March"),
        ("Drums", "VID-1.mp4", "Old Waltz", ""),
    ]


def test_a_missing_section_folder_is_a_problem(tmp_path):
    settings = settings_in(tmp_path / "band")
    settings.sections.append(Section("Tuba", tmp_path / "band" / "Tuba", ["Tuba"]))

    assert plan_on_disk("March", [], PARTS, settings).problems == [
        f"Tuba: the folder {tmp_path / 'band' / 'Tuba'} does not exist"
    ]


@pytest.mark.parametrize("piece", ["", "A/B", " March"])
def test_a_piece_needs_a_name_that_can_stand_in_a_file_name(tmp_path, piece):
    assert (
        "cannot be the name of a piece"
        in plan_on_disk(piece, [], [], settings_in(tmp_path)).problems[0]
    )


def test_a_part_with_the_name_of_a_group_is_a_problem(tmp_path):
    settings = settings_in(tmp_path / "band")
    settings.sections[2].parts.append("Drums")

    assert plan_on_disk("March", [], ["Drums"], settings).problems == [
        "the part 'Drums' has the name of a group, the score or the band"
    ]


def test_copies_are_new_then_unchanged_then_replaced(tmp_path):
    root = tmp_path / "band"
    settings = settings_in(root)
    built(tmp_path / "out")

    def distribute():
        found = collect_on_disk([tmp_path / "out"], settings)
        checked = plan_on_disk(found.piece, found.outputs, found.parts, settings)
        execute(checked)
        return {copy.status for copy in checked.operations}

    assert distribute() == {NEW}
    assert (root / "Drums" / "Sheets" / "March - Snare.pdf").read_text() == "March - Snare.pdf"
    assert distribute() == {UNCHANGED}
    (tmp_path / "out" / "March.mp3").write_text("louder", encoding="utf-8")
    found = collect_on_disk([tmp_path / "out"], settings)
    copies = plan_on_disk(found.piece, found.outputs, found.parts, settings).operations
    band = {copy.section: copy.status for copy in copies if copy.target.name == "March.mp3"}
    assert band == dict.fromkeys(["Trumpet 1", "Trumpet 2", "Drums", "Conductor"], REPLACED)
    assert not [path for path in root.rglob("*") if path.name.startswith(".")]


def test_a_plan_alone_writes_nothing(tmp_path):
    root = tmp_path / "band"
    settings = settings_in(root)
    found = collect_on_disk(built(tmp_path / "out"), settings)

    assert plan_on_disk(found.piece, found.outputs, found.parts, settings).operations
    assert not [path for path in root.rglob("*") if path.is_file()]


def test_the_results_of_the_build_commands_become_outputs(tmp_path):
    score, part, mp3, mid = files(tmp_path, "March.pdf", "March - Snare.pdf", "a.mp3", "b.mid")
    rendered = RenderResult(tmp_path / "March.musicxml", [score], "")
    parts = PartsResult(score, [Part("Snare", part), Part("Tuba", tmp_path / "missing.pdf")], "")
    parts.groups = [Part("Drums", score), Part("Brass", tmp_path / "missing.pdf")]
    audio = AudioResult(score, mp3, mid, [PracticeFile("Snare", mp3, None)])
    audio.groups = [PracticeFile("Drums", mp3, mid)]

    assert outputs_of_render(rendered) == [Output(SCORE, score)]
    assert outputs_of_parts(parts) == [
        Output(PART, part, "Snare"),
        Output(GROUP_SCORE, score, "Drums"),
    ]
    assert outputs_of_audio(audio) == [
        Output(BAND, mp3),
        Output(BAND, mid),
        Output(PRACTICE, mp3, "Snare"),
        Output(GROUP_AUDIO, mp3, "Drums"),
        Output(GROUP_AUDIO, mid, "Drums"),
    ]


def listed(*paths: str, keys: dict[str, str] | None = None, stamps=None) -> Listing:
    """A listing of invented files and their folders, none of them on a disk.

    A path ending in "/" is a folder. ``keys`` and ``stamps`` give the key and the
    fingerprint of a file by its path.
    """
    keys, stamps = keys or {}, stamps or {}
    entries = []
    for path in paths:
        folder = path.endswith("/")
        pure = PurePath(path.rstrip("/"))
        entries += [Entry(parent, folder=True) for parent in pure.parents if parent.name]
        entries.append(Entry(pure, folder, key=keys.get(path), fingerprint=stamps.get(path)))
    return Listing(entries)


def pure_settings() -> DistributeSettings:
    sections = [
        Section("Trumpet 1", PurePath("band/Trumpet 1"), ["Trumpet 1"]),
        Section("Drums", PurePath("band/Drums"), ["Snare"], flat=False),
    ]
    return DistributeSettings(sections, pdf_path="Sheets", audio_path="Audio")


PURE_FILES = (
    "out/March - Trumpet 1.pdf",
    "out/March - Trumpet 1.mp3",
    "out/March - Snare.pdf",
    "out/March - Snare.mp3",
)
SECTIONS = ("band/Trumpet 1/", "band/Drums/")


def statuses(settings: DistributeSettings, listing: Listing) -> dict[str, str]:
    found = collect([PurePath("out")], settings, listing)
    planned = plan(found.piece, found.outputs, found.parts, settings, listing)
    assert not planned.problems
    return {o.target.as_posix(): o.status for o in planned.operations}


def test_a_plan_is_made_from_a_listing_alone():
    settings = pure_settings()
    listing = listed(*PURE_FILES, *SECTIONS)

    found = collect([PurePath("out")], settings, listing)
    planned = plan(found.piece, found.outputs, found.parts, settings, listing)

    assert found.piece == "March" and not planned.problems
    assert {(o.section, o.target.as_posix(), o.status) for o in planned.operations} == {
        ("Trumpet 1", "band/Trumpet 1/Sheets/March - Trumpet 1.pdf", "new"),
        ("Trumpet 1", "band/Trumpet 1/Audio/March - Trumpet 1.mp3", "new"),
        ("Drums", "band/Drums/March/Sheets/March - Snare.pdf", "new"),
        ("Drums", "band/Drums/March/Audio/March - Snare.mp3", "new"),
    }


def test_the_keys_of_the_listing_decide_whether_a_copy_is_unchanged():
    settings = pure_settings()
    source, target = "out/March - Snare.pdf", "band/Drums/March/Sheets/March - Snare.pdf"

    def status(keys: dict[str, str]) -> str:
        return statuses(settings, listed(*PURE_FILES, *SECTIONS, target, keys=keys))[target]

    assert status({}) == ""
    assert status({source: "a"}) == ""
    assert status({source: "a", target: "a"}) == "unchanged"
    assert status({source: "a", target: "b"}) == "replaced"


def test_an_mp3_with_tags_is_unchanged_when_its_fingerprint_is_the_one_it_would_get():
    settings = pure_settings()
    settings.tags = TagSettings(album="Marches")
    source, target = "out/March - Snare.mp3", "band/Drums/March/Audio/March - Snare.mp3"
    right = fingerprint("sound", Track("March", part="Snare"), settings.tags, None)

    def status(stamp: str | None) -> str:
        keys, stamps = {source: "sound", target: "other"}, {target: stamp}
        listing = listed(*PURE_FILES, *SECTIONS, target, keys=keys, stamps=stamps)
        return statuses(settings, listing)[target]

    assert status(right) == "unchanged"
    assert status("1:other") == "replaced"
    assert status(None) == "replaced"


def test_a_plan_goes_through_json_and_back():
    settings = pure_settings()
    settings.tags = TagSettings(album="Marches", cover=Path("cover.png"))
    listing = listed(*PURE_FILES, *SECTIONS)
    found = collect([PurePath("out")], settings, listing)
    planned = plan(found.piece, found.outputs, found.parts, settings, listing)
    planned.notes.append("a note")
    assert any(o.track == Track("March", part="Trumpet 1") for o in planned.operations)

    data = json.loads(json.dumps(planned.to_dict()))

    assert data["tags"]["cover"] == "cover.png"
    assert data["operations"][0]["action"] == "copy"
    assert Plan.from_dict(data) == planned


def test_a_check_is_made_from_a_listing_alone():
    settings = pure_settings()
    listing = listed(
        *(f"Current/March/{PurePath(path).name}" for path in PURE_FILES),
        "Current/Empty/",
        "band/Trumpet 1/Sheets/Polka - Trumpet 1.pdf",
        "band/Drums/",
    )

    result = check(PurePath("Current"), settings, listing)

    assert [(piece.folder.as_posix(), piece.piece) for piece in result.pieces] == [
        ("Current/Empty", ""),
        ("Current/March", "March"),
    ]
    assert [(left.name, left.path.as_posix()) for left in result.leftovers] == [
        ("Polka", "band/Trumpet 1/Sheets/Polka - Trumpet 1.pdf")
    ]
    data = json.loads(json.dumps(result.to_dict()))
    assert data["leftovers"][0]["path"] == "band/Trumpet 1/Sheets/Polka - Trumpet 1.pdf"
    assert data["pieces"][1]["folder"] == "Current/March"


def test_settings_from_a_dict_without_a_path_plan_on_a_relative_listing():
    data = {
        "distribute": {
            "pdf_path": "Sheets",
            "audio_path": "Audio",
            "sections": {
                "Trumpet 1": {"parts": ["Trumpet 1"]},
                "Drums": {"path": "Percussion", "parts": ["Snare"], "flat": False},
            },
        }
    }
    settings = settings_from_dict(data).distribute
    listing = listed(*PURE_FILES, "Trumpet 1/", "Percussion/")

    found = collect([PurePath("out")], settings, listing)
    planned = plan(found.piece, found.outputs, found.parts, settings, listing)

    assert not planned.problems
    assert {o.target.as_posix() for o in planned.operations} == {
        "Trumpet 1/Sheets/March - Trumpet 1.pdf",
        "Trumpet 1/Audio/March - Trumpet 1.mp3",
        "Percussion/March/Sheets/March - Snare.pdf",
        "Percussion/March/Audio/March - Snare.mp3",
    }
