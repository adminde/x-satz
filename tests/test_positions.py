import json
import subprocess
import zipfile
from pathlib import Path

import pymupdf
import pytest

from xsatz import musescore
from xsatz.positions import (
    POSITIONS_KEY,
    BarPosition,
    add_positions,
    bar_starts,
    read_export,
    write_positions,
)


def export(*bars: tuple[int, int | None]) -> str:
    """An export of MuseScore with an outline on a page for every bar, played at a time."""
    outlines = events = ""
    for number, (page, start) in enumerate(bars):
        outlines += f'<element id="{number}" x="{number * 5010}" y="20000" sx="5010" sy="4000"'
        outlines += f' page="{page}"></element>'
        events += f'<event elid="{number}" position="{start}"/>' if start is not None else ""
    return f"<score><elements>{outlines}</elements><events>{events}</events></score>"


# Four bars of two seconds, and a part that draws a rest from the first to the third as one.
SCORE = export((0, 0), (0, 2000), (0, 4000), (1, 6000))
PART = export((0, 0), (1, 6000))
POSITIONS = [BarPosition(0, 1, 0.0, 100.0, 25.1, 20.0), BarPosition(3, 2, 25.1, 100.0, 25.1, 20.0)]


def sheet(path: Path) -> Path:
    doc = pymupdf.open()
    doc.new_page().insert_text((72, 72), "March")
    doc.new_page()
    doc.set_metadata({"title": "March"})
    doc.save(path)
    return path


def written(pdf: Path) -> list | None:
    with pymupdf.open(pdf) as doc:
        kind, value = doc.xref_get_key(-1, "Info")
        if kind != "xref":
            return None
        kind, value = doc.xref_get_key(int(value.split()[0]), POSITIONS_KEY)
    return json.loads(value) if kind == "string" else None


@pytest.fixture
def exports(monkeypatch):
    """MuseScore as a stand-in that writes the given text for every export of positions."""
    texts: list[str | None] = []

    def run(args, timeout=300):
        entries = json.loads(Path(args[args.index("-j") + 1]).read_text("utf-8"))
        for entry, text in zip(entries, texts, strict=True):
            if text is not None:
                Path(entry["out"]).write_text(text, encoding="utf-8")

    monkeypatch.setattr(musescore, "run", run)
    return texts


def test_every_outline_finds_its_bar_by_the_time_it_is_played():
    assert read_export(PART, bar_starts(SCORE)) == POSITIONS


def test_a_repeated_bar_counts_when_it_is_first_played_and_a_skipped_one_not_at_all():
    repeated = export((0, 0), (0, 2000), (0, None)).replace(
        "</events>", '<event elid="0" position="4000"/></events>'
    )

    assert bar_starts(repeated) == [0, 2000, None]
    assert [found.index for found in read_export(repeated, bar_starts(repeated))] == [0, 1]


@pytest.mark.parametrize("score", [[0, 2000], [1000, 1000]])
def test_an_outline_that_fits_no_bar_or_two_is_refused(score):
    with pytest.raises(ValueError):
        read_export(export((0, 1000)), score)


def test_the_positions_go_into_the_document_information_and_change_nothing_else(tmp_path):
    pdf = sheet(tmp_path / "march.pdf")
    before = pdf.read_bytes()

    write_positions(pdf, POSITIONS)

    assert written(pdf) == [[0, 1, 0.0, 100.0, 25.1, 20.0], [3, 2, 25.1, 100.0, 25.1, 20.0]]
    # The positions follow the PDF as MuseScore wrote it, which stays byte for byte.
    assert pdf.read_bytes().startswith(before)
    with pymupdf.open(pdf) as doc:
        assert doc.metadata["title"] == "March"
        assert doc[0].get_text().strip() == "March"


def test_a_pdf_without_document_information_gets_one(tmp_path):
    pdf = tmp_path / "bare.pdf"
    doc = pymupdf.open()
    doc.new_page()
    doc.xref_set_key(-1, "Info", "null")
    doc.save(pdf)

    write_positions(pdf, POSITIONS)

    assert len(written(pdf)) == 2


def score(folder: Path, name: str) -> Path:
    path = folder / f"{name}.mscz"
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("score.mscx", "<museScore><Score/></museScore>")
    return path


def documents(folder: Path, *names: str) -> list[tuple[Path, Path]]:
    return [(score(folder, name), sheet(folder / f"{name}.pdf")) for name in names]


def test_a_pdf_whose_positions_fail_stays_as_it_is(tmp_path, exports):
    sheets = documents(tmp_path, "fits", "none", "other", "broken", "damaged")
    sheets[4][1].write_bytes(b"no PDF")
    before = [pdf.read_bytes() for _, pdf in sheets]
    # The full score comes first, then a part without an export, one at another time and one
    # whose export cannot be read. The last PDF cannot be written.
    exports.extend([SCORE, PART, None, export((0, 1000)), "<score>", PART])

    done = add_positions(score(tmp_path, "score"), sheets, 4, tmp_path)

    assert done == [True, False, False, False, False]
    assert [row[0] for row in written(sheets[0][1])] == [0, 3]
    assert [pdf.read_bytes() for _, pdf in sheets[1:]] == before[1:]


@pytest.mark.parametrize("full", [None, PART])
def test_without_the_bars_of_the_full_score_no_pdf_gets_positions(tmp_path, exports, full):
    exports.extend([full, PART])

    assert add_positions(score(tmp_path, "score"), documents(tmp_path, "part"), 4, tmp_path) == [
        False
    ]


def test_an_export_that_hangs_costs_the_positions_only(tmp_path, monkeypatch):
    def run(args, timeout=300):
        raise subprocess.TimeoutExpired(args, timeout)

    monkeypatch.setattr(musescore, "run", run)

    assert add_positions(score(tmp_path, "score"), documents(tmp_path, "part"), 4, tmp_path) == [
        False
    ]
