# Project documents and rules: behaviour specification

Module: the written rules and documentation of the repository. Scope: `AGENTS.md`, `CLAUDE.md`, `README.md`, `docs/`,
`.claude/agents/`, `.github/backlog/`, `.github/ISSUE_TEMPLATE/`, `.github/SECURITY.md`.
Audit state: origin/main on 23 Dec 2026. Tags: observed, inferred; confirmed only where the owner said so.

## PD-01 Documentation only, as small as possible `observed`
- Given something to write down
- When it goes into the repository
- Then it is documentation in the existing document, never a status, audit or result file

Evidence: `AGENTS.md` "Documentation". The `.spec-engine/` files are allowed by name.

## PD-02 One source of truth `confirmed` (owner, 22 Dec 2026)
- Given a fact
- When it is written
- Then it is in one place and others link to it

Evidence: mandatory-elements.md R1.

## PD-03 Rules match the repository `observed`
- Given a statement in the working rules
- When a session relies on it
- Then it is true

Evidence: AGENTS.md, README.md and docs/landing.md corrected on 22 Dec 2026.

## PD-04 One way of working `inferred`
- Given an agent starting work
- When it reads the rules
- Then they say: specify first, then work on its own (owner, 22 Dec 2026)

Evidence: `AGENTS.md` "Mandate". `docs/team.md` still describes scheduled member tasks and sprints (28 Oct); whether that is still how work runs is open (questions.md).

## PD-05 One entry point for any session `observed`
- Given a new session
- When it starts
- Then `CLAUDE.md` points to `AGENTS.md`, and README points to the other documents

Evidence: `CLAUDE.md`, `README.md`.

## PD-06 Internal links resolve and every document is reachable `inferred`
- Given a file under docs/
- When a reader starts at README, AGENTS or CLAUDE
- Then it can be reached and its links resolve

Evidence: mandatory-elements.md D1, D2; `documents/gaps.md`.

## PD-07 The backlog is planned in files `observed`
- Given an Area, Epic, Deliverable or Task
- When it is planned
- Then it lives in `.github/backlog/` with a stable key, the issues are a rendering of it, and a Task is at most about one day

Evidence: `docs/backlog.md`, `.github/backlog/`, `ops/backlog_sync.py`.

## PD-08 Every change has one issue `observed`
- Given a pull request
- When checked
- Then it closes an open Task or Bug

Evidence: `ops/backlog_sync.py` pr-check, `docs/quality.md`.

## PD-09 Source work follows one path `observed`
- Given a registered, non-parked source
- When it is onboarded
- Then it goes research, Landing, Bronze, Silver, schedule, Gold, published

Evidence: `docs/playbook.md` (O36).

## PD-10 Decisions are recorded once `observed`
- Given an owner decision
- When taken
- Then it is in `docs/decisions.md` with its number

Evidence: `docs/decisions.md`.

## PD-11 Ways to report `observed`
- Given a person with a problem, request, comment or vulnerability
- When they report it
- Then there is an issue form for the first three and private vulnerability reporting for the last

Evidence: `.github/ISSUE_TEMPLATE/`, `.github/SECURITY.md`. Copyright notice is in README.

## Code paths and coverage
| Path | Requirements |
|---|---|
| `AGENTS.md`, `CLAUDE.md`, `README.md` | PD-01, PD-03, PD-04, PD-05 |
| `docs/architecture*`, `docs/{landing,operating,published,model,topics,sources}.md`, `docs/gold-*` | PD-01, PD-02, PD-03 (content rules belong to the module specs) |
| `docs/{backlog,flow,quality}.md`, `.github/backlog` | PD-07, PD-08 |
| `docs/{playbook,source-registration}.md`, `docs/sources` | PD-09 |
| `docs/decisions.md` | PD-10 |
| `docs/team.md`, `docs/{standards,domains}`, `.claude/agents` | PD-04 |
| `.github/ISSUE_TEMPLATE`, `.github/SECURITY.md` | PD-11 |
| `.gitattributes`, `.gitignore` | none needed |
