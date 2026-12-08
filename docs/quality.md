# Quality rules

Every change to `main` meets these rules. They exist so the platform stays small, readable
and runnable by a person or another AI when Claude is not available. Rules marked
**[auto]** are enforced by the `check` job (or will be, see *Enforcement*); rules marked
**[review]** are checked by the independent reviewer before merge.

## 1. Principles

1. **Two layers.** What the owner reads or changes is declared (YAML, SQL, Markdown):
   sources, schedules, retention, models, metrics, dimensions, catalog, portal config.
   Python and workflows are the engine. New behaviour that someone may want to adjust is
   a declaration, not a constant in code.
2. **General → detailed.** Every folder's README and every doc starts with what it is for
   and how it fits the dataflow, then the details.
3. **Small and single-purpose.** One file, one job. Delete what is not used; no
   commented-out code, no "just in case" options.
4. **Reproducible and idempotent.** Every activity can be re-run and resumes; results
   depend only on inputs and declared configuration.
5. **Nothing silent.** Failures stop the run or are recorded with a reason (rejection
   tables, annotations). No bare `except`, no swallowed errors.

## 2. Repository hygiene

| Rule | Check |
|---|---|
| Root contains only: `.claude/` (project agents, `.claude/agents/*.md`), `.github/`, `docs/`, `ingestion/`, `ops/`, `portal/`, `warehouse/`, `run.py`, `requirements.in`, `requirements.txt`, `pyproject.toml` (tool settings), `README.md`, `AGENTS.md`, `CLAUDE.md`, `.gitignore`, `.gitleaks.toml`, `.gitattributes`, `.python-version`, `.node-version` | [auto] allowlist |
| No empty files except `__init__.py` | [auto] |
| No file above 1 MB; no data, outputs, notebooks, archives or credentials committed | [auto] |
| No `dev/` on `main`; no status/audit/log files in the repo (status lives in project docs) | [auto] |
| No secrets in code or history | [auto] gitleaks (`.gitleaks.toml`: default rules + historic false positives) |
| Names follow AGENTS.md (activities `<stage>.<verb>`, sources by `source_system`, snake_case files) | [review] |

## 3. Python (engine layer)

| Rule | Check |
|---|---|
| Compiles; ruff lint clean with rule sets E, F, W, I, B, UP, SIM, RUF (settings in `pyproject.toml`) | [auto] |
| ruff format (line length 120) | [auto] |
| Modules have a docstring saying what they do in the dataflow | [auto] repo_check `module docstrings` (presence); content [review] |
| Public functions have type hints and a one-line docstring | [review] |
| Configuration comes from declarations or environment variables, never hard-coded bucket names, keys or paths | [review] |
| Network access is polite: user agent, timeouts, retries with backoff, rate limits per source | [review] |
| No new dependency without a reason in the PR; versions pinned for data libraries | [review] |
| Dependencies: change `requirements.in`, then re-run `pip-compile --generate-hashes --strip-extras -o requirements.txt requirements.in` (pip-tools 7.5.1, Python of `.python-version`); workflows install with `--require-hashes` | [review] |
| Every `pip install` in `.github/` uses `--require-hashes` or pins each package with `==` | [auto] repo_check `workflows` |
| Retired code is deleted, not kept on `main`; git history keeps it | [review] |

## 4. SQL and dbt (declarative layer)

| Rule | Check |
|---|---|
| `dbt parse` succeeds | [auto] |
| Every model and data test compiles with the prod target offline (in-memory DuckDB, the R2 catalog replaced by an empty local `r2` with stub Gold block tables, the `topics` var of `build.py`), and its compiled SQL is exactly one statement that DuckDB's parser accepts; compiled Python models parse. `dbt parse` neither renders model Jinja nor parses SQL | [auto] repo_check `dbt compile` (`ops/dbt_compile.py`; on its own `python -m ops.dbt_compile`) |
| sqlfluff (dialect duckdb, jinja templater with dbt built-ins, no lakehouse connection; settings in `pyproject.toml`): lowercase keywords, explicit aliases, qualified columns when several tables are joined; RF04 (keyword-named columns such as `year`) and AL05 are off on purpose. It lints the models a pull request adds or edits and the models that call a macro it changes; every model when `pyproject.toml` or `ops/repo_check.py` changes or there is no base branch to compare with (#3336) | [auto] repo_check `sqlfluff` |
| No `select *` in a Gold model's output from upstream models; import CTEs (`x as (select * from ref(...))`) and unions of the model's own CTEs are allowed | [review] |
| Every model has a YAML entry with description, column descriptions for keys, and at least one test (`not_null`/`unique` on the grain) | [auto] |
| A model that is not incremental (full rebuild) has a row ceiling under `full_rebuild`, in its source's `ingestion/sources/<source>.yaml` or in `warehouse.yaml` for a shared model, in one place only; above 1M rows only with an `exception:` issue (owner policy #822); a snapshot model's ceiling may grow by a declared `per_week` from `since` (#3595), and must stay below 1M for five years without an exception; prod builds warn above the ceiling and fail above twice it | [auto] repo_check `configuration`, `build.py` |
| The Gold list (`warehouse.yaml` `gold` plus each source's `gold:`) holds every Gold model (by alias) and seed, plus `gold.coverage`, and nothing else; a source is declared in every place that reads it ([source-registration.md](source-registration.md)) | [auto] repo_check `configuration` |
| Model header comment: what it is, grain, source | [auto] repo_check `model headers` (presence); content [review] |
| Gold facts join conformed dimensions through keys; no source-specific codes in Gold keys without a scheme prefix | [review] |
| Metrics declared in `semantic_models/` with description and filter | [auto] repo_check `model headers` (presence); content [review] |
| Every KPI with status `published` in the `kpi` list (`warehouse/seed_rows/kpi/`) has a metrics model and a semantic model on it; every semantic model on a metrics table has the dimensions `source_system`, `unit`, `frequency` (and `geography_level` with a geography entity), and every metric description says ONE source, ONE unit (and ONE geography level) (#2509) | [auto] repo_check `semantic models` |
| Every seed CSV is a clean table: no repeated row or key, one header line, every row with the header's number of fields, a line break at the end (what a union merge of two pull requests can leave behind, [source-registration.md](source-registration.md)) | [auto] repo_check `seed files` |

## 5. YAML and declarations

| Rule | Check |
|---|---|
| yamllint clean; descriptions with `: ` quoted | [auto] |
| Source YAML has: description, extraction strategy, landing path, archive policy, Bronze tables, activities, schedule | [auto] `run.py schedule --check` + schema check |
| Schedules are valid cron and name existing runs | [auto] `run.py schedule --check` |
| `run.py schedule` needs only pyyaml and requests (what the scheduler job installs); heavy imports stay inside the activities | [auto] repo_check `scheduler imports` |

## 6. Workflows

| Rule | Check |
|---|---|
| Exactly the six workflows (`WORKFLOWS` in repo_check; the sixth, `batch-labels.yml`, by O47); actions pinned by full SHA with version comment; `runs-on` pinned | [auto] |
| Every workflow declares `permissions:`; none uses `write-all` or `read-all` | [auto] repo_check `workflows` |
| Least privilege `permissions:` per job | [review] |
| The Pipeline's `notify` job needs every other job and blanks every workflow-level secret | [auto] repo_check `workflows` |
| Workflow changes, like all changes, merge after the `check` job and the independent review pass (owner authorization, 14 Oct 2026) | process |

## 7. Pull requests

- One topic per PR; title says the outcome; body says why, what changed, and how it was
  verified (trial run id, counts) — [review].
- Data changes are verified on a trial (`zz_dbt_trial` or a dev run) before merge — [review].
- Docs updated in the same PR when behaviour changes — [review].
- The reviewer records **PASS** or **FAIL with findings** on the PR; FAIL blocks merge.

## Enforcement

1. `check` job once per pull request, on the label `merge:check` (docs/flow.md, merge gate; from the owner's `dev.yml` change; until then the
   job runs compile, pyflakes, YAML parse, configuration, dbt parse): `python -m ops.repo_check` (root allowlist and file
   rules, no `dev/`, the six workflows with pinned actions, compile, ruff check + format,
   yamllint, configuration and schedules), `dbt parse`, and a gitleaks secret scan.
   Rule changes are made in `ops/repo_check.py` and `pyproject.toml`, not in the workflow.
2. sqlfluff on the dbt models (14 Oct) and the offline `dbt compile` with a DuckDB parse of every compiled
   model and data test (`ops/dbt_compile.py`) are part of `ops/repo_check`.
3. Reviewer: an independent review agent that did not write the change reviews every PR against
   this file before the merge (O34; source PRs: `data-quality-reviewer`, [flow.md](flow.md)
   station 5). There are no scheduled passes and no auto-merge (O26).
