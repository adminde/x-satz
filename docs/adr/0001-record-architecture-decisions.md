# 0001. Record architecture decisions

Date: 2026-11-07
Amended: 2026-12-25

## Status

Accepted

## Context

X-Satz is built in phases, largely with coding agents. Agents start every session without
memory and only know what the repository tells them. People in the club change, and whoever
works on a later phase may not have been around in the first one.

A rule without a reason is either followed blindly or broken at the first inconvenience. The
guide for agents is short by design and leaves no room for the reasons of its rules or for
the options that were rejected.

Nygard keeps a reversed decision and marks it as superseded, and accepted records are often
treated as an append-only log. Followed strictly, every refinement of a decision needs a new
record, and a reader has to read several records to find the decision in force.

A record that names files, modules, setting keys, versions or tests goes stale with every
rename, although its decision still holds, and every rename then seems to need an amendment.
A record number written into code, configuration or messages means nothing to their reader
and points to the wrong decision as soon as records are merged.

## Decision

We will record architecture decisions in the format of Michael Nygard: context, decision and
consequences, in full sentences. A record holds the decisions of one topic, each in a
paragraph of its own. The folder of the records describes how a record is written and keeps
the index, grouped by topic and ordered by importance.

We will state decisions in general terms. The context may cite findings, measurements and the
files they came from as evidence. Decision and consequences say what we do and why, and name
no file names, paths, setting keys, versions or lists of modules and tests. Those belong to
the documentation and the code, which change with them.

A record may change freely while the branch that brings it is not merged. Once it is part of
`main`, we will change it only to fix a typo or a broken link, to mark it as superseded, or
to amend it when the maintainer explicitly approves the amendment. An amendment refines or
extends the decision without reversing it, so that the record states the decision in force,
and leaves a dated entry that says what changed, why, and that the maintainer approved it. A
decision that is reversed or replaced gets a new record, and the old record is marked as
superseded. Agents only propose records. Only the maintainer accepts them.

We will name a record by its number only in the documentation and in the guide for agents,
never in code, comments, tests, configuration or messages. There the reason itself is
written.

## Consequences

The reason behind every fundamental rule can be read up, and agents can see before a
deviation that they touch a decision. A renamed file or setting changes no record.

Every fundamental decision costs a paragraph in the record of its topic, or a new record
with a line in the index. The index is maintained by hand, and nothing checks that every
record is listed or that no number appears in the code. Reviews have to check both.

An amended record always states the decision in force. The earlier wording is only found in
the history of git.

## Amendments

- 2026-12-21: Accepted records may be amended with the explicit approval of the maintainer,
  with the line `Amended:` and a section "Amendments", instead of never being rewritten. A
  renamed file or a refined rule no longer needs a record of its own. Approved by the
  maintainer.
- 2026-12-25: A record holds the decisions of one topic instead of a single decision, so that
  a reader finds everything about a topic in one place. Approved by the maintainer.
