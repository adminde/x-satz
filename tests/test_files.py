import json
from pathlib import PurePath

from xsatz.files import COPY, DELETE, Entry, Listing, Operation, list_local, with_keys
from xsatz.tags import TagSettings, Track, content_key, tagged


def test_a_listing_knows_files_folders_and_what_a_folder_holds():
    listing = Listing(
        [
            Entry(PurePath("band"), folder=True),
            Entry(PurePath("band/b.pdf"), size=2),
            Entry(PurePath("band/a"), folder=True),
            Entry(PurePath("band/a/c.mp3")),
            Entry(PurePath("band/b.pdf"), size=99),
        ]
    )

    assert listing.is_dir(PurePath("band")) and not listing.is_file(PurePath("band"))
    assert listing.is_file(PurePath("band/b.pdf")) and not listing.is_dir(PurePath("band/b.pdf"))
    assert not listing.is_file(PurePath("band/missing.pdf"))
    assert [entry.path.name for entry in listing.inside(PurePath("band"))] == ["a", "b.pdf"]
    assert listing.get(PurePath("band/b.pdf")).size == 2
    assert listing.inside(PurePath("nowhere")) == []


def test_the_local_disk_is_listed_with_sizes_and_without_keys(tmp_path):
    (tmp_path / "band" / "inner").mkdir(parents=True)
    (tmp_path / "band" / "inner" / "a.pdf").write_bytes(b"abc")
    (tmp_path / "loose.mp3").write_bytes(b"x")

    listing = list_local([tmp_path / "band", tmp_path / "loose.mp3", tmp_path / "missing"])

    assert listing.is_dir(tmp_path / "band") and listing.is_dir(tmp_path / "band" / "inner")
    entry = listing.get(tmp_path / "band" / "inner" / "a.pdf")
    assert (entry.size, entry.key) == (3, None)
    assert listing.is_file(tmp_path / "loose.mp3")
    assert listing.get(tmp_path / "missing") is None


def test_keys_and_fingerprints_are_read_for_the_files_asked_for(tmp_path):
    settings = TagSettings(album="Marches")
    track = Track("March", part="Trumpet 1")
    (tmp_path / "copy.mp3").write_bytes(tagged(b"sound", track, settings, None))
    (tmp_path / "plain.mp3").write_bytes(b"sound")
    (tmp_path / "other.pdf").write_bytes(b"pdf")
    listing = list_local([tmp_path])

    keyed = with_keys(listing, [tmp_path / "copy.mp3", tmp_path / "plain.mp3", tmp_path])

    copy = keyed.get(tmp_path / "copy.mp3")
    assert copy.key == content_key((tmp_path / "copy.mp3").read_bytes())
    assert copy.fingerprint is not None
    plain = keyed.get(tmp_path / "plain.mp3")
    assert (plain.key, plain.fingerprint) == (content_key(b"sound"), None)
    assert keyed.get(tmp_path / "other.pdf").key is None
    assert keyed.is_dir(tmp_path)


def test_an_operation_goes_through_json_and_back():
    track = Track("March", part="Trumpet 1", variant="slow", arrangers=("arr. A", "arr. B"))
    copy = Operation(
        COPY, PurePath("out/March.mp3"), PurePath("band/March.mp3"), "Drums", "new", track
    )
    delete = Operation(DELETE, None, PurePath("band/Old.pdf"), "Drums")

    for operation in (copy, delete):
        data = json.loads(json.dumps(operation.to_dict()))
        assert Operation.from_dict(data) == operation
    assert copy.to_dict()["target"] == "band/March.mp3"
    assert copy.to_dict()["track"]["arrangers"] == ["arr. A", "arr. B"]
