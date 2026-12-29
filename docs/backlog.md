# Backlog

All work on zohelo-data comes from one approved backlog. This document says where it stands and how an issue gets into
it; [flow.md](flow.md) says how an issue becomes a change.

## Where it stands

| What | Where |
|---|---|
| The specification: every requirement with its number | `.spec-engine/changes/zohelo-data/01_SRS.md` |
| The design | `02_ARCH.md` and `design.json` in the same folder |
| The backlog: every issue with its scenarios, files and order | `03_BACKLOG.json` in the same folder |
| The issues on GitHub | made from the backlog by the workflow **Import backlog**, one for each entry |
| The check of each issue, written before its code | `.assembly/proof/` |

The file is the plan and the issue on GitHub shows its state. An issue is never changed on GitHub alone: the text is
corrected in the file by a pull request, and the import brings it to GitHub.

## What an issue holds

- One result for the user of the data, in the objective.
- The requirements that it serves, by number.
- The files that it changes, adds, removes and reads, and nothing outside them.
- Scenarios with an example each: what is given, what happens, what comes out. A check proves every scenario.
- The issues that have to be done before it.

A script refuses an issue that breaks the rules for issues of the framework (`ISSUE_RULES.md` in
`rutkala-lab/spec-engine-template`), before it is imported and again before it is coded.

## New work

1. **A problem or a wish** is an issue made by hand with one of the forms. It is answered and closed there; when it needs
   a change, the change becomes an entry of the backlog that names it.
2. **New behaviour** first changes the specification. The owner approves the specification, not the single issue.
3. **An alert** (label `alert`) is opened and closed by the runs themselves. It is no part of the backlog and has no parent.
4. **A small repair** outside the backlog has its own issue of the type Task or Bug, because every pull request closes one.

A pull request without a linked open Task or Bug is refused by the check (`ops/runs/linked_issue.py`).

A source that is not used stays in `ingestion/register/` with the status `parked` and its reason as the first item of
`research.blockers`; it has no open issue.
