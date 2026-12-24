# 0008. Distribute the files of a piece to the sections, and archive it

Date: 2026-12-24

## Status

Accepted

## Context

X-Satz writes full scores, parts, group scores and practice files. The players do not read
them where they are written. The band of the maintainer shares its pieces in a folder that a
cloud client keeps in sync. A working copy of it, looked at in November 2026, showed:

- Every section of the band has a folder of its own that only its players can read, and the
  conductor one with the full scores. The current pieces and the archive are read only by the
  musical director and the librarian.
- The folder of a piece holds what the arranger delivered, the Dorico projects and the
  finished files, named after the piece and the part. Old versions go into a subfolder.
- The sections were filled by hand. In one section 10 of 36 files had no copy, every section
  still held a file of a piece that had been replaced, and the files had been renamed on the
  way, with the part left out and the separators differing.
- Sections and parts do not match one to one: one part goes to a folder named after another
  instrument, several percussion parts share a folder, and a piece may have fewer parts than
  the band has sections.
- Some sections hold files of their own, such as a warm-up. Some pieces have group files or
  videos, and some recordings exist only as phones record them.
- About half of the MP3s carry tags written by hand, the other half none. MuseScore writes no
  tags into its MP3s.

The word "register" that the band uses for a section means a pitch range in English, so the
repository says "section": a folder that gets files. A "group" is a set of parts that is set
and played together.

Options that were weighed: a subfolder per piece in every section groups the files, but a
flat folder gives a player all parts in one list for printing and all MP3s in one playlist,
while a section that gets ten or more files per piece is clearer with a folder per piece.
Overwriting only older files fails on synced folders, which change the times of files. A list
of the current pieces in the settings would be a second record beside the folders. Deleting
old files during a distribution would also delete files made by hand under names X-Satz does
not know. Archiving the copies of the sections would put the same file into the archive
several times, and deleting every file of a piece in the sections would delete a file that
exists only there, such as a part marked by hand.

The maintainer decided that the sections are filled by X-Satz only, from the files it builds
or from files that exist already, that every section gets the same layout with the part kept
in the name, that a distribution stops completely when one name does not fit, and that a
piece leaves the sections by archiving its folder and deleting its copies.

## Decision

We will distribute the files of a piece to the sections named in the settings of the band,
right after building them or from a folder that holds them already. Each section names its
parts as patterns, the kinds of files it gets and whether it has a folder per piece instead
of being flat, which is the default. A section with parts gets the full score and the band
only for pieces in which it reads a part. A missing part is read by the sections the settings
name for it, and the files keep the name of the part they are.

Every file in a section is named after the piece and its part, group, full score or band, and
a second file of the same kind carries a label in brackets. Existing files are recognised by
the same names, so X-Satz needs no record of what it distributed.

We will check everything before the first copy: every part has a section, every file has a
recognised name, every kind of file exists for every part, except videos, variants and group
files, which only some parts or pieces have, and every file of the piece that is already in a
section is one X-Satz writes there or a variant of one. One problem stops the whole
distribution, and all problems are listed. A dry run lists the checks and the copies without
copying. When the files are distributed right after building them, the names in the sections
are checked before MuseScore runs, and without an output folder the files are built in a
temporary one, so that they exist only in the sections. This narrows for distributions the
default of [0004](0004-standalone-and-library-independent-of-locations.md) that results go
next to the input.

A distribution copies and never moves or deletes. A target with the same content stays
untouched, any other is replaced under its name through a temporary file, and files that do
not belong to the piece stay as they are. MP3s get standard tags from the settings and the
MusicXML on the way, with one album per part so that every player lists the practice files of
a part together. Recordings of other formats are copied as they are. Group files made by hand
are distributed as well, and one that X-Satz builds replaces one of the same name. A check of
all current pieces copies nothing and lists the files in the sections that belong to none of
them, for a person to put right.

We will archive a piece by moving its folder among the current pieces into the archive and
deleting its copies in the sections. A copy is deleted only when a distribution of the piece
would leave it untouched. Any other file of the piece in a section, a problem a distribution
would report or a folder of the same name in the archive stops the whole archive. The copies
are deleted first and the folder is moved last, so that a run that stops halfway can be
repeated. Bringing a piece back is a distribution of its folder.

## Consequences

Updating a piece in the sections is one command, the sections cannot drift apart from what
was built, and a synced folder keeps the older versions of a replaced file. A downloaded or
printed file still says which part it is. Archiving deletes nothing that is not a copy of a
file the archive keeps.

The first distribution of a piece whose files were copied by hand stops until the old names
are corrected or removed, and so does one after a part was removed from a piece. A file whose
name does not follow the rule is not seen as one of the piece and stays. A distribution that
fails while copying leaves the files copied so far. The settings are checked against the
folders only when a piece is distributed, and a pattern that matches nothing is not reported.

A piece whose files in a section were changed by hand cannot be archived until a person has
decided about them, and a change of the tags makes every MP3 differ until the piece is
distributed again. Writing the tags needs a library of its own, Mutagen, which is free
software under a licence the GPL of X-Satz takes in.
