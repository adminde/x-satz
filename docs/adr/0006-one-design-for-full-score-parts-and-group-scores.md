# 0006. One design for the full score, the parts and the group scores

Date: 2026-12-24
Amended: 2026-12-25

## Status

Accepted

## Context

X-Satz engraves three kinds of documents from the same MusicXML: the full score for the
conductor, one part per instrument for the players, and scores of a group of parts, such as
the brass, that are set and played together. They are to look like one edition and differ
only where their use differs.

The full score follows the Dorico original: A4 landscape, its staff size, the page and system
breaks of the export and one system per page. A part should give a player at most two pages,
which fit side by side on a music stand, but it must stay readable. The maintainer decided
that the staff size of a part never shrinks to reach two pages. Parts with a different system
distance each, chosen as the largest that fits, looked uneven next to each other. The group
scores the director made by hand in Dorico use A4 landscape with the staff size of the parts,
lay out their systems freely and run to 6 to 20 pages.

Findings with MuseScore 4.7.6 and the reference score:

- MuseScore extracts one file per part on the command line, with the texts that belong to the
  whole system, such as rehearsal marks, tempi and section titles, in every part. It extracts
  no part of several instruments. Hidden parts in a copy of the score leave the system texts
  of a hidden top part on the top staff that is shown.
- The breaks of the score do not reach the parts. Every part file carries a style of its own
  that wins over the style of the file, a copy of the title frame with the label of the full
  score and the copyright frame of the score.
- MuseScore takes the font families of the MusicXML and of single texts over those of a
  style. Academico, the text font of the originals, looked heavy in a part. Of the fonts
  tried, MuseScore did not find the weights of variable fonts and set another font instead,
  two looked too modern, and one with old style figures made a "1" look like an "I", which a
  playing aid cannot afford. EB Garamond is a classical serif, lighter than Academico, with
  lining figures and a bold weight.
- A section title runs past the right margin when its measure ends a narrow system. MuseScore
  stacks section title and tempo above a rehearsal mark, and each such stack pushed its
  system far away from the one above. Texts of fixed size looked too small at the larger
  staff of a part. MuseScore spreads the systems of a page that is not full.
- With MuseScore's part defaults, 4 of the 10 parts of the reference score had three pages.
  The densest part has about 27 systems, of which 10 to 12 fit on a page even at 4 staff
  spaces, so no distance brings it to two pages at this staff size.

Options that were weighed: one MusicXML per part or group through the pipeline of the full
score would need X-Satz to copy the system texts, which Dorico writes into the top part only,
and to know which texts belong to the whole system, which MuseScore knows already. Shrinking
the staff size of a part was the first plan and was rejected in favour of readability. The
style of the full score would set a group score smaller than its parts, and portrait pages
would break the systems of a large group after a few bars.

## Decision

We will lay out all three documents with styles that ship with the package and one design.
Every text is set in EB Garamond, kept as a vendored asset, and the fonts of the MusicXML are
replaced by it. Page 1 carries the title block: the logo left of the centred title, the label
on the left (the full score, the part or the group) and the credits on the right. The
copyright stands on page 1 only. Every following page carries a running header with the logo,
the title, the part or group and the page number with the number of pages. When the settings
ask for it, a rule in the accent colour runs under the title block and the running header.
Logo and rules are stamped into the finished PDF at the measured outlines of the texts.

The full score keeps the page, the staff size and the breaks of the export.

The parts are A4 portrait and come from MuseScore's own part extraction of the same import,
with the part style put in place of the style each part file carries. Every part has the
same staff size, which never changes to fit the pages, and texts of fixed size are enlarged
for the larger staff. Every page of a part keeps the same system distance, 12 staff spaces.
Only when a third page would hold one or two systems is the part set again at 10 and then at
8 staff spaces, and back at 12 when neither saves the page. A part that keeps more than two
pages is reported, not squeezed further.

After a first export, the section title and the tempo at a rehearsal mark move beside the
mark, measured in the PDF and corrected for a few rounds, and a text that runs past the right
margin gets a system break before its measure.

We will configure groups once, as patterns on the part names. A group gets a score in a piece
when it holds at least two of its parts and not all of them, since otherwise it would repeat
a part or the full score. A group named like a part stops the build, because their files
would share a name. A group score is a copy of the imported score with every other part
hidden and the breaks removed, on the landscape page of the full score with the staff size
and system distance of the parts, arranged like a part and as long as it needs to be. Group
scores are built together with the parts from the same import, with no command of their own,
so that they cannot be forgotten.

## Consequences

All documents of a piece look like one edition. Every part is set at the same readable size
and fits on two pages where the smaller distances allow it, and the players of a group read
the same staff size in their part and in the group score. System texts come from MuseScore's
part extraction and need no code of their own.

EB Garamond has to be installed on every machine that renders, from its static files. Without
it MuseScore silently sets the texts in another font. Comparisons with the Dorico reference
differ in the texts.

Placing texts beside a mark relies on reading them back from the PDF, and a mark that is not
found keeps MuseScore's stack. A text too long for a whole system still runs past the margin
and is reported. The last page of a part ends where its music ends. Dense parts keep a third
page. A tighter horizontal spacing or smaller margins would be the next levers and were not
built.

Rendering the parts starts MuseScore at least three times, and once more for every round of
arranging and fitting. The extraction output, the style inside a part file and the drawing
of system texts on the top staff shown are not a documented interface of MuseScore, so every
update is checked by looking at the pages. A band cannot yet ask for a group score where the
rule gives none, or for none where it gives one.

## Amendments

- 2026-12-25: The rules under the title block and the running header are drawn only when the
  settings ask for them, since the logo and the space already set the title apart from the
  music. Approved by the maintainer.
