"""Settings of the command line and of applications that use X-Satz.

The command line reads ``x-satz.conf``, written in TOML, from the directory it is started
in. An application that keeps its settings elsewhere passes the same tables as a dict to
``settings_from_dict``. The rest of the API never reads settings on its own, it takes every
value as an argument.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from xsatz.distribute import KINDS, DistributeSettings, Missing, Section
from xsatz.groups import Group
from xsatz.parts import UNSAFE
from xsatz.sounds import STICKS, AudioSettings, CountIn, PartSound, Sound
from xsatz.tags import TagSettings

SETTINGS_FILE = "x-satz.conf"
# Sections and keys the settings file may hold. Anything else is most likely a typo, which
# would otherwise be ignored without a word. The keys of [groups] are the names of the groups.
KEYS: dict[str, set[str] | None] = {
    "theme": {"logo_path", "color", "rules"},
    "audio": {"softer", "reverb", "count_in", "transpose", "sounds", "soundfont_path", "tags"},
    "output": {"mscz", "midi"},
    "distribute": {
        "root_path",
        "pdf_path",
        "audio_path",
        "video_path",
        "score_name",
        "band_name",
        "sections",
        "missing",
    },
    "groups": None,
}
SECTION_KEYS = {"path", "parts", "files", "groups", "flat"}
GROUP_KEYS = {"parts"}
TAG_KEYS = {"album", "artist", "album_artist", "genre", "cover_path"}
COUNT_IN_KEYS = {"key", "dynamic"}
SOUND_KEYS = {"soundfont", "bank", "program", "swell", "fade_in"}
DYNAMICS = {"ppp", "pp", "p", "mp", "mf", "f", "ff", "fff"}


@dataclass
class Settings:
    logo: Path | None = None
    color: str | None = None
    # Whether the PDFs get the rules under the title block and the running header.
    rules: bool = False
    audio: AudioSettings = field(default_factory=AudioSettings)
    # Whether render and parts write MuseScore's file next to every PDF.
    mscz: bool = False
    # Whether audio writes every file as MIDI as well.
    midi: bool = False
    # Groups of parts that get a score and a mix of their own and are distributed as such.
    groups: list[Group] = field(default_factory=list)
    distribute: DistributeSettings = field(default_factory=DistributeSettings)


def read_settings(path: str | Path) -> Settings:
    """The settings in ``path``, or empty settings when the file does not exist.

    Relative paths count from the folder of the file, so the file works no matter where
    ``xsatz`` is started. Raises ValueError, naming the file, for a file that is no valid
    TOML or holds unknown sections, keys or values.
    """
    path = Path(path)
    if not path.is_file():
        return Settings()
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
        return settings_from_dict(data, path.parent)
    except (tomllib.TOMLDecodeError, ValueError) as exc:
        raise ValueError(f"{path}: {exc}") from exc


def settings_from_dict(data: dict, path: str | Path | None = None) -> Settings:
    """The settings in ``data``, which holds the tables of ``x-satz.conf`` as nested dicts.

    An application that keeps its settings elsewhere than in a file passes them here and
    gets the same checks as the command line. With ``path``, relative paths count from it
    and root_path is needed as soon as there are sections, as in ``x-satz.conf``. Without
    ``path`` every path stays as written and root_path may be left out, because such an
    application resolves the paths itself, for example below a root of its own. Raises
    ValueError for unknown sections, keys or values.
    """
    path = Path(path) if path is not None else None
    if not isinstance(data, dict):
        raise ValueError("the settings must be a table")
    for section, values in data.items():
        if section not in KEYS or not isinstance(values, dict):
            raise ValueError(f"unknown section [{section}]")
        allowed = KEYS[section]
        for key in values:
            if allowed is not None and key not in allowed:
                raise ValueError(f"unknown key {key!r} in [{section}]")
    theme = data.get("theme", {})
    logo = str(theme.get("logo_path", "")).strip()
    color = str(theme.get("color", "")).strip()
    if not isinstance(theme.get("rules", False), bool):
        raise ValueError("[theme] rules must be true or false")
    try:
        audio = _audio(data.get("audio", {}), path)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"[audio] {exc}") from exc
    output = data.get("output", {})
    for key in KEYS["output"]:
        if not isinstance(output.get(key, False), bool):
            raise ValueError(f"[output] {key} must be true or false")
    try:
        groups = _groups(data.get("groups", {}))
    except (TypeError, ValueError) as exc:
        raise ValueError(f"[groups] {exc}") from exc
    try:
        distribute = _distribute(data.get("distribute", {}), groups, path)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"[distribute] {exc}") from exc
    if "tags" in data.get("audio", {}):
        try:
            distribute.tags = _tags(data["audio"]["tags"], path, logo)
        except (TypeError, ValueError) as exc:
            raise ValueError(f"[audio.tags] {exc}") from exc
    return Settings(
        logo=_resolve(logo, path) if logo else None,
        color=color or None,
        rules=theme.get("rules", False),
        audio=audio,
        mscz=output.get("mscz", False),
        midi=output.get("midi", False),
        groups=groups,
        distribute=distribute,
    )


def _resolve(text: str, path: Path | None) -> Path:
    """``text`` as a path below ``path``, with ``~`` as the home folder, or as written."""
    return path / Path(text).expanduser() if path is not None else Path(text)


def _text(value: object, name: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{name} must be a text")
    return value.strip()


def _file_word(value: object, name: str) -> str:
    """A text that becomes part of file names."""
    text = _text(value, name)
    if UNSAFE.search(text):
        raise ValueError(f"{name} must not hold characters that file names do not allow")
    return text


def _patterns(value: object, name: str) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise ValueError(f"{name} must be a list of texts")
    return [item.strip() for item in value if item.strip()]


def _groups(data: dict) -> list[Group]:
    groups = []
    for name, value in data.items():
        entry = _table(value, name, GROUP_KEYS)
        parts = _patterns(entry.get("parts"), f"{name}.parts")
        if not parts:
            raise ValueError(f"{name}.parts must name at least one part")
        groups.append(Group(_file_word(name, "a group name"), parts))
    return groups


def _distribute(data: dict, groups: list[Group], path: Path | None) -> DistributeSettings:
    """The sections and names of the distribution. The root counts from ``path``."""
    settings = DistributeSettings(groups=groups)
    for key in ("pdf_path", "audio_path", "video_path"):
        if key in data:
            setattr(settings, key, _text(data[key], key))
    for key in ("score_name", "band_name"):
        if key in data:
            setattr(settings, key, _file_word(data[key], key))
    names = {settings.score_name.casefold(), settings.band_name.casefold()} - {""}
    for group in groups:
        if group.name.casefold() in names:
            raise ValueError(f"the group {group.name!r} has the score name or the band name")
    sections = _table(data.get("sections", {}), "sections")
    if sections and path is not None and "root_path" not in data:
        raise ValueError("root_path must name the folder that holds the sections")
    root = data.get("root_path")
    root = _resolve(_text(root, "root_path"), path) if root is not None else Path()
    for name, value in sections.items():
        entry = _table(value, f"sections.{name}", SECTION_KEYS)
        inner = _text(entry.get("path", name), f"sections.{name}.path")
        parts = _patterns(entry.get("parts", []), f"sections.{name}.parts")
        section = Section(name, root / inner, parts)
        if "files" in entry:
            files = _patterns(entry["files"], f"sections.{name}.files")
            unknown = set(files) - set(KINDS)
            if unknown:
                raise ValueError(
                    f"sections.{name}.files knows no {sorted(unknown)[0]!r}, "
                    f"only {', '.join(KINDS)}"
                )
            section.files = frozenset(files)
        if "groups" in entry:
            section.groups = _patterns(entry["groups"], f"sections.{name}.groups")
        if "flat" in entry:
            if not isinstance(entry["flat"], bool):
                raise ValueError(f"sections.{name}.flat must be true or false")
            section.flat = entry["flat"]
        settings.sections.append(section)
    for part, value in _table(data.get("missing", {}), "missing").items():
        readers = _table(value, f"missing.{part}")
        unknown = set(readers) - set(sections)
        if unknown:
            raise ValueError(f"missing.{part} names {sorted(unknown)[0]!r}, which is no section")
        settings.missing.append(
            Missing(part, {name: _text(v, f"missing.{part}.{name}") for name, v in readers.items()})
        )
    return settings


def _tags(data: dict, path: Path | None, logo: str) -> TagSettings:
    """The tags of the MP3s. Without a cover of its own the logo of the theme is the cover."""
    data = _table(data, "tags", TAG_KEYS)
    tags = TagSettings()
    for key in ("album", "artist", "album_artist", "genre"):
        if key in data:
            setattr(tags, key, _text(data[key], key))
    cover = _text(data["cover_path"], "cover_path") if "cover_path" in data else logo
    tags.cover = _resolve(cover, path) if cover else None
    return tags


def _number(value: object, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError(f"{name} must be a number")
    return float(value)


def _integer(value: object, name: str, low: int, high: int) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
        raise ValueError(f"{name} must be a whole number from {low} to {high}")
    return value


def _table(value: object, name: str, keys: set[str] | None = None) -> dict:
    if not isinstance(value, dict):
        raise ValueError(f"{name} must be a table")
    unknown = set(value) - keys if keys is not None else set()
    if unknown:
        raise ValueError(f"unknown key {sorted(unknown)[0]!r} in {name}")
    return value


def _audio(data: dict, path: Path | None) -> AudioSettings:
    """The audio settings. A relative SoundFont folder counts from ``path``."""
    settings = AudioSettings()
    if "softer" in data:
        settings.softer = _number(data["softer"], "softer")
    if "reverb" in data:
        settings.reverb = _number(data["reverb"], "reverb")
        if not 0 <= settings.reverb <= 1:
            raise ValueError("reverb must be from 0 to 1")
    if "count_in" in data:
        count_in = _table(data["count_in"], "count_in", COUNT_IN_KEYS)
        dynamic = count_in.get("dynamic", "f")
        if dynamic not in DYNAMICS:
            raise ValueError(f"count_in.dynamic must be one of {', '.join(sorted(DYNAMICS))}")
        key = _integer(count_in.get("key", STICKS), "count_in.key", 0, 127)
        settings.count_in = CountIn(key, dynamic)
    _transpose(_table(data.get("transpose", {}), "transpose"), "", settings.transpose)
    sounds = dict(_table(data.get("sounds", {}), "sounds"))
    for name, value in _table(sounds.pop("parts", {}), "sounds.parts").items():
        entry = _table(value, f"sounds.parts.{name}", SOUND_KEYS)
        settings.parts[name] = PartSound(**_sound_values(entry, f"sounds.parts.{name}"))
    _sounds(sounds, "", {}, settings.sounds)
    if "soundfont_path" in data:
        if not isinstance(data["soundfont_path"], str) or not data["soundfont_path"].strip():
            raise ValueError("soundfont_path must be a folder")
        settings.soundfont_path = _resolve(data["soundfont_path"].strip(), path)
    return settings


def _sound_values(entry: dict, name: str) -> dict:
    """The checked sound keys of ``entry``, only those it holds."""
    values = {}
    if "soundfont" in entry:
        soundfont = entry["soundfont"]
        if not isinstance(soundfont, str) or not soundfont.strip():
            raise ValueError(f"{name}.soundfont must be a name")
        values["soundfont"] = soundfont.strip()
    if "bank" in entry:
        values["bank"] = _integer(entry["bank"], f"{name}.bank", 0, 128)
    if "program" in entry:
        values["program"] = _integer(entry["program"], f"{name}.program", 0, 127)
    if "swell" in entry:
        values["swell"] = _number(entry["swell"], f"{name}.swell")
        if not 0 < values["swell"] < 1:
            raise ValueError(f"{name}.swell must lie between 0 and 1")
    if "fade_in" in entry:
        values["fade_in"] = _number(entry["fade_in"], f"{name}.fade_in")
        if not 0 <= values["fade_in"] <= 10:
            raise ValueError(f"{name}.fade_in must be from 0 to 10 seconds")
    return values


def _join(prefix: str, key: str) -> str:
    return f"{prefix}.{key}" if prefix else key


def _transpose(table: dict, prefix: str, out: dict[str, int]) -> None:
    """Semitones by instrument sound, from nested tables such as [audio.transpose.brass]."""
    for key, value in table.items():
        sound = _join(prefix, key)
        if isinstance(value, dict):
            _transpose(value, sound, out)
        else:
            out[sound] = _integer(value, f"transpose.{sound}", -48, 48)


def _sounds(table: dict, prefix: str, inherited: dict, out: dict[str, Sound]) -> None:
    """Sounds by instrument sound, from nested tables such as [audio.sounds.brass].

    A table passes soundfont, bank, swell and fade_in on to the tables inside it, so that a
    family names them once. A table without a program that holds tables of its own is no
    sound itself, because a SoundFont without General MIDI programs could choose silence.
    """
    own = _sound_values({key: table[key] for key in SOUND_KEYS if key in table}, f"sounds.{prefix}")
    inner = any(isinstance(value, dict) for value in table.values())
    if own and prefix and ("program" in own or not inner):
        merged = inherited | own
        if "soundfont" not in merged:
            raise ValueError(f"sounds.{prefix} needs a soundfont")
        out[prefix] = Sound(**merged)
    passed = inherited | {key: value for key, value in own.items() if key != "program"}
    for key, value in table.items():
        if key in SOUND_KEYS:
            continue
        if not isinstance(value, dict):
            raise ValueError(f"unknown key {_join(prefix, key)!r} in sounds")
        _sounds(value, _join(prefix, key), passed, out)
