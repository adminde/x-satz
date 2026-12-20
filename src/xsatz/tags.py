"""Tags of the MP3s that are distributed to the sections (ADR 0011).

A player shows the tags instead of the file name. The title is the piece, with the label of
a variant in brackets, so that two files of one part in one album can be told apart. The
part goes into the album, so that every player, also on a phone or in a car,
shows the practice files of one part as one album, and into the subtitle and the grouping
for the programs that show those. The tags are written into the copy, the source keeps its
own.
"""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path

import pymupdf
from mutagen.id3 import (
    APIC,
    GRP1,
    ID3,
    TALB,
    TCOM,
    TCON,
    TCOP,
    TIT1,
    TIT2,
    TIT3,
    TPE1,
    TPE2,
    PictureType,
)
from PIL import Image

# Side of a cover drawn from an SVG, in pixels, and the share of it the drawing fills.
# Players show covers small and square, and a larger picture only makes every MP3 heavier.
COVER_SIZE = 600
COVER_FILL = 0.9
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}


@dataclass
class TagSettings:
    album: str = ""
    artist: str = ""
    album_artist: str = ""
    genre: str = ""
    # PNG, JPEG or SVG of the cover. An SVG is drawn as a PNG.
    cover: Path | None = None


@dataclass(frozen=True)
class Track:
    """What the tags of one MP3 say beyond the settings."""

    # The name of the piece.
    title: str
    # The part or group the file plays, empty for the whole band.
    part: str = ""
    # The label of a variant, such as "slow".
    variant: str = ""
    # The arranger lines and the copyright of the MusicXML of the piece, if there is one.
    arrangers: tuple[str, ...] = ()
    rights: str = ""


@dataclass(frozen=True)
class Cover:
    mime: str
    data: bytes


def load_cover(path: str | Path) -> Cover:
    """The picture at ``path`` as a cover, an SVG drawn as a square PNG on white."""
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix in IMAGE_TYPES:
        return Cover(IMAGE_TYPES[suffix], path.read_bytes())
    if suffix != ".svg":
        raise ValueError(f"{path}: a cover has to be a PNG, JPEG or SVG")
    with pymupdf.open(path) as document:
        page = document[0]
        zoom = COVER_SIZE * COVER_FILL / max(page.rect.width, page.rect.height)
        pixmap = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
    drawing = Image.open(BytesIO(pixmap.tobytes("png")))
    square = Image.new("RGB", (COVER_SIZE, COVER_SIZE), "white")
    square.paste(drawing, ((COVER_SIZE - drawing.width) // 2, (COVER_SIZE - drawing.height) // 2))
    out = BytesIO()
    square.save(out, "PNG")
    return Cover("image/png", out.getvalue())


def tagged(source: Path, track: Track, settings: TagSettings, cover: Cover | None) -> bytes:
    """The bytes of the MP3 ``source`` with its tags replaced by those of ``track``.

    The whole band gets the album of the settings, a part or group "<album> – <part>". All
    earlier tags go, the ID3v1 tag at the end as well, so that no player shows an old title.
    No track numbers and no year. The tags are written as ID3v2.3, which every player reads.
    """
    data = BytesIO(source.read_bytes())
    album = settings.album
    if track.part:
        album = f"{album} – {track.part}" if album else track.part
    subtitle = f"{track.part} ({track.variant})" if track.part and track.variant else track.part
    tags = ID3()
    for frame, value in (
        (TIT2, f"{track.title} ({track.variant})" if track.variant else track.title),
        (TALB, album),
        (TIT3, subtitle),
        (TIT1, track.part),
        (GRP1, track.part),
        (TPE1, settings.artist),
        (TPE2, settings.album_artist),
        (TCON, settings.genre),
        (TCOP, track.rights),
    ):
        if value:
            tags.add(frame(encoding=1, text=value))
    if track.arrangers:
        tags.add(TCOM(encoding=1, text=list(track.arrangers)))
    if cover is not None:
        front = PictureType.COVER_FRONT
        tags.add(APIC(encoding=1, mime=cover.mime, type=front, desc="", data=cover.data))
    tags.save(data, v1=0, v2_version=3)
    return data.getvalue()
