# X-Satz

[![CI](https://github.com/adminde/X-Satz/actions/workflows/ci.yml/badge.svg)](https://github.com/adminde/X-Satz/actions/workflows/ci.yml)
[![Licence: GPL-3.0-or-later](https://img.shields.io/badge/licence-GPL--3.0--or--later-blue.svg)](LICENSE)
![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)

**From a Dorico MusicXML export to a print-ready full score, automatically.**

X-Satz was born in the Guggenmusik X-Treme, a carnival brass band. Our
musical director writes the arrangements in Dorico. Everything after that, the full score for
the conductor, the parts for the players, practice MIDIs and the numbers that tell brass
players which valves or slide positions to use, used to be manual work. X-Satz takes the
MusicXML export and produces these files on its own, with free software only.

## What it does today

- **Engraves a full score** from MusicXML with [MuseScore 4](https://musescore.org) on the
  command line, in a score style that follows the Dorico original: page format, system and
  page breaks, sizes, brackets, rehearsal marks and tempi. All text is set in EB Garamond.
- **Engraves the parts:** one PDF per instrument, every part at the same readable staff
  size and the same distance between the systems. Only when a third page would hold just one
  or two systems does X-Satz move the systems a little closer, and it never shrinks the notes.
- **Engraves group scores:** the parts of a group, the brass or the rhythm for example, set
  together on the landscape page of the full score at the staff size of the parts.
- **Keeps the playing aids:** valve combinations, slide positions and timpani sticking that
  Dorico writes as lyrics under the notes, with their extender lines.
- **Handles percussion kits** with several instruments, voices and noteheads per staff.
- **Writes practice files:** an MP3 of the whole band and one practice MP3 per part in which
  the other parts play softer, one mix per group in which the parts outside the group play
  softer, on request also as MIDI, with General MIDI drum sounds.
  Transpositions, a count-in and the sounds of the MP3s are settings, for a band whose
  brass read in C and play in B flat, for example.
- **Distributes the files to the sections of the band:** every section's folder gets its
  parts, practice files, group files, videos and the band, checked for complete and consistent names
  first, the MP3s with the tags of the band. `xsatz check` lists what does not fit yet,
  `xsatz archive` takes a piece out of the sections and into the archive.
- **Designs the title block and running header** with your band's logo and, on request, rules
  in your accent colour, passed in as configuration, never stored in the repository.
- **Keeps the page printable:** nothing sits closer than 5 mm to the edge of the paper.
- **Inspects:** `xsatz info` shows what a MusicXML file carries.

The original MusicXML file is never changed.

## How it works

MuseScore does the engraving. X-Satz works in stages around it, because some things cannot be
expressed in a style alone:

```
MusicXML ──▶ prepare ──▶ MuseScore import ──▶ edit ──▶ MuseScore export ──▶ finish ──▶ PDF
            (copy of the       (.mscz with       (frames       (PDF, PNG,        (logo,
             MusicXML)         score style)      MuseScore     MIDI, ...)        rules)
                                                 needs)
```

A problem is solved in the earliest stage that can solve it: the style first, then the
MusicXML, then MuseScore's own file, then the PDF. The reasons and findings behind every
stage are recorded in [ADR 0005](docs/adr/0005-musescore-4-engraves-in-stages.md).

## Requirements

- **Python 3.11** or newer
- **[MuseScore Studio 4](https://musescore.org/download)**. X-Satz finds it in the usual install
  locations. Otherwise set the environment variable `MSCORE` to the MuseScore executable.
- **The fonts in [`libs/font/`](libs/README.md)** installed on the system. X-Satz sets every text
  in EB Garamond, MuseScore brings the music font Bravura itself.

X-Satz is developed on Windows, and its CI runs on Linux and Windows.

## Installation

```
git clone https://github.com/adminde/X-Satz.git
cd X-Satz
python -m venv .venv
.venv\Scripts\activate                # Linux/macOS: source .venv/bin/activate
python -m pip install -e .
xsatz doctor                          # checks Python and MuseScore
```

## Quick start

```
xsatz render march.musicxml --logo band-logo.png
```

This writes `march.pdf` next to `march.musicxml`. Use `--out DIR` to write somewhere else.

```
xsatz parts march.musicxml --logo band-logo.png
```

This writes one PDF per instrument, such as `march - Trumpet 1.pdf`, next to `march.musicxml`.

## Usage

| Command | What it does |
|---|---|
| `xsatz doctor` | Checks the setup and the MuseScore version |
| `xsatz info SCORE.musicxml` | Shows page layout, fonts, credits, parts, breaks and playing aids of a MusicXML file |
| `xsatz render SCORE.musicxml` | Renders the full score as PDF, which also holds where every bar stands, for players that show the sheets |
| `xsatz parts SCORE.musicxml` | Renders one PDF per part, `SCORE - PART.pdf`, and one per group, `SCORE - GROUP.pdf`, with the places of the bars as well |
| `xsatz audio SCORE.musicxml` | Writes an MP3 of the band, `SCORE.mp3`, one practice MP3 per part, `SCORE - PART.mp3`, and one mix per group, `SCORE - GROUP.mp3`, each with the times of its bars and tempo marks and a chapter at every rehearsal mark, unless the music repeats; with `--midi` the same as MIDI |
| `xsatz distribute FOLDER` | Copies the files of a piece that exist already into the folders of the sections of the band |
| `xsatz check FOLDER` | Checks every piece in a folder of pieces against the sections and lists the files there of no such piece, copies nothing |
| `xsatz archive FOLDER ARCHIVE` | Moves the folder of a piece into the archive and deletes its copies in the sections |

Options of `render`:

| Option | Meaning |
|---|---|
| `--out DIR` | Output directory, default: next to the input |
| `--fmt FORMAT` | `pdf` (default), `png`, `mscz`, `mid`, `musicxml` and other formats MuseScore writes |
| `--logo FILE` | Logo for title block and running header, PNG or SVG |
| `--rules` | Draws a rule under title block and running header, needs a logo. `--no-rules` turns it off when `x-satz.conf` turns it on. |
| `--color #RRGGBB` | Accent colour of these rules |
| `--style FILE.mss` | Another MuseScore style instead of the X-Satz score style |
| `--raw` | Renders the original exactly as MuseScore imports it, without stages and style, to see what X-Satz changes |
| `--mscz` | Also writes MuseScore's file the PDF is exported from, `SCORE.mscz`, to open and check it in MuseScore. Logo and rules are only in the PDF. `--no-mscz` turns it off when `x-satz.conf` turns it on. |

`parts` takes `--out`, `--logo`, `--rules`, `--color` and `--mscz` as well, the last writes
`SCORE - PART.mscz` next to every part, in the state its PDF was exported from. Every part is set on A4 portrait with
a staff space of 1.75 mm and 12 staff spaces between its systems. When a third page would
hold only one or two systems, X-Satz tries 10 and then 8 staff spaces. A part that still needs more
than two pages is kept, and X-Satz prints a warning. The reasons are recorded in
[ADR 0006](docs/adr/0006-one-design-for-full-score-parts-and-group-scores.md).

### Groups

A group is a set of parts that is set and played together, configured in `[groups."NAME"]`
of `x-satz.conf` (see [Configuration](#configuration)). `parts` writes the score of every
group, `SCORE - GROUP.pdf`, and `audio` its mix, `SCORE - GROUP.mp3`, with `--midi` also
`SCORE - GROUP.mid`. A group gets files in a piece only when it holds at least two of its
parts and not all of them, because the files of a single part are its part and practice
file, and those of all parts the full score and the band.

A group score is the full score with the other parts hidden, on A4 landscape like the full
score, at the staff size of the parts, 1.75 mm, with its systems laid out anew and as many
pages as it needs. Rehearsal marks, tempi and section titles stand above its top staff even
when the top part of the full score is not in the group. In a group mix the parts outside the
group play as much softer as in a practice MP3, and the count-in plays as loud as the music.
The reasons are recorded in [ADR 0006](docs/adr/0006-one-design-for-full-score-parts-and-group-scores.md)
and [ADR 0007](docs/adr/0007-practice-files-play-the-score-as-written.md).

## Distributing to the sections

A band shares its pieces in folders, one per section of the band: the first trumpets, the
percussion, the conductor. X-Satz copies the files of a piece into these folders, so that
nobody has to copy and rename them by hand. Which section gets which parts and files is set
in `[distribute]` of `x-satz.conf` (see [Configuration](#configuration)).

```
xsatz parts march.musicxml --distribute            # build and distribute in one go
xsatz audio march.musicxml --distribute --dry-run  # build, check and show, copy nothing
xsatz distribute current/march                      # distribute files that exist already
xsatz check current                                 # check every piece in current/
xsatz archive current/march archive --dry-run       # check and show the archive
```

`render`, `parts` and `audio` take `--distribute`. Without `--out` they build in a temporary
folder, so the files then exist in the sections only. `xsatz distribute` takes files or
folders. A folder counts with its folders for PDFs, audio and videos, so the folder of a
piece with `Sheets/`, `Audio/` and `Video/` inside can be given as it is. Other subfolders
are not read. The files are recognised by their names: `march.pdf` is the full score,
`march.mp3` and `march.mid` the band, `march - Trumpet 1.pdf` the part "Trumpet 1",
`march - Trumpet 1.mp4` its video, and with a group name such as `march - Brass.mp3` a file
of that group. The piece is the name that most file names start with, in a tie the name of
the folder, and `--piece` names it when that is not clear. Files that are no PDF, MP3, M4A,
MIDI, MP4 or MOV are ignored. An M4A, as phones record it, is distributed as it is, without
tags. Group scores and group mixes that `parts` and `audio` build are distributed like the
other files, and those made by hand are distributed as well.

A second file of the same part, group or band is a variant: the same name with a label in
brackets before the suffix, such as `march - Trombone 1 (Bass).pdf` or
`march - Snare (2).mp4`. A variant goes wherever its file goes. A part may have nothing but
a video, the percussion may learn from videos alone.

A section with parts of its own gets the full score and the band of a piece only when it
reads one of its parts. A piece for the percussion alone reaches the percussion and the
sections without parts, such as one for the conductor, but not the brass.

A piece may have fewer parts than the band has sections, such as two trumpet parts for
three trumpet sections. `[distribute.missing."PART"]` says which part a section reads when
a piece lacks `PART`:

```toml
# A piece without "Trumpet 3": the section Trumpet 2 reads Trumpet 1, Trumpet 3 reads Trumpet 2.
[distribute.missing."Trumpet 3"]
"Trumpet 2" = "Trumpet 1"
"Trumpet 3" = "Trumpet 2"
```

The files keep the name of the part they are, so the section Trumpet 2 gets
`march - Trumpet 1.pdf`. `xsatz distribute` and `xsatz check` say which section reads
another part. When several tables name a section, the first one whose part the piece lacks
and whose stand-in it has counts.

Every section gets the same layout, one folder each for the PDFs, the MP3s and MIDIs and the
videos:

```
Trumpet 1/Sheets/march - Trumpet 1.pdf
Trumpet 1/Audio/march - Trumpet 1.mp3
Trumpet 1/Audio/march - Full band.mp3
Trumpet 1/Video/march - Trumpet 1.mp4
```

Before the first file is copied, X-Satz checks everything, and a single problem stops the
whole distribution with a list of all problems:

- every part belongs to a section,
- every file has a name X-Satz recognises,
- a kind of file that one part has, every part has. Videos, variants, group scores and
  group mixes are extras that a single part or group may have alone,
- every file of the piece that is already in a section, also in a folder below it, is named
  as X-Satz would name it there. A file counts as one of the piece when its name, or the
  name of a folder between the section and it, starts with the name of the piece followed
  by a dot, a space, `-`, `_`, `(` or `+`. Files written by hand before, such as `march.pdf`,
  `march-Toms.pdf` or `march/Video/clip.mp4`, or a part the piece no longer has, have to be
  renamed or removed once by hand. A variant made by hand may stay.

A distribution copies and never moves or deletes. A file with the same content stays
untouched, a changed one is replaced under the same name, so a synced folder keeps its older
versions. Every file is written under a temporary name and renamed in one step. Other files
in the sections, variants made by hand, files of other pieces or of no piece at all, stay as
they are.

With `[audio.tags]` in `x-satz.conf` every MP3 gets the tags of the band on its way into a
section, whether X-Satz made it or a person:

| Tag | Band MP3 | Practice MP3 or group mix |
|---|---|---|
| Title | the piece, `march`, with the label of a variant, `march (slow)` | the same |
| Album | `album` | `album – part`, such as `Marches – Trumpet 1` |
| Subtitle and grouping | – | the part, with the label of a variant |
| Artist, album artist, genre | `artist`, `album_artist`, `genre` | the same |
| Composer, copyright | arranger lines and rights of the MusicXML of the piece | the same |
| Cover | `cover_path`, else the logo of `[theme]` | the same |

One album per part gives a player all practice files of a part in one list, on a phone or
in a car as well. The composer and copyright come from the MusicXML that `--distribute`
builds from, or for `xsatz distribute` from a MusicXML named after the piece in the folder
of the piece or in a folder inside it. All earlier tags of the copy go, the ID3v1 tag as
well, the source keeps its own. An SVG cover is drawn as a square PNG.

Every tagged MP3 also carries a fingerprint in a user text frame named `X-Satz`: a version
followed by a SHA-256 of the content of the source, the tags and the cover. A copy with the
fingerprint its source would get now stays untouched; a copy with another fingerprint or
without one is replaced. Only the tag at the start of a copy is read for that, and the
first 10 bytes of an MP3 give the size of its tag, so an application that keeps the files
elsewhere can compare a copy without fetching all of it.

`xsatz check` takes a folder that holds one folder per piece, the current pieces of the band,
for example. A folder inside it without files of a piece of its own but with folders holds
pieces as well, such as the pieces of the percussion alone gathered in one folder. It checks every piece as a distribution would and copies nothing. Then it lists
the PDFs, MP3s, MIDIs and videos in the sections that belong to none of these pieces, grouped
by the piece their name or folder gives, with a checked piece written alike, which is most
likely the same piece misspelt. These are left over from pieces that are no longer played,
written in another way or extra material. They are only listed, putting them right is a
matter for a person.

`xsatz archive` is the counterpart of `xsatz distribute`. It takes the folder of a piece
among the current pieces and the folder of the archive. The folder of the piece holds
everything of the piece, so it alone goes into the archive, under its own name. The copies
of the piece in the sections are deleted, so that the archive holds every file once:

```
xsatz archive current/march archive --dry-run  # check and show what would happen
xsatz archive current/march archive            # delete the copies, move current/march
```

A copy is deleted only when a distribution of the piece would leave it untouched, an MP3
with the tags of the band compared as it would be written. Before anything changes, X-Satz
checks everything, and a single problem stops the whole archive:

- the piece has no problems that `xsatz check` would show,
- every file of the piece in a section is such a current copy. A copy that differs, a
  variant made by hand, a file of the piece that has no source in the folder of the piece,
  or any other file in the folder of the piece in a section with `flat = false` has to be
  put right by hand first, by distributing the piece again, moving the file into the folder
  of the piece or removing it,
- the archive exists and has no folder of that name yet.

First the copies are deleted, then the folders of the piece in the sections with
`flat = false`, which are empty by then, and last the folder of the piece is moved. A run
that stops halfway, because a file is locked, for example, can simply be repeated. The
reasons are recorded in [ADR 0008](docs/adr/0008-distribute-to-the-sections-and-archive.md).

## Configuration

Values that belong to a band or a person are never part of X-Satz. Put them into
`x-satz.conf`, a TOML file in the folder you run `xsatz` from (start from
[`x-satz.example.conf`](x-satz.example.conf)), or pass them on the command line. Command line
options win over the file.

```toml
[theme]
logo_path = "brand/logo.svg"   # relative to the folder of x-satz.conf
color = "#D6001C"
rules = true
```

| `x-satz.conf` | Option | Meaning |
|---|---|---|
| `[theme] logo_path` | `--logo` | Logo stamped into title block and running header, PNG or SVG. In an SVG, convert text to paths. Without a logo the PDF has none. |
| `[theme] color` | `--color` | Accent colour of the rules as `#RRGGBB`. Without it X-Satz takes the accent colour of the logo. |
| `[theme] rules` | `--rules`, `--no-rules` | `true` draws a rule under title block and running header, which needs a logo. Without it the PDFs have none. |
| `[output] mscz` | `--mscz`, `--no-mscz` | `true` writes MuseScore's file next to every PDF of `render` and `parts`. |
| `[output] midi` | `--midi`, `--no-midi` | `true` makes `audio` write every file as MIDI as well. |
| `[distribute] root_path` | | Folder that holds the folders of the sections, relative to the folder of `x-satz.conf` |
| `[distribute] pdf_path`, `audio_path`, `video_path` | | Folders inside every section, and inside the folder of a piece, for the PDFs, the MP3s and MIDIs and the videos. Without them the files go into the folder of the section. |
| `[distribute] score_name`, `band_name` | | Words after the piece in the names of the full score and the band, such as `march - Score.pdf`. Without them the files are called `march.pdf` and `march.mp3`. |
| `[distribute.sections."NAME"]` | | A section: `path` below the root (default: its name), `parts` as patterns on the part names, `files` from `part`, `practice`, `band`, `score`, `group-score`, `group-audio` and `video` (default: all but the scores), `groups` as patterns on the group names (default: the groups that hold one of its parts), `flat = false` for a folder per piece inside the section, `<section>/<piece>/<pdf_path>/…` (default: `true`, no such folder) |
| `[distribute.missing."PART"]` | | When a piece lacks `PART`: section name = the part, as a pattern, that the section reads instead |
| `[groups."NAME"]` | | Parts that belong together, `parts` as patterns on the part names. `parts` and `audio` build their group score and group mix, `PIECE - NAME.pdf` and `.mp3`, in every piece in which the group holds at least two parts and not all of them, and the distribution gives them to the sections. |
| `[audio.tags] album`, `artist`, `album_artist`, `genre` | | Tags of every MP3 that is distributed. Without `[audio.tags]` the MP3s keep the tags they have. |
| `[audio.tags] cover_path` | | Cover of the MP3s, PNG, JPEG or SVG, relative to the folder of `x-satz.conf`. Without it the logo of `[theme]` is the cover. |

When MuseScore is not found in its usual install locations, set the environment variable
`MSCORE` to its executable.

Without an `[audio]` section `xsatz audio` plays the score as written, with MuseScore's own
SoundFont MS Basic and without a count-in. The section changes that:

```toml
[audio.transpose.brass]
trumpet = -2              # every sound that starts with brass.trumpet, a whole tone lower

[audio.sounds.brass]
soundfont = "Sonatina_Symphonic_Orchestra"   # for every instrument of the family below
trumpet.program = 27
```

| `x-satz.conf` | Meaning |
|---|---|
| `[audio] softer` | Decibels the other parts play softer in a practice file, 15 by default |
| `[audio] reverb` | Share of every part sent to MuseScore's reverb, 0 to 1. MuseScore's default is 0.3. |
| `[audio.count_in]` | A count-in "1 – 2 – 1 2 3 4" before the first bar, with `key` (General MIDI drum key) and `dynamic` |
| `[audio.transpose.…]` | Semitones added to the sounding pitch, by MusicXML instrument sound. The most specific entry wins. |
| `[audio] soundfont_path` | MuseScore's SoundFont folder, needed for `swell` and `fade_in` |
| `[audio.sounds.…]` | Sounds of the MP3s, by instrument sound: `soundfont` (file name without extension), `bank`, `program`, `swell` (samples start at that share of their level) and `fade_in` (longest fade-in in seconds). A family passes all but `program` on to its instruments. |
| `[audio.sounds.parts."PART"]` | The same keys for one part, by part name |

A SoundFont other than MS Basic has to be installed in MuseScore's SoundFont folder. When
MuseScore does not find it, it plays MS Basic without a warning. For `swell` or `fade_in`
X-Satz writes a shaped copy of the SF2 file into the SoundFont folder and plays the copy. The example file sets
the playback that was worked out for a band with B flat brass, with the brass of the
Sonatina Symphonic Orchestra (Creative Commons Sampling Plus 1.0).

An unknown section or key in `x-satz.conf` stops X-Satz with an error, so a typo does not go
unnoticed.

An application that uses X-Satz as a library and keeps its settings elsewhere passes the same
tables as nested dicts to `xsatz.config.settings_from_dict(data, path)`. It gets the same
checks, and relative paths count from `path`. Without `path` every path stays as written and
`root_path` may be left out, for an application that resolves the paths itself.

Such an application can also plan a distribution or a check of files it keeps elsewhere and
carry out the plan itself. `xsatz.distribute.collect`, `plan` and `check` read nothing: they
take an `xsatz.files.Listing` of the files and folders, with the SHA-256 of a file as its
key and the fingerprint in the tag of an MP3, and return the copies with their status as
`xsatz.files.Operation`s. All paths are in one space, absolute or relative to a root the
application chooses. A plan goes to JSON with `to_dict()` and back with
`Plan.from_dict(data, cover)`. The command line lists the local disk for these functions
with `collect_on_disk`, `plan_on_disk` and `check_on_disk` and carries out a plan with
`execute`; an MP3 is tagged on its own with `xsatz.tags.tagged(data, track, tags, cover)`.
An archive works the same way: `xsatz.archive.survey` gathers what it needs from a listing
that also holds the archive folder, `plan` turns that into deletions, removals of empty
folders and the move of the folder of the piece, and `ArchivePlan` goes to JSON and back.
`survey_on_disk` lists the local disk for the command line.

Titles and credits come from the MusicXML of the piece itself.

## Contributing

Contributions are welcome. Please read [AGENTS.md](AGENTS.md) first: it holds the rules for
everyone working on X-Satz, people and coding agents alike. The most important ones:

- **Never commit copyrighted scores** or anything made from them. Tests use public domain or
  self-made files only, and a pre-commit hook refuses PDFs and score files.
- **Everything in the repository is English.**
- **Decisions are recorded** as [architecture decision records](docs/adr/README.md).

Set up the development environment and run the gate before every pull request:

```
python -m pip install -e ".[dev]"
pre-commit install                    # checks on every commit and push
python tools/gates/check.py           # pre-commit, tests and a real MuseScore render
```

The CI on GitHub runs the same gate on Linux and Windows, on every push to `main`, on every
pull request and every new push to it, and when started by hand. It has no MuseScore, so it
reports the render stage as "not checked".

## Project layout

```
src/xsatz/       the Python package and its command line
src/xsatz/styles the MuseScore styles of score and parts
docs/adr/        architecture decision records
libs/            third-party fonts with their licences
tests/           tests with public domain and self-made fixtures
tools/gates/     the gate
```

## Licence

X-Satz is free software under the [GNU General Public License v3.0 or later](LICENSE).

The Academico font in [`libs/font/academico/`](libs/font/academico/COPYING) is © Steinberg Media
Technologies GmbH and licensed under the SIL Open Font License 1.1. EB Garamond in
[`libs/font/garamond/`](libs/font/garamond/OFL.txt) is © The EB Garamond Project Authors
and licensed under the same licence. Third-party assets keep their own licences, listed in
[libs/README.md](libs/README.md).

## Acknowledgements

X-Satz stands on the work of [MuseScore](https://musescore.org) for the engraving,
[Bravura](https://github.com/steinbergmedia/bravura) and Academico by Steinberg and
[EB Garamond](https://github.com/octaviopardo/EBGaramond12) for the fonts,
[PyMuPDF](https://pymupdf.readthedocs.io) for reading and finishing PDFs, and
[Mutagen](https://mutagen.readthedocs.io) for the tags of the MP3s.
