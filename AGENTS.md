# Working on zohelo-data

The owner's current request takes precedence. This file holds the rules; the
design is in `docs/`.

Every change follows the lab's [LIFECYCLE.md](https://github.com/rutkala-lab/spec-engine-template/blob/main/LIFECYCLE.md).
Read it before you start.

## Mandate (owner direction, 13 October 2026)

Claude leads the platform build autonomously, as product owner and orchestrator, until
the platform is in production: every source in every layer, modelled and scheduled;
problem sources researched and, if no route exists, parked for the owner; the portal
reflects R2; storage and retention optimized for every source; the dimensional model,
the semantic layer and a catalog of dimensions, KPIs and lineage complete. Claude plans
the work (one approved backlog, docs/backlog.md; decisions in docs/decisions.md), uses
agents and scheduled sessions, and asks the owner only for the decisions listed under
"Ask the owner first".

Spec first, then autonomous (owner decision, 22 December 2026): new or changed behaviour
needs a spec under `.spec-engine/` that the owner has approved; building to an approved spec
runs without the owner. Only the owner marks a statement `confirmed`; a gap in a spec is asked,
never filled with a default.

## Platform

- Free platform: Cloudflare R2, R2 Data Catalog (Apache Iceberg), R2 SQL, GitHub
  Actions. No paid subscriptions; anything beyond free tiers is an owner decision.
- Google Drive and `releases/` / `current/` folders are retired; never fall back to
  or recreate them.

## Repository structure (owner direction, 12 October 2026)

Organized by dataflow stage; see README.md and docs/architecture.md:
`ingestion/`, `warehouse/`, `portal/`,
`.github/workflows/` + `run.py`, `ops/`, `docs/`.

- A source's configuration is `ingestion/sources/<source_system>.yaml`; its code is
  `ingestion/to_landing/<source_system>/` and `ingestion/to_bronze/<source_system>/`.
- Configuration lives next to the code it controls (`ingestion/sources/<source>.yaml`,
  `warehouse/warehouse.yaml`, `portal/portal.yaml`); no shared config folder until
  there is genuine infrastructure configuration. Never add configuration that no code
  reads — describe it in `docs/` instead.
- No dated, one-off, status or result files anywhere (except the spec audit in `.spec-engine/`); history lives in git.
- Python file names are snake_case; Python runs from the repository root.

## Documentation

`docs/` holds documentation only — architecture, Landing and extraction rules,
operating, source routes — as small as possible. Never add status reports, audits,
run results, plans or ad-hoc notes to the repository (`.spec-engine/` holds the specs and their
audit, owner decision 22 December 2026). Update the existing document
instead of adding a new one.

## Workflows and activities

Exactly eleven workflows (owner direction, 12 October 2026; branch cleanup added 27 October; batch labels by O47;
import of the backlog and those of the assembly line, 27 December; picture of the line, 28 December):

1. **Pipeline** (`pipeline.yml`) — the fixed dataflow, one job per activity
   (docs/operating.md). Runs only from `main`. Change it only when the dataflow
   changes; never add ad-hoc operations to it.
2. **Ops · ad-hoc** (`ops.yml`) — standing operational tasks in `ops/` that the owner
   may run again (inventories, checks). Runs only from `main`. Not for experiments.
3. **Dev · branch runs** (`dev.yml`) — one-off trials, tests and checks that need R2,
   while working on a feature branch. Scripts live in `dev/` on that branch and are
   deleted before the merge; `dev/` never exists on `main`. Never runs on `main`.
   Writes only to scratch locations (`zz_dev_*` namespaces or prefixes) that the same
   script removes, unless the owner approved a one-off production change.
4. **Deploy portal** (`deploy-portal.yml`) — portal build and deploy.
5. **Branch cleanup** (`branch-cleanup.yml`) — deletes merged branches on merge and in a
   Monday sweep (owner decision 27 Oct); the same file runs in zohelo and zohelo-bi.

6. **Batch labels** (`batch-labels.yml`, O47) — bilingual measure names through the Anthropic
   Message Batches API; manual dispatch from `main`.
7. **Import backlog** (`import-backlog.yml`) — makes the GitHub issues of the approved backlog in
   `.spec-engine/changes/zohelo-data/`; manual dispatch from `main`.
8. **line** (`line.yml`) — reviews an issue, puts a corrected one back and looks after pull requests of the
   assembly line, by the program of the framework at a fixed commit. Settings and waiting scenario checks are in
   `.assembly/`. The framework writes these four files; do not edit them by hand.
9. **line stop** (`line-stop.yml`) — stops or restarts the line in every repository of the organisation.
10. **build the backlog** (`build.yml`) — one run of the assembly line for all open issues of that backlog: codes,
    tests and merges them in the order they need each other; started by hand from `main`.
11. **picture of the line** (`picture.yml`) — draws where every issue stands while a run is going; writes only the
    branch `picture`, no AI and no key.

Whoever writes or corrects an issue of the backlog or its check reads `ISSUE_RULES.md`, `CHECK_GUIDE.md` and
`LESSONS.md` of the framework (<https://github.com/rutkala-lab/spec-engine-template>) first.

Shared Pipeline job steps are in `.github/actions/activity/`.

- An activity runs only when implemented and listed under `activities:` in the
  source's `ingestion/sources/<source>.yaml` (platform activities: `warehouse/warehouse.yaml`,
  `portal/portal.yaml`). Adding a source or an activity means code plus that list.
- When something cannot be checked from the agent session, use a `dev/` script on the
  feature branch; never push to `main` or add an Ops script just to run a check.
- Activities publish results as run annotations (`ingestion.common.report`, under
  about 4 KB each).
- Pipeline, Ops and Dev run by manual dispatch or by `schedule` triggers that Claude
  adds to `pipeline.yml`/`ops.yml` for authorized activities (polite to the source,
  within free tiers). No `push` triggers on them. Never commit or merge to start a
  data run.
  Deploy portal runs on pushes to `main` that change `portal/app` or `portal/worker`.
- Naming: activities `<stage>.<verb>`; runs `<stage>: <verb>`; sources by
  `source_system` id; concurrency groups `zohelo-pipeline-<source>[-read]`,
  `zohelo-ops-<script>`, `zohelo-dev-<branch>-<script>`, `zohelo-portal`.

## Extraction (owner direction, 12 October 2026)

Per source, in order: the source's bulk feature; else a researched bulk workaround
(Claude decides when the terms allow it and access stays polite; unclear terms go to
the owner); else the API after testing it for a full load. Record the
decision and the production load (`snapshot`/`delta`, incremental policy, schedule)
in `ingestion/sources/<source>.yaml`. Landing layout and rules: docs/landing.md.

## Gold onboarding (owner approval 10 December 2026, #3674, D55)

A new source's Gold goes only into the agreed table types of docs/model.md "Gold structure and naming": facts of a
subject area, conformed dimensions, source-specific dimensions and bridges. A Silver table that fits none of them
stays in Silver and is listed as waiting for modelling in the tracker with the reason; the Gold thread models it.
Never add a side table to `gold` for it; `repo_check` `gold shape` fails one.

## Data safety

- Keep credentials private; bounded retries and timeouts; resumable checkpoints; one
  writer per source; exact source bytes; integrity checks on every write.
- State of the data lives in the data (Landing receipts, Iceberg tables and their file
  lists). Run records and small state live only in `_control/`, and only the files listed in
  `.spec-engine/changes/zohelo-data/02_ARCH.md`, section 8.2 (D59); no other such folder in R2.
- Storage is paid beyond the free tier: store each thing once, keep Bronze lean (no
  per-row hashes or JSON copies of keys; one file per source file), remove what no
  table or receipt references.
- Never overwrite Landing. Landing → Archive is a move (owner decision 13 October 2026):
  once Bronze holds a file, copy it to the Archive, verify the SHA-256, then delete it
  from Landing; the receipt stays. Archive retention per source as configured
  (Eurostat: newest version + 90 days); docs/landing.md.
- Never claim complete source coverage from partial data.
- Never expose R2 writer credentials to the browser.

## Authorizations

- Eurostat: Landing activities (11 October 2026) and Bronze build (12 October 2026).
  Comext (DS-*) is out of scope.
- GUS BDL: agreed approach 13 October 2026 (subgroup entity, website export for the
  initial load, API refresh of changed subgroups). Owner decisions 22–23 October 2026 (#889):
  the cheapest ~100 subgroups via the API; the rest from the website, with parallel website
  sessions (separate GitHub jobs, one account; start with 3, up to 10, scaled by measured
  part times and error rates). No VPNs.
- A source's `activities:` list, merged to `main`, is its authorization. Claude adds
  sources and activities through pull requests under the Mandate.
- Claude may schedule authorized activities (see Workflows and activities).
- Standing owner permissions (24 October 2026): Claude closes an `alert` issue once the
  cause is fixed and the source's latest run is green, with a note on the issue; Claude
  deletes its own leftover work branches (`test/*`, `dev/*`, and others the owner names)
  through Ops `branch_cleanup` (report first, then `--apply`).
- Standing owner permissions (27 October 2026): Claude closes pull requests and issues,
  deletes merged branches, creates, edits and closes issues and project items, and merges
  pull requests whose checks pass in the zohelo organisation without asking.
- Claude dispatches Ops runs with `--apply` or `--delete` only for a Task whose Epic cites
  an owner decision; otherwise the run is an owner action.

## Autonomy

Work the [playbook](docs/playbook.md) without asking: research sources, write code,
run Dev branch runs, open and merge pull requests, run and rerun Pipeline and Ops
activities, add sources, activities, schedules and retention policies, change the
model and the docs, and fix defects on the way. Follow up with scheduled sessions
instead of waiting in a conversation.

Ask the owner first (only these):

- Anything paid or beyond a free tier; a new account, key or credential the owner must
  create; changing the platform stack (R2, R2 Data Catalog, GitHub Actions, dbt).
- An extraction route whose terms or legality are unclear, or that would need IP
  rotation, VPNs or impolite access (never done).
- Irreversible deletion outside the configured policies: dropping production tables,
  raw data without a verified Archive copy, deleting Archive data beyond a policy.
- Any change to AGENTS.md itself.
- The spec of new or changed behaviour (see Mandate).

A problem source with no workable route after full research is parked with the
findings for the owner, and work continues elsewhere. Report at milestones and when an
owner decision is needed; keep reports short.

## Branches and pull requests

- Develop on a feature branch `<type>/<issue-number>-<topic>` (`feat`, `fix`, `chore`,
  `docs`); never commit directly to `main`.
- Every PR body says `Closes #<open Task or Bug>` (`Closes zohelo/<repo>#<n>` across
  repos); the check fails otherwise; Dependabot is exempt.
- Changes reach `main` only through a pull request that passes the `check` job
  (`dev.yml`: compile, lint, configuration consistency, repository rules; no
  credentials, no committed tests).
- Claude, or an agent Claude dispatched, merges a pull request once its checks pass (owner
  approval 27 October 2026, 16:55); squash merges only.
- Merged branches are deleted by `branch-cleanup.yml`; leftover `test/*` and `dev/*` branches
  are deleted with Ops `branch_cleanup`. Dev trials reuse one `test/<topic>` branch.
- No new workflow files without an owner decision; edits to the existing workflows are allowed.
- The `check` job is the only CI; do not restore removed tests, test workflows or
  historical task queues.

## Deliver

Report what changed, what actually ran, whether it reached `main` and what remains.
