from io import BytesIO

import pytest
from mutagen.id3 import ID3
from PIL import Image

from xsatz.tags import (
    FINGERPRINT_VERSION,
    ID3_HEADER,
    TagSettings,
    Track,
    content_key,
    cover_of,
    fingerprint,
    read_fingerprint,
    tag_size,
    tagged,
)

SOURCE = b"\xff\xfb\x90\x00" + bytes(64)
SETTINGS = TagSettings(album="Marches", artist="The Band")
TRACK = Track("March", part="Trumpet 1")


def png(side: int = 4) -> bytes:
    out = BytesIO()
    Image.effect_noise((side, side), 64).convert("RGB").save(out, "PNG")
    return out.getvalue()


def test_tagged_writes_the_tags_and_the_fingerprint_into_the_bytes():
    cover = cover_of(png(), ".PNG")

    data = tagged(SOURCE, TRACK, SETTINGS, cover)

    tags = ID3(BytesIO(data))
    assert str(tags["TALB"]) == "Marches – Trumpet 1"
    assert tags.getall("APIC")[0].data == cover.data
    assert read_fingerprint(data) == fingerprint(content_key(SOURCE), TRACK, SETTINGS, cover)
    assert data.endswith(SOURCE)


def test_the_picture_follows_the_first_zero_byte_after_the_picture_type():
    # A reader that ends the description at the first zero byte, whatever its encoding,
    # must find the picture right behind it.
    cover = cover_of(png(), ".png")

    data = tagged(SOURCE, TRACK, SETTINGS, cover)

    head = b"APIC"
    frame = data.index(head) + len(head) + 6
    mime_end = data.index(b"\x00", frame + 1)
    description = mime_end + 2
    picture = data.index(b"\x00", description) + 1
    assert data[picture : picture + len(cover.data)] == cover.data


def test_the_fingerprint_names_its_version_and_changes_with_what_makes_the_copy():
    key = content_key(SOURCE)
    base = fingerprint(key, TRACK, SETTINGS, None)

    assert base.startswith(f"{FINGERPRINT_VERSION}:")
    assert base == fingerprint(
        key, Track("March", part="Trumpet 1"), TagSettings(**vars(SETTINGS)), None
    )
    assert base != fingerprint(content_key(SOURCE + b"\x00"), TRACK, SETTINGS, None)
    assert base != fingerprint(
        key, Track("March", part="Trumpet 1", variant="slow"), SETTINGS, None
    )
    assert base != fingerprint(key, TRACK, TagSettings(album="Polkas", artist="The Band"), None)
    assert base != fingerprint(key, TRACK, SETTINGS, cover_of(png(), ".png"))


def test_the_path_of_the_cover_is_not_part_of_the_fingerprint(tmp_path):
    key = content_key(SOURCE)
    here = TagSettings(album="Marches", cover=tmp_path / "a.png")
    there = TagSettings(album="Marches", cover=tmp_path / "b.png")

    assert fingerprint(key, TRACK, here, None) == fingerprint(key, TRACK, there, None)


def test_the_head_of_a_copy_is_enough_for_its_fingerprint_however_large_the_cover():
    cover = cover_of(png(400), ".png")
    data = tagged(SOURCE, TRACK, SETTINGS, cover)
    assert len(cover.data) > 64 * 1024

    size = tag_size(data[:ID3_HEADER])

    assert size == len(data) - len(SOURCE)
    assert read_fingerprint(data[:size]) == read_fingerprint(data) is not None


def test_a_file_without_a_tag_has_no_fingerprint():
    assert tag_size(SOURCE[:ID3_HEADER]) == 0
    assert tag_size(b"ID3") == 0
    assert read_fingerprint(SOURCE) is None


def test_an_mp3_tagged_by_others_has_no_fingerprint():
    out = BytesIO(SOURCE)
    ID3().save(out, v2_version=3)
    other = out.getvalue()

    assert tag_size(other[:ID3_HEADER]) > 0
    assert read_fingerprint(other) is None


def test_a_cover_is_made_from_bytes_and_an_svg_is_drawn_square():
    svg = (
        b'<svg xmlns="http://www.w3.org/2000/svg" width="20" height="10">'
        b'<rect width="20" height="10"/></svg>'
    )

    cover = cover_of(svg, ".svg")

    assert cover.mime == "image/png"
    assert Image.open(BytesIO(cover.data)).size == (600, 600)
    assert cover_of(b"jpeg", ".jpg").mime == "image/jpeg"
    with pytest.raises(ValueError, match="PNG, JPEG or SVG"):
        cover_of(b"gif", ".gif")
