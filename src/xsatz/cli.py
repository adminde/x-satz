"""Command line: xsatz <command> ..."""

from __future__ import annotations

import argparse
import sys
import tempfile
from collections import Counter
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import TYPE_CHECKING

from xsatz import __version__, musescore
from xsatz.config import SETTINGS_FILE, Settings, read_settings
from xsatz.theme import Logo, parse_color

if TYPE_CHECKING:
    from xsatz.distribute import Output, Plan


def _cmd_info(a: argparse.Namespace) -> int:
    from xsatz.xmlinfo import analyze, format_info

    for f in a.files:
        print(format_info(analyze(f)), end="\n\n")
    return 0


def _theme(a: argparse.Namespace) -> tuple[Path | None, tuple[float, float, float] | None]:
    """Logo and accent colour of the theme: the options, else the settings."""
    settings: Settings = a.settings
    logo = a.logo or settings.logo
    color = a.color
    if color is None and settings.color:
        color = parse_color(settings.color)
    return logo, color


def _rules(a: argparse.Namespace) -> bool:
    """Whether the PDFs get the rules of the theme: the option, else the settings."""
    return a.rules if a.rules is not None else a.settings.rules


def _mscz(a: argparse.Namespace) -> bool:
    """Whether to keep MuseScore's files: the option, else the settings."""
    return a.mscz if a.mscz is not None else a.settings.mscz


def _midi(a: argparse.Namespace) -> bool:
    """Whether to write MIDI files as well: the option, else the settings."""
    return a.midi if a.midi is not None else a.settings.midi


def _distribution_error(a: argparse.Namespace) -> str:
    """Why the options of a distribution cannot work together, else ""."""
    if not a.distribute:
        return "--piece and --dry-run need --distribute" if a.piece or a.dry_run else ""
    if not a.settings.distribute.sections:
        return "--distribute needs sections in [distribute] of x-satz.conf"
    if a.piece and len(a.files) > 1:
        return "--piece names one piece, give one file"
    return ""


@contextmanager
def _out_dir(a: argparse.Namespace) -> Iterator[Path | None]:
    """The output directory of a build command.

    A distribution without --out builds in a temporary directory, so that the files exist
    in the sections only and not a second time next to the MusicXML.
    """
    if a.out is not None or not a.distribute:
        yield a.out
        return
    with tempfile.TemporaryDirectory(prefix="xsatz-") as work:
        yield Path(work)


def _piece_and_parts(a: argparse.Namespace, source: Path) -> tuple[str, list[str]]:
    from xsatz.prepare import part_names
    from xsatz.xmlinfo import load

    return a.piece or source.stem, part_names(load(source))


def _precheck(a: argparse.Namespace, source: Path) -> bool:
    """Whether the sections are ready for the files of ``source``.

    Checked before building, so that a misnamed file in a section shows up before MuseScore
    runs for minutes.
    """
    if not a.distribute:
        return True
    from xsatz.distribute import plan_on_disk

    piece, parts = _piece_and_parts(a, source)
    checked = plan_on_disk(piece, [], parts, a.settings.distribute)
    if not checked.ok:
        _report_problems(checked.piece, checked.problems, checked.notes)
    return checked.ok


def _distribute(a: argparse.Namespace, source: Path, outputs: list[Output]) -> bool:
    """Distribute the files built from ``source`` when asked to. False when that failed."""
    if not a.distribute:
        return True
    from xsatz.distribute import plan_on_disk

    piece, parts = _piece_and_parts(a, source)
    checked = plan_on_disk(piece, outputs, parts, a.settings.distribute, musicxml=source)
    return _carry_out(checked, a.dry_run)


def _report_problems(piece: str, problems: list[str], notes: list[str] | None = None) -> None:
    print(f"FAIL  distribution of {piece!r}: nothing copied, {len(problems)} problems")
    for note in notes or []:
        print(f"      = {note}")
    for problem in problems:
        print(f"      - {problem}")


def _carry_out(checked: Plan, dry_run: bool) -> bool:
    from xsatz.distribute import NEW, REPLACED, UNCHANGED, execute

    if not checked.ok:
        _report_problems(checked.piece, checked.problems, checked.notes)
        return False
    if not dry_run:
        try:
            execute(checked)
        except OSError as exc:
            print(f"FAIL  distribution of {checked.piece!r} stopped: {exc}")
            return False
    for note in checked.notes:
        print(f"      = {note}")
    for copy in checked.operations:
        print(f"      {copy.status:<9} {copy.section}: {copy.target}")
    counts = Counter(copy.status for copy in checked.operations)
    done = "would be distributed" if dry_run else "distributed"
    print(
        f"OK    {checked.piece!r} {done}: {counts[NEW]} new, {counts[REPLACED]} replaced, "
        f"{counts[UNCHANGED]} unchanged"
    )
    return True


def _cmd_render(a: argparse.Namespace) -> int:
    try:
        logo, color = _theme(a)
    except ValueError as exc:
        print(f"ERROR: {exc}")
        return 2
    error = _distribution_error(a)
    if not error and a.distribute and a.fmt != "pdf":
        error = "--distribute needs --fmt pdf"
    if error:
        print(f"ERROR: {error}")
        return 2
    with _out_dir(a) as out:
        return _render_files(a, out, logo, color)


def _load_logo(path: Path) -> Logo:
    """The logo for all PDFs of the command, with its warnings printed."""
    from xsatz.theme import load_logo

    logo = load_logo(path)
    for warning in logo.warnings:
        print(f"WARNING: {warning}")
    return logo


def _render_files(a: argparse.Namespace, out: Path | None, logo_path, color) -> int:
    from xsatz.distribute import outputs_of_render
    from xsatz.render import default_style, render
    from xsatz.theme import stamp_logo

    print("MuseScore:", musescore.version())
    style = None if a.raw else (a.style or default_style())
    try:
        logo = _load_logo(logo_path) if logo_path and a.fmt == "pdf" and not a.raw else None
    except (FileNotFoundError, ValueError) as exc:
        print(f"ERROR: {exc}")
        return 2
    failed = 0
    for f in a.files:
        if not _precheck(a, f):
            failed += 1
            continue
        res = render(f, out, a.fmt, style, prepared=not a.raw, mscz=_mscz(a))
        if res.prepared:
            p = res.prepared
            print(
                f"      prepared: {p.credits_removed} credits removed, "
                f"{p.directions_split} directions split, title {p.titles.title!r}"
            )
        if res.ok:
            print(f"OK    {res.source.name} -> {', '.join(map(str, res.outputs))}")
            if res.mscz and res.mscz not in res.outputs:
                print(f"      MuseScore file: {res.mscz}")
            if res.prepared and a.fmt == "pdf" and not res.positions:
                print("      WARNING: the PDF holds no positions of its bars")
            if logo:
                titles = res.prepared.titles if res.prepared else None
                block = [titles.label, *titles.lines] if titles else []
                stamp = stamp_logo(res.outputs[0], logo, color, title_block=block, rules=_rules(a))
                drawn = f", {stamp.rules} rules" if _rules(a) else ""
                print(f"      logo on {stamp.pages} pages{drawn}")
            if not _distribute(a, f, outputs_of_render(res)):
                failed += 1
        else:
            failed += 1
            print(f"FAIL  {res.source.name}\n{res.log}")
    return 1 if failed else 0


def _cmd_parts(a: argparse.Namespace) -> int:
    try:
        logo, color = _theme(a)
    except ValueError as exc:
        print(f"ERROR: {exc}")
        return 2
    error = _distribution_error(a)
    if error:
        print(f"ERROR: {error}")
        return 2
    with _out_dir(a) as out:
        return _parts_files(a, out, logo, color)


def _parts_files(a: argparse.Namespace, out: Path | None, logo_path, color) -> int:
    from xsatz.distribute import outputs_of_parts
    from xsatz.parts import MAX_PAGES, render_parts
    from xsatz.theme import stamp_logo

    print("MuseScore:", musescore.version())
    try:
        logo = _load_logo(logo_path) if logo_path else None
    except (FileNotFoundError, ValueError) as exc:
        print(f"ERROR: {exc}")
        return 2
    failed = 0
    for f in a.files:
        if not _precheck(a, f):
            failed += 1
            continue
        try:
            res = render_parts(f, out, mscz=_mscz(a), groups=a.settings.groups)
        except ValueError as exc:
            print(f"ERROR: {exc}")
            return 2
        if not res.ok:
            failed += 1
            print(f"FAIL  {res.source.name}\n{res.log}")
            continue
        lines = res.prepared.titles.lines if res.prepared else []
        groups = f", {len(res.groups)} group scores" if res.groups else ""
        print(f"OK    {res.source.name}: {len(res.parts)} parts{groups}")
        documents = [(part, res.margin, True) for part in res.parts]
        documents += [(group, res.group_margin, False) for group in res.groups]
        for part, margin, fits in documents:
            print(
                f"      {part.output}: {part.pages} pages, "
                f"system distance {part.system_distance:g} sp"
            )
            if part.mscz:
                print(f"      MuseScore file: {part.mscz}")
            if not part.positions:
                print("      WARNING: the PDF holds no positions of its bars")
            if logo:
                stamp_logo(
                    part.output,
                    logo,
                    color,
                    margin=margin,
                    title_block=[part.name, *lines],
                    rules=_rules(a),
                )
            if part.breaks:
                print(f"      {part.breaks} system breaks before texts at the right margin")
            if fits and part.pages > MAX_PAGES:
                print(f"      WARNING: {part.name} needs more than {MAX_PAGES} pages")
            for text in part.beyond_margin:
                print(f"      WARNING: {text!r} runs past the right margin")
        if not _distribute(a, f, outputs_of_parts(res)):
            failed += 1
    return 1 if failed else 0


def _cmd_audio(a: argparse.Namespace) -> int:
    error = _distribution_error(a)
    if error:
        print(f"ERROR: {error}")
        return 2
    with _out_dir(a) as out:
        return _audio_files(a, out)


def _audio_files(a: argparse.Namespace, out: Path | None) -> int:
    from xsatz.audio import render_audio
    from xsatz.distribute import outputs_of_audio

    print("MuseScore:", musescore.version())
    failed = 0
    for f in a.files:
        if not _precheck(a, f):
            failed += 1
            continue
        try:
            res = render_audio(f, out, a.settings.audio, midi=_midi(a), groups=a.settings.groups)
        except ValueError as exc:
            print(f"ERROR: {exc}")
            return 2
        if not res.ok:
            failed += 1
            print(f"FAIL  {res.source.name}\n{res.log}")
            continue
        print(f"OK    {res.source.name} -> {res.full}")
        if res.sounds:
            p = res.sounds
            print(
                f"      {len(p.transposed)} parts transposed, {p.drum_keys} drum keys, "
                f"{p.open_hi_hats} open hi-hats, count-in of {p.count_in_bars} bars "
                f"with {p.count_in_clicks} clicks, {p.unisons} unisons played once"
            )
            for name in p.unmapped:
                print(f"      WARNING: no General MIDI drum key for {name!r}")
        for shaped in res.shaped:
            print(f"      plays the shaped SoundFont {shaped}")
        if res.timing:
            timed = f"{len(res.timing.bars)} bars and {len(res.timing.tempi)} tempo marks timed"
            print(f"      {timed}")
            for chapter in res.timing.chapters:
                print(f"      chapter at {chapter.start_ms / 1000:7.1f} s: {chapter.title}")
        elif res.untimed:
            print(f"      no times of bars: {res.untimed}")
        if res.full_midi:
            print(f"      {res.full_midi}")
        mixes = res.practice + res.groups
        for practice in mixes:
            files = [f for f in (practice.mp3, practice.midi) if f is not None]
            print(f"      {', '.join(str(f) for f in files)}")
        missing = [p.name for p in mixes if p.mp3 is None or (_midi(a) and p.midi is None)]
        if missing or not res.practice:
            print(f"      WARNING: practice files missing for {', '.join(missing) or 'all parts'}")
            print(res.log)
        if not _distribute(a, f, outputs_of_audio(res)):
            failed += 1
    return 1 if failed else 0


def _cmd_distribute(a: argparse.Namespace) -> int:
    from xsatz.distribute import collect_on_disk, plan_on_disk

    settings = a.settings.distribute
    if not settings.sections:
        print("ERROR: distribute needs sections in [distribute] of x-satz.conf")
        return 2
    collected = collect_on_disk(a.paths, settings, a.piece)
    for path in collected.ignored:
        print(f"      ignored: {path}")
    problems = list(collected.problems)
    checked = None
    if collected.piece:
        checked = plan_on_disk(
            collected.piece,
            collected.outputs,
            collected.parts,
            settings,
            musicxml=collected.musicxml,
        )
        problems += checked.problems
    if problems or checked is None:
        _report_problems(collected.piece, problems, checked.notes if checked else None)
        return 1
    return 0 if _carry_out(checked, a.dry_run) else 1


def _cmd_check(a: argparse.Namespace) -> int:
    from xsatz.distribute import check_on_disk

    settings = a.settings.distribute
    if not settings.sections:
        print("ERROR: check needs sections in [distribute] of x-satz.conf")
        return 2
    if not a.folder.is_dir():
        print(f"ERROR: {a.folder} is no folder")
        return 2
    result = check_on_disk(a.folder, settings)
    for piece in result.pieces:
        name = repr(piece.piece) if piece.piece else piece.folder.name
        if not piece.problems:
            print(f"OK    {name}")
        else:
            print(f"FAIL  {name}: {len(piece.problems)} problems")
        for note in piece.notes:
            print(f"      = {note}")
        for problem in piece.problems:
            print(f"      - {problem}")
    groups: dict[tuple[str, str], list] = {}
    for leftover in result.leftovers:
        groups.setdefault((leftover.name, leftover.alike), []).append(leftover)
    if groups:
        print(f"Files in the sections of no piece in {a.folder}:")
    for (name, alike), leftovers in sorted(groups.items(), key=lambda item: item[0][0].casefold()):
        hint = f", written like {alike!r}" if alike else ""
        print(f"      {name!r}: {len(leftovers)} files{hint}")
        for leftover in leftovers:
            print(f"        {leftover.section}: {leftover.path}")
    failed = sum(1 for piece in result.pieces if piece.problems)
    print(
        f"{'OK' if result.ok else 'FAIL':<5} {len(result.pieces) - failed} pieces in order, "
        f"{failed} with problems, {len(result.leftovers)} files of no piece"
    )
    return 0 if result.ok else 1


def _cmd_archive(a: argparse.Namespace) -> int:
    from xsatz.archive import DELETE, MOVE, REMOVE, execute, plan, survey_on_disk

    settings = a.settings.distribute
    if not settings.sections:
        print("ERROR: archive needs sections in [distribute] of x-satz.conf")
        return 2
    if not a.folder.is_dir():
        print(f"ERROR: {a.folder} is no folder")
        return 2
    checked = plan(survey_on_disk(a.folder, a.archive, settings))
    if not checked.ok:
        print(
            f"FAIL  archive of {checked.piece!r}: nothing changed, {len(checked.problems)} problems"
        )
        for note in checked.notes:
            print(f"      = {note}")
        for problem in checked.problems:
            print(f"      - {problem}")
        return 1
    if not a.dry_run:
        try:
            execute(checked)
        except OSError as exc:
            print(f"FAIL  archive of {checked.piece!r} stopped, run it again when fixed: {exc}")
            return 1
    for operation in checked.operations:
        if operation.action == MOVE:
            print(f"      {MOVE:<9} {operation.source} -> {operation.target}")
        else:
            print(f"      {operation.action:<9} {operation.section}: {operation.target}")
    counts = Counter(operation.action for operation in checked.operations)
    done = "would be archived" if a.dry_run else "archived"
    print(
        f"OK    {checked.piece!r} {done} in {a.archive}: {counts[DELETE]} copies deleted, "
        f"{counts[REMOVE]} folders removed"
    )
    return 0


def _cmd_doctor(_: argparse.Namespace) -> int:
    print(f"xsatz {__version__}, Python {sys.version.split()[0]}")
    try:
        exe = musescore.executable()
        ver = musescore.version()
        print(f"MuseScore: {ver}  ({exe})")
        if "4." not in ver:
            print("WARNING: MuseScore 4 is required.")
            return 1
    except musescore.MuseScoreNotFound as e:
        print(e)
        return 1
    return 0


def _distribution_options(s: argparse.ArgumentParser) -> None:
    s.add_argument(
        "--distribute",
        action="store_true",
        help="copy the results into the sections of [distribute] in x-satz.conf "
        "(without --out they are built in a temporary folder)",
    )
    s.add_argument("--piece", help="name of the piece in the sections (default: the file name)")
    s.add_argument(
        "--dry-run", action="store_true", help="check and show the distribution, copy nothing"
    )


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="xsatz", description="Dorico MusicXML -> scores and sound")
    p.add_argument("--version", action="version", version=f"xsatz {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("doctor", help="check the setup (MuseScore version etc.)")
    s.set_defaults(func=_cmd_doctor)

    s = sub.add_parser("info", help="analyse MusicXML files")
    s.add_argument("files", nargs="+", type=Path)
    s.set_defaults(func=_cmd_info)

    s = sub.add_parser("render", help="render MusicXML files with MuseScore")
    s.add_argument("files", nargs="+", type=Path)
    s.add_argument(
        "--style", type=Path, help="MuseScore style file (.mss), default: the X-Satz score style"
    )
    s.add_argument(
        "--raw",
        action="store_true",
        help="render the original as MuseScore imports it, without preparing and without style",
    )
    s.add_argument(
        "--logo",
        type=Path,
        help="logo for title block and header (default: [theme] logo_path of x-satz.conf)",
    )
    s.add_argument(
        "--color",
        type=parse_color,
        help="accent colour of the rules that --rules draws, as #RRGGBB "
        "(default: [theme] color of x-satz.conf, else taken from the logo)",
    )
    s.add_argument(
        "--rules",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="draw rules under title block and header, needs a logo (default: [theme] rules)",
    )
    s.add_argument("--out", type=Path, help="output directory (default: next to each input)")
    s.add_argument("--fmt", default="pdf", help="pdf, png, mscz, mid, musicxml ...")
    s.add_argument(
        "--mscz",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="also write MuseScore's file each PDF comes from (default: [output] mscz)",
    )
    _distribution_options(s)
    s.set_defaults(func=_cmd_render)

    s = sub.add_parser("parts", help="render one PDF per part of MusicXML files")
    s.add_argument("files", nargs="+", type=Path)
    s.add_argument(
        "--logo",
        type=Path,
        help="logo for title block and header (default: [theme] logo_path of x-satz.conf)",
    )
    s.add_argument(
        "--color",
        type=parse_color,
        help="accent colour of the rules that --rules draws, as #RRGGBB "
        "(default: [theme] color of x-satz.conf, else taken from the logo)",
    )
    s.add_argument(
        "--rules",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="draw rules under title block and header, needs a logo (default: [theme] rules)",
    )
    s.add_argument("--out", type=Path, help="output directory (default: next to each input)")
    s.add_argument(
        "--mscz",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="also write MuseScore's file each PDF comes from (default: [output] mscz)",
    )
    _distribution_options(s)
    s.set_defaults(func=_cmd_parts)

    s = sub.add_parser(
        "audio", help="write an MP3 of the band and a practice MP3 per part of MusicXML files"
    )
    s.add_argument("files", nargs="+", type=Path)
    s.add_argument(
        "--midi",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="write every file as MIDI as well (default: [output] midi of x-satz.conf)",
    )
    s.add_argument("--out", type=Path, help="output directory (default: next to each input)")
    _distribution_options(s)
    s.set_defaults(func=_cmd_audio)

    s = sub.add_parser(
        "distribute",
        help="copy existing files of a piece into the sections of [distribute] in x-satz.conf",
    )
    s.add_argument(
        "paths",
        nargs="+",
        type=Path,
        help="files, or folders whose files count, also those in their folders for PDFs, "
        "audio and videos",
    )
    s.add_argument("--piece", help="name of the piece (default: what all file names start with)")
    s.add_argument(
        "--dry-run", action="store_true", help="check and show the distribution, copy nothing"
    )
    s.set_defaults(func=_cmd_distribute)

    s = sub.add_parser(
        "check",
        help="check every piece in a folder against the sections and list the files there "
        "of no such piece, copy nothing",
    )
    s.add_argument("folder", type=Path, help="folder that holds one folder per piece")
    s.set_defaults(func=_cmd_check)

    s = sub.add_parser(
        "archive",
        help="move the folder of a piece into the archive and delete its copies in the "
        "sections of [distribute] in x-satz.conf",
    )
    s.add_argument("folder", type=Path, help="folder of the piece among the current pieces")
    s.add_argument("archive", type=Path, help="folder of the archive")
    s.add_argument(
        "--dry-run", action="store_true", help="check and show the archive, change nothing"
    )
    s.set_defaults(func=_cmd_archive)
    return p


def main(argv: list[str] | None = None, settings_file: Path | None = Path(SETTINGS_FILE)) -> int:
    """Run the command line with the settings in ``settings_file``, if there are any.

    Command line options win over the settings.
    """
    args = build_parser().parse_args(argv)
    try:
        args.settings = read_settings(settings_file) if settings_file else Settings()
    except ValueError as exc:
        print(f"ERROR: {exc}")
        return 2
    return args.func(args)
