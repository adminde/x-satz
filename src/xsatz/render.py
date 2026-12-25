"""MusicXML -> PDF/PNG/MSCZ/MID through MuseScore (headless)."""

from __future__ import annotations

import shutil
import tempfile
from dataclasses import dataclass
from importlib import resources
from pathlib import Path

from xsatz import musescore
from xsatz.mscz import add_copyright_frame, shrink_blank_lines
from xsatz.positions import add_positions
from xsatz.prepare import PrepareResult, prepare
from xsatz.xmlinfo import bar_lengths, load


@dataclass
class RenderResult:
    source: Path
    outputs: list[Path]
    log: str
    prepared: PrepareResult | None = None
    copyright_frame: bool = False
    # Whether the PDF holds the positions of its bars.
    positions: bool = False
    # MuseScore's file the PDF was exported from, when it was asked for.
    mscz: Path | None = None

    @property
    def ok(self) -> bool:
        return bool(self.outputs)


def default_style() -> Path:
    """The full score style that ships with X-Satz."""
    return Path(str(resources.files("xsatz") / "styles" / "score.mss"))


def render(
    source: str | Path,
    out_dir: str | Path | None = None,
    fmt: str = "pdf",
    style: str | Path | None = None,
    prepared: bool = True,
    mscz: bool = False,
) -> RenderResult:
    """Render ``source`` with MuseScore.

    Without ``out_dir`` the result is written next to ``source``. With ``prepared``
    MuseScore reads a prepared copy of the MusicXML and the copyright goes into a frame on
    the first page of MuseScore's file before the export, and a PDF gets the positions of
    its bars. Otherwise MuseScore reads the original once. With ``mscz`` MuseScore's file of
    a prepared render is written next to the result as well, so that it can be opened and
    checked in MuseScore.
    """
    source = Path(source)
    out_dir = Path(out_dir) if out_dir is not None else source.parent
    target = out_dir / f"{source.stem}.{fmt}"
    if target.resolve() == source.resolve():
        raise ValueError(f"{source}: rendering to {fmt} would overwrite the source")
    out_dir.mkdir(parents=True, exist_ok=True)
    styled = ["-S", str(style)] if style else []
    log = ""
    info = None
    frame = positions = failed = False
    kept = None
    with tempfile.TemporaryDirectory(prefix="xsatz-") as work:
        if not prepared:
            log += _run([*styled, "-o", str(target), str(source)])
        else:
            reads = Path(work) / f"{source.stem}.musicxml"
            info = prepare(source, reads, style)
            score = Path(work) / f"{source.stem}.mscz"
            log += _run([*styled, "-o", str(score), str(reads)])
            if score.exists():
                frame = add_copyright_frame(score, info.titles.rights)
                shrink_blank_lines(score)
                if fmt == "mscz":
                    shutil.copyfile(score, target)
                    kept = target if mscz else None
                else:
                    if fmt == "pdf":
                        # An old PDF at the target must neither get the positions of the bars nor
                        # pass for the result when the export fails.
                        pdf = score.with_suffix(".pdf")
                        log += _run(["-o", str(pdf), str(score)])
                        failed = not pdf.exists()
                        if not failed:
                            bars = len(bar_lengths(load(source)))
                            positions = add_positions(score, [(score, pdf)], bars, Path(work))[0]
                            shutil.copyfile(pdf, target)
                    else:
                        log += _run(["-o", str(target), str(score)])
                    if mscz:
                        kept = target.with_suffix(".mscz")
                        shutil.copyfile(score, kept)
    # MuseScore writes one PNG per page as name-1.png, name-2.png, so the target name itself
    # does not exist after a PNG export.
    outputs = [target] if target.exists() else sorted(out_dir.glob(f"{source.stem}-*.{fmt}"))
    if failed:
        outputs = []
    return RenderResult(source, outputs, log[-2000:], info, frame, positions, kept)


def _run(args: list[str]) -> str:
    res = musescore.run(args)
    return res.stdout + res.stderr
