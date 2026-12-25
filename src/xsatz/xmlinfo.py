"""Overview of a MusicXML file: layout defaults, credits, parts, breaks, lyrics and
fingerings. Shows what Dorico actually exports. Also the timing of measures that the
stages before MuseScore share."""

from __future__ import annotations

import xml.etree.ElementTree as ET
import zipfile
from collections import Counter
from dataclasses import dataclass, field
from fractions import Fraction
from pathlib import Path


@dataclass
class PartInfo:
    name: str
    measures: int
    counts: Counter[str] = field(default_factory=Counter)


@dataclass
class ScoreInfo:
    path: Path
    scaling: tuple[str, str] | None = None  # (millimeters, tenths)
    page: dict[str, str] = field(default_factory=dict)
    fonts: dict[str, dict[str, str]] = field(default_factory=dict)
    credits: list[str] = field(default_factory=list)
    parts: list[PartInfo] = field(default_factory=list)


def load(path: Path) -> ET.Element:
    """Load MusicXML, uncompressed (.musicxml/.xml) or compressed (.mxl)."""
    if path.suffix.lower() == ".mxl":
        with zipfile.ZipFile(path) as z:
            container = ET.fromstring(z.read("META-INF/container.xml"))
            rootfile = container.find(".//rootfile")
            if rootfile is None:
                raise ValueError(f"{path}: no rootfile in the container")
            return ET.fromstring(z.read(rootfile.get("full-path", "")))
    return ET.parse(path).getroot()


def _text(el: ET.Element | None, xpath: str) -> str | None:
    found = el.find(xpath) if el is not None else None
    return found.text if found is not None and found.text else None


def analyze(path: str | Path) -> ScoreInfo:
    path = Path(path)
    root = load(path)
    info = ScoreInfo(path=path)

    defaults = root.find("defaults")
    if defaults is not None:
        mm, tenths = _text(defaults, "scaling/millimeters"), _text(defaults, "scaling/tenths")
        if mm and tenths:
            info.scaling = (mm, tenths)
        layout = {
            "page width": "page-layout/page-width",
            "page height": "page-layout/page-height",
            "left margin": "page-layout/page-margins/left-margin",
            "right margin": "page-layout/page-margins/right-margin",
            "top margin": "page-layout/page-margins/top-margin",
            "bottom margin": "page-layout/page-margins/bottom-margin",
            "system distance": "system-layout/system-distance",
            "staff distance": "staff-layout/staff-distance",
        }
        info.page = {k: v for k, x in layout.items() if (v := _text(defaults, x))}
        for tag in ("music-font", "word-font", "lyric-font"):
            if (el := defaults.find(tag)) is not None:
                info.fonts[tag] = dict(el.attrib)

    for credit in root.findall("credit"):
        words = " ".join(w.text.strip() for w in credit.findall("credit-words") if w.text)
        if words:
            info.credits.append(f"p.{credit.get('page', '1')}: {words}")

    names = {
        sp.get("id"): _text(sp, "part-name") or sp.get("id", "?")
        for sp in root.findall("part-list/score-part")
    }
    for part in root.findall("part"):
        measures = part.findall("measure")
        counts: Counter[str] = Counter()
        for m in measures:
            if (pr := m.find("print")) is not None:
                counts["new page"] += pr.get("new-page") == "yes"
                counts["new system"] += pr.get("new-system") == "yes"
            counts["notes"] += len(m.findall("note"))
            counts["lyrics"] += len(m.findall("note/lyric"))
            counts["fingerings"] += len(m.findall("note/notations/technical/fingering"))
            counts["words"] += len(m.findall("direction/direction-type/words"))
            counts["transpose"] += len(m.findall("attributes/transpose"))
        info.parts.append(PartInfo(names.get(part.get("id"), "?"), len(measures), counts))
    return info


def format_info(info: ScoreInfo) -> str:
    lines = [f"== {info.path}"]
    if info.scaling:
        lines.append(f"Scaling: {info.scaling[0]} mm = {info.scaling[1]} tenths")
    else:
        lines.append("No scaling in <defaults> - layout probably not exported.")
    lines += [f"{k}: {v}" for k, v in info.page.items()]
    lines += [f"{k}: {v}" for k, v in info.fonts.items()]
    lines += [f"Credit {c[:80]}" for c in info.credits]
    lines.append(f"\n{len(info.parts)} parts")
    for p in info.parts:
        detail = "  ".join(f"{k}: {v}" for k, v in p.counts.items() if v)
        lines.append(f"- {p.name:<22} measures {p.measures:>4}  {detail}")
    return "\n".join(lines)


def timeline(
    measure: ET.Element, divisions: int
) -> tuple[list[tuple[Fraction, ET.Element]], Fraction]:
    """Start of every note of a measure in quarters, and the length of the measure."""
    position = last = longest = Fraction(0)
    notes = []
    for child in measure:
        if child.tag not in ("note", "backup", "forward"):
            continue
        duration = Fraction(int(child.findtext("duration") or 0), divisions)
        if child.tag == "backup":
            position -= duration
            continue
        if child.tag == "forward":
            position += duration
        elif child.find("chord") is not None:
            notes.append((last, child))
        else:
            notes.append((position, child))
            last = position
            position += duration
        longest = max(longest, position)
    return notes, longest


def place_in_measure(measure: ET.Element, element: ET.Element, divisions: int) -> Fraction:
    """Where the direction ``element`` of ``measure`` stands, in quarters from its start.

    MusicXML writes a direction between the notes at its place, or anywhere before with an
    offset. An offset to before the measure counts as its start.
    """
    position = Fraction(0)
    for child in measure:
        if child is element:
            break
        if child.find("chord") is None and child.tag in ("note", "backup", "forward"):
            duration = Fraction(int(child.findtext("duration") or 0), divisions)
            position += -duration if child.tag == "backup" else duration
    return max(position + Fraction(element.findtext("offset") or 0) / divisions, Fraction(0))


def measure_divisions(measure: ET.Element, current: int) -> int:
    """The divisions of a quarter from ``measure`` on, ``current`` unless it sets new ones."""
    return int(measure.findtext("attributes/divisions") or current)


def set_divisions(measure: ET.Element, value: int) -> None:
    """Let ``measure`` divide a quarter into ``value`` from its start.

    Attributes after the first note, backup or forward change the measure from there on,
    so the divisions go into attributes before them, new ones if there are none.
    """
    attributes = None
    for child in measure:
        if child.tag in ("note", "backup", "forward"):
            break
        if child.tag == "attributes":
            attributes = child
            break
    if attributes is None:
        attributes = ET.Element("attributes")
        measure.insert(0, attributes)
    element = attributes.find("divisions")
    if element is None:
        element = ET.Element("divisions")
        attributes.insert(0, element)
    element.text = str(value)


def bar_lengths(root: ET.Element) -> list[Fraction]:
    """The length of every measure in quarters, the longest over all parts.

    A part may leave a measure empty, so its own measures do not tell where the next one
    starts.
    """
    lengths: list[Fraction] = []
    for part in root.findall("part"):
        divisions = 1
        for index, measure in enumerate(part.findall("measure")):
            divisions = measure_divisions(measure, divisions)
            length = timeline(measure, divisions)[1]
            if index < len(lengths):
                lengths[index] = max(lengths[index], length)
            else:
                lengths.append(length)
    return lengths
