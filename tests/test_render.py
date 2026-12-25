import json
import subprocess
import zipfile
from pathlib import Path

import pymupdf
import pytest

from xsatz import musescore
from xsatz.render import render

SCORE = (
    '<?xml version="1.0" encoding="UTF-8"?><museScore version="4.70"><Score>'
    '<Staff id="1"><Measure/></Staff></Score></museScore>'
)


@pytest.fixture
def fake_musescore(monkeypatch):
    """Replace the MuseScore call by one that writes the target file given with -o, and one
    outline of a bar for a job.
    """
    calls: list[list[str]] = []

    def run(args: list[str], timeout: int = 300) -> subprocess.CompletedProcess[str]:
        calls.append(args)
        if "-j" in args:
            for entry in json.loads(Path(args[args.index("-j") + 1]).read_text("utf-8")):
                outline = '<element id="0" x="200" y="400" sx="600" sy="800" page="0"/>'
                played = '<events><event elid="0" position="0"/></events>'
                export = f"<score><elements>{outline}</elements>{played}</score>"
                Path(entry["out"]).write_text(export)
            return subprocess.CompletedProcess(args, 0, "", "")
        target = Path(args[args.index("-o") + 1])
        if target.suffix == ".mscz":
            with zipfile.ZipFile(target, "w") as archive:
                archive.writestr("score.mscx", SCORE)
        else:
            doc = pymupdf.open()
            doc.new_page()
            doc.save(target)
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(musescore, "run", run)
    return calls


def test_render_writes_next_to_source_by_default(tmp_path, fake_musescore):
    source = tmp_path / "scores" / "piece.musicxml"
    source.parent.mkdir()
    source.write_text("<score-partwise/>")

    res = render(source)

    assert res.ok
    assert res.outputs == [source.parent / "piece.pdf"]


def test_render_writes_to_given_directory(tmp_path, fake_musescore):
    source = tmp_path / "piece.musicxml"
    source.write_text("<score-partwise/>")

    res = render(source, tmp_path / "out" / "nested", style=tmp_path / "score.mss")

    assert res.outputs == [tmp_path / "out" / "nested" / "piece.pdf"]
    assert fake_musescore[0][:2] == ["-S", str(tmp_path / "score.mss")]


DORICO_LIKE = Path(__file__).parent / "fixtures" / "dorico_like.musicxml"


def test_render_reads_a_prepared_copy_and_keeps_the_original(tmp_path, fake_musescore):
    before = DORICO_LIKE.read_bytes()

    res = render(DORICO_LIKE, tmp_path)

    imports, exports, _ = fake_musescore
    read = Path(imports[-1])
    assert read != DORICO_LIKE
    assert read.name == "dorico_like.musicxml"
    assert not read.exists()  # the temporary copy is gone after rendering
    assert res.prepared is not None and res.prepared.credits_removed == 7
    assert DORICO_LIKE.read_bytes() == before
    # MuseScore imports into its own file, which gets the copyright frame, then exports.
    assert Path(imports[imports.index("-o") + 1]).suffix == ".mscz"
    # The PDF is finished in the working directory before it goes to its place.
    assert Path(exports[1]).name == "dorico_like.pdf" and Path(exports[1]).parent != tmp_path
    assert exports[2] == imports[imports.index("-o") + 1]
    assert res.copyright_frame


def test_mscz_output_is_the_edited_file(tmp_path, fake_musescore):
    res = render(DORICO_LIKE, tmp_path, fmt="mscz")

    assert len(fake_musescore) == 1
    with zipfile.ZipFile(res.outputs[0]) as archive:
        assert "copyright" in archive.read("score.mscx").decode("utf-8")


def test_musescore_file_is_kept_next_to_the_pdf_on_request(tmp_path, fake_musescore):
    res = render(DORICO_LIKE, tmp_path, mscz=True)

    assert res.outputs == [tmp_path / "dorico_like.pdf"]
    assert res.mscz == tmp_path / "dorico_like.mscz"
    with zipfile.ZipFile(res.mscz) as archive:
        assert "copyright" in archive.read("score.mscx").decode("utf-8")
    assert render(DORICO_LIKE, tmp_path / "plain").mscz is None
    assert not (tmp_path / "plain" / "dorico_like.mscz").exists()


def test_the_pdf_of_a_prepared_score_holds_the_positions_of_its_bars(tmp_path, fake_musescore):
    res = render(DORICO_LIKE, tmp_path)

    assert res.positions
    assert b"[[0,1,1.0,2.0,3.0,4.0]]" in res.outputs[0].read_bytes()
    assert not render(DORICO_LIKE, tmp_path / "raw", prepared=False).positions
    assert not render(DORICO_LIKE, tmp_path / "mscz", fmt="mscz").positions


def test_an_old_pdf_does_not_pass_for_the_result_of_a_failed_export(tmp_path, monkeypatch):
    old = tmp_path / "dorico_like.pdf"
    old.write_bytes(b"old")

    def run(args, timeout=300):
        if args[-1].endswith(".musicxml"):
            with zipfile.ZipFile(args[args.index("-o") + 1], "w") as archive:
                archive.writestr("score.mscx", SCORE)
        return subprocess.CompletedProcess(args, 0, "", "")

    monkeypatch.setattr(musescore, "run", run)

    res = render(DORICO_LIKE, tmp_path)

    assert not res.ok and not res.positions
    assert old.read_bytes() == b"old"


def test_raw_render_reads_the_original(tmp_path, fake_musescore):
    res = render(DORICO_LIKE, tmp_path, prepared=False)

    assert fake_musescore[0][-1] == str(DORICO_LIKE)
    assert res.prepared is None


def test_render_never_overwrites_its_source(tmp_path, fake_musescore):
    source = tmp_path / "piece.musicxml"
    source.write_text("<score-partwise/>")

    with pytest.raises(ValueError):
        render(source, fmt="musicxml")
    assert source.read_text() == "<score-partwise/>"
    assert fake_musescore == []


def test_default_style_ships_with_the_package():
    from xsatz.render import default_style

    style = default_style()
    assert style.name == "score.mss"
    assert "<musicalSymbolFont>Bravura</musicalSymbolFont>" in style.read_text(encoding="utf-8")
