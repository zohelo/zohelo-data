# Design: zohelo-data

Step 6 of the design order. It says how the [specification](01_SRS.md) is built: parts, data, screens, decisions with their reasons. The section names are those of
arc42; the levels of the diagrams are those of C4. What a script can check is in [design.json](design.json): which files belong to which part, what each part may use,
and which files can change stored data.

## 0. Weak points, first

1. **The speed of the explorer is not proven.** It rests on one measurement with made-up data on one computer (ADR-1). The first explorer issue repeats it with real tables in a real browser.
   If it fails, small copies per measure are written; that costs storage and one more step in every build.
2. **Access for programs uses a paid service with a free part** (ADR-3): 10 GB read a month are free, every question counts as at least 10 MB, so about 1,000 questions. We stop before the
   free part is used up. Its speed was not measured.
3. **One written rule is lifted.** `AGENTS.md`, "Data safety", allows no folders with run records in the storage. Health page, alerts and the count of days need them (ADR-4).
   Approving this design approves that change.
4. **23 files of today's code cross the borders between parts** (5.4). They do no harm today, but the first issue that touches one of them has to repair it.
5. **One provider for all tables.** Only the original files get a second copy at another one (ADR-20); bringing everything back from it was not tried.
6. **Added after the approval of 26 December 2026**, while the backlog was written: the list `generated` and the exact places of new files and proofs in `design.json`, the section "Places for new things" (5.6) with the program that finds rules by name,
   and the exact names of tables, lists and state files (8.2). Parts, screens and decisions are the approved ones.
7. **What was not tried:** ending open sessions by script and reading the record of the sign-in (ADR-17), putting back a version of the portal by script (ADR-18). The first step of each issue tries it.
8. **Not drawn:** the tree of files (it stays as it is today) and the page with ready analyses (it depends on the first analysis).

## 1. Introduction and Goals

### 1.1 Requirements overview
18 parts, 122 features and 222 requirements in [01_SRS.md](01_SRS.md). 41 are built, 95 change, 86 are new. For each feature [feasibility.md](feasibility.md) says whether it is built, reused from another product of ours or taken from others. The design keeps what works and adds what is missing. Nothing is rewritten for its own sake.

### 1.2 Quality goals, ranked

| Rank | Goal | What it means here | Requirements |
| :--- | :--- | :--- | :--- |
| 1 | Correct | a wrong number is stopped or marked, and can be followed to the publisher's file | QUA, FAC-10, DAT |
| 2 | Runs by itself | 14 days without a person; one cause, one alert | OPS, FET-10, LOA-06 |
| 3 | Cheap | no wasted requests, a hard stop | STO, PER-05 |
| 4 | Usable without SQL | from a question to a table in seconds, to a dataset in five minutes | EXP, KIT, PER-01, PER-02 |
| 5 | Easy to change | a change stays inside one part; files up to 500 lines | MNT-01, DOC |

When two goals conflict, the higher one wins.

### 1.3 Stakeholders
The owner (analyst, and the person responsible), programs and AI assistants of the owner, readers of the published files, and whoever maintains the repository. The table is in 1.5 of the specification.

## 2. Architecture Constraints

| Constraint | Consequence |
| :--- | :--- |
| GitHub Actions computes: 6 hours a job, 16 GB of memory on a hosted computer | long loads continue in the next run; blocks are built one by one |
| Cloudflare R2 stores; every request to the table catalogue is counted | few, large steps; counting in one place; stop at 900,000 |
| Free plan for the portal's server part: 10 ms of computing per request, 100,000 requests a day | the server checks, points and passes on; it does not calculate. The browser calculates |
| Public repository | no secret, no personal data, no internal address of a weakness |
| Structure of Gold is approved (D55, `docs/model.md`) | the design adds no fifth kind of table |
| No AI in the running platform | rules, lists and scripts |
| One environment | changes are proven in a temporary store before the merge (ADR-10) |

## 3. System Scope and Context

### 3.1 Business context
Publishers give data. The platform collects, cleans, joins and checks it. The owner looks, asks, decides and takes datasets away. Programs ask questions. Readers fetch files.

### 3.2 Technical context

| Neighbour | Direction | How |
| :--- | :--- | :--- |
| 148 declared sources of public publishers | in | HTTPS, files and APIs; route on each source's page in `docs/sources` |
| The owner's own downloads | in | one folder per source in the storage, `01_landing/<source>/manual/<date>/` |
| GitHub | both | code, runs, alerts as issues |
| Cloudflare R2, table catalogue, R2 SQL | both | S3 interface, Iceberg REST, HTTPS |
| Cloudflare Access | in | sign-in of persons, keys of programs |
| Google Drive | out | HTTPS interface of Google; second copy of the original files, in packs; a right that sees only files the program made itself |
| Browser of the owner | out | the portal |
| Readers of published files | out | read-only key |

### 3.3 C4 Level 1: system context

```mermaid
C4Context
  title zohelo-data and its neighbours
  Person(owner, "Owner", "analyst and person responsible")
  Person_Ext(maintainer, "Maintainer", "person or AI that changes the repository")
  System(zd, "zohelo-data", "collects, cleans, joins, checks and offers public data")
  System_Ext(pub, "Publishers", "statistical offices, banks, ministries, registers")
  System_Ext(prog, "Programs and AI of the owner", "ask with a key")
  System_Ext(read, "Readers of published files", "fetch files with a read-only key")
  System_Ext(gh, "GitHub", "code, runs, alerts")
  System_Ext(cf, "Cloudflare", "storage, tables, sign-in, web pages")
  Rel(zd, pub, "asks for new files", "HTTPS")
  Rel(owner, zd, "looks, asks, decides", "browser")
  Rel(prog, zd, "search, describe, get values", "HTTPS, key")
  Rel(read, zd, "reads files", "HTTPS, key")
  Rel(maintainer, gh, "pull requests")
  Rel(gh, zd, "starts every run")
  Rel(zd, cf, "stores and serves")
```

## 4. Solution Strategy

1. **Keep the chain that works.** Original file, table as published, clean table, facts and dimensions. The tools stay: Python, dbt with DuckDB, Iceberg tables, GitHub Actions, one web portal (ADR-16).
2. **Finish the shared parts, then the sources.** The shared way of fetching learns to wait, to ask "changed?" and to go on hold once. Every source then has it (FET-08 to FET-12).
3. **Every run writes down what it did.** One small file per run. The health page, the alerts, the count of days and the monthly report all read these files (ADR-4). Nobody reads logs.
4. **The browser does the work.** The explorer reads the tables of Gold directly and only the part it needs (ADR-1). No database server, no second copy.
5. **One list of everything**, made in every build, for persons, programs and AI (ADR-2).
6. **Nothing replaces good data with bad data.** The new version is written beside the old one, checked, and only then takes its place: files, tables, published sets (ADR-6).
7. **Borders between parts are checked by a script** (ADR-12), so that a simple coder can change one part without knowing the others.

| Quality goal | Reached by |
| :--- | :--- |
| Correct | checks before the exchange, comparison with the publisher, status code on every value, last good version stays |
| Runs by itself | hold and test request per publisher, retry with growing pauses, one alert per cause, an outside clock |
| Cheap | reading files instead of asking the catalogue, changed blocks only, counting in one place |
| Usable without SQL | list of measures in one light file, sensible first table, view kept in the address |
| Easy to change | 18 parts with their own folders, run steps found by name, files up to 500 lines |

## 5. Building Block View

### 5.1 C4 Level 2: containers

```mermaid
C4Container
  title Parts that run or store
  Person(owner, "Owner")
  System_Ext(pub, "Publishers")
  System_Ext(prog, "Programs and AI")
  System_Boundary(gh, "GitHub Actions") {
    Container(pipe, "Pipeline", "Python, run.py", "fetch, load, build, publish; one step per job")
    Container(ops, "Ops", "Python", "clean-up, reports, comparison with publishers")
    Container(check, "Check", "Python, Node", "everything that must hold before a merge")
  }
  System_Boundary(cf, "Cloudflare") {
    Container(clock, "Clock", "Worker", "starts due runs, raises the alarm for silence")
    ContainerDb(land, "Original files", "R2", "01_landing, 05_archive")
    ContainerDb(lake, "Tables", "R2, Iceberg", "bronze, silver, gold_stage, gold, meta")
    ContainerDb(files, "Published files", "R2", "06_published")
    ContainerDb(ctl, "Records and state", "R2, JSON", "_control")
    Container(srv, "Portal server", "Pages Functions", "checks the pass, signs links, passes questions on")
    Container(app, "Portal", "React, DuckDB in the browser", "Health, Explorer, Files, SQL")
    Container(r2sql, "R2 SQL", "service", "answers small questions on tables")
  }
  Rel(clock, pipe, "starts")
  Rel(pipe, pub, "fetches")
  Rel(pipe, land, "stores files")
  Rel(pipe, lake, "writes tables")
  Rel(pipe, files, "publishes")
  Rel(pipe, ctl, "writes one record per run")
  Rel(ops, lake, "cleans")
  Rel(owner, app, "uses")
  Rel(app, srv, "asks")
  Rel(app, lake, "reads parts of files by signed links")
  Rel(srv, ctl, "reads health")
  Rel(srv, files, "reads")
  Rel(prog, srv, "asks with a key")
  Rel(srv, r2sql, "values for programs")
  Rel(r2sql, lake, "reads")
```

### 5.2 C4 Level 3: core

Core parts depend only on core parts. Folders are the main ones; the full list is in `design.json`.

| Part | Does | Main places | New places |
| :--- | :--- | :--- | :--- |
| Source register | entries, schedules, state per source, list of permissions | `ingestion/register`, `ingestion/sources`, `docs/sources` | |
| Fetching and original files | lists, downloads, receipts, hold, robots.txt | `ingestion/to_landing`, `ingestion/common/robots.py`, `latest.py` | in `ingestion/to_landing/patterns`: `http.py` (one way to ask: name, limit, wait, retry), `hold.py` |
| Loading | original file to table as published, archive, proof | `ingestion/to_bronze`, `ingestion/common/bronze_files.py`, `lineage.py`, `retention.py`, `warehouse/entity.py` | |
| Cleaning | clean tables | `warehouse/models/silver`, `warehouse/entity` | |
| Shared dimensions | areas, calendar, units, sex, age, subjects, classifications, organisations, holders of office, mapping of codes | `warehouse/seed_rows`, `warehouse/seeds`, `warehouse/models/gold/poc_dim_*` | `warehouse/models/gold/dimensions` |
| Facts | values, events, registers | `warehouse/observations.py`, `facts.py`, `warehouse/macros`, `warehouse/models/gold` | `warehouse/observations_parts`, `warehouse/models/gold/events`, `.../registers` |
| Data quality | checks, comparison with publishers and between sources, corrections | `warehouse/tests` | `warehouse/quality` |
| Operations | storage access, counting, schedules, builds, records, alerts | `run.py`, `warehouse/build.py`, `changed.py`, `ingestion/common/r2.py`, `scheduler.py`, `.github/workflows` | `ops/runs`, `ops/alerts`, `warehouse/build_parts`, `ops/scheduler_parts` |
| Access, terms and privacy | sign-in check, terms, warnings about weaknesses | `warehouse/seed_rows/licence`, `portal/cloudflare_setup.py` | `portal/worker/src/access`, `ops/access` |

### 5.3 C4 Level 3: modules

A module may use every core part, and the modules named here. No core part may use a module.

| Module | Does | Main places | New places | May also use |
| :--- | :--- | :--- | :--- | :--- |
| Measures and KPIs | definitions, rules for adding up, status by rule | `warehouse/kpi.py`, `semantic.py`, `semantic_models`, `seed_rows/kpi*` | `warehouse/kpi_rules`, `warehouse/kpi_tests`, `models/gold/kpi` | Published data, only the reader of Gold tables in `tables_v1.py` |
| Catalogue and origin | the one list, search, origin, effect of a change | `warehouse/catalog.py` | `warehouse/catalogue`, `warehouse/models/meta`, `portal/app/src/catalogue` | Measures and KPIs, Owner's portal |
| Published data and access | published files, access for programs | `warehouse/publish.py`, `publish_v2.py`, `warehouse/published` | `warehouse/publish_parts`, `portal/worker/src/published`, `.../programs` | Measures and KPIs, Catalogue |
| Owner's portal | frame of all pages, health, files, SQL, shared screen parts | `portal/app`, `portal/worker/src/index.js` | `portal/app/src/shell`, `health`, `sources`, `runs`, `tablepage`, `portal/worker/src/files` | |
| Data explorer | list, table, comparison, export | none | `portal/app/src/explorer`, `warehouse/explorer` | Measures and KPIs, Catalogue, Published data, Owner's portal |
| Topics | headlines, counts, ranks, page | `warehouse/models/gold/topics`, `seeds/topic*.csv` | `portal/app/src/topics`, `warehouse/topic_tests` | Measures and KPIs, Published data, Owner's portal |
| Research kit | dataset, codebook, first published values, analyses | none | `portal/app/src/kit`, `warehouse/kit`, `warehouse/first_values`, `docs/research-kit` | Measures and KPIs, Catalogue, Published data, Owner's portal, Data explorer |
| Storage and cost | clean-up, monthly report, warnings about cost | `ops/orphan_files.py`, `expire_snapshots.py`, `retire_tables.py`, `catalog_maintenance.py`, `platform_inventory.py` | `ops/cost` | |
| Repository and documents | documents, decisions, checks of the repository | `docs`, `ops/repo_check.py`, `.spec-engine` | `ops/checks` | Measures and KPIs |

```mermaid
flowchart TB
  subgraph core["Core"]
    REG[Source register] --> FET[Fetching] --> LOA[Loading] --> CLE[Cleaning] --> DIM[Shared dimensions] --> FAC[Facts]
    QUA[Data quality] -. checks .-> FAC
    OPS[Operations] -. runs all .-> FET
    ACC[Access, terms, privacy]
  end
  FAC --> KPI[Measures and KPIs] --> CAT[Catalogue and origin]
  KPI --> PUB[Published data and access]
  CAT --> PUB
  POR[Owner's portal] --> EXP[Data explorer]
  CAT --> EXP
  EXP --> KIT[Research kit]
  POR --> TOP[Topics]
  KPI --> TOP
  OPS --> STO[Storage and cost]
  DOC[Repository and documents]
```

### 5.4 Borders that today's code crosses

Found by the border check of the framework on all tracked files, 26 Dec 2026. Without three false alarms (section 11) these 23 files are left; each is repaired by the first issue that touches the file, at the latest in the release named here.

| Where | What is wrong | Repair | Release |
| :--- | :--- | :--- | :--- |
| `run.py`, `warehouse/build.py` | the core imports publishing and the catalogue | steps are found by name in the settings and started, not imported (ADR-5) | 1 |
| `ops/tracker.py` | the core imports clean-up and inventory | the shared list of tables moves to Operations | 1 |
| 15 checks in `warehouse/tests` about KPIs and topics | they stood in the folder of a core part | they stay where they are and belong to the two modules by `design.json`; new ones go to `warehouse/kpi_tests` and `warehouse/topic_tests` | done here |
| `warehouse/macros/poc_blocks.sql` | which measures enter Gold is read from the KPI list | read from the list of series left out by a reason (REG-05) | 2 |
| `silver/release_calendars/releases.sql` | the clean table of release dates knows KPIs | the link from release to KPI moves to Measures and KPIs in release 2; the column in the clean table goes after its readers have changed | 4 |
| `warehouse/kpi_rules/shared.py` imports `publish_parts/tables_v1.py` | wrong direction, allowed in `design.json` until the repair | the reader of Gold tables (`gold`, `read_tables` and their waits) moves to `warehouse/kpi_rules`, and publishing takes it from there | 2 |
| `publish.py`, `publish_v2.py` import `ops/repo_check.py` | running code uses a check of the repository | the shared rule moves to Published data | 1 |

### 5.5 Files over 500 lines
29 program files are longer than 500 lines. `warehouse/observations.py` (2,310) and `ops/repo_check.py` (2,345) are divided first, by issues of their own that change no behaviour. Each other one is divided by the
first issue that changes it, or by an issue of its own when nothing else changes it (DOCS-009 checks that the list is empty). Before a list kept as CSV gets many new rows, it is divided the same way (KPI-020, KPI-021). The longest of them: `ops/backlog_sync.py` (1,282) is removed (DOC-08); `FileImporter.tsx` (1,956) loses the import from an internet address (POR-07) and is divided; `DuckUItable.tsx` (1,797), `lakehouseSlice.ts` (1,519),
`to_landing/eurostat/extract.py` (1,228), `publish_v2.py` (1,217), `publish.py` (1,202), `releaseCatalog.ts` (1,005).

### 5.6 Places for new things

A part adds something by a file in its own folder. Nothing central has to be changed.

| What is added | Where | Who finds it |
| :--- | :--- | :--- |
| a step | `steps.yaml` in a folder of the part: name, program, and `when` (hourly to monthly, after a load, after a deploy, a pull request) or `after: <step>` | `run.py`, the clock, the check (OPER-003, OPER-015, OPER-017) |
| a rule that can stop a table | a macro `before_replace__<rule>` in `warehouse/macros/rules/<part>/`; for tables built file by file a function `before_replace` in the rules folder of the part | the build, before a table is exchanged (OPER-014, OPER-030, OPER-035, OPER-037, LOAD-013) |
| any other rule of a part | a Python file with a function `check_pull_request`, `before_replace` or `after_build` | `ops/runs/find_rules.py` finds it by the name of the function (OPER-037) |
| a stored sample of a source | `ops/proof/samples/<source>/`, at most 1 MB, put there by the architect | the temporary store of the check (OPER-001) |
| a list of codes for one new dimension | `warehouse/dimension_lists/<name>.csv`; the model names it as `list_file` | one macro and the fingerprint of the build (OPER-036) |
| a Gold table | the model with `rows_at_most` in the description file beside it | `warehouse/declared.py` (OPER-032) |
| a check before portal pages are served | `_middleware.js` of Access, terms and privacy | the portal server |
| a proof | `ops/proof/<part>`, `portal/app/proof/<part>`, `portal/worker/proof/<part>` | the check of a pull request |
| an address whose speed is measured | `speed.yaml` of the part | the weekly measurement (PORT-016) |

A function `before_replace` gets the name of the table, the new part and the input it was made from. It answers "yes", "yes: <note>" or "no: <reason>", and "yes" for a table that is not its own.

The check of the repository refuses lists and samples outside `warehouse/seeds` and `warehouse/seed_rows` today (`ops/repo_check.py`). Before the first issue starts, the setting up of the line allows `.csv` in `warehouse/clean_rules`, `warehouse/dimension_rules`, `warehouse/dimension_lists`, `warehouse/kpi_rules` and `ops/access`, and `.csv`, `.tsv`, `.zip`, `.gz`, `.xls` and `.xlsx` in `ops/proof/samples`.

Files that a program makes are named in `design.json` under `generated`; nobody edits them by hand.

## 6. Runtime View

### 6.1 A source in its week

```mermaid
sequenceDiagram
  autonumber
  participant K as Clock
  participant R as Run
  participant P as Publisher
  participant S as Original files
  participant T as Tables
  participant C as Records
  K->>R: due now
  R->>C: is the publisher on hold?
  R->>P: what is there? (name, limit, wait as asked)
  P-->>R: list
  R->>P: file, only if changed since the last copy
  alt changed and valid
    R->>S: file and receipt
    R->>T: load beside the old version, check, exchange
    R->>S: move to the Archive
  else not changed
    R->>C: checked, nothing new
  else refused file
    R->>C: reason, the last good version stays
  end
  R->>C: one record: start, end, result, counts, requests
```

### 6.2 A publisher that does not answer

```mermaid
stateDiagram-v2
  [*] --> Normal
  Normal --> Failed: 4 tries without an answer
  Failed --> Normal: next week works
  Failed --> Hold: 3 weeks in a row, one alert for the publisher
  Hold --> Hold: one test request a week
  Hold --> Normal: test works, runs return
  Hold --> Owner: 12 weeks, the owner chooses
  Owner --> Normal: own download works
  Owner --> Parked: no way left
```

### 6.3 Build and publish

```mermaid
sequenceDiagram
  autonumber
  participant B as Build
  participant G as Gold
  participant Q as Checks
  participant L as Catalogue list
  participant F as Published files
  B->>B: which inputs or rules changed?
  loop each changed table or block
    B->>Q: new version: key, range, unit, completeness
    alt passes
      B->>G: exchange
    else stops
      B->>G: last good version stays, marked late, go on with what does not depend on it
    end
  end
  B->>L: one list: sources, tables, columns, KPIs, measures and their files
  B->>F: new files under new names
  B->>F: read back, compare with Gold
  B->>F: last: the list of the set, which readers follow
```

### 6.4 A table in the explorer

```mermaid
sequenceDiagram
  autonumber
  actor O as Owner
  participant A as Portal in the browser
  participant S as Portal server
  participant R as Storage
  O->>A: opens the explorer
  A->>S: list of measures (one light file)
  O->>A: chooses a measure
  A->>S: details of its block: areas, periods, breakdowns, files
  A->>A: first choice: newest 10 periods, Poland and voivodeships
  A->>A: count the cells, above 400,000 stop and advise
  A->>S: links to the files, valid 3 minutes
  S->>S: pass valid? address in the list?
  A->>R: only the needed parts of the files
  A->>O: table, codes explained, credit line
```

### 6.5 A program asks for values

```mermaid
sequenceDiagram
  autonumber
  participant P as Program or AI
  participant S as Portal server
  participant Q as R2 SQL
  P->>S: values of measure X, voivodeships, 2020 to 2025 (key)
  S->>S: key valid? names exist? total allowed? free part left?
  alt something is wrong
    S-->>P: plain sentence, nearest names, or the reason
  else fine
    S->>Q: one prepared question, at most 10,001 rows
    Q-->>S: rows
    S-->>P: up to 10,000 values with unit, period, area, status, date, source, how to get the rest
  end
```

### 6.6 Silence
The clock runs at Cloudflare, not at GitHub. Every 30 minutes it starts what is due and looks at the time of the last record. A run that has not started 24 hours after its time, or a clock that has been silent for
24 hours, raises one alert. The clock is watched by a daily run at GitHub; each side watches the other.

## 7. Deployment View

| Place | What runs there | How it gets there |
| :--- | :--- | :--- |
| Own computer or cloud session | single steps against a temporary store | from the repository |
| GitHub Actions: Pipeline, Ops | everything that changes data | the newest `main` |
| GitHub Actions: Check | checks of a pull request, no production keys | the pull request |
| Cloudflare Pages: portal and its server | web pages and requests | `deploy-portal.yml` after a merge that touches the portal |
| Cloudflare Worker: clock | starts and alarms | step `scheduler_trigger` |

There is one environment, production (owner, 26 Dec 2026). Before a merge, changed tables are built in a temporary store inside the check (ADR-10) and changed pages are opened by a script against sample files.
After a merge a script opens the main pages; when that fails, the last version is put back (ADR-18).

Settings are in files: a source in `ingestion/sources`, limits in `catalog_budget.yaml` and `warehouse/warehouse.yaml`. Secrets are only in GitHub and Cloudflare. The names allowed are listed in `design.json`; a new one is the owner's decision.

**What needs the owner's hand once:** private vulnerability reporting switched on in the settings of the repository; the right to write into Google Drive for the second copy; a reading key for trials; a key for programs, and one more for the check after a deploy (Cloudflare Access, free), the lock against deletion on the Archive (ADR-11), and the read-only key of the table catalogue for the portal server.

## 8. Crosscutting Concepts

### 8.1 Screens and their states

Pictures: [`screens/`](screens). Numbers in them are invented. Same colours, letters and parts as today's portal, in light and dark (USE-06). Four places in the header, search on every page, language PL or EN.

| Screen | Address | Shows and does | Empty | Loading | Error |
| :--- | :--- | :--- | :--- | :--- | :--- |
| [Health](screens/health.png), [on a phone](screens/health-phone.png) | `/` | verdict in the title; what waits for the owner; broken or late with since when and next step; grid of 12 weeks; cost; days without a person | "Everything is all right. Nothing waits for you." | outline of the page, nothing green | state older than 2 hours or unreadable: "not known since …", never good |
| [Source](screens/source.png) | `/source/<name>` | freshness, tables, last 10 runs, refused files, share of series in Gold, terms | "No run yet", "No refused files" | outline | the part that failed says so; the others stay |
| [Cost](screens/cost.png) | `/health/cost` | month against the month before, forecast, causes, our count and theirs | first month: "No earlier month" | outline | "The provider's numbers could not be read", ours stay |
| [Search](screens/search.png) | `/search?q=` | KPIs, measures, tables, columns, sources; filters; number of results | "0 results" and what to try | results appear while typing | "The list could not be loaded", try again |
| [Find a measure](screens/list.png) | `/explorer` | filters, question a KPI answers, unit, areas, years, publisher | "No measure for these filters", button that removes the last one | outline of 5 rows | try again |
| [Table](screens/table.png) | `/explorer/m/<measure>?…` | choice, rows and columns by drag or keys, codes, terms, copy, save | ["This choice has no values"](screens/states.png) and a choice that has | [progress, time left, stop](screens/states.png) | [plain sentence, choice kept, try again, details](screens/states.png); too many cells: how many and what helps |
| [Compare publishers](screens/compare.png) | `/explorer/compare/<kpi>?…` | one series per publisher, difference, definitions | "Only one publisher gives this" | outline | the publisher that failed is named |
| [Topics](screens/topics.png) | `/topics` | rank, growth against usual, headlines, linked KPIs | "No topic is above its usual level" | outline | try again |
| [Save as a dataset](screens/kit.png) | `/explorer/kit?…` | columns, how a finer frequency becomes a coarser one, areas, years, first rows, codebook, citation | "Add a measure" | progress | names the column that failed |
| [Table page](screens/page.png) | `/table/<name>` | one row is, columns, first 100 rows, made from and used for, checks, freshness, reads | "No rows yet" | outline | the part that failed says so |
| Files | `/files/<path>` | tree of all layers, open, download, copy path; as today | "This folder is empty" | outline | try again |
| [SQL](screens/sql.png) | `/sql` | tabs, suggestions, run all or a part, stop, saved queries, save result | "The query returned no rows" | time running, stop | message of the engine in plain words, line marked, details |
| Guide | `/guide` | one short part for each place: what it is for, how the most usual task is done | always the same text | none, the text is part of the page | none |
| Privacy | `/privacy` | which data about the reader is kept, where, how long, how it is deleted | always the same text | none, the text is part of the page | none |
| Refused | any | "You have no access with this account." and a way to change it | | | |

Behaviour that holds everywhere: a state has a word, a shape and a colour; waiting shows after 1 second, progress after 10; every table has a caption, a fixed header and numbers to the right; every drag has a key; the address keeps the choice.

### 8.2 Data model

The model of Gold is in `docs/model.md` (four kinds of tables, D55) and is not repeated here. What the design adds:

**Shared dimensions, new.** One table per classification with code, name in Polish and English, parent, level, version, valid from, valid to; a bridge between versions with the kind of match (exact, broader, narrower, partial). Names come from
`conformed_dimensions` in `ops/gold_shape.yaml`: the new ones are agreed once in FACTS-024. Only exact matches are used in calculations. `dim_organisation`: one row per organisation and period; KRS, REGON, NIP, LEI; which register said so. `dim_person`: holders of office only.

**Areas.** `dim_geography` keeps one row per area as today. `dim_geography_version` has one row per area and version with valid from, valid to and the NUTS version; a table beside it says which region of one version became which in the next (2021, 2024, 2027).
`bridge_geography_neighbour` holds neighbours.

**Codes.** `bridge_classification_match` holds the kinds of match. Codes without a match are counted in `meta.unmatched_code`. The working list `dim_measure` moves to `gold_stage`; code lists and tables that only describe our own tables move to `meta`.

**Events and registers.** The fact tables of votes, laws, tenders and reports with the row definitions already approved in `docs/model.md`; registers as dimensions of their source.

**Tables beside Gold, namespace `meta`** (not Gold, so the rule of four kinds stays):

| Table | One row is | Key | Main columns |
| :--- | :--- | :--- | :--- |
| `catalogue_entry` | one source, table, column, dimension, measure or KPI | `entry_key` | kind, names PL and EN, description, unit, subject, publisher, terms, freshness, state |
| `catalogue_link` | one "is made from" | `from_key`, `to_key` | step |
| `first_published_value` | one value of a main series as it stood for a while | series, period, first seen | value, status, replaced on, original file. Rows are added, never changed except `replaced on`, never deleted |

**Files for the portal**, folder `06_published/portal/v1/`:

| File | Content | Size goal |
| :--- | :--- | :--- |
| `measures.json` | one line per measure for the list and filters | under 1 MB compressed |
| `catalogue.json` | names of everything else for the search | under 1 MB compressed |
| `blocks/<block>.json` | areas, periods, breakdowns that exist, and the data files with their sizes | under 200 KB |

**Records and state**, folder `_control/`, JSON, one thing per file:

| File | Content | Kept |
| :--- | :--- | :--- |
| `runs/<yyyy-mm-dd>/<run>-<step>.json` | source, step, start, end, result, reason, files, rows, requests, version of the code | 2 years |
| `health.json` | state of everything, made from the records | newest |
| `state/<name>.json` | small state of one step, for example `state/late_tables.json`: tables that failed in the last build and all tables made from them | newest |
| `state/holds/<publisher>.json`, `robots/<host>.json` | hold since, last test; copy of robots.txt with its time | while valid |
| `state/refused/<source>.json` | refused files that are still open | until loaded |
| `kpi_checks/<kpi>.json` | comparisons with the publisher | for good |
| `cost/<yyyy-mm>.json` | counts by cause, provider's counts | for good |
| `state/second_copy.json` | what stands in the second copy: number, size, date of the last comparison | newest |

Records are files and not tables, because every write to a table costs several requests to the table catalogue.

**Published files.** Form v1 and v2 stay as they are. Form v3 (ADR-6) adds the list of the set, the quality facts, the credit line and the account of changes. v1 and v2 end at the earliest 90 days after a notice, and only when nobody reads them (CAT-07).

### 8.3 Errors, retries and alerts

| Kind | Example | What happens | Who acts |
| :--- | :--- | :--- | :--- |
| passes by itself | time limit, "too many requests" | 4 tries, growing pauses with a random part, longer when the publisher asks | nobody |
| publisher changed | new column, moved page, another unit | refused, last good version stays, alert with old and new | maintainer |
| publisher gone | no answer in 3 weeks | on hold for the whole publisher | nobody, after 12 weeks the owner |
| our mistake | a model does not build | what does not depend on it goes on | maintainer |
| needs a person | file to download, permission | "Waits for you" with the exact steps | owner |
| the new portal does not answer | 503 after a deploy | the version before is put back, one alert | maintainer |
| many refused sign-ins | more than 10 in a day | one alert with numbers only | owner |
| limit reached | 900,000 requests | everything that uses the catalogue stops, fetching goes on | owner |

The key of an alert is its cause (publisher, table or rule), not the run. An alert is an issue in this repository; it closes itself after the next good run. It ends with a link to its case in `docs/repair.md` (ADR-19). Messages have three parts: what happened, what it means, what to do. They never contain a line of data, a key or an address with a key.

### 8.4 Security and access

- **Persons** sign in through Cloudflare Access. The portal server checks the pass again on every request and every address: signature, who issued it, for which application, how long it is valid, and whether the account is on the list. Anything unclear is refused.
- **Sessions.** When the setting up of the portal finds an account that is no longer on the list, it ends all open sessions of every application that uses the shared sign-in rule (ADR-17).
- **Connections** are encrypted; an address asked without encryption is led to the encrypted one by Cloudflare.
- **Programs** use a key of Cloudflare Access with a policy of its own; the server lets it reach only the three questions.
- **Values** go to the browser by links that are valid for 3 minutes and only for addresses in the list of the current build.
- **Input** from the address bar and from programs is compared with lists of known names; a question to R2 SQL is built from prepared text, never from the text of the caller.
- **Rights.** Each run gets only the keys of its step. Checks of pull requests get no production key; trials from a branch get one that only reads files (ADR-21). The portal server has read-only keys.
- **Terms.** Each block carries `terms: settled | open | restricted`. The setting `PUBLIC_MODE` makes the server refuse everything that is not settled; off today, because the explorer is private.
- **Licences** of everything that reaches the reader stand in `/licences.txt`, made by `ops/access/licences.py`.
- **Privacy.** `docs/privacy.md` says what is kept about persons, what to do when a person asks and when data or a key got out. Fields about private persons are removed before a file is stored; the count of reads holds the kind of reader and the table, nothing about the person.

### 8.5 Language and accessibility
All words of a screen are in two files, `pl` and `en`, one pair per module. Names of measures, areas and breakdowns come from the tables. WCAG 2.2 AA is checked by script on every screen in all its states.

### 8.6 How a part is proven
See section 4 of the specification. Loading, cleaning, facts and dimensions: built from small stored samples in the temporary store, exact values compared. Portal: a browser script with sample files for full, empty, waiting, failed and too large.

## 9. Architecture Decisions (ADRs)

The architect decided these; the owner can overrule any of them. Accepted ones are entered in `docs/decisions.md` by the issue that builds them.

### ADR-1 The explorer reads the tables of Gold directly
- **Context.** Gold holds about 8,000 million values. A copy for the explorer would cost storage and time in every build.
- **Decision.** The browser reads the data files of Gold with DuckDB and fetches only the needed parts. The files are already sorted by breakdown, measure and area, in groups of 100,000 rows, one file per block.
- **Evidence.** Measured on 26 Dec 2026 with made-up data in exactly that order: 18 million values, 53 MB. One measure with 60,000 cells needed 8 requests and 0.4 MB; 360,000 cells needed 27 requests and 0.4 MB. Local computer, not a browser over the internet.
- **Consequences.** No second copy, always the same numbers as Gold. The files get new names when a block changes, so the list of files is made in the same build and old files stay for at least 48 hours. A choice across thousands of breakdowns needs many parts and may be slow.
- **If it fails** (PER-02 missed with real data): small files per measure, written only for changed blocks.

### ADR-2 One list, written as light files and as a table
- **Decision.** The build writes `catalogue_entry` and `catalogue_link` once, and from them the files for the browser. The search runs in the browser, in memory.
- **Why.** The first page must appear within 2 seconds, before the database part of the browser (several MB) has arrived. A search server would cost money.
- **Consequence.** The list must stay under about 1 MB compressed. Series are not in it, only measures.

### ADR-3 Programs get values through R2 SQL
- **Context.** The free plan allows 10 ms of computing per request. Reading 10,000 values from a file took about 60 ms in a trial, so the server cannot do it.
- **Decision.** The server checks the question and passes it to R2 SQL, Cloudflare's own service for these tables.
- **Cost.** 10 GB read a month are free, then 0.0025 USD per GB; at least 10 MB per question (Cloudflare, 3 Aug 2026). The server counts and stops at 9 GB. That is about 900 questions a month.
- **Other ways looked at.** The paid plan of Cloudflare, 5 USD a month: the owner's decision, not needed now. A program on the owner's computer: does not help an AI assistant on the web.
- **Not proven.** Speed (PER-03), and how many catalogue requests one question causes. Both are measured by the first issue of this feature.

### ADR-4 One record per run, as a file
- **Decision.** The last step of every job writes its record, also when the job failed or was stopped. The scheduler, which runs every 30 minutes anyway, makes `health.json` from them.
- **Why.** Health, alerts, the 14 days, the time from release to value and the monthly report need the same facts. Today they exist only in the logs and notes of each run at GitHub, which are not kept for good.
- **Rule that changes.** `AGENTS.md` says: no control or run-record folders in R2. The owner allowed one exception on 22 Dec 2026 (D56, the counter of requests). This decision makes `_control/` the one allowed place
  for the files listed in 8.2, and nothing else. State of the data itself stays in receipts and tables.
- **Consequence.** The health page is up to 30 minutes old, and says so.

### ADR-5 Steps are found by name
- **Decision.** Each step names its program in the settings (`stage.verb: module:function`). `run.py` and the build start it by that name and import nothing of a module. The same holds for rules that stop a table and for steps after another step (5.6).
- **Why.** The core must not depend on modules. A new step no longer touches `run.py`.
- **Consequence.** A wrong name shows only when it is started, so the check starts every step once in dry mode.

### ADR-6 A published set is complete or not there
- **Decision.** Form v3: every file has a name made from its content; the file that lists the set is written last. The set before stays for 24 hours. v1 and v2 continue unchanged.
- **Why.** Today a reader can see half of the old and half of the new run.
- **Consequence.** Files that did not change are not written again. A weekly clean-up removes files that no set names.

### ADR-7 First published values in one small table outside Gold
- **Decision.** `meta.first_published_value`, about 50 series, filled at every load of those series, earlier values from the Archive.
- **Why.** The owner decided against a history of all values; this is the only exception of the specification (KIT-06). It must exist before anything is deleted from the Archive (STO-02).
- **Consequence.** It is marked as stored data: every change waits for the owner.

### ADR-8 The portal finds its pages
- **Decision.** Each page folder has a `page.tsx` that states address, name and place in the menu. The frame collects them when the portal is built. Shared screen parts stay in `components/ui`.
- **Why.** Explorer, topics, kit and catalogue are modules of their own; the portal must not know them by name.

### ADR-9 Excel files with `write-excel-file`
- **Decision.** `exceljs` is replaced: a part inside it (`unzipper`) has a known weakness of level high, there is no newer version that fixes it, and its last release is from 2024 or earlier (`npm audit`, 26 Dec 2026). `write-excel-file` 4.1 has the MIT licence, was updated in December 2026, and had no known weakness on 26 Dec 2026.
- **Consequence.** It writes only, it does not read. The portal does not need to read Excel files after POR-07.

### ADR-10 A temporary store proves data changes before the merge
- **Decision.** The check starts a small store inside its own job, loads stored samples, builds the changed tables and compares exact values. No production key.
- **Evidence.** A trial of the framework did this for one source (NBP interest rates) from file to clean table.
- **Not covered yet.** Tables made by Python, Gold, the loaders that work block by block. The first issues of Operations add them one by one.
- **Limit.** Samples are at most 1 MB per source and contain no personal data.

### ADR-11 The storage refuses to delete young originals
- **Decision.** A lock of 90 days on `05_archive/`, a setting of R2 that also stops our own programs. Receipts and first published values are locked without end.
- **Consequence.** A wrong file stays for 90 days as well. Our steps that move files to the Archive never overwrite, so they are not affected.

### ADR-12 Eighteen parts, each with its own files
- **Decision.** Every file belongs to exactly one part (`design.json`); a script refuses an import that the design does not allow. New Gold models go into folders per part.
- **Why.** An issue names its part, and a coder can change only files of that part.
- **Consequence.** The old mixed folder `warehouse/models/gold` is listed file by file until its models are renamed (FAC-11).

### ADR-13 Reads are counted without persons
- **Decision.** The portal server counts reads per table and kind of reader with Cloudflare Analytics Engine (free up to 100,000 a day). Once a day the counts go into `_control`.
- **Why.** CAT-07 needs 90 days of counts; writing a file per read would be wasteful.

### ADR-14 The alarm for silence sits outside GitHub
- **Decision.** The clock at Cloudflare checks the last records and opens the alert itself.
- **Why.** When GitHub starts nothing, nothing at GitHub can say so.

### ADR-15 Numbers are never adjusted silently
- **Decision.** The published number and the number in the common unit are two columns. A suspicious value gets a mark, it is not removed (QUA-02).
- **Why.** The first quality goal: every number can be followed to the publisher.

### ADR-16 The tools stay
- **Decision.** Python, dbt with DuckDB, Iceberg on R2, GitHub Actions, React with DuckDB in the browser. No new orchestrator, no database server, no search server.
- **Why.** The first full build without an error was on 26 Dec 2026, on this stack. No requirement needs another one. Everything stored is in open formats, so one part can be exchanged later (FLX-01).

### ADR-17 Sessions and the record of sign-ins stay with Cloudflare Access
- **Decision.** The sign-in rule "zohelo portal sign-in" is shared by our portals. Whichever deploy takes an account off it calls "revoke_tokens" for every application that uses the rule. Once a day a script reads the record ("access_requests") for this portal, counts, and prints numbers only.
- **Why.** The portal server refuses an account that is not on its list (8.4), but the other portals learn of the removal only from the shared rule. All readers sign in once more; that is one code by mail. The record holds accounts, so it is not copied into a public repository.
- **Not proven.** Whether the deploy key may read the record ("Access: Audit Logs Read"), and whether attempts of accounts that are not on the list are in it.

### ADR-18 The version before is put back by Cloudflare Pages and by the list of the set
- **Decision.** After a deploy to production a script asks the portal, once in front of the sign-in and once through it with a key for programs. When it does not answer three times, or answers without sign-in, the script calls "rollback" for the newest good deployment before. The same script is started by hand from the workflow. For published files the list of the set before is kept beside the new one for 24 hours; putting it back exchanges only the list.
- **Why.** Both keep what is needed already; nothing is built again, so it takes seconds.
- **Limit.** A version put back has the list of accounts of its own time. The sign-in in front of it has the newest one, so an account that was taken off stays outside.

### ADR-19 The running of the platform is written down once
- **Decision.** The new file `docs/repair.md`, "When something is wrong", has one heading per case; `docs/operating.md` stays the description of normal work. The two step lists in `ops/README.md` (clock, change of keys) move there. `ops/alerts/guide.yaml` names the case of each kind of alert; the check refuses a kind without a case and a case without a heading.
- **Why.** Steps that nobody finds at the right moment do not help.

### ADR-20 A second copy of the original files in Google Drive
- **Decision.** Once a week `ops/cost/second_copy.py` packs what is new, files and receipts, into tar files of at most 1 GB and sends them with an index of what lies where. What stands in an index is not sent again, also not after a move to the Archive. `ops/cost/drive.py` is the one place that talks to Google Drive. The copy holds at most 400 GB and leaves at least 500 GB of the plan free.
- **Why.** Tables can be made again from original files (OPS-10); older versions of files cannot be fetched again. The owner chose Google Drive on 28 December 2026, because its plan is paid anyway. Packs, because the storage holds 211,607 mostly small files (125 GB, counted that day) and Drive takes about two files a second (rclone.org/drive, read that day). At most 750 GB a day may be sent, far more than needed.
- **The key.** The owner allows a program of their own once, with the right `drive.file`: it sees only files that it made itself. The program has to be published in the Google settings, because a right given to a program "in testing" ends after 7 days. The right also ends when it is not used for six months or when the owner takes it back; then one alert says so.
- **Limits.** This right could also delete the copy; the program has no way to do it, and the bin of Drive keeps files for 30 days. When the plan ends, nothing more can be sent. Who loses the Google account loses the copy, but not the original files.
- **Rejected.** Backblaze B2: about 0.80 USD a month and its own account. A second bucket at Cloudflare: it does not help when the account is lost.

### ADR-21 A trial reads files and writes into a temporary store
- **Decision.** The job for trials in `dev.yml` gets a key of its own that only reads the files of the storage, no key of the table catalogue and none that writes. The reading key of the portal is not used, because it must not open the original files. What a trial builds goes into the temporary store of ADR-10. A change of real data that is needed once is a task in `ops` on `main`.
- **Why.** Rules alone were not enough: in October 2026 a trial from a branch wrote over the production catalogue (#2106).
- **Preview of the portal.** Setting up for a branch writes only the settings of previews.

## 10. Quality Requirements

| Scenario | Measure | Requirement |
| :--- | :--- | :--- |
| The owner opens Health on a phone in the morning | 95 of 100 times within 2 s; verdict readable without scrolling | PER-01, USE-02 |
| The owner opens a measure with 10,000 cells | within 3 s | PER-02 |
| The owner asks for 1.2 million cells | nothing is loaded, advice at once | EXP-08 |
| A publisher sends a broken file | last good values stay, one alert, all other sources go on | LOA-06, QUA-08 |
| GitHub starts nothing for a day | one alert within 24 hours | OPS-02 |
| A pass made for another application is used | refused, on every address | SEC-01 |
| All sources run for a month | at most 600,000 catalogue requests | PER-05 |
| All tables are lost | newest state back within 7 days | REL-02 |
| A coder changes one source | no file of another part changes | MNT-01 |

## 11. Risks and Technical Debt

| Risk | Sign | Answer |
| :--- | :--- | :--- |
| Explorer too slow with real tables | first explorer issue misses PER-02 | small files per measure (ADR-1) |
| Price or limits of R2 SQL change | monthly report | questions for programs stop, everything else is unaffected |
| List of measures too large | over 1 MB compressed | split by subject, KPIs first |
| Lists of files and tables do not match after a build that stopped | a file of the list is missing | list is written after the tables; the portal asks once for the newer list |
| NUTS 2027 arrives before the mapping | unknown codes in the report | DIM-03 stands before the first such data in the backlog |
| Samples for the temporary store miss a real case | failure in production after a green check | the failing file becomes a sample |
| Border check finds a false crossing | issue refused without reason | reported to the framework; three such cases are known (tables and lists with the same name) |

Debt taken on purpose: the prefix `poc_` in names of program files (the tables have none); two old forms of published files beside the new one; one provider.

## 12. Glossary
The words of 1.9 of the specification apply. In addition:

| Word | Meaning |
| :--- | :--- |
| Block | one dataset of a source as it is built and exchanged in Gold; one file per fact table |
| Control folder | `_control` in the storage: records and state as small files |
| Set | all published files of one run |
| Hold | planned pause for a whole publisher |
| Part | one of the 9 core parts or 9 modules |
| R2 SQL | Cloudflare's service that answers SQL questions on Iceberg tables |
| Signed link | an address that opens one file for a few minutes |
| Temporary store | storage and table catalogue that exist only during a check |
