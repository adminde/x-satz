# 0002. What the public repository holds

Date: 2026-11-07

## Status

Accepted

## Context

The repository is public on GitHub. Anything committed is published and can hardly be removed
from the history of git again.

Python, MuseScore and their documentation are English. A repository that mixes languages
forces readers to switch within a file, makes searching for a concept depend on guessing the
language and leaves every author to choose the language anew. Some terms of the musical
domain, such as slide positions or rehearsal marks, are less common in English band practice.

The arrangements X-Satz is developed with are protected by copyright, and so is everything
made from them: PDFs, images, MIDIs, recordings and excerpts. They are also the benchmark of
the engraving, so changing them by accident would make every comparison worthless. The scores
carry personal and organisational data as well: arrangers, the band they are meant for,
copyright lines and the logo of the band. Written into code or documentation, such data is
published, has to be changed in code whenever it changes, and ties the tool to one band.

X-Satz needs files at run time that are not Python code, such as the fonts of the design.
MuseScore takes fonts from the operating system, so every machine that renders needs them
installed. Fetched from wherever they happen to be found, they differ between machines and
leave their origin and licence unclear. Free fonts may be passed on with software as long as
their licence travels with them, and some forbid modified copies to keep their name. Other
files the band chooses, such as SoundFonts, are large and not all of them are free software.

## Decision

We will use English as the only language of the repository: code, identifiers, comments,
tests, output, configuration, file names, documentation, records, commits, branches and pull
requests. Text that belongs to a score, such as titles, credits or instrument names, is data
and stays as it is.

We will keep copyrighted scores and everything made from them out of the repository. On
development machines they live in a git-ignored folder that the package never refers to, and
they are never modified. Tests use only public domain or self-made fixtures. Documentation
describes scores and differences in words and figures, without titles, credits or images of
the pieces.

We will keep personal and organisational data out of the package, its styles and its tests.
The documentation only says which band the project comes from, and the metadata of the
package names the project, its authors and its licence, since it describes the software and
not the scores. The personal and organisational data of a band reaches X-Satz at run time:
the texts of a piece from its MusicXML, everything else, such as the logo, its accent colour
and everything about the sections of the band, from local configuration or command line
options. Without a colour of its own, X-Satz takes the accent colour of the logo. Local
configuration and secrets are git-ignored. An example configuration documents every setting
with neutral placeholders.

We will keep third-party files that X-Satz needs at run time but does not import as code in
the repository, outside the package: one folder per asset, the files exactly as published,
never modified, renamed, subset or converted, with their licence beside them and listed with
version, licence and source. Only assets whose licence allows passing them on with GPL
software qualify. Files the band chooses but X-Satz does not need, such as SoundFonts, stay
local and git-ignored.

Pre-commit hooks reject the file types of scores and their results outside the test fixtures,
local configuration and secrets, and leave the vendored assets byte for byte as they are. The
CI runs the same hooks.

## Consequences

The repository can be public without infringing rights, and another band can use X-Satz with
its own logo, credits and sections without changing code. Everything in it is readable with
one vocabulary, and every clone has the same assets with their licences.

Domain terms need an agreed English name, used consistently. Results of the engraving can
only be reproduced on machines that have the local scores, and the documentation shows no
pictures of them. Without configuration a PDF has no logo.

The hooks only catch accidents: a renamed file extension or a name typed into the code is not
detected, and nothing checks the language. Reviews have to look for all three. The repository
grows by the size of its assets, and a newer version of an asset replaces the old files as a
whole.
