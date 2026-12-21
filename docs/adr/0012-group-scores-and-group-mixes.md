# 0012. Group scores and group mixes

Date: 2026-12-21

## Status

Proposed

## Context

A group is a set of parts that is set and played together, such as the brass, the rhythm or
the trumpets of the band. [ADR 0011](0011-distribute-the-files-to-the-sections.md) gives the
files of a group to the sections that play one of its parts, but X-Satz did not write them:
the musical director set and exported them in Dorico by hand, for some pieces and not for
others. The maintainer wants X-Satz to build them from the MusicXML of every piece, like the
parts and the practice files.

The group files the director made by hand for four pieces of the band were looked at in
December 2026, without being changed:

- The group scores are Dorico PDFs on A4 landscape with a staff space of 1.75 mm, the size
  of the parts, while the full score of the same piece has 0.94 mm. Their systems are laid
  out freely, about four bars per system for the brass, and they run to 6 to 20 pages.
- The group mixes are MP3s of 256 kbit/s like the other exports. No decoder was at hand, so
  the global gain of the MP3 granules served as a measure of loudness. The mix of the brass
  follows the full mix closely, and where only the rhythm plays it lies about 20 dB below the
  full mix without being silent. The mix of the rhythm follows the practice MP3 of the
  hi-hat. The group mixes are therefore made like practice files: the group loud, the other
  parts softer. Whether they count in could not be told from this measure.

Dorico writes rehearsal marks, tempi and section titles into the top part only. The parts
get them because MuseScore copies system texts into every part it extracts
([ADR 0009](0009-layout-of-the-full-score-and-the-parts.md)). MuseScore 4.7.6 extracts one
part per instrument on the command line and no part of several instruments. A test with the
self-made fixture showed another way: with `<show>0</show>` in a part of the imported score,
MuseScore lays out the score without that part and draws the rehearsal mark, the tempo and
the section title of the hidden top part on the top staff that is shown.

Options that were weighed: a MusicXML per group with the texts of the top part copied into
the first part of the group would need X-Satz to know which directions belong to the whole
system, which MuseScore knows already. The style of the full score has the staff size of the
Dorico original and would set a group score smaller than its parts. The style of the parts,
on portrait pages, would break the systems of a group of up to eight staves after a few bars
and needs more pages than its limit of two. A subcommand of its own would import the piece a
second time and could be forgotten. The maintainer decided on the landscape page of the full
score, and that a group gets no files where they would repeat others.

## Decision

We will configure groups once, in `[groups."NAME"]` of `x-satz.conf` with `parts` as
patterns on the part names, read into `Settings.groups` with or without a distribution
(`xsatz.groups`, `xsatz.config`). The distribution keeps reading the same groups.

A group gets files in a piece when it holds at least two of its parts and not all of them
(`xsatz.groups.members`). A group of one part would repeat the part and its practice file, a
group of all parts the full score and the band. A group with the name of a part of the piece
stops the build before MuseScore runs, because their files would have the same name.

The group scores are built by `xsatz parts` from the same import as the parts:

1. A copy of the imported score hides every part outside the group and loses the system and
   page breaks of the full score (`xsatz.mscz.keep_parts`).
2. It gets the group style (`xsatz.parts.write_group_style`): the part style with the page
   and its margins of the score style, A4 landscape, and the group name in the running
   header. The label of the title block becomes the group name, as in a part
   (`xsatz.mscz.edit_part`).
3. It is exported in the jobs of the parts, arranged at the rehearsal marks and given system
   breaks before texts at the right margin like a part, but it keeps 12 staff spaces between
   its systems and as many pages as it needs.
4. Logo and rules are stamped as for a part, at the margin of the score style. The file is
   called `<piece> - <group>.pdf`.

The group mixes are built by `xsatz audio` from the same import as the practice files:
`<piece> - <group>.mp3`, in which the parts of the group play at their level and the other
parts `softer` decibels softer, the count-in at its level, and of every unison a part of the
group sounds. With `--midi` the mix is also `<piece> - <group>.mid`, a copy of the MIDI of the
band with the velocities of the other parts scaled as in a practice MIDI.

`outputs_of_parts` and `outputs_of_audio` give the files as group scores and group mixes, so
`--distribute` copies them to the sections that get their group. No subcommand of its own and
no option to leave them out were built.

The render stage of the gate ([ADR 0007](0007-a-change-is-done-when-the-gate-is-green.md))
also builds the score and the mix of a group of the self-made fixture that leaves out its top
part, and expects the section title of that part on the first page of the group score.

## Consequences

Every piece gets the group files its configuration asks for, in the same design as its parts,
and the director no longer sets them by hand. The players of a group read the same staff size
in their part and in the group score. Group files made by hand are still distributed, and one
built by X-Satz replaces one of the same name in the sections.

A group score of many parts on landscape pages has many pages, as the ones made by hand. Its
systems keep the distance of the parts, also on a page that is not full. Hiding parts relies
on the file format of MuseScore and on MuseScore drawing system texts on the top staff shown,
which no documentation promises, so every MuseScore update is checked by looking at a group
score. Every group score adds a file to the export jobs of the parts, and every group mix one
MuseScore run of about the length of a practice MP3.

A band that wants a group file in a piece where the rule above gives none, or none where it
gives one, cannot say so yet. The patterns of a group that match no part of a piece are not
reported, the group then simply gets no files there.

Tests cover the choice of the groups (`tests/test_groups.py`), the hidden parts and removed
breaks (`tests/test_mscz.py`), the group scores and their style with a stand-in for MuseScore
(`tests/test_parts.py`), the group mixes (`tests/test_audio.py`), the settings
(`tests/test_config.py`) and the command line (`tests/test_cli.py`).
