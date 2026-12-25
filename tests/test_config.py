import tomllib
from pathlib import Path

import pytest

from xsatz.config import Settings, read_settings, settings_from_dict
from xsatz.distribute import DEFAULT_FILES, DistributeSettings, Group, Missing, Section
from xsatz.sounds import AudioSettings, CountIn, PartSound, Sound
from xsatz.tags import TagSettings

EXAMPLE = Path(__file__).parents[1] / "x-satz.example.conf"


def test_theme_with_a_logo_relative_to_the_file(tmp_path):
    conf = tmp_path / "x-satz.conf"
    conf.write_text('[theme]\nlogo_path = "design/logo.svg"\ncolor = "#711611"\n', encoding="utf-8")

    settings = read_settings(conf)

    assert settings == Settings(logo=tmp_path / "design" / "logo.svg", color="#711611")


def test_rules_are_off_unless_the_theme_turns_them_on():
    assert Settings().rules is False
    assert settings_from_dict({"theme": {"rules": True}}).rules is True


def test_missing_file_and_empty_values_give_empty_settings(tmp_path):
    assert read_settings(tmp_path / "x-satz.conf") == Settings()
    conf = tmp_path / "x-satz.conf"
    conf.write_text('[theme]\nlogo_path = ""\n', encoding="utf-8")
    assert read_settings(conf) == Settings()


@pytest.mark.parametrize(
    "content",
    ['[brand]\nlogo = "a.svg"\n', '[theme]\nlogos = "a.svg"\n', "theme = 1\n", "[theme\n"],
)
def test_unknown_sections_keys_and_broken_toml_are_errors(tmp_path, content):
    conf = tmp_path / "x-satz.conf"
    conf.write_text(content, encoding="utf-8")

    with pytest.raises(ValueError, match="x-satz.conf"):
        read_settings(conf)


def test_a_dict_gives_the_same_settings_as_the_file(tmp_path):
    data = tomllib.loads(EXAMPLE.read_text(encoding="utf-8"))
    data["theme"] = {"logo_path": "design/logo.svg", "color": "#711611"}

    settings = settings_from_dict(data, tmp_path)

    conf = tmp_path / "x-satz.conf"
    conf.write_text(
        EXAMPLE.read_text(encoding="utf-8").replace(
            "[theme]", '[theme]\nlogo_path = "design/logo.svg"\ncolor = "#711611"', 1
        ),
        encoding="utf-8",
    )
    assert settings == read_settings(conf)
    assert settings.logo == tmp_path / "design" / "logo.svg"


def test_an_empty_dict_gives_empty_settings(tmp_path):
    assert settings_from_dict({}, tmp_path) == Settings()
    assert settings_from_dict({}) == Settings()


def test_without_a_path_every_path_stays_as_written():
    settings = settings_from_dict(
        {
            "theme": {"logo_path": "design/logo.svg"},
            "audio": {"soundfont_path": "~/fonts", "tags": {"cover_path": "cover.png"}},
            "distribute": {"sections": {"Trumpets": {"path": "Brass/Trumpets"}, "Drums": {}}},
        }
    )

    assert settings.logo == Path("design/logo.svg")
    assert settings.audio.soundfont_path == Path("~/fonts")
    assert settings.distribute.tags.cover == Path("cover.png")
    assert [s.folder for s in settings.distribute.sections] == [
        Path("Brass/Trumpets"),
        Path("Drums"),
    ]


def test_without_a_path_the_root_is_joined_but_not_resolved():
    data = {"distribute": {"root_path": "Sections", "sections": {"Drums": {}}}}

    assert settings_from_dict(data).distribute.sections[0].folder == Path("Sections/Drums")


def test_with_a_path_the_sections_still_need_a_root(tmp_path):
    with pytest.raises(ValueError, match="root_path must name the folder"):
        settings_from_dict({"distribute": {"sections": {"Drums": {}}}}, tmp_path)


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ([], "the settings must be a table"),
        ({"brand": {}}, r"unknown section \[brand\]"),
        ({"theme": {"logos": "a.svg"}}, "unknown key 'logos' in \\[theme\\]"),
        ({"output": {"midi": "yes"}}, r"\[output\] midi must be true or false"),
        ({"theme": {"rules": "no"}}, r"\[theme\] rules must be true or false"),
        ({"audio": {"reverb": 2}}, r"\[audio\] reverb must be from 0 to 1"),
    ],
)
def test_wrong_dicts_are_errors_without_a_file_name(tmp_path, data, message):
    with pytest.raises(ValueError, match=f"^{message}") as error:
        settings_from_dict(data, tmp_path)
    assert "x-satz.conf" not in str(error.value)


def test_example_file_is_valid_and_leaves_the_theme_to_the_user():
    settings = read_settings(EXAMPLE)
    assert settings.logo is None and settings.color is None
    assert settings.rules is False


def test_example_file_holds_the_audio_of_a_b_flat_band():
    audio = read_settings(EXAMPLE).audio

    assert audio.transpose["brass.trumpet"] == -2
    assert audio.transpose["brass.tuba"] == -14
    assert audio.count_in == CountIn(31, "f")
    sonatina = "Sonatina_Symphonic_Orchestra"
    assert audio.sounds["brass.trumpet"] == Sound(sonatina, 0, 27, 0.5, 0.01)
    assert audio.sounds["brass.trombone"] == Sound(sonatina, 0, 31, 0.5, 0.01)
    assert audio.softer == 21
    # The family names the SoundFont once and is no sound of its own.
    assert "brass" not in audio.sounds


def test_without_audio_section_the_score_plays_as_written(tmp_path):
    assert read_settings(tmp_path / "x-satz.conf").audio == AudioSettings()


def test_audio_settings_are_read(tmp_path):
    conf = tmp_path / "x-satz.conf"
    conf.write_text(
        "[audio]\nsofter = 9\nreverb = 0.5\n[audio.count_in]\n"
        '[audio.transpose]\n"brass" = -2\n'
        '[audio.sounds]\n"drum" = { soundfont = "Kit", bank = 128 }\n',
        encoding="utf-8",
    )

    audio = read_settings(conf).audio

    assert audio == AudioSettings(
        transpose={"brass": -2},
        sounds={"drum": Sound("Kit", 128, None)},
        count_in=CountIn(),
        reverb=0.5,
        softer=9.0,
    )


@pytest.mark.parametrize(
    "content",
    [
        "[audio]\nloud = 1\n",
        "[audio]\nreverb = 2\n",
        '[audio]\nsofter = "a"\n',
        '[audio.count_in]\ndynamic = "loud"\n',
        "[audio.count_in]\nkey = 200\n",
        '[audio.transpose]\n"brass" = "low"\n',
        '[audio.sounds]\n"brass" = { program = 3 }\n',
        '[audio.sounds]\n"brass" = { soundfont = "A", preset = 3 }\n',
        '[audio.sounds.brass]\nsoundfont = "A"\ntrumpet = 3\n',
        '[audio.sounds]\n"brass" = { soundfont = "A", volume = 20 }\n',
    ],
)
def test_wrong_audio_settings_are_errors(tmp_path, content):
    conf = tmp_path / "x-satz.conf"
    conf.write_text(content, encoding="utf-8")

    with pytest.raises(ValueError, match="audio"):
        read_settings(conf)


def test_nested_tables_give_the_instrument_sounds_and_pass_on_the_soundfont(tmp_path):
    conf = tmp_path / "x-satz.conf"
    conf.write_text(
        "[audio.transpose.brass]\ntrumpet = -2\ntuba = -14\n"
        '[audio.sounds.brass]\nsoundfont = "Orchestra"\nbank = 1\n'
        "trumpet.program = 27\n"
        'tuba = { soundfont = "Other", program = 34 }\n'
        '[audio.sounds.metal]\nsoundfont = "Kit"\n',
        encoding="utf-8",
    )

    audio = read_settings(conf).audio

    assert audio.transpose == {"brass.trumpet": -2, "brass.tuba": -14}
    assert audio.sounds == {
        "brass.trumpet": Sound("Orchestra", 1, 27),
        "brass.tuba": Sound("Other", 1, 34),
        # A family without instruments of its own is a sound for all of it.
        "metal": Sound("Kit", 0, None),
    }


def test_parts_shaping_and_the_soundfont_path_are_read(tmp_path):
    conf = tmp_path / "x-satz.conf"
    conf.write_text(
        '[audio]\nsoundfont_path = "fonts"\n'
        '[audio.sounds.brass]\nsoundfont = "Orchestra"\nswell = 0.5\n'
        "[audio.sounds.brass.horn]\nprogram = 29\nfade_in = 0.01\n"
        "[audio.sounds.brass.tuba]\nprogram = 34\nswell = 0.3\n"
        '[audio.sounds.parts."Trompete 3"]\nprogram = 28\nfade_in = 0.02\n',
        encoding="utf-8",
    )

    audio = read_settings(conf).audio

    # An instrument inherits swell and fade-in from its family and may change them.
    assert audio.sounds == {
        "brass.horn": Sound("Orchestra", 0, 29, 0.5, 0.01),
        "brass.tuba": Sound("Orchestra", 0, 34, 0.3, None),
    }
    assert audio.parts == {"Trompete 3": PartSound(program=28, fade_in=0.02)}
    assert audio.soundfont_path == tmp_path / "fonts"


def test_example_file_shapes_sonatina_and_gives_trumpet_3_the_section():
    audio = read_settings(EXAMPLE).audio

    assert audio.parts["Trompete 3"] == PartSound(program=28)
    assert audio.soundfont_path is not None


@pytest.mark.parametrize(
    "content",
    [
        "[audio.sounds.parts.A]\nvolume = 3\n",
        "[audio.sounds.parts.A]\nprogram = 300\n",
        '[audio.sounds.brass]\nsoundfont = "A"\nswell = 1.5\n',
        '[audio.sounds.brass]\nsoundfont = "A"\nfade_in = -1\n',
        "[audio]\nsoundfont_path = 3\n",
        '[audio.soundfonts.A]\nfile = "a.sf2"\n',
    ],
)
def test_wrong_parts_and_soundfonts_are_errors(tmp_path, content):
    conf = tmp_path / "x-satz.conf"
    conf.write_text(content, encoding="utf-8")

    with pytest.raises(ValueError, match="audio"):
        read_settings(conf)


def test_a_tilde_in_the_soundfont_path_stands_for_the_home_folder(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path / "home"))
    monkeypatch.setenv("USERPROFILE", str(tmp_path / "home"))
    conf = tmp_path / "x-satz.conf"
    conf.write_text('[audio]\nsoundfont_path = "~/fonts"\n', encoding="utf-8")

    assert read_settings(conf).audio.soundfont_path == tmp_path / "home" / "fonts"


def test_output_asks_for_the_musescore_files(tmp_path):
    conf = tmp_path / "x-satz.conf"
    conf.write_text("[output]\nmscz = true\n", encoding="utf-8")
    assert read_settings(conf).mscz is True
    assert read_settings(EXAMPLE).mscz is False

    conf.write_text('[output]\nmscz = "yes"\n', encoding="utf-8")
    with pytest.raises(ValueError, match="mscz must be true or false"):
        read_settings(conf)


def test_output_asks_for_midi_files(tmp_path):
    conf = tmp_path / "x-satz.conf"
    conf.write_text("[output]\nmidi = true\n", encoding="utf-8")
    assert (read_settings(conf).midi, read_settings(conf).mscz) == (True, False)

    conf.write_text("[output]\nmidi = 1\n", encoding="utf-8")
    with pytest.raises(ValueError, match="midi must be true or false"):
        read_settings(conf)


DISTRIBUTE = """
[distribute]
root_path = "band"
pdf_path = "Sheets"
audio_path = "Audio"
video_path = "Video"
score_name = "Score"
band_name = "Full band"

[distribute.sections."Trumpet 1"]
parts = ["Trumpet 1*"]

[distribute.sections.Conductor]
path = "Scores"
files = ["score", "band", "group-score"]
groups = ["*"]
flat = false

[distribute.missing."Trumpet 2"]
"Conductor" = "Trumpet 1*"

[groups.Brass]
parts = ["Trumpet*", "Trombone"]
"""


def test_the_sections_and_groups_of_the_distribution_are_read(tmp_path):
    conf = tmp_path / "x-satz.conf"
    conf.write_text(DISTRIBUTE, encoding="utf-8")

    settings = read_settings(conf).distribute

    assert settings == DistributeSettings(
        sections=[
            Section("Trumpet 1", tmp_path / "band" / "Trumpet 1", ["Trumpet 1*"]),
            Section(
                "Conductor",
                tmp_path / "band" / "Scores",
                [],
                frozenset({"score", "band", "group-score"}),
                ["*"],
                flat=False,
            ),
        ],
        groups=[Group("Brass", ["Trumpet*", "Trombone"])],
        pdf_path="Sheets",
        audio_path="Audio",
        video_path="Video",
        score_name="Score",
        band_name="Full band",
        missing=[Missing("Trumpet 2", {"Conductor": "Trumpet 1*"})],
    )
    assert settings.sections[0].files == DEFAULT_FILES


def test_the_groups_are_read_without_a_distribution(tmp_path):
    conf = tmp_path / "x-satz.conf"
    conf.write_text('[groups."Low Brass"]\nparts = ["Trombone*", "Tuba"]\n', encoding="utf-8")

    settings = read_settings(conf)

    assert settings.groups == [Group("Low Brass", ["Trombone*", "Tuba"])]
    # The distribution gives the files of the same groups to the sections.
    assert settings.distribute.groups == settings.groups


def test_the_tags_take_the_logo_as_cover_unless_they_name_one(tmp_path):
    conf = tmp_path / "x-satz.conf"
    tags = '[audio.tags]\nalbum = "Marches"\nartist = "The Band"\ngenre = "Brass"\n'
    conf.write_text('[theme]\nlogo_path = "logo.svg"\n' + tags, encoding="utf-8")

    assert read_settings(conf).distribute.tags == TagSettings(
        album="Marches", artist="The Band", genre="Brass", cover=tmp_path / "logo.svg"
    )
    own = '[theme]\nlogo_path = "logo.svg"\n' + tags + 'cover_path = "cover.png"\n'
    conf.write_text(own, encoding="utf-8")
    assert read_settings(conf).distribute.tags.cover == tmp_path / "cover.png"
    conf.write_text("[audio.tags]\n", encoding="utf-8")
    assert read_settings(conf).distribute.tags == TagSettings()
    conf.write_text("", encoding="utf-8")
    assert read_settings(conf).distribute.tags is None


def test_without_distribute_section_there_are_no_sections(tmp_path):
    assert read_settings(tmp_path / "x-satz.conf").distribute == DistributeSettings()


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ('[distribute.sections.A]\nparts = ["A"]\n', "root"),
        ('[distribute]\nroot_path = "b"\n[distribute.sections.A]\nfiles = ["pdf"]\n', "knows no"),
        ('[distribute]\nroot_path = "b"\n[distribute.sections.A]\nfolder = "A"\n', "unknown key"),
        ('[distribute]\nroot_path = "b"\n[distribute.sections.A]\nparts = "A"\n', "list of texts"),
        ('[distribute]\nroot_path = "b"\n[distribute.sections.A]\nflat = "no"\n', "true or false"),
        ('[distribute]\nscore_name = "A/B"\n', "file names do not allow"),
        ('[distribute]\nband_name = "Brass"\n[groups.Brass]\nparts = ["T"]\n', "band name"),
        ("[groups.Brass]\nparts = []\n", "at least one part"),
        ('[groups.Brass]\nmembers = ["T"]\n', "unknown key"),
        ('[audio.tags]\ntitle = "T"\n', "unknown key"),
        ("[audio.tags]\nalbum = 3\n", "album must be a text"),
        ('[tags]\nalbum = "A"\n', "unknown section"),
        ('[distribute.missing."T 3"]\n"T 2" = "T 1"\n', "'T 2', which is no section"),
        (
            '[distribute]\nroot_path = "b"\n[distribute.sections.A]\n'
            "[distribute.missing.B]\nA = 1\n",
            "text",
        ),
    ],
)
def test_wrong_distribution_settings_are_errors(tmp_path, content, message):
    conf = tmp_path / "x-satz.conf"
    conf.write_text(content, encoding="utf-8")

    with pytest.raises(ValueError, match=message):
        read_settings(conf)


def test_example_file_distributes_to_neutral_sections():
    settings = read_settings(EXAMPLE).distribute

    assert [section.name for section in settings.sections][-1] == "Conductor"
    assert [group.name for group in settings.groups] == ["Brass", "Rhythm"]
    assert settings.missing == [Missing("Trumpet 2", {"Trumpet 2": "Trumpet 1"})]
