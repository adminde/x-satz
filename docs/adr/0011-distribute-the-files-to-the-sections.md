# 0011. Distribute the files of a piece to the sections of the band

Date: 2026-11-29

## Status

Proposed

## Context

X-Satz writes a full score, one part per instrument and practice files per part
([ADR 0009](0009-layout-of-the-full-score-and-the-parts.md),
[ADR 0010](0010-practice-files-play-the-score.md)). The players do not read them where they
are written. The band of the maintainer shares its pieces in a folder that a cloud client
keeps in sync. A working copy of it, looked at in November 2026, showed:

- Every section of the band has a folder of its own that only its players can read: one
  per trumpet, per trombone, one for euphonium and one for sousaphone, one for the
  percussion with hi-hat, toms and timpani, and one with the full scores for the conductor.
  A folder for the current pieces and an archive are read only by the musical director and
  the librarian.
- The folder of a piece holds what the arranger delivered, the Dorico projects and the
  finished PDFs and MP3s, named `<piece> - <part>`. Old versions are moved into a subfolder.
- The folders of the sections are filled by hand. Comparing their files byte by byte with
  the folder of the current pieces, 29 of the 32 files of the first trumpet had a copy there,
  but in another section 10 of 36 files had none, and every section still held the band MP3
  of one piece that had been moved to the old versions. The files were renamed while
  copying, the part name left out, the separators differ between pieces (` - `, `_`, `-`).
- Sections and parts do not match one to one: the euphonium part goes to a folder named
  after another instrument, the sousaphone part is named in two ways, and several percussion
  parts share one folder.
- Some sections hold files of their own that X-Satz does not write, such as a warm-up or a
  legend of the drum notation.
- Some pieces have scores and mixes of a group of parts, the brass or the percussion.
- The percussion learns some pieces from videos, MP4 and MOV, kept in a subfolder of the
  piece and of the percussion section, some of them several per part and some for parts that
  have no PDF at all.
- About half of the MP3s carry ID3 tags written by hand, ID3v2.3 in UTF-16 with the same
  album, artist, genre and cover and the piece as title. The other half carries none.
  MuseScore 4.7.6 writes no tags into the MP3s it exports on the command line, so the MP3s
  of X-Satz carry none either.

The maintainer decided that the folders of the sections are filled by X-Satz only, from
the files it builds or from a set of files that exists already, that every section gets the
same layout with the part name kept in the file name, that a distribution checks all names
first and stops completely when one does not fit, and that the old names are corrected once
by hand. Groups of parts, videos and the tags of the MP3s are part of the distribution from
the start. Before the first distribution the whole folder is to be put in order by hand, so
X-Satz has to list what does not fit, but deletes nothing on its own.

In December 2026 the maintainer decided how a piece that is no longer played leaves the
sections. The folder of the piece among the current pieces holds everything of it, what the
arranger delivered, the Dorico projects, the finished files and their old versions, so it
alone goes into the archive. The copies in the sections are deleted and not archived, because
the archive is to hold every file once.

The word "register" that the band uses for a section means a pitch range in English, so
the repository says "section". A section is a folder that gets files. A "group" is a set of
parts that is set and played together. The sections of the configuration file and the
section titles of a score are something else.

Options that were weighed: a subfolder per piece in every section groups the files of a
piece, but a flat folder gives a player all parts in one list for printing and all MP3s in
one playlist. A section whose players read all parts and listen to all MP3s of a piece,
such as the percussion, gets ten or more files per piece, and there a folder per piece
keeps them apart. Overwriting only older files fails on synced folders, which change the times
of files. Keeping the list of current pieces in the configuration would be a second record
next to the folders, and was rejected, so the folder of the current pieces is passed on the
command line. Deleting the old files of a piece during a distribution would spare the work
by hand, but also delete files made by hand under a name X-Satz does not know. A list of
variants in the configuration would need an entry for every new kind of variant. Archiving
the copies of the sections next to the folder of the piece would keep every file of a
section as the players saw it, but it would put the same file into the archive several
times. Deleting every file of the piece in the sections would spare the checks, but it
would also delete a file that exists only there, such as a part marked by hand. Writing
the ID3 tags by hand would avoid a dependency, Mutagen is the usual free library for it.

## Decision

We will distribute the files of a piece with `xsatz.distribute`, from the command line
either with `--distribute` on `render`, `parts` and `audio` or with `xsatz distribute` for
files that exist already.

- **Settings.** `[distribute]` in `x-satz.conf` names the folder that holds the sections
  (`root_path`), the folders inside every section for PDFs, for MP3s and MIDIs and for videos
  (`pdf_path`, `audio_path`, `video_path`), and the words in the names of the full score and
  the band. Every `[distribute.sections."NAME"]` names its folder (`path`), its parts as
  patterns on the part names, the kinds of files it gets (`part`, `practice`, `band`,
  `score`, `group-score`, `group-audio`, `video`), its groups, by default the groups that
  hold one of its parts, and with `flat = false` a folder per piece between the section
  and `pdf_path`, `audio_path` and `video_path`. Sections are flat by default. Every
  `[groups."NAME"]` names its parts, `[audio.tags]` the tags of the MP3s, which are audio
  whoever made them. All of it is local to the band
  ([ADR 0003](0003-public-repository-without-protected-or-personal-data.md)) and reaches the
  package as `DistributeSettings` ([ADR 0005](0005-package-independent-of-locations.md)).
- **Names.** In a section the files are called `<piece> - <part>`, `<piece> - <group>` and
  `<piece>` or `<piece> - <score name>` and `<piece> - <band name>`. The piece is named after
  its MusicXML file or after `--piece`. Existing files are recognised by the same names, the
  piece by the name most of them start with, a tie by the name of their folder. The folder
  of a piece is read with its folders for PDFs, audio and videos.
- **Videos.** An MP4 or MOV of a part, a group or the band goes to the sections that get
  that part, group or band. A part may have a video and nothing else, it needs a section but
  no PDF or MP3 then.
- **Pieces of some sections.** A section with parts of its own gets the full score and the
  band of a piece only when it reads one of its parts. The band also plays pieces for the
  percussion alone, and the brass would otherwise get their band MP3 without a part to play.
  A section without parts, such as one for the conductor, gets what its files name.
- **Variants.** A second file of the same part, group or band, a part for a bass trombone
  beside the trombone part or a second video, for example, carries the same name with a
  label in brackets before the suffix: `<piece> - <part> (<label>)`. It goes wherever its
  file goes, and a variant made by hand in a section is left alone. The rule needs no
  setting, and the name before the brackets still has to be exact, so old names are found
  all the same.
- **Missing parts.** A piece may have fewer parts than the band has sections, such as two
  trumpet parts for three trumpet sections, and the band then doubles a part: the sections
  Trumpet 1 and 2 read the first part, Trumpet 3 the second. `[distribute.missing."PART"]`
  says which part each section it names reads when a piece lacks `PART`. The setting is a
  condition on a missing part and not a count of parts, because a count cannot say which
  section doubles which part, and the sentence "without Trumpet 3, Trumpet 2 reads
  Trumpet 1" is what the band would say. The files keep the name of the part they are, and
  the distribution and the check say which section reads another part.
- **Checks first.** Before the first file is copied, every part needs a section, every
  existing file a recognised name, every kind of file that one part has must exist for all
  parts, videos, variants, group scores and group mixes left out, because the director
  decides for every piece which groups get a score or a mix, and every file of the piece that is already
  in a section or in a folder below it must have a name X-Satz writes there or be a variant
  of one. A file counts as one of the piece when its name, or the name of a folder between
  the section and it, starts with the name of the piece followed by its end, a dot or a
  separator. One problem stops the whole distribution, and all problems are listed.
  `--dry-run` checks and lists the copies without copying. With `--distribute` the names in
  the sections are checked before MuseScore runs.
- **Tags.** With `[audio.tags]` every MP3 gets its tags on its way into a section, written
  with Mutagen as ID3v2.3, which every player reads. The title is the piece, with the label
  of a variant in brackets, such as "March (slow)", so that two files of one part in one
  album can be told apart. The band MP3 gets the album of the settings, a practice MP3 or group mix
  "<album> – <part>", and the part goes into the subtitle and the grouping as well. The
  album is the one field that every player shows and sorts by, so one album per part gives
  a player all practice files of the part, also on a phone or in a car. Artist, album
  artist, genre and cover come from the settings, without a cover of its own the logo of
  the theme, an SVG drawn as a square PNG. Composer and copyright come from the arranger
  lines and the rights of the MusicXML of the piece, if there is one. No track numbers, no
  year, no ID3v1. The tags of the copy are replaced, the source keeps its own. A copy counts
  as unchanged when the tagged file equals its target.
- **M4A.** Some recordings of the percussion pieces exist only as M4A, as phones record
  them. They are distributed as audio as they are, without tags, because converting them
  would need another program and change the recordings.
- **A check of all pieces.** `xsatz check` takes a folder with one folder per piece, checks
  each of them as a distribution would and copies nothing. A folder in it without files of a
  piece of its own but with folders holds pieces as well, so that the pieces for the
  percussion alone can be gathered in one folder among the current pieces. It lists the PDFs, MP3s, MIDIs and
  videos in the sections that belong to none of these pieces, with the piece their name or
  folder gives and a checked piece written alike, as difflib measures it. Putting them right
  is left to a person.
- **Copies, and an archive as the counterpart.** A distribution and a check copy and never
  move or delete. A target with the same content stays untouched, any other is replaced
  under the same name. Every copy is written under a temporary name beside its target and
  renamed in one step. Files that do not belong to the piece stay as they are. Only
  `xsatz archive` moves and deletes, as described next.
- **Archive.** `xsatz archive` with `xsatz.archive` takes the folder of a piece among the
  current pieces and the folder of the archive, both on the command line, because the
  archive is one folder that does not change from piece to piece and a setting for it would
  spare little. It moves the folder of the piece into the archive under its own name and
  deletes the copies of the piece in the sections. A copy is deleted only when it is a
  current copy, that is when a distribution of the folder of the piece would leave it
  untouched, an MP3 compared with the tags it would get. Everything is checked first, and a
  single problem stops the whole archive: a problem that a distribution of the piece would
  report, a copy that differs, any other file of the piece in a section, any other file in
  the folder of the piece in a section that is not flat, a missing archive and a folder of
  the same name in the archive. The copies are deleted first, then the folders of the piece
  in the sections that are not flat, which are empty by then, and the folder of the piece
  is moved last, so that a run that stops halfway can be repeated. `--dry-run` checks and
  lists the operations without carrying them out. Reading the folders, planning and
  carrying out the plan are separate functions, so that another program can plan an archive
  with X-Satz and carry out its operations elsewhere. Bringing a piece back from the
  archive is not part of it, a distribution of the folder of the piece does that.
- **No second copy.** With `--distribute` and without `--out`, `render`, `parts` and `audio`
  build in a temporary folder, so the files then exist only in the sections. This narrows
  the default of ADR 0005 for distributions only. Without `--distribute` the results still
  go next to the input.

## Consequences

Updating a piece in the sections is one command, the sections cannot drift apart from
what was built, and a synced folder keeps the older versions of a file that is replaced
under its name. A downloaded or printed file still says which part it is.

The first distribution of a piece whose files were copied by hand stops until the old
names in the sections are corrected or removed. Removing a part from a piece leaves its
file in the sections, and the next distribution stops until it is removed by hand. A file
named after the piece with only a space and a word behind it, such as `<piece> 1+.pdf`, is
not seen as one of the piece and stays. A distribution that fails while copying, for example
because a file is locked, leaves the files copied so far.

The settings are not checked against the folders when they are read, only when a piece is
distributed. A part name that matches no pattern stops the distribution, a pattern that
matches nothing is not reported.

X-Satz writes group scores and group mixes since
[ADR 0012](0012-group-scores-and-group-mixes.md), and group files made by hand are distributed
as well. Archiving a piece takes one command, and it deletes nothing that is not a copy
of a file the archive keeps. A piece whose sections were changed by hand, such as a part
marked there, cannot be archived until a person has decided about that file. A change of
the tags in the settings makes every distributed MP3 differ, so a piece is distributed again
before it is archived. Files of pieces that were archived by hand before, or that are no
longer played but were never archived, stay in the sections until a person removes them,
`xsatz check` lists them. A distribution with tags reads every MP3 and its
target in full, and the first one after the tags were set replaces every MP3. Mutagen is a
new dependency, free software under the GPL-2.0-or-later, which the GPL-3.0-or-later of
X-Satz takes in. Tests cover the recognition, the checks, the
copies, the tags and the check of all pieces (`tests/test_distribute.py`), the archive and
its command (`tests/test_archive.py`), the settings
(`tests/test_config.py`) and the command line (`tests/test_cli.py`).
