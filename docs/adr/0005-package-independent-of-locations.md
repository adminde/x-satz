# 0005. The package runs standalone and as a library, independent of locations

Date: 2026-11-07, amended 2026-12-21

## Status

Accepted

## Context

The core runs on development machines, and later possibly on a server or inside another
application, where input files sit in arbitrary folders. Defaults such as `output/` or `input/`
relative to the working directory only work when the program is started from the repository
root, silently write files somewhere else otherwise, and tie the package to a folder layout that
exists only in this repository.

During development, copyrighted scores are needed as test material. They must not become part
of the package or the repository ([ADR 0003](0003-public-repository-without-protected-or-personal-data.md)).

The other application now exists: X-Stücke, the Nextcloud app of the band, lives in a
repository of its own and imports `xsatz` in a container that also holds MuseScore. There the
files of the band are not on a local disk but in Nextcloud, the settings are stored by the app
instead of in `x-satz.conf`, and files are copied, moved and deleted through WebDAV. X-Satz on
the command line stays just as important: it is how the band works today and how X-Satz is
developed.

## Decision

X-Satz is a command line tool that runs standalone, and the same package is a library for
other Python applications. Neither way is a by-product of the other.

We will keep the package free of locations:

- Every input file or directory is passed in explicitly, as a function argument or on the
  command line.
- Output directories are optional. Without one, results go next to the input: `render` writes
  into the directory of the MusicXML file.
- The package contains no paths relative to the repository or the working directory.
  Resources that ship with X-Satz, such as MuseScore styles, live inside the package
  (`src/xsatz/styles/`) and are loaded with `importlib.resources`.
- Local development data lives in the git-ignored `data/` folder and is only ever passed in.

We will keep the package usable as a library:

- Only `cli.py` prints, formats, asks `config.py` to read `x-satz.conf` and sets exit codes.
  Every other function takes its settings as arguments, returns data (dataclasses) and
  reports failures as exceptions or as problems in the returned data.
- No interactive input and no global state. The only setting read from the environment is
  `MSCORE`, the path to MuseScore, which a host application sets like any user does.
- An operation that copies, moves or deletes files outside its own output, such as
  distributing a piece to the sections or archiving it, is split into a plan and an executor.
  The plan is pure data: it is computed from a listing of the files and holds every
  operation and every problem it found. The executor carries out a plan on the local disk.
  The command line runs both, another application may carry out the plan itself.
- The repository holds nothing that belongs to one host application: no Nextcloud, WebDAV or
  `nc_py_api` code. That lives in the application that imports X-Satz.

## Consequences

The CLI and the API behave the same no matter where they are started, and any caller can hand
over any path. Styles are installed together with the package.

Without `--out`, `render` writes next to the source. For files in `data/`, developers therefore
pass `--out data/out` so that the originals' folders stay clean. Tests check the default of
`render`.

A feature is built for the command line first and tested there, and its core must be callable
without it. Operations on the folders of the band cost a plan type and an executor more than a
direct implementation, in return a dry run is simply a plan that is shown and not carried out,
and X-Stücke can preview and confirm the same plan before it touches Nextcloud.

Changes to the public functions and dataclasses can break X-Stücke. They are made in X-Satz
first and X-Stücke follows.
