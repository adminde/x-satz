# 0005. MuseScore 4 engraves, X-Satz works in stages around it

Date: 2026-11-07
Amended: 2026-12-25

## Status

Accepted

## Context

Dorico engraves the originals, but it is commercial, does not run on a Debian server and is
never to be touched. Data flows one way only: Dorico → MusicXML → X-Satz.

MuseScore 4 is free software, reads MusicXML, runs headless on the command line, ships the
music font Bravura that Dorico uses as well and takes style files. LilyPond and Verovio are
free alternatives that were not evaluated: LilyPond needs a MusicXML converter of its own,
Verovio renders SVG for the web rather than print.

The raw import of the reference score into MuseScore 4.7 showed that a style alone cannot get
close to the original. Page by page comparisons with the Dorico PDF, a check of the content
and tests with the public domain fixture found:

- Dorico writes title block, headers and footers as credits with absolute positions on every
  page. MuseScore turned them into frames, one of which carried a page break onto a page of
  its own and shifted every later page. As soon as a file holds a single credit, MuseScore
  builds the whole title block from credits and ignores the metadata. Dorico also keeps a
  placeholder in the movement title and a credit line in the composer field.
- Dorico writes rehearsal mark, section title and tempo as one direction. For files that name
  Dorico as their software, MuseScore merges them and drops the rehearsal mark. Only separate
  directions with a neutral software entry keep all of them.
- The sizes of the default fonts in the MusicXML override the text sizes of the style, and
  page size and margins always come from the MusicXML.
- A percussion kit without MIDI data becomes a chain of instrument changes with merged
  voices, and a single percussion instrument with an unknown sound becomes a pitched staff.
  Dorico exports the key of the score to percussion staves, no part groups, and adds " (C)"
  to the names of C instruments.
- MuseScore drops images among the credits, its headers and footers hold text only, and it
  has no margins for the first page alone.
- MuseScore 4.7.6 engraves and plays a measure as a full bar of its metre as soon as one part
  leaves it without notes. A pickup was set as a whole bar and played late until every part
  had a rest in it.
- MuseScore exports the outline of every bar it draws, in a run of its own. For the reference
  piece the outlines matched the bars of the full score and of all ten parts, also where a
  rest of several bars is drawn as one. It decides on such a rest of a group only while it lays
  out the page, so its file does not tell which bars it draws, but the export also says when
  each of them is played. A fermata in one part delays the later bars in that part alone, so
  the times agree only in copies whose pauses take no time. PDF viewers list an attachment, but not an additional
  entry of the document information.

## Decision

We will engrave with MuseScore 4 only, found through the environment or an automatic search,
and work around it in stages:

1. **Prepare** a copy of the MusicXML, never the original, so that MuseScore reads what we
   mean: take title, credits and copyright from the credits or the metadata and remove the
   credits, split combined directions with the rehearsal mark first, fill measures a part
   leaves empty with a rest, remove what overrides the style, make every percussion
   instrument and kit entry explicit, correct what Dorico exports unlike the reference (names
   of C instruments, keys on percussion staves, missing part groups and the software entry),
   and write page size and margins of the style into the copy.
2. **Import** the copy with the style of X-Satz into MuseScore's own file.
3. **Edit** MuseScore's file where MusicXML cannot carry a change.
4. **Export** the requested format from the edited file.
5. **Finish** the PDF with what MuseScore cannot draw, such as the logo and the rules in the
   accent colour, at positions taken from the texts MuseScore drew. A vector logo stays
   vector, and one that embeds raster images is stamped as one image of moderate size,
   because PDF viewers decode oversized images anew on every page. The PDF also gets the
   outline of every bar on its pages, unseen in its document information, so that a player
   can play the bar a musician points at and show the bars it plays. The outlines count the
   bars as the practice files do, by their order and not by their number.

A problem is solved in the earliest stage that can solve it: the style first, then the
MusicXML, then MuseScore's file, then the PDF. Every step names its finding and has a test.
Manual rework of a generated file is never part of the pipeline. Where it would still be
needed, it is recorded as a finding in this record. A raw mode renders the original without
stages and style, to measure what they change.

## Consequences

Everything stays free software and runs the same on Windows, Linux and in a container. The
reference score comes out with its page count, its complete content and the design of X-Satz.

X-Satz depends on how MuseScore treats its input, and it edits MuseScore's own file format,
which is not a public interface. Every MuseScore update is checked with the gate, by looking
at the pages and with the check of the content, and the version is pinned wherever results
must be reproducible. Rendering starts MuseScore at least twice, and once more for the
outlines of the bars. When MuseScore gives none that fit the bars, the PDF is written without
them and X-Satz says so. MuseScore's own file carries no logo, only the PDF does. Comments of
the original MusicXML do not reach the copy.

## Amendments

- 2026-12-25: The finished PDF holds the outline of every bar, so that the player of the band
  can play a bar from the sheet. Approved by the maintainer.
