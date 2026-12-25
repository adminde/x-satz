"""The times of the bars and the rehearsal marks of a piece in its MP3s.

A musician practises from a bar on, and a player that knows when every bar starts can jump
there. The rehearsal marks become ID3 chapter frames (CHAP) with a table of contents (CTOC),
which podcast players list to jump to and a player can show on its time line. A medley names
its songs with a section title at a rehearsal mark, which the chapter carries as well. The
times of all bars go into a text frame of their own (TXXX), because many players list every
chapter frame of an MP3 and a hundred bars would bury the rehearsal marks. The tempo marks
go into another one, so that a player can show and set the tempo as the score writes it.
``xsatz audio`` writes them all, and they are kept when the MP3 is tagged on its way to a
section.

MuseScore's command line gives no times of bars, so they are computed: the length of every
bar from the sounding copy of the MusicXML, the seconds from the tempo map of the MIDI that
MuseScore exports from the same score, which holds the tempo changes as MuseScore plays them.
"""

from __future__ import annotations

import json
import re
import struct
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from fractions import Fraction
from io import BytesIO

from mutagen import MutagenError
from mutagen.id3 import CHAP, CTOC, ID3, TIT2, TXXX, CTOCFlags, ID3NoHeaderError

from xsatz.xmlinfo import bar_lengths, measure_divisions, place_in_measure

# Microseconds per quarter until the MIDI says otherwise, 120 quarters per minute.
DEFAULT_TEMPO = 500_000
# The element id of the table of contents. Players find it by its flag, not by its name.
TOC_ID = "toc"
# The description of the text frame that holds the times of the bars.
BARS_FRAME = "X-Satz bars"
# The description of the text frame that holds the tempo marks.
TEMPI_FRAME = "X-Satz tempi"
# The number of a tempo mark, which may stand in a text such as "ca. 72".
PER_MINUTE = re.compile(r"\d+(?:[.,]\d+)?")


@dataclass(frozen=True)
class Chapter:
    """A rehearsal mark, named after its mark and the section title beside it, if any."""

    title: str
    start_ms: int
    end_ms: int


@dataclass(frozen=True)
class Bar:
    """A bar, by the number the score gives it.

    The bars come in the order they are played. A score may give two bars the same number,
    when its numbering starts again, so a number can stand for more than one bar.
    """

    number: str
    start_ms: int
    end_ms: int


@dataclass(frozen=True)
class Tempo:
    """A tempo mark as the score writes it: so many beats of a note value per minute.

    ``beat`` is the note value as MusicXML names it, such as "quarter", with ``dots`` dots.
    """

    start_ms: int
    per_minute: float
    beat: str
    dots: int


@dataclass(frozen=True)
class Timing:
    bars: list[Bar]
    chapters: list[Chapter]
    tempi: list[Tempo] = field(default_factory=list)


def rehearsal_marks(root: ET.Element) -> list[tuple[int, str]]:
    """The index of every bar with a rehearsal mark, and the name of its chapter.

    The name is the mark, followed by the section title if one stands beside it, as in
    "30 – Finale". ``root`` is the MusicXML as Dorico exports it, before ``xsatz.prepare``
    splits its directions. Dorico writes a section title in the same direction as its
    rehearsal mark, so only the words of that direction make the title. Other texts in the
    bar, such as a tempo text or "Solo", do not.
    """
    marks: dict[int, str] = {}
    for part in root.findall("part"):
        for index, measure in enumerate(part.findall("measure")):
            if index in marks:
                continue
            for direction in measure.findall("direction"):
                rehearsal = direction.find("direction-type/rehearsal")
                if rehearsal is None:
                    continue
                label = (rehearsal.text or "").strip() or measure.get("number") or str(index + 1)
                words = [
                    w.text.strip()
                    for w in direction.findall("direction-type/words")
                    if w.text and w.text.strip()
                ]
                marks[index] = " – ".join([label, " ".join(words)] if words else [label])
                break
    return sorted(marks.items())


def tempo_marks(root: ET.Element) -> list[tuple[int, Fraction, str, int, float]]:
    """Every tempo mark of the score: the index of its bar, its place in the bar in quarters,
    its note value with the number of dots, and the beats per minute.

    Several parts may carry the same mark, which counts once. A mark without a number, such
    as one that sets two note values equal, names no tempo and is left out, and so is one with
    an offset that is no number.
    """
    marks: dict[tuple[int, Fraction], tuple[str, int, float]] = {}
    for part in root.findall("part"):
        divisions = 1
        for index, measure in enumerate(part.findall("measure")):
            divisions = measure_divisions(measure, divisions)
            for direction in measure.findall("direction"):
                metronome = direction.find("direction-type/metronome")
                if metronome is None:
                    continue
                number = PER_MINUTE.search(metronome.findtext("per-minute") or "")
                if number is None:
                    continue
                try:
                    place = (index, place_in_measure(measure, direction, divisions))
                except ValueError:
                    continue
                value = float(number.group().replace(",", "."))
                beat = metronome.findtext("beat-unit") or "quarter"
                dots = len(metronome.findall("beat-unit-dot"))
                marks.setdefault(place, (beat, dots, int(value) if value.is_integer() else value))
    return [(*place, *mark) for place, mark in sorted(marks.items())]


def bar_numbers(root: ET.Element) -> list[str]:
    """The number the score gives every bar, as the first part writes it."""
    first = root.find("part")
    return [m.get("number", "") for m in first.findall("measure")] if first is not None else []


def repeats(root: ET.Element) -> bool:
    """Whether the music plays a bar twice or jumps, so that bars and times do not map."""
    for measure in root.iter("measure"):
        if measure.find("barline/repeat") is not None or measure.find("barline/ending") is not None:
            return True
        for sound in measure.iter("sound"):
            if any(sound.get(key) for key in ("dacapo", "dalsegno", "tocoda", "fine")):
                return True
    return False


def bar_starts(root: ET.Element) -> list[Fraction]:
    """Where every bar starts, in quarters from the start of the music.

    A bar that no part fills is as long as its time signature, as MuseScore plays it.
    """
    starts, position = [], Fraction(0)
    first = root.find("part")
    signatures = first.findall("measure") if first is not None else []
    bar = Fraction(4)
    for index, length in enumerate(bar_lengths(root)):
        if index < len(signatures):
            beats = signatures[index].findtext("attributes/time/beats")
            beat_type = signatures[index].findtext("attributes/time/beat-type")
            if beats and beat_type and beats.isdigit() and beat_type.isdigit():
                bar = Fraction(int(beats) * 4, int(beat_type))
        starts.append(position)
        position += length or bar
    starts.append(position)
    return starts


def _number(data: bytes, position: int) -> tuple[int, int]:
    value = 0
    while True:
        byte = data[position]
        position += 1
        value = (value << 7) | (byte & 0x7F)
        if not byte & 0x80:
            return value, position


def tempo_map(data: bytes) -> tuple[int, list[tuple[int, int]]]:
    """Ticks per quarter and every tempo change of a MIDI file as (tick, microseconds).

    Raises ValueError for a file that is no standard MIDI file or counts in SMPTE frames.
    """
    if data[:4] != b"MThd" or len(data) < 14:
        raise ValueError("not a standard MIDI file")
    division = struct.unpack(">H", data[12:14])[0]
    if division & 0x8000:
        raise ValueError("a MIDI file in SMPTE time has no quarters")
    changes: list[tuple[int, int]] = []
    position = 8 + struct.unpack(">I", data[4:8])[0]
    while position + 8 <= len(data):
        kind = data[position : position + 4]
        end = position + 8 + struct.unpack(">I", data[position + 4 : position + 8])[0]
        position += 8
        tick, status = 0, 0
        while kind == b"MTrk" and position < end:
            delta, position = _number(data, position)
            tick += delta
            byte = data[position]
            if byte == 0xFF:
                meta = data[position + 1]
                length, position = _number(data, position + 2)
                if meta == 0x51 and length == 3:
                    changes.append((tick, int.from_bytes(data[position : position + 3], "big")))
                position += length
                continue
            if byte in (0xF0, 0xF7):
                length, position = _number(data, position + 1)
                position += length
                continue
            if byte & 0x80:
                status = byte
                position += 1
            position += 1 if status & 0xF0 in (0xC0, 0xD0) else 2
        position = end
    changes.sort(key=lambda change: change[0])
    return division, changes


def milliseconds(quarters: Fraction, division: int, changes: list[tuple[int, int]]) -> int:
    """The time at ``quarters`` from the start, under the tempo changes of a MIDI file."""
    target = quarters * division
    micros, tick, tempo = Fraction(0), Fraction(0), DEFAULT_TEMPO
    for at, value in changes:
        if at >= target:
            break
        micros += (at - tick) * tempo / division
        tick, tempo = Fraction(at), value
    micros += (target - tick) * tempo / division
    return round(micros / 1000)


def timing(source: ET.Element, root: ET.Element, count_in_bars: int, midi: bytes) -> Timing | None:
    """When every bar of ``source`` and every rehearsal mark starts, as ``midi`` plays ``root``.

    ``root`` is the sounding copy of ``source`` with ``count_in_bars`` bars of count-in in
    front, and ``midi`` the MIDI MuseScore exports from it. The count-in belongs to no bar.
    A chapter starts at the bar of its mark. A mark on the first bar starts at the
    beginning, so that its chapter holds the count-in, and so does a tempo mark at the start
    of the music, because the count-in plays in its tempo. Music that repeats or jumps gets
    None, because a bar then plays at two times. Raises ValueError for a MIDI file without
    quarters.
    """
    if repeats(root):
        return None
    division, changes = tempo_map(midi)
    quarters = bar_starts(root)
    times = [milliseconds(start, division, changes) for start in quarters]
    numbers = bar_numbers(source)[: len(times) - 1 - count_in_bars]
    bars = [
        Bar(number, times[count_in_bars + index], times[count_in_bars + index + 1])
        for index, number in enumerate(numbers)
    ]
    marks = [(index, name) for index, name in rehearsal_marks(source) if index < len(bars)]
    starts = [bars[index].start_ms for index, _ in marks]
    if marks and marks[0][0] == 0:
        starts[0] = 0
    starts.append(times[-1])
    chapters = [Chapter(name, starts[n], starts[n + 1]) for n, (_, name) in enumerate(marks)]
    tempi = [
        Tempo(
            milliseconds(quarters[count_in_bars + index] + place, division, changes)
            if (index, place) != (0, 0)
            else 0,
            per_minute,
            beat,
            dots,
        )
        for index, place, beat, dots, per_minute in tempo_marks(source)
        if index < len(bars)
    ]
    return Timing(bars, chapters, tempi)


def with_timing(data: bytes, found: Timing) -> bytes:
    """The bytes of the MP3 ``data`` with the times of ``found``, other tags kept.

    The rehearsal marks become chapters, the bars and the tempo marks a text frame each.
    Earlier ones go.
    """
    try:
        tags = ID3(BytesIO(data))
    except ID3NoHeaderError:
        tags = ID3()
    tags.delall("CHAP")
    tags.delall("CTOC")
    tags.delall(f"TXXX:{BARS_FRAME}")
    tags.delall(f"TXXX:{TEMPI_FRAME}")
    ids = [f"chp{number}" for number in range(len(found.chapters))]
    if ids:
        tags.add(
            CTOC(
                element_id=TOC_ID,
                flags=CTOCFlags.TOP_LEVEL | CTOCFlags.ORDERED,
                child_element_ids=ids,
                sub_frames=[],
            )
        )
    for element_id, chapter in zip(ids, found.chapters, strict=True):
        tags.add(
            CHAP(
                element_id=element_id,
                start_time=chapter.start_ms,
                end_time=chapter.end_ms,
                sub_frames=[TIT2(encoding=1, text=chapter.title)],
            )
        )
    bars = [[bar.number, bar.start_ms, bar.end_ms] for bar in found.bars]
    tempi = [[t.start_ms, t.per_minute, t.beat, t.dots] for t in found.tempi]
    for name, rows in ((BARS_FRAME, bars), (TEMPI_FRAME, tempi)):
        if rows:
            text = json.dumps(rows, separators=(",", ":"))
            tags.add(TXXX(encoding=0, desc=name, text=text))
    out = BytesIO(data)
    tags.save(out, v1=0, v2_version=3)
    return out.getvalue()


def read_timing(data: bytes) -> Timing | None:
    """The times that ``xsatz audio`` wrote into the MP3 ``data``, None if there are none.

    Chapters that other programs wrote, outside the table of contents of X-Satz, are left
    out. Raises ValueError for a tag or a frame of bars or tempi that cannot be read.
    """
    try:
        tags = ID3(BytesIO(data))
    except ID3NoHeaderError:
        return None
    except MutagenError as exc:
        raise ValueError(f"the ID3 tag cannot be read: {exc}") from exc
    try:
        bars = [Bar(str(n), int(s), int(e)) for n, s, e in _rows(tags, BARS_FRAME)]
        tempi = [Tempo(int(s), p, str(b), int(d)) for s, p, b, d in _rows(tags, TEMPI_FRAME)]
    except (ValueError, TypeError, IndexError) as exc:
        raise ValueError(f"the times of the bars or the tempo marks cannot be read: {exc}") from exc
    toc = tags.get(f"CTOC:{TOC_ID}")
    found = [tags.get(f"CHAP:{element_id}") for element_id in toc.child_element_ids] if toc else []
    chapters = [
        Chapter(str(chap.sub_frames.get("TIT2", "")), chap.start_time, chap.end_time)
        for chap in found
        if chap is not None
    ]
    return Timing(bars, chapters, tempi) if bars or chapters else None


def _rows(tags: ID3, name: str) -> list:
    """The rows of the text frame ``name``, none without it."""
    frame = tags.get(f"TXXX:{name}")
    return json.loads(frame.text[0]) if frame else []


def timing_frames(data: bytes) -> list:
    """The frames of the MP3 ``data`` with the times of its bars, rehearsal and tempo marks."""
    try:
        tags = ID3(BytesIO(data))
    except ID3NoHeaderError:
        return []
    kinds = ("CTOC", "CHAP", f"TXXX:{BARS_FRAME}", f"TXXX:{TEMPI_FRAME}")
    return [frame for kind in kinds for frame in tags.getall(kind)]
