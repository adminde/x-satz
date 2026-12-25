"""Where every bar stands on the pages of a PDF.

A player that shows the sheets can then play the bar a musician points at, and mark the bars
it plays. MuseScore exports the outline of every bar it draws. X-Satz writes them into the
document information of the PDF, so that they travel with the file and no viewer shows them,
unlike an attachment.
"""

from __future__ import annotations

import json
import subprocess
import xml.etree.ElementTree as ET
from dataclasses import astuple, dataclass
from pathlib import Path

import pymupdf

from xsatz import musescore
from xsatz.mscz import without_pauses

# The entry of the document information that holds the positions.
POSITIONS_KEY = "XSatzBars"
# MuseScore writes positions in units of its own, so many to a point of the PDF.
UNITS_PER_POINT = 200


@dataclass(frozen=True)
class BarPosition:
    """The outline of a bar in points from the top left corner of its page.

    ``index`` counts the bars of the score from 0, as the list of bar times in the MP3s does,
    because a score may give two bars the same number. A rest of several bars is drawn as one
    and stands under its first. ``page`` counts from 1.
    """

    index: int
    page: int
    x: float
    y: float
    width: float
    height: float


def bar_starts(data: str | bytes) -> list[int | None]:
    """When MuseScore first plays every bar it draws, in milliseconds, from its export ``data``.

    A bar that is never played, because the music jumps past it, has no time.
    """
    root = ET.fromstring(data)
    first: dict[str | None, int] = {}
    for event in root.findall("events/event"):
        first.setdefault(event.get("elid"), int(event.get("position", "0")))
    return [first.get(element.get("id")) for element in root.findall("elements/element")]


def read_export(data: str | bytes, score: list[int | None]) -> list[BarPosition]:
    """The positions in ``data``, MuseScore's export of a part or a score.

    ``score`` holds the start of every bar of the full score, as ``bar_starts`` reads it. The
    time tells which bar an outline shows. The order does not, because a part draws rests of
    several bars as one, and MuseScore decides on them only while it lays out the page. A bar
    that is never played is left out. Raises ValueError for an outline at a time at which no
    bar of the score starts, and when two bars of the score start at the same time.
    """
    index = {start: number for number, start in enumerate(score) if start is not None}
    if len(index) != sum(start is not None for start in score):
        raise ValueError("two bars of the score start at the same time")
    found = []
    elements = ET.fromstring(data).findall("elements/element")
    for element, start in zip(elements, bar_starts(data), strict=True):
        if start is None:
            continue
        if start not in index:
            raise ValueError(f"no bar of the score starts at {start} ms")
        outline = (float(element.get(key, "0")) / UNITS_PER_POINT for key in ("x", "y", "sx", "sy"))
        page = int(element.get("page", "0")) + 1
        found.append(BarPosition(index[start], page, *(round(value, 1) for value in outline)))
    return found


def write_positions(pdf: str | Path, positions: list[BarPosition]) -> None:
    """Write ``positions`` into the document information of ``pdf``, in place."""
    text = json.dumps([astuple(position) for position in positions], separators=(",", ":"))
    with pymupdf.open(pdf) as doc:
        kind, value = doc.xref_get_key(-1, "Info")
        if kind == "xref":
            info = int(value.split()[0])
        else:
            info = doc.get_new_xref()
            doc.update_object(info, "<<>>")
            doc.xref_set_key(-1, "Info", f"{info} 0 R")
        doc.xref_set_key(info, POSITIONS_KEY, pymupdf.get_pdf_str(text))
        doc.saveIncr()


def add_positions(
    score: Path, documents: list[tuple[Path, Path]], bars: int, work: Path
) -> list[bool]:
    """Write the positions of the bars into PDFs, in place, and tell which ones have them.

    ``score`` is MuseScore's file of the full score with ``bars`` bars, and ``documents`` holds
    pairs of MuseScore's file and the PDF exported from it. Whatever goes wrong here leaves
    the PDF as it is, because sheets without positions are still good sheets.
    """
    files = list(dict.fromkeys([score, *(file for file, _ in documents)]))
    exports = {file: work / f"positions-{number}.mpos" for number, file in enumerate(files)}
    job = work / "positions.json"
    try:
        entries = []
        for file, export in exports.items():
            even = export.with_suffix(".mscz")
            without_pauses(file, even)
            entries.append({"in": str(even), "out": str(export)})
        job.write_text(json.dumps(entries), encoding="utf-8")
        musescore.run(["-j", str(job)])
        starts = bar_starts(exports[score].read_bytes())
    except (OSError, ValueError, ET.ParseError, subprocess.TimeoutExpired):
        return [False] * len(documents)
    if len(starts) != bars:
        return [False] * len(documents)
    done = []
    for file, pdf in documents:
        try:
            write_positions(pdf, read_export(exports[file].read_bytes(), starts))
        except (OSError, ValueError, ET.ParseError, RuntimeError, pymupdf.mupdf.FzErrorBase):
            done.append(False)
        else:
            done.append(True)
    return done
