"""Chapter marks in the MP3s at the titled rehearsal marks of a piece (ADR 0010).

A medley names every song it holds with a section title at a rehearsal mark. Podcast players
show chapter marks of an MP3 as a list to jump to, so the musicians find a song without
searching. The marks are ID3 chapter frames (CHAP) with a table of contents (CTOC), written
by ``xsatz audio`` and kept when the MP3 is tagged on its way to a section.

MuseScore's command line gives no times of bars, so they are computed: the length of every
bar from the sounding copy of the MusicXML, the seconds from the tempo map of the MIDI that
MuseScore exports from the same score, which holds the tempo changes as MuseScore plays them.
"""

from __future__ import annotations

import struct
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from fractions import Fraction
from io import BytesIO

from mutagen.id3 import CHAP, CTOC, ID3, TIT2, CTOCFlags, ID3NoHeaderError

from xsatz.xmlinfo import bar_lengths

# Microseconds per quarter until the MIDI says otherwise, 120 quarters per minute.
DEFAULT_TEMPO = 500_000
# The element id of the table of contents. Players find it by its flag, not by its name.
TOC_ID = "toc"


@dataclass(frozen=True)
class Chapter:
    title: str
    start_ms: int
    end_ms: int


def titled_marks(root: ET.Element) -> list[tuple[int, str]]:
    """The index of every bar with a rehearsal mark and a section title, and the title.

    ``root`` is the MusicXML as Dorico exports it, before ``xsatz.prepare`` splits its
    directions. Dorico writes a section title in the same direction as its rehearsal mark,
    so only the words of that direction make the title. Other texts in the bar, such as a
    tempo text or "Solo", do not. A rehearsal mark without words is a mark to count bars by,
    not a section.
    """
    marks: dict[int, str] = {}
    for part in root.findall("part"):
        for index, measure in enumerate(part.findall("measure")):
            if index in marks:
                continue
            for direction in measure.findall("direction"):
                if direction.find("direction-type/rehearsal") is None:
                    continue
                words = [
                    w.text.strip()
                    for w in direction.findall("direction-type/words")
                    if w.text and w.text.strip()
                ]
                if words:
                    marks[index] = " ".join(words)
                    break
    return sorted(marks.items())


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


def chapters(marks: list[tuple[int, str]], root: ET.Element, midi: bytes) -> list[Chapter]:
    """The chapters at ``marks`` in ``root``, a sounding copy, as MuseScore plays it in ``midi``.

    ``marks`` are bar indices of ``root`` with their titles. A chapter starts at every mark
    and ends at the next one or at the end of the music. The first chapter starts at the
    beginning, so that it holds the count-in and any bars before its mark. Music that
    repeats or jumps gets no chapters. Raises ValueError for a MIDI file without quarters.
    """
    if not marks or repeats(root):
        return []
    starts = bar_starts(root)
    division, changes = tempo_map(midi)
    times = [milliseconds(starts[index], division, changes) for index, _ in marks]
    times[0] = 0
    times.append(milliseconds(starts[-1], division, changes))
    return [
        Chapter(title, times[number], times[number + 1]) for number, (_, title) in enumerate(marks)
    ]


def with_chapters(data: bytes, marks: list[Chapter]) -> bytes:
    """The bytes of the MP3 ``data`` with ``marks`` as its chapters, other tags kept.

    Earlier chapters go. Without marks the MP3 comes back unchanged.
    """
    if not marks:
        return data
    try:
        tags = ID3(BytesIO(data))
    except ID3NoHeaderError:
        tags = ID3()
    tags.delall("CHAP")
    tags.delall("CTOC")
    ids = [f"chp{number}" for number in range(len(marks))]
    tags.add(
        CTOC(
            element_id=TOC_ID,
            flags=CTOCFlags.TOP_LEVEL | CTOCFlags.ORDERED,
            child_element_ids=ids,
            sub_frames=[],
        )
    )
    for element_id, mark in zip(ids, marks, strict=True):
        tags.add(
            CHAP(
                element_id=element_id,
                start_time=mark.start_ms,
                end_time=mark.end_ms,
                sub_frames=[TIT2(encoding=1, text=mark.title)],
            )
        )
    out = BytesIO(data)
    tags.save(out, v1=0, v2_version=3)
    return out.getvalue()


def chapter_frames(data: bytes) -> list:
    """The chapter frames and the table of contents of the MP3 ``data``, empty without."""
    try:
        tags = ID3(BytesIO(data))
    except ID3NoHeaderError:
        return []
    return [*tags.getall("CTOC"), *tags.getall("CHAP")]
