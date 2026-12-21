"""Tags of the MP3s that are distributed to the sections (ADR 0011).

A player shows the tags instead of the file name. The title is the piece, with the label of
a variant in brackets, so that two files of one part in one album can be told apart. The
part goes into the album, so that every player, also on a phone or in a car,
shows the practice files of one part as one album, and into the subtitle and the grouping
for the programs that show those. The tags are written into the copy, the source keeps its
own.

Every tagged MP3 carries a fingerprint of what made it: the content of the source, the tags
and the cover. A copy is up to date when its fingerprint is the one its source would get
now, so a copy is compared by reading its tag alone, without the source and without
tagging it again. This lets an application that keeps the files elsewhere compare them as
well, with the key of the source and the first bytes of the copy.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import astuple, dataclass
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
    TXXX,
    ID3NoHeaderError,
    PictureType,
)
from PIL import Image

from xsatz.chapters import timing_frames

# Side of a cover drawn from an SVG, in pixels, and the share of it the drawing fills.
# Players show covers small and square, and a larger picture only makes every MP3 heavier.
COVER_SIZE = 600
COVER_FILL = 0.9
IMAGE_TYPES = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg"}
# The description of the frame that holds the fingerprint. The version leads the fingerprint
# and goes up whenever the tags of the same source and settings would come out differently,
# so that every MP3 tagged before counts as out of date.
FINGERPRINT_FRAME = "X-Satz"
FINGERPRINT_VERSION = 3
# An ID3v2 tag starts with a header of 10 bytes that gives the size of the rest.
ID3_HEADER = 10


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
    """The picture at ``path`` as a cover, see ``cover_of``."""
    path = Path(path)
    return cover_of(path.read_bytes(), path.suffix)


def cover_of(data: bytes, suffix: str) -> Cover:
    """The picture ``data`` of a file ending in ``suffix`` as a cover.

    PNG and JPEG are taken as they are, an SVG is drawn as a square PNG on white.
    """
    suffix = suffix.lower()
    if suffix in IMAGE_TYPES:
        return Cover(IMAGE_TYPES[suffix], data)
    if suffix != ".svg":
        raise ValueError(f"a cover has to be a PNG, JPEG or SVG, not {suffix or 'no type'}")
    with pymupdf.open(stream=data, filetype="svg") as document:
        page = document[0]
        zoom = COVER_SIZE * COVER_FILL / max(page.rect.width, page.rect.height)
        pixmap = page.get_pixmap(matrix=pymupdf.Matrix(zoom, zoom), alpha=False)
    drawing = Image.open(BytesIO(pixmap.tobytes("png")))
    square = Image.new("RGB", (COVER_SIZE, COVER_SIZE), "white")
    square.paste(drawing, ((COVER_SIZE - drawing.width) // 2, (COVER_SIZE - drawing.height) // 2))
    out = BytesIO()
    square.save(out, "PNG")
    return Cover("image/png", out.getvalue())


def content_key(data: bytes) -> str:
    """The key of the content of a file: the SHA-256 of its bytes, in hexadecimal."""
    return hashlib.sha256(data).hexdigest()


def fingerprint(source_key: str, track: Track, settings: TagSettings, cover: Cover | None) -> str:
    """The fingerprint ``tagged`` writes into an MP3 with the content key ``source_key``.

    The tags themselves and the key of the cover go into it, the path of the cover does
    not, so a cover moved elsewhere leaves the copies up to date.
    """
    values = {
        "source": source_key,
        "track": astuple(track),
        "settings": [settings.album, settings.artist, settings.album_artist, settings.genre],
        "cover": [cover.mime, content_key(cover.data)] if cover is not None else None,
    }
    text = json.dumps(values, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    return f"{FINGERPRINT_VERSION}:{content_key(text.encode())}"


def tag_size(header: bytes) -> int:
    """How many bytes from the start of an MP3 hold its ID3v2 tag, 0 when it has none.

    ``header`` is the first 10 bytes of the file. Reading that many bytes is enough for
    ``read_fingerprint``, however large the cover in the tag is.
    """
    if len(header) < ID3_HEADER or header[:3] != b"ID3" or any(b >= 0x80 for b in header[6:10]):
        return 0
    size = 0
    for byte in header[6:10]:
        size = size << 7 | byte
    footer = ID3_HEADER if header[5] & 0x10 else 0
    return ID3_HEADER + size + footer


def read_fingerprint(data: bytes) -> str | None:
    """The fingerprint in the ID3v2 tag at the start of ``data``, None without one.

    ``data`` may be the whole MP3 or only as many bytes as ``tag_size`` gives.
    """
    try:
        tags = ID3(BytesIO(data))
    except ID3NoHeaderError:
        return None
    frame = tags.get(f"TXXX:{FINGERPRINT_FRAME}")
    return str(frame.text[0]) if frame is not None and frame.text else None


def tagged(data: bytes, track: Track, settings: TagSettings, cover: Cover | None) -> bytes:
    """The bytes of the MP3 ``data`` with its tags replaced by those of ``track``.

    The whole band gets the album of the settings, a part or group "<album> – <part>". All
    earlier tags go, the ID3v1 tag at the end as well, so that no player shows an old title,
    except the times of the bars and rehearsal marks that ``xsatz audio`` wrote, which
    belong to the music. No track numbers and no year. The tags are written as ID3v2.3,
    which every player reads, together with the fingerprint of ``data``, ``track``,
    ``settings`` and ``cover``.
    """
    stamp = fingerprint(content_key(data), track, settings, cover)
    out = BytesIO(data)
    album = settings.album
    if track.part:
        album = f"{album} – {track.part}" if album else track.part
    subtitle = f"{track.part} ({track.variant})" if track.part and track.variant else track.part
    tags = ID3()
    for frame in timing_frames(data):
        tags.add(frame)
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
        # The empty description is written in Latin-1, as a single zero byte. Readers such
        # as the one Nextcloud draws its previews with end the description at the first zero
        # byte whatever its encoding, so the two zero bytes of UTF-16 shift the picture by one
        # byte and it is read as a different image.
        front = PictureType.COVER_FRONT
        tags.add(APIC(encoding=0, mime=cover.mime, type=front, desc="", data=cover.data))
    tags.add(TXXX(encoding=1, desc=FINGERPRINT_FRAME, text=stamp))
    tags.save(out, v1=0, v2_version=3)
    return out.getvalue()
