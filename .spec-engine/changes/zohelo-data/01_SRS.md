# Software requirements specification: zohelo-data

Step 5 of the design order. It says what the whole product does and how well, not how it is built. Section names follow the framework's skeleton
(clause 9.6 of ISO/IEC/IEEE 29148:2018); core, modules and features are those of the [initial specification](initial-spec.md).

How to read a requirement. **built**: the product does it today, the record is in `.spec-engine/brownfield/`. **change**: it exists, but not like this.
**new**: it does not exist. Sources: R-n is a finding of the [research](research.md); "issue" is an issue of this repository; "existing" is something in this
repository or a number of the behaviour record; "owner" is a decision of the owner; "proposal" is the architect's own idea, or a number the architect chose.

## 1. Introduction

### 1.1 Purpose
zohelo-data is a data platform: software together with the data it holds. It collects public data broadly, about Poland first, then the EU and the world,
keeps the publishers' original files, and joins all sources through the same areas, periods, subjects and organisations. One person can then ask a question
across sources and trust the answer. The problem it solves: public data is spread over hundreds of publishers with different codes, units, periods and terms.
Combining two of them takes days, and the result cannot be repeated.

### 1.2 Scope
In: everything from a candidate source to a dataset ready for analysis; the owner's private tools to look into it; a data explorer that needs no SQL.
Out: charts and dashboards (a separate product), paid data, natural persons who hold no public office, a history of every value inside the tables, AI inside the
running platform, sample company data.
Goals: every approved source is in all layers; any number can be followed to its source and back; a dataset for a question in under five minutes; 14 days in a row
without a person; the lowest cost, with a hard stop.

### 1.3 Product perspective
A running product that is being completed. It stands on its own: no other product is a source of its requirements. It runs on GitHub Actions, keeps files and
tables in Cloudflare R2, and has one private address for the owner. There is one environment; production is also the place to test, but a trial from a branch cannot change its data (OPS-13).

### 1.4 Product functions
Core, needed for any correct number:
1. Source register: knows every source, its terms, and how far it has got.
2. Fetching and original files: gets what the publisher published, politely, and keeps it.
3. Loading: turns files into tables as published.
4. Cleaning: one clean table per kind of data.
5. Shared dimensions: the common lists through which sources meet.
6. Facts: all values and events in one model.
7. Data quality: no wrong number leaves unnoticed.
8. Operations: runs without a person and calls one only when needed.
9. Access, terms and privacy: only the right people read, only allowed data goes out.

Modules, which use the core:
10. Measures and KPIs: gives every series a meaning, defined once.
11. Catalogue and origin: find what exists and where it comes from.
12. Published data and access: files and access for programs in one stable form.
13. Owner's portal: files, SQL and the health of the platform.
14. Data explorer: use the data without SQL.
15. Topics: what is talked about beside what the data says.
16. Research kit: from a question to a dataset one can cite.
17. Storage and cost: keep what matters, never be surprised by a bill.
18. Repository and documents: another person or AI can take over.

### 1.5 User characteristics

| User | What they want | What they may do |
| :--- | :--- | :--- |
| The owner as analyst | find a measure, see its values, take a dataset away; knows SQL and Excel | read everything |
| The owner as the person responsible | see that all is well, decide what waits | approve, park, hold back, allow a deletion |
| Programs and AI assistants of the owner | find, describe and read measures | read, with a key |
| Readers of the published files | newest values and series with source and terms | read the published files |
| Whoever maintains it, a person or an AI | clear rules and one place per fact | change the repository through pull requests |
| Researchers and analysts from outside, later | the explorer and ready datasets | nothing yet |

### 1.6 Limitations
- Free tools first; anything paid is the owner's decision. At 900,000 table catalogue requests in a billing month everything that sends them stops.
- One scheduled run per source per week, and one full build a day, until the product is in real use.
- No way around a publisher's refusal, bot protection or certificate.
- Every publisher's terms bind what may be published. Data without settled terms stays internal.
- The repository is public: no secrets and no personal data in it.
- One job of GitHub Actions runs for at most 6 hours.

### 1.7 Assumptions and dependencies
Confirmed by the owner on 26 Dec 2026: production is also the test place; no set of small tests; zohelo-data stands on its own; the explorer is private first;
the portal gets one health page; topics are for the owner only.
Needed from outside: the publishers, GitHub, Cloudflare. When GitHub is down, runs start later the same week (OPS-01). When Cloudflare is down, nothing can be read
until it is back; the tables can be made again from the original files, but those are at the same provider (see 5, weak points).

### 1.8 Apportioning of requirements
Nothing is dropped, only ordered. Inside every release the core comes first. The backlog fixes the exact content.

| Release | What the owner gets | Mostly from |
| :--- | :--- | :--- |
| 1. Trust | it runs by itself, a bad file breaks nothing, one health page shows the state | Fetching, Loading, Data quality, Operations, Access, Owner's portal |
| 2. Meaning | areas by code with the regions of 2027, one definition per KPI, KPIs published by rule, one catalogue | Shared dimensions, Cleaning, Measures and KPIs, Catalogue and origin |
| 3. Use | the explorer without SQL, Excel, topics visible | Data explorer, Topics, Published data and access |
| 4. Research | datasets with codebook, first published values, access for AI, ready analyses | Research kit, Published data and access |
| 5. Breadth | events, organisations, registers, classifications, order of remaining sources | Facts, Shared dimensions, Source register |
| 6. Complete | what the comparison with the standard elements of a data platform showed to be missing ([elements.md](elements.md)) | Access, Operations, Owner's portal, Published data and access, Storage and cost |

Two things cannot wait for their release: the first published values (KIT-06) are collected from release 1, because every week without them loses some; the regions of
2027 (DIM-03) come before the first data that uses them, valid from 1 January 2027.

### 1.9 Definitions

| Word | Meaning |
| :--- | :--- |
| Source | one publisher's data with one declaration |
| Original file | the file exactly as the publisher gave it; new ones are in Landing, loaded ones in the Archive |
| Bronze, Silver, Gold | tables as published; clean tables; facts and dimensions |
| Fact, dimension | a table of values or events; a list that describes them (area, period, sex) |
| Measure | a number with a unit and a rule for adding up |
| KPI | a measure with one approved definition |
| Series | one measure for one area and one choice of breakdowns, over time |
| Table catalogue | the provider's service that keeps track of tables; every request to it is counted for the bill |
| Terms | what the publisher allows and asks for (licence, credit line) |
| Late | no new data for longer than the silence stated in the register |
| On hold | not run on purpose, with a reason and a date |

## 2. References
- [input.md](input.md): review of the repository and all issues. [initial-spec.md](initial-spec.md). [research.md](research.md): 257 findings. [questions.md](questions.md): answers of the owner.
- `.spec-engine/brownfield/`: record of today's behaviour. `docs/model.md`: approved structure of Gold. `docs/published.md`: form of the published files.
- Rules that apply are listed in 3.7.

## 3. Specified requirements

### 3.1 External interfaces
- **Persons.** One private web address after sign-in, with four places: Health, Explorer, Files, SQL. The search of the catalogue is on every page. Pictures of all screens come with the design.
- **Publishers.** Files and APIs over HTTPS; the route of each source is in `docs/sources`. Files the owner downloaded by hand go into one folder.
- **Readers of files.** The published files in the form of `docs/published.md`.
- **Programs and AI.** One read-only access with three questions: search, describe, get values.
- **Alerts.** Issues in this repository.
- **Hardware.** Not applicable: a browser on a normal computer is enough.

### 3.2 Functions

#### Core: Source register

##### Feature: One entry per candidate source

- REG-01 Every candidate source has one entry: publisher, subjects, domains, route, limits, first year of data, terms. An entry with a missing field or an unknown key is refused by the check of the pull request, which names the file and the field.
  Status: built
  Source: R-3, existing SD-REG-01, existing SD-REG-06, existing docs/sources.md
- REG-02 An entry also states how often the publisher releases new data and the longest silence we accept, in days. An approved source without both values is refused. These two values, not our own schedule, decide whether a source is late.
  Status: change
  Source: R-5, R-84, R-86, issue #1070

##### Feature: Approve or park

- REG-03 A source is approved or parked. A parked entry states the reason and what would reopen it; without them it is refused. Only the owner approves or parks.
  Status: built
  Source: existing SD-REG-02 to SD-REG-05, owner https://github.com/zohelo/zohelo-data/blob/main/docs/decisions.md

##### Feature: Status worked out from facts

- REG-04 How far a source has got (declared, original files, tables as published, clean tables, Gold, KPI) is worked out by script from what exists. Nobody types it.
  Status: built
  Source: issue #3709, existing SD-REG-07, existing SD-LIN-01

##### Feature: Every approved source in all layers

- REG-05 For every approved source the platform shows the share of its loaded series that are in Gold, and counts every series left out by its written reason. A source is complete at 100 percent of what is not left out by a reason.
  Status: change
  Source: issue #3661, issue #2217, existing docs/gold-coverage.md, existing GP-16, existing GP-28, existing GP-29
- REG-06 A source that waits for something other than our own work (a file from the owner, a permission, a publisher that is down) carries that as its state, with the date since when. It is not counted as a failure of ours.
  Status: new
  Source: issue #3661, issue #3764, proposal

##### Feature: Order of work by value

- REG-07 Every approved source that is not complete has a place in one ordered list. The order follows three written points: it answers a question listed in `docs/domains`, it gives data for areas below the country, it belongs to one of the six kinds of high-value data of the EU. The points and their sum are visible.
  Status: new
  Source: R-8, R-25, existing docs/domains

##### Feature: Permissions in one list

- REG-08 All permissions still to be asked for are one list: publisher, what we want to do, the exact question, the contact page, the date asked and the answer. The owner can go through it in one sitting. Nothing is ever sent by the platform.
  Status: new
  Source: issue #1583, R-8, existing docs/sources.md

#### Core: Fetching and original files

##### Feature: Look for news first

- FET-01 A run first lists what the publisher offers without downloading it, and then fetches only what is new or changed.
  Status: built
  Source: R-10, existing FE-01, existing FE-13, existing FE-15
- FET-02 Where a publisher's server supports it, a file is asked for with the question "changed since the last copy?"; an answer "not changed" downloads nothing and is recorded as checked.
  Status: new
  Source: R-24, issue #3133

##### Feature: Store unchanged with a receipt

- FET-03 A file is stored byte by byte as received, with a receipt: address, time, size, SHA-256. A stored file is never overwritten; an unchanged file is not stored twice.
  Status: built
  Source: R-9, R-26, existing FE-02 to FE-05, existing FE-20
- FET-04 A file is stored only if it is of the expected type, not empty, not an error page and not cut off. Otherwise it is refused and the run names it.
  Status: built
  Source: existing FE-12, existing FE-14
- FET-05 In files that have to be reduced before storing, up to 10 lines with a wrong number of fields are left out and counted in the receipt. With more than 10 the file is refused. The message names the line number, never the content of the line.
  Status: change
  Source: issue #3673, proposal

##### Feature: Choose the route

- FET-06 Each source uses the first route that works: official bulk file, researched bulk file, API, the owner's own download. The route and its limits are described on the source's page in `docs/sources`.
  Status: built
  Source: issue #1059, existing FE-08, existing FE-09, existing FE-10, existing FE-17, existing FE-21 to FE-121
- FET-07 When the owner downloads a file by hand, it goes into one named folder and is then treated like any other original file. A file with a wrong name or type is reported and not used. The source's page says exactly which page to open and which file to take.
  Status: change
  Source: issue #3661, existing FE-17

##### Feature: Respect limits and refusals

- FET-08 Every request, of every source, carries our name, has a time limit, keeps to the number of requests per second stated for the source, and waits as long as the publisher asks. Pauses between tries grow, have a random part and an upper limit; after 4 tries the run fails with the address, the answer and the number of tries.
  Status: change
  Source: R-12, R-13, R-18, R-19, issue #3800, existing FE-06, existing FE-07, existing FE-11
- FET-09 Before any page is read by a robot, robots.txt is checked; a copy of it is used for at most 24 hours. This holds for all sources that read web pages. A closed address is never read another way: the source changes to the owner's own download or is parked.
  Status: change
  Source: R-16, R-17, issue #3716, issue #3789, existing FE-18, existing FE-19
- FET-10 When a publisher cannot be reached in 3 scheduled weeks in a row, all sources of that publisher are put on hold together: one small test request a week, one alert for the publisher, the last good data stays and is marked late. After a successful test the normal runs return by themselves. After 12 weeks the alert asks the owner to choose between own download, a question to the publisher and parking.
  Status: new
  Source: R-15, issue #3764
- FET-11 Certificate checks are never switched off. A certificate missing in the publisher's chain is kept with the source's settings and used for every request to that server, robots.txt included.
  Status: change
  Source: R-22, issue #3791, existing OP-36

##### Feature: One shared pattern

- FET-12 A new source, and an old one whose code is changed, uses the shared way of fetching, or its settings say why not. A source that does not is listed.
  Status: change
  Source: issue #3717, issue #1059, existing FE-08, existing FE-10

##### Feature: A source touches only its own files

- FET-13 Adding or changing a source touches only that source's files; an edit of another source's file for that purpose is refused.
  Status: built
  Source: issue #3408, existing SD-DEC-01 to SD-DEC-16

##### Feature: Continue an interrupted load

- FET-14 A first load that is longer than one run continues where the last run stopped. Every run says how many of how many parts are stored.
  Status: change
  Source: R-11, issue #1588, existing FE-24 to FE-27
- FET-15 When the answer changes while it is read (the same item twice, another total on the next page), that part is read again, at most 3 times. It is stored only when every item is there once.
  Status: change
  Source: R-14, issue #3780

##### Feature: Prove that nothing is missing

- FET-16 A first load is complete when every group the publisher lists has a stored file; the missing groups are listed by name. Only then does the weekly refresh take over.
  Status: change
  Source: issue #1588, issue #1589, existing FE-122
- FET-17 If earlier runs found files at a publisher and this one finds none, or none with a known name, the run fails and shows the address, the answer and up to 20 names it saw.
  Status: change
  Source: issue #3654, issue #3795, existing OP-21

#### Core: Loading

##### Feature: Load as published

- LOA-01 Every new file is loaded as the publisher wrote it. Only its structure is read; no value is corrected. Every row names its original file.
  Status: built
  Source: R-26, R-30, existing BR-01 to BR-03, existing BR-05, existing BR-14 to BR-16, existing BR-23 to BR-170
- LOA-02 Loading the same file again changes nothing. A load that ran out of time continues where it stopped.
  Status: built
  Source: existing BR-04, existing BR-13, existing BR-22
- LOA-03 A load with thousands of files ends by itself. When a parallel worker stops, the run names the file it was reading, and the other files are still loaded.
  Status: change
  Source: issue #926, existing OP-14
- LOA-04 Every table has a description: what one row is, where it comes from, which columns identify it. A new table without one is refused.
  Status: change
  Source: existing BR-171, existing .spec-engine/brownfield/loading

##### Feature: Replace the older version

- LOA-05 Tables hold only the newest version of each file. Older versions stay as original files.
  Status: built
  Source: issue #822, issue #845, existing BR-07, existing BR-20

##### Feature: Keep the last good version

- LOA-06 When the newest file cannot be loaded, the rows of the last good version stay. The run warns by name, and the source counts as late from that day. A bad file never empties a table.
  Status: new
  Source: R-31, existing BR-09 to BR-11, existing .spec-engine/backlog/tickets/zohelo-data-latest-only-keeps-last-good-version.md

##### Feature: Set refused files aside

- LOA-07 A refused file is recorded with the reason, the date and the source, and is visible on the health page until a later file loads.
  Status: change
  Source: R-35, existing BR-06

##### Feature: Changed columns

- LOA-08 A file whose columns differ from the declared ones is refused, with the old and the new list of columns in the message.
  Status: built
  Source: R-28, existing BR-12
- LOA-09 When a file is refused only because it has additional columns, the message says so and names them, so that the declaration can be extended the same week.
  Status: change
  Source: R-29, R-32, existing BR-12, proposal

##### Feature: Prove that every file is loaded or refused

- LOA-10 A run ends well only when every newest file is either loaded or refused, and the row counts are recorded. Only then are original files moved to the Archive.
  Status: built
  Source: issue #3720, issue #803, existing BR-06, existing BR-08, existing BR-17 to BR-19
- LOA-11 When the monthly limit of table catalogue requests is reached, loading stops and fetching goes on; what was fetched is loaded in the next cycle.
  Status: built
  Source: issue #3697, existing BR-21

#### Core: Cleaning

##### Feature: One clean table per kind of data

- CLE-01 Each kind of data has one table with right types, one way of writing dates, numbers, areas and codes. The publisher's own code stays beside ours.
  Status: built
  Source: R-34, R-38, R-40, existing SI-01, existing SI-02, existing SI-08 to SI-13, existing SI-15 to SI-268
- CLE-02 Values that Eurostat writes as time, such as 1:35, become minutes, and the unit says so. A text that is neither a number nor a time is listed.
  Status: new
  Source: issue #3665, proposal

##### Feature: One row per thing

- CLE-03 Every clean table says what one row is. A test finds double rows and empty keys; when it fails, the table keeps its last good content. No table is exempt.
  Status: change
  Source: R-73, issue #3725, existing SI-03, existing SI-04, existing SI-06

##### Feature: Missing is not zero

- CLE-04 Every value without a number carries a code that says why: missing, secret, not applicable. Provisional and estimated numbers carry a code too. No code means a normal value. The code stays with the value up to every screen and file. A code we do not know stops the table until it is added to the list.
  Status: change
  Source: R-41, existing SI-02, existing GP-130
- CLE-05 A table that leaves rows out counts them by reason. When more than 1 percent of a file is left out, the build of that table fails, unless its settings allow more and say why.
  Status: change
  Source: R-35, R-68, proposal

##### Feature: The original file in every row

- CLE-06 Every clean table names the SHA-256 of the original file in every row, so that a number can be followed to the file. A table that is changed gets this at the latest with that change.
  Status: change
  Source: R-33, issue #3725, existing SI-05

##### Feature: Rebuild only what changed

- CLE-07 Only tables whose input or rule changed are rebuilt. A table that is rebuilt whole has a limit of rows; at twice the limit the build fails.
  Status: built
  Source: issue #822, existing SI-07, existing SI-14, existing OP-16

#### Core: Shared dimensions

##### Feature: Areas with official codes and validity

- DIM-01 Values are matched to areas by official code: TERYT for Poland, NUTS for the EU, ISO and M49 for countries. Names are used only for sources without codes, through a checked list. Two areas with the same name can never be mixed up.
  Status: change
  Source: R-56, R-59, issue #1201, existing GP-97 to GP-99, existing GP-127, existing GP-157
- DIM-02 Every area has a date from and a date to. A change of borders or status starts a new version, with the date of the official register. A value stays with the area as it was in its period.
  Status: change
  Source: R-50, R-58, issue #1201, existing GP-14, existing GP-127
- DIM-03 The NUTS regions of 2021, 2024 and 2027 exist side by side, with a table that says which became which. All Polish codes of 2027 are mapped before the first data with them is loaded; codes that are not mapped are reported, not guessed. Every regional series says which version it uses.
  Status: new
  Source: R-53, R-54, R-60

##### Feature: Neighbours and border files

- DIM-04 For voivodeships, counties and communes the platform knows which areas are neighbours and offers light files of their borders.
  Status: built
  Source: issue #2739, issue #2126, existing GP-97

##### Feature: One calendar

- DIM-05 One calendar serves all frequencies: day, week, month, quarter, half-year, year, school year.
  Status: built
  Source: R-47, existing docs/model.md

##### Feature: Units

- DIM-06 A value keeps the unit in which it was published. A second value in the common unit stands beside it when only a multiplication is needed. Currencies, indices and price bases are never converted. A unit that is not in the list is reported and not converted.
  Status: change
  Source: R-130, existing GP-33, existing GP-135, existing GP-151 to GP-153

##### Feature: Sex and age

- DIM-07 Sex and age are shared lists; a publisher's groups are mapped to them, and groups that do not fit exactly are shown as they are.
  Status: built
  Source: existing GP-120, existing GP-133, issue #3649

##### Feature: Subject tree

- DIM-08 Every indicator and every table belongs to one place in one tree of subjects with 12 domains. Each publisher's own themes are mapped to that tree. An indicator without a place is reported.
  Status: change
  Source: issue #1100, R-46, existing GP-104

##### Feature: Classifications

- DIM-09 Shared lists exist for economic activity (PKD and NACE), purpose of spending (COICOP), level of education (ISCED), occupation (ISCO), disease (ICD), government function (COFOG), and price base with seasonal adjustment. Each list carries its version; the activity list of 2025 stands beside the older one.
  Status: new
  Source: R-45, R-55, R-57, issue #3649, existing GP-38, existing GP-39, existing GP-121 to GP-126
- DIM-10 Two series are joined through such a list only where the codes mean exactly the same. A similar code is shown as similar and never used in a calculation.
  Status: new
  Source: R-39, R-49, proposal

##### Feature: Organisations

- DIM-11 Companies, schools, universities, banks and offices are one list of organisations, known by KRS, then REGON, then NIP, abroad by LEI. Two numbers belong together only where a register says so. Registers that disagree are shown, never merged by guess.
  Status: new
  Source: R-49, issue #1197, issue #324, existing GP-37, existing GP-101, existing GP-102, existing GP-105, existing GP-139, existing GP-141

##### Feature: Holders of public office

- DIM-12 Of natural persons only holders of public office appear by name, with the office and its dates. All others appear only in counts.
  Status: change
  Source: R-106, R-121, existing GP-111, existing FE-16, owner https://github.com/zohelo/zohelo-data/blob/main/docs/decisions.md

##### Feature: Mapping of codes

- DIM-13 For every publisher a table maps its codes to the shared lists. Codes without a match keep their values, are marked as not matched, and are counted per source. A member that arrives late replaces its placeholder in place.
  Status: change
  Source: R-51, R-52, issue #1201, existing GP-136, existing GP-137

#### Core: Facts

##### Feature: One table per subject and frequency

- FAC-01 Values of statistics are in one table per subject and frequency. Each table states what one row is; different levels of detail are never mixed in one table.
  Status: built
  Source: R-62, existing GP-01 to GP-03, existing GP-07 to GP-12, existing GP-43 to GP-93
- FAC-02 Gold holds four kinds of tables and nothing else: facts, shared dimensions, dimensions of one source, bridges. Names follow the written rules. The list of old exceptions only gets shorter and ends empty.
  Status: change
  Source: issue #3674, issue #3604, existing GP-13, existing GP-15, existing GP-175 to GP-542

##### Feature: Every series, all areas

- FAC-03 Every loaded numeric series of every source is in Gold for all areas it was published for. A block that breaks a rule is left out whole, with the reason, and the last good block stays.
  Status: change
  Source: issue #3661, issue #3665, existing docs/gold-coverage.md, existing GP-16

##### Feature: The finest detail

- FAC-04 A source is loaded at the finest detail its publisher gives in area, period, sex and age. If a coarser route is used, the source's page says what is lost and why.
  Status: change
  Source: issue #1059, existing docs/gold-coverage.md

##### Feature: Events

- FAC-05 Votes of the Sejm and the Senate are events in common tables for both chambers: one row per vote, one per member and vote, one per sitting day.
  Status: new
  Source: R-63, issue #3665, existing GP-111, existing GP-113, existing GP-114, existing GP-154, existing GP-155
- FAC-06 A law is followed as one row with the dates of its steps: draft, print, vote, publication, entry into force. Steps that cannot be matched stay visible as not matched.
  Status: new
  Source: R-64, issue #3665, existing GP-100, existing GP-106, existing GP-112
- FAC-07 Public tenders from the Polish bulletin and from TED are one table: one row per notice with buyer, area, value, currency and subject codes. A notice published in both places is marked, not removed.
  Status: new
  Source: R-65, issue #3665, existing GP-156, existing GP-171
- FAC-08 Reports of listed companies are one row per report, with one row per reported value. A company we do not know is kept as unknown.
  Status: new
  Source: issue #3665, existing GP-40 to GP-42, existing GP-94, existing GP-95

##### Feature: Registers

- FAC-09 Registers of things (medicines, boreholes, monuments, waters, protected areas, stops and routes of public transport) are lists named after their source, or shared where several sources give the same thing. Public transport of all cities is one list of stops and one of routes.
  Status: new
  Source: issue #3665, existing GP-34 to GP-36, existing GP-96, existing GP-103, existing GP-107 to GP-110, existing GP-115 to GP-119, existing GP-131, existing GP-138, existing GP-140, existing GP-142, existing GP-162 to GP-170, existing GP-172 to GP-174

##### Feature: Source, unit and status on every value

- FAC-10 Every value in every fact table has its source, unit, status code, period and area, and the date it was loaded. A value without one of them is refused.
  Status: change
  Source: R-66, R-67, existing docs/model.md
- FAC-11 Leftovers of the older model go: breakdowns kept as text, tables with the prefix poc_, catalogue tables inside Gold. Every published number stays the same; a difference stops the change.
  Status: change
  Source: issue #3649, issue #1099, existing GP-30, existing GP-31, existing GP-129, existing GP-132, existing GP-134, existing GP-145

#### Core: Data quality

##### Feature: Checks in the build

- QUA-01 Before new values replace old ones, a script checks the key, the possible range, the unit and the completeness against the last version. A sudden jump is handled by QUA-02.
  Status: change
  Source: R-72, R-77, existing SH-06, existing GP-05, existing GP-315, issue #1110
- QUA-02 A new or corrected value of a KPI that differs from the one before by more than ever before in that series is kept, shown as "check", and listed for the owner with the value, the one before and a link to the original file. Series with fewer than 12 periods are not judged.
  Status: new
  Source: R-31, R-82, proposal
- QUA-03 Every rule of a check has one of two effects: stop or warning. A stop keeps the last good content.
  Status: built
  Source: R-76, existing docs/quality.md

##### Feature: Comparison with the publisher

- QUA-04 Before a KPI is published for the first time, and then twice a year, its newest value and two older ones are read again from the publisher by a way that does not use our tables, and compared. The result is recorded; a difference keeps the KPI unpublished until it is explained.
  Status: new
  Source: R-82, issue #1076, issue #1109

##### Feature: Compare sources with each other

- QUA-05 Where two publishers give the same indicator for the same area and period, a check compares them. A difference above the limit stated for that indicator (0.5 percent when nothing is stated) is listed with both values. Nothing is changed.
  Status: new
  Source: R-82, proposal

##### Feature: Frozen or replaced data

- QUA-06 A source or dataset without new data for longer than the silence stated in the register is marked late, even when all runs are green. When the publisher marks a dataset as ended or replaced, the same mark says so.
  Status: change
  Source: R-81, R-86, issue #2567, issue #2074

##### Feature: Corrections of published numbers

- QUA-07 Every change of a value that was already published is recorded: KPI, area, period, old value, new value, date, and whether the publisher or we corrected it. A written procedure says how. When more than 20 percent of the values of a KPI change at once, the owner is told.
  Status: change
  Source: R-78, R-79, R-160, issue #1084

##### Feature: One failure does not stop the others

- QUA-08 When one table or test fails, everything that does not depend on it is still built and published. What depends on it keeps its last good content and is marked late.
  Status: change
  Source: R-71, issue #3196, issue #3391, issue #3591, existing GP-05

##### Feature: A failed check says what it means

- QUA-09 Every failed check says in one plain sentence what is wrong, what it touches, and who has to act: nobody, the maintainer or the owner.
  Status: change
  Source: R-71, R-88, existing docs/quality.md

#### Core: Operations

##### Feature: Schedules

- OPS-01 Every source has a weekly time or a written reason why it has none. An outside clock starts due runs; a missed run is started later the same week.
  Status: built
  Source: R-92, existing OP-01, existing OP-07, existing OP-09 to OP-13, existing OP-15, existing SD-SCH-01 to SD-SCH-07

##### Feature: Alarm for silence

- OPS-02 When an expected run has not started within 24 hours of its time, or the outside clock is silent for 24 hours, the owner gets one alert. The count includes every start of the day, however many other runs there were.
  Status: change
  Source: R-91, R-93, issue #3883, existing OP-08

##### Feature: Order, retry and resume

- OPS-03 One build runs at a time. A waiting build is covered by the next one and never lost.
  Status: built
  Source: R-94, existing OP-03, existing OP-17, existing OP-18
- OPS-04 A run stopped by a person raises no alert and does not use up one of the tries. A run stopped by the system counts as failed and is tried again.
  Status: change
  Source: issue #3798, existing OP-02
- OPS-05 A source that was repaired or stopped counts as healthy again only after one full run that ended well.
  Status: change
  Source: issue #3774, issue #3867, issue #1590, issue #1592, existing OP-12

##### Feature: Calendar of releases

- OPS-06 For every KPI the calendar holds the planned and the real date of the next release, where the publisher announces one, and says so where it does not.
  Status: change
  Source: R-161, issue #1070, existing GP-25

##### Feature: One alert per cause

- OPS-07 One cause has one open alert, however many runs it breaks. It says in plain words what failed, since when, what is affected and what to do. It closes by itself after the next good run. The list of open alerts equals the list of present problems.
  Status: change
  Source: R-71, R-87, R-88, issue #3764, issue #3798, existing OP-04

##### Feature: Facts about every run

- OPS-08 Every run leaves one record: source, step, start, end, result, reason, files, rows, requests, version of the code. Records are kept for 2 years. A run without a record is itself reported.
  Status: change
  Source: R-85, issue #1124, existing OP-21, existing OP-22
- OPS-09 For every published KPI the time from the publisher's release to our published value is measured. The promise is 8 days for 95 percent of the KPIs while runs are weekly.
  Status: new
  Source: R-81, R-89, proposal

##### Feature: Repair from original files

- OPS-10 Any table can be made again from the original files. Four times a year one source is rebuilt beside the live tables and compared; the time it took is recorded.
  Status: change
  Source: R-27, R-31, issue #837, existing OP-26

##### Feature: Way back

- OPS-12 When a new version of the portal does not answer or is open without sign-in, the version before is put back by itself and one alert says so. The owner can do the same with one press.
  Status: new
  Source: owner https://claude.ai/code/project/chan_01EeepAbybjno9DsptJWdutu?thread=cmsg_01EeepAbybjno9DsptJWdutuAfQtRSENqu2QiQN8J6HPtB, proposal

##### Feature: Trials apart from the real data

- OPS-13 A trial from a branch cannot change real data: its keys only read files. What it writes goes into a temporary store that ends with the run.
  Status: change
  Source: owner https://claude.ai/code/project/chan_01EeepAbybjno9DsptJWdutu?thread=cmsg_01EeepAbybjno9DsptJWdutuAfQtRSENqu2QiQN8J6HPtB, existing .github/workflows/dev.yml, issue #2106, proposal

##### Feature: Fourteen days without a person

- OPS-11 The platform counts the days in a row on which nothing needed a person. The goal is 14. The count and the reason of the last break are visible.
  Status: new
  Source: issue #842, issue #316, issue #317, issue #318, issue #319, issue #320, issue #321, issue #322, issue #323

##### Feature: Written steps

- OPS-14 Written steps exist for running and repairing the platform, one case under one heading: where to look, what to do, how to see that it worked. Every alert links to its case.
  Status: change
  Source: owner https://claude.ai/code/project/chan_01EeepAbybjno9DsptJWdutu?thread=cmsg_01EeepAbybjno9DsptJWdutuAfQtRSENqu2QiQN8J6HPtB, existing docs/operating.md, proposal

#### Core: Access, terms and privacy

##### Feature: Sign-in

- ACC-01 Everything that is not public is open only to accounts on the owner's list. Every request is checked for who issued the pass, for whom it was issued and until when it is valid, whichever address is used. A refused person sees one plain sentence.
  Status: change
  Source: R-103, R-111, R-117, existing DP-01, existing DP-06, existing DP-11, existing OP-28
- ACC-02 The owner's tools only read. Links for downloads expire after at most 3 minutes.
  Status: built
  Source: existing DP-02, existing DP-03
- ACC-11 Sign-ins and refused attempts are recorded where the sign-in happens. Once a day a script counts them; more than 10 refused attempts in a day open an alert. The alert holds numbers, never an account or an address. An account that is taken off the list of allowed accounts is signed out at once of every portal that uses this list.
  Status: new
  Source: owner https://claude.ai/code/project/chan_01EeepAbybjno9DsptJWdutu?thread=cmsg_01EeepAbybjno9DsptJWdutuAfQtRSENqu2QiQN8J6HPtB, existing portal/cloudflare_setup.py, proposal
- ACC-12 Every connection to the portal is encrypted. An address asked without encryption leads to the encrypted one before anything is sent.
  Status: built
  Source: owner https://claude.ai/code/project/chan_01EeepAbybjno9DsptJWdutu?thread=cmsg_01EeepAbybjno9DsptJWdutuAfQtRSENqu2QiQN8J6HPtB, existing portal/cloudflare_setup.py
- ACC-17 Putting a branch online as a preview changes no setting, key or sign-in of the real portal.
  Status: change
  Source: owner https://claude.ai/code/project/chan_01EeepAbybjno9DsptJWdutu?thread=cmsg_01EeepAbybjno9DsptJWdutuAfQtRSENqu2QiQN8J6HPtB, existing .github/workflows/deploy-portal.yml, proposal

##### Feature: Terms and credit line

- ACC-03 One list holds the terms of every source: link, credit line in Polish and English, whether changes must be stated, whether commercial use is allowed. The register only links to it. An approved source without terms is not published.
  Status: change
  Source: R-107, R-110, issue #3708, issue #1583, issue #1584, existing SD-LIC-01
- ACC-04 Terms can differ inside a source by dataset and by area. For Eurostat, data of other owners and of countries outside the EU is marked as not for commercial use.
  Status: new
  Source: R-105, R-118, R-120
- ACC-05 The credit line says who published the data, when we took it, and what we changed (converted, averaged, calculated). For Eurostat it adds that Eurostat is not responsible for the changed data.
  Status: change
  Source: R-104, R-108, R-114, R-115, R-119

##### Feature: Terms before anything goes out

- ACC-06 A value whose terms are not settled reaches no published file. Each run lists what was left out.
  Status: built
  Source: R-101, existing GP-04, existing docs/published.md

##### Feature: Share-alike data

- ACC-07 Data whose terms require the same terms for everything made from it is published only in files of its own, with those terms. A file that would mix them is refused.
  Status: new
  Source: R-109, issue #2816

##### Feature: Personal fields

- ACC-08 Fields about private persons are removed before a file is stored. When a file cannot be reduced safely, it is not stored. For each source with persons the register states why we may hold them.
  Status: change
  Source: R-106, R-121, existing FE-03, existing FE-16
- ACC-15 One document says which data about persons the platform keeps, where and how long, and holds one written step for a person who asks to see, correct or delete it: what to look through, what to send, and that the answer goes out within one month.
  Status: new
  Source: owner https://claude.ai/code/project/chan_01EeepAbybjno9DsptJWdutu?thread=cmsg_01EeepAbybjno9DsptJWdutuAfQtRSENqu2QiQN8J6HPtB, proposal

##### Feature: Keys and warnings

- ACC-09 Automatic runs have the least rights they need, outside parts are fixed to an exact version, and secrets are given only to the step that uses them. A secret in a change is found before the merge.
  Status: built
  Source: R-112, R-113, existing OP-22, existing OP-28, existing OP-29, existing OP-33
- ACC-10 A known weakness of level high or critical in a part we use is fixed or removed within 14 days; the others within 90 days.
  Status: change
  Source: R-102, R-122, issue #3580, issue #1078
- ACC-13 One list names every library, letter, picture and map border of others that reaches the reader of the portal, with its version and licence. A script makes it, and the check refuses a part whose licence is unknown or not allowed. The portal links to it.
  Status: new
  Source: owner https://claude.ai/code/project/chan_01EeepAbybjno9DsptJWdutu?thread=cmsg_01EeepAbybjno9DsptJWdutuAfQtRSENqu2QiQN8J6HPtB, proposal
- ACC-14 Whoever finds a weakness can report it so that only the owner reads it. The way is written down in the repository and open; a script looks once a day whether it still is and opens one alert when not.
  Status: change
  Source: owner https://claude.ai/code/project/chan_01EeepAbybjno9DsptJWdutu?thread=cmsg_01EeepAbybjno9DsptJWdutuAfQtRSENqu2QiQN8J6HPtB, existing .github/SECURITY.md, proposal
- ACC-16 A written plan says what to do when data about persons or a key got out: stop it, change the key, find out who is affected, tell the data protection office within 72 hours when persons are at risk, tell the persons, write down what happened.
  Status: new
  Source: owner https://claude.ai/code/project/chan_01EeepAbybjno9DsptJWdutu?thread=cmsg_01EeepAbybjno9DsptJWdutuAfQtRSENqu2QiQN8J6HPtB, proposal

#### Module: Measures and KPIs

##### Feature: One indicator, one definition

- KPI-01 Every KPI has one definition in Polish and English, one unit, one main frequency, one place in the subject tree and its source series. A KPI without one of them stays a draft. Two KPIs never share a meaning.
  Status: change
  Source: R-123, issue #2184, issue #2209, issue #1071, existing GP-17, existing GP-18, existing GP-27, existing GP-104, existing GP-144 to GP-150
- KPI-02 Every KPI states in one sentence which question it answers.
  Status: new
  Source: existing docs/domains, R-7, proposal

##### Feature: Rule for adding up

- KPI-03 Every measure says whether it may be added up over areas and over time. Shares, rates and indices never are. Where nothing is stated, adding up is not offered. No screen, file or program of the product can show a total the rule forbids.
  Status: change
  Source: R-129, issue #2509, existing GP-128, existing GP-143
- KPI-04 A total of a group in which members are missing says how many are missing. When more than 20 percent of the members are missing, no total is shown.
  Status: new
  Source: R-131, proposal

##### Feature: Names in plain words

- KPI-05 Every KPI has a plain name in Polish and English and the publisher's number of decimals. A name that contains only the publisher's code is refused.
  Status: change
  Source: R-125, R-128, issue #2074

##### Feature: Several publishers side by side

- KPI-06 The same indicator from several publishers is one KPI with one series per publisher. The series are never mixed or averaged. A written rule says which publisher is shown first.
  Status: change
  Source: issue #2592, issue #2148, existing GP-24

##### Feature: Calculated measures

- KPI-07 A calculated measure (real wages, share of GDP, per inhabitant) is defined from other measures. Its formula and its inputs are visible. Inputs have the same area and period; a missing input gives no value, never an estimate.
  Status: change
  Source: R-127, issue #2074, existing GP-24

##### Feature: Key figures an expert expects

- KPI-08 The key figures listed in `docs/domains` exist as KPIs: consumer prices by GUS, core inflation, quarterly GDP, reference and real interest rate, deficit and debt, real wages, registered unemployment, fertility, life expectancy by sex. A list shows which are missing and why.
  Status: change
  Source: existing docs/domains, issue #2074
- KPI-09 Monthly activity figures exist as KPIs: industry, construction, retail sales, business climate.
  Status: change
  Source: issue #2074

##### Feature: Status by rule

- KPI-10 A script decides whether a KPI is a draft or published: it is published when it has both definitions, a unit, a subject, a source series, a possible range, settled terms and a good comparison with the publisher. The owner can hold back a single KPI with a reason. The first switch waits until the owner has seen the list.
  Status: change
  Source: R-124, R-138, issue #3733, issue #1101, issue #2515, issue #2516, issue #2517, existing GP-06, existing GP-32
- KPI-11 A published KPI that no longer meets a condition stays visible for 14 days with a warning, is reported, and then becomes a draft.
  Status: new
  Source: R-154, issue #3733, proposal

#### Module: Catalogue and origin

##### Feature: Search

- CAT-01 One search covers sources, tables, columns, dimensions and KPIs, in Polish and English, also by part of a word. Results can be filtered by layer, source, subject and state, and their number is always shown, also when it is 0.
  Status: change
  Source: R-136, R-141, R-144, R-146, issue #1081, existing DP-08, existing DP-18

##### Feature: Origin in both directions

- CAT-02 For every KPI, table and source the catalogue shows, one step at a time, what it is made from and what is made from it, from the publisher's file to the published file.
  Status: change
  Source: R-134, R-137, R-139, issue #1123, issue #1081, existing DP-18
- CAT-03 Before a table or KPI is changed or removed, a script lists everything that depends on it. A published KPI that depends on it stops the removal.
  Status: new
  Source: R-140, proposal

##### Feature: State per source and layer

- CAT-04 For every source the state of each layer is shown, worked out from facts.
  Status: built
  Source: issue #833, issue #3709, existing ops/tracker.py

##### Feature: Freshness

- CAT-05 Every table shows the date of the publisher's data, the date of our last check and the date of the last change.
  Status: change
  Source: R-81, issue #1099, existing GP-25

##### Feature: One list for all readers

- CAT-06 Persons, programs and AI assistants read the same list of what exists, made in every build from the settings and tables. No second list is kept.
  Status: new
  Source: R-133, R-142, issue #1099, issue #1084

##### Feature: Is it used

- CAT-07 For every table and KPI the catalogue shows how often it was read in the last 90 days, by kind of reader (portal, explorer, file, program). No person, address or query text is recorded.
  Status: new
  Source: proposal, R-7

#### Module: Published data and access

##### Feature: Files for readers

- PUB-01 After a build the platform writes files of the newest values, the series, the borders, the catalogue and the calendar, in the described form. Every number is read back and compared with Gold.
  Status: built
  Source: R-149, existing GP-19 to GP-22, existing GP-25, existing docs/published.md
- PUB-02 The form of the files has a version. New fields may be added; a removal or a new name needs a new version, and the old one stays for at least 90 days after a notice in the files.
  Status: change
  Source: R-153, R-154, R-156, R-159, existing GP-24, existing GP-26
- PUB-03 The key of a KPI, an area and a source never changes and is never used again for something else.
  Status: built
  Source: R-157, R-164, existing GP-26
- PUB-04 Half-yearly KPIs are published with the half-year as their own frequency.
  Status: new
  Source: existing GP-71, existing GP-84, proposal

##### Feature: One run is one set

- PUB-05 All files of one run belong together. The last file written lists them with size and SHA-256; a reader that follows the list never sees two runs mixed. The set before stays readable for 24 hours. A run that stops half way changes nothing for readers.
  Status: new
  Source: R-149, R-155, R-166
- PUB-12 For 24 hours after a run the owner can put the set of published files before it back with one step.
  Status: new
  Source: owner https://claude.ai/code/project/chan_01EeepAbybjno9DsptJWdutu?thread=cmsg_01EeepAbybjno9DsptJWdutuAfQtRSENqu2QiQN8J6HPtB, proposal

##### Feature: Terms and credit with every number

- PUB-06 Every published KPI carries the complete credit line, the link to the terms and the link to the publisher's page. A KPI without them is not published.
  Status: change
  Source: R-107, R-148, R-163, R-170, existing GP-04
- PUB-07 Every published KPI carries facts on its quality: newest period, date of the publisher's data, date of our last check, late or not, missing periods, known breaks in the series. A fact we do not know is empty and says why.
  Status: new
  Source: R-165, R-81

##### Feature: Account of changes

- PUB-08 A file lists every change of a published value with the old value, the new value, the date and the reason.
  Status: change
  Source: R-160, R-162, issue #1084

##### Feature: Access for programs and AI

- PUB-09 Programs and AI assistants with a key of the owner can do three things and nothing else: search the list, describe a measure, get its values. Every value comes with unit, period, area, status, date and source.
  Status: new
  Source: R-150, R-151, R-158, R-167
- PUB-10 Such a request returns at most 10,000 values. When there are more, the answer says how many and how to get the next part. A wrong name is answered with the nearest names that exist. A forbidden total is refused with the reason.
  Status: new
  Source: R-150, R-157, proposal

##### Feature: Datasets for other people

- PUB-11 Later, chosen datasets are offered to other people as a table file with a description file beside it: columns, units, terms, credit, version. Only the owner decides which and when.
  Status: new
  Source: R-142, R-152, R-168, R-169, proposal

#### Module: Owner's portal

##### Feature: Files and tables of all layers

- POR-01 The owner can walk through folders, original files and tables of all layers in a tree, open them, download them and copy their path.
  Status: built
  Source: R-171, R-187, existing DP-04, existing DP-07, existing DP-09, existing DP-10, existing DP-12, existing DP-19, existing OP-23
- POR-02 A preview of a table shows the first 100 rows and says that it is a preview, with the number of rows of the whole table.
  Status: change
  Source: R-186, R-190
- POR-03 The page of a table shows what one row is, the columns with type, meaning and share of empty values, the source, the terms, the last change, the checks with their last result, and what it is made from and used for.
  Status: new
  Source: R-135, R-172, R-185, issue #1081

##### Feature: SQL, export, saved queries

- POR-04 The owner can write SQL over all layers with suggestions, in several tabs, run all or a part, and stop a query. Queries can be saved, and saved queries can be taken out and brought in as one file.
  Status: built
  Source: R-109, issue #19, issue #841, issue #3751, existing DP-05, existing DP-13, existing DP-14, existing DP-15, existing DP-16, existing DP-17
- POR-05 A line under a result shows the state, the time, the number of rows and columns, and whether the result was cut and at which row. Numbers stand to the right; the header stays in view; a column can be sorted, filtered and summarised. An empty result, a running query and an error look different.
  Status: change
  Source: R-174, R-178, R-188, R-189, R-191, R-192, R-194, existing DP-13
- POR-15 The portal in use writes nothing about its inner work into the console of the browser, only warnings and errors. The check refuses anything else.
  Status: change
  Source: owner https://claude.ai/code/project/chan_01EeepAbybjno9DsptJWdutu?thread=cmsg_01EeepAbybjno9DsptJWdutuAfQtRSENqu2QiQN8J6HPtB, proposal
- POR-06 A result can be saved as CSV, Parquet, JSON or Excel. The part that writes Excel files has no known weakness of level high or critical. Above 1,000,000 rows Excel is not offered, with the reason.
  Status: change
  Source: R-241, issue #3580, existing DP-14
- POR-07 Leftovers go: the tab for old reviews, the second catalogue, the loading of files from an internet address, parts loaded from other servers.
  Status: change
  Source: issue #1084, issue #3751, existing DP-20, existing DP-23 to DP-25

##### Feature: Health page

- POR-08 One page shows the health of the whole platform. Each source and table has one state, the worst of its last run, its freshness and its checks: good, late, failed, on hold. A state always has a word, a shape and a colour.
  Status: new
  Source: R-83, R-96, R-99, R-196, issue #833, owner https://claude.ai/code/project/chan_01EeepAbybjno9DsptJWdutu?thread=cmsg_01EeepAbybjno9DsptJWdutuQd8gX1mDLCGSnarC5nHb57
- POR-09 The top of the page answers three questions: is everything all right, what is broken or late, what waits for the owner. Each entry says since when and what to do. When nothing waits, the page says so.
  Status: new
  Source: R-88, R-195, R-176, issue #1063
- POR-10 A state that could not be read is shown as not known, with the time of the last known one. It is never shown as good.
  Status: new
  Source: R-178, proposal

##### Feature: Page per source

- POR-11 From the health page each source opens: publisher, terms, tables with rows, last write, freshness, the last 10 runs, refused files, share of its series in Gold. One page serves all sources and is made from the settings and the records.
  Status: new
  Source: R-84, issue #1081, issue #1136, issue #1148, issue #1155, issue #1161, issue #1168, issue #1173, issue #1180, issue #1187, issue #1193

##### Feature: Runs without reading logs

- POR-12 A grid shows sources as rows and the last 12 weeks as columns, with the result of each run. A cell opens the run: its steps, its times and the reason of a failure in plain words, with a link to the log.
  Status: new
  Source: R-97, R-98, R-177, issue #1124

##### Feature: Copy into Excel

- POR-13 A selection or a whole result can be copied and pasted into Excel in the Polish setting: columns stay apart, numbers arrive as numbers with a decimal comma. A switch chooses the point instead.
  Status: change
  Source: existing DP-13, existing DP-21, proposal

##### Feature: Help and privacy

- POR-14 A short guide in the portal says for each of its places what it is for and how the most usual task is done there. Every page leads to it.
  Status: new
  Source: owner https://claude.ai/code/project/chan_01EeepAbybjno9DsptJWdutu?thread=cmsg_01EeepAbybjno9DsptJWdutuAfQtRSENqu2QiQN8J6HPtB, proposal
- POR-16 A page of the portal says which data about its reader is kept, where, how long and what for, and how it is deleted.
  Status: new
  Source: owner https://claude.ai/code/project/chan_01EeepAbybjno9DsptJWdutu?thread=cmsg_01EeepAbybjno9DsptJWdutuAfQtRSENqu2QiQN8J6HPtB, proposal

#### Module: Data explorer

##### Feature: One list of measures

- EXP-01 The explorer opens with one list of all measures from all sources, published KPIs first. It can be searched by words and filtered by subject, publisher, area level, frequency and years covered. No SQL is needed anywhere in the explorer.
  Status: new
  Source: R-126, R-133, R-203, R-208, issue #924, owner https://claude.ai/code/project/chan_01EeepAbybjno9DsptJWdutu?thread=cmsg_01EeepAbybjno9DsptJWdutuQd8gX1mDLCGSnarC5nHb57
- EXP-02 A measure shows its definition, unit, publisher, terms, frequency, first and last period, areas and breakdowns before any value is loaded.
  Status: new
  Source: R-125, R-205, issue #924

##### Feature: Choose and see a table

- EXP-03 A chosen measure opens at once with a sensible table: newest 10 periods, Poland and its voivodeships or, without them, the countries of the EU, and totals of all breakdowns.
  Status: new
  Source: R-214, issue #924
- EXP-04 Title, selection and table are on one screen. The user changes areas, periods and breakdowns; the table changes after "Show", not after each click. A combination without data is marked before it is chosen.
  Status: new
  Source: R-207, R-213, R-215, R-217
- EXP-05 Each of area, period, breakdown and measure can be put in rows or columns by dragging, and also by keyboard.
  Status: new
  Source: R-200, R-215, R-211
- EXP-06 Up to 10 measures can stand in one table when they share area and period. Each column shows its own unit and publisher.
  Status: new
  Source: R-198, issue #924
- EXP-07 Codes for missing, secret, provisional and estimated values are visible in the table and explained below it. A total appears only where the rule of the measure allows it.
  Status: new
  Source: R-41, R-129, R-202
- EXP-08 A table has at most 400,000 cells. Above that the explorer says how many were asked for and which choice would make it smaller; it loads nothing.
  Status: new
  Source: R-201, R-204, R-209

##### Feature: Compare publishers

- EXP-09 For an indicator that several publishers give, one click puts their series side by side, with the difference and each publisher's definition.
  Status: new
  Source: issue #2592, R-147

##### Feature: Export

- EXP-10 What the user sees can be saved as Excel and CSV, or copied. The file holds the credit line, the units, the codes and their meaning, the date and the link to the same view.
  Status: new
  Source: R-199, R-241, issue #924

##### Feature: The same view again

- EXP-11 Every view has an address that opens the same choice again, also after new data has arrived. If a chosen part no longer exists, the page says which.
  Status: new
  Source: R-218, issue #924

##### Feature: Private first

- EXP-12 The explorer is open only to accounts on the owner's list. It is built so that it can be opened to everyone later without being rebuilt: values whose terms are not settled carry a mark from the first day and are left out by one setting.
  Status: new
  Source: R-101, owner https://claude.ai/code/project/chan_01EeepAbybjno9DsptJWdutu?thread=cmsg_01EeepAbybjno9DsptJWdutuQd8gX1mDLCGSnarC5nHb57

#### Module: Topics

##### Feature: Headlines

- TOP-01 From news outlets only title, link, outlet, language and time are kept in the tables.
  Status: built
  Source: R-225, R-226, existing docs/topics.md, existing GP-158

##### Feature: Counts and page views

- TOP-02 For every topic the daily number of articles and the daily views of its Wikipedia articles are collected.
  Status: built
  Source: R-220, R-221, existing docs/topics.md

##### Feature: Match by lists of words

- TOP-03 A headline is matched to topics by written lists of words. A warning appears when fewer than 10 or more than 90 percent of the headlines of a week match.
  Status: built
  Source: existing docs/topics.md, existing warehouse/seeds/topic_keyword.csv, existing GP-159

##### Feature: Rank by a written rule

- TOP-04 A topic is hot when its share of all headlines, of all articles and of page views is above its own usual level of the last 90 days. Shares are used, not raw counts, so a day with more news makes no topic hotter. Ranks exist per day, week, month, quarter and year.
  Status: change
  Source: R-219, R-222, R-223, R-224, issue #2597, existing GP-160

##### Feature: Link to KPIs

- TOP-05 Each topic names the KPIs that measure it. A topic without a KPI says so.
  Status: built
  Source: existing docs/topics.md, existing GP-23, existing GP-161

##### Feature: Visible to the owner

- TOP-06 The explorer has a page of topics for the owner: a ranked list for the chosen period with the growth against the usual level, up to 5 headlines with links, and the linked KPIs with their newest value. Topics are in no public file.
  Status: new
  Source: R-227, R-228, R-229, issue #2597, owner https://claude.ai/code/project/chan_01EeepAbybjno9DsptJWdutu?thread=cmsg_01EeepAbybjno9DsptJWdutuQd8gX1mDLCGSnarC5nHb57

#### Module: Research kit

##### Feature: One tidy file

- KIT-01 From any KPIs, areas and years the owner gets one file with one row per area and period and one column per variable, as CSV and Parquet. From the first click to the file takes less than 5 minutes.
  Status: new
  Source: R-236, R-38, issue #2731
- KIT-02 When frequencies differ, the user chooses how the finer one becomes the coarser one, from the ways the rule of the measure allows. The codebook records the choice.
  Status: new
  Source: R-129, R-233, proposal

##### Feature: Codebook and citation

- KIT-03 The file comes with a codebook: name, label, unit, source, terms, load date, codes for missing values and share of missing values per column. A citation and a description file that programs can read are added.
  Status: new
  Source: R-231, R-233, R-237, R-238, R-240, issue #2731
- KIT-04 The same choice can be made again from its address. The kit names the date of the data, so that a later file can be told from an earlier one.
  Status: new
  Source: R-164, R-237, proposal

##### Feature: Neighbours for spatial analysis

- KIT-05 The neighbours of voivodeships, counties and communes are offered as a file, with the length of the shared border and a mark for areas that touch only in a corner. The codebook explains the difference.
  Status: change
  Source: R-235, issue #2739, existing GP-97

##### Feature: First published values

- KIT-06 For about 50 main series every value ever loaded is kept with the date we first saw it and the date it was replaced. They are never deleted. Earlier values are filled in from the original files still in the Archive.
  Status: new
  Source: R-4, R-23, R-230, R-232, R-234, issue #2731

##### Feature: Starter notebook and reading list

- KIT-07 A notebook opens one kit file, checks it and draws a first picture. A list names papers and datasets on regional differences, each with a link.
  Status: new
  Source: R-239, issue #2731, proposal

##### Feature: Ready analyses

- KIT-08 Ready analyses answer one question each: what is the trend without the season, do two series move together, do regions grow closer, what does a simple forecast say. Each states its question, method, data, limits and the result in one plain sentence.
  Status: new
  Source: R-234, issue #2074, proposal
- KIT-09 The first theme is: what explains the differences between regions in Poland and in the EU.
  Status: new
  Source: issue #2074, proposal

#### Module: Storage and cost

##### Feature: How long each layer is kept

- STO-01 A written rule per layer says how long it is kept. Receipts, first published values and decisions are kept for good. Original files are kept until the owner has seen, per source, how much space a rule would free; without a yes per source nothing is deleted.
  Status: change
  Source: R-27, issue #822, existing BR-20
- STO-02 Original files are not deleted from the Archive before the values of KIT-06 are safe. The storage itself refuses to delete an original file in the Archive that is younger than 90 days.
  Status: new
  Source: R-21, R-23, issue #2731

##### Feature: Second copy

- STO-09 A second copy of every original file and receipt stands at another provider, so that losing the account of the first one loses no file. It is brought up to date once a week and never deletes by itself. Once a month one file is read back and compared. It stands in Google Drive, in the plan that the owner pays anyway, so it costs nothing more; it stops growing, with an alert, before less than 500 GB of this plan are free.
  Status: new
  Source: owner https://claude.ai/code/project/chan_01EeepAbybjno9DsptJWdutu?thread=cmsg_01EeepAbybjno9DsptJWdutuAfQtRSENqu2QiQN8J6HPtB, proposal

##### Feature: Hard stop

- STO-03 Requests to the table catalogue are counted. At 900,000 in a billing month everything that sends them stops; only the owner lifts the stop.
  Status: built
  Source: R-246, R-247, issue #3697, existing OP-06, existing OP-19, existing OP-20

##### Feature: Removal of leftovers

- STO-04 Old table versions and files that belong to no table are found every week. Nothing younger than 48 hours is touched. Tasks that delete only report until they get the exact approval. A clean-up that would remove more than half of a layer stops.
  Status: change
  Source: R-243, R-244, R-248, issue #1080, existing OP-05, existing OP-24, existing OP-25, existing OP-27

##### Feature: Monthly report

- STO-05 Once a month one page shows storage, requests, computing time and cost, by cause, against the month before, with a forecast. Our count is compared with the provider's; a difference above 10 percent is reported.
  Status: new
  Source: R-245, R-249, R-250, issue #1121, issue #1080, issue #3133
- STO-06 On a day with more than three times the usual number of requests the owner gets an alert the same day.
  Status: new
  Source: R-242, R-245, proposal

##### Feature: No wasted requests

- STO-07 A run reads each receipt and each table description at most once, not once per step.
  Status: change
  Source: issue #3133, issue #3697, existing OP-16

##### Feature: Open formats

- STO-08 Files, tables and rules are in open formats (Parquet, Iceberg, SQL, Python).
  Status: built
  Source: R-32, existing docs/architecture.md

#### Module: Repository and documents

##### Feature: Settings the owner can read

- DOC-01 Everything the owner may want to change (sources, schedules, lists, KPIs, limits) is in plain settings files, apart from the code. Every shared list is described.
  Status: built
  Source: R-255, existing docs/quality.md, existing SH-01 to SH-163

##### Feature: One place for every fact

- DOC-02 A fact is written once; other places link to it. Terms are only in the terms list. Lists that a script makes are not edited by hand.
  Status: change
  Source: issue #3708, existing PD-01 to PD-03, existing PD-05, existing PD-06

##### Feature: Documents and decisions

- DOC-03 Documents go from general to detailed. Each decision has a number, a date, a reason and who decided.
  Status: built
  Source: R-251, R-252, R-256, existing PD-10, existing docs/decisions.md
- DOC-04 This specification stays true: a change of behaviour changes the requirement in the same pull request, and a script finds program files that no requirement names.
  Status: new
  Source: R-254, R-257, proposal

##### Feature: Rules checked before a merge

- DOC-05 Before a merge scripts check the rules of the repository, the links, the settings and that all models can be built.
  Status: built
  Source: R-253, existing OP-34, existing docs/quality.md
- DOC-06 Only a change with all checks green can be merged, and only as one commit. A change of a KPI shows its numbers before and after.
  Status: change
  Source: R-75, issue #1566, issue #1117, issue #1110

##### Feature: Answers in plain words

- DOC-07 The owner reports a problem or wish in a short form and gets an answer in plain words: what was found, what will happen, what the owner has to do.
  Status: change
  Source: issue #837, existing .github/ISSUE_TEMPLATE

##### Feature: No leftovers

- DOC-08 Descriptions of earlier ways of working (AI team, sprints, generated backlog, first trials) are removed, together with the tools that served only them. One document says how work is done.
  Status: change
  Source: issue #837, existing PD-04, existing PD-07 to PD-09, existing PD-11, existing OP-30 to OP-32, existing OP-35

### 3.3 Usability requirements
- USE-01 Portal and explorer meet WCAG 2.2 level AA: everything works by keyboard, focus is visible, text has a contrast of at least 4.5 to 1, targets are at least 24 by 24 pixels, tables have a caption, messages are announced. A script checks it before a merge; the list of old exceptions ends empty.
  Status: change
  Source: R-179, R-180, R-181, R-182, R-183, R-184, issue #2564, existing DP-26
- USE-02 All screens work in the newest versions of Chrome, Edge, Firefox and Safari, from a width of 1,024 pixels. The health page also works on a phone, from 360 pixels.
  Status: new
  Source: R-212, proposal
- USE-03 A message says what happened, what it means and what to do, in plain words. Codes and technical details are behind "Details".
  Status: change
  Source: R-176, R-195
- USE-04 After 1 second of waiting something shows that work goes on; after 10 seconds it shows how far it is, or offers to stop.
  Status: change
  Source: R-175, R-193
- USE-05 The explorer shows names of measures, areas and breakdowns in Polish and English. The user switches the language on every page.
  Status: new
  Source: issue #2074, proposal
- USE-06 All screens use one set of colours, type, spacing and parts, in light and dark.
  Status: change
  Source: issue #1125, issue #1082, existing DP-21, existing DP-22

### 3.4 Performance requirements
Times are measured on a home connection of 50 Mbit/s with an ordinary laptop, as the 95th of 100 tries.
- PER-01 Health page, first page of the explorer and any search answer appear within 2 seconds.
  Status: new
  Source: R-175, proposal
- PER-02 A table of the explorer with up to 10,000 cells appears within 3 seconds, with up to 400,000 cells within 15 seconds.
  Status: new
  Source: R-201, R-209, proposal
- PER-03 An answer to a program (search, describe, get up to 10,000 values) takes at most 3 seconds.
  Status: new
  Source: proposal
- PER-04 A build of what changed ends within 60 minutes, a full build within 3 hours.
  Status: change
  Source: R-95, existing warehouse/warehouse.yaml, proposal
- PER-05 All sources of a week together use at most 600,000 table catalogue requests a month, so that a third of the limit is free for repairs.
  Status: change
  Source: issue #3697, proposal

### 3.5 Logical database requirements
Kept are: source, original file with receipt, table, series, value, area, period, unit, organisation, holder of public office, classification, measure, KPI, terms, run, check, alert,
topic, first published value. The structure of facts and dimensions is the one approved in `docs/model.md`. How long each is kept: STO-01, STO-02 and OPS-08.
Quality of the data, after the characteristics of ISO/IEC 25012:
- DAT-01 Complete: 100 percent of the series that are not left out by a written reason are in Gold.
  Status: change
  Source: R-80, issue #3661
- DAT-02 Correct: for published KPIs at least 99 percent of the values compared with the publisher are equal after rounding; every difference is explained.
  Status: new
  Source: R-80, R-82, issue #1109, proposal
- DAT-03 Consistent: no doubled series and period in any fact table; every value points to an area, a period, a unit and a source that exist.
  Status: change
  Source: R-66, R-80, issue #803, issue #2217, existing docs/model.md
- DAT-04 Current: 95 percent of the published KPIs have the publisher's newest value within 8 days.
  Status: new
  Source: R-81, proposal
- DAT-05 Traceable: from every value in Gold the original file can be named.
  Status: change
  Source: R-33, R-80, issue #3725

### 3.6 Design constraints
- The structure and the names of Gold (four kinds of tables) are decided by the owner, 10 Dec 2026.
- Storage and tables stay at Cloudflare R2, computing at GitHub Actions, as long as they are the cheapest way that works.
- Settings are in files the owner can read; the running platform uses no AI.
- History of values is not kept in the tables; the only exception is the small table of first published values (KIT-06), a proposal of this specification.
- The structure and names of a published key do not change (PUB-03).

### 3.7 Standards compliance

| Rule | What it asks here | Requirements |
| :--- | :--- | :--- |
| Terms of every publisher, Creative Commons licences | credit, link, note of changes, same terms where asked | ACC-03 to ACC-07, PUB-06 |
| Polish act on open data and reuse, 2021 | source, time made and obtained, note on processing | ACC-05 |
| Protection of databases in the EU | terms per dataset, not only per value | ACC-04 |
| GDPR | only necessary personal data, a stated reason | ACC-08, DIM-12 |
| Copyright of press publishers | title and link only; not public | TOP-01, TOP-06 |
| RFC 9309 and 9110 | robots.txt, name in every request, waiting when told | FET-08, FET-09 |
| WCAG 2.2 AA | screens for everyone | USE-01 |
| NUTS 2027, NACE 2.1 | new versions beside old ones | DIM-03, DIM-09 |
| ISO/IEC 25010, ISO/IEC 25012 | used as lists to check that nothing is forgotten; no conformance is claimed | 3.3 to 3.8 |

### 3.8 Software system attributes

#### Compatibility
- COM-01 A saved file opens in the Polish and the English Excel, in Power BI and in Python without a manual correction of columns, decimals or letters.
  Status: new
  Source: R-40, R-168, proposal

#### Reliability
- REL-01 The published files and the portal can be read on at least 99.5 percent of hourly checks in a month. A failed run of the platform never makes them unreadable.
  Status: new
  Source: R-89, proposal
- REL-02 After a loss of the tables the newest state is back within 7 days from the original files. Files of the last week may have to be fetched again.
  Status: change
  Source: R-31, issue #837, proposal

#### Security
- SEC-01 No request without a valid, allowed account gets any private data. A script proves it for every route of the portal and of the access for programs, before a merge and once a day in production.
  Status: change
  Source: R-111, R-117, existing DP-01, existing DP-06

#### Maintainability
- MNT-01 A change of one source, one KPI or one screen touches only its own files and the shared lists. No program file is longer than 500 lines; the two that are far longer (`warehouse/observations.py`, `ops/repo_check.py`) are divided before they are changed.
  Status: change
  Source: R-257, issue #3408, proposal

#### Flexibility
- FLX-01 Only one part of the program knows the storage provider and one the table catalogue. A trial copies one source to another provider with the same open formats.
  Status: change
  Source: R-255, existing docs/architecture.md, proposal

#### Safety
Not applicable: no person, animal or thing depends on the product at the moment of use. Wrong numbers are handled in Data quality.

### 3.9 Operation, maintenance and retirement
- RUN-01 Parts of others that the product uses are renewed once a week by a proposal that the checks confirm; none is older than 12 months without a written reason.
  Status: change
  Source: R-102, existing .github/dependabot.yml, proposal
- RUN-02 A source that ends or is parked keeps its data, marked as ended with the date. Its KPIs stay readable and are no longer called late.
  Status: new
  Source: R-86, issue #2567, proposal
- RUN-03 If the whole product ends, a written step list says how to take out all tables and original files in open formats, how to stop every scheduled run, and how to end the paid service.
  Status: new
  Source: R-32, proposal

## 4. Verification

| Requirements | How they are proven |
| :--- | :--- |
| built | the record in `brownfield/` names the evidence; the checks of a pull request keep them true |
| Fetching, Loading | a small stored sample of a real file and a server that imitates the publisher: refusal, waiting, broken file, no new data |
| Cleaning, Shared dimensions, Facts, Data quality | the changed tables are built from a small sample in a separate temporary store before the merge; exact values are compared |
| Measures and KPIs | comparison with the publisher (QUA-04) and numbers before and after a change (DOC-06) |
| Operations, Storage and cost | made-up histories of runs and counts; then the record of one real week |
| Portal, Explorer, Topics | a script clicks through every screen in a browser: normal, empty, waiting, error, cut result; comparison with the approved pictures; accessibility check |
| Access | a script asks every route without a pass, with an expired one and with one made for something else |
| Speed and reliability | a weekly measurement, shown on the health page |
| Documents | scripts for links, double text and files without a requirement |

Small tests of single functions are not asked for (owner, 26 Dec 2026).

## 5. Supporting information

### Weak points of this specification
- 57 of 222 requirements rest partly or only on a proposal of the architect, above all the numbers in 3.4 and 3.8 (speed, size, availability), the limits of
  the checks (1, 20 and 0.5 percent) and the days of waiting. No source gives them; they are to be corrected after the first measurements.
- Tables are at one provider, Cloudflare. Only the original files get a second copy elsewhere (STO-09); losing the account would mean making all tables again from it, within 7 days (REL-02).
- Four of the things most wanted (classifications, organisations, events, the explorer) do not exist at all today.
- A script checks that every requirement has a source, not that the source really supports it.
- "built" means that the behaviour record or the code shows it. It was not tested again for this text.

### Decided by the architect, with the reason

| Question | Decision | Reason |
| :--- | :--- | :--- |
| Newest file cannot be loaded | the last good version stays (LOA-06) | one bad file must not empty a table |
| First published values | kept for about 50 series, in one small table (KIT-06) | publishers do not keep them, and every week without it loses some |
| Deleting from the Archive | nothing is deleted without a yes per source (STO-01) | deleting cannot be undone, and the size is not known yet |
| Publisher cannot be reached | on hold after 3 weeks, not parked (FET-10) | it returns by itself, and one alert replaces many |
| Broken lines in a very large file | up to 10 left out and counted (FET-05) | one broken line must not stop millions |
| Eurostat times such as 1:35 | minutes (CLE-02) | today these values are empty |
| Share-alike data | only in files of its own (ACC-07) | mixed files would pass the terms on to everything |
| Import from an internet address in the portal | removed (POR-07) | not used, and it opens a door |
| Second copy at Backblaze B2 | not in the product | it would cost about 0.80 USD a month; Google Drive is in a plan that the owner pays anyway |
| Own key for encryption | not in the product | the storage encrypts by itself, and an own key that is lost would lose all files |
| Record of sign-ins | stays at the sign-in service; only daily numbers leave it (ACC-11) | the record holds accounts, and the repository is public |
| Limit of the explorer | 400,000 cells (EXP-08) | the highest limit found at a statistical office |

### Not checked
- How long the sign-in service keeps its record depends on its plan: 24 hours on the free one (its documentation, read 28 December 2026). A count once a day fits every plan. Whether attempts of accounts that are not on the list are in it is the first step of the issue for ACC-11.
- On 28 December 2026 the private way to report a weakness was switched off in this repository (ACC-14), although SECURITY.md names it. Only the owner can switch it on.
- The clauses of the ISO standards were not read; only their section names are used.
- Speeds in 3.4 are targets; today's speeds were not measured.
- Whether the provider's price page (a free amount of requests a month) or its support (no free amount) is right.
