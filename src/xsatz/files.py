"""Listings of files and the operations of a plan on them (ADR 0005).

An operation that copies, moves or deletes files of the band is planned from a listing of
the files and folders it concerns and touches nothing; the plan is carried out apart from
it. The command line lists the local disk and carries out the plan there, another
application may list its own storage and carry out the plan itself.

All paths of a listing, of the settings and of a plan are in one space: absolute paths on
the local disk, or paths relative to a root that the application chooses. X-Satz only
compares them with each other.
"""

from __future__ import annotations

import os
from collections.abc import Iterable
from dataclasses import dataclass, replace
from pathlib import Path, PurePath

from xsatz.tags import ID3_HEADER, Track, content_key, read_fingerprint, tag_size

# Copy a file, move a file or folder, delete a file, remove a folder that is empty by then.
# A folder is never deleted with what it holds, so that a file that came into it after the
# listing stops the run instead of being lost.
COPY, MOVE, DELETE, REMOVE = "copy", "move", "delete", "remove"


@dataclass(frozen=True)
class Entry:
    """A file or folder of a listing."""

    path: PurePath
    folder: bool = False
    size: int = 0
    # The SHA-256 of the content in hexadecimal, as ``tags.content_key`` makes it, None when
    # it was not read. Files with the same key have the same content.
    key: str | None = None
    # The fingerprint in the tag of an MP3, as ``tags.read_fingerprint`` reads it. It counts
    # only when ``key`` is given, None then means an MP3 without a fingerprint.
    fingerprint: str | None = None


class Listing:
    """The files and folders a plan knows of, looked up by their paths."""

    def __init__(self, entries: Iterable[Entry] = ()) -> None:
        self._entries: dict[PurePath, Entry] = {}
        self._inside: dict[PurePath, list[Entry]] = {}
        for entry in entries:
            if entry.path in self._entries:
                continue
            self._entries[entry.path] = entry
            self._inside.setdefault(entry.path.parent, []).append(entry)
        for inside in self._inside.values():
            inside.sort(key=lambda entry: entry.path.name)

    def __iter__(self):
        return iter(self._entries.values())

    def get(self, path: PurePath) -> Entry | None:
        return self._entries.get(path)

    def is_file(self, path: PurePath) -> bool:
        entry = self._entries.get(path)
        return entry is not None and not entry.folder

    def is_dir(self, path: PurePath) -> bool:
        entry = self._entries.get(path)
        return entry is not None and entry.folder

    def inside(self, folder: PurePath) -> list[Entry]:
        """The files and folders directly inside ``folder``, by name."""
        return list(self._inside.get(folder, []))


@dataclass
class Operation:
    action: str
    # The file or folder copied or moved, None for a deletion or removal.
    source: PurePath | None
    target: PurePath
    # The section the target lies in, empty for the folder of the piece.
    section: str = ""
    # Of a copy: new, replaced or unchanged, empty when it was not compared.
    status: str = ""
    # Of a copy of an MP3: the tags it gets on the way, None for a file copied as it is.
    track: Track | None = None

    def to_dict(self) -> dict:
        return {
            "action": self.action,
            "source": self.source.as_posix() if self.source is not None else None,
            "target": self.target.as_posix(),
            "section": self.section,
            "status": self.status,
            "track": track_to_dict(self.track) if self.track is not None else None,
        }

    @classmethod
    def from_dict(cls, data: dict) -> Operation:
        source, track = data.get("source"), data.get("track")
        return cls(
            action=data["action"],
            source=PurePath(source) if source is not None else None,
            target=PurePath(data["target"]),
            section=data.get("section", ""),
            status=data.get("status", ""),
            track=track_from_dict(track) if track is not None else None,
        )


def track_to_dict(track: Track) -> dict:
    return {
        "title": track.title,
        "part": track.part,
        "variant": track.variant,
        "arrangers": list(track.arrangers),
        "rights": track.rights,
    }


def track_from_dict(data: dict) -> Track:
    return Track(
        title=data["title"],
        part=data.get("part", ""),
        variant=data.get("variant", ""),
        arrangers=tuple(data.get("arrangers", ())),
        rights=data.get("rights", ""),
    )


def list_local(paths: Iterable[Path]) -> Listing:
    """A listing of ``paths`` on the local disk, every folder with all it holds.

    The listing gives sizes but no keys, because reading every file in the sections would
    take long; ``with_keys`` reads the files that a plan compares.
    """
    entries: list[Entry] = []
    for path in map(Path, paths):
        if path.is_file():
            entries.append(Entry(path, size=path.stat().st_size))
        elif path.is_dir():
            entries.append(Entry(path, folder=True))
            for top, folders, files in os.walk(path):
                entries += [Entry(Path(top) / name, folder=True) for name in folders]
                for name in files:
                    file = Path(top) / name
                    entries.append(Entry(file, size=file.stat().st_size))
    return Listing(entries)


def with_keys(listing: Listing, paths: Iterable[PurePath]) -> Listing:
    """``listing`` with the keys, and of MP3s the fingerprints, of the files ``paths``.

    Paths of the listing that are no file are left as they are.
    """
    wanted = set(paths)
    entries = []
    for entry in listing:
        if entry.path in wanted and not entry.folder and entry.key is None:
            path = Path(entry.path)
            key = content_key(path.read_bytes())
            stamp = _fingerprint_of(path) if path.suffix.lower() == ".mp3" else None
            entry = replace(entry, key=key, fingerprint=stamp)
        entries.append(entry)
    return Listing(entries)


def _fingerprint_of(path: Path) -> str | None:
    # Only the tag at the start is read, the audio of a copy says nothing the fingerprint
    # does not already say.
    with path.open("rb") as file:
        header = file.read(ID3_HEADER)
        size = tag_size(header)
        return read_fingerprint(header + file.read(size - ID3_HEADER)) if size else None
