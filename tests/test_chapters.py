import struct
import xml.etree.ElementTree as ET
from fractions import Fraction
from io import BytesIO

import pytest
from mutagen.id3 import CHAP, ID3, TXXX

from xsatz.chapters import (
    BARS_FRAME,
    TEMPI_FRAME,
    Bar,
    Chapter,
    Tempo,
    Timing,
    bar_starts,
    milliseconds,
    read_timing,
    rehearsal_marks,
    repeats,
    tempo_map,
    tempo_marks,
    timing,
    timing_frames,
    with_timing,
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


def metronome(per_minute: str, beat: str = "quarter", dots: int = 0) -> str:
    return (
        f"<direction><direction-type><metronome><beat-unit>{beat}</beat-unit>"
        f"{'<beat-unit-dot/>' * dots}<per-minute>{per_minute}</per-minute></metronome>"
        "</direction-type></direction>"
    )


def test_every_rehearsal_mark_is_a_chapter_with_its_title_if_it_has_one():
    root = score(mark("1", "Intro"), "", mark("3"), mark("4", "Song"), mark(""))

    # A mark without text takes the number of its bar.
    assert rehearsal_marks(root) == [(0, "1 – Intro"), (2, "3"), (3, "4 – Song"), (4, "5")]


def test_only_the_words_beside_the_mark_make_the_title():
    tempo = (
        "<direction><direction-type><words>Allegro</words></direction-type>"
        "<direction-type><metronome><beat-unit>quarter</beat-unit><per-minute>120</per-minute>"
        "</metronome></direction-type></direction>"
    )
    root = score(mark("1", "Song") + tempo + words("cresc."), words("Solo") + mark("2"))

    assert rehearsal_marks(root) == [(0, "1 – Song"), (1, "2")]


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


def test_every_bar_is_timed_and_every_chapter_starts_at_its_bar():
    root = score("", mark("2", "Intro"), "", mark("4"))

    found = timing(root, root, 0, midi(96, [(0, 500_000)]))

    assert found.bars == [
        Bar("1", 0, 2000),
        Bar("2", 2000, 4000),
        Bar("3", 4000, 6000),
        Bar("4", 6000, 8000),
    ]
    # Only a mark on the first bar would start at the beginning, with the count-in.
    assert found.chapters == [Chapter("2 – Intro", 2000, 6000), Chapter("4", 6000, 8000)]


def test_the_count_in_belongs_to_no_bar():
    source = score(mark("1", "Intro"), mark("2"))
    sounding = score("", "", "")

    found = timing(source, sounding, 1, midi(96, [(0, 500_000)]))

    assert found.bars == [Bar("1", 2000, 4000), Bar("2", 4000, 6000)]
    assert found.chapters == [Chapter("1 – Intro", 0, 4000), Chapter("2", 4000, 6000)]


def test_every_tempo_mark_is_read_with_its_place_and_its_beat():
    note = "<note><duration>1</duration></note>"
    chord = "<note><chord/><duration>1</duration></note>"
    root = score(
        metronome("108"),
        note + chord + note + metronome("ca. 72.5", "eighth", 1),
        metronome("fast"),
        "<direction><direction-type><metronome><beat-unit>quarter</beat-unit>"
        "<beat-unit>half</beat-unit></metronome></direction-type></direction>",
        metronome("60", "half").replace("</direction>", "<offset>2</offset></direction>"),
    )

    # A mark without a number, and one that sets two notes equal, name no tempo.
    assert tempo_marks(root) == [
        (0, Fraction(0), "quarter", 0, 108),
        (1, Fraction(2), "eighth", 1, 72.5),
        (4, Fraction(2), "half", 0, 60),
    ]


def test_odd_tempo_marks_are_read_as_far_as_they_can_be():
    before = metronome("80").replace("</direction>", "<offset>-1</offset></direction>")
    broken = metronome("90").replace("</direction>", "<offset>soon</offset></direction>")

    assert tempo_marks(score(before, broken, metronome("72,5"))) == [
        (0, 0, "quarter", 0, 80),
        (2, 0, "quarter", 0, 72.5),
    ]


def test_a_tempo_mark_in_several_parts_counts_once():
    root = score(metronome("100"), "")
    second = score(metronome("100"), metronome("80")).find("part")
    second.set("id", "P2")
    root.append(second)

    assert tempo_marks(root) == [(0, 0, "quarter", 0, 100), (1, 0, "quarter", 0, 80)]


def test_every_tempo_mark_starts_where_it_stands():
    source = score(metronome("120"), "", metronome("60"))
    played = score("", metronome("120"), "", metronome("60"))

    found = timing(source, played, 1, midi(480, [(0, 500_000), (3 * 1920, 1_000_000)]))

    # The first tempo holds for the count-in as well, which plays in the tempo of bar 1.
    assert found.tempi == [Tempo(0, 120, "quarter", 0), Tempo(6000, 60, "quarter", 0)]


def test_a_tempo_later_than_the_first_bar_starts_there():
    root = score("", metronome("60"))

    found = timing(root, root, 0, midi(480, [(1920, 1_000_000)]))

    assert found.tempi == [Tempo(2000, 60, "quarter", 0)]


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


def test_music_without_marks_gets_bars_and_music_with_repeats_nothing():
    plain = midi(96, [(0, 500_000)])
    unmarked = score("", "")
    assert timing(unmarked, unmarked, 0, plain) == Timing(
        [Bar("1", 0, 2000), Bar("2", 2000, 4000)], []
    )
    repeated = score(mark("1", "A"), '<barline><repeat direction="backward"/></barline>')
    assert timing(repeated, repeated, 0, plain) is None


TIMES = Timing(
    [Bar("1", 0, 2000), Bar("2", 2000, 4000), Bar("3", 4000, 6000)],
    [Chapter("1 – Intro", 0, 2000), Chapter("2", 2000, 6000)],
    [Tempo(0, 120, "quarter", 0)],
)


def test_the_marks_are_chapters_and_the_bars_a_text_frame():
    data = with_timing(MP3, TIMES)

    tags = ID3(BytesIO(data))
    (toc,) = tags.getall("CTOC")
    assert toc.child_element_ids == ["chp0", "chp1"]
    # Only the rehearsal marks are chapters, so that players list them alone.
    assert len(tags.getall("CHAP")) == 2
    assert read_timing(data) == TIMES
    assert read_timing(MP3) is None


def test_the_tempi_are_a_text_frame_that_is_read_again():
    found = Timing(
        [Bar("1", 0, 2000)], [], [Tempo(0, 108, "quarter", 0), Tempo(900, 72.5, "eighth", 1)]
    )

    data = with_timing(MP3, found)

    text = ID3(BytesIO(data)).get(f"TXXX:{TEMPI_FRAME}").text[0]
    assert text == '[[0,108,"quarter",0],[900,72.5,"eighth",1]]'
    assert read_timing(data) == found
    assert read_timing(with_timing(data, Timing(found.bars, []))).tempi == []


def test_music_without_marks_gets_no_table_of_contents():
    data = with_timing(MP3, Timing([Bar("1", 0, 2000)], []))

    assert ID3(BytesIO(data)).getall("CTOC") == []
    assert read_timing(data) == Timing([Bar("1", 0, 2000)], [])


def test_writing_again_replaces_the_earlier_times():
    shorter = Timing([Bar("1", 0, 1000)], [Chapter("1", 0, 1000)])

    data = with_timing(with_timing(MP3, TIMES), shorter)

    assert read_timing(data) == shorter
    assert len(timing_frames(data)) == 3


def test_foreign_chapters_are_left_out_and_broken_bars_refused():
    tags = ID3()
    tags.add(CHAP(element_id="ad", start_time=0, end_time=1000, sub_frames=[]))
    tags.add(TXXX(encoding=0, desc=BARS_FRAME, text="[[1, 2]]"))
    out = BytesIO(MP3)
    tags.save(out, v1=0, v2_version=3)

    with pytest.raises(ValueError):
        read_timing(out.getvalue())
    tags.delall(f"TXXX:{BARS_FRAME}")
    out = BytesIO(MP3)
    tags.save(out, v1=0, v2_version=3)
    assert read_timing(out.getvalue()) is None


def test_tagging_keeps_the_times_and_replaces_the_rest():
    source = with_timing(MP3, TIMES)

    copy = tagged(source, Track("March", part="Trumpet 1"), TagSettings(album="Marches"), None)

    assert read_timing(copy) == TIMES
    assert str(ID3(BytesIO(copy))["TIT2"]) == "March"
