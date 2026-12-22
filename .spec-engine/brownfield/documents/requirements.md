# Project documents and rules: baseline requirements (draft)

Module: the written rules and documentation of the repository. Scope: `AGENTS.md`, `CLAUDE.md`, `README.md`, `docs/`,
`.claude/agents/`, `.github/backlog/`.

Tags and "Enforced by" as in `../source-definition/requirements.md`. Counts are in `inventory.md` and `gaps.md`.

## PD-01 Documentation only, as small as possible `observed`
- Given something to write down
- When it goes into the repository
- Then it is documentation, in the existing document, never a status, audit or result file

Evidence: `AGENTS.md` "Documentation". Enforced by: nothing. The `.spec-engine/` audit files were added at the
owner's request and are not covered by this rule. See Q2.

## PD-02 One source of truth `confirmed` (owner, 22 Dec 2026)
- Given a fact
- When it is written
- Then it is in one place and others link to it

Enforced by: nothing. Two paragraphs are written twice word for word (`gaps.md` D3).

## PD-03 Rules match the repository `observed`
- Given a statement in the working rules
- When a session relies on it
- Then it is true

**Not met.** In `AGENTS.md`: "Exactly five workflows" (there are six, `docs/quality.md` says six); "job logs are not
readable from agent sessions" (they are, checked 22 Dec); it names `warehouse/passthrough` and `ingestion/legacy/`,
which do not exist. `README.md` lists four of the six workflows. `docs/landing.md` says every source has its own
extractor (67 use the shared one). See Q1.

## PD-04 One way of working `inferred`
- Given an agent starting work
- When it reads the rules
- Then they say whether to decide alone or to specify and ask first

`AGENTS.md` "Mandate" tells the agent to work autonomously and ask only for listed things. The owner's spec
framework tells it to specify first, never pick defaults and let only the owner confirm. See Q3.
