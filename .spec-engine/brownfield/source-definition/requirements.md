# Source definition: baseline requirements (draft)

Module: how a data source is defined in zohelo-data. Scope: the register (`ingestion/register/`), the source
declarations (`ingestion/sources/`), `ingestion/common/register.py`, `ingestion/common/lineage.py` and the checks
that enforce them. Extractors, loaders and the rest of `ingestion/common/` are separate modules.

Tags: `observed` = a file, check or run supports it. `inferred` = AI reading. `confirmed` = the owner said so;
only the owner sets it (owner decisions already recorded in `docs/decisions.md` are cited, not re-tagged).
Enforced by: the check that fails when the rule is broken; "nothing" means the rule is only written down.
Line numbers are those of the commit in `inventory.md`. Open points are in `questions.md` (Qn).

On 22 Dec 2026, `python run.py schedule --check` reported 154 schedules and 0 problems, and the `register`,
`source_declarations`, `full_rebuild` and `optional_parents` checks of `ops/repo_check.py` reported 0 problems
(`observed`, local run).

## 1. Register entry

### SD-REG-01 One candidate source, one file `observed`
- Given a candidate source
- When it is registered
- Then it is one YAML mapping in `ingestion/register/<id lower>.yaml`
- And the file name equals the id in lower case, ids are unique and the old single register file does not exist

Evidence: `ingestion/common/register.py:29`, `ops/repo_check.py:832`, decision D42. Enforced by: `repo_check` (register, run under `configuration`).

### SD-REG-02 Required classification `observed`
- Given a register entry
- When the repository is checked
- Then `status` is one of 4 allowed values (the owner's decisions), `family` is A to K, `kpi` is a boolean and `short_name` has 1 to 40 characters
- And `domains` is a non-empty list of distinct domain keys of `warehouse/seeds/domain.csv`

Evidence: `ops/repo_check.py:814-884`. Enforced by: `repo_check` (register, run under `configuration`). The other research fields (access,
licence, research, ingestion, modelling, updates, coverage, granularity) are present in all 218 entries
(`observed`, `inventory.md`) but the check does not require them (`observed`).

### SD-REG-03 Status is a decision; the stage is worked out `confirmed`
- Given a register entry
- When its status is set
- Then it is `registered`, `reviewing`, `approved` or `parked` (reason first in `research.blockers`)
- And how far an approved entry has got is reported by `ops/source_status.py` from the declaration, the scheduled
  runs and the licence, with the evidence

Evidence: `ops/source_status.py`, `docs/sources.md`. Enforced by: `repo_check` (register). Owner, 22 Dec 2026
(Q2, #3709).

### SD-REG-04 Licence record `confirmed` (mandatory) + `observed`
- Given a reviewed entry
- When its terms are recorded
- Then `licence.notes` starts with `Terms:` and gives the terms URL and attribution, or quotes the pages read

Evidence: `.github/backlog/stages.yaml` stage 1, `docs/playbook.md`. Enforced by: `repo_check` (register): `Terms:` on
`approved` and on every onboarded entry, not the URL or attribution inside it. The owner confirmed on 22 Dec 2026 that the terms record
is mandatory (Q3). The licence itself is recorded only in `source.csv`/`licence.csv`, and `repo_check` fails a
register `licence.status` (#3708).

### SD-REG-05 Parked entries `observed`
- Given an entry with status `parked`
- When the backlog is synchronised
- Then no Epic is generated and its open issues are closed as not planned
- And the entry stays in the register with the reason

Evidence: `ops/backlog_sync.py:174-181`, decision O61. A source is never parked for a technical reason (O44,
written rule; nothing enforces it). Two parked entries keep a declaration (`senat`, `opendata_org`) with no
schedule (`observed`). The owner confirmed on 22 Dec 2026 that a stopped source keeps its declaration, without a schedule (Q4).
Enforced by: `repo_check` (register): a parked entry states why, a source with only parked entries has no schedule,
and a declaration without a schedule says why.

## 2. Source declaration

### SD-DEC-01 Link between register and declaration `observed`
- Given a declaration `ingestion/sources/<source>.yaml`
- When the repository is checked
- Then at least one register entry names it in `source_system`
- And every `source_system` named by the register has a declaration and a `source.csv` row whose `register_id` is one of those entries

Evidence: `ops/repo_check.py:886-922`. Enforced by: `repo_check` (register, run under `configuration`). 14 declarations serve several entries
(`observed`).

Definition (`confirmed`, 22 Dec 2026): one declaration is one source; the register entries that name it are the
origins it covers (Q5).

### SD-DEC-02 Identity and key set `observed`
- Given a declaration
- When it is checked
- Then `source_system` equals the file name, is lower-case letters, digits and `_`, and is not `platform` or `scheduler`
- And `source_system`, `description`, `landing`, `bronze` and `activities` are present and no key outside the documented set is used

Evidence: `run.py:188-231`. Enforced by: `run.py schedule --check`.

### SD-DEC-03 Extraction strategy `observed`
- Given a source
- When its route is declared under `extraction`
- Then only `initial`, `production`, `incremental_policy`, `schedule`, `kind`, `bulk_file` and `excluded` are allowed
- And `kind: bulk_file` needs files with `entity` and exactly one of `url`, `url_from`, `manual`
- And every `excluded` entity has an `id` and a `reason`

Evidence: `run.py:206-262`, `docs/landing.md`. Enforced by: `run.py schedule --check`. The values of `initial`,
`production` and `incremental_policy` are not checked (`observed`). 67 of 148 use the shared `bulk_file`
pattern; the others have their own extractor package (`observed`).

### SD-DEC-04 Layer lineage `observed`
- Given a declaration that lists `bronze`, `silver` and `gold` tables
- When it is checked
- Then each table carries the namespace of its layer (`gold` or `gold_stage` for Gold)
- And each `bronze` table is a dbt source table and each dbt Silver model belongs to exactly one source

Evidence: `run.py:263-267`, `ops/repo_check.py:671`. Enforced by: both checks.

### SD-DEC-05 Authorisation of activities `observed`
- Given a Pipeline run for a source
- When it is planned
- Then each activity must be implemented in code and listed in the declaration's `activities`
- And a full-dataflow run of a source runs only its listed activities, ending at Silver

Evidence: `run.py:324-395`. Enforced by: `run.py plan` and `run.py activity`.

### SD-DEC-06 Refresh and retention of a loaded source `observed`
- Given a declaration with `bronze.load`
- When it is checked
- Then `refresh.mode` is `full` or `incremental` with a `decided` reference, and `incremental` needs a `unit` and an entity loader
- And `archive_policy` has `move` and `retention`, and `bronze` contains a `*_rejected_files` table
- And it declares `bronze_latest_only: true`, or its loader keeps every copy, or it replaces whole entities

Evidence: `run.py:268-321`, decisions D32, #822, #845. Enforced by: `run.py schedule --check`.

### SD-DEC-07 Schedule `observed`
- Given a declaration with `extraction.schedule`
- When the schedules are validated
- Then each entry has exactly one of `cron` or `release`
- And at most one scheduled run past Landing per source falls in any 7 days

Evidence: `ingestion/common/scheduler.py:189-258`, decision O46. Enforced by: `run.py schedule --check`. A
missing or empty schedule means manual only; 4 declarations have none (`observed`).

### SD-DEC-08 Row ceilings `observed`
- Given a full-rebuild dbt model
- When the repository is checked
- Then it has one `full_rebuild` ceiling, in its source declaration or in `warehouse.yaml`
- And a ceiling above 1,000,000 rows names an exception issue

Evidence: `ops/repo_check.py:353`, `warehouse/declared.py:47-70`, decisions #822, #868. Enforced by:
`repo_check configuration`.

### SD-DEC-09 A new source edits only its own files `observed`
- Given two pull requests adding different sources
- When both add their lines
- Then neither edits a shared list
- And the code finds the source by file name

Evidence: `docs/source-registration.md` (D34, D36, D42). Enforced by: the checks above for the lists they cover.

## 3. Publication gate (boundary of this module)

### SD-LIC-01 Unresolved licence stays internal `observed`
- Given a source whose `source.csv` licence key is `unresolved` or not in `licence.csv`
- When data is published
- Then none of its rows reaches a published file

Evidence: `warehouse/publish.py:271`, decision O37.

`confirmed` (owner, 22 Dec 2026): each fact is recorded in one place only, and for licences that place is
`source.csv`/`licence.csv` (Q6, done in #3708).

## 4. Lineage

### SD-LIN-01 Which sources are verified `observed`
- Given the declarations
- When `bronze.verify` picks sources
- Then every declaration with `bronze.load` in `activities` is included without a code list
- And the latest-only gate applies exactly to those with `bronze_latest_only: true`

Evidence: `ingestion/common/lineage.py:26-46`. Enforced by: code.

## 5. Further rules (audit 2, 23 Dec 2026)

## SD-DEC-10 Source id and reserved names `observed`
- Given a declaration file name
- When it is checked
- Then the id is lower-case letters, digits and `_` and is not a reserved id (the id is free text in the Pipeline input and names the concurrency group)

Evidence: `run.py` `config_problems()`. Enforced by: `run.py schedule --check`.

## SD-DEC-11 Manual-drop file declarations `observed`
- Given a bulk file declared with `manual`
- When it is checked
- Then `manual` is a non-empty file-name pattern without `/`
- And the same file declares none of `years`, `url_date`, `probe`, `version`

Evidence: `run.py` `config_problems()`, decision D43. Enforced by: `run.py schedule --check`.

## SD-DEC-12 Bulk file options `observed`
- Given a bulk file entry
- When it is checked
- Then `url_from` has `page` and `pattern`, and `pick` is `first` or `last`
- And `format` is zip, gzip, 7z, json or raw
- And `url_date` needs `{date}` in the URL; `version` is last_modified or ingested; `probe` is head or get

Evidence: `run.py` `config_problems()`. Enforced by: `run.py schedule --check`. The downloader also knows `pdf`, which the check does not allow and no declaration uses.

## SD-DEC-13 Yearly entities `observed`
- Given a bulk file declared with `years: {from: Y}`
- When its files are listed
- Then there is one entity `<entity>_<year>` for every year from Y to the current year in Warsaw, with `{year}` filled into the URL or page
- And the current year is optional: it is skipped while its page or file does not exist

Evidence: `ingestion/to_landing/patterns/bulk_file.py` `expand_years()`. Enforced by: code.

## SD-DEC-14 Page readers declare robots checking `observed`
- Given a source whose code reads web pages (HTML parsing, page links, report lists, GUS publications)
- When the declaration is checked
- Then it declares `reads_pages: true`

Evidence: `run.py` `PAGE_READER`, `reads_pages()` (#3716). Enforced by: `run.py schedule --check`. Detection is a text search of the source package, so another way of reading a page would not be seen (`inferred`).

## SD-DEC-15 Excluded entities carry a reason `observed`
- Given `extraction.excluded`
- When it is checked
- Then each item has an `id` and a `reason`

Evidence: `run.py` `config_problems()`. Enforced by: `run.py schedule --check`.

## SD-DEC-16 Seeded entities `observed`
- Given a source whose entities come from `warehouse/seeds/topic_signal.csv`
- When its files are listed
- Then each row of the signal kind gives one entity
- And two rows giving the same entity is an error

Evidence: `ingestion/to_landing/patterns/seeded.py`. Enforced by: code.

## SD-SCH-01 Cron entries `observed`
- Given a schedule entry with `cron`
- When it is read
- Then it has 5 UTC fields (lists, ranges, steps; weekday 7 = Sunday); a value out of range is a problem
- And day of month and weekday must both match

Evidence: `ingestion/common/scheduler.py` `parse()`, `matches()`. Enforced by: `run.py schedule --check`.

## SD-SCH-02 Release entries `observed`
- Given a schedule entry with `release`
- When it is read
- Then its slots are the `release_at` times of the matching rows of `warehouse/seeds/release_calendar.csv` plus `after_minutes` (0 to 1440)
- And an entry matching no row is a problem

Evidence: `ingestion/common/scheduler.py` `release_times()` (#1096). Enforced by: `run.py schedule --check`.

## SD-SCH-03 Weekly limit until production use `observed`
- Given all declared schedules
- When they are validated
- Then at most one run past Landing per source falls in any 7 days
- And Landing-only runs are not limited
- And one source may not mix release and cron entries past Landing

Evidence: `ingestion/common/scheduler.py` `weekly_problems()`, decision O46. Enforced by: `run.py schedule --check`.

## SD-SCH-04 Due window `observed`
- Given a scheduler run
- When it looks for due slots
- Then it covers the minutes after the previous scheduler run was queued up to its own queue time, in chunks of at most 360 minutes
- And if no previous run can be found it covers the last 60 minutes
- And a cancelled scheduler run does not count as covering its minutes

Evidence: `ingestion/common/scheduler.py` `window()`, `_windows()` (#839, #3810). Enforced by: code.

## SD-SCH-05 Catch-up of missed periodic slots `observed`
- Given a weekly, monthly or release slot with no successful run since
- When the scheduler runs
- Then the run is dispatched again, at most twice per slot
- And a dispatch request is never repeated after a lost answer; a GitHub read is retried twice after 429, 5xx or a network error

Evidence: `ingestion/common/scheduler.py` `CATCH_UP_ATTEMPTS`, `_read()`. Enforced by: code.

## SD-SCH-06 Parallel jobs `observed`
- Given a schedule entry with `parallel_jobs`
- When it is validated and dispatched
- Then the value is 1 to 8 and is passed to the run

Evidence: `ingestion/common/scheduler.py` `validate()`, `_inputs()`.

## SD-SCH-07 Next run is published `observed`
- Given a scheduled source
- When next runs are computed
- Then the next slot is reported as UTC time; an empty schedule has none

Evidence: `ingestion/common/scheduler.py` `next_runs()`.

## SD-REG-06 Register reader `observed`
- Given the register folder
- When code reads it
- Then entries are returned one per file in file-name order, from files only

Evidence: `ingestion/common/register.py`.

## SD-REG-07 Backlog issues follow the register `inferred`
- Given register entries and `.github/backlog/`
- When the backlog is synchronised
- Then source issues are generated from these files, so a change to a generated issue is made in the files, not in the issue

Evidence: `ops/backlog_sync.py` (owned by operations; cited because it limits how source issues change). Issue text below the notes marker is kept.


## Code paths and covering requirements

| Path | Requirements |
|---|---|
| `ingestion/common/lineage.py` | SD-LIN-01 |
| `ingestion/common/register.py` | SD-REG-06, SD-REG-01 |
| `ingestion/common/scheduler.py` | SD-SCH-01, SD-SCH-02, SD-SCH-03, SD-SCH-04, SD-SCH-05, SD-SCH-06, SD-SCH-07 |
| `ingestion/register/*.yaml` | SD-REG-01, SD-REG-02, SD-REG-03, SD-REG-04, SD-REG-05, SD-DEC-01, SD-LIC-01 |
| `ingestion/sources/*.yaml` | SD-DEC-01, SD-DEC-02, SD-DEC-03, SD-DEC-04, SD-DEC-05, SD-DEC-06, SD-DEC-07, SD-DEC-08, SD-DEC-09, SD-LIN-01 |
| `ingestion/to_landing/patterns/bulk_file.py` | SD-DEC-13 |
| `ingestion/to_landing/patterns/seeded.py` | SD-DEC-16 |
| `run.py` | SD-DEC-10, SD-DEC-11, SD-DEC-12, SD-DEC-14, SD-DEC-15, SD-DEC-02, SD-DEC-03, SD-DEC-04, SD-DEC-05, SD-DEC-06 |
