# Project documents and rules: baseline requirements (draft)

Module: the written rules and documentation of the repository. Scope: `AGENTS.md`, `CLAUDE.md`, `README.md`, `docs/`,
`.claude/agents/`, `.github/backlog/`.

Tags and "Enforced by" as in `../source-definition/requirements.md`. Counts are in `inventory.md` and `gaps.md`.

## PD-01 Documentation only, as small as possible `observed`
- Given something to write down
- When it goes into the repository
- Then it is documentation, in the existing document, never a status, audit or result file

Evidence: `AGENTS.md` "Documentation". Enforced by: nothing. The `.spec-engine/` audit files were added at the
owner's request; `AGENTS.md` now allows them.

## PD-02 One source of truth `confirmed` (owner, 22 Dec 2026)
- Given a fact
- When it is written
- Then it is in one place and others link to it

Enforced by: nothing.

## PD-03 Rules match the repository `observed`
- Given a statement in the working rules
- When a session relies on it
- Then it is true

`AGENTS.md` was corrected on 22 Dec 2026 with the owner's approval, `README.md` and `docs/landing.md` after it.

## PD-04 One way of working `inferred`
- Given an agent starting work
- When it reads the rules
- Then they say whether to decide alone or to specify and ask first

Owner, 22 Dec 2026 (`confirmed`): spec first, then autonomous. Written in `AGENTS.md` "Mandate".
