from pathlib import Path

import pytest

from xsatz.cli import main
from xsatz.prepare import prepare

FIXTURE = Path(__file__).parent / "fixtures" / "entchen.musicxml"


def test_info_command(capsys):
    assert main(["info", str(FIXTURE)], settings_file=None) == 0
    assert "Trombone" in capsys.readouterr().out


def _parts_with_theme(monkeypatch, tmp_path, pages=2, positions=True):
    """Run ``parts`` with stand-ins and return the logo, colour and mscz wish they get."""
    from xsatz import musescore, parts, theme

    stamped = {}

    def render_parts(source, out_dir=None, mscz=False, groups=None):
        stamped.update(mscz=mscz, groups=groups)
        pdf = tmp_path / "piece - Horn.pdf"
        pdf.write_text("pdf")
        found = parts.PartsResult(
            Path(source), [parts.Part("Horn", pdf, pages, 12.0, positions=positions)], ""
        )
        found.margin, found.group_margin = 42.0, 36.0
        for group in groups:
            score = tmp_path / f"piece - {group.name}.pdf"
            score.write_text("pdf")
            found.groups.append(parts.Part(group.name, score, 5, 12.0, positions=True))
        return found

    def load_logo(path):
        stamped.setdefault("loaded", []).append(path)
        warnings = ["the logo has text"] if path.stem == "text" else []
        return theme.Logo(path, 1.0, (0, 0, 0), warnings=warnings)

    def stamp_logo(pdf, logo, color=None, **options):
        stamped.update(logo=logo.path, color=color, rules=options["rules"])
        stamped.setdefault("margins", {})[Path(pdf).stem] = options["margin"]
        return theme.StampResult(Path(pdf), logo.path, pages, pages, color or (0, 0, 0))

    monkeypatch.setattr(musescore, "version", lambda: "4.7")
    monkeypatch.setattr(parts, "render_parts", render_parts)
    monkeypatch.setattr(theme, "load_logo", load_logo)
    monkeypatch.setattr(theme, "stamp_logo", stamp_logo)
    return stamped


def test_settings_file_gives_logo_and_colour(tmp_path, monkeypatch):
    conf = tmp_path / "x-satz.conf"
    conf.write_text('[theme]\nlogo_path = "logo.svg"\ncolor = "#711611"\n', encoding="utf-8")
    stamped = _parts_with_theme(monkeypatch, tmp_path)

    assert main(["parts", str(FIXTURE)], settings_file=conf) == 0

    assert stamped["logo"] == tmp_path / "logo.svg"
    assert stamped["color"] == pytest.approx((0x71 / 255, 0x16 / 255, 0x11 / 255))


def test_the_logo_is_loaded_once_for_all_scores_and_warns_once(tmp_path, monkeypatch, capsys):
    stamped = _parts_with_theme(monkeypatch, tmp_path)
    logo = tmp_path / "text.svg"

    assert main(["parts", str(FIXTURE), str(FIXTURE), "--logo", str(logo)], settings_file=None) == 0

    assert stamped["loaded"] == [logo]
    assert capsys.readouterr().out.count("the logo has text") == 1


@pytest.mark.parametrize("command", ["render", "parts"])
def test_a_missing_logo_ends_the_command_before_anything_is_set(
    tmp_path, monkeypatch, capsys, command
):
    from xsatz import musescore

    monkeypatch.setattr(musescore, "version", lambda: "4.7")
    monkeypatch.setattr(musescore, "run", lambda *a, **k: pytest.fail("MuseScore was started"))
    options = ["--logo", str(tmp_path / "missing.svg"), "--out", str(tmp_path / "out")]

    assert main([command, str(FIXTURE), *options], settings_file=None) == 2

    assert "ERROR: logo not found" in capsys.readouterr().out


def test_options_win_over_the_settings_file(tmp_path, monkeypatch):
    conf = tmp_path / "x-satz.conf"
    conf.write_text('[theme]\nlogo_path = "logo.svg"\ncolor = "#711611"\n', encoding="utf-8")
    stamped = _parts_with_theme(monkeypatch, tmp_path)
    options = ["--logo", str(tmp_path / "other.svg"), "--color", "#FFFFFF"]

    assert main(["parts", str(FIXTURE), *options], settings_file=conf) == 0

    assert stamped["logo"] == tmp_path / "other.svg"
    assert stamped["color"] == (1.0, 1.0, 1.0)


@pytest.mark.parametrize(
    ("setting", "options", "rules"),
    [
        ("", [], False),
        ("rules = true\n", [], True),
        ("rules = true\n", ["--no-rules"], False),
        ("", ["--rules"], True),
    ],
)
def test_rules_come_from_the_option_else_the_settings_file(
    tmp_path, monkeypatch, setting, options, rules
):
    conf = tmp_path / "x-satz.conf"
    conf.write_text(f'[theme]\nlogo_path = "logo.svg"\n{setting}', encoding="utf-8")
    stamped = _parts_with_theme(monkeypatch, tmp_path)

    assert main(["parts", str(FIXTURE), *options], settings_file=conf) == 0

    assert stamped["rules"] is rules


def test_broken_settings_file_stops_with_an_error(tmp_path, capsys):
    conf = tmp_path / "x-satz.conf"
    conf.write_text('[brand]\nlogo = "logo.svg"\n', encoding="utf-8")

    assert main(["info", str(FIXTURE)], settings_file=conf) == 2
    assert "unknown section [brand]" in capsys.readouterr().out


def test_parts_command_warns_about_parts_longer_than_two_pages(tmp_path, monkeypatch, capsys):
    _parts_with_theme(monkeypatch, tmp_path, pages=3)

    assert main(["parts", str(FIXTURE)], settings_file=None) == 0

    out = capsys.readouterr().out
    assert "piece - Horn.pdf: 3 pages, system distance 12 sp" in out
    assert "WARNING: Horn needs more than 2 pages" in out


def test_parts_command_warns_about_sheets_without_the_positions_of_the_bars(
    tmp_path, monkeypatch, capsys
):
    _parts_with_theme(monkeypatch, tmp_path, positions=False)

    assert main(["parts", str(FIXTURE)], settings_file=None) == 0

    assert "WARNING: the PDF holds no positions of its bars" in capsys.readouterr().out


def test_parts_command_builds_the_scores_of_the_groups_of_the_settings(
    tmp_path, monkeypatch, capsys
):
    conf = tmp_path / "x-satz.conf"
    conf.write_text(
        '[theme]\nlogo_path = "logo.svg"\n[groups."Low Brass"]\nparts = ["Horn", "Tuba"]\n',
        encoding="utf-8",
    )
    stamped = _parts_with_theme(monkeypatch, tmp_path)

    assert main(["parts", str(FIXTURE)], settings_file=conf) == 0

    assert [group.name for group in stamped["groups"]] == ["Low Brass"]
    out = capsys.readouterr().out
    assert "1 parts, 1 group scores" in out
    assert "piece - Low Brass.pdf: 5 pages" in out
    # A group score may have as many pages as it needs, and has the margin of the score.
    assert "WARNING" not in out
    assert stamped["margins"] == {"piece - Horn": 42.0, "piece - Low Brass": 36.0}


OUTPUT_MSCZ = "[output]\nmscz = true\n"


@pytest.mark.parametrize(
    ("conf", "option", "kept"),
    [
        ("", [], False),
        (OUTPUT_MSCZ, [], True),
        (OUTPUT_MSCZ, ["--no-mscz"], False),
        ("", ["--mscz"], True),
    ],
)
def test_mscz_option_wins_over_the_settings_file(tmp_path, monkeypatch, conf, option, kept):
    settings = tmp_path / "x-satz.conf"
    settings.write_text(conf, encoding="utf-8")
    stamped = _parts_with_theme(monkeypatch, tmp_path)

    assert main(["parts", str(FIXTURE), *option], settings_file=settings) == 0

    assert stamped["mscz"] is kept


@pytest.mark.parametrize(
    ("conf", "option", "midi"),
    [
        ("", [], False),
        ("[output]\nmidi = true\n", [], True),
        ("[output]\nmidi = true\n", ["--no-midi"], False),
        ("", ["--midi"], True),
    ],
)
def test_midi_option_wins_over_the_settings_file(tmp_path, monkeypatch, conf, option, midi):
    from xsatz import audio, musescore

    settings = tmp_path / "x-satz.conf"
    settings.write_text(conf, encoding="utf-8")
    asked = {}

    def render_audio(source, out_dir=None, sounds=None, midi=False, groups=None):
        asked["midi"] = midi
        raise ValueError("stops here")

    monkeypatch.setattr(musescore, "version", lambda: "4.7")
    monkeypatch.setattr(audio, "render_audio", render_audio)

    assert main(["audio", str(FIXTURE), *option], settings_file=settings) == 2

    assert asked["midi"] is midi


def _sections(tmp_path: Path) -> Path:
    """A settings file with one section for the trombone of the fixture and its folder."""
    (tmp_path / "band" / "Trombone").mkdir(parents=True)
    conf = tmp_path / "x-satz.conf"
    conf.write_text(
        '[distribute]\nroot_path = "band"\n[distribute.sections.Trombone]\nparts = ["Trombone"]\n',
        encoding="utf-8",
    )
    return conf


def test_distribute_copies_existing_files_into_the_sections(tmp_path, capsys):
    conf = _sections(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    (out / "March - Trombone.pdf").write_text("part", encoding="utf-8")
    (out / "March.mp3").write_text("band", encoding="utf-8")

    assert main(["distribute", str(out), "--dry-run"], settings_file=conf) == 0
    assert not (tmp_path / "band" / "Trombone" / "March.mp3").exists()
    assert main(["distribute", str(out)], settings_file=conf) == 0

    assert (tmp_path / "band" / "Trombone" / "March - Trombone.pdf").read_text() == "part"
    assert "'March' distributed: 2 new, 0 replaced, 0 unchanged" in capsys.readouterr().out


def test_distribute_reads_the_folder_of_a_piece_and_check_checks_them_all(tmp_path, capsys):
    conf = _sections(tmp_path)
    conf.write_text(
        '[distribute]\nroot_path = "band"\npdf_path = "Sheets"\n'
        '[distribute.sections.Trombone]\nparts = ["Trombone"]\n',
        encoding="utf-8",
    )
    sheets = tmp_path / "current" / "March" / "Sheets"
    sheets.mkdir(parents=True)
    (sheets / "March - Trombone.pdf").write_text("part", encoding="utf-8")
    (tmp_path / "band" / "Trombone" / "Polka.pdf").write_text("old", encoding="utf-8")

    assert main(["check", str(tmp_path / "current")], settings_file=conf) == 0
    assert main(["distribute", str(sheets.parent)], settings_file=conf) == 0
    target = tmp_path / "band" / "Trombone" / "Sheets" / "March - Trombone.pdf"
    assert target.read_text(encoding="utf-8") == "part"
    output = capsys.readouterr().out
    assert "OK    'March'" in output
    assert "'Polka': 1 files" in output
    assert "1 pieces in order, 0 with problems, 1 files of no piece" in output


def test_distribute_copies_nothing_when_a_name_does_not_fit(tmp_path, capsys):
    conf = _sections(tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    (out / "March - Trombone.pdf").write_text("part", encoding="utf-8")
    (out / "March - Tuba.pdf").write_text("part", encoding="utf-8")

    assert main(["distribute", str(out)], settings_file=conf) == 1

    assert not list((tmp_path / "band").rglob("*.pdf"))
    out = capsys.readouterr().out
    assert "FAIL  distribution of 'March': nothing copied, 1 problems" in out
    assert "no section gets the part 'Tuba'" in out


def test_parts_distribute_builds_in_a_temporary_folder(tmp_path, monkeypatch):
    from xsatz import musescore, parts

    conf = _sections(tmp_path)
    used = {}

    def render_parts(source, out_dir=None, mscz=False, groups=None):
        used["out_dir"] = Path(out_dir)
        pdf = Path(out_dir) / "entchen - Trombone.pdf"
        pdf.write_text("pdf", encoding="utf-8")
        return parts.PartsResult(Path(source), [parts.Part("Trombone", pdf, 1, 12.0)], "")

    monkeypatch.setattr(musescore, "version", lambda: "4.7")
    monkeypatch.setattr(parts, "render_parts", render_parts)

    assert main(["parts", str(FIXTURE), "--distribute"], settings_file=conf) == 0

    assert (tmp_path / "band" / "Trombone" / "entchen - Trombone.pdf").read_text() == "pdf"
    assert used["out_dir"] != FIXTURE.parent
    assert not used["out_dir"].exists()


def test_parts_distribute_checks_the_sections_before_building(tmp_path, monkeypatch, capsys):
    from xsatz import musescore, parts

    conf = _sections(tmp_path)
    (tmp_path / "band" / "Trombone" / "entchen.pdf").write_text("old", encoding="utf-8")
    monkeypatch.setattr(musescore, "version", lambda: "4.7")
    monkeypatch.setattr(parts, "render_parts", lambda *a, **k: pytest.fail("built anyway"))

    assert main(["parts", str(FIXTURE), "--distribute"], settings_file=conf) == 1

    assert "entchen.pdf is no file X-Satz writes for 'entchen'" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("args", "conf", "message"),
    [
        (["parts", str(FIXTURE), "--dry-run"], False, "need --distribute"),
        (["parts", str(FIXTURE), "--distribute"], None, "needs sections"),
        (["render", str(FIXTURE), "--distribute", "--fmt", "png"], False, "--fmt pdf"),
        (["audio", str(FIXTURE), str(FIXTURE), "--distribute", "--piece", "A"], False, "one"),
        (["distribute", str(FIXTURE)], None, "needs sections"),
    ],
)
def test_options_of_a_distribution_that_cannot_work_are_errors(
    tmp_path, capsys, args, conf, message
):
    settings = _sections(tmp_path) if conf is False else None

    assert main(args, settings_file=settings) == 2

    assert message in capsys.readouterr().out


def test_render_command_warns_about_a_score_without_the_positions_of_the_bars(
    tmp_path, monkeypatch, capsys
):
    from xsatz import musescore, render

    def rendered(source, *args, **kwargs):
        prepared = prepare(FIXTURE, tmp_path / "copy.musicxml")
        return render.RenderResult(Path(source), [tmp_path / "score.pdf"], "", prepared)

    monkeypatch.setattr(musescore, "version", lambda: "MuseScore 4")
    monkeypatch.setattr(render, "render", rendered)

    assert main(["render", str(FIXTURE)], settings_file=None) == 0

    assert "WARNING: the PDF holds no positions of its bars" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("options", "rules", "line"),
    [
        ([], False, "logo on 13 pages\n"),
        (["--rules"], True, "logo on 13 pages, 13 rules\n"),
    ],
)
def test_render_command_draws_the_rules_only_when_asked_for(
    tmp_path, monkeypatch, capsys, options, rules, line
):
    from xsatz import musescore, render, theme

    wishes = []

    def rendered(source, *args, **kwargs):
        return render.RenderResult(Path(source), [tmp_path / "score.pdf"], "")

    def stamp_logo(pdf, logo, color=None, **options):
        wishes.append(options["rules"])
        return theme.StampResult(pdf, logo.path, 13, 13 if options["rules"] else 0, (0, 0, 0))

    monkeypatch.setattr(musescore, "version", lambda: "MuseScore 4")
    monkeypatch.setattr(render, "render", rendered)
    monkeypatch.setattr(theme, "load_logo", lambda path: theme.Logo(path, 1.0, (0, 0, 0)))
    monkeypatch.setattr(theme, "stamp_logo", stamp_logo)

    assert main(["render", str(FIXTURE), "--logo", "logo.svg", *options], settings_file=None) == 0

    assert wishes == [rules]
    assert line in capsys.readouterr().out


def _render_with_logo(monkeypatch, tmp_path) -> dict:
    """The render command with everything but the command itself replaced."""
    from xsatz import musescore, render, theme

    calls = {"loaded": [], "stamped": []}

    def rendered(source, *args, **kwargs):
        return render.RenderResult(Path(source), [tmp_path / "score.pdf"], "")

    def load_logo(path):
        calls["loaded"].append(path)
        return theme.Logo(path, 1.0, (0, 0, 0), warnings=["the logo has text"])

    def stamp_logo(pdf, logo, color=None, **options):
        calls["stamped"].append(logo.path)
        return theme.StampResult(pdf, logo.path, 1, 0, (0, 0, 0))

    monkeypatch.setattr(musescore, "version", lambda: "MuseScore 4")
    monkeypatch.setattr(render, "render", rendered)
    monkeypatch.setattr(theme, "load_logo", load_logo)
    monkeypatch.setattr(theme, "stamp_logo", stamp_logo)
    return calls


def test_render_loads_the_logo_once_for_all_scores_and_warns_once(tmp_path, monkeypatch, capsys):
    calls = _render_with_logo(monkeypatch, tmp_path)

    assert main(["render", str(FIXTURE), str(FIXTURE), "--logo", "a.svg"], settings_file=None) == 0

    assert calls == {"loaded": [Path("a.svg")], "stamped": [Path("a.svg")] * 2}
    assert capsys.readouterr().out.count("WARNING: the logo has text") == 1


@pytest.mark.parametrize("options", [["--raw"], ["--fmt", "png"]])
def test_render_needs_no_logo_for_raw_scores_and_other_formats(tmp_path, monkeypatch, options):
    calls = _render_with_logo(monkeypatch, tmp_path)

    command = ["render", str(FIXTURE), "--logo", "a.svg", *options]
    assert main(command, settings_file=None) == 0

    assert calls == {"loaded": [], "stamped": []}
