# 0001. Record architecture decisions

Date: 2026-11-07
Amended: 2026-12-21

## Status

Accepted

## Context

X-Satz is built in phases (full score, parts, MIDIs, playing aids, integration), largely with
coding agents. Agents start every session without memory and only know what the repository
tells them. People in the club change, and whoever works on a later phase may not have been
around in phase 1.

A rule without a reason is either followed blindly or broken at the first inconvenience.
Rules in `AGENTS.md` are short by design and leave no room for their reasons or for the
options that were rejected.

Nygard keeps a reversed decision and marks it as superseded, and accepted records are often
treated as an append-only log. Followed strictly, every refinement of a decision, even a
renamed file, needs a new record, and a reader has to read several records to find the
decision in force.

## Decision

We will record every architecture decision as a file of its own in `docs/adr/`, following the
template `0000-template.md` (context, decision, consequences after Michael Nygard), numbered
with four digits. `docs/adr/README.md` describes the process and keeps the index.

A record may change freely while the branch that brings it is not merged. Once it is part of
`main`, we will change it only to fix a typo or a broken link, to mark it as superseded, or
to amend it when the maintainer explicitly approves the amendment. An amendment refines or
extends the decision without reversing it. It changes the text so that the record states the
decision in force, adds the line `Amended:` with its date below the date of the record and
adds an entry to the section "Amendments" at the end of the record, which says on which day
what changed, why, and that the maintainer approved it. A decision that is reversed or
replaced gets a new record, and the old record is marked as superseded. Agents only add
records with the status "Proposed". Only the maintainer accepts them.

`AGENTS.md` stays the short, action oriented guide and links to the records.

## Consequences

The reason behind every fundamental rule can be read up, and agents can see before a deviation
that they touch a decision. The history shows how the project evolved.

Every fundamental decision costs a file and a line in the index. The index is maintained by
hand. There is deliberately no check yet that every record is listed. With many records, a
small test pays off.

An amended record always states the decision in force, and its section "Amendments" shows
that and when it changed. The earlier wording is only found in the history of git.

## Amendments

- 2026-12-21: Accepted records may be amended with the explicit approval of the maintainer,
  with the line `Amended:` and a section "Amendments", instead of never being rewritten. A
  renamed file or a refined rule no longer needs a record of its own. Approved by the
  maintainer.
