# Initial specification: zohelo-data

Step 2 of the design order. The skeleton is that of the framework's specification (`01_SRS_ISO29148.md`, after ISO/IEC/IEEE 29148): introduction,
overall description, then the product split into a **core** and **modules**, each with its **features**. The requirements themselves come in the full
specification, after the research.

Rules of this text: written only from the [input](input.md); every feature names where in the input it comes from; what the input does not
say is marked `[UNRESOLVED]`. Nothing is filled in from general knowledge. W, O, D and # numbers are explained in the input; "behaviour record"
is `.spec-engine/brownfield/`. States are those of 26 Dec 2026. Nobody approves this text: it names the parts to be researched.

## 1. Introduction

### 1.1 Purpose
zohelo-data is a platform for real data science on public data. It collects broadly, keeps the publisher's original files, and joins all sources through
the same areas, periods, subjects and organisations, so that one person can ask a question across sources and trust the answer.

### 1.2 Scope
In: everything from a candidate source to a dataset ready for analysis. Poland first, then the EU and the world.
Out: charts and dashboards (a separate product), paid data, natural persons who hold no public office, history inside the tables, AI in the running platform.
Goals, from the input: every source that is not parked is in all layers (W1); any number can be followed to its source and back (W18); a dataset for a question in under
five minutes (W27); 14 days in a row without a person (W37); lowest cost with a hard stop (W38).

### 1.3 Words
Source: one publisher's data with one declaration. Landing: original files. Bronze: data as published, in tables. Silver: clean tables. Gold: facts and
dimensions. KPI: a measure with one definition. Core: a part without which there is no correct number, or none that may be used. Module: a part that uses the core and could be
left out or replaced without changing a number.

### 1.4 References
[input.md](input.md), the behaviour record, `docs/model.md`, `docs/quality.md`, `LIFECYCLE.md` of the framework.

## 2. Overall description

### 2.1 Product perspective
A running product being completed, described on its own. No other product is a source of requirements.

### 2.2 Users
The owner as analyst. The owner as the person responsible. Later: researchers and analysts from outside. Programs and AI assistants that read. Whoever maintains it.
How many outside users, and when: `[UNRESOLVED]`.

### 2.3 Operating environment
Runs on GitHub Actions; files and tables in Cloudflare R2; portal at one private address; one environment, production is also the test place.
Browsers and screen sizes to support: `[UNRESOLVED]`.

### 2.4 Constraints
Free tools first. Weekly runs until real use. One full build a day, a stop at 900,000 catalogue requests a month. No way around a publisher's refusal. Behaviour is
approved first, then built. Deleting for good needs the owner.

### 2.5 Dependencies
Publishers, GitHub, Cloudflare. What happens to the product when one of the two providers is not available: `[UNRESOLVED]`.

## 3. Core and modules

| Core: needed for any correct number | Modules: use the core |
| :--- | :--- |
| Source register | Measures and KPIs |
| Fetching and original files | Catalogue and origin |
| Loading | Published data and access |
| Cleaning | Owner's portal |
| Shared dimensions | Data explorer |
| Facts | Topics |
| Data quality | Research kit |
| Operations | Storage and cost |
| Access, terms and privacy | Repository and documents |

## Module: Source register
Kind: core. Purpose: know every source worth having, what it offers, whether we may use it, and how far it has got.

| No. | Feature | Today | From the input |
| :--- | :--- | :--- | :--- |
| 1.1 | One entry per candidate source: publisher, subjects, route, limits, history, terms | built | behaviour record |
| 1.2 | Approve or park, with a reason and what would reopen a parked source | built | behaviour record |
| 1.3 | Status worked out from facts, not typed | built | #3748, #3709 |
| 1.4 | Every approved source goes through all layers | part | W1 |
| 1.5 | Order of work by value to the user | not built | W1, W2 |
| 1.6 | One list of permissions to ask for, handled in one session with the owner | not built | W42 |
| 1.7 | Sample company data in a separate warehouse | `[UNRESOLVED]` in or out | W47 |

Source: existing ingestion/register, existing docs/sources.md, existing .spec-engine/brownfield/source-definition, issue #3661, issue #3708, issue #1085

## Module: Fetching and original files
Kind: core. Purpose: get exactly what the publisher published, politely, once, and keep it.

| No. | Feature | Today | From the input |
| :--- | :--- | :--- | :--- |
| 2.1 | Look for news at the publisher before downloading | built | behaviour record |
| 2.2 | Download, check, store unchanged with a receipt, never overwrite | built | behaviour record |
| 2.3 | Choose the route: official bulk file, researched bulk file, API, the owner's own download | built | W41 |
| 2.4 | Respect limits, robots.txt and refusals | part | O44, #3716 |
| 2.5 | One shared pattern for all sources: 67 of 148 use it | part | #3717 |
| 2.6 | A new source touches only its own files | built | W45 |
| 2.7 | Continue an interrupted first load | part | #1588 |
| 2.8 | Prove that nothing the publisher offers is missing | `[UNRESOLVED]` no proof found | W4 |

Source: existing ingestion/to_landing, existing docs/landing.md, existing .spec-engine/brownfield/fetching, issue #1059, issue #1588, issue #3716

## Module: Loading
Kind: core. Purpose: turn original files into tables as published, completely and without surprises.

| No. | Feature | Today | From the input |
| :--- | :--- | :--- | :--- |
| 3.1 | Load every new file as published | built | behaviour record |
| 3.2 | Replace the older version, history stays in the Archive | built | #822, #845 |
| 3.3 | Keep the last good version when a new file is bad | not built | section 8 |
| 3.4 | Set refused files aside with the reason | part | behaviour record |
| 3.5 | Refuse a file whose columns differ from the declared ones | built | behaviour record |
| 3.6 | Prove that every newest file is loaded or refused | built | #3720 |

Source: existing ingestion/to_bronze, existing .spec-engine/brownfield/loading, issue #803, issue #845, issue #3720

## Module: Cleaning
Kind: core. Purpose: one clean, typed table per kind of data, in the publisher's meaning.

| No. | Feature | Today | From the input |
| :--- | :--- | :--- | :--- |
| 4.1 | One clean, typed table per kind of data | built | behaviour record |
| 4.2 | One row per thing, proven by a test | part | #3725 |
| 4.3 | Missing, secret and estimated values kept apart from zero | part | D33 |
| 4.4 | The original file named in every row | part | #3725 |
| 4.5 | Rebuild only what changed | built | #822 |

Source: existing warehouse/models, existing warehouse/entity, existing .spec-engine/brownfield/silver, issue #3725, issue #822

## Module: Shared dimensions
Kind: core. Purpose: the heart of the product: the common lists through which sources meet.

| No. | Feature | Today | From the input |
| :--- | :--- | :--- | :--- |
| 5.1 | Areas with official codes, levels and changes of borders over time | part | W5, W6 |
| 5.2 | Neighbours and light border files | built | W28, W49 |
| 5.3 | One calendar for all frequencies | built | behaviour record |
| 5.4 | Units with conversion | part | behaviour record |
| 5.5 | Sex and age | built | behaviour record |
| 5.6 | Subject tree with 12 domains and each publisher's themes mapped to it | part | W8 |
| 5.7 | Economic activity, products, education, occupation, diseases, government functions | not built | W7 |
| 5.8 | Organisations by their official number | not built | W9 |
| 5.9 | Holders of public office, no other natural persons | part | O59 |
| 5.10 | Table that maps each publisher's codes, with unmatched codes visible | part | W6 |

Source: existing docs/model.md, existing warehouse/seeds, issue #1201, issue #1100, issue #3649, issue #1197

## Module: Facts
Kind: core. Purpose: all measured values and events in one dimensional model.

| No. | Feature | Today | From the input |
| :--- | :--- | :--- | :--- |
| 6.1 | One fact table per subject and frequency, with a declared grain | built | W11 |
| 6.2 | Every loaded series of every source, all areas | part | W2, W3 |
| 6.3 | The finest detail a publisher gives | part | W4 |
| 6.4 | Votes, laws, tenders and company reports as events | not built | W10 |
| 6.5 | Registers as dimensions | not built | W9, W10 |
| 6.6 | Source, unit and status on every value | part | behaviour record |

Source: existing docs/model.md, existing docs/gold-coverage.md, existing .spec-engine/brownfield/gold, issue #3665, issue #3604, issue #2873

## Module: Data quality
Kind: core. Purpose: no wrong number leaves unnoticed.

| No. | Feature | Today | From the input |
| :--- | :--- | :--- | :--- |
| 7.1 | Checks of key, range, jump, unit and completeness in the build | part | behaviour record |
| 7.2 | Independent comparison with the publisher's own page | not built | W36 |
| 7.3 | Notice a frozen or replaced dataset | part | W35 |
| 7.4 | Notice and record corrections of published numbers | part | W50 |
| 7.5 | One failing source or test does not stop the others | not built | section 8 |
| 7.6 | A failed check says what it means and who acts | part | section 8 |

Source: existing docs/quality.md, existing warehouse/tests, issue #1076, issue #1109, issue #1110, issue #2567

## Module: Operations
Kind: core. Purpose: run without a person, and call one only when needed.

| No. | Feature | Today | From the input |
| :--- | :--- | :--- | :--- |
| 8.1 | Schedules, at most weekly per source, started by an outside clock | built | O46 |
| 8.2 | Order of steps, retry, catch up and resume | part | section 8 |
| 8.3 | Calendar of the publishers' releases | built | W34 |
| 8.4 | One alert per cause, closed by itself when fixed | not built | section 8 |
| 8.5 | Facts about every run in one place | part | W21 |
| 8.6 | Repair from original files, practised | part | W40 |
| 8.7 | Fourteen days without a person | not reached | W37 |

Source: existing docs/operating.md, existing ops, existing .github/workflows, issue #1070, issue #3883, issue #837, issue #842

## Module: Access, terms and privacy
Kind: core. Purpose: only the right people read, only allowed data goes out, no private person is exposed.

| No. | Feature | Today | From the input |
| :--- | :--- | :--- | :--- |
| 9.1 | Sign-in for the owner's tools | built | behaviour record |
| 9.2 | Terms and credit line per source, in one list | part | #3708 |
| 9.3 | Terms checked before anything goes out | built | O37 |
| 9.4 | Share-alike data kept apart | part | #2816 |
| 9.5 | Personal fields removed as early as possible | part | O59 |
| 9.6 | Keys with the least rights, secret scan, security warnings | part | #1078 |

Source: existing warehouse/seed_rows/licence, existing portal/worker, existing .github/SECURITY.md, issue #1078, issue #1583, issue #2816, issue #3707

## Module: Measures and KPIs
Kind: module. Purpose: give every series a meaning a person can use, defined once.

| No. | Feature | Today | From the input |
| :--- | :--- | :--- | :--- |
| 10.1 | One indicator, one definition, one unit and one frequency | part | W12 |
| 10.2 | Rule for adding up on every measure, a wrong total is impossible | part | W13 |
| 10.3 | Polish and English names in plain words, the publisher's decimals | part | W17 |
| 10.4 | The same indicator from several publishers side by side, never mixed | part | W2 |
| 10.5 | Calculated measures: real wages, rates, shares | part | W15 |
| 10.6 | Key figures an expert expects, monthly activity figures | part | W15, W16 |
| 10.7 | Status by rule: 306 defined, 7 published | part | #3733 |

Source: existing warehouse/semantic_models, existing docs/domains, issue #1071, issue #2074, issue #2184, issue #3733, issue #2509

## Module: Catalogue and origin
Kind: module. Purpose: find what exists and see where it comes from.

| No. | Feature | Today | From the input |
| :--- | :--- | :--- | :--- |
| 11.1 | Search over sources, tables, dimensions and KPIs | part | W18 |
| 11.2 | Origin in both directions: KPI, tables, source, process | part | W18 |
| 11.3 | State of every source per layer | built, on an issue | W19 |
| 11.4 | Freshness of every table | part | W18 |
| 11.5 | One list that people, programs and AI read | not built | W14, W18 |

Source: existing warehouse/catalog.py, existing ops/tracker.py, issue #833, issue #1081, issue #1123, issue #1099

## Module: Published data and access
Kind: module. Purpose: hand out data to readers and programs in one stable, described form.

| No. | Feature | Today | From the input |
| :--- | :--- | :--- | :--- |
| 12.1 | Files of newest values, series, borders, catalogue and calendar | built | behaviour record |
| 12.2 | One run is one consistent set | `[UNRESOLVED]` not proven for all files | behaviour record |
| 12.3 | Terms and credit with every number | part | O37 |
| 12.4 | Account of every change of published numbers | part | W50 |
| 12.5 | Read-only access for programs and AI: search, describe, get values | not built | W26 |
| 12.6 | Ready datasets for other people, later | not built | W48 |

Source: existing docs/published.md, existing warehouse/publish.py, issue #1084, issue #1072, issue #2816

## Module: Owner's portal
Kind: module. Purpose: one private place to look into everything and see that it is healthy.

| No. | Feature | Today | From the input |
| :--- | :--- | :--- | :--- |
| 13.1 | Browse files and tables of all layers | built | W22 |
| 13.2 | SQL in the browser, export, saved queries | built | W22 |
| 13.3 | A page per source: tables, rows, last write, freshness, last run | not built | W20 |
| 13.4 | A page of runs without reading logs | not built | W21 |
| 13.5 | What is late, broken or waiting for the owner | not built | W19 |
| 13.6 | Copy a table straight into Excel, decimal commas included | not built | W25 |

Source: existing portal, existing .spec-engine/brownfield/data-portal, issue #19, issue #841, issue #1063, issue #1124, issue #1125, issue #3751

## Module: Data explorer
Kind: module. Purpose: use the data without SQL.

| No. | Feature | Today | From the input |
| :--- | :--- | :--- | :--- |
| 14.1 | One list of measures from all sources | not built | W23, W24 |
| 14.2 | Choose measure, areas, periods and breakdowns, see a table | not built | W23 |
| 14.3 | Compare publishers | not built | W2 |
| 14.4 | Export to Excel and CSV | not built | W24 |
| 14.5 | An address that opens the same view again | not built | section 2 |
| 14.6 | Whether it belongs in this product, and whether it is public | `[UNRESOLVED]` question for the owner | section 10 |

Source: issue #924, issue #1063, issue #19

## Module: Topics
Kind: module. Purpose: see what is talked about beside what the data says.

| No. | Feature | Today | From the input |
| :--- | :--- | :--- | :--- |
| 15.1 | Collect headlines, title and link only | built | O33 |
| 15.2 | Article counts and page views | built | W33 |
| 15.3 | Match to topics by lists of words | built | W33 |
| 15.4 | Rank per day, week, month, quarter, year by a written rule | built | W33 |
| 15.5 | Link each topic to the KPIs that measure it | built | W33 |
| 15.6 | Who sees it, and whether it is still wanted | `[UNRESOLVED]` question for the owner | section 10 |

Source: existing docs/topics.md, existing warehouse/seeds/topic.csv, issue #2597, issue #2605

## Module: Research kit
Kind: module. Purpose: from a question to a dataset one can cite.

| No. | Feature | Today | From the input |
| :--- | :--- | :--- | :--- |
| 16.1 | Any KPIs, areas and years in one tidy file | not built | W27 |
| 16.2 | Units, sources, terms, load date, codebook and citation in it | not built | W27 |
| 16.3 | Neighbours file for spatial analysis | part | W28 |
| 16.4 | First published values of about 50 main series | not built | W29 |
| 16.5 | Starter notebook, list of papers and datasets | not built | W30 |
| 16.6 | Ready analyses that answer one question each | not built | W31, W32 |

Source: issue #2731, issue #2739, issue #2074

## Module: Storage and cost
Kind: module. Purpose: keep what matters, delete the rest, never be surprised by a bill.

| No. | Feature | Today | From the input |
| :--- | :--- | :--- | :--- |
| 17.1 | How long each layer is kept | part | #822 |
| 17.2 | Hard stop before the limit of the bill | built | D58 |
| 17.3 | Removal of leftovers, always confirmed by the owner | part | #1080 |
| 17.4 | Monthly report of use and cost | not built | W38 |
| 17.5 | No wasted requests | part | W38 |
| 17.6 | Open formats, so that a provider can be replaced | part | W39 |

Source: existing ops/catalog_maintenance.py, existing ops/orphan_files.py, issue #822, issue #1080, issue #1121, issue #3697, issue #3133

## Module: Repository and documents
Kind: module. Purpose: a person or another AI can take over.

| No. | Feature | Today | From the input |
| :--- | :--- | :--- | :--- |
| 18.1 | Settings the owner can read, code apart | built | W44 |
| 18.2 | One place for every fact | part | W46 |
| 18.3 | Documents from general to detailed, decisions with reasons | built | behaviour record |
| 18.4 | Rules checked by script before a merge | built | behaviour record |
| 18.5 | The owner's requests answered in plain words | part | W43 |
| 18.6 | No leftovers of earlier ways of working | part | #837 |

Source: existing AGENTS.md, existing docs/quality.md, existing ops/repo_check.py, existing .spec-engine/brownfield/documents, issue #837, issue #1117, issue #3710

## 4. Not known yet

- Speed, size and number of users the product must bear: `[UNRESOLVED]`.
- Which quality characteristics matter most, with a number for each: `[UNRESOLVED]`; the research checks the ISO/IEC 25010 and 25012 lists.
- Whether a part of a data platform is missing here: `[UNRESOLVED]`; the research compares the parts above with the knowledge areas of DAMA-DMBOK. An entry on such a list
  shows a gap to look at; it is not by itself a reason for a requirement.
- The five questions of section 10 of the input: `[UNRESOLVED]`; first research, then the owner.
