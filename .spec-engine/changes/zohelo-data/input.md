# Input: review of zohelo-data

Reviewed 26 Dec 2026 at commit 446cd485. Step 1 of `LIFECYCLE.md` for an existing product: this review takes the place
of the brief. It says what the product is for, what it holds, what it does today, what was wished for, decided,
rejected and found broken. It writes no requirement and proposes nothing. zohelo-data is described on its own; what
other products read from it is not an input (owner, 26 Dec 2026).

**What was read.** All 4,034 files by script and all 28 areas in the behaviour record ([brownfield](../../brownfield/)). The titles of
all 2,640 issues (2,429 closed) and 1,255 pull requests. The text of the open issues, of the roadmap,
product, decision and owner-request issues; from the text of all others, the lines that state a wish, a limit, a decision or
unfinished work, picked by script. About 1,150 closed issues are copies of the same onboarding steps, one set per
source; they were counted, not read one by one. Deleted documents were read from the git history. The owner's vision and
direction papers (14 Oct to 8 Dec 2026) are kept outside the repository; they are named below as "vision", "principles"
and "direction".

## 1. The product in one paragraph

zohelo-data collects public data broadly, about Poland first and then the EU and the world, keeps the original
files, and brings all sources together through the same areas, dates, subjects and organisations. The point is to find
patterns across data that does not obviously match, and to answer questions nobody asked yet. It is not a set of extracts
for one question. Integration matters more than the number of sources. It runs by itself on schedules, without AI, on free tools, and a
person can read and change what it does in plain files.

## 2. Who it is for and which problem it solves

| Who | What they need | Where it is said |
| :--- | :--- | :--- |
| The owner, a data analyst | one place with integrated data, SQL over every layer, the state of every source, a dataset for a question in minutes | vision, direction, #19, #841, #1081 |
| The owner as the person responsible | to run and adjust it without a programmer: settings in readable files, runs without AI, alerts, few decisions at a time | vision, `docs/quality.md` 1 |
| A researcher or analyst from outside, later | one list of measures across sources with their breakdowns, a table for any selection, export, credit and licence, fixed addresses | owner, 26 Oct (kept with #924), design study of 27 Oct |
| AI assistants and other programs | descriptions of the data first, then values: search, describe, get values; read only | direction |
| Whoever continues the work | small set of tools, general to detailed documents, runbooks | vision, `docs/quality.md` 1 |

The problem: public data is spread over hundreds of publishers, with different codes, units, periods and terms.
Combining two of them takes days, and the result cannot be repeated.

## 3. What the repository holds

- .claude | descriptions of 11 AI roles (researcher, builder, reviewers) used by earlier sessions
- .github/ISSUE_TEMPLATE | the owner's request forms: problem, request, comment
- .github/SECURITY.md | how to report a security problem
- .github/actions | shared steps of a pipeline job
- .github/backlog | the generated backlog: areas, epics, stages per source, assets
- .github/dependabot.yml | weekly update proposals for packages
- .github/workflows | six workflows: pipeline, ops, dev trials, portal deploy, branch cleanup, batch labels
- .gitattributes | file handling settings
- .gitignore | files kept out of the repository
- .gitleaks.toml | exceptions of the scan for secrets
- .node-version | Node version of the portal
- .python-version | Python version of the platform
- .spec-engine/audit | scripts that counted files, tables and issues for the behaviour record
- .spec-engine/backlog | verdict on every open issue, open questions, 29 draft tickets of 23 Dec
- .spec-engine/brownfield | what each module does today, with evidence, mandatory elements the owner confirmed, gaps
- AGENTS.md | working rules, mandate, what needs the owner
- CLAUDE.md | points to AGENTS.md
- README.md | the platform on one page
- docs/architecture.md | stages and layers
- docs/architecture | the architect's view: current state, target, gaps
- docs/backlog.md | rules of the generated backlog
- docs/decisions.md | 59 owner decisions (up to O61) and 56 architect decisions (up to D58)
- docs/domains | expert notes on economy, finance, labour, population, business: key figures, traps, missing figures
- docs/flow.md | how work moved between sessions
- docs/gold-coverage.md | rule that every loaded series reaches Gold, and how
- docs/gold-poc.md | first trial of the dimensional model (26 Oct)
- docs/landing.md | rules for original files and the choice of a route
- docs/model.md | the dimensional model: table types, names, keys, bus matrix
- docs/operating.md | activities, schedules, runs, recovery
- docs/playbook.md | how to add a source, stage by stage
- docs/published.md | the agreed form of the published files, versions 1 and 2
- docs/quality.md | quality rules and which of them a script checks
- docs/source-registration.md | adding a source touches only that source's files
- docs/sources.md | how routes to data were found, statuses of the register
- docs/sources | the route, limits and traps of each of 148 sources
- docs/standards | standards per role from the time of the AI team
- docs/team.md | the retired AI team
- docs/topics.md | hot topics in the news beside the data
- ingestion/__init__.py | package marker
- ingestion/common | storage client, receipts, shared downloader, robots check, load helpers, schedule
- ingestion/register | 218 candidate sources, one file each: terms, route, status, reason when parked
- ingestion/sources | 148 source settings: route, schedule, refresh, retention, activities
- ingestion/to_landing | code that fetches original files, 97 entries, the rest use the shared pattern
- ingestion/to_bronze | code that loads files into tables as published
- ops | standing tools: tracker, alerts, cleanup, credentials, restore, repository check, scheduler clock
- portal/__init__.py | package marker
- portal/app | the portal in the browser: files, SQL, saved queries, table catalogue
- portal/worker | read-only service behind the portal
- portal/cloudflare_setup.py | sets up sign-in and hosting
- portal/portal.yaml | the portal's activities
- portal/publish_index.py | builds the list of files the portal shows
- pyproject.toml | settings of the code checkers
- requirements.in | Python packages asked for
- requirements.txt | Python packages, exact versions with checksums
- run.py | the one entry point: plans a run and runs one activity
- warehouse/.gitignore | files kept out of the repository
- warehouse/README.md | the warehouse on one page
- warehouse/__init__.py | package marker
- warehouse/build.py | builds models in the right order, only what changed
- warehouse/build_queue.py | lets one waiting build cover several runs
- warehouse/catalog.py | list of tables, columns, tests and origin
- warehouse/changed.py | finds what changed since the last build
- warehouse/dbt_http_log.py | counts requests to the table catalogue
- warehouse/dbt_project.yml | settings of the models
- warehouse/declared.py | reads which tables a source declares
- warehouse/entity.py | runs the per-dataset loads into Silver
- warehouse/entity | per-dataset loads of large sources
- warehouse/facts.py | loads curated series into subject facts
- warehouse/kpi.py | computes KPI values from facts for publishing
- warehouse/macros | shared SQL pieces, one file per source where it needs its own
- warehouse/models | 930 files: Silver, Gold stages, facts, dimensions, topics, descriptions
- warehouse/observations.py | writes every loaded series of a source into subject facts
- warehouse/profiles.yml | connection settings
- warehouse/publish.py | writes the published files, version 1
- warehouse/publish_v2.py | writes the published files, version 2
- warehouse/published | schemas and examples of the published files
- warehouse/seed_rows.py | builds shared lists from one file per source
- warehouse/seed_rows | lists: units, licences, KPIs, measure names, subjects, age and sex mapping
- warehouse/seeds | lists: domains, subject areas, periods, regions, topics and their words
- warehouse/semantic.py | generates measure definitions
- warehouse/semantic_models | measure and KPI definitions
- warehouse/tests | 280 data tests
- warehouse/warehouse.yaml | row limits, activities, build settings, topic weights

## 4. What it does today

1. **Register.** 218 candidates in ten families: 172 approved, 46 parked with a reason (paid data, permission needed,
   blocked). Twelve subject domains.
2. **Fetch.** 148 sources are declared. Each looks for news at its publisher, downloads, checks, and keeps the exact
   file with a receipt. Files are never overwritten; loaded ones move to the Archive.
3. **Load and clean.** Bronze holds the data as published, Silver one clean table per kind of data. Only the newest version is kept in
   tables; history is in the Archive.
4. **Model.** Gold is a dimensional model: one fact table per subject and frequency, shared dimensions, own dimensions of a
   source. The move from the older shape is under way: events, organisations and registers still have the old tables.
5. **Measures.** 306 KPIs are defined, 7 have status published. Polish and English names exist for part of the measures.
6. **Publish.** After a build, small files are written: catalogue, newest values, series, borders of areas, list of changes, calendar, release
   notes by rule. Terms of use decide what may go out.
7. **Portal.** One person signs in at data.zohelo.com, browses files and tables, runs SQL in the browser, exports results and saves
   queries. No page for a source, a run or a KPI.
8. **Topics.** Headlines, article counts and Wikipedia views are ranked per day to year and linked to KPIs. Internal only.
9. **Run.** An outside clock starts due runs; each source runs at most weekly. A failure opens an issue. A guard stops
   work that asks the table catalogue too often, because that is billed.
10. **Dev.** One set of data only: production is also the place to test.

## 5. Goals, ideas and wishes found

State: **built**, **part**, **not built**, **changed** (a later decision replaced it).

| No. | Wish or goal | Where | State |
| :--- | :--- | :--- | :--- |
| W1 | Collect broadly: every source in the register that is not parked goes through all layers | vision, O36, #3661 | part |
| W2 | Every indicator from every source that publishes it, to compare sources side by side | O31, #2592 | part |
| W3 | Every loaded series of every source in Gold, all areas; Poland and its regions first | O43 | part |
| W4 | The finest detail a publisher gives: gmina, month, age, sex | vision, `docs/gold-coverage.md` | part |
| W5 | Common dimensions as the heart of the platform: area, time, subject, organisation | vision, #1087 | part |
| W6 | Areas matched by official codes and valid over time, with changes of borders | #1201, dimension research of 13 Oct | part |
| W7 | Shared lists for economic activity, products, education, occupation, disease, government function | bus matrix in `docs/model.md`, #3649 | not built |
| W8 | One subject tree with 12 domains, each publisher's own themes mapped to it | #1100, `warehouse/seeds/domain.csv` | part |
| W9 | Organisations known by their official number across registers, notices and reports | #1197, #324, `docs/model.md` | not built |
| W10 | Votes, laws, tenders and company reports as events, not only counts | `docs/model.md` phase P5 | not built |
| W11 | Classic dimensional modelling throughout; no table per KPI | O53 to O60 | part |
| W12 | One indicator, one definition, one frequency | #2184, #2209 | part |
| W13 | Measures know how they may be added up; a wrong total is impossible | #2509, `docs/quality.md` | part |
| W14 | The measure layer is the main way to share data | owner, 26 Oct (#924), O55 | part |
| W15 | Key figures an expert expects: consumer prices by GUS, core inflation, quarterly GDP, reference and real interest rate, deficit and debt, real wages, registered unemployment, fertility, life expectancy by sex | `docs/domains`, #2074 | part |
| W16 | Monthly activity figures: industry, construction, retail, business climate | #2074 | part |
| W17 | Names of measures in Polish and English, in plain words, with the publisher's number of decimals | O47, #2074 | part |
| W18 | A catalogue of dimensions, KPIs and tables, with origin in both directions: KPI, tables, source, process | `AGENTS.md` mandate, #1081, #1123 | part |
| W19 | One view of what is ready per source and layer, and what is broken | #833, #834 | built, on an issue |
| W20 | A page per source: summary, tables, rows, last write, freshness, last run | #1081, nine open deliverables | not built |
| W21 | A page of runs without reading logs | #1124 | not built |
| W22 | SQL over all layers in the browser, a folder is one table | #19, #29, #841 | built |
| W23 | A data explorer: pick any measure, see its breakdowns, build a table | owner, 26 Oct (#924) | not built |
| W24 | A public data portal in the manner of the statistical offices: one list of measures from all sources, table, export to Excel and CSV; the owner placed the charts in a separate product | owner, 26 Oct (#924) | not built |
| W25 | Copy a table straight into Excel, decimal commas included | principles | not built |
| W26 | Access for programs and AI assistants: search, describe, get values | direction, design study of 27 Oct | not built |
| W27 | Research kit: any KPIs, areas and years in one file with units, sources, licences, codebook and citation, in under five minutes | direction M5, #2731 | not built |
| W28 | Which areas are neighbours, for spatial analysis | #2739 | part: table yes, file no |
| W29 | Keep the first published value of about 50 main series, because revisions cannot be recovered later | #2731, O43 | not built |
| W30 | A starter notebook and a list of papers and datasets | direction M5 | not built |
| W31 | Ready analyses that answer one question each: trend, season, forecast, do two series move together, do regions converge | analysis design of 10 Nov | not built here |
| W32 | First theme: what explains the differences between regions in Poland and the EU | vision | not started |
| W33 | Hot topics per day, week, month, quarter, year, each beside the KPIs that measure it; review by the owner after two weeks | O32, #2597 | built, not reviewed |
| W34 | A calendar of releases, and runs that follow it | #1070 | calendar built; runs changed by O46 |
| W35 | Notice that a publisher stopped updating a dataset or replaced it | #2074 (3 Nov), #2567 | part |
| W36 | An independent comparison of our values with the publisher's page | #1076, #1109 | not built |
| W37 | Runs without daily attention, 14 days green in a row | direction M1, #842 | not reached |
| W38 | Lowest cost: free tiers, no wasted requests, a hard stop, a monthly report of use | #822, #3697, #1080, D58 | part |
| W39 | Any provider can be replaced | vision | part: open file formats, one storage client |
| W40 | Repair from original files, practised | #837, `docs/operating.md` | part: tool exists |
| W41 | Hard sources get another route: official bulk file, researched bulk file, API, the owner's own download | O44, D43 | built |
| W42 | Permission letters and approvals in one session with the owner | O44, register review of 30 Nov | not done |
| W43 | The owner reports problems and wishes in simple forms and gets an answer in plain words | #837 | form built |
| W44 | Two layers: readable settings the owner can maintain, code only AI changes | vision, `docs/quality.md` 1 | built |
| W45 | Adding a source touches only that source's files | D34, #3408 | built |
| W46 | Each fact is written in one place | owner, 22 Dec, #3708 | part |
| W47 | Sample company data (sales, finance, staff, supply) in a separate warehouse for practice | #1085, #1195, #1196 | not built |
| W48 | Later: ready datasets and access for other people | vision | not built |
| W49 | Shared statistical maps: borders of areas as light files | #2126, #2366 | built |
| W50 | An account of every change of published numbers | #1084, `docs/published.md` | part |

## 6. Rules and limits already decided

| Rule | Where |
| :--- | :--- |
| Free tools first; anything paid is the owner's decision | `AGENTS.md` |
| Tables keep only the newest version; older versions stay in the Archive | #822, #845 |
| Scheduled runs load only what changed; a full reload is a separate, announced run | #822 |
| At most one scheduled run per source per week until the product is in real use | O46 |
| At 900,000 catalogue requests in a billing month, loading and builds stop; one full build a day at most | D56, D58 |
| Bots are not disguised: no way around robots.txt, bot protection or certificates | O44, #3716 |
| A source is not dropped for a technical reason; the owner is asked with an exact question | O44 |
| Values keep the publisher's unit; missing is never zero; forecasts are not observations | D33, `docs/gold-coverage.md` |
| Without clear terms data stays internal; terms are recorded in one list | O37, #3708 |
| News: headline and link only | O33 |
| Of natural persons only holders of public office | O59 |
| What is ready in Gold and defined as a measure needs no extra decision to be shown | O37 |
| Mandatory elements for sources, files, tables, KPIs, operations, portal and documents, for old and new alike | `.spec-engine/brownfield/mandatory-elements.md` |
| Behaviour is specified and approved first, then built without the owner | `AGENTS.md`, 22 Dec |
| Deleting data for good needs the owner | `AGENTS.md` |
| No second environment now: production is also the test place | owner, 26 Dec |

## 7. Tried, replaced or rejected

| What | Outcome |
| :--- | :--- |
| Google Drive as storage, file releases with pointers (Aug to Oct) | replaced by R2 and Iceberg tables; must not return |
| History inside the tables | rejected on 16 Oct: cost, no use |
| One metrics table per KPI, 179 of them | removed in December, KPIs became measures |
| Breakdowns kept as text in one JSON column | replaced by dimensions |
| Every source daily, runs started by a push | rejected: cost, noise |
| Market prices from paid services | removed (O3); free sources of central banks instead |
| Matching areas by name | being replaced by codes |
| Charts, profiles and connections to other databases in the portal | removed on 22 Dec: the portal keeps files, SQL, saved queries (#3751) |
| Notebook, AI chat and shared editing inside the portal | removed in October |
| A team of scheduled AI members with sprints | ended on 10 Nov (O26) |
| Hundreds of generated issues for work not started | stopped (O45, O61) |

W20, W21, W23 and W24 are older than the decision of 22 Dec that the portal keeps files, SQL and saved queries. That decision was about
extras inherited from a borrowed program, not about these wishes. The two do not say together what the portal should be.

## 8. What broke, and what keeps breaking

| Pattern | Examples |
| :--- | :--- |
| The publisher changes a file, a name or an address | #3566, #3654, #3673 |
| The publisher refuses automatic readers or is unreachable from the runners | #3626, #3771, #3773, #3789 |
| Everything is green, but the data is ten months old | #2567 |
| Two meanings under one KPI, or a wrong unit label | #2148, #2184, #2209, #2449 |
| One failing test or source stops the whole build | #3196, #3391, #3591, #3875 |
| The catalogue answers "too many requests" | #2789, #3774 |
| A newer version that cannot be loaded removes the last good one | `.spec-engine/backlog/tickets/zohelo-data-latest-only-keeps-last-good-version.md` |
| The clock starts the same run again and again, or raises a false alarm | #3810, #3883 |
| One cause opens dozens of alerts and nobody closes them | 104 open alert issues on 23 Dec |
| Rows loaded twice | #803 |
| A cost that nobody watched stopped the platform for eleven days | #3697 |

## 9. Open issues

What each one says; the note after the colon is the check against the code of 23 Dec
([issue audit](../../backlog/issue-audit.md)).

### Work (98)

- #316 | Eurostat [GL-001]: Source container: 14 days of green scheduled runs not shown
- #317 | GUS BDL [PLS-001]: Source container: 14 days of green scheduled runs not shown
- #318 | GUS DBW [PLS-002]: Source container: 14 days of green scheduled runs not shown
- #319 | NBP [PLG-001]: Source container: 14 days of green scheduled runs not shown
- #320 | World Bank WDI [GL-005]: Source container: 14 days of green scheduled runs not shown
- #321 | GUS TERYT [PLS-007]: Source container: 14 days of green scheduled runs not shown
- #322 | GUGiK PRG [PL-ENV-001]: Source container: 14 days of green scheduled runs not shown
- #323 | GLEIF [CD-015]: Source container: 14 days of green scheduled runs not shown
- #324 | MF VAT white list [PLG-011]: Source container: 14 days of green scheduled runs not shown
- #1046 | Sources · A International statistics: standing container for its register family
- #1047 | Sources · B Polish official statistics: standing container for its register family
- #1050 | Sources · C Central banks & supervisors: standing container for its register family
- #1051 | Sources · D Public finance & procurement: standing container for its register family
- #1052 | Sources · E Registers & reference data: standing container for its register family
- #1053 | Sources · F Law, politics & justice: standing container for its register family
- #1054 | Sources · G Environment, energy & geospatial: standing container for its register family
- #1055 | Sources · H Transport & mobility: standing container for its register family
- #1056 | Sources · I Markets & corporate disclosures: standing container for its register family
- #1057 | Sources · J Platforms, media & knowledge: standing container for its register family
- #1058 | Sources · K Demo & training data: container; family K has no register entry (Q8)
- #1059 | Platform · Ingestion framework: framework area; shared pattern used by 67 of 148 sources
- #1060 | Platform · Warehouse: Area container for the warehouse
- #1061 | Platform · Metadata & semantic: Area container for metadata and semantic
- #1062 | Platform · Published layer: Area container for the published layer
- #1063 | Platform · Data portal: Area container
- #1064 | Platform · Operations & quality: Area container
- #1065 | Platform · Backlog engine: Area container
- #1070 | Release-aware scheduling: Container: release_calendar.csv holds only NBP releases, so not done
- #1071 | Metadata catalogue v1: Catalogue seeds exist and dimensions/domain.yaml is gone; the only open target (40 published KPIs) follows from 3733
- #1072 | Generated semantic manifest: Done: publish writes v1/manifest.json from catalog.manifest_object; zohelo-bi no longer serves its own manifest or metric routes (apps/portal/server/published.test.ts)
- #1076 | Silver and Gold data-quality audit: Epic: no audit record comparing published values with publishers (Q8)
- #1078 | Repo hygiene and security baseline: Container: open through #1117 and #1566
- #1080 | Usage and quota monitoring: Container for #1121
- #1081 | Catalogue, lineage and runs pages: Epic: portal has a catalog panel but no lineage or runs pages; whether still wanted is Q7
- #1082 | Design shell adoption: Container for #1125
- #1084 | Published layer v1: Published layer built; _portal_catalog writer and worker fallback still in code (ticket zohelo-data-retire-portal-catalog)
- #1085 | Demo warehouse (sample enterprise data): Epic, not started (Q6)
- #1099 | Catalogue tables built in gold: Container: catalogue models exist; gold.freshness is not built (publish.py lists it missing), Q5
- #1100 | Source themes mapped to domains: domain_source_theme.csv does not exist in warehouse/seeds
- #1101 | 40 KPIs published across ≥ 8 domains: Count target (40 published in 8 domains) is met only when status is derived; the KPI proposals are now rows in seed_rows/kpi
- #1109 | Independent value audit: Container: no audit table in docs/quality.md (questions Q14)
- #1110 | Automated quality checks in the build: Container: unit checks per KPI not shown to exist; not proven done
- #1117 | Repository rules and policies: Container: SECURITY.md, gitleaks allowlist and copyright done; squash-only and required checks open (#1566)
- #1121 | Monthly usage report: Container: ops/usage_report.py does not exist (questions Q14)
- #1123 | Lineage view: Container: panel lists upstream and downstream; no graph (questions Q10)
- #1124 | Runs page: Container: no runs.json or Runs page in code (questions Q9)
- #1125 | Portal shell on the design system: Container: no @zohelo/design dependency in portal/app/package.json (questions Q14)
- #1136 | GLEIF · Data portal release: no source page yet: portal/app/src/pages holds only Home.tsx; epic data/portal/catalogue-pages is open
- #1146 | Eurostat · Gold: Done in code: eurostat per-block writer (observations.py) and poc_build_eurostat.sql. Row completeness of the Eurostat rewrite was not checked against data
- #1147 | Eurostat · Semantic: Done: 59 KPIs mapped to eurostat with metrics
- #1148 | Eurostat · Data portal release: no source page yet: portal/app/src/pages holds only Home.tsx; epic data/portal/catalogue-pages is open
- #1153 | World Bank WDI · Gold: Done: poc_build_wdi.sql and per-block Gold (issue 3661 comment, 11 Dec)
- #1154 | World Bank WDI · Semantic: Done: 27 KPIs mapped to world_bank_wdi with metrics
- #1155 | World Bank WDI · Data portal release: no source page yet: portal/app/src/pages holds only Home.tsx; epic data/portal/catalogue-pages is open
- #1160 | GUGiK PRG · Gold: Done: poc_build_prg.sql and geo_unit feed geography and geo files
- #1161 | GUGiK PRG · Data portal release: no source page yet: portal/app/src/pages holds only Home.tsx; epic data/portal/catalogue-pages is open
- #1162 | NBP · Source review: attribution sentence missing in plg-001 (#1584)
- #1166 | NBP · Gold: Done: poc_build_nbp.sql feeds the facts; per-block Gold loaded (issue 3661 comment)
- #1167 | NBP · Semantic: Done-when met: nbp_reference_rate and other NBP KPIs exist with metrics. Extra lombard/deposit/rediscount measures were a proposal only
- #1168 | NBP · Data portal release: no source page yet: portal/app/src/pages holds only Home.tsx; epic data/portal/catalogue-pages is open
- #1173 | MF VAT white list · Data portal release: no source page yet: portal/app/src/pages holds only Home.tsx; epic data/portal/catalogue-pages is open
- #1176 | GUS BDL · Ingestion (Landing): initial load not proven complete (#1588)
- #1177 | GUS BDL · Schedule: open alerts #3868 and #3637 for gus_bdl; schedule still the initial load
- #1178 | GUS BDL · Gold: Done: gus_bdl per-block Gold (observations.py) and poc_build_bdl.sql
- #1179 | GUS BDL · Semantic: Done: 27 KPIs mapped to gus_bdl with semantic metrics
- #1180 | GUS BDL · Data portal release: no source page yet: portal/app/src/pages holds only Home.tsx; epic data/portal/catalogue-pages is open
- #1184 | GUS DBW · Schedule: open alerts #3865 and #3666 for gus_dbw
- #1185 | GUS DBW · Gold: Done: gus_dbw per-block Gold built by warehouse/observations.py (issue 3661 comment, 0 rejected) and poc_build_dbw.sql
- #1186 | GUS DBW · Semantic: Done: 22 KPIs mapped to gus_dbw with metrics; CPI and wage monthly measures are in seed_rows/kpi_measure
- #1187 | GUS DBW · Data portal release: no source page yet: portal/app/src/pages holds only Home.tsx; epic data/portal/catalogue-pages is open
- #1192 | GUS TERYT · Gold: Done: TERYT feeds the geography dimension (models/gold/poc_dim_geography.sql) and has KPI mappings; Gold v1 wording is superseded
- #1193 | GUS TERYT · Data portal release: no source page yet: portal/app/src/pages holds only Home.tsx; epic data/portal/catalogue-pages is open
- #1195 | Demo sources ingested: no register entry of family K and no demo_* declaration exists; owner decides if still wanted (Q8)
- #1196 | Demo Gold models and manifest: Not started: no demo_ Gold models; only demo_namespaces declared in warehouse.yaml (Q6)
- #1201 | Geography matched by code tables: Container: Gold still matches geography by name (poc_map_geography)
- #1566 | Ask the owner for squash-only merges and required checks: Verified 23 Dec: three merge methods allowed, only check required
- #1583 | Ask NBP to confirm the reuse terms of its rates: owner action not done: nbp licence key in seed_rows/source/_shared.csv is unresolved
- #1584 | Complete the register review of NBP: plg-001 licence.notes still says Terms: not established and has no attribution line
- #1588 | Confirm the BDL initial load is complete: not complete: 8 Dec inspect found 2267 of 2423 subgroups in Landing
- #1589 | Switch BDL to the steady-state daily schedule: asks for a daily cron, which O46 and schedule --check refuse; the weekly entry still carries the initial filter
- #1590 | Confirm green scheduled GUS BDL runs: same as #1592 for gus_bdl; last run failed on a website login timeout (run 51127313246)
- #1592 | Confirm green scheduled GUS DBW runs: text says daily and 3 runs in 7 days; gus_dbw is weekly (O46) and the stage rule gives 21 days for weekly
- #2217 | Test that every dim_measure dataset_key exists in dim_dataset: No relationships test on poc_dim_measure.dataset_key in _gold.yml; a failing test is risky (14 orphan keys seen earlier), so add it as warn first
- #2515 | Publish the KPIs deaths and employment_rate: Same as 2517
- #2516 | Publish the KPIs population_density and live_births: Same as 2517
- #2517 | Publish the KPIs average_gross_wage and dwellings_completed: Obsolete method (poc_metrics_* models retired, D51); both KPIs have metric and licensed source, so the script decides
- #2564 | Shared a11y runner has no drift check across the three repos: Three copies identical today, nothing checks it
- #2731 | Keep first-release values of headline series (vintages): Not built; needs an owner decision (questions Q11)
- #2816 | Publishing: per-series licence and attribution for share-alike sources (UNESCO UIS, CC BY-SA 4.0): Not built: no per-series licence or share-alike handling in publish files; UIS map rows still needs-block. No ticket until Q2
- #2991 | Senate data: build Landing → Gold under a web-route decision (PLG-025): Done: ingestion/sources/senat.yaml, decision O50, poc_build_senat.sql and senate_votes.sql exist; source later parked by decision O52
- #3133 | R2 Class B reads: Landing receipts are read in full several times per run (GUS BDL about the whole bill): reads once per process is on main (r2.read_receipt); GetObject since 26 Nov about 5.9M in 27 days, under the 10M free tier (Cloudflare analytics, 23 Dec; runs paused part of the time)
- #3580 | Security alert: glob (medium): package-lock.json still holds glob 7.2.3; alert open
- #3649 | Gold redesign P3: combination dimensions replace breakdown_json, sex and age promotion maps: Mostly done; observations.py LEGACY_COLUMNS still keeps breakdown_json columns (ticket zohelo-data-drop-legacy-breakdown-columns)
- #3661 | Coverage audit: every ready source in Bronze, Silver and Gold (9 Dec 2026): Not done: its own last comment keeps it open until two sources get owner uploads (UTK, CeZ). No ticket: needs the owner (Q4)
- #3665 | Gold redesign P4: subject-area facts per frequency: Done: ops/gold_shape.yaml frequency_facts is empty, subject facts in models/gold/facts/, TIPS subject follow-up in seed_rows/indicator_subject/eurostat.csv. Time-value follow-up moved to Q3
- #3697 | R2 cost-cap plan: Catalog cap is in code (#3696, #3760); receipts cached per process only; rest open (questions Q12)
- #3725 | Silver: add duplicate checks and grain descriptions where missing: S2 done in 09c9fe02 for the 9 listed tables; left: grain wording on 7 entity-model tables (audit 22 Dec S5)
- #3733 | Gold: derive a KPI's draft / published status by script: Not built: no script sets status; 299 of 306 KPIs are draft. Count in issue is outdated (script rule would publish 201, not 142). Switching waits for owner review (questions Q1)

### Failed runs (113)

- #926 | Pipeline failed: eurostat · full dataflow: landing → bronze → silver → gold → portal: Current failure is bronze.load worker SIGSEGV with fork pools, not the older R2 outage
- #2942 | Pipeline failed: eea · full dataflow: landing → bronze → silver → gold → portal: Publisher unreachable: EEA catalogue record kept failing, again 23 Dec
- #3261 | Pipeline failed: gus_strateg · full dataflow: landing → bronze → silver → gold → portal: Same run name succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51290418159
- #3541 | Pipeline failed: gus_bdl · gold: observations: Gold observations wait for a green platform build
- #3626 | Pipeline failed: eli_pl · full dataflow: landing → bronze → silver → gold → portal: Failed 8 Dec with an empty answer and never re-run
- #3637 | Pipeline failed: gus_bdl · landing: inspect: gus_bdl full dataflow, which includes landing inspect, succeeded: https://github.com/zohelo/zohelo-data/actions/runs/51201332274
- #3654 | Pipeline failed: sdds_calendar · full dataflow: landing → bronze → silver → gold → portal: Inspect matches none of 5 listed workbooks on 23 Dec despite the 9 Dec name fix
- #3656 | Pipeline failed: eea · landing: inspect: Publisher unreachable: EEA catalogue record kept failing
- #3658 | Pipeline failed: eurostat · gold: observations: Gold observations wait for a green platform build
- #3666 | Pipeline failed: gus_dbw · gold: observations: Gold observations wait for a green platform build
- #3667 | Pipeline failed: gus_psr2020 · gold: observations: Gold observations wait for a green platform build
- #3673 | Pipeline failed: companies_house · full dataflow: landing → bronze → silver → gold → portal: Broken CSV line stops the whole landing; owner decides (questions Q5)
- #3693 | Pipeline failed: knf_pensions · full dataflow: landing → bronze → silver → gold → portal: Publisher unreachable: knf.gov.pl connect timeout
- #3694 | Pipeline failed: nbp · full dataflow: landing → bronze → silver → gold → portal: Failed while R2 was switched off (11 Dec); later run cancelled
- #3764 | Pipeline failed: gugik_bdot10k · full dataflow: landing → bronze → silver → gold → portal: Publisher unreachable from runners; one issue for all such publishers (questions Q3)
- #3765 | Pipeline failed: knf_warnings · full dataflow: landing → bronze → silver → gold → portal: Publisher unreachable: knf.gov.pl connect timeout
- #3766 | Pipeline failed: mf_biala_lista · full dataflow: landing → bronze → silver → gold → portal: Publisher unreachable: plikplaski.mf.gov.pl connection error
- #3767 | Pipeline failed: gugik_egib · full dataflow: landing → bronze → silver → gold → portal: Publisher unreachable: GUGiK address kept failing, again 23 Dec
- #3768 | Pipeline failed: gugik_nmt · full dataflow: landing → bronze → silver → gold → portal: Publisher unreachable: GUGiK WFS kept failing
- #3769 | Pipeline failed: gugik_orto · full dataflow: landing → bronze → silver → gold → portal: Publisher unreachable: GUGiK WFS kept failing
- #3770 | Pipeline failed: ecb · full dataflow: landing → bronze → silver → gold → portal: Older inspect result, later run cancelled
- #3771 | Pipeline failed: knf_banking · full dataflow: landing → bronze → silver → gold → portal: Publisher unreachable: knf.gov.pl connect timeout
- #3772 | Pipeline failed: pzh_epimeld · full dataflow: landing → bronze → silver → gold → portal: Publisher unreachable: wwwold.pzh.gov.pl connect timeout
- #3773 | Pipeline failed: unece · full dataflow: landing → bronze → silver → gold → portal: Publisher unreachable: UNECE PXWeb kept failing
- #3774 | Pipeline failed: platform · silver/gold: build models, then gold observations: Platform build failed 23 Dec; fix 92d711f7 merged, no build since to prove it
- #3779 | Pipeline failed: rpwdl · full dataflow: landing → bronze → silver → gold → portal: Same run name succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51310256604
- #3780 | Pipeline failed: ted_notices · full dataflow: landing → bronze → silver → gold → portal: Two days fail with one repeated notice number; still failing 22 Dec
- #3784 | Pipeline failed: sejm · full dataflow: landing → bronze → silver → gold → portal: Publisher unreachable: sejm robots.txt connect timeout
- #3785 | Pipeline failed: gddkia_mop · full dataflow: landing → bronze → silver → gold → portal: Same run name succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51307732752
- #3786 | Pipeline failed: gis_sanitary · full dataflow: landing → bronze → silver → gold → portal: Same run name succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51307736706
- #3787 | Pipeline failed: kgpsp_interventions · full dataflow: landing → bronze → silver → gold → portal: Same run name succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51307740845
- #3788 | Pipeline failed: mf_public_debt · full dataflow: landing → bronze → silver → gold → portal: Same run name succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51354014171
- #3789 | Pipeline failed: mrpips_unemployment · full dataflow: landing → bronze → silver → gold → portal: robots.txt closes the publisher page; owner decides (questions Q4)
- #3790 | Pipeline failed: krus · full dataflow: landing → bronze → silver → gold → portal: Same run name succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51354009947
- #3791 | Pipeline failed: sw_statistics · full dataflow: landing → bronze → silver → gold → portal: robots.txt request ignores the pinned certificate bundle (robots.py Session.send)
- #3792 | Pipeline failed: kowr_markets · full dataflow: landing → bronze → silver → gold → portal: Same run name succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51307745330
- #3793 | Pipeline failed: mf_treasury_debt · full dataflow: landing → bronze → silver → gold → portal: Same run name succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51307762836
- #3794 | Pipeline failed: kprm_work_list · full dataflow: landing → bronze → silver → gold → portal: Same run name succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51307749885
- #3795 | Pipeline failed: zus_psz · full dataflow: landing → bronze → silver → gold → portal: Inspect lists 0 workbooks; cause unknown
- #3796 | Pipeline failed: mf_jst_budgets · full dataflow: landing → bronze → silver → gold → portal: Same run name succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51307728786
- #3797 | Pipeline failed: xbrl_filings · full dataflow: landing → bronze → silver → gold → portal: API read timeout, later run cancelled
- #3798 | Pipeline failed: imgw_api · full dataflow: landing → bronze → silver → gold → portal: Run cancelled by hand 22 Dec and not green since; carries the re-run ticket for the group
- #3799 | Pipeline failed: barometr_zawodow · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3800 | Pipeline failed: nfz_contracts · full dataflow: landing → bronze → silver → gold → portal: HTTP 429, limit 10 requests per second; then cancelled
- #3801 | Pipeline failed: pse_reports · full dataflow: landing → bronze → silver → gold → portal: Same run name succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51250212416
- #3802 | Pipeline failed: nbp_markets · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3803 | Pipeline failed: radon · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3804 | Pipeline failed: nfz_waiting_times · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3805 | Pipeline failed: wto_stats · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3806 | Pipeline failed: irena_stat · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3807 | Pipeline failed: wikimedia_pageviews · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3808 | Pipeline failed: news_feeds · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3809 | Pipeline failed: bis · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3811 | Pipeline failed: cie_sio · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3812 | Pipeline failed: cez_care_reports · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3813 | Pipeline failed: uzp_bzp · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3815 | Pipeline failed: cez_open_data · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3816 | Pipeline failed: crossref · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3817 | Pipeline failed: faostat · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3818 | Pipeline failed: entsog · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3819 | Pipeline failed: dane_gov_pl · full dataflow: landing → bronze → silver → gold → portal: Same run name succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51373240328
- #3820 | Pipeline failed: cez_registers · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3821 | Pipeline failed: gios_air_quality · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3822 | Pipeline failed: gios_surface_water · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3823 | Pipeline failed: gios_groundwater · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3824 | Pipeline failed: gtfs_krakow · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3825 | Pipeline failed: gleif · full dataflow: landing → bronze → silver → gold → portal: Same run name succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51319009970
- #3826 | Pipeline failed: gdos_crfop · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3827 | Pipeline failed: gtfs_wroclaw · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3828 | Pipeline failed: gpw_ebi · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3829 | Pipeline failed: itu_datahub · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3830 | Pipeline failed: gunb_rwdz · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3831 | Pipeline failed: ilostat · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3832 | Pipeline failed: gus_teryt · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3833 | Pipeline failed: knf_entities · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3834 | Pipeline failed: gtfs_poznan · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3835 | Pipeline failed: lasy_bdl · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3836 | Pipeline failed: nbp_bop · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3837 | Pipeline failed: gus_exam_results · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3838 | Pipeline failed: ms_krs · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3839 | Pipeline failed: nbp_interest_rates · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3840 | Pipeline failed: nbp_monetary_policy · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3841 | Pipeline failed: nbp_monetary · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3842 | Pipeline failed: nbp_reserves · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3843 | Pipeline failed: pig_midas · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3844 | Pipeline failed: openalex · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3845 | Pipeline failed: oecd · full dataflow: landing → bronze → silver → gold → portal: Same run name succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51254890130
- #3846 | Pipeline failed: nbp_prices · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3847 | Pipeline failed: unesco_uis · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3848 | Pipeline failed: unhcr · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3849 | Pipeline failed: uprp_statistics · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3850 | Pipeline failed: unctad · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3851 | Pipeline failed: wipo_ip_stats · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3852 | Pipeline failed: wody_polskie_apgw · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3853 | Pipeline failed: gtfs_gdansk · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3854 | Pipeline failed: world_bank_wdi · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3855 | Pipeline failed: world_bank_ids · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3856 | Pipeline failed: world_bank_gem · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3857 | Pipeline failed: owid · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3858 | Pipeline failed: ulc_airports · full dataflow: landing → bronze → silver → gold → portal: Same run name succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51434664865
- #3859 | Pipeline failed: gdelt · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3860 | Pipeline failed: nfz_services · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3861 | Pipeline failed: mrirw_zsrir · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3862 | Pipeline failed: platform · scheduler: dispatch due runs: Same run name succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51451356981
- #3863 | Pipeline failed: scheduler · schedule: Same cause as #3862 (history over 1000 runs), fixed by #3814; scheduler run succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51451356981
- #3864 | Pipeline failed: wikidata · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3865 | Pipeline failed: gus_dbw · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3866 | Pipeline failed: knf_espi · full dataflow: landing → bronze → silver → gold → portal: Cancelled run with no green run of the same name since
- #3867 | Pipeline failed: mf_state_budget · full dataflow: landing → bronze → silver → gold → portal: RecursionError fixed by 00f0d98f but not re-run; inspect also passed 60 minutes
- #3868 | Pipeline failed: gus_bdl · full dataflow: landing → bronze → silver → gold → portal: Same run name succeeded since: https://github.com/zohelo/zohelo-data/actions/runs/51201332274
- #3883 | Pipeline failed: scheduler · heartbeat: False alert: heartbeat counts only the first 1000 runs; 40 dispatches by actor filter, 38 counted
- #3892 | Pipeline failed: news_feeds · landing: extract: not in the audit
- #3893 | Pipeline failed: cepik · full dataflow: landing → bronze → silver → gold → portal: not in the audit

## 10. Questions the input leaves open

1. What is the portal: only the owner's tool with files and SQL, or also the explorer and the public data portal (W20 to W26)?
2. Is every numeric series kept in Gold for good, or only what may be shown?
3. Is the sample company data (W47) still part of this product?
4. Who sees the hot topics (W33), and are they still wanted?
5. The 31 questions in [questions.md](../../backlog/questions.md) stay open until the research has been read against them.

## 11. Limits of this review

The wishes of closed issues were picked by a script that looks for typical words, so a wish written in unusual words can be missing. Comments
of closed issues were read only for issues named here. "Built" means the behaviour record or the code shows it, not
that its result was checked against the publisher.
