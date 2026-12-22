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
- Then `status` is one of 12 allowed values, `family` is A to K, `kpi` is a boolean and `short_name` has 1 to 40 characters
- And `domains` is a non-empty list of distinct domain keys of `warehouse/seeds/domain.csv`

Evidence: `ops/repo_check.py:814-884`. Enforced by: `repo_check` (register, run under `configuration`). The other research fields (access,
licence, research, ingestion, modelling, updates, coverage, granularity) are present in all 218 entries
(`observed`, `inventory.md`) but the check does not require them (`observed`).

### SD-REG-03 Status lifecycle `observed` + `inferred`
- Given an entry with status `registered` or `reviewing`
- When it is reviewed
- Then it becomes `approved` (route and terms known) or `parked` (reason first in `research.blockers`)
- And the build pull request sets `built`; `silver` and `gold` are set only after scheduled runs prove them

Evidence: `docs/sources.md` status table, `docs/playbook.md` sections 1 and "green and in Gold" (`observed` as
written rules). Only `parked`, `built`, `silver` and `approved` occur in the data; no entry is `gold`
(`observed`). Enforced by: allowed values only; transitions are not checked (`observed`). That the other eight
values are unused leftovers is `inferred`.

Target (`confirmed`, 22 Dec 2026): a script works out each source's status from what exists; only the owner's
decisions (approve, stop) are typed (Q2, #3709).

### SD-REG-04 Licence record `confirmed` (mandatory) + `observed`
- Given a reviewed entry
- When its terms are recorded
- Then `licence.status` is `open`, `open-conditional`, `restricted` or `unresolved`
- And `licence.notes` starts with `Terms:` and gives the terms URL and attribution, or quotes the pages read

Evidence: `.github/backlog/stages.yaml` stage 1, `docs/playbook.md`. Enforced by: only for status `approved`, and
only that the text contains `Terms:` (`ops/repo_check.py:861`). 18 `built` or `silver` entries have no `Terms:`
(`observed`). The four status values are those in the data; no check lists them (`observed`). The owner confirmed on
22 Dec 2026 that the terms record is mandatory (Q3); the 18 missing ones are added by a separate task.

### SD-REG-05 Parked entries `observed`
- Given an entry with status `parked`
- When the backlog is synchronised
- Then no Epic is generated and its open issues are closed as not planned
- And the entry stays in the register with the reason

Evidence: `ops/backlog_sync.py:174-181`, decision O61. A source is never parked for a technical reason (O44,
written rule; nothing enforces it). Two parked entries keep a declaration (`senat`, `opendata_org`) with no
schedule (`observed`). The owner confirmed on 22 Dec 2026 that a stopped source keeps its declaration, without a schedule (Q4).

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

Evidence: `warehouse/publish.py:271`, decision O37. The gate reads `source.csv`, not the register's
`licence.status` (`observed`). The two disagree for 5 sources: `news_feeds` (register `restricted`, publishable
key `press_headline_link`), and `un_wpp`, `irena_stat`, `kowr_markets`, `wipo_ip_stats` (register not
`unresolved`, gated by `unresolved`) (`observed`). The playbook says `restricted` sources stay internal; the gate
excludes only `unresolved` (`observed`).

Target (`confirmed`, 22 Dec 2026): each fact is recorded in one place only, and for licences that place is
`source.csv`/`licence.csv`. The register's `licence` record is removed or replaced by a link after the owner has
settled the disagreements; that is a separate change outside this audit (Q6).

## 4. Lineage

### SD-LIN-01 Which sources are verified `observed`
- Given the declarations
- When `bronze.verify` picks sources
- Then every declaration with `bronze.load` in `activities` is included without a code list
- And the latest-only gate applies exactly to those with `bronze_latest_only: true`

Evidence: `ingestion/common/lineage.py:26-46`. Enforced by: code.
