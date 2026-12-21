import struct
import xml.etree.ElementTree as ET
from fractions import Fraction
from io import BytesIO

from mutagen.id3 import ID3

from xsatz.chapters import (
    Chapter,
    bar_starts,
    chapter_frames,
    chapters,
    milliseconds,
    repeats,
    tempo_map,
    titled_marks,
    with_chapters,
)
from xsatz.tags import TagSettings, Track, tagged

MP3 = b"\xff\xfb\x90\x00" + bytes(64)


def score(*measures: str) -> ET.Element:
    """A part of whole-note bars in 4/4 with one division per quarter."""
    bars = []
    for number, extra in enumerate(measures, start=1):
        attributes = "<attributes><divisions>1</divisions><time><beats>4</beats>"
        attributes += "<beat-type>4</beat-type></time></attributes>" if number == 1 else ""
        bars.append(
            f'<measure number="{number}">{attributes if number == 1 else ""}{extra}'
            "<note><pitch><step>C</step><octave>4</octave></pitch><duration>4</duration></note>"
            "</measure>"
        )
    return ET.fromstring(f'<score-partwise><part id="P1">{"".join(bars)}</part></score-partwise>')


def mark(number: str, title: str | None = None) -> str:
    words = f"<direction-type><words>{title}</words></direction-type>" if title else ""
    return (
        f"<direction><direction-type><rehearsal>{number}</rehearsal></direction-type>"
        f"{words}</direction>"
    )


def delta(value: int) -> bytes:
    """``value`` as a variable length number of MIDI."""
    out = [value & 0x7F]
    while value := value >> 7:
        out.insert(0, value & 0x7F | 0x80)
    return bytes(out)


def midi(division: int, tempi: list[tuple[int, int]]) -> bytes:
    """A MIDI file of one track that holds nothing but ``tempi`` as (tick, microseconds)."""
    events, last = b"", 0
    for tick, tempo in tempi:
        events += delta(tick - last) + b"\xff\x51\x03" + tempo.to_bytes(3, "big")
        last = tick
    events += b"\x00\xff\x2f\x00"
    header = b"MThd" + struct.pack(">IHHH", 6, 0, 1, division)
    return header + b"MTrk" + struct.pack(">I", len(events)) + events


def words(text: str) -> str:
    return f"<direction><direction-type><words>{text}</words></direction-type></direction>"


def test_only_rehearsal_marks_with_a_title_are_chapters():
    root = score(mark("1", "Intro"), "", mark("3"), mark("4", "Song"))

    assert titled_marks(root) == [(0, "Intro"), (3, "Song")]


def test_only_the_words_beside_the_mark_make_the_title():
    tempo = (
        "<direction><direction-type><words>Allegro</words></direction-type>"
        "<direction-type><metronome><beat-unit>quarter</beat-unit><per-minute>120</per-minute>"
        "</metronome></direction-type></direction>"
    )
    root = score(mark("1", "Song") + tempo + words("cresc."), words("Solo") + mark("2"))

    assert titled_marks(root) == [(0, "Song")]


def test_repeats_and_jumps_are_found():
    assert not repeats(score("", ""))
    assert repeats(score('<barline location="right"><repeat direction="backward"/></barline>'))
    assert repeats(score('<sound dalsegno="segno"/>'))


def test_bars_start_after_the_bars_before_them():
    assert bar_starts(score("", "", "")) == [Fraction(0), Fraction(4), Fraction(8), Fraction(12)]


def test_the_tempo_map_turns_quarters_into_milliseconds():
    division, changes = tempo_map(midi(96, [(0, 500_000), (96 * 4, 1_000_000)]))

    assert division == 96
    assert milliseconds(Fraction(4), division, changes) == 2000
    assert milliseconds(Fraction(6), division, changes) == 4000


def test_chapters_start_at_the_marks_and_the_first_at_the_beginning():
    root = score("", mark("2", "Intro"), "", mark("4", "Song"))

    found = chapters(titled_marks(root), root, midi(96, [(0, 500_000)]))

    assert found == [Chapter("Intro", 0, 6000), Chapter("Song", 6000, 8000)]


def test_an_empty_bar_lasts_as_long_as_its_time_signature():
    root = score("", "")
    second = root.find("part/measure[2]")
    second.remove(second.find("note"))
    second.insert(
        0,
        ET.fromstring(
            "<attributes><time><beats>3</beats><beat-type>4</beat-type></time></attributes>"
        ),
    )

    assert bar_starts(root) == [Fraction(0), Fraction(4), Fraction(7)]


def test_tempo_changes_are_found_among_other_events_in_every_track():
    first = (
        delta(0)
        + b"\xff\x03\x04Horn"  # a meta event
        + delta(0)
        + b"\xf0\x03\x7e\x7f\xf7"  # a system exclusive event
        + delta(0)
        + b"\xc0\x38"  # a program change has one data byte
        + delta(0)
        + b"\x90\x3c\x50"
        + delta(48)
        + b"\x3e\x64"  # running status
        + delta(48)
        + b"\x80\x3c\x00"
        + delta(0)
        + b"\xff\x2f\x00"
    )
    second = (
        delta(0)
        + b"\xff\x51\x03"
        + (500_000).to_bytes(3, "big")
        + delta(192)
        + b"\xff\x51\x03"
        + (250_000).to_bytes(3, "big")
        + delta(0)
        + b"\xff\x2f\x00"
    )
    data = b"MThd" + struct.pack(">IHHH", 6, 1, 2, 96)
    for track in (first, second):
        data += b"MTrk" + struct.pack(">I", len(track)) + track

    division, changes = tempo_map(data)

    assert (division, changes) == (96, [(0, 500_000), (192, 250_000)])
    assert milliseconds(Fraction(4), division, changes) == 1500


def test_music_without_titles_or_with_repeats_gets_no_chapters():
    plain = midi(96, [(0, 500_000)])
    untitled = score(mark("1"), "")
    assert chapters(titled_marks(untitled), untitled, plain) == []
    repeated = score(mark("1", "A"), '<barline><repeat direction="backward"/></barline>')
    assert chapters(titled_marks(repeated), repeated, plain) == []


def test_chapters_are_written_as_a_table_of_contents_and_chapter_frames():
    marks = [Chapter("Intro", 0, 6000), Chapter("Song", 6000, 8000)]

    tags = ID3(BytesIO(with_chapters(MP3, marks)))

    (toc,) = tags.getall("CTOC")
    assert toc.child_element_ids == ["chp0", "chp1"]
    found = sorted(tags.getall("CHAP"), key=lambda chap: chap.start_time)
    assert [(c.start_time, c.end_time, str(c.sub_frames["TIT2"])) for c in found] == [
        (0, 6000, "Intro"),
        (6000, 8000, "Song"),
    ]
    assert with_chapters(MP3, []) == MP3


def test_tagging_keeps_the_chapters_and_replaces_the_rest():
    marks = [Chapter("Intro", 0, 6000)]
    source = with_chapters(MP3, marks)

    copy = tagged(source, Track("March", part="Trumpet 1"), TagSettings(album="Marches"), None)

    assert len(chapter_frames(copy)) == 2
    assert str(ID3(BytesIO(copy))["TIT2"]) == "March"
