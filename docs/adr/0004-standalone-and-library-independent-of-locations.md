# 0004. Standalone and as a library, independent of locations

Date: 2026-11-07

## Status

Accepted

## Context

X-Satz runs on development machines and inside the Nextcloud app of the band, which lives in
a repository of its own and imports X-Satz in a container that also holds MuseScore. There
the files of the band are not on a local disk but in Nextcloud, the settings are kept by the
app, and files are copied, moved and deleted through WebDAV. The command line stays just as
important: it is how X-Satz is developed and how it can be used without Nextcloud.

Defaults such as an output folder relative to the working directory only work when the
program is started from the repository, silently write files elsewhere otherwise, and tie the
package to a folder layout that exists only here. During development the copyrighted scores
are needed as test material, but must not become part of the package or the repository.

A settings file is easy to read for a person and has to be read by the command line only.
TOML groups settings in sections and is read by the standard library of Python. A typo in a
setting that is silently ignored changes a result without anyone noticing. More people
understand the word "path" than "dir" or "folder".

## Decision

We will build X-Satz as a command line tool that runs standalone, and the same package as a
library for other Python applications. Neither is a by-product of the other.

We will keep the package free of locations. Every input file or folder is passed in, as an
argument or on the command line. Output folders are optional, and without one the results go
next to the input. The package holds no paths relative to the repository or the working
directory. Resources that ship with X-Satz, such as its styles, live inside the package and
are loaded as package resources.

We will keep the package usable as a library. Only the command line layer prints, formats,
reads the settings file and sets exit codes. Every other function takes its settings as
arguments, returns data and reports failures as exceptions or as problems in the returned
data. There is no interactive input and no global state. The only setting read from the
environment is the path to MuseScore, which a host application sets like any user does.

We will read the settings of the command line from a TOML file in the folder it is started
in. Command line options win over the file, an unknown section or key stops the command with
an error, every key that names a file or folder carries the same suffix that says so, and a
relative path counts from the folder of the file. The library never reads the file and takes
the same settings as data, so that a host application can keep them elsewhere.

An operation that copies, moves or deletes files outside its own output is split into a plan
and an executor. The plan is pure data, computed from a listing of the files, and holds every
operation and every problem it found. The executor carries it out on the local disk. The
command line runs both, another application may carry out the plan itself.

The repository holds nothing that belongs to one host application: no Nextcloud or WebDAV
code.

## Consequences

The command line and the library behave the same wherever they are started, and any caller
can hand over any path. Developers pass an output folder for the local scores so that the
folders of the originals stay clean.

A feature is built for the command line first, and its core must be callable without it.
Operations on the folders of the band cost a plan and an executor more than a direct
implementation. In return a dry run is a plan that is shown and not carried out, and the
Nextcloud app can preview and confirm the same plan before it touches anything.

A change to the public functions and their data can break the Nextcloud app. It is made in
X-Satz first, and the app follows.
