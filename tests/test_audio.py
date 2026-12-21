import array
import copy
import json
import math
import struct
import subprocess
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import pytest
from mutagen.id3 import ID3

from xsatz import musescore
from xsatz.audio import render_audio, scale_velocities, track_count, wav_peak
from xsatz.groups import Group
from xsatz.sounds import COUNT_IN_ID, AudioSettings, CountIn, Sound

DORICO_LIKE = Path(__file__).parent / "fixtures" / "dorico_like.musicxml"


def _track(*events: bytes) -> bytes:
    body = b"".join(events) + b"\x00\xff\x2f\x00"
    return b"MTrk" + struct.pack(">I", len(body)) + body


def _midi(tracks: int) -> bytes:
    header = b"MThd" + struct.pack(">IHHH", 6, 1, tracks, 480)
    # A name, a note on and, with running status, a second note on and a note off.
    track = _track(
        b"\x00\xff\x03\x04Horn",
        b"\x00\x90\x3c\x50",
        b"\x60\x3e\x64",
        b"\x60\x3c\x00",
    )
    return header + track * tracks


def _wav(samples: list[float], kind: int) -> bytes:
    """A mono WAV of ``samples``, 16 bit PCM for kind 1 and 32 bit float for kind 3."""
    if kind == 3:
        body, width = array.array("f", samples).tobytes(), 4
    else:
        body, width = array.array("h", (int(x * 32767) for x in samples)).tobytes(), 2
    fmt = struct.pack("<HHIIHH", kind, 1, 44100, 44100 * width, width, 8 * width)
    chunks = (
        b"fmt " + struct.pack("<I", len(fmt)) + fmt + b"data" + struct.pack("<I", len(body)) + body
    )
    return b"RIFF" + struct.pack("<I", 4 + len(chunks)) + b"WAVE" + chunks


def _velocities(data: bytes) -> list[list[int]]:
    out = []
    position = 14
    while position < len(data):
        length = struct.unpack(">I", data[position + 4 : position + 8])[0]
        body = data[position + 8 : position + 8 + length]
        out.append([body[11], body[14], body[18]])
        position += 8 + length
    return out


def test_scale_velocities_changes_only_the_given_tracks():
    data = _midi(3)

    scaled = scale_velocities(data, {0, 2}, 0.5)

    assert len(scaled) == len(data)
    assert track_count(scaled) == 3
    # Note off (velocity 0) stays 0, the running status note is scaled as well.
    assert _velocities(scaled) == [[40, 50, 0], [80, 100, 0], [40, 50, 0]]


def test_scale_velocities_keeps_at_least_one():
    assert _velocities(scale_velocities(_midi(1), {0}, 0.001)) == [[1, 1, 0]]


def test_scale_velocities_refuses_other_files():
    with pytest.raises(ValueError):
        scale_velocities(b"RIFF", {0}, 0.5)


@pytest.fixture
def fake_musescore(monkeypatch):
    """Replace MuseScore by one that imports, writes MIDIs and records every MP3 export.

    An import writes a MuseScore file with one part per part of the MusicXML. A MIDI gets
    one track per part. An MP3 export records the mixer of the file it is given.
    """
    seen: dict = {"musicxml": [], "mp3": [], "peak": 0.5}

    def parts_of(path: Path) -> int:
        if path.suffix == ".mscz":
            with zipfile.ZipFile(path) as archive:
                return archive.read("score.mscx").decode().count("<Part ")
        root = ET.parse(path).getroot()
        seen["musicxml"].append(root)
        return len(root.findall("part"))

    def run(args: list[str], timeout: int = 300) -> subprocess.CompletedProcess[str]:
        target, source = Path(args[args.index("-o") + 1]), Path(args[-1])
        if target.suffix == ".mscz":
            parts = "".join(
                f'<Part id="{n + 1}"><Instrument id="i{n + 1}"/></Part>'
                for n in range(parts_of(source))
            )
            with zipfile.ZipFile(target, "w") as archive:
                archive.writestr("score.mscx", f"<museScore><Score>{parts}</Score></museScore>")
                archive.writestr("audiosettings.json", '{"tracks": []}')
        elif target.suffix == ".mid":
            target.write_bytes(_midi(parts_of(source)))
        elif target.suffix == ".wav":
            target.write_bytes(_wav([0.1, -seen["peak"], 0.2], 3))
        else:
            with zipfile.ZipFile(source) as archive:
                seen["mp3"].append((target.name, json.loads(archive.read("audiosettings.json"))))
            target.write_bytes(b"mp3")
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(musescore, "run", run)
    return seen


def test_render_audio_writes_an_mp3_of_the_band_and_one_per_part(tmp_path, fake_musescore):
    before = DORICO_LIKE.read_bytes()

    res = render_audio(DORICO_LIKE, tmp_path, AudioSettings(count_in=CountIn()))

    assert res.ok
    assert res.full == tmp_path / "dorico_like.mp3"
    assert [p.name for p in res.practice] == ["Trombone", "Drum Kit", "Timpani"]
    assert [p.mp3.name for p in res.practice] == [
        "dorico_like - Trombone.mp3",
        "dorico_like - Drum Kit.mp3",
        "dorico_like - Timpani.mp3",
    ]
    # Without --midi no MIDI is written.
    assert res.full_midi is None and all(p.midi is None for p in res.practice)
    assert not list(tmp_path.glob("*.mid"))
    # MuseScore reads the sounding copy with its count-in, the original stays as it was.
    assert fake_musescore["musicxml"][0].find(f"part[@id='{COUNT_IN_ID}']") is not None
    assert DORICO_LIKE.read_bytes() == before


def test_every_mp3_gets_the_chapters_of_the_titled_rehearsal_marks(tmp_path, fake_musescore):
    res = render_audio(DORICO_LIKE, tmp_path, AudioSettings(count_in=CountIn()))

    # The fixture names its first section "Intro". The first chapter holds the count-in.
    assert [(c.title, c.start_ms) for c in res.chapters] == [("Intro", 0)]
    assert res.chapters[0].end_ms > 0
    for mp3 in [res.full, *(p.mp3 for p in res.practice)]:
        (chapter,) = ID3(mp3).getall("CHAP")
        assert str(chapter.sub_frames["TIT2"]) == "Intro"


def _with_second_bar(target: Path) -> Path:
    """The fixture with a second bar in every part, which carries the mark "Song" in the first."""
    root = ET.parse(DORICO_LIKE).getroot()
    for number, part in enumerate(root.findall("part")):
        bar = copy.deepcopy(part.find("measure"))
        bar.set("number", "2")
        for extra in bar.findall("attributes") + bar.findall("direction"):
            bar.remove(extra)
        if number == 0:
            bar.insert(
                0,
                ET.fromstring(
                    "<direction><direction-type><words>Song</words></direction-type>"
                    "<direction-type><rehearsal>2</rehearsal></direction-type></direction>"
                ),
            )
        part.append(bar)
    target.write_bytes(ET.tostring(root, encoding="utf-8"))
    return target


def _without_titles(target: Path) -> Path:
    root = ET.parse(DORICO_LIKE).getroot()
    for direction in root.iter("direction"):
        for direction_type in direction.findall("direction-type"):
            if direction_type.find("words") is not None:
                direction.remove(direction_type)
    target.write_bytes(ET.tostring(root, encoding="utf-8"))
    return target


def _exports(monkeypatch) -> list[str]:
    """The names of the files that the fake MuseScore is asked to write, in order."""
    targets: list[str] = []
    run = musescore.run

    def counted(args: list[str], timeout: int = 300) -> subprocess.CompletedProcess[str]:
        targets.append(Path(args[args.index("-o") + 1]).name)
        return run(args, timeout)

    monkeypatch.setattr(musescore, "run", counted)
    return targets


def test_the_chapters_start_after_the_count_in_bars(tmp_path, fake_musescore):
    source = _with_second_bar(tmp_path / "piece.musicxml")
    groups = [Group("Low", ["Trombone", "Timp*"])]

    res = render_audio(source, tmp_path / "out", AudioSettings(count_in=CountIn()), groups=groups)

    # The fake MIDI has no tempo, so a quarter lasts 500 ms. "Song" starts after the two bars
    # of the count-in and the first bar, 12 quarters, and the music ends 4 quarters later.
    assert res.sounds.count_in_bars == 2
    assert [(c.title, c.start_ms, c.end_ms) for c in res.chapters] == [
        ("Intro", 0, 6000),
        ("Song", 6000, 8000),
    ]
    assert [g.name for g in res.groups] == ["Low"]
    for mp3 in [res.full, *(p.mp3 for p in res.practice + res.groups)]:
        assert len(ID3(mp3).getall("CHAP")) == 2


@pytest.mark.parametrize(
    ("titled", "midi", "timing_runs"), [(False, False, 0), (True, False, 1), (True, True, 0)]
)
def test_the_chapters_cost_one_midi_export_only_when_needed(
    tmp_path, fake_musescore, monkeypatch, titled, midi, timing_runs
):
    if titled:
        source = _with_second_bar(tmp_path / "piece.musicxml")
    else:
        source = _without_titles(tmp_path / "piece.musicxml")
    exports = _exports(monkeypatch)

    res = render_audio(source, tmp_path / "out", midi=midi)

    # A piece without a titled mark starts no MuseScore run for chapters. With the MIDI of the
    # band (midi=True) the chapters are timed by it, so no MIDI is exported for them alone.
    assert exports.count("timing.mid") == timing_runs
    assert bool(res.chapters) == titled


def test_render_audio_plays_the_score_as_written_by_default(tmp_path, fake_musescore):
    res = render_audio(DORICO_LIKE, tmp_path)

    assert res.ok
    assert fake_musescore["musicxml"][0].find(f"part[@id='{COUNT_IN_ID}']") is None
    assert res.sounds.transposed == [] and res.sounds.count_in_bars == 0


def test_every_mp3_gets_the_master_volume_that_keeps_the_full_mix_below_full_scale(
    tmp_path, fake_musescore, monkeypatch
):
    from xsatz import audio

    sounds = [Sound("Orchestra", 0, 32), None, None]
    monkeypatch.setattr(audio, "part_sounds", lambda root, settings: sounds)
    settings = AudioSettings()
    fake_musescore["peak"] = 2.0

    res = render_audio(DORICO_LIKE, tmp_path, settings)

    # A peak of twice full scale needs 6 dB less, and 1 dB more of headroom.
    assert res.master_db == pytest.approx(-1 - 20 * math.log10(2.0))
    mixes = dict(fake_musescore["mp3"])
    assert {round(m["master"]["volumeDb"], 2) for m in mixes.values()} == {-7.02}
    full = mixes["dorico_like.mp3"]["tracks"]
    assert full[0]["in"]["resourceMeta"]["id"] == "Orchestra\\0\\32"


def test_a_quiet_full_mix_keeps_its_level(tmp_path, fake_musescore):
    fake_musescore["peak"] = 0.25

    assert render_audio(DORICO_LIKE, tmp_path).master_db == 0.0


def test_wav_peak_reads_pcm_and_float(tmp_path):
    pcm, ieee = tmp_path / "pcm.wav", tmp_path / "float.wav"
    pcm.write_bytes(_wav([0.1, -0.5, 0.25], 1))
    ieee.write_bytes(_wav([0.1, -1.5, 0.25], 3))

    assert wav_peak(pcm) == pytest.approx(0.5, abs=1e-4)
    assert wav_peak(ieee) == pytest.approx(1.5)


def test_practice_mp3s_keep_the_own_part_and_the_count_in(tmp_path, fake_musescore):
    settings = AudioSettings(
        sounds={"drum": Sound("Kit", 128, 8)}, count_in=CountIn(), reverb=0.4, softer=10
    )

    render_audio(DORICO_LIKE, tmp_path, settings)

    mixes = dict(fake_musescore["mp3"])
    full = mixes["dorico_like.mp3"]["tracks"]
    assert [t["out"]["volumeDb"] for t in full] == [0, 0, 0, 0]
    assert [t["out"]["auxSends"][0]["signalAmount"] for t in full] == [0.4] * 4
    # The fixture names no instrument sounds, so no part matches the drum sound.
    assert all("in" not in t for t in full)
    # The own part and the count-in stay, the others play 10 dB softer.
    drums = mixes["dorico_like - Drum Kit.mp3"]["tracks"]
    assert [t["out"]["volumeDb"] for t in drums] == [-10, 0, -10, 0]


def test_with_midi_the_practice_midis_are_written_as_well(tmp_path, fake_musescore):
    res = render_audio(DORICO_LIKE, tmp_path, AudioSettings(count_in=CountIn()), midi=True)

    assert res.full_midi == tmp_path / "dorico_like.mid"
    assert [p.midi.name for p in res.practice] == [
        "dorico_like - Trombone.mid",
        "dorico_like - Drum Kit.mid",
        "dorico_like - Timpani.mid",
    ]
    # The own part and the count-in keep their velocities, the others play 15 dB softer.
    velocities = _velocities(res.practice[1].midi.read_bytes())
    assert velocities == [[34, 42, 0], [80, 100, 0], [34, 42, 0], [80, 100, 0]]


def test_no_practice_midis_when_the_tracks_do_not_match(tmp_path, fake_musescore, monkeypatch):
    real = musescore.run

    def run(args, timeout=300):
        target = Path(args[args.index("-o") + 1])
        if target.suffix == ".mid":
            target.write_bytes(_midi(1))
            return subprocess.CompletedProcess(args, 0, "", "")
        return real(args, timeout)

    monkeypatch.setattr(musescore, "run", run)

    res = render_audio(DORICO_LIKE, tmp_path, midi=True)

    assert res.ok and res.full_midi is not None
    assert all(p.midi is None for p in res.practice) and all(p.mp3 for p in res.practice)
    assert "no practice MIDIs" in res.log


def test_render_audio_fails_without_import(tmp_path, monkeypatch):
    monkeypatch.setattr(
        musescore, "run", lambda args, timeout=300: subprocess.CompletedProcess(args, 1, "", "x")
    )

    res = render_audio(DORICO_LIKE, tmp_path)

    assert not res.ok
    assert not list(tmp_path.iterdir())


def test_a_shaped_soundfont_is_written_once_and_played_instead(
    tmp_path, fake_musescore, monkeypatch
):
    from test_soundfont import _swelling, sf2

    from xsatz import audio

    font = tmp_path / "fonts" / "Orchestra.sf2"
    font.parent.mkdir()
    font.write_bytes(sf2([(0, 27, -12000)], [_swelling(1000, 400)]))
    sounds = [Sound("Orchestra", 0, 27, 0.5, 0.01), None, Sound("Other", 0, 1)]
    monkeypatch.setattr(audio, "part_sounds", lambda root, settings: sounds)
    settings = AudioSettings(soundfont_path=font.parent)

    res = render_audio(DORICO_LIKE, tmp_path / "out", settings)

    copy = font.with_name("Orchestra-swell50-fade10ms.sf2")
    assert res.shaped == [copy] and copy.exists()
    full = dict(fake_musescore["mp3"])["dorico_like.mp3"]["tracks"]
    assert full[0]["in"]["resourceMeta"]["id"] == "Orchestra-swell50-fade10ms\\0\\27"
    assert full[2]["in"]["resourceMeta"]["id"] == "Other\\0\\1"
    written = copy.stat().st_mtime_ns
    render_audio(DORICO_LIKE, tmp_path / "out", settings)
    assert copy.stat().st_mtime_ns == written


def test_shaping_needs_the_soundfont_path_and_file(tmp_path, fake_musescore, monkeypatch):
    from xsatz import audio

    sounds = [Sound("Orchestra", 0, 27, 0.5), None, None]
    monkeypatch.setattr(audio, "part_sounds", lambda root, settings: sounds)

    with pytest.raises(ValueError, match="soundfont_path"):
        render_audio(DORICO_LIKE, tmp_path, AudioSettings())
    with pytest.raises(ValueError, match="Orchestra.sf2"):
        render_audio(DORICO_LIKE, tmp_path, AudioSettings(soundfont_path=tmp_path))


def test_a_group_mix_plays_the_parts_outside_the_group_softer(tmp_path, fake_musescore):
    groups = [
        Group("Percussion", ["Drum Kit", "Timp*"]),
        # A group of a single part or of all parts gets no mix of its own.
        Group("Low Brass", ["Trombone"]),
        Group("Everybody", ["*"]),
    ]

    res = render_audio(
        DORICO_LIKE, tmp_path, AudioSettings(count_in=CountIn()), midi=True, groups=groups
    )

    assert [p.name for p in res.practice] == ["Trombone", "Drum Kit", "Timpani"]
    assert [(g.name, g.mp3.name, g.midi.name) for g in res.groups] == [
        ("Percussion", "dorico_like - Percussion.mp3", "dorico_like - Percussion.mid")
    ]
    mix = dict(fake_musescore["mp3"])["dorico_like - Percussion.mp3"]["tracks"]
    assert [t["out"]["volumeDb"] for t in mix] == [-15, 0, 0, 0]
    velocities = _velocities(res.groups[0].midi.read_bytes())
    assert velocities == [[34, 42, 0], [80, 100, 0], [80, 100, 0], [80, 100, 0]]


def test_a_group_with_the_name_of_a_part_stops_before_musescore(tmp_path, fake_musescore):
    with pytest.raises(ValueError, match="the group 'Timpani' has the name of a part"):
        render_audio(DORICO_LIKE, tmp_path, groups=[Group("Timpani", ["Timp*", "Drum*"])])

    assert fake_musescore["mp3"] == []
